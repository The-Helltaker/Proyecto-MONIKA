"""Bloque del system prompt que enseña al LLM el formato de tags (README §4.5).

La lista de emociones se genera desde el repertorio; nunca se hardcodea en el prompt.
"""
from .repertoire import Repertoire

# Ejemplos few-shot (para LLMs pequeños). Se usa el primero cuyas emociones estén habilitadas.
_EXAMPLES = [
    (('joy', 'curiosity'),
     '<joy> ¡Claro que sí, me encanta la idea! <curiosity:0.7> ¿Para cuándo lo necesitas?'),
    (('sadness', 'optimism'),
     '<sadness:0.6> Lamento mucho que hayas tenido un día así. '
     '<optimism> Pero mañana podemos organizarlo juntos, paso a paso.'),
]


def build_emotion_instructions(rep: Repertoire) -> str:
    lines = [
        'Expresa tu emoción con tags al inicio de cada fragmento de tu respuesta: '
        '<emocion> o <emocion:intensidad>, con intensidad entre 0.0 y 1.0 (por defecto 1.0).',
        '',
        'Emociones disponibles (usa solo estas):',
    ]
    lines += [f'- {name}: {rep.get(name).description}' for name in rep.names]
    lines += [
        '',
        'Reglas:',
        '- Empieza siempre la respuesta con un tag.',
        '- Cambia de tag solo cuando cambie tu emoción, no en cada oración.',
        f'- Si ninguna emoción aplica, usa <{rep.default}>.',
        '- No uses tags dentro de llamadas a herramientas ni expliques los tags.',
    ]
    examples = [text for emos, text in _EXAMPLES if all(e in rep.names for e in emos)]
    if examples:
        lines += ['', 'Ejemplos:'] + [f'- {ex}' for ex in examples]
    return '\n'.join(lines)
