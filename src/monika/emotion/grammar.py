"""Gramática GBNF que restringe la salida del LLM al formato de tags (README §4.5, §4.6).

Con la gramática, el muestreo de llama.cpp solo puede producir:
    <emocion[:intensidad]> texto (<emocion[:intensidad]> texto)*
con emociones del repertorio habilitado. Así el formato queda garantizado, no solo pedido.
Costo: el texto no puede contener "<" (se usa "menor que" en palabras).
"""
from .repertoire import Repertoire


def build_tag_grammar(rep: Repertoire) -> str:
    emotions = ' | '.join(f'"{name}"' for name in rep.names)
    return '\n'.join([
        'root ::= segment+',
        'segment ::= tag text',
        'tag ::= "<" emotion intensity? ">"',
        f'emotion ::= {emotions}',
        'intensity ::= ":" ( "0" ( "." [0-9] )? | "1" ( ".0" )? )',
        'text ::= [^<]+',
    ]) + '\n'
