"""Adaptador del LLM local (README §4.6): cliente OpenAI-compatible y armado del prompt."""
from .client import ChatClient, LLMConfig, ThinkFilter
from .prompt import build_system_prompt, format_user_message

__all__ = ['ChatClient', 'LLMConfig', 'ThinkFilter', 'build_system_prompt', 'format_user_message']
