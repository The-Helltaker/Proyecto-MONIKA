"""
demo_emotion_detector.py
════════════════════════
Demo del Módulo A — Detección de Emociones en Texto Streaming
Proyecto: Asistente de voz con avatar holográfico

Uso:
    python demo_emotion_detector.py

Prerequisitos:
    - Carpeta onnx/ con emotion_detector_int8.onnx y tokenizer/
    - Carpeta data/ con collapse_schema.json
    - pip install onnxruntime transformers numpy

Rol actual (2026-09-30): clasifica el texto del USUARIO — usar classify(text).
Las "personalidades" del demo (set_personality) son legado del rol anterior,
cuando se clasificaba el texto generado por el LLM. Ver README.md §4.1.
"""

import json
import time
import sys
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional, Callable, List

import numpy as np
import onnxruntime as ort
from transformers import AutoTokenizer

# ── Rutas ─────────────────────────────────────────────────────────────────────
BASE_DIR   = Path(__file__).parent
ONNX_PATH  = BASE_DIR / 'onnx' / 'emotion_detector_int8.onnx'
TOK_PATH   = BASE_DIR / 'onnx' / 'tokenizer'
SCHEMA_PATH = BASE_DIR / 'data' / 'collapse_schema.json'

# ── Colores ANSI para terminal ────────────────────────────────────────────────
class C:
    RESET  = '\033[0m'
    BOLD   = '\033[1m'
    DIM    = '\033[2m'
    RED    = '\033[91m'
    GREEN  = '\033[92m'
    YELLOW = '\033[93m'
    BLUE   = '\033[94m'
    PURPLE = '\033[95m'
    CYAN   = '\033[96m'
    WHITE  = '\033[97m'
    TEAL   = '\033[36m'

EMOTION_COLORS = {
    'joy':        C.YELLOW,
    'love':       C.PURPLE,
    'admiration': C.CYAN,
    'optimism':   C.GREEN,
    'curiosity':  C.BLUE,
    'sadness':    C.BLUE,
    'anger':      C.RED,
    'disgust':    C.RED,
    'fear':       C.PURPLE,
    'neutral':    C.WHITE,
}

EMOTION_EMOJI = {
    'joy':        '😄',
    'love':       '🥰',
    'admiration': '🤩',
    'optimism':   '✨',
    'curiosity':  '🤔',
    'sadness':    '😢',
    'anger':      '😠',
    'disgust':    '🤢',
    'fear':       '😨',
    'neutral':    '😐',
}


# ── EmotionEvent ──────────────────────────────────────────────────────────────
@dataclass
class EmotionEvent:
    # Contrato común (README §4.5); mismo esquema que src/monika/emotion/events.py.
    emotion:      str
    confidence:   float
    timestamp_ms: float = field(default_factory=lambda: time.time() * 1000)
    source:       str   = 'user_text'

    def to_dict(self) -> dict:
        return {
            'emotion':      self.emotion,
            'confidence':   round(self.confidence, 4),
            'timestamp_ms': round(self.timestamp_ms, 2),
            'source':       self.source,
        }


# ── EmotionDetector ───────────────────────────────────────────────────────────
class EmotionDetector:
    FLUSH_CHARS = {'.', '!', '?', '\n'}

    def __init__(
        self,
        onnx_path:        str,
        tokenizer_path:   str,
        group_names:      List[str],
        thresholds:       Optional[dict] = None,
        logit_bias:       Optional[dict] = None,
        min_tokens:       int            = 64,
        confidence_floor: float          = 0.65,
        use_gpu:          bool           = True,
        ema_alpha:        float          = 0.40,
    ):
        self.group_names      = group_names
        self.thresholds       = thresholds or {}
        self.min_tokens       = min_tokens
        self.confidence_floor = confidence_floor
        self.ema_alpha        = ema_alpha

        self._logit_bias_indexed: dict = {}
        self._set_logit_bias(logit_bias or {})

        self._tokenizer = AutoTokenizer.from_pretrained(tokenizer_path)

        cuda_ok   = 'CUDAExecutionProvider' in ort.get_available_providers()
        providers = ['CUDAExecutionProvider', 'CPUExecutionProvider'] \
                    if (use_gpu and cuda_ok) else ['CPUExecutionProvider']
        opts = ort.SessionOptions()
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self._session  = ort.InferenceSession(onnx_path, opts, providers=providers)
        self._provider = self._session.get_providers()[0]

        self._buffer:         str                  = ''
        self._prob_ema:       Optional[np.ndarray] = None
        self._callbacks:      List[Callable]       = []
        self._last_break_pos: int                  = -1
        self._token_count:    int                  = 0   # conteo incremental del buffer
        self._last_event:     Optional[EmotionEvent] = None

        self._warmup()

    def _warmup(self):
        # padding dinámico (sin padding fijo): el modelo tiene ejes dinámicos
        dummy = self._tokenizer(
            'warmup sentence',
            return_tensors='np', max_length=192, truncation=True,
        )
        for _ in range(3):
            self._session.run(['logits'], {
                'input_ids':      dummy['input_ids'].astype(np.int64),
                'attention_mask': dummy['attention_mask'].astype(np.int64),
            })

    def _set_logit_bias(self, logit_bias: dict):
        self._logit_bias_indexed = {
            self.group_names.index(name): bias
            for name, bias in logit_bias.items()
        }

    def on_emotion(self, callback: Callable[[EmotionEvent], None]):
        self._callbacks.append(callback)

    def set_personality(self, thresholds=None, logit_bias=None):
        if thresholds is not None:
            invalid = set(thresholds) - set(self.group_names)
            if invalid:
                raise ValueError(f'Clases inválidas: {invalid}')
            self.thresholds = thresholds
        if logit_bias is not None:
            invalid = set(logit_bias) - set(self.group_names)
            if invalid:
                raise ValueError(f'Clases inválidas: {invalid}')
            self._set_logit_bias(logit_bias)

    def push(self, chunk: str):
        self._buffer += chunk
        for i, c in enumerate(chunk):
            if c in self.FLUSH_CHARS:
                self._last_break_pos = len(self._buffer) - len(chunk) + i
        # Conteo incremental: tokenizar sólo el chunk nuevo y acumular, en vez de
        # re-tokenizar todo el buffer en cada push (antes ~O(n²) por turno).
        self._token_count += len(self._tokenizer.encode(chunk, add_special_tokens=False))
        n_tokens = self._token_count
        if n_tokens >= self.min_tokens:
            if any(c in chunk for c in self.FLUSH_CHARS):
                self._infer()
            elif n_tokens >= self.min_tokens * 2:
                self._infer()

    def classify(self, text: str) -> Optional[EmotionEvent]:
        """Clasifica un mensaje completo del usuario (README §4.1).

        Equivale a push(text) + flush(): los callbacks reciben los mismos eventos.
        Devuelve el EmotionEvent final, o None si el texto está vacío.
        """
        self.reset()
        self._last_event = None
        self.push(text)
        self.flush()
        return self._last_event

    def flush(self):
        if self._buffer.strip():
            self._infer(force=True)
        self._buffer         = ''
        self._prob_ema       = None
        self._last_break_pos = -1
        self._token_count    = 0

    def reset(self):
        self._buffer         = ''
        self._prob_ema       = None
        self._last_break_pos = -1
        self._token_count    = 0

    def _infer(self, force: bool = False):
        text = self._buffer.strip()
        if not text:
            return

        # padding dinámico (sin padding fijo): 3-5× más rápido en fragmentos
        # cortos. max_length=192 igual que en entrenamiento (con augmentación
        # de longitud); secuencias más largas se truncan.
        enc = self._tokenizer(
            text, return_tensors='np', max_length=192, truncation=True,
        )
        logits = self._session.run(['logits'], {
            'input_ids':      enc['input_ids'].astype(np.int64),
            'attention_mask': enc['attention_mask'].astype(np.int64),
        })[0][0]

        for idx, bias in self._logit_bias_indexed.items():
            logits[idx] += bias

        e     = np.exp(logits - logits.max())
        probs = e / e.sum()

        if self._prob_ema is None:
            self._prob_ema = probs
        else:
            self._prob_ema = self.ema_alpha * probs + (1 - self.ema_alpha) * self._prob_ema

        probs_to_use = self._prob_ema
        chosen = self.group_names[probs_to_use.argmax()]
        conf   = float(probs_to_use.max())

        for idx in np.argsort(probs_to_use)[::-1]:
            name = self.group_names[idx]
            c    = float(probs_to_use[idx])
            if c >= self.thresholds.get(name, 0.0):
                chosen, conf = name, c
                break

        # Recortar buffer siempre, independiente de la confianza.
        # "Consumir" (avanzar el buffer) es distinto de "emitir" (disparar el evento).
        # Bug previo: el early return por confidence_floor dejaba el buffer sin recortar,
        # haciendo que cada inferencia reprocesara el texto completo desde el inicio.
        if not force and self._last_break_pos != -1:
            self._buffer         = self._buffer[self._last_break_pos + 1:]
            self._last_break_pos = -1
            self._token_count    = (len(self._tokenizer.encode(self._buffer, add_special_tokens=False))
                                    if self._buffer.strip() else 0)
        else:
            self._buffer         = ''
            self._last_break_pos = -1
            self._token_count    = 0

        if conf < self.confidence_floor and not force:
            return

        event = EmotionEvent(emotion=chosen, confidence=conf)
        self._last_event = event
        for cb in self._callbacks:
            cb(event)

    def top_emotions(self, text: str, n: int = 5) -> list:
        """Retorna las top-n emociones con sus probabilidades para un texto dado."""
        enc = self._tokenizer(
            text, return_tensors='np', max_length=192, truncation=True,
        )
        logits = self._session.run(['logits'], {
            'input_ids':      enc['input_ids'].astype(np.int64),
            'attention_mask': enc['attention_mask'].astype(np.int64),
        })[0][0]
        e     = np.exp(logits - logits.max())
        probs = e / e.sum()
        top   = np.argsort(probs)[::-1][:n]
        return [(self.group_names[i], float(probs[i])) for i in top]

    def __repr__(self):
        return (f'EmotionDetector(provider={self._provider}, '
                f'classes={len(self.group_names)}, '
                f'min_tokens={self.min_tokens}, '
                f'ema_alpha={self.ema_alpha})')


# ── Helpers de display ────────────────────────────────────────────────────────
def print_header(title: str):
    width = 60
    print(f'\n{C.BOLD}{"═" * width}{C.RESET}')
    print(f'{C.BOLD}  {title}{C.RESET}')
    print(f'{C.BOLD}{"═" * width}{C.RESET}')


def print_event(event: EmotionEvent, label: str = ''):
    color = EMOTION_COLORS.get(event.emotion, C.WHITE)
    emoji = EMOTION_EMOJI.get(event.emotion, '❓')
    conf_bar = '█' * int(event.confidence * 20)
    prefix = f'[{label}] ' if label else ''
    print(f'  {prefix}{color}{C.BOLD}{emoji}  {event.emotion:<14}{C.RESET} '
          f'{color}{conf_bar:<20}{C.RESET} {event.confidence:.3f}')


def print_top_emotions(detector: EmotionDetector, text: str):
    top = detector.top_emotions(text, n=5)
    print(f'\n  {C.DIM}Distribución de probabilidades:{C.RESET}')
    for emotion, prob in top:
        color   = EMOTION_COLORS.get(emotion, C.WHITE)
        bar     = '█' * int(prob * 30)
        emoji   = EMOTION_EMOJI.get(emotion, '❓')
        print(f'  {emoji} {color}{emotion:<14}{C.RESET} {bar:<30} {prob:.3f}')


def simulate_streaming(detector: EmotionDetector, text: str,
                       delay: float = 0.03, show_chunks: bool = False):
    """Simula el streaming del LLM palabra por palabra."""
    detector.reset()
    words = text.split(' ')
    for i, word in enumerate(words):
        chunk = word + (' ' if i < len(words) - 1 else '')
        detector.push(chunk)
        if show_chunks:
            print(f'  {C.DIM}chunk: "{chunk}"{C.RESET}')
        time.sleep(delay)
    detector.flush()


# ── Demo ──────────────────────────────────────────────────────────────────────
def main():
    # ── Verificar archivos ────────────────────────────────────────────────────
    for path in [ONNX_PATH, TOK_PATH, SCHEMA_PATH]:
        if not Path(path).exists():
            print(f'{C.RED}Error: no se encontró {path}{C.RESET}')
            print('Asegúrate de haber ejecutado los Notebooks 01, 02 y 03.')
            sys.exit(1)

    # ── Cargar configuración ──────────────────────────────────────────────────
    with open(SCHEMA_PATH) as f:
        schema = json.load(f)
    GROUP_NAMES = schema['group_names']

    print(f'\n{C.BOLD}MÓDULO A — Demo de Detección de Emociones{C.RESET}')
    print(f'{C.DIM}Asistente de voz con avatar holográfico | Inferencia 100% local{C.RESET}')

    # ── Instanciar detector ───────────────────────────────────────────────────
    print(f'\n{C.DIM}Cargando modelo...{C.RESET}', end='', flush=True)
    t0       = time.perf_counter()
    detector = EmotionDetector(
        onnx_path=str(ONNX_PATH),
        tokenizer_path=str(TOK_PATH),
        group_names=GROUP_NAMES,
        min_tokens=64,
        confidence_floor=0.65,
        ema_alpha=0.40,
    )
    load_ms = (time.perf_counter() - t0) * 1000
    print(f'\r{C.GREEN}✓ Modelo cargado en {load_ms:.0f}ms{C.RESET}')
    print(f'  {C.DIM}{detector}{C.RESET}')

    # ── DEMO 1: Ejemplos predefinidos ─────────────────────────────────────────
    print_header('DEMO 1 — Ejemplos predefinidos (streaming simulado)')

    DEMOS = [
        {
            'lang': 'ES',
            'label': 'Alegría',
            'text': ('¡Me alegra mucho que hayas preguntado eso! '
                     'Es uno de mis temas favoritos y me emociona mucho hablar de ello. '
                     'Creo que vas a disfrutar mucho lo que te voy a contar.'),
        },
        {
            'lang': 'EN',
            'label': 'Joy',
            'text': ('I am so incredibly happy you asked that! '
                     'This is one of my absolute favorite topics and I get so excited talking about it. '
                     'I think you are really going to love what I have to share with you.'),
        },
        {
            'lang': 'ES',
            'label': 'Enojo',
            'text': ('Eso que describes es completamente inaceptable. '
                     'Me parece una falta de respeto enorme y francamente me tiene muy molesto. '
                     'No debería tolerarse bajo ninguna circunstancia.'),
        },
        {
            'lang': 'EN',
            'label': 'Anger',
            'text': ('What you are describing is absolutely unacceptable. '
                     'I find it deeply disrespectful and frankly it makes me very angry. '
                     'This should not be tolerated under any circumstances.'),
        },
        {
            'lang': 'ES',
            'label': 'Curiosidad',
            'text': ('Qué pregunta tan interesante, nunca lo había pensado desde esa perspectiva. '
                     '¿Puedes contarme más sobre cómo llegaste a esa conclusión? '
                     'Me gustaría entender mejor tu razonamiento.'),
        },
        {
            'lang': 'ES',
            'label': 'Neutral',
            'text': ('La temperatura de ebullición del agua es 100 grados Celsius a nivel del mar. '
                     'Este valor varía con la presión atmosférica. '
                     'A mayor altitud, el punto de ebullición disminuye.'),
        },
    ]

    for demo in DEMOS:
        events = []

        def cb(event, _events=events):
            _events.append(event)

        detector._callbacks = [cb]

        print(f'\n  {C.BOLD}[{demo["lang"]}] {demo["label"]}{C.RESET}')
        print(f'  {C.DIM}"{demo["text"][:70]}..."{C.RESET}')

        t0 = time.perf_counter()
        simulate_streaming(detector, demo['text'], delay=0.0)
        elapsed = (time.perf_counter() - t0) * 1000

        if events:
            print_event(events[-1])
            print_top_emotions(detector, demo['text'])
        else:
            print(f'  {C.DIM}sin emisión{C.RESET}')

        print(f'  {C.DIM}latencia total: {elapsed:.1f}ms{C.RESET}')

    # ── DEMO 2: set_personality ───────────────────────────────────────────────
    print_header('DEMO 2 — Cambio de personalidad en runtime')

    test_text = ('No me parece del todo correcto lo que describes. '
                 'Hay cosas que simplemente no me gustan y prefiero ser directo al respecto.')

    personalities = [
        {
            'name':       'Default (sin personalidad)',
            'thresholds': {},
            'logit_bias': {},
        },
        {
            'name':       'Asistente irritable',
            'thresholds': {},
            'logit_bias': {'anger': 3.0, 'disgust': 2.0, 'joy': -2.0},
        },
        {
            'name':       'Asistente muy alegre',
            'thresholds': {},
            'logit_bias': {'joy': 3.0, 'love': 2.0, 'anger': -2.0},
        },
        {
            'name':       'Asistente curioso',
            'thresholds': {},
            'logit_bias': {'curiosity': 3.0, 'admiration': 1.5},
        },
    ]

    print(f'\n  Texto de prueba: {C.DIM}"{test_text[:70]}..."{C.RESET}\n')

    for personality in personalities:
        detector.set_personality(
            thresholds=personality['thresholds'],
            logit_bias=personality['logit_bias'],
        )

        events = []
        detector._callbacks = [lambda e, _e=events: _e.append(e)]
        simulate_streaming(detector, test_text, delay=0.0)

        print(f'  {C.BOLD}{personality["name"]}{C.RESET}')
        if events:
            print_event(events[-1])
        else:
            print(f'  {C.DIM}sin emisión{C.RESET}')

    # Resetear personalidad
    detector.set_personality(thresholds={}, logit_bias={})

    # ── DEMO 3: Input interactivo ─────────────────────────────────────────────
    print_header('DEMO 3 — Input interactivo')

    # Personalidades predefinidas
    PERSONALITIES = {
        'default':   { 'thresholds': {},                              'logit_bias': {} },
        'irritable': { 'thresholds': {},                              'logit_bias': {'anger': 3.0, 'disgust': 2.0, 'joy': -2.0} },
        'alegre':    { 'thresholds': {},                              'logit_bias': {'joy': 3.0, 'love': 2.0, 'anger': -2.0} },
        'curioso':   { 'thresholds': {},                              'logit_bias': {'curiosity': 3.0, 'admiration': 1.5} },
        'triste':    { 'thresholds': {},                              'logit_bias': {'sadness': 3.0, 'fear': 1.5, 'joy': -2.0} },
        'orgulloso': { 'thresholds': {},                              'logit_bias': {'admiration': 2.5, 'joy': 1.5} },
    }

    current_personality = 'default'

    def print_prompt():
        p = current_personality
        color = C.TEAL if p == 'default' else C.YELLOW
        print(f'  {C.DIM}[personalidad: {color}{p}{C.RESET}{C.DIM}]{C.RESET} ', end='')

    def print_help():
        print(f'\n  {C.DIM}── Comandos ──────────────────────────────────────{C.RESET}')
        print(f'  {C.CYAN}/personalidad <nombre>{C.RESET}   cambiar personalidad')
        print(f'  {C.CYAN}/personalidad custom anger=2.0 joy=-1.0{C.RESET}   bias manual')
        print(f'  {C.CYAN}/status{C.RESET}                  ver configuración actual')
        print(f'  {C.CYAN}/ayuda{C.RESET}                   mostrar este menú')
        print(f'  {C.CYAN}exit{C.RESET}                     salir')
        print(f'\n  {C.DIM}Personalidades disponibles: {", ".join(PERSONALITIES.keys())}{C.RESET}\n')

    print(f'  {C.DIM}Escribe texto para detectar la emoción, o un comando con /{C.RESET}')
    print_help()

    while True:
        try:
            print_prompt()
            text = input(f'{C.BOLD}> {C.RESET}').strip()
        except (EOFError, KeyboardInterrupt):
            print(f'\n\n  {C.DIM}Demo finalizada.{C.RESET}\n')
            break

        if not text:
            continue

        # ── Comandos ──────────────────────────────────────────────────────────
        if text.lower() in ('exit', 'quit', 'q', 'salir'):
            print(f'\n  {C.DIM}Demo finalizada.{C.RESET}\n')
            break

        if text.lower() in ('/ayuda', '/help'):
            print_help()
            continue

        if text.lower() == '/status':
            print(f'\n  {C.BOLD}Personalidad activa:{C.RESET} {C.YELLOW}{current_personality}{C.RESET}')
            print(f'  thresholds:  {detector.thresholds or "{}  (sin thresholds)"}')
            bias = {GROUP_NAMES[idx]: v for idx, v in detector._logit_bias_indexed.items()}
            print(f'  logit_bias:  {bias or "{}  (sin bias)"}\n')
            continue

        if text.lower().startswith('/personalidad'):
            parts = text.split()[1:]
            if not parts:
                print(f'  {C.RED}Uso: /personalidad <nombre> o /personalidad custom bias=valor{C.RESET}\n')
                continue

            name = parts[0].lower()

            if name == 'custom':
                # Parsear bias manual: anger=3.0 joy=-1.5
                bias = {}
                errors = []
                for token in parts[1:]:
                    if '=' not in token:
                        errors.append(token)
                        continue
                    cls, val = token.split('=', 1)
                    if cls not in GROUP_NAMES:
                        errors.append(f'{cls} (clase inválida)')
                        continue
                    try:
                        bias[cls] = float(val)
                    except ValueError:
                        errors.append(f'{token} (valor inválido)')

                if errors:
                    print(f'  {C.RED}Errores: {", ".join(errors)}{C.RESET}')
                    print(f'  {C.DIM}Clases válidas: {", ".join(GROUP_NAMES)}{C.RESET}\n')
                    continue

                detector.set_personality(thresholds={}, logit_bias=bias)
                current_personality = 'custom'
                print(f'  {C.GREEN}✓ Personalidad custom aplicada:{C.RESET} {bias}\n')

            elif name in PERSONALITIES:
                p = PERSONALITIES[name]
                detector.set_personality(thresholds=p['thresholds'], logit_bias=p['logit_bias'])
                current_personality = name
                bias = p['logit_bias']
                print(f'  {C.GREEN}✓ Personalidad "{name}" aplicada{C.RESET}')
                if bias:
                    print(f'  {C.DIM}logit_bias: {bias}{C.RESET}')
                print()

            else:
                print(f'  {C.RED}Personalidad "{name}" no existe.{C.RESET}')
                print(f'  {C.DIM}Disponibles: {", ".join(PERSONALITIES.keys())} o "custom"{C.RESET}\n')
            continue

        # ── Inferencia normal ─────────────────────────────────────────────────
        events = []
        detector._callbacks = [lambda e, _e=events: _e.append(e)]

        t0 = time.perf_counter()
        simulate_streaming(detector, text, delay=0.0)
        elapsed = (time.perf_counter() - t0) * 1000

        if events:
            print_event(events[-1])
            print_top_emotions(detector, text)
        else:
            print(f'  {C.DIM}Texto muy corto o confianza insuficiente.{C.RESET}')

        print(f'  {C.DIM}latencia: {elapsed:.1f}ms{C.RESET}\n')


if __name__ == '__main__':
    main()
