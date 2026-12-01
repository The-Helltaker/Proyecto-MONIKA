"""Armado del prompt (README §4.6): personalidad + bloque de emociones + idioma del turno.

La emoción del usuario no se inyecta: el LLM la percibe del texto o del audio y la refleja en su
propia emoción y en lo que dice (README §4.5).
"""
import re
from typing import Optional, Sequence

from ..emotion.prompt import build_emotion_instructions
from ..emotion.repertoire import Repertoire
from .personality import Mood, Personality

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


# Herramientas (README §4.10): una llamada corta, con gramática fija, decide si el turno necesita internet.
TOOL_ROUTER_PROMPT = (
    'Decide si para responder el último mensaje del usuario hace falta consultar internet. Herramientas:\n'
    '- clima: tiempo actual o pronóstico. q = ciudad, o vacío si es donde está el usuario.\n'
    '- noticias: titulares de hoy. q = tema (por ejemplo tecnología, deportes).\n'
    '- buscar: datos de una persona, lugar, cosa o tema que tal vez no sepas o hayan cambiado. q = términos cortos.\n'
    '- ubicacion: dónde estamos o en qué ciudad está el usuario.\n'
    '- ninguna: charla, opiniones, sentimientos, la hora o la fecha, o algo que ya sabes.\n'
    'Responde solo «ninguna» o «herramienta|q», por ejemplo «clima|Tokio» o «ubicacion|».')
# Formato mínimo (pocos tokens = router más rápido): «ninguna» o «herramienta|consulta».
TOOL_ROUTER_GRAMMAR = r'''root ::= "ninguna" | tool "|" q
tool ::= "clima" | "noticias" | "buscar" | "ubicacion"
q ::= qc{0,80}
qc ::= [^|\x00-\x1f]
'''
ROUTER_TOOLS = ('clima', 'noticias', 'buscar', 'ubicacion')


def parse_tool_choice(text: str) -> tuple:
    """(herramienta, consulta) de la salida del router; ('ninguna', '') si no se entiende."""
    tool, _, q = text.strip().partition('|')
    tool = tool.strip()
    return (tool, q.strip()) if tool in ROUTER_TOOLS else ('ninguna', '')


def parse_language_code(text: str) -> Optional[str]:
    """'en' o 'es' de la respuesta a LANGUAGE_ID_PROMPT; None si no hay un código reconocible."""
    m = _LANG_CODE_RE.search(text.lower())
    return m.group(1) if m else None


def build_system_prompt(persona: str, rep: Repertoire, personality: Optional[Personality] = None) -> str:
    """Persona + carácter configurable (README §4.9, si se da) + regla de idioma + bloque de emociones."""
    character = f'\n{personality.describe()}' if personality else ''
    return f'{persona.strip()}{character}\n{LANGUAGE_RULE}\n\n{build_emotion_instructions(rep)}'


def format_user_message(text: str, *, lang: Optional[str] = None, remind: bool = False,
                        mood: Optional[Mood] = None, context: Sequence[str] = ()) -> str:
    """Antepone el idioma del turno (la interfaz o un detector de idioma). Con remind=True agrega la
    instrucción en ese idioma (LANGUAGE_REMINDERS): es lo que necesita un turno de solo voz (README §4.7).
    Con `mood`, el recordatorio del estado de ánimo de MONIKA si sigue molesta (README §4.9); `context`, líneas
    extra del turno como la hora local o datos de herramientas (README §4.10)."""
    head = [f'[idioma: {LANGUAGE_NAMES.get(lang, lang)}]'] if lang else []
    if lang and remind and lang in LANGUAGE_REMINDERS:
        head.append(LANGUAGE_REMINDERS[lang])
    if mood and (ctx := mood.context()):
        head.append(ctx)
    head += [c for c in context if c]
    if not head:
        return text
    return '\n'.join(head + ([text] if text else []))
