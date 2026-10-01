"""Repertorio de emociones del asistente: config/emotions.json (README §4.5).

Fuente única de verdad: de aquí salen la lista del system prompt, los alias que
normaliza el Emotion Tag Parser, el preset del avatar y los parámetros del TTS.
Ruta configurable con MONIKA_EMOTIONS_CONFIG; por defecto <repo>/config/emotions.json.
"""
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Union

ENV_VAR = 'MONIKA_EMOTIONS_CONFIG'
DEFAULT_PATH = Path(__file__).resolve().parents[3] / 'config' / 'emotions.json'


@dataclass(frozen=True)
class EmotionSpec:
    name:        str
    description: str
    aliases:     tuple = ()
    avatar:      Optional[str] = None
    tts:         Dict[str, float] = field(default_factory=dict)
    enabled:     bool = True


class Repertoire:
    def __init__(self, emotions: List[EmotionSpec], default: str, min_hold_ms: int = 0):
        self._specs = {e.name: e for e in emotions}
        enabled = [e for e in emotions if e.enabled]
        if default not in {e.name for e in enabled}:
            raise ValueError(f'default "{default}" no es una emoción habilitada')
        self.default = default
        self.min_hold_ms = min_hold_ms

        # Solo las emociones habilitadas son resolubles; una deshabilitada (sin
        # assets de avatar/TTS) se trata igual que una desconocida.
        self._lookup: Dict[str, str] = {}
        for e in enabled:
            for key in (e.name, *e.aliases):
                key = key.lower()
                if key in self._lookup and self._lookup[key] != e.name:
                    raise ValueError(f'alias "{key}" asignado a '
                                     f'"{self._lookup[key]}" y "{e.name}"')
                self._lookup[key] = e.name

    @classmethod
    def load(cls, path: Union[str, Path, None] = None) -> 'Repertoire':
        path = Path(path or os.environ.get(ENV_VAR) or DEFAULT_PATH)
        data = json.loads(path.read_text(encoding='utf-8'))
        specs = [
            EmotionSpec(
                name=name,
                description=cfg['description'],
                aliases=tuple(cfg.get('aliases', ())),
                avatar=cfg.get('avatar'),
                tts=dict(cfg.get('tts', {})),
                enabled=cfg.get('enabled', True),
            )
            for name, cfg in data['emotions'].items()
        ]
        return cls(specs, default=data['default'], min_hold_ms=data.get('min_hold_ms', 0))

    @property
    def names(self) -> List[str]:
        """Emociones habilitadas, en el orden del archivo."""
        return [n for n, e in self._specs.items() if e.enabled]

    def get(self, name: str) -> EmotionSpec:
        return self._specs[name]

    def resolve(self, raw: str) -> Optional[str]:
        """Nombre canónico de una emoción o alias; None si no existe o está deshabilitada."""
        return self._lookup.get(raw.strip().lower())
