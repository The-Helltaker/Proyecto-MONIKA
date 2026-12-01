"""Herramientas de consulta (README §4.10): hora local, y con Internet encendido clima, noticias, búsqueda y
ubicación por IP, con lista blanca de servidores aplicada en el ejecutor."""
from .web import ALLOWED_HOSTS, MAX_QUERY, TOOLS, ToolError, ToolResult, WebTools, now_context, sanitize, tool_context

__all__ = ['ALLOWED_HOSTS', 'MAX_QUERY', 'TOOLS', 'ToolError', 'ToolResult', 'WebTools', 'now_context', 'sanitize',
           'tool_context']
