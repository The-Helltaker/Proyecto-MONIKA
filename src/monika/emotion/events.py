"""Contrato común EmotionEvent (README §4.5).

Lo emiten el Emotion Tag Parser (source="assistant_tag") y los Módulos A
("user_text") y C ("user_voice"). Mismo esquema que el EmotionEvent de
`Modulo A/demo_emotion_detector.py`; unificar cuando el detector pase a src/.
"""
import time
from dataclasses import dataclass, field
from typing import Literal

Source = Literal['assistant_tag', 'user_text', 'user_voice']


@dataclass(frozen=True)
class EmotionEvent:
    emotion:      str
    confidence:   float              # para assistant_tag: intensidad del tag
    source:       Source
    timestamp_ms: float = field(default_factory=lambda: time.time() * 1000)

    def to_dict(self) -> dict:
        return {
            'emotion':      self.emotion,
            'confidence':   round(self.confidence, 4),
            'timestamp_ms': round(self.timestamp_ms, 2),
            'source':       self.source,
        }
