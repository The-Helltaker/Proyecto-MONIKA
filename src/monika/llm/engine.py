"""LLM local dentro del proceso con llama-cpp-python (README §4.6).

Sin servidor ni puertos: el modelo GGUF se carga en el mismo proceso que MONIKA.
Con `mmproj_path` acepta además imagen y audio en el mensaje del usuario (README §4.7).
Config: config/llm.json, sobrescribible con MONIKA_LLM_CONFIG / MONIKA_LLM_MODEL_PATH /
MONIKA_LLM_MMPROJ_PATH.
"""
import atexit
import hashlib
import json
import os
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Mapping, Optional, Union

from ..emotion.grammar import build_tag_grammar
from ..emotion.repertoire import Repertoire
from .media import warmup_parts
from .prompt import (LANGUAGE_ID_PROMPT, TOOL_ROUTER_GRAMMAR, TOOL_ROUTER_PROMPT, parse_language_code,
                     parse_tool_choice)

DEFAULT_CONFIG = Path(__file__).resolve().parents[3] / 'config' / 'llm.json'
Messages = List[Dict[str, object]]   # content: str, o lista de partes (media.user_content)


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
    mmproj_path:  str = ''        # proyector multimodal (.gguf); vacío = solo texto
    flash_attn:   bool = True     # requerido por el encoder de visión (sin él: OOM de 2.35 GB)
    # Integridad (README §4.6, condición C1 del Artifact 3): SHA-256 por nombre de archivo.
    pinned_sha256:     Mapping[str, str] = None
    require_pinned:    bool = True    # rechazar archivos que no estén en pinned_sha256
    llama_cpp_version: str = ''       # versión exigida de llama-cpp-python; vacío = no se comprueba

    @classmethod
    def load(cls, path: Union[str, Path, None] = None) -> 'LLMConfig':
        path = Path(path or os.environ.get('MONIKA_LLM_CONFIG') or DEFAULT_CONFIG)
        data = {k: v for k, v in json.loads(path.read_text(encoding='utf-8')).items()
                if not k.startswith('_')}
        cfg = cls(**data)
        return replace(cfg, model_path=os.environ.get('MONIKA_LLM_MODEL_PATH', cfg.model_path),
                       mmproj_path=os.environ.get('MONIKA_LLM_MMPROJ_PATH', cfg.mmproj_path))


class ModelIntegrityError(RuntimeError):
    """El archivo del modelo o el runtime no coinciden con lo fijado en config/llm.json."""


def sha256_file(path: Union[str, Path]) -> str:
    with open(path, 'rb') as fh:
        return hashlib.file_digest(fh, 'sha256').hexdigest()


def verify_model_file(path: Union[str, Path], pinned: Optional[Mapping[str, str]],
                      require_pinned: bool) -> Optional[str]:
    """Compara el SHA-256 del archivo con el fijado para su nombre. Se llama antes de abrirlo con
    llama.cpp, para que un archivo alterado no llegue al parser de GGUF. Devuelve el hash, o None
    si el archivo no está fijado y require_pinned es False."""
    name = Path(path).name
    expected = (pinned or {}).get(name)
    if expected is None:
        if require_pinned:
            raise ModelIntegrityError(
                f'{name} no está en "pinned_sha256" de config/llm.json. Un modelo nuevo se fija ahí '
                'después de repetir las evaluaciones (README §4.6).')
        return None
    actual = sha256_file(path)
    if actual != expected.lower():
        raise ModelIntegrityError(f'SHA-256 de {name} no coincide: esperado {expected}, '
                                  f'obtenido {actual}. MONIKA no carga un modelo alterado.')
    return actual


def check_runtime_version(required: str, installed: str) -> None:
    if required and installed != required:
        raise ModelIntegrityError(f'llama-cpp-python {installed} instalado, se exige {required} '
                                  '("llama_cpp_version" en config/llm.json). Cambiar de runtime '
                                  'requiere repetir las evaluaciones (README §4.6).')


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
        import llama_cpp
        from llama_cpp import Llama, LlamaGrammar
        check_runtime_version(cfg.llama_cpp_version, llama_cpp.__version__)
        self._grammar_cls = LlamaGrammar
        self._grammars: Dict[str, object] = {}
        handler = None
        if cfg.mmproj_path:
            # MTMDChatHandler es genérico; Gemma4ChatHandler es un alias suyo en 0.3.36.
            from llama_cpp.llama_chat_format import MTMDChatHandler, guess_chat_format_from_gguf_metadata
            handler = MTMDChatHandler(clip_model_path=cfg.mmproj_path, verbose=False)
        self._handler = handler
        self._kv_has_media = False
        self._llama = Llama(model_path=cfg.model_path, n_gpu_layers=cfg.n_gpu_layers,
                            n_ctx=cfg.n_ctx, seed=cfg.seed, verbose=False,
                            flash_attn=cfg.flash_attn, chat_handler=handler)
        if handler is not None:
            # Formato de texto que Llama elegiría sin mmproj, para los turnos de solo texto.
            self._llama.chat_format = (guess_chat_format_from_gguf_metadata(self._llama.metadata)
                                       or 'chat_template.default')
        # Liberar antes de que Python cierre stdout: si no, el mtmd_free de llama-cpp-python
        # falla al final del proceso ("I/O operation on closed file").
        atexit.register(self.close)

    def close(self):
        self._llama.close()

    def supports_audio(self) -> bool:
        """Solo es fiable después de la primera generación con medios (el contexto mtmd es perezoso)."""
        h = self._handler
        return bool(h and h.mtmd_ctx is not None and h._mtmd_cpp.mtmd_support_audio(h.mtmd_ctx))

    def chat_stream(self, messages: Messages, grammar: Optional[str],
                    temperature: float, max_tokens: int) -> Iterator[str]:
        compiled = None
        if grammar is not None:
            if grammar not in self._grammars:
                self._grammars[grammar] = self._grammar_cls.from_string(grammar, verbose=False)
            compiled = self._grammars[grammar]
        stream = self._create(messages, stream=True, grammar=compiled,
                              temperature=temperature, max_tokens=max_tokens)
        for chunk in stream:
            yield (chunk['choices'][0].get('delta') or {}).get('content') or ''

    def _create(self, messages: Messages, **kwargs):
        """El handler multimodal vacía la KV cache en cada llamada y re-evalúa todo el prompt
        (+190 ms de TTFT medidos con el system prompt de MONIKA). Los turnos de solo texto van por
        el handler de texto, que reutiliza el prefijo ya evaluado. Tras un turno con medios, la KV
        guarda embeddings de imagen/audio en posiciones cuyo input_ids no los refleja: se limpia
        una vez para que el reuso de prefijo no los tome por texto."""
        if self._handler is None:
            return self._llama.create_chat_completion(messages=messages, **kwargs)
        if any(isinstance(m.get('content'), list) for m in messages):
            self._kv_has_media = True
            return self._llama.create_chat_completion(messages=messages, **kwargs)
        if self._kv_has_media:
            self._llama.reset()
            self._llama._ctx.kv_cache_clear()
            self._kv_has_media = False
        self._llama.chat_handler = None          # el handler se resuelve dentro de la llamada
        try:
            return self._llama.create_chat_completion(messages=messages, **kwargs)
        finally:
            self._llama.chat_handler = self._handler


class LocalLLM:
    def __init__(self, cfg: LLMConfig, rep: Repertoire,
                 backend_factory: Callable[[LLMConfig], object] = LlamaCppBackend):
        if not cfg.model_path:
            raise ValueError('Falta el modelo: define "model_path" en config/llm.json '
                             'o MONIKA_LLM_MODEL_PATH')
        if not Path(cfg.model_path).is_file():
            raise FileNotFoundError(f'No existe el modelo GGUF: {cfg.model_path}')
        if cfg.mmproj_path and not Path(cfg.mmproj_path).is_file():
            raise FileNotFoundError(f'No existe el proyector multimodal: {cfg.mmproj_path}')
        t0 = time.perf_counter()
        for path in filter(None, (cfg.model_path, cfg.mmproj_path)):
            verify_model_file(path, cfg.pinned_sha256, cfg.require_pinned)
        self.verify_ms = (time.perf_counter() - t0) * 1000
        self.cfg = cfg
        self.multimodal = bool(cfg.mmproj_path)
        self.grammar = build_tag_grammar(rep) if cfg.use_grammar else None
        self._backend = backend_factory(cfg)
        self.warmup_by_modality: Dict[str, float] = self._warmup() if cfg.warmup else {}
        self.warmup_ms = sum(self.warmup_by_modality.values())

    def _warmup(self) -> Dict[str, float]:
        """Generación mínima por modalidad con la misma gramática: el backend de GPU (p. ej. Vulkan)
        compila sus shaders en el primer uso de cada una (texto, visión, audio); así ese costo se
        paga al arrancar y no en el primer mensaje del usuario."""
        contents: Dict[str, object] = {'text': 'hola'}
        if self.multimodal:
            for name, part in warmup_parts().items():
                contents[name] = [part, {'type': 'text', 'text': 'ok'}]
        times = {}
        for name, content in contents.items():
            t0 = time.perf_counter()
            for _ in self._backend.chat_stream([{'role': 'user', 'content': content}],
                                               self.grammar, 0.0, 4):
                pass
            times[name] = (time.perf_counter() - t0) * 1000
        return times

    def close(self):
        """Libera el modelo de la GPU. También se llama sola al terminar el proceso."""
        close = getattr(self._backend, 'close', None)
        if close:
            close()

    @property
    def supports_audio(self) -> bool:
        check = getattr(self._backend, 'supports_audio', None)
        return bool(self.multimodal and check and check())

    def detect_language(self, audio_parts: List[Dict[str, object]]) -> Optional[str]:
        """Idioma hablado en el audio ('en', 'es' o None) con el mismo modelo: llamada corta a temperatura 0
        (~250 ms medidos). Para turnos de solo voz, que no traen texto del que sacar el idioma (README §4.7)."""
        if not self.multimodal:
            raise ValueError('detect_language necesita el modelo cargado con mmproj_path')
        messages = [{'role': 'system', 'content': LANGUAGE_ID_PROMPT},
                    {'role': 'user', 'content': list(audio_parts)}]
        return parse_language_code(''.join(self._backend.chat_stream(messages, None, 0.0, 4)))

    def route_tool(self, user_content, history: Messages = ()) -> tuple:
        """(herramienta, consulta) para el turno (README §4.10). user_content: texto o partes con audio."""
        messages = [{'role': 'system', 'content': TOOL_ROUTER_PROMPT}, *list(history)[-2:],
                    {'role': 'user', 'content': user_content}]
        out = ''.join(self._backend.chat_stream(messages, TOOL_ROUTER_GRAMMAR, 0.0, 32))
        return parse_tool_choice(out)

    def stream(self, messages: Messages) -> Iterator[str]:
        """Fragmentos de texto de la respuesta, sin bloques <think>. Los mensajes pueden llevar
        imagen o audio (media.user_content) solo si el modelo se cargó con mmproj_path."""
        if not self.multimodal and any(isinstance(m.get('content'), list) for m in messages):
            raise ValueError('Mensaje con imagen/audio pero el LLM se cargó solo para texto: '
                             'define "mmproj_path" en config/llm.json o MONIKA_LLM_MMPROJ_PATH')
        think = ThinkFilter()
        for piece in self._backend.chat_stream(messages, self.grammar,
                                               self.cfg.temperature, self.cfg.max_tokens):
            piece = think.feed(piece)
            if piece:
                yield piece
        rest = think.finish()
        if rest:
            yield rest
