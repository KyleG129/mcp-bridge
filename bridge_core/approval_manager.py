"""SQLite-backed cross-process approval manager for high-risk Bridge operations."""

from __future__ import annotations

import time
from typing import Any

from bridge_core.models import ApprovalStatus
from bridge_core.permission_manager import redact_secrets
from bridge_core.state_store import BridgeStateStore


class ApprovalManager:
    """Creates, queries, resolves, and waits on human approvals across processes."""

    def __init__(self, store: BridgeStateStore, *, default_timeout_sec: float = 300.0) -> None:
        self.store = store
        self.default_timeout_sec = max(5.0, float(default_timeout_sec))

    def request_approval(
        self,
        *,
        task_id: str,
        agent_id: str,
        operation: str,
        details: str,
        risk_level: str,
    ) -> dict[str, Any]:
        safe_details = redact_secrets(details)
        record = self.store.create_approval(
            task_id=task_id,
            agent_id=agent_id,
            operation=operation,
            details=safe_details,
            risk_level=risk_level,
        )
        self.store.append_audit_event(
            event_type="approval_requested",
            task_id=task_id,
            agent_id=agent_id,
            details={
                "approval_id": record["approval_id"],
                "operation": operation,
                "risk_level": risk_level,
                "details": safe_details[:500],
            },
        )
        return record

    def list_pending(self, *, task_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        return self.store.list_approvals(status=ApprovalStatus.PENDING.value, task_id=task_id, limit=limit)

    def list_all(self, *, status: str | None = None, task_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        return self.store.list_approvals(status=status, task_id=task_id, limit=limit)

    def respond(
        self,
        approval_id: str,
        *,
        decision: str,
        reason: str | None = None,
    ) -> dict[str, Any]:
        normalized = decision.strip().lower()
        mapping = {
            "approve": ApprovalStatus.APPROVED.value,
            "approved": ApprovalStatus.APPROVED.value,
            "accept": ApprovalStatus.APPROVED.value,
            "reject": ApprovalStatus.REJECTED.value,
            "rejected": ApprovalStatus.REJECTED.value,
            "deny": ApprovalStatus.REJECTED.value,
            "decline": ApprovalStatus.REJECTED.value,
            "cancel": ApprovalStatus.CANCELLED.value,
            "cancelled": ApprovalStatus.CANCELLED.value,
        }
        status = mapping.get(normalized)
        if status is None:
            raise ValueError("Decision must be one of: 'approve', 'reject', 'cancel'.")

        updated = self.store.respond_approval(approval_id, status=status, reason=reason)
        if updated is None:
            raise ValueError(f"Unknown approval_id: {approval_id}")

        self.store.append_audit_event(
            event_type="approval_responded",
            task_id=updated["task_id"],
            agent_id=updated["agent_id"],
            details={
                "approval_id": approval_id,
                "status": status,
                "reason": reason,
            },
        )
        return updated

    def wait_for_decision(
        self,
        approval_id: str,
        *,
        timeout_sec: float | None = None,
        poll_interval_sec: float = 0.25,
        cancel_check: Any = None,
    ) -> str:
        """Block until approval_id is approved/rejected/cancelled or timeout expires.

        Returns one of ApprovalStatus values (defaults to EXPIRED on timeout).
        """
        budget = self.default_timeout_sec if timeout_sec is None else max(0.1, float(timeout_sec))
        deadline = time.monotonic() + budget

        while True:
            record = self.store.get_approval(approval_id)
            if record is None:
                return ApprovalStatus.REJECTED.value
            if record["status"] != ApprovalStatus.PENDING.value:
                return record["status"]
            if cancel_check is not None and cancel_check():
                try:
                    self.store.respond_approval(
                        approval_id,
                        status=ApprovalStatus.CANCELLED.value,
                        reason="Parent task was cancelled.",
                    )
                except ValueError:
                    pass
                return ApprovalStatus.CANCELLED.value
            if time.monotonic() >= deadline:
                try:
                    self.store.respond_approval(
                        approval_id,
                        status=ApprovalStatus.EXPIRED.value,
                        reason=f"Approval timed out after {budget:.0f}s.",
                    )
                except ValueError:
                    pass
                return ApprovalStatus.EXPIRED.value
            time.sleep(min(poll_interval_sec, max(0.05, deadline - time.monotonic())))
