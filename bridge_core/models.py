"""Core domain models and unified AgentAdapter interface for Bidirectional AI Bridge."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable


class AgentId(str, Enum):
    ANTIGRAVITY = "antigravity"
    CODEX = "codex"
    CLAUDE = "claude"
    WORKBUDDY = "workbuddy"


class TaskMode(str, Enum):
    READ_ONLY = "read-only"
    WORKSPACE_WRITE = "workspace-write"


class TaskStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    WAITING_APPROVAL = "waiting_approval"
    CANCELLING = "cancelling"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    INTERRUPTED = "interrupted"


TERMINAL_TASK_STATUSES = frozenset(
    {
        TaskStatus.COMPLETED.value,
        TaskStatus.FAILED.value,
        TaskStatus.CANCELLED.value,
        TaskStatus.INTERRUPTED.value,
    }
)


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


@dataclass(slots=True)
class SecurityConfig:
    default_mode: str = TaskMode.WORKSPACE_WRITE.value
    allow_workspace_only: bool = True
    allow_recursive_delegation: bool = False
    require_git_audit: bool = True
    max_rework_rounds: int = 2
    lock_wait_timeout_sec: float = 0.0
    lock_lease_sec: float = 90.0
    lock_heartbeat_sec: float = 15.0
    approval_timeout_sec: float = 300.0
    codex_approval_policy: str = "on-request"
    antigravity_sandbox: bool = False
    antigravity_command_allowlist: list[str] = field(
        default_factory=lambda: [
            "python",
            "python3",
            "py",
            "pytest",
            "git status",
            "git diff",
            "git log",
            "git show",
            "git branch",
            "git rev-parse",
            "npm test",
            "npm run build",
            "npm run lint",
            "node",
            "ruff",
            "flake8",
            "mypy",
        ]
    )


@dataclass(slots=True)
class AgentBinaryConfig:
    codex_bin: str | None = None
    antigravity_bin: str | None = None
    claude_bin: str | None = None
    workbuddy_bin: str | None = None
    default_timeout_sec: float = 600.0


@dataclass(slots=True)
class BridgeConfig:
    data_dir: Path
    config_path: Path
    db_path: Path
    logs_dir: Path
    locks_dir: Path
    backups_dir: Path
    allowed_workspaces: list[str] = field(default_factory=list)
    security: SecurityConfig = field(default_factory=SecurityConfig)
    agents: AgentBinaryConfig = field(default_factory=AgentBinaryConfig)


@dataclass(slots=True)
class TaskRequest:
    task_id: str
    target_agent: str
    leader_agent: str
    workspace: str
    workspace_id: str
    prompt: str
    mode: str = TaskMode.WORKSPACE_WRITE.value
    timeout_sec: float = 600.0
    model: str | None = None
    reasoning_effort: str | None = None
    session_id: str | None = None
    parent_task_id: str | None = None
    delegation_depth: int = 1
    rework_round: int = 0
    max_rework_rounds: int = 2
    progress_cb: Callable[[str], None] | None = None
    pid_cb: Callable[[int], None] | None = None
    approval_cb: Callable[[dict[str, Any]], str] | None = None


class AgentAdapter(ABC):
    """Unified adapter contract for CLI coding agents and optional API models."""

    agent_id: str
    display_name: str
    adapter_type: str
    agent_kind: str = "cli"
    handle: str = ""
    can_write_workspace: bool = True

    @abstractmethod
    def health_check(self) -> dict[str, Any]:
        """Return availability, binary path, version, auth status, and diagnostics."""

    @abstractmethod
    def list_models(self) -> dict[str, Any]:
        """Return available models supported by this agent."""

    @abstractmethod
    def start_task(self, task: TaskRequest) -> dict[str, Any]:
        """Execute a task and return normalized status, summary, model, session/thread ids."""

    @abstractmethod
    def get_task_status(self, task_id: str) -> dict[str, Any]:
        """Return current execution status for an active or finished adapter task."""

    @abstractmethod
    def cancel_task(self, task_id: str) -> dict[str, Any]:
        """Request cancellation of a running adapter task and clean up child processes."""
