"""LLM local dentro del proceso con llama-cpp-python (README §4.6).

Sin servidor ni puertos: el modelo GGUF se carga en el mismo proceso que MONIKA.
Config: config/llm.json, sobrescribible con MONIKA_LLM_CONFIG / MONIKA_LLM_MODEL_PATH.
"""
import json
import os
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Optional, Union

from ..emotion.grammar import build_tag_grammar
from ..emotion.repertoire import Repertoire

DEFAULT_CONFIG = Path(__file__).resolve().parents[3] / 'config' / 'llm.json'
Messages = List[Dict[str, str]]


@dataclass(frozen=True)
class LLMConfig:
    model_path:   str
    n_gpu_layers: int = -1        # -1 = todas las capas en GPU
    n_ctx:        int = 4096
    temperature:  float = 0.7
    max_tokens:   int = 400
    use_grammar:  bool = True     # restringe la salida al formato de tags (GBNF)
    seed:         int = 42
    warmup:       bool = True     # compila los shaders de GPU al cargar, no en el 1er mensaje
    persona:      str = ''

    @classmethod
    def load(cls, path: Union[str, Path, None] = None) -> 'LLMConfig':
        path = Path(path or os.environ.get('MONIKA_LLM_CONFIG') or DEFAULT_CONFIG)
        data = {k: v for k, v in json.loads(path.read_text(encoding='utf-8')).items()
                if not k.startswith('_')}
        cfg = cls(**data)
        return replace(cfg, model_path=os.environ.get('MONIKA_LLM_MODEL_PATH', cfg.model_path))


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


class LlamaCppBackend:
    """Envoltorio mínimo sobre llama_cpp.Llama (se importa solo al usarlo)."""

    def __init__(self, cfg: LLMConfig):
        from llama_cpp import Llama, LlamaGrammar
        self._grammar_cls = LlamaGrammar
        self._grammars: Dict[str, object] = {}
        self._llama = Llama(model_path=cfg.model_path, n_gpu_layers=cfg.n_gpu_layers,
                            n_ctx=cfg.n_ctx, seed=cfg.seed, verbose=False)

    def chat_stream(self, messages: Messages, grammar: Optional[str],
                    temperature: float, max_tokens: int) -> Iterator[str]:
        compiled = None
        if grammar is not None:
            if grammar not in self._grammars:
                self._grammars[grammar] = self._grammar_cls.from_string(grammar, verbose=False)
            compiled = self._grammars[grammar]
        for chunk in self._llama.create_chat_completion(
                messages=messages, stream=True, grammar=compiled,
                temperature=temperature, max_tokens=max_tokens):
            yield (chunk['choices'][0].get('delta') or {}).get('content') or ''


class LocalLLM:
    def __init__(self, cfg: LLMConfig, rep: Repertoire,
                 backend_factory: Callable[[LLMConfig], object] = LlamaCppBackend):
        if not cfg.model_path:
            raise ValueError('Falta el modelo: define "model_path" en config/llm.json '
                             'o MONIKA_LLM_MODEL_PATH')
        if not Path(cfg.model_path).is_file():
            raise FileNotFoundError(f'No existe el modelo GGUF: {cfg.model_path}')
        self.cfg = cfg
        self.grammar = build_tag_grammar(rep) if cfg.use_grammar else None
        self._backend = backend_factory(cfg)
        self.warmup_ms = self._warmup() if cfg.warmup else 0.0

    def _warmup(self) -> float:
        """Generación mínima con la misma gramática: el backend de GPU (p. ej. Vulkan) compila
        sus shaders en el primer uso; así ese costo se paga al arrancar y no en el primer mensaje."""
        t0 = time.perf_counter()
        for _ in self._backend.chat_stream([{'role': 'user', 'content': 'hola'}], self.grammar, 0.0, 4):
            pass
        return (time.perf_counter() - t0) * 1000

    def stream(self, messages: Messages) -> Iterator[str]:
        """Fragmentos de texto de la respuesta, sin bloques <think>."""
        think = ThinkFilter()
        for piece in self._backend.chat_stream(messages, self.grammar,
                                               self.cfg.temperature, self.cfg.max_tokens):
            piece = think.feed(piece)
            if piece:
                yield piece
        rest = think.finish()
        if rest:
            yield rest
