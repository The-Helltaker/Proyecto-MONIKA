"""Armado del prompt (README §4.6): personalidad + bloque de emociones + idioma del turno.

La emoción del usuario no se inyecta: el LLM la percibe del texto o del audio y la refleja en su
propia emoción y en lo que dice (README §4.5).
"""
from typing import Optional

from ..emotion.prompt import build_emotion_instructions
from ..emotion.repertoire import Repertoire

# Nombre del idioma en la forma en que se le indica al modelo (código ISO 639-1 → nombre).
LANGUAGE_NAMES = {'es': 'español', 'en': 'English'}

LANGUAGE_RULE = ('Cada mensaje del usuario indica su idioma como [idioma: …]. '
                 'Responde siempre en ese idioma, aunque estas instrucciones estén en español.')


def build_system_prompt(persona: str, rep: Repertoire) -> str:
    return f'{persona.strip()}\n{LANGUAGE_RULE}\n\n{build_emotion_instructions(rep)}'


def format_user_message(text: str, *, lang: Optional[str] = None) -> str:
    """Antepone el idioma del turno (la interfaz o un detector de idioma; con voz, ver README §4.7)."""
    if not lang:
        return text
    return '\n'.join([f'[idioma: {LANGUAGE_NAMES.get(lang, lang)}]'] + ([text] if text else []))
