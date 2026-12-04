"""Manual leader routing and single-level anti-recursion enforcement."""

from __future__ import annotations

import os
from typing import Any

from bridge_core.models import AgentId, SecurityConfig
from bridge_core.state_store import BridgeStateStore


VALID_AGENTS = frozenset({AgentId.ANTIGRAVITY.value, AgentId.CODEX.value})


class RoutingError(ValueError):
    """Raised when leader selection or delegation routing violates Bridge rules."""


class TaskRouter:
    """Enforces user-only manual leader selection and delegation_depth <= 1."""

    def __init__(self, store: BridgeStateStore, security: SecurityConfig) -> None:
        self.store = store
        self.security = security

    def get_leader(self) -> str | None:
        return self.store.get_leader()

    def select_leader(self, agent_id: str, *, initiated_by: str = "user") -> dict[str, Any]:
        """Set current leader explicitly. Only manual user actions are permitted."""
        if initiated_by != "user":
            raise RoutingError(
                "Leader selection must be manually initiated by the user; agents cannot override the leader."
            )
        normalized = (agent_id or "").strip().lower()
        if normalized not in VALID_AGENTS:
            raise RoutingError(
                f"Invalid leader agent '{agent_id}'. Must be one of: {sorted(VALID_AGENTS)}."
            )
        previous = self.store.get_leader()
        self.store.set_leader(normalized)
        self.store.append_audit_event(
            event_type="leader_selected",
            agent_id=normalized,
            details={
                "previous_leader": previous,
                "new_leader": normalized,
                "initiated_by": initiated_by,
            },
        )
        return {
            "leader_agent": normalized,
            "previous_leader": previous,
            "executor_agent": AgentId.CODEX.value if normalized == AgentId.ANTIGRAVITY.value else AgentId.ANTIGRAVITY.value,
        }

    def validate_delegation(
        self,
        *,
        target_agent: str,
        parent_task_id: str | None = None,
        caller_agent: str | None = None,
        is_rework: bool = False,
    ) -> tuple[str, str, int]:
        """Validate delegation direction and single-level depth rule.

        Returns (leader_agent, executor_agent, delegation_depth).
        """
        # 1. Check process environment for nested child executor attempting recursive delegation.
        env_depth_raw = os.environ.get("BRIDGE_DELEGATION_DEPTH", "0").strip()
        try:
            env_depth = int(env_depth_raw) if env_depth_raw else 0
        except ValueError:
            env_depth = 1
        if not self.security.allow_recursive_delegation and env_depth >= 1:
            raise RoutingError(
                "Recursive delegation is forbidden: an executor agent cannot delegate further tasks "
                f"(BRIDGE_DELEGATION_DEPTH={env_depth}). Return results to the leader instead."
            )

        # 2. Check manual leader state.
        leader = self.get_leader()
        if leader not in VALID_AGENTS:
            raise RoutingError(
                "No leader agent is currently selected. The user must manually select a leader first "
                "using bridge_select_leader(leader='antigravity' | 'codex')."
            )

        target = (target_agent or "").strip().lower()
        if target not in VALID_AGENTS:
            raise RoutingError(f"Invalid target agent '{target_agent}'. Must be one of: {sorted(VALID_AGENTS)}.")

        if caller_agent and caller_agent.strip().lower() != leader:
            raise RoutingError(
                f"Caller '{caller_agent}' is not the current leader ('{leader}'). "
                "Only the user-selected leader can delegate tasks."
            )

        if target == leader:
            raise RoutingError(
                f"Cannot delegate to '{target}' because it is already the current leader. "
                "Delegation target must be the other agent."
            )

        # 3. Check parent_task_id depth unless this is a leader-initiated rework round.
        delegation_depth = 1
        if parent_task_id and not is_rework:
            parent = self.store.get_task(parent_task_id)
            if parent is None:
                raise RoutingError(f"Unknown parent_task_id: {parent_task_id}")
            parent_depth = int(parent.get("delegation_depth") or 1)
            if not self.security.allow_recursive_delegation and parent_depth >= 1:
                raise RoutingError(
                    f"Recursive delegation rejected: parent task '{parent_task_id}' already has "
                    f"delegation_depth={parent_depth} (max allowed is 1)."
                )
            delegation_depth = parent_depth + 1

        return leader, target, delegation_depth
