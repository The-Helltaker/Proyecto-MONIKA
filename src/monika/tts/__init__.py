"""Voz de salida local (README §4.8): Piper en el mismo proceso, una voz por idioma."""
from .engine import LocalTTS, TTSConfig

__all__ = ['LocalTTS', 'TTSConfig']
