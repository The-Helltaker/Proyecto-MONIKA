"""TTS local (README §4.8): Piper en este proceso y, como opción, Kokoro o Chatterbox en un proceso aparte.

Recibe los Segment del Emotion Tag Parser (una oración sin tags) y devuelve un WAV por segmento.
La emoción se expresa con la velocidad: tts.speed de config/emotions.json → length_scale = 1/speed.
Piper no controla el tono, así que tts.pitch se ignora. Sin red y sin escribir en disco.
Las voces se verifican por SHA-256 antes de cargarlas (misma regla que el LLM, README §4.6).
Chatterbox no usa la velocidad: expresa la emoción con su «exaggeration» (EXAGGERATION, escalada por la intensidad).
"""
import base64
import io
import json
import os
import subprocess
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
    default_voice:  str = ''
    voice_options:  Mapping[str, Mapping] = field(default_factory=dict)   # id → {label, engine, …}
    external:       Mapping[str, str] = field(default_factory=dict)       # intérprete y rutas del proceso externo

    @classmethod
    def load(cls, path: Union[str, Path, None] = None) -> 'TTSConfig':
        path = Path(path or os.environ.get('MONIKA_TTS_CONFIG') or DEFAULT_CONFIG)
        data = {k: v for k, v in json.loads(path.read_text(encoding='utf-8')).items() if not k.startswith('_')}
        return cls(**data)


# Intensidad expresiva de Chatterbox por emoción (0.5 = neutra); se escala con la intensidad del tag.
EXAGGERATION = {'neutral': 0.45, 'joy': 0.75, 'love': 0.6, 'admiration': 0.65, 'optimism': 0.6, 'curiosity': 0.6,
                'sadness': 0.4, 'anger': 0.85, 'disgust': 0.65, 'fear': 0.7}


def exaggeration(emotion: Optional[str], intensity: float = 1.0) -> float:
    base = EXAGGERATION.get(emotion or 'neutral', 0.5)
    return round(0.5 + (base - 0.5) * max(0.0, min(1.0, intensity)), 3)


class ExternalVoices:
    """Cliente del proceso de voz externo (worker.py): se arranca la primera vez y se reutiliza."""

    def __init__(self, ext: Mapping[str, str]):
        self.ext = ext
        self.proc = None
        self.n = 0

    def _start(self):
        env = {'PATH': os.environ.get('PATH', ''), 'HOME': os.environ.get('HOME', ''),
               'PYTHONPATH': self.ext['pythonpath'], 'HF_HOME': self.ext['hf_home'], 'HF_HUB_OFFLINE': '1',
               'TRANSFORMERS_OFFLINE': '1', 'PYTHONDONTWRITEBYTECODE': '1', 'TOKENIZERS_PARALLELISM': 'false',
               'MONIKA_TTS_WORKER_CFG': json.dumps({k: v for k, v in self.ext.items() if not k.startswith('_')})}
        self.proc = subprocess.Popen([self.ext['python'], '-s', str(Path(__file__).with_name('worker.py'))],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     text=True, bufsize=1, env=env)
        if json.loads(self.proc.stdout.readline() or '{}').get('ready') is not True:
            raise RuntimeError('el proceso de voz externo no arrancó')

    def synthesize(self, **req) -> bytes:
        if self.proc is None or self.proc.poll() is not None:
            self._start()
        self.n += 1
        self.proc.stdin.write(json.dumps({'id': self.n, **req}) + '\n')
        self.proc.stdin.flush()
        out = json.loads(self.proc.stdout.readline() or '{"ok": false, "error": "el proceso de voz se cerró"}')
        if not out.get('ok'):
            raise RuntimeError(f'voz externa: {out.get("error")}')
        return base64.b64decode(out['wav'])

    def close(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()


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
        self._piper_cache: Dict[str, object] = {}   # ruta → voz Piper de voice_options
        self._loader = loader
        self._external: Optional[ExternalVoices] = None
        self._verified: set = set()

    @property
    def voice_ids(self):
        return tuple(self.cfg.voice_options)

    def _verify(self, path: str):
        if path not in self._verified:
            if not Path(path).is_file():
                raise FileNotFoundError(f'No existe: {path}')
            verify_model_file(path, self.cfg.pinned_sha256, self.cfg.require_pinned)
            self._verified.add(path)

    def _piper(self, path: str):
        if path not in self._piper_cache:
            self._verify(path)
            self._piper_cache[path] = self._loader(path)
        return self._piper_cache[path]

    def _ext(self, engine: str):
        ext = self.cfg.external
        if engine == 'kokoro':
            files = [ext['kokoro_model'], ext['kokoro_voices']]
        else:
            d = Path(ext['chatterbox_dir'])
            files = [str(d / n) for n in ('conds.pt', 's3gen.pt', 't3_mtl23ls_v2.safetensors', 've.pt',
                                          'grapheme_mtl_merged_expanded_v1.json', 'Cangjie5_TC.json')]
        for f in files:
            self._verify(f)
        if self._external is None:
            self._external = ExternalVoices(ext)
        return self._external

    def close(self):
        if self._external:
            self._external.close()

    @property
    def languages(self):
        return tuple(self._voices)

    def length_scale(self, tts: Optional[Mapping[str, float]]) -> float:
        speed = float((tts or {}).get('speed', 1.0) or 1.0)
        speed = min(self.cfg.max_speed, max(self.cfg.min_speed, speed))
        return round(1.0 / speed, 4)

    def synthesize(self, text: str, lang: Optional[str] = None, tts: Optional[Mapping[str, float]] = None,
                   voice: Optional[str] = None, emotion: Optional[str] = None, intensity: float = 1.0) -> bytes:
        """WAV (bytes) de una oración. lang desconocido o None → default_lang. voice: id de voice_options
        (None o desconocido → la voz por defecto de 'voices')."""
        opt = self.cfg.voice_options.get(voice or '')
        lang = lang if lang in ('es', 'en') else self.cfg.default_lang
        with self._lock:
            if opt and opt['engine'] in ('kokoro', 'chatterbox'):
                return self._ext(opt['engine']).synthesize(
                    engine=opt['engine'], text=text, lang=lang, voice=opt.get(lang), ref=opt.get('ref'),
                    speed=1.0 / self.length_scale(tts), exaggeration=exaggeration(emotion, intensity))
            from piper import SynthesisConfig
            pv = self._piper(opt[lang]) if opt and opt.get(lang) else self._voices.get(lang, self._voices[self.cfg.default_lang])
            buf = io.BytesIO()
            with wave.open(buf, 'wb') as w:
                pv.synthesize_wav(text, w, syn_config=SynthesisConfig(length_scale=self.length_scale(tts)))
            return buf.getvalue()
