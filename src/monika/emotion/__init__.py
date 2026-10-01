"""Emoción del asistente (tags inline del LLM) y contrato común EmotionEvent.

Ver README.md §4.5. La emoción del usuario (Módulo A) vive por ahora en
`Modulo A/demo_emotion_detector.py`.
"""
from .events import EmotionEvent, Source
from .grammar import build_tag_grammar
from .repertoire import EmotionSpec, Repertoire
from .prompt import build_emotion_instructions
from .tag_parser import EmotionTagParser, Segment

__all__ = [
    'EmotionEvent', 'Source', 'EmotionSpec', 'Repertoire', 'build_tag_grammar',
    'build_emotion_instructions', 'EmotionTagParser', 'Segment',
]
