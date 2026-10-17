"""Entrada multimodal nativa del LLM (README §4.7): imagen y audio dentro del mensaje del usuario.

llama-cpp-python recibe todo medio como una parte `image_url` con un data URI; el tipo MIME
(image/… o audio/…) decide cómo lo codifica el proyector multimodal (mmproj).
"""
import base64
import io
import struct
import wave
import zlib
from pathlib import Path
from typing import Dict, List, Sequence, Union

MAX_AUDIO_S = 30.0   # límite de audio nativo de Gemma 4 E4B por mensaje

IMAGE_MIME = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp'}
AUDIO_MIME = {'.wav': 'audio/wav'}

Part = Dict[str, object]
PathLike = Union[str, Path]


def _part(data: bytes, mime: str) -> Part:
    return {'type': 'image_url',
            'image_url': {'url': f'data:{mime};base64,' + base64.b64encode(data).decode()}}


def image_part(path: PathLike) -> Part:
    path = Path(path)
    mime = IMAGE_MIME.get(path.suffix.lower())
    if mime is None:
        raise ValueError(f'Formato de imagen no soportado: {path.suffix} (usa {", ".join(IMAGE_MIME)})')
    return _part(path.read_bytes(), mime)


def wav_duration_s(data: bytes) -> float:
    with wave.open(io.BytesIO(data)) as w:
        return w.getnframes() / w.getframerate()


def audio_part(path: PathLike, max_s: float = MAX_AUDIO_S) -> Part:
    """Audio WAV ≤ max_s. Turnos más largos los debe cortar el VAD antes de llegar aquí."""
    path = Path(path)
    if path.suffix.lower() not in AUDIO_MIME:
        raise ValueError(f'Formato de audio no soportado: {path.suffix} (usa .wav)')
    data = path.read_bytes()
    dur = wav_duration_s(data)
    if dur > max_s:
        raise ValueError(f'Audio de {dur:.1f} s: el máximo por mensaje es {max_s:.0f} s')
    return _part(data, AUDIO_MIME['.wav'])


def user_content(text: str, images: Sequence[PathLike] = (),
                 audio: Sequence[PathLike] = ()) -> Union[str, List[Part]]:
    """Contenido del mensaje del usuario: str si es solo texto (igual que antes), lista de partes
    (medios primero, luego el texto con el contexto del turno) si hay imagen o audio."""
    if not images and not audio:
        return text
    parts = [image_part(p) for p in images] + [audio_part(p) for p in audio]
    if text:
        parts.append({'type': 'text', 'text': text})
    return parts


def has_media(content) -> bool:
    return isinstance(content, list) and any(p.get('type') == 'image_url' for p in content)


# --- Medios mínimos para el warmup (generados en memoria, sin archivos) ---

def tiny_png(size: int = 32) -> bytes:
    """PNG gris de size×size: basta para que Vulkan compile los shaders del encoder de visión."""
    raw = b''.join(b'\x00' + b'\x80' * size * 3 for _ in range(size))

    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', size, size, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


def silent_wav(seconds: float = 1.0, rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b'\x00\x00' * int(seconds * rate))
    return buf.getvalue()


def warmup_parts() -> Dict[str, Part]:
    return {'image': _part(tiny_png(), 'image/png'), 'audio': _part(silent_wav(), 'audio/wav')}
