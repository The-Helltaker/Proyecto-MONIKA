"""Contrato común EmotionEvent (README §4.5).

Lo emite el Emotion Tag Parser (source="assistant_tag"). "user_text" / "user_voice" quedan en el
contrato, pero hoy nada los emite: el Módulo A salió del flujo el 2026-10-16 y el tag <user:…>
se quitó el 2026-10-17 (README §4.5). Mismo esquema que el EmotionEvent de
`Modulo A/demo_emotion_detector.py`.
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
