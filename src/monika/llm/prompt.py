"""Armado del prompt (README §4.6): personalidad + bloque de emociones + contexto del usuario."""
from typing import Optional

from ..emotion.events import EmotionEvent
from ..emotion.prompt import build_emotion_instructions
from ..emotion.repertoire import Repertoire

CONFIDENCE_FLOOR = 0.65   # mismo gate que el Módulo A (README §4.1)

# Nombre del idioma en la forma en que se le indica al modelo (código ISO 639-1 → nombre).
LANGUAGE_NAMES = {'es': 'español', 'en': 'English'}

LANGUAGE_RULE = ('Cada mensaje del usuario indica su idioma como [idioma: …]. '
                 'Responde siempre en ese idioma, aunque estas instrucciones estén en español.')


def build_system_prompt(persona: str, rep: Repertoire) -> str:
    return f'{persona.strip()}\n{LANGUAGE_RULE}\n\n{build_emotion_instructions(rep)}'


def format_user_message(text: str, user_emotion: Optional[EmotionEvent] = None,
                        lang: Optional[str] = None,
                        floor: float = CONFIDENCE_FLOOR, neutral: str = 'neutral') -> str:
    """Antepone el contexto del turno: idioma del usuario (p. ej. el que detecta el STT) y su
    emoción, esta solo si pasa el gate (conf ≥ floor y no neutral)."""
    lines = []
    if lang:
        lines.append(f'[idioma: {LANGUAGE_NAMES.get(lang, lang)}]')
    if (user_emotion is not None and user_emotion.emotion != neutral
            and user_emotion.confidence >= floor):
        lines.append(f'[emoción del usuario: {user_emotion.emotion} ({user_emotion.confidence:.2f})]')
    return '\n'.join(lines + [text])
