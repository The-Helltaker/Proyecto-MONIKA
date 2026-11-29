"""Entorno de prueba en tiempo real de MONIKA: interfaz web local sobre el pipeline real.

Lo que corre es lo mismo que en demo_monika.py: LLM local en este proceso (llama-cpp-python) →
Emotion Tag Parser → eventos de emoción (avatar) y segmentos de texto limpio (voz). El navegador solo
es la pantalla: graba el micrófono, muestra el avatar provisional y, si se activa, lee los segmentos
con una voz local del sistema como sustituto del TTS (aún no elegido, README §9.1).

Seguridad de los datos: herramienta de desarrollo, no la arquitectura de producción (que no abre
puertos, README §4.6). Escucha solo en 127.0.0.1, rechaza peticiones con Host u Origin ajenos
(protección contra DNS rebinding) y no guarda en disco audio, imágenes ni conversaciones: el
historial vive en memoria y se borra con «Nueva conversación» o al cerrar.

Uso (desde la raíz del repo):
    ~/.venvs/MONIKA/bin/python demo_live/server.py --model-path <x.gguf> [--mmproj <mmproj.gguf>] [--port 8765]
y abrir http://127.0.0.1:8765 en el navegador.
"""
import argparse
import base64
import binascii
import json
import sys
import threading
import time
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT))

from demo_monika import guess_lang, quiet_stderr  # noqa: E402
from monika.emotion import EmotionEvent, EmotionTagParser, Repertoire, Segment  # noqa: E402
from monika.llm import LLMConfig, LocalLLM, build_system_prompt, format_user_message  # noqa: E402
from monika.llm.media import MAX_AUDIO_S, wav_duration_s  # noqa: E402

MAX_BODY = 25 * 1024 * 1024              # imagen reducida en el navegador + ≤30 s de WAV 16 kHz
IMAGE_MIMES = ('image/png', 'image/jpeg', 'image/webp')
HISTORY_TURNS = 4                        # mismos mensajes previos que demo_monika.py


def media_part(data_uri: str, kind: str) -> dict:
    """Valida un data URI del navegador y lo deja como parte de mensaje (formato de media.py)."""
    header, sep, b64 = data_uri.partition(',')
    mime = header.removeprefix('data:').removesuffix(';base64')
    if not sep or not header.endswith(';base64'):
        raise ValueError('data URI no válido')
    try:
        data = base64.b64decode(b64, validate=True)
    except binascii.Error:
        raise ValueError('base64 no válido')
    if kind == 'image' and mime not in IMAGE_MIMES:
        raise ValueError(f'formato de imagen no soportado: {mime}')
    if kind == 'audio':
        if mime != 'audio/wav':
            raise ValueError(f'formato de audio no soportado: {mime}')
        if wav_duration_s(data) > MAX_AUDIO_S:
            raise ValueError(f'el audio pasa de {MAX_AUDIO_S:.0f} s')
    return {'type': 'image_url', 'image_url': {'url': data_uri}}


class Session:
    def __init__(self, llm: LocalLLM, rep: Repertoire, system: str):
        self.llm, self.rep, self.system = llm, rep, system
        self.history: list = []
        self.lock = threading.Lock()     # una generación a la vez: el modelo es uno solo

    def turn(self, req: dict, emit):
        text = (req.get('text') or '').strip()
        image, audio = req.get('image'), req.get('audio')
        lang = req.get('lang') or 'auto'
        detect = lang == 'auto' and not text and bool(audio)
        if lang == 'auto':
            lang = guess_lang(text) if text else None
        elif lang == 'none':
            lang = None
        parts = []
        if image:
            parts.append(media_part(image, 'image'))
        audio_part = media_part(audio, 'audio') if audio else None
        if audio_part:
            parts.append(audio_part)
        if parts and not self.llm.multimodal:
            raise ValueError('el servidor se cargó sin --mmproj: solo texto')
        if not text and not parts:
            raise ValueError('mensaje vacío')

        # Solo voz: el LLM identifica el idioma del audio y el turno lleva la marca más la instrucción
        # en ese idioma (README §4.7: sin esto, 93% de respuestas en español a voz en inglés).
        detect_ms = None
        if detect:
            t_det = time.perf_counter()
            lang = self.llm.detect_language([audio_part])
            detect_ms = round((time.perf_counter() - t_det) * 1000, 1)
        msg = format_user_message(text, lang=lang, remind=detect)
        content = (parts + ([{'type': 'text', 'text': msg}] if msg else [])) if parts else msg
        emit({'type': 'input', 'llm_text': msg, 'lang': lang, 'image': bool(image), 'audio': bool(audio),
              'detect_ms': detect_ms})

        messages = [{'role': 'system', 'content': self.system}, *self.history[-HISTORY_TURNS:],
                    {'role': 'user', 'content': content}]
        parser = EmotionTagParser(self.rep)
        t0 = time.perf_counter()
        ms = lambda: round((time.perf_counter() - t0) * 1000, 1)  # noqa: E731
        stats = {'ttft_ms': None, 'first_event_ms': None}

        def on_emotion(ev: EmotionEvent):
            stats['first_event_ms'] = stats['first_event_ms'] or ms()
            spec = self.rep.get(ev.emotion)
            emit({'type': 'emotion', 'emotion': ev.emotion, 'intensity': ev.confidence,
                  'avatar': spec.avatar, 'tts': spec.tts, 't_ms': ms()})

        def on_segment(seg: Segment):
            emit({'type': 'segment', 'text': seg.text, 'emotion': seg.emotion,
                  'intensity': seg.intensity, 't_ms': ms()})

        parser.on_emotion(on_emotion)
        parser.on_segment(on_segment)
        raw = []
        stream = self.llm.stream(messages)
        try:
            for piece in stream:
                stats['ttft_ms'] = stats['ttft_ms'] or ms()
                raw.append(piece)
                parser.feed(piece)
            parser.finish()
        finally:
            stream.close()               # si el navegador cortó, se detiene la generación
        raw_text = ''.join(raw).strip()
        # Los medios quedan en el historial como nota de texto (igual que demo_monika.py).
        notes = [n for n, on in (('[el usuario mandó una imagen]', image), ('[el usuario mandó un audio]', audio)) if on]
        self.history += [{'role': 'user', 'content': '\n'.join(notes + ([msg] if msg else []))},
                         {'role': 'assistant', 'content': raw_text}]
        emit({'type': 'done', 'raw': raw_text, 'total_ms': ms(), **stats})


def make_handler(session: Session, info: dict, port: int):
    allowed_hosts = {f'127.0.0.1:{port}', f'localhost:{port}'}
    allowed_origins = {f'http://{h}' for h in allowed_hosts}

    class Handler(BaseHTTPRequestHandler):
        server_version = 'MONIKA-live'

        def log_message(self, fmt, *args):   # sin registro de peticiones: no hay nada que guardar
            pass

        def _local_only(self) -> bool:
            if self.headers.get('Host') not in allowed_hosts:
                self.send_error(403, 'Host no permitido')
                return False
            origin = self.headers.get('Origin')
            if origin is not None and origin not in allowed_origins:
                self.send_error(403, 'Origin no permitido')
                return False
            return True

        def _send(self, code: int, body: bytes, ctype: str):
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, obj):
            self._send(code, json.dumps(obj, ensure_ascii=False).encode(), 'application/json; charset=utf-8')

        def do_GET(self):
            if not self._local_only():
                return
            if self.path in ('/', '/index.html'):
                self._send(200, (HERE / 'index.html').read_bytes(), 'text/html; charset=utf-8')
            elif self.path == '/api/info':
                self._json(200, info)
            else:
                self.send_error(404)

        def do_POST(self):
            if not self._local_only():
                return
            if self.path == '/api/reset':
                with session.lock:
                    session.history.clear()
                self._json(200, {'ok': True})
                return
            if self.path != '/api/chat':
                self.send_error(404)
                return
            length = int(self.headers.get('Content-Length') or 0)
            if not 0 < length <= MAX_BODY:
                self.send_error(413)
                return
            try:
                req = json.loads(self.rfile.read(length))
            except json.JSONDecodeError:
                self.send_error(400, 'JSON no válido')
                return
            if not session.lock.acquire(blocking=False):
                self._json(409, {'error': 'MONIKA todavía está respondiendo'})
                return
            try:
                # NDJSON en streaming: una línea por evento, el navegador la lee al llegar.
                self.send_response(200)
                self.send_header('Content-Type', 'application/x-ndjson; charset=utf-8')
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()

                def emit(obj):
                    self.wfile.write((json.dumps(obj, ensure_ascii=False) + '\n').encode())
                    self.wfile.flush()
                try:
                    session.turn(req, emit)
                except (BrokenPipeError, ConnectionResetError):
                    pass                     # el usuario detuvo la respuesta
                except (ValueError, OSError, EOFError) as e:
                    emit({'type': 'error', 'error': str(e)})
            finally:
                session.lock.release()

    return Handler


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--model-path', default='')
    ap.add_argument('--mmproj', default='', help='proyector multimodal: habilita micrófono e imágenes (README §4.7)')
    ap.add_argument('--port', type=int, default=8765)
    args = ap.parse_args()

    rep = Repertoire.load()
    cfg = LLMConfig.load()
    cfg = replace(cfg, model_path=args.model_path or cfg.model_path, mmproj_path=args.mmproj or cfg.mmproj_path)
    print(f'Cargando {Path(cfg.model_path).name} (incluye compilar shaders de GPU)…', flush=True)
    t0 = time.perf_counter()
    with quiet_stderr():
        llm = LocalLLM(cfg, rep)
    print(f'Listo en {time.perf_counter() - t0:.1f} s · multimodal: {"sí" if llm.multimodal else "no"}'
          f'{" (con audio)" if llm.supports_audio else ""}')

    info = {
        'model': Path(cfg.model_path).name,
        'mmproj': Path(cfg.mmproj_path).name if cfg.mmproj_path else None,
        'image': llm.multimodal, 'audio': llm.supports_audio,
        'max_audio_s': MAX_AUDIO_S, 'min_hold_ms': rep.min_hold_ms, 'default': rep.default,
        'emotions': {n: {'avatar': rep.get(n).avatar, 'tts': rep.get(n).tts,
                         'description': rep.get(n).description} for n in rep.names},
        'warmup_ms': {k: round(v) for k, v in llm.warmup_by_modality.items()},
    }
    session = Session(llm, rep, build_system_prompt(cfg.persona, rep))
    server = ThreadingHTTPServer(('127.0.0.1', args.port), make_handler(session, info, args.port))
    print(f'\nAbre http://127.0.0.1:{args.port} en el navegador (Ctrl+C para cerrar).', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        server.server_close()
        llm.close()


if __name__ == '__main__':
    main()
