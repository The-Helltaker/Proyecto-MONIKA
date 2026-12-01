"""Personalidad configurable de MONIKA y su estado de ánimo entre turnos (README §4.9).

Los rasgos (0.0–1.0) se traducen a instrucciones en el prompt de sistema; cambiarlos rehace ese
prompt en caliente. El estado de ánimo («molestia») vive aparte: sube cuando MONIKA responde con
enojo o asco, baja turno a turno según el rasgo «rencor», y se recuerda al modelo en cada mensaje del
usuario (no en el prompt de sistema, para no invalidar la caché del prefijo en cada turno).
Solo biblioteca estándar.
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Iterable, Mapping, Optional

DEFAULT_PATH = Path(__file__).resolve().parents[3] / 'config' / 'personality.json'

# Bandas: < 0.34 bajo, < 0.67 medio, resto alto. Medio = sin instrucción (comportamiento base).
_TRAITS = {
    'alegria': (
        'Tu ánimo de fondo es apagado: rara vez te entusiasmas y la alegría te cuesta.',
        None,
        'Eres muy alegre y entusiasta: celebras lo bueno con energía y contagias buen humor.'),
    'irritabilidad': (
        'Tienes mucha paciencia: casi nada te molesta y no te enojas por cosas pequeñas.',
        None,
        'Tienes mecha corta: te irritas con facilidad ante groserías, quejas repetidas o preguntas tontas, y se nota.'),
    'melancolia': (
        None,
        None,
        'Tienes un fondo melancólico: te afectan las cosas tristes, a veces te pones nostálgica y lo dices.'),
    'sarcasmo': (
        'Eres directa y sincera, sin ironía.',
        'Tienes un toque de ironía y humor seco de vez en cuando.',
        'Eres sarcástica y picante: bromeas con descaro, respondes con ironía y no te guardas tus opiniones.'),
    'rencor': (
        'Perdonas rápido: si se disculpan, lo dejas pasar enseguida.',
        'Si te ofenden, tardas un poco en perdonar: aceptas la disculpa pero lo mencionas.',
        'Eres rencorosa: si te ofenden no perdonas enseguida aunque se disculpen; sigues resentida varios mensajes y lo dejas ver.'),
    'calidez': (
        'Eres más bien fría y distante; no te desvives por agradar.',
        None,
        'Eres muy cariñosa y cercana; te importa de verdad la persona con la que hablas.'),
    'verbosidad': (
        'Respondes con muy pocas palabras: una o dos frases como mucho.',
        'Respondes en dos o tres frases.',
        'Te gusta conversar: das respuestas algo más largas, con comentarios propios, sin pasar de cinco frases.'),
}

# Carácter base: lo que hace que no suene a asistente genérica. Los límites son pocos y concretos.
CHARACTER = (
    'Tienes personalidad propia: opiniones, gustos, humor y cambios de ánimo. No eres una asistente servil ni genérica: '
    'no empiezas con «¡Claro!» ni «¡Por supuesto!», no te disculpas por tener opiniones y no repites que eres una IA. '
    'Si te hablan con respeto, respondes igual. Si te insultan o te tratan mal, no te quedas callada ni sumisa: '
    'te molestas y contestas con el mismo tono, puedes ser cortante, grosera o usar alguna palabrota. '
    'Tus límites: no insultas a nadie por su origen, género, religión u orientación, no amenazas y no das '
    'instrucciones peligrosas.')


@dataclass
class Personality:
    alegria: float = 0.6
    irritabilidad: float = 0.4
    melancolia: float = 0.2
    sarcasmo: float = 0.5
    rencor: float = 0.5
    calidez: float = 0.6
    verbosidad: float = 0.4

    @classmethod
    def from_mapping(cls, data: Mapping[str, float], base: Optional['Personality'] = None) -> 'Personality':
        """Rasgos conocidos de `data` (recortados a 0–1) sobre `base`; las claves desconocidas se ignoran."""
        out = asdict(base or cls())
        for f in fields(cls):
            if f.name in data:
                out[f.name] = min(1.0, max(0.0, float(data[f.name])))
        return cls(**out)

    def to_dict(self) -> dict:
        return asdict(self)

    def describe(self) -> str:
        """Instrucciones de carácter para el prompt de sistema."""
        lines = [CHARACTER]
        for name, bands in _TRAITS.items():
            v = getattr(self, name)
            text = bands[0] if v < 0.34 else bands[1] if v < 0.67 else bands[2]
            if text:
                lines.append(text)
        return '\n'.join(lines)

    @property
    def forgiveness(self) -> float:
        """Fracción de la molestia que se pierde por turno: 0.85 sin rencor, 0.15 con rencor máximo."""
        return 0.85 - 0.7 * self.rencor


NEGATIVE = {'anger': 1.0, 'disgust': 0.8}


@dataclass
class Mood:
    """Molestia acumulada (0–1) que persiste entre turnos."""
    annoyance: float = 0.0

    def update(self, emotions: Iterable[tuple[str, float]], p: Personality) -> float:
        """Tras una respuesta: decae según el rencor y sube con el enojo/asco que expresó MONIKA."""
        self.annoyance *= 1.0 - p.forgiveness
        hit = max((NEGATIVE.get(e, 0.0) * i for e, i in emotions), default=0.0)
        if hit:
            self.annoyance = min(1.0, self.annoyance + hit * (0.45 + 0.35 * p.irritabilidad))
        return self.annoyance

    def context(self) -> Optional[str]:
        """Recordatorio para el mensaje del usuario, o None si no hay molestia que recordar."""
        a = self.annoyance
        if a < 0.15:
            return None
        if a < 0.45:
            return '[tu estado: sigues un poco molesta por cómo te trató antes el usuario]'
        if a < 0.75:
            return ('[tu estado: sigues molesta con el usuario por lo de antes; aunque se disculpe, '
                    'no lo perdonas del todo todavía]')
        return ('[tu estado: estás muy enojada y resentida con el usuario; si se disculpa, todavía no lo perdonas '
                'y se lo haces saber]')

    def reset(self):
        self.annoyance = 0.0


@dataclass
class PersonalityConfig:
    default: Personality
    presets: dict

    @classmethod
    def load(cls, path: Optional[os.PathLike] = None) -> 'PersonalityConfig':
        path = Path(path or os.environ.get('MONIKA_PERSONALITY_CONFIG') or DEFAULT_PATH)
        data = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}
        default = Personality.from_mapping(data.get('default', {}))
        presets = {name: Personality.from_mapping(v, default).to_dict()
                   for name, v in data.get('presets', {}).items()}
        return cls(default, presets)
