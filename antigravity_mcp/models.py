"""Domain models for the Antigravity CLI adapter."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


VALID_EFFORTS = frozenset({"low", "medium", "high", "xhigh", "max"})


@dataclass(slots=True)
class AntigravityModel:
    id: str
    display_name: str


@dataclass(slots=True)
class AntigravityStreamEvent:
    event_type: str  # "init" | "step_update" | "result" | "unknown"
    conversation_id: str | None = None
    step_index: int | None = None
    step_type: str | None = None
    state: str | None = None
    text_delta: str | None = None
    response: str | None = None
    status: str | None = None
    duration_seconds: float | None = None
    usage: dict[str, int] | None = None
    permission_mode: str | None = None
    cwd: str | None = None
    tools: list[str] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class AntigravitySession:
    conversation_id: str
    workspace_path: str
    mode: str
    model: str | None
    reasoning_effort: str | None
    created_at: float
    last_used_at: float
    turn_count: int = 1
