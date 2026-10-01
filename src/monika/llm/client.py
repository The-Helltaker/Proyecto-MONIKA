"""Cliente de streaming para servidores con API compatible con OpenAI (README §4.6).

Sirve igual para ollama, llama.cpp server y LM Studio. Solo stdlib.
Config: config/llm.json, sobrescribible con MONIKA_LLM_CONFIG / MONIKA_LLM_URL / MONIKA_LLM_MODEL.
"""
import json
import os
import urllib.request
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Union

DEFAULT_CONFIG = Path(__file__).resolve().parents[3] / 'config' / 'llm.json'


@dataclass(frozen=True)
class LLMConfig:
    base_url:    str
    model:       str
    temperature: float = 0.7
    max_tokens:  int = 400
    timeout_s:   float = 120
    persona:     str = ''
    extra:       Dict = field(default_factory=dict)   # campos extra del request (p. ej. "think": false)

    @classmethod
    def load(cls, path: Union[str, Path, None] = None) -> 'LLMConfig':
        path = Path(path or os.environ.get('MONIKA_LLM_CONFIG') or DEFAULT_CONFIG)
        data = {k: v for k, v in json.loads(path.read_text(encoding='utf-8')).items()
                if not k.startswith('_')}
        cfg = cls(**data)
        return replace(cfg,
                       base_url=os.environ.get('MONIKA_LLM_URL', cfg.base_url),
                       model=os.environ.get('MONIKA_LLM_MODEL', cfg.model))


class ThinkFilter:
    """Elimina bloques <think>…</think> de un stream, aunque las etiquetas lleguen partidas."""
    OPEN, CLOSE = '<think>', '</think>'

    def __init__(self):
        self._inside = False
        self._pending = ''

    def feed(self, chunk: str) -> str:
        text, out = self._pending + chunk, []
        self._pending = ''
        while text:
            tag = self.CLOSE if self._inside else self.OPEN
            i = text.find(tag)
            if i != -1:
                if not self._inside:
                    out.append(text[:i])
                text = text[i + len(tag):]
                self._inside = not self._inside
                continue
            # retener un posible prefijo de la etiqueta al final del chunk
            keep = next((k for k in range(min(len(tag) - 1, len(text)), 0, -1)
                         if tag.startswith(text[-k:])), 0)
            if not self._inside:
                out.append(text[:len(text) - keep])
            self._pending = text[len(text) - keep:] if keep else ''
            break
        return ''.join(out)

    def finish(self) -> str:
        rest, self._pending = ('' if self._inside else self._pending), ''
        self._inside = False
        return rest


class ChatClient:
    def __init__(self, config: Optional[LLMConfig] = None):
        self.cfg = config or LLMConfig.load()
        if not self.cfg.model:
            raise ValueError('Falta el modelo: define "model" en config/llm.json o MONIKA_LLM_MODEL')

    def stream(self, messages: List[Dict[str, str]]) -> Iterator[str]:
        """Devuelve los fragmentos de texto de la respuesta, sin bloques <think>."""
        body = {
            'model': self.cfg.model, 'messages': messages, 'stream': True,
            'temperature': self.cfg.temperature, 'max_tokens': self.cfg.max_tokens,
            **self.cfg.extra,
        }
        req = urllib.request.Request(
            self.cfg.base_url.rstrip('/') + '/chat/completions',
            data=json.dumps(body).encode('utf-8'),
            headers={'Content-Type': 'application/json'},
        )
        think = ThinkFilter()
        with urllib.request.urlopen(req, timeout=self.cfg.timeout_s) as resp:
            for raw in resp:
                line = raw.decode('utf-8').strip()
                if not line.startswith('data:'):
                    continue
                data = line[5:].strip()
                if data == '[DONE]':
                    break
                choices = json.loads(data).get('choices') or [{}]
                piece = (choices[0].get('delta') or {}).get('content') or ''  # reasoning_content se ignora
                piece = think.feed(piece)
                if piece:
                    yield piece
        rest = think.finish()
        if rest:
            yield rest
