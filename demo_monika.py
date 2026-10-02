"""Demo de punta a punta de MONIKA para quien no conoce el proyecto.

Muestra, turno a turno, el camino real de un mensaje dentro del sistema (todo local):
  1. Módulo A detecta la emoción del USUARIO en su texto (DistilBERT multilingüe, ONNX INT8).
  2. Se arma el contexto para el LLM (idioma + emoción del usuario si pasa el gate 0.65).
  3. El LLM local (llama-cpp-python, en el mismo proceso) responde con tags de emoción inline.
  4. El Emotion Tag Parser separa los tags: eventos → avatar, texto limpio → voz (TTS).
El avatar holográfico y la voz aún no existen: se muestran como lo que recibirían.

Uso (desde la raíz del repo):
    ~/.venvs/MONIKA/bin/python demo_monika.py [--model-path x.gguf] [--guion] [--no-pause]
Por defecto abre el chat en vivo: escribes un mensaje y ves la reacción completa.
Con --guion corre antes 4 mensajes de ejemplo. Sin --model-path usa MONIKA_LLM_MODEL_PATH
o config/llm.json.
"""
import argparse
import contextlib
import json
import os
import readline  # noqa: F401  (flechas e historial al escribir en el chat)
import sys
import time
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.environ.setdefault('TRANSFORMERS_VERBOSITY', 'error')   # sin avisos de PyTorch ausente
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'Modulo A'))

from demo_emotion_detector import (C, EMOTION_COLORS, EMOTION_EMOJI, ONNX_PATH,  # noqa: E402
                                   SCHEMA_PATH, TOK_PATH, EmotionDetector)
from monika.emotion import EmotionEvent, EmotionTagParser, Repertoire, Segment  # noqa: E402
from monika.llm import LLMConfig, LocalLLM, build_system_prompt, format_user_message  # noqa: E402

SCRIPT = [
    ('es', 'Hoy por fin me aceptaron en la maestría que tanto quería, ¡no lo puedo creer!'),
    ('es', 'Estoy muy triste, mi perro murió esta mañana y no sé qué hacer.'),
    ('en', "I'm really nervous about my job interview tomorrow, what if I mess it up?"),
    ('es', '¿Cómo funciona un holograma?'),
]

_ES = {'que', 'de', 'el', 'la', 'es', 'y', 'en', 'lo', 'un', 'una', 'por', 'para', 'qué', 'muy',
       'tu', 'te', 'no', 'con', 'me', 'mi', 'cómo', 'hoy'}
_EN = {'the', 'you', 'is', 'to', 'and', 'it', 'that', 'of', 'a', 'in', 'your', 'what', 'so',
       'with', 'for', 'are', 'i', 'my', 'how', "i'm"}


def guess_lang(text: str) -> str:
    """En producción el idioma lo da el STT; aquí basta una heurística de palabras frecuentes."""
    words = text.lower().replace('¿', ' ').replace('¡', ' ').split()
    es = sum(w.strip('.,!?') in _ES for w in words) + 2 * sum(c in '¡¿ñ' for c in text)
    en = sum(w.strip('.,!?') in _EN for w in words)
    return 'en' if en > es else 'es'


def step(n: int, title: str):
    print(f'\n  {C.BOLD}{C.TEAL}[{n}] {title}{C.RESET}')


def bar(emotion: str, p: float, width: int = 24) -> str:
    color = EMOTION_COLORS.get(emotion, C.WHITE)
    return (f'{EMOTION_EMOJI.get(emotion, "❓")} {color}{emotion:<11}{C.RESET} '
            f'{color}{"█" * round(p * width):<{width}}{C.RESET} {p:.2f}')


@contextlib.contextmanager
def quiet_stderr():
    """Silencia los logs que llama.cpp escribe directo al fd 2 (no pasan por Python)."""
    sys.stderr.flush()
    saved = os.dup(2)
    with open(os.devnull, 'w') as null:
        os.dup2(null.fileno(), 2)
        try:
            yield
        finally:
            os.dup2(saved, 2)
            os.close(saved)


def load(model_path: str):
    print(f'\n{C.BOLD}MONIKA — asistente con avatar holográfico, 100% local{C.RESET}')
    print(f'{C.DIM}Ningún dato del usuario sale de esta computadora: sin nube, sin servidor, sin puertos.{C.RESET}\n')

    t0 = time.perf_counter()
    schema = json.loads(SCHEMA_PATH.read_text())
    cfg = json.loads((ONNX_PATH.parent / 'detector_config.json').read_text())
    detector = EmotionDetector(str(ONNX_PATH), str(TOK_PATH), schema['group_names'],
                               min_tokens=cfg.get('min_tokens', 128),
                               ema_alpha=cfg.get('ema_alpha', 0.40))
    print(f'  {C.GREEN}✓{C.RESET} Módulo A (emoción del usuario): DistilBERT multilingüe INT8, '
          f'{len(schema["group_names"])} emociones — {(time.perf_counter() - t0) * 1000:.0f} ms')

    rep = Repertoire.load()
    llm_cfg = LLMConfig.load()
    if model_path:
        llm_cfg = replace(llm_cfg, model_path=model_path)
    print(f'  {C.DIM}…cargando LLM {Path(llm_cfg.model_path).name} (incluye compilar shaders de GPU){C.RESET}',
          end='', flush=True)
    t0 = time.perf_counter()
    with quiet_stderr():
        llm = LocalLLM(llm_cfg, rep)
    print(f'\r  {C.GREEN}✓{C.RESET} LLM local: {Path(llm_cfg.model_path).name} en GPU (Vulkan) — '
          f'{time.perf_counter() - t0:.1f} s{" " * 20}')
    return detector, rep, llm, build_system_prompt(llm_cfg.persona, rep)


def turn(text: str, lang: str, detector, rep, llm, system: str, history: list):
    print(f'\n{C.BOLD}{"═" * 72}{C.RESET}')
    print(f'  {C.BOLD}👤 Usuario:{C.RESET} {text}')

    # 1. Módulo A
    step(1, 'Módulo A lee la emoción del usuario')
    t0 = time.perf_counter()
    user_ev = detector.classify(text)
    a_ms = (time.perf_counter() - t0) * 1000
    for emotion, p in detector.top_emotions(text, n=3):
        print(f'      {bar(emotion, p)}')
    print(f'      {C.DIM}→ {user_ev.emotion} ({user_ev.confidence:.2f}) en {a_ms:.1f} ms{C.RESET}')

    # 2. Contexto para el LLM
    step(2, 'Contexto que recibe el LLM')
    msg = format_user_message(text, user_ev, lang=lang)
    for line in msg.splitlines()[:-1]:
        print(f'      {C.YELLOW}{line}{C.RESET}')
    if user_ev.emotion == 'neutral' or user_ev.confidence < 0.65:
        print(f'      {C.DIM}(emoción no inyectada: neutral o confianza < 0.65){C.RESET}')

    # 3 y 4. LLM + parser, en streaming
    step(3, 'El LLM responde marcando su propia emoción con tags  →  4. el parser los separa')
    parser = EmotionTagParser(rep)
    raw, timeline = [], []
    t0, first_event_ms = time.perf_counter(), None

    def on_emotion(ev: EmotionEvent):
        nonlocal first_event_ms
        if first_event_ms is None:
            first_event_ms = (time.perf_counter() - t0) * 1000
        spec = rep.get(ev.emotion)
        color = EMOTION_COLORS.get(ev.emotion, C.WHITE)
        print(f'      {color}{C.BOLD}🎭 avatar → "{spec.avatar}"{C.RESET} '
              f'{C.DIM}(emoción {ev.emotion}, intensidad {ev.confidence:.1f}, voz speed={spec.tts.get("speed")} pitch={spec.tts.get("pitch")}){C.RESET}')

    def on_segment(seg: Segment):
        color = EMOTION_COLORS.get(seg.emotion, C.WHITE)
        print(f'      {color}🔊 voz:{C.RESET} {seg.text}')
        timeline.append(seg)

    parser.on_emotion(on_emotion)
    parser.on_segment(on_segment)
    messages = [{'role': 'system', 'content': system}, *history[-4:], {"role": "user", "content": msg}]
    for piece in llm.stream(messages):
        raw.append(piece)
        parser.feed(piece)
    parser.finish()
    total_ms = (time.perf_counter() - t0) * 1000

    raw_text = ''.join(raw).strip()
    print(f'\n      {C.DIM}Salida cruda del LLM (lo que el usuario NO ve ni oye):{C.RESET}')
    print(f'      {C.DIM}{raw_text}{C.RESET}')
    print(f'      {C.DIM}⏱  1ª emoción al avatar: {first_event_ms or 0:.0f} ms · respuesta completa: '
          f'{total_ms:.0f} ms · Módulo A: {a_ms:.1f} ms{C.RESET}')

    history += [{'role': 'user', 'content': msg}, {'role': 'assistant', 'content': raw_text}]


def chat(detector, rep, llm, system, history: list):
    print(f'\n{C.BOLD}{"═" * 72}{C.RESET}')
    print(f'  {C.BOLD}Chat en vivo con MONIKA{C.RESET}  {C.DIM}(español o inglés · '
          f'/nuevo borra la conversación · salir o Ctrl+D para terminar){C.RESET}')
    while True:
        try:
            text = input(f'\n{C.BOLD}👤 > {C.RESET}').strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if text.lower() in ('salir', 'exit', 'quit'):
            return
        if text == '/nuevo':
            history.clear()
            print(f'  {C.DIM}Conversación reiniciada.{C.RESET}')
            continue
        if text:
            try:
                turn(text, guess_lang(text), detector, rep, llm, system, history)
            except KeyboardInterrupt:            # cortar una respuesta larga sin salir
                print(f'\n  {C.DIM}(respuesta interrumpida){C.RESET}')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--model-path', default='')
    ap.add_argument('--guion', action='store_true', help='correr los mensajes de ejemplo antes del chat')
    ap.add_argument('--no-pause', action='store_true', help='en el guion, no esperar Enter entre turnos')
    args = ap.parse_args()

    detector, rep, llm, system = load(args.model_path)
    history: list = []
    if args.guion:
        for i, (lang, text) in enumerate(SCRIPT):
            if i and not args.no_pause:
                input(f'\n{C.DIM}[Enter para el siguiente mensaje]{C.RESET}')
            turn(text, lang, detector, rep, llm, system, history)
    chat(detector, rep, llm, system, history)


if __name__ == '__main__':
    main()
