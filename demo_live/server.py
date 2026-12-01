"""Entorno de prueba en tiempo real de MONIKA: interfaz web local sobre el pipeline real.

Lo que corre es lo mismo que en demo_monika.py: LLM local en este proceso (llama-cpp-python) →
Emotion Tag Parser → eventos de emoción (avatar) y segmentos de texto limpio → TTS local (Piper, en
este proceso, README §4.8). El navegador es la pantalla: graba el micrófono, reproduce la voz y dibuja
el avatar holográfico (Three.js servido en local) o un modelo .vrm.

Seguridad de los datos: herramienta de desarrollo, no la arquitectura de producción (que no abre
puertos, README §4.6). Escucha solo en 127.0.0.1, rechaza peticiones con Host u Origin ajenos
(protección contra DNS rebinding) y no guarda en disco audio, imágenes ni conversaciones: el
historial vive en memoria y se borra con «Nueva conversación» o al cerrar.

Uso (desde la raíz del repo):
    ~/.venvs/MONIKA/bin/python demo_live/server.py --model-path <x.gguf> [--mmproj <mmproj.gguf>] [--port 8765]
y abrir http://127.0.0.1:8765 en el navegador. Opciones: --vrm <modelo.vrm> (avatar VRoid), --no-tts.
El guion de la demo (saludo y frases preparadas, teclas 1–9) está en demo_live/static/guion.json.
La página tiene una Content-Security-Policy que solo permite cargar recursos de este mismo servidor.
"""
import argparse
import base64
import binascii
import json
import queue
import re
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
from monika.llm import (LLMConfig, LocalLLM, Mood, Personality, PersonalityConfig, build_system_prompt,  # noqa: E402
                        format_user_message)
from monika.llm.media import MAX_AUDIO_S, wav_duration_s  # noqa: E402
from monika.tools import WebTools, now_context, tool_context  # noqa: E402
from monika.tts import LocalTTS, TTSConfig  # noqa: E402

MAX_BODY = 25 * 1024 * 1024              # imagen reducida en el navegador + ≤30 s de WAV 16 kHz
IMAGE_MIMES = ('image/png', 'image/jpeg', 'image/webp')
HISTORY_TURNS = 4                        # mismos mensajes previos que demo_monika.py
STATIC_TYPES = {'.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8',
                '.html': 'text/html; charset=utf-8', '.txt': 'text/plain; charset=utf-8',
                '.json': 'application/json; charset=utf-8'}
MAX_SAY_CHARS = 1500                     # texto fijo del guion (/api/say)
# Solo recursos de este servidor: aunque la página tuviera un error, no puede cargar nada de internet
# ni mandar datos fuera (connect-src 'self').
CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data: blob:; media-src 'self' data: blob:; connect-src 'self' data: blob:; "
       "worker-src 'self' blob:; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


class Speaker:
    """Sintetiza los segmentos en un hilo aparte (el LLM sigue generando) y los manda en orden."""

    def __init__(self, tts: LocalTTS, rep: Repertoire, lang, emit, clock, voice=None):
        self.tts, self.rep, self.lang, self.emit, self.clock, self.voice = tts, rep, lang, emit, clock, voice
        self.q: queue.Queue = queue.Queue()
        self.n, self.first_ms, self.synth_ms, self.error = 0, None, 0.0, None
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def put(self, seg: Segment):
        self.q.put(seg)

    def _run(self):
        while (seg := self.q.get()) is not None:
            if self.error:
                continue                     # el cliente se fue: se vacía la cola sin sintetizar
            try:
                spec = self.rep.get(seg.emotion)
                t0 = time.perf_counter()
                wav = self.tts.synthesize(seg.text, self.lang or guess_lang(seg.text), spec.tts, voice=self.voice,
                                          emotion=seg.emotion, intensity=seg.intensity)
                dt = (time.perf_counter() - t0) * 1000
                self.synth_ms += dt
                self.first_ms = self.first_ms or self.clock()
                self.emit({'type': 'speech', 'seq': self.n, 'text': seg.text, 'emotion': seg.emotion,
                           'intensity': seg.intensity, 'avatar': spec.avatar, 'tts': spec.tts,
                           'synth_ms': round(dt, 1), 't_ms': self.clock(),
                           'audio': 'data:audio/wav;base64,' + base64.b64encode(wav).decode()})
                self.n += 1
            except Exception as e:           # noqa: BLE001 — se informa al terminar el turno
                self.error = e

    def close(self) -> dict:
        self.q.put(None)
        self.thread.join()
        return {'speech_clips': self.n, 'first_audio_ms': self.first_ms, 'synth_ms': round(self.synth_ms, 1)}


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
    def __init__(self, llm: LocalLLM, rep: Repertoire, persona: str, personality: Personality, tts: LocalTTS = None):
        self.llm, self.rep, self.persona, self.tts = llm, rep, persona, tts
        self.history: list = []
        self.mood = Mood()
        self.web = WebTools()
        self.set_personality(personality)
        self.lock = threading.Lock()     # una generación a la vez: el modelo es uno solo

    def set_personality(self, p: Personality):
        """Cambia el carácter en caliente (README §4.9): rehace el prompt de sistema; el historial se queda."""
        self.personality = p
        self.system = build_system_prompt(self.persona, self.rep, p)

    def state(self) -> dict:
        return {'personality': self.personality.to_dict(), 'annoyance': round(self.mood.annoyance, 3)}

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
        # Herramientas (README §4.10): la hora siempre; con Internet, un router corto elige si consultar algo.
        context = [now_context()]
        if req.get('internet'):
            t_r = time.perf_counter()
            tool, query = self.llm.route_tool((parts + ([{'type': 'text', 'text': text}] if text else [])) if parts else text,
                                              self.history)
            route_ms = round((time.perf_counter() - t_r) * 1000, 1)
            result = self.web.run(tool, query, lang or 'es')
            emit({'type': 'tool', 'tool': tool, 'query': query, 'route_ms': route_ms,
                  **({'ok': result.ok, 'hosts': result.hosts, 'ms': result.ms, 'text': result.text} if result else {})})
            if result:
                context.append(tool_context(result))
        msg = format_user_message(text, lang=lang, remind=detect, mood=self.mood, context=context)
        content = (parts + ([{'type': 'text', 'text': msg}] if msg else [])) if parts else msg
        emit({'type': 'input', 'llm_text': msg, 'lang': lang, 'annoyance': round(self.mood.annoyance, 3), 'image': bool(image), 'audio': bool(audio),
              'detect_ms': detect_ms})

        messages = [{'role': 'system', 'content': self.system}, *self.history[-HISTORY_TURNS:],
                    {'role': 'user', 'content': content}]
        parser, speaker, ms, stats = self._wire(req, lang, emit)
        felt = []                        # emociones que expresó MONIKA: alimentan su estado de ánimo
        parser.on_emotion(lambda ev: felt.append((ev.emotion, ev.confidence)))
        raw = []
        stream = self.llm.stream(messages)
        try:
            for piece in stream:
                stats['ttft_ms'] = stats['ttft_ms'] or ms()
                raw.append(piece)
                parser.feed(piece)
                if speaker and speaker.error:
                    raise speaker.error  # p. ej. BrokenPipe: el navegador cortó
            parser.finish()
        finally:
            stream.close()               # si el navegador cortó, se detiene la generación
            if speaker:
                stats.update(speaker.close())
        if speaker and speaker.error:
            raise speaker.error
        raw_text = ''.join(raw).strip()
        # Los medios quedan en el historial como nota de texto (igual que demo_monika.py).
        notes = [n for n, on in (('[el usuario mandó una imagen]', image), ('[el usuario mandó un audio]', audio)) if on]
        # Al historial va solo lo que dijo el usuario: ni la hora ni datos de internet (Artifact 6, W05).
        said = format_user_message(text, lang=lang)
        self.history += [{'role': 'user', 'content': '\n'.join(notes + ([said] if said else []))},
                         {'role': 'assistant', 'content': raw_text}]
        self.mood.update(felt, self.personality)
        emit({'type': 'done', 'raw': raw_text, 'total_ms': ms(), 'annoyance': round(self.mood.annoyance, 3), **stats})

    def _wire(self, req: dict, lang, emit):
        """Parser de tags → eventos de emoción y segmentos → voz (hilo Speaker), con su reloj."""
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

        speaker = (Speaker(self.tts, self.rep, lang, emit, ms, voice=req.get('voice'))
                   if self.tts and req.get('speak', True) else None)
        parser.on_emotion(on_emotion)
        parser.on_segment(on_segment)
        if speaker:
            parser.on_segment(speaker.put)
        return parser, speaker, ms, stats

    def say(self, req: dict, emit):
        """Texto fijo del guion de la demo (p. ej. el saludo): no pasa por el LLM ni entra al historial,
        pero sí por el mismo parser de tags, eventos de emoción y voz que una respuesta real."""
        text = (req.get('text') or '').strip()
        if not text or len(text) > MAX_SAY_CHARS:
            raise ValueError('texto del guion vacío o demasiado largo')
        lang = req.get('lang') if req.get('lang') in ('es', 'en') else None
        emit({'type': 'input', 'scripted': True, 'llm_text': None, 'lang': lang, 'image': False, 'audio': False})
        parser, speaker, ms, stats = self._wire(req, lang, emit)
        try:
            for piece in re.split(r'(\s+)', text):    # como llega del LLM: por trozos
                parser.feed(piece)
            parser.finish()
        finally:
            if speaker:
                stats.update(speaker.close())
        if speaker and speaker.error:
            raise speaker.error
        emit({'type': 'done', 'raw': text, 'total_ms': ms(), 'scripted': True, **stats})


def static_file(rel: str):
    """Archivo bajo demo_live/vendor o demo_live/static, sin salir de esas carpetas (sin '..' ni enlaces)."""
    rel = rel.split('?', 1)[0]
    top = rel.split('/', 1)[0]
    if top not in ('vendor', 'static'):
        return None
    base = (HERE / top).resolve()
    path = (HERE / rel).resolve()
    if not path.is_relative_to(base) or not path.is_file() or path.suffix not in STATIC_TYPES:
        return None
    return path


def make_handler(session: Session, info: dict, port: int, vrm_path: Path = None):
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
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy', CSP)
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
                self._json(200, {**info, **session.state()})
            elif self.path == '/avatar.vrm' and vrm_path:
                self._send(200, vrm_path.read_bytes(), 'model/gltf-binary')
            elif (path := static_file(self.path.lstrip('/'))) is not None:
                self._send(200, path.read_bytes(), STATIC_TYPES[path.suffix])
            else:
                self.send_error(404)

        def do_POST(self):
            if not self._local_only():
                return
            if self.path == '/api/reset':
                with session.lock:
                    session.history.clear()
                    session.mood.reset()
                self._json(200, {'ok': True, **session.state()})
                return
            if self.path == '/api/voice':
                # Precarga la voz elegida (Chatterbox tarda unos segundos la primera vez) y mide una frase corta.
                length = int(self.headers.get('Content-Length') or 0)
                req = json.loads(self.rfile.read(length)) if 0 < length <= 1024 else {}
                if not session.tts or req.get('voice') not in session.tts.voice_ids:
                    self._json(400, {'error': 'voz desconocida'})
                    return
                t0 = time.perf_counter()
                try:
                    session.tts.synthesize('Hola.', 'es', voice=req['voice'])
                    self._json(200, {'ok': True, 'ms': round((time.perf_counter() - t0) * 1000)})
                except (OSError, RuntimeError, ValueError) as e:
                    self._json(500, {'error': str(e)})
                return
            if self.path == '/api/personality':
                length = int(self.headers.get('Content-Length') or 0)
                try:
                    req = json.loads(self.rfile.read(length)) if 0 < length <= 4096 else {}
                    with session.lock:   # no cambia a mitad de una respuesta
                        if isinstance(req.get('personality'), dict):
                            session.set_personality(Personality.from_mapping(req['personality'], session.personality))
                        if req.get('forgive'):
                            session.mood.reset()
                    self._json(200, session.state())
                except (ValueError, TypeError) as e:
                    self._json(400, {'error': str(e)})
                return
            action = {'/api/chat': session.turn, '/api/say': session.say}.get(self.path)
            if action is None:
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

                out_lock = threading.Lock()  # el hilo del TTS también escribe

                def emit(obj):
                    line = (json.dumps(obj, ensure_ascii=False) + '\n').encode()
                    with out_lock:
                        self.wfile.write(line)
                        self.wfile.flush()
                try:
                    action(req, emit)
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
    ap.add_argument('--vrm', type=Path, help='modelo .vrm (VRoid Studio) para el avatar; se sirve solo en /avatar.vrm')
    ap.add_argument('--no-tts', action='store_true', help='sin voz de salida (solo texto y avatar)')
    args = ap.parse_args()
    if args.vrm and not args.vrm.is_file():
        ap.error(f'no existe {args.vrm}')

    rep = Repertoire.load()
    cfg = LLMConfig.load()
    cfg = replace(cfg, model_path=args.model_path or cfg.model_path, mmproj_path=args.mmproj or cfg.mmproj_path)
    print(f'Cargando {Path(cfg.model_path).name} (incluye compilar shaders de GPU)…', flush=True)
    t0 = time.perf_counter()
    with quiet_stderr():
        llm = LocalLLM(cfg, rep)
    print(f'Listo en {time.perf_counter() - t0:.1f} s · multimodal: {"sí" if llm.multimodal else "no"}'
          f'{" (con audio)" if llm.supports_audio else ""}')
    tts = None
    if not args.no_tts:
        t0 = time.perf_counter()
        tts = LocalTTS(TTSConfig.load())
        tts.synthesize('Hola.', tts.cfg.default_lang)   # warmup de onnxruntime
        print(f'Voz lista en {time.perf_counter() - t0:.1f} s · {", ".join(Path(v).stem for v in tts.cfg.voices.values())}')

    info = {
        'model': Path(cfg.model_path).name,
        'mmproj': Path(cfg.mmproj_path).name if cfg.mmproj_path else None,
        'image': llm.multimodal, 'audio': llm.supports_audio,
        'max_audio_s': MAX_AUDIO_S, 'min_hold_ms': rep.min_hold_ms, 'default': rep.default,
        'emotions': {n: {'avatar': rep.get(n).avatar, 'tts': rep.get(n).tts,
                         'description': rep.get(n).description} for n in rep.names},
        'warmup_ms': {k: round(v) for k, v in llm.warmup_by_modality.items()},
        'tts': {lang: Path(v).stem for lang, v in tts.cfg.voices.items()} if tts else None,
        'vrm': bool(args.vrm),
        'voices': ({k: v.get('label', k) for k, v in tts.cfg.voice_options.items()} if tts else {}),
        'default_voice': tts.cfg.default_voice if tts else None,
    }
    pcfg = PersonalityConfig.load()
    info['presets'] = pcfg.presets
    session = Session(llm, rep, cfg.persona, pcfg.default, tts)
    server = ThreadingHTTPServer(('127.0.0.1', args.port),
                                 make_handler(session, info, args.port, args.vrm.resolve() if args.vrm else None))
    print(f'\nAbre http://127.0.0.1:{args.port} en el navegador (Ctrl+C para cerrar).', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        server.server_close()
        llm.close()
        if tts:
            tts.close()


if __name__ == '__main__':
    main()
