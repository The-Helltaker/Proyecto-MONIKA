"""TTS local con Piper (README §4.8).

Recibe los Segment del Emotion Tag Parser (una oración sin tags) y devuelve un WAV por segmento.
La emoción se expresa con la velocidad: tts.speed de config/emotions.json → length_scale = 1/speed.
Piper no controla el tono, así que tts.pitch se ignora. Sin red y sin escribir en disco.
Las voces se verifican por SHA-256 antes de cargarlas (misma regla que el LLM, README §4.6).
"""
import io
import json
import os
import threading
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, Mapping, Optional, Union

from ..llm.engine import verify_model_file

DEFAULT_CONFIG = Path(__file__).resolve().parents[3] / 'config' / 'tts.json'


@dataclass(frozen=True)
class TTSConfig:
    voices:         Mapping[str, str]              # idioma ('es', 'en') → ruta .onnx
    default_lang:   str = 'es'
    pinned_sha256:  Mapping[str, str] = field(default_factory=dict)
    require_pinned: bool = True
    min_speed:      float = 0.7
    max_speed:      float = 1.4

    @classmethod
    def load(cls, path: Union[str, Path, None] = None) -> 'TTSConfig':
        path = Path(path or os.environ.get('MONIKA_TTS_CONFIG') or DEFAULT_CONFIG)
        data = {k: v for k, v in json.loads(path.read_text(encoding='utf-8')).items() if not k.startswith('_')}
        return cls(**data)


def _load_piper(path: str):
    from piper import PiperVoice
    return PiperVoice.load(path)


class LocalTTS:
    def __init__(self, cfg: TTSConfig, loader: Callable[[str], object] = _load_piper):
        if cfg.default_lang not in cfg.voices:
            raise ValueError(f'default_lang "{cfg.default_lang}" no tiene voz en config/tts.json')
        self.cfg = cfg
        self._voices: Dict[str, object] = {}
        for lang, path in cfg.voices.items():
            if not Path(path).is_file():
                raise FileNotFoundError(f'No existe la voz de {lang}: {path}')
            verify_model_file(path, cfg.pinned_sha256, cfg.require_pinned)
            self._voices[lang] = loader(path)
        self._lock = threading.Lock()     # una síntesis a la vez por proceso

    @property
    def languages(self):
        return tuple(self._voices)

    def length_scale(self, tts: Optional[Mapping[str, float]]) -> float:
        speed = float((tts or {}).get('speed', 1.0) or 1.0)
        speed = min(self.cfg.max_speed, max(self.cfg.min_speed, speed))
        return round(1.0 / speed, 4)

    def synthesize(self, text: str, lang: Optional[str] = None,
                   tts: Optional[Mapping[str, float]] = None) -> bytes:
        """WAV (bytes) de una oración. lang desconocido o None → default_lang."""
        from piper import SynthesisConfig
        voice = self._voices.get(lang or '', self._voices[self.cfg.default_lang])
        buf = io.BytesIO()
        with self._lock, wave.open(buf, 'wb') as w:
            voice.synthesize_wav(text, w, syn_config=SynthesisConfig(length_scale=self.length_scale(tts)))
        return buf.getvalue()
