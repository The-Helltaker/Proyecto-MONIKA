"""Demo de punta a punta de MONIKA para quien no conoce el proyecto.

Muestra, turno a turno, el camino real de un mensaje dentro del sistema (todo local):
  1. Se arma el mensaje para el LLM: texto (con su idioma), imagen o audio.
  2. El LLM local (llama-cpp-python, en el mismo proceso) percibe la emoción del usuario y
     responde con tags de su propia emoción inline.
  3. El Emotion Tag Parser separa los tags: eventos → avatar, texto limpio → voz (TTS).
El avatar holográfico y la voz aún no existen: se muestran como lo que recibirían.
El Módulo A (clasificador de emoción del usuario) salió del flujo el 2026-10-16 (README §4.1).

Uso (desde la raíz del repo):
    ~/.venvs/MONIKA/bin/python demo_monika.py [--model-path x.gguf] [--mmproj mmproj.gguf]
                                              [--guion] [--no-pause]
Por defecto abre el chat en vivo: escribes un mensaje y ves la reacción completa.
Con --guion corre antes 4 mensajes de ejemplo. Sin --model-path usa MONIKA_LLM_MODEL_PATH
o config/llm.json. Con --mmproj (README §4.7) el chat acepta además
    /imagen <ruta.png|jpg> [texto]     /audio <ruta.wav ≤30 s> [texto]
"""
import argparse
import contextlib
import os
import readline  # noqa: F401  (flechas e historial al escribir en el chat)
import shlex
import sys
import time
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'src'))

from monika.emotion import EmotionEvent, EmotionTagParser, Repertoire, Segment  # noqa: E402
from monika.llm import (LLMConfig, LocalLLM, PersonalityConfig, build_system_prompt, format_user_message,  # noqa: E402
                        audio_part, user_content)

SCRIPT = [
    ('es', 'Hoy por fin me aceptaron en la maestría que tanto quería, ¡no lo puedo creer!'),
    ('es', 'Estoy muy triste, mi perro murió esta mañana y no sé qué hacer.'),
    ('en', "I'm really nervous about my job interview tomorrow, what if I mess it up?"),
    ('es', '¿Cómo funciona un holograma?'),
]


class C:
    RESET, BOLD, DIM = '\033[0m', '\033[1m', '\033[2m'
    RED, GREEN, YELLOW, BLUE = '\033[91m', '\033[92m', '\033[93m', '\033[94m'
    PURPLE, CYAN, WHITE, TEAL = '\033[95m', '\033[96m', '\033[97m', '\033[36m'


EMOTION_COLORS = {'joy': C.YELLOW, 'love': C.PURPLE, 'admiration': C.CYAN, 'optimism': C.GREEN,
                  'curiosity': C.BLUE, 'sadness': C.BLUE, 'anger': C.RED, 'disgust': C.RED,
                  'fear': C.PURPLE, 'neutral': C.WHITE}

_ES = {'que', 'de', 'el', 'la', 'es', 'y', 'en', 'lo', 'un', 'una', 'por', 'para', 'qué', 'muy',
       'tu', 'te', 'no', 'con', 'me', 'mi', 'cómo', 'hoy'}
_EN = {'the', 'you', 'is', 'to', 'and', 'it', 'that', 'of', 'a', 'in', 'your', 'what', 'so',
       'with', 'for', 'are', 'i', 'my', 'how', "i'm"}


def guess_lang(text: str) -> str:
    """Con texto escrito, el idioma lo da la interfaz; aquí basta una heurística de palabras frecuentes."""
    words = text.lower().replace('¿', ' ').replace('¡', ' ').split()
    es = sum(w.strip('.,!?') in _ES for w in words) + 2 * sum(c in '¡¿ñ' for c in text)
    en = sum(w.strip('.,!?') in _EN for w in words)
    return 'en' if en > es else 'es'


def step(n: int, title: str):
    print(f'\n  {C.BOLD}{C.TEAL}[{n}] {title}{C.RESET}')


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


def load(model_path: str, mmproj: str = ''):
    print(f'\n{C.BOLD}MONIKA — asistente con avatar holográfico, 100% local{C.RESET}')
    print(f'{C.DIM}Ningún dato del usuario sale de esta computadora: sin nube, sin servidor, sin puertos.{C.RESET}\n')

    rep = Repertoire.load()
    llm_cfg = LLMConfig.load()
    if model_path:
        llm_cfg = replace(llm_cfg, model_path=model_path)
    if mmproj:
        llm_cfg = replace(llm_cfg, mmproj_path=mmproj)
    print(f'  {C.DIM}…cargando LLM {Path(llm_cfg.model_path).name} (incluye compilar shaders de GPU){C.RESET}',
          end='', flush=True)
    t0 = time.perf_counter()
    with quiet_stderr():
        llm = LocalLLM(llm_cfg, rep)
    print(f'\r  {C.GREEN}✓{C.RESET} LLM local: {Path(llm_cfg.model_path).name} en GPU (Vulkan) — '
          f'{time.perf_counter() - t0:.1f} s{" " * 20}')
    if llm.multimodal:
        print(f'  {C.GREEN}✓{C.RESET} Entrada multimodal nativa: imagen'
              f'{" y audio" if llm.supports_audio else ""} ({Path(llm_cfg.mmproj_path).name})')
    return rep, llm, build_system_prompt(llm_cfg.persona, rep, PersonalityConfig.load().default)


def turn(text: str, lang, rep, llm, system: str, history: list, images=(), audio=()):
    user_content('', images=images, audio=audio)   # valida ruta, formato y duración antes de mostrar nada
    print(f'\n{C.BOLD}{"═" * 72}{C.RESET}')
    for path in [*images, *audio]:
        print(f'  {C.BOLD}👤 Usuario:{C.RESET} {"🖼️ " if path in images else "🎤"} {Path(path).name}')
    if text:
        print(f'  {C.BOLD}👤 Usuario:{C.RESET} {text}')

    # 1. Mensaje para el LLM. Solo voz: el LLM identifica el idioma del audio y el turno lleva la
    # marca más la instrucción en ese idioma (README §4.7: sin esto, 93% de respuestas en español a voz en inglés).
    step(1, 'Mensaje que recibe el LLM')
    remind = False
    if audio and not text and lang is None:
        t_det = time.perf_counter()
        lang, remind = llm.detect_language([audio_part(p) for p in audio]), True
        print(f'      {C.DIM}idioma del audio: {lang or "no detectado"} '
              f'({(time.perf_counter() - t_det) * 1000:.0f} ms){C.RESET}')
    msg = format_user_message(text, lang=lang, remind=remind)
    for line in (msg.splitlines()[:-1] if text else msg.splitlines()):
        print(f'      {C.YELLOW}{line}{C.RESET}')
    for path in [*images, *audio]:
        print(f'      {C.YELLOW}[{"imagen" if path in images else "audio"}: {Path(path).name}, directo al LLM]{C.RESET}')

    # 2 y 3. LLM + parser, en streaming
    step(2, 'El LLM responde con tags de emoción  →  3. el parser los separa')
    parser = EmotionTagParser(rep)
    raw = []
    t0, first_event_ms = time.perf_counter(), None

    def on_emotion(ev: EmotionEvent):
        nonlocal first_event_ms
        color = EMOTION_COLORS.get(ev.emotion, C.WHITE)
        if first_event_ms is None:
            first_event_ms = (time.perf_counter() - t0) * 1000
        spec = rep.get(ev.emotion)
        print(f'      {color}{C.BOLD}🎭 avatar → "{spec.avatar}"{C.RESET} '
              f'{C.DIM}(emoción {ev.emotion}, intensidad {ev.confidence:.1f}, voz speed={spec.tts.get("speed")} pitch={spec.tts.get("pitch")}){C.RESET}')

    def on_segment(seg: Segment):
        color = EMOTION_COLORS.get(seg.emotion, C.WHITE)
        print(f'      {color}🔊 voz:{C.RESET} {seg.text}')

    parser.on_emotion(on_emotion)
    parser.on_segment(on_segment)
    content = user_content(msg, images=images, audio=audio)
    messages = [{'role': 'system', 'content': system}, *history[-4:], {'role': 'user', 'content': content}]
    for piece in llm.stream(messages):
        raw.append(piece)
        parser.feed(piece)
    parser.finish()
    total_ms = (time.perf_counter() - t0) * 1000

    raw_text = ''.join(raw).strip()
    print(f'\n      {C.DIM}Salida cruda del LLM (lo que el usuario NO ve ni oye):{C.RESET}')
    print(f'      {C.DIM}{raw_text}{C.RESET}')
    print(f'      {C.DIM}⏱  1ª emoción: {first_event_ms or 0:.0f} ms · respuesta completa: {total_ms:.0f} ms{C.RESET}')

    # En el historial los medios quedan como una nota de texto: si no, cada turno siguiente
    # volvería a codificar la imagen o el audio (~1 s por imagen).
    notes = [f'[el usuario mandó {"una imagen" if p in images else "un audio"}]' for p in [*images, *audio]]
    history += [{'role': 'user', 'content': '\n'.join(notes + ([msg] if msg else []))},
                {'role': 'assistant', 'content': raw_text}]


def chat(rep, llm, system, history: list):
    print(f'\n{C.BOLD}{"═" * 72}{C.RESET}')
    print(f'  {C.BOLD}Chat en vivo con MONIKA{C.RESET}  {C.DIM}(español o inglés · '
          f'/nuevo borra la conversación · salir o Ctrl+D para terminar){C.RESET}')
    if llm.multimodal:
        print(f'  {C.DIM}/imagen <ruta> [texto] · /audio <ruta.wav> [texto]{C.RESET}')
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
        images, audio = [], []
        if text.startswith(('/imagen', '/audio')):
            if not llm.multimodal:
                print(f'  {C.DIM}Carga el demo con --mmproj para mandar imagen o audio.{C.RESET}')
                continue
            cmd, *rest = shlex.split(text)
            if not rest:
                print(f'  {C.DIM}Uso: {cmd} <ruta> [texto]{C.RESET}')
                continue
            (images if cmd == '/imagen' else audio).append(os.path.expanduser(rest[0]))
            text = ' '.join(rest[1:])
        if text or images or audio:
            try:
                # Con texto, el idioma sale del texto; solo voz: turn() lo detecta en el audio (README §4.7).
                turn(text, guess_lang(text) if text else None, rep, llm, system, history, images, audio)
            except KeyboardInterrupt:            # cortar una respuesta larga sin salir
                print(f'\n  {C.DIM}(respuesta interrumpida){C.RESET}')
            except (OSError, ValueError) as e:   # ruta inexistente, formato o duración no válidos
                print(f'  {C.DIM}No se pudo enviar: {e}{C.RESET}')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--model-path', default='')
    ap.add_argument('--mmproj', default='', help='proyector multimodal: habilita /imagen y /audio (README §4.7)')
    ap.add_argument('--guion', action='store_true', help='correr los mensajes de ejemplo antes del chat')
    ap.add_argument('--no-pause', action='store_true', help='en el guion, no esperar Enter entre turnos')
    args = ap.parse_args()

    rep, llm, system = load(args.model_path, args.mmproj)
    history: list = []
    if args.guion:
        for i, (lang, text) in enumerate(SCRIPT):
            if i and not args.no_pause:
                input(f'\n{C.DIM}[Enter para el siguiente mensaje]{C.RESET}')
            turn(text, lang, rep, llm, system, history)
    chat(rep, llm, system, history)


if __name__ == '__main__':
    main()
