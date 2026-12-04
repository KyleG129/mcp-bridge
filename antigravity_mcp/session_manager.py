"""Session tracking and workspace-verified conversation resume for Antigravity CLI."""

from __future__ import annotations

import os
import threading
import time

from antigravity_mcp.models import AntigravitySession


class AntigravitySessionManager:
    """Tracks Antigravity CLI conversation IDs and enforces workspace affinity on resume."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sessions: dict[str, AntigravitySession] = {}

    def record_session(
        self,
        *,
        conversation_id: str,
        workspace_path: str,
        mode: str,
        model: str | None,
        reasoning_effort: str | None,
    ) -> AntigravitySession:
        canonical = os.path.normcase(os.path.realpath(workspace_path))
        now = time.time()
        with self._lock:
            existing = self._sessions.get(conversation_id)
            if existing is not None:
                existing.last_used_at = now
                existing.turn_count += 1
                existing.mode = mode
                if model:
                    existing.model = model
                if reasoning_effort:
                    existing.reasoning_effort = reasoning_effort
                return existing
            session = AntigravitySession(
                conversation_id=conversation_id,
                workspace_path=canonical,
                mode=mode,
                model=model,
                reasoning_effort=reasoning_effort,
                created_at=now,
                last_used_at=now,
                turn_count=1,
            )
            self._sessions[conversation_id] = session
            return session

    def validate_resume(self, conversation_id: str, workspace_path: str) -> None:
        """Ensure a tracked conversation_id is only resumed inside its original workspace."""
        canonical = os.path.normcase(os.path.realpath(workspace_path))
        with self._lock:
            existing = self._sessions.get(conversation_id)
        if existing is not None and existing.workspace_path != canonical:
            raise PermissionError(
                f"Cannot resume Antigravity conversation '{conversation_id}' in workspace '{workspace_path}': "
                f"session belongs to '{existing.workspace_path}'."
            )

    def list_sessions(self) -> list[dict[str, object]]:
        with self._lock:
            return [
                {
                    "conversation_id": s.conversation_id,
                    "workspace_path": s.workspace_path,
                    "mode": s.mode,
                    "model": s.model,
                    "reasoning_effort": s.reasoning_effort,
                    "turn_count": s.turn_count,
                    "created_at": s.created_at,
                    "last_used_at": s.last_used_at,
                }
                for s in self._sessions.values()
            ]
