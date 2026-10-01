"""Emotion Tag Parser: separa los tags de emoción del stream del LLM (README §4.5).

Entrada: tokens del LLM con tags inline, p. ej. "<joy> ¡Claro! <curiosity:0.6> ¿Para qué?".
Salidas, en orden:
  - EmotionEvent(source="assistant_tag") al inicio del turno y en cada cambio de emoción
    → Avatar Controller (se emite antes que el texto, para que reaccione primero).
  - Segment(text, emotion, intensity) por fragmento de texto limpio → TTS. Un segmento
    se corta en cada tag y en cada fin de oración, para que el TTS arranque sin esperar.

Determinista y sin dependencias. Un tag es "<" + letra + [A-Za-z0-9_:.]* + ">", de hasta
`max_tag_len` caracteres; cualquier otra cosa tras "<" (p. ej. "x < 5") es texto normal.
Los tags desconocidos o deshabilitados se resuelven a la emoción por defecto y se registran.
"""
import logging
from dataclasses import dataclass
from typing import Callable, List, Optional, Union

from .events import EmotionEvent
from .repertoire import Repertoire

log = logging.getLogger(__name__)

SENTENCE_END = '.!?…'
TAG_CHARS = set('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_:.')


@dataclass(frozen=True)
class Segment:
    text:      str
    emotion:   str
    intensity: float


Output = Union[EmotionEvent, Segment]


class EmotionTagParser:
    def __init__(self, repertoire: Repertoire, max_tag_len: int = 32):
        self.rep = repertoire
        self.max_tag_len = max_tag_len
        self.unknown_tags: List[str] = []
        self._on_event: List[Callable[[EmotionEvent], None]] = []
        self._on_segment: List[Callable[[Segment], None]] = []
        self._reset_turn()

    # ── API ──────────────────────────────────────────────────────────────────
    def on_emotion(self, callback: Callable[[EmotionEvent], None]):
        self._on_event.append(callback)

    def on_segment(self, callback: Callable[[Segment], None]):
        self._on_segment.append(callback)

    def feed(self, chunk: str) -> List[Output]:
        """Procesa un chunk del stream; devuelve (y notifica) lo que haya quedado listo."""
        out: List[Output] = []
        for ch in chunk:
            self._feed_char(ch, out)
        return self._dispatch(out)

    def finish(self) -> List[Output]:
        """Fin del turno del LLM: vacía lo pendiente y reinicia el estado para el siguiente."""
        out: List[Output] = []
        if self._tag is not None:              # tag sin cerrar → era texto
            self._text += '<' + self._tag
            self._tag = None
        self._flush_text(out)
        self._reset_turn()
        return self._dispatch(out)

    # ── internos ─────────────────────────────────────────────────────────────
    def _reset_turn(self):
        self._emotion = self.rep.default
        self._intensity = 1.0
        self._announced = False
        self._text = ''
        self._tag: Optional[str] = None        # contenido del tag en captura (sin "<")
        self._pending_end = False              # vimos fin de oración, falta un espacio

    def _feed_char(self, ch: str, out: List[Output]):
        if self._tag is not None:
            if ch == '>' and self._tag:
                self._apply_tag(self._tag, out)
                self._tag = None
                return
            valid = (ch.isalpha() if not self._tag else ch in TAG_CHARS)
            if valid and len(self._tag) < self.max_tag_len:
                self._tag += ch
                return
            # no era un tag: lo capturado vuelve a ser texto y se reprocesa este carácter
            self._text += '<' + self._tag
            self._tag = None
        if ch == '<':
            self._tag = ''
            return
        self._append_text(ch, out)

    def _append_text(self, ch: str, out: List[Output]):
        if self._pending_end and ch.isspace():
            self._flush_text(out)
            self._pending_end = False
        self._text += ch
        if ch == '\n':
            self._flush_text(out)
        elif ch in SENTENCE_END:
            self._pending_end = True
        elif not ch.isspace():
            self._pending_end = False          # "3.1", "Sr.X": no era fin de oración

    def _apply_tag(self, content: str, out: List[Output]):
        name, _, raw_int = content.partition(':')
        emotion = self.rep.resolve(name)
        if emotion is None:
            log.warning('tag de emoción desconocido: <%s> → %s', content, self.rep.default)
            self.unknown_tags.append(content)
            emotion = self.rep.default
        try:
            intensity = min(1.0, max(0.0, float(raw_int))) if raw_int else 1.0
        except ValueError:
            intensity = 1.0
        self._flush_text(out)                  # el texto previo conserva su emoción
        self._pending_end = False
        if not self._announced or (emotion, intensity) != (self._emotion, self._intensity):
            self._emotion, self._intensity = emotion, intensity
            self._announce(out)

    def _announce(self, out: List[Output]):
        out.append(EmotionEvent(self._emotion, self._intensity, 'assistant_tag'))
        self._announced = True

    def _flush_text(self, out: List[Output]):
        text = self._text.strip()
        self._text = ''
        if not text:
            return
        if not self._announced:                # respuesta sin tag inicial → default
            self._announce(out)
        out.append(Segment(text, self._emotion, self._intensity))

    def _dispatch(self, out: List[Output]) -> List[Output]:
        for item in out:
            for cb in (self._on_event if isinstance(item, EmotionEvent) else self._on_segment):
                cb(item)
        return out
