"""Armado del prompt (README §4.6): personalidad + bloque de emociones + emoción del usuario."""
from typing import Optional

from ..emotion.events import EmotionEvent
from ..emotion.prompt import build_emotion_instructions
from ..emotion.repertoire import Repertoire

CONFIDENCE_FLOOR = 0.65   # mismo gate que el Módulo A (README §4.1)


def build_system_prompt(persona: str, rep: Repertoire) -> str:
    return f'{persona.strip()}\n\n{build_emotion_instructions(rep)}'


def format_user_message(text: str, user_emotion: Optional[EmotionEvent] = None,
                        floor: float = CONFIDENCE_FLOOR, neutral: str = 'neutral') -> str:
    """Agrega la emoción del usuario solo si pasa el gate (conf ≥ floor y no neutral)."""
    if (user_emotion is None or user_emotion.emotion == neutral
            or user_emotion.confidence < floor):
        return text
    return f'[emoción del usuario: {user_emotion.emotion} ({user_emotion.confidence:.2f})]\n{text}'
