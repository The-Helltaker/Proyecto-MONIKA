"""LLM local dentro del proceso (README §4.6): motor llama-cpp-python y armado del prompt."""
from .engine import LLMConfig, LocalLLM, ThinkFilter
from .prompt import build_system_prompt, format_user_message

__all__ = ['LLMConfig', 'LocalLLM', 'ThinkFilter', 'build_system_prompt', 'format_user_message']
