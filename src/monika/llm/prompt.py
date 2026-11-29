"""Armado del prompt (README §4.6): personalidad + bloque de emociones + idioma del turno.

La emoción del usuario no se inyecta: el LLM la percibe del texto o del audio y la refleja en su
propia emoción y en lo que dice (README §4.5).
"""
import re
from typing import Optional

from ..emotion.prompt import build_emotion_instructions
from ..emotion.repertoire import Repertoire

# Nombre del idioma en la forma en que se le indica al modelo (código ISO 639-1 → nombre).
LANGUAGE_NAMES = {'es': 'español', 'en': 'English'}

LANGUAGE_RULE = ('Cada mensaje del usuario indica su idioma como [idioma: …]. '
                 'Responde siempre en ese idioma, aunque estas instrucciones estén en español.')


# Voz sin texto (README §4.7, medido con evals/voice_real/): sin marca, la voz en inglés recibe respuesta en
# español el 93% de las veces. El LLM identifica el idioma del audio en una llamada corta y el turno lleva la
# marca más esta instrucción en el idioma del usuario: 100% en inglés y en español.
LANGUAGE_ID_PROMPT = ('Identify the language the user speaks in the audio. '
                      'Answer with only the code: en for English, es for Spanish.')
LANGUAGE_REMINDERS = {'en': 'Reply in English.', 'es': 'Responde en español.'}
_LANG_CODE_RE = re.compile(r'\b(en|es)\b')


def parse_language_code(text: str) -> Optional[str]:
    """'en' o 'es' de la respuesta a LANGUAGE_ID_PROMPT; None si no hay un código reconocible."""
    m = _LANG_CODE_RE.search(text.lower())
    return m.group(1) if m else None


def build_system_prompt(persona: str, rep: Repertoire) -> str:
    return f'{persona.strip()}\n{LANGUAGE_RULE}\n\n{build_emotion_instructions(rep)}'


def format_user_message(text: str, *, lang: Optional[str] = None, remind: bool = False) -> str:
    """Antepone el idioma del turno (la interfaz o un detector de idioma). Con remind=True agrega la
    instrucción en ese idioma (LANGUAGE_REMINDERS): es lo que necesita un turno de solo voz (README §4.7)."""
    if not lang:
        return text
    head = [f'[idioma: {LANGUAGE_NAMES.get(lang, lang)}]']
    if remind and lang in LANGUAGE_REMINDERS:
        head.append(LANGUAGE_REMINDERS[lang])
    return '\n'.join(head + ([text] if text else []))
