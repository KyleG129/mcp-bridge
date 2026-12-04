"""NDJSON stream parser for `agy --output-format stream-json`."""

from __future__ import annotations

import json
from typing import Any

from antigravity_mcp.models import AntigravityStreamEvent


def normalize_agy_usage(raw: dict[str, Any] | None) -> dict[str, int] | None:
    """Normalize Antigravity CLI token usage to Bridge's standard token_usage dictionary."""
    if not isinstance(raw, dict):
        return None
    input_tokens = int(raw.get("input_tokens") or 0)
    output_tokens = int(raw.get("output_tokens") or 0)
    thinking_tokens = int(raw.get("thinking_tokens") or 0)
    cached_tokens = int(raw.get("cache_read_tokens") or raw.get("cached_input_tokens") or 0)
    total_tokens = int(raw.get("total_tokens") or (input_tokens + output_tokens))
    return {
        "input_tokens": input_tokens,
        "cached_input_tokens": cached_tokens,
        "output_tokens": output_tokens,
        "reasoning_output_tokens": thinking_tokens,
        "total_tokens": total_tokens,
    }


def parse_stream_line(line: str) -> AntigravityStreamEvent | None:
    """Parse a single NDJSON stdout line from `agy --output-format stream-json`."""
    stripped = (line or "").strip()
    if not stripped or not stripped.startswith("{"):
        return None
    try:
        payload = json.loads(stripped)
    except ValueError:
        return None
    if not isinstance(payload, dict):
        return None

    event_name = str(payload.get("event") or payload.get("type") or "unknown")

    if event_name == "init":
        init_obj = payload.get("init") if isinstance(payload.get("init"), dict) else {}
        return AntigravityStreamEvent(
            event_type="init",
            conversation_id=payload.get("conversation_id") or init_obj.get("conversation_id"),
            permission_mode=init_obj.get("permission_mode"),
            cwd=init_obj.get("cwd"),
            tools=list(init_obj.get("tools") or []),
            raw=payload,
        )

    if event_name == "step_update":
        su = payload.get("step_update") if isinstance(payload.get("step_update"), dict) else {}
        return AntigravityStreamEvent(
            event_type="step_update",
            conversation_id=su.get("conversation_id") or payload.get("conversation_id"),
            step_index=su.get("step_index"),
            step_type=su.get("step_type"),
            state=su.get("state"),
            text_delta=su.get("text_delta"),
            duration_seconds=su.get("duration_seconds"),
            usage=normalize_agy_usage(su.get("usage")),
            raw=payload,
        )

    if event_name == "result":
        res = payload.get("result") if isinstance(payload.get("result"), dict) else {}
        return AntigravityStreamEvent(
            event_type="result",
            conversation_id=res.get("conversation_id") or payload.get("conversation_id"),
            status=res.get("status"),
            response=res.get("response"),
            duration_seconds=res.get("duration_seconds"),
            usage=normalize_agy_usage(res.get("usage")),
            raw=payload,
        )

    return AntigravityStreamEvent(
        event_type=event_name,
        conversation_id=payload.get("conversation_id"),
        raw=payload,
    )


def format_progress_note(event: AntigravityStreamEvent) -> str | None:
    """Convert an Antigravity stream event into a concise human-readable progress string."""
    if event.event_type == "init":
        return f"Antigravity session initialized (permission_mode={event.permission_mode or 'default'})"
    if event.event_type == "step_update":
        stype = event.step_type or "step"
        state = event.state or "ACTIVE"
        if stype == "agent_response" and event.text_delta:
            return None  # Avoid spamming token-by-token text deltas as milestones.
        return f"Antigravity {stype} [{state}]"
    if event.event_type == "result":
        return f"Antigravity finished ({event.status or 'DONE'})"
    return None
