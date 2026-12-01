"""LLM local dentro del proceso (README §4.6): motor llama-cpp-python, armado del prompt y
entrada multimodal nativa (imagen y audio, README §4.7)."""
from .engine import LLMConfig, LocalLLM, ModelIntegrityError, ThinkFilter, sha256_file
from .media import audio_part, has_media, image_part, user_content
from .personality import Mood, Personality, PersonalityConfig
from .prompt import (LANGUAGE_ID_PROMPT, LANGUAGE_REMINDERS, build_system_prompt, format_user_message,
                     parse_language_code)

__all__ = ['LLMConfig', 'LocalLLM', 'ModelIntegrityError', 'ThinkFilter', 'sha256_file',
           'build_system_prompt', 'format_user_message', 'parse_language_code',
           'LANGUAGE_ID_PROMPT', 'LANGUAGE_REMINDERS', 'Mood', 'Personality', 'PersonalityConfig', 'audio_part', 'has_media', 'image_part', 'user_content']
