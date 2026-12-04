"""Official Antigravity CLI (`agy`) adapter package for Bidirectional AI Bridge."""

from antigravity_mcp.client import AntigravityAdapter
from antigravity_mcp.discovery import find_antigravity_exe, get_antigravity_version, list_antigravity_models
from antigravity_mcp.stream_parser import parse_stream_line

__all__ = [
    "AntigravityAdapter",
    "find_antigravity_exe",
    "get_antigravity_version",
    "list_antigravity_models",
    "parse_stream_line",
]
