"""SQLite WAL state store for agents, workspaces, leader state, tasks, locks, approvals, and audits."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import threading
from typing import Any, Iterator
import uuid

from bridge_core.models import ApprovalStatus, TERMINAL_TASK_STATUSES, TaskStatus


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def workspace_id_for_path(canonical_path: str) -> str:
    normalized = os.path.normcase(os.path.realpath(canonical_path))
    return "ws_" + hashlib.sha1(normalized.encode("utf-8"), usedforsecurity=False).hexdigest()[:12]


_SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;
PRAGMA busy_timeout=5000;

CREATE TABLE IF NOT EXISTS agents (
    agent_id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    adapter_type TEXT NOT NULL,
    binary_path TEXT,
    version TEXT,
    enabled INTEGER NOT NULL DEFAULT 1,
    last_health_check TEXT,
    health_json TEXT
);

CREATE TABLE IF NOT EXISTS workspaces (
    workspace_id TEXT PRIMARY KEY,
    canonical_path TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bridge_state (
    key TEXT PRIMARY KEY,
    value TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    task_id TEXT PRIMARY KEY,
    parent_task_id TEXT,
    leader_agent TEXT NOT NULL,
    executor_agent TEXT NOT NULL,
    delegation_depth INTEGER NOT NULL DEFAULT 1,
    workspace_id TEXT NOT NULL,
    workspace_path TEXT NOT NULL,
    prompt TEXT NOT NULL,
    mode TEXT NOT NULL,
    status TEXT NOT NULL,
    model TEXT,
    reasoning_effort TEXT,
    session_id TEXT,
    thread_id TEXT,
    conversation_id TEXT,
    pid INTEGER,
    rework_round INTEGER NOT NULL DEFAULT 0,
    max_rework_rounds INTEGER NOT NULL DEFAULT 2,
    progress_note TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT,
    result_summary TEXT,
    error_message TEXT,
    result_json TEXT,
    changed_files_json TEXT,
    diff_stat TEXT,
    diff_text TEXT,
    test_result_json TEXT
);

CREATE TABLE IF NOT EXISTS workspace_locks (
    workspace_id TEXT PRIMARY KEY,
    workspace_path TEXT NOT NULL,
    owner_task_id TEXT NOT NULL,
    owner_agent TEXT NOT NULL,
    lock_token TEXT NOT NULL,
    owner_pid INTEGER NOT NULL,
    lock_acquired_at TEXT NOT NULL,
    heartbeat_at TEXT NOT NULL,
    lease_expires_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS approvals (
    approval_id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    agent_id TEXT NOT NULL,
    operation TEXT NOT NULL,
    details TEXT NOT NULL,
    risk_level TEXT NOT NULL,
    status TEXT NOT NULL,
    decision_reason TEXT,
    requested_at TEXT NOT NULL,
    responded_at TEXT
);

CREATE TABLE IF NOT EXISTS audit_events (
    event_id TEXT PRIMARY KEY,
    task_id TEXT,
    agent_id TEXT,
    event_type TEXT NOT NULL,
    details_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);
CREATE INDEX IF NOT EXISTS idx_tasks_workspace ON tasks(workspace_id);
CREATE INDEX IF NOT EXISTS idx_tasks_created_at ON tasks(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_approvals_status ON approvals(status);
CREATE INDEX IF NOT EXISTS idx_approvals_task ON approvals(task_id);
CREATE INDEX IF NOT EXISTS idx_audit_task ON audit_events(task_id);
CREATE INDEX IF NOT EXISTS idx_audit_created_at ON audit_events(created_at DESC);
"""


class BridgeStateStore:
    """Thread-safe and multi-process-safe SQLite WAL persistence layer."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._local_lock = threading.RLock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.execute("PRAGMA busy_timeout=5000;")
        return conn

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with self._local_lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                yield conn
                conn.execute("COMMIT;")
            except Exception:
                try:
                    conn.execute("ROLLBACK;")
                except sqlite3.Error:
                    pass
                raise
            finally:
                conn.close()

    @contextmanager
    def read_conn(self) -> Iterator[sqlite3.Connection]:
        conn = self._connect()
        try:
            yield conn
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._local_lock:
            conn = self._connect()
            try:
                conn.executescript(_SCHEMA_SQL)
            finally:
                conn.close()

    # --- bridge_state ---

    def get_state(self, key: str, default: str | None = None) -> str | None:
        with self.read_conn() as conn:
            row = conn.execute("SELECT value FROM bridge_state WHERE key = ?", (key,)).fetchone()
            return row["value"] if row is not None else default

    def set_state(self, key: str, value: str | None) -> None:
        now = utc_now_iso()
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO bridge_state(key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (key, value, now),
            )

    def get_leader(self) -> str | None:
        return self.get_state("leader_agent")

    def set_leader(self, agent_id: str) -> str:
        self.set_state("leader_agent", agent_id)
        return agent_id

    # --- agents ---

    def upsert_agent(
        self,
        *,
        agent_id: str,
        display_name: str,
        adapter_type: str,
        binary_path: str | None = None,
        version: str | None = None,
        enabled: bool = True,
        health: dict[str, Any] | None = None,
    ) -> None:
        now = utc_now_iso()
        health_json = json.dumps(health, ensure_ascii=False) if health is not None else None
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO agents(agent_id, display_name, adapter_type, binary_path, version, enabled, last_health_check, health_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(agent_id) DO UPDATE SET
                    display_name = excluded.display_name,
                    adapter_type = excluded.adapter_type,
                    binary_path = COALESCE(excluded.binary_path, agents.binary_path),
                    version = COALESCE(excluded.version, agents.version),
                    enabled = excluded.enabled,
                    last_health_check = excluded.last_health_check,
                    health_json = COALESCE(excluded.health_json, agents.health_json)
                """,
                (agent_id, display_name, adapter_type, binary_path, version, int(enabled), now, health_json),
            )

    def list_agents(self) -> list[dict[str, Any]]:
        with self.read_conn() as conn:
            rows = conn.execute("SELECT * FROM agents ORDER BY agent_id").fetchall()
            out: list[dict[str, Any]] = []
            for row in rows:
                item = dict(row)
                item["enabled"] = bool(item["enabled"])
                if item.get("health_json"):
                    try:
                        item["health"] = json.loads(item["health_json"])
                    except ValueError:
                        item["health"] = None
                else:
                    item["health"] = None
                item.pop("health_json", None)
                out.append(item)
            return out

    # --- workspaces ---

    def sync_workspaces(self, canonical_paths: list[str]) -> list[dict[str, Any]]:
        now = utc_now_iso()
        desired_ids: set[str] = set()
        with self.transaction() as conn:
            for path_str in canonical_paths:
                canonical = os.path.realpath(path_str)
                ws_id = workspace_id_for_path(canonical)
                desired_ids.add(ws_id)
                display_name = Path(canonical).name or canonical
                conn.execute(
                    """
                    INSERT INTO workspaces(workspace_id, canonical_path, display_name, enabled, created_at)
                    VALUES (?, ?, ?, 1, ?)
                    ON CONFLICT(workspace_id) DO UPDATE SET
                        canonical_path = excluded.canonical_path,
                        display_name = excluded.display_name,
                        enabled = 1
                    """,
                    (ws_id, canonical, display_name, now),
                )
            existing = conn.execute("SELECT workspace_id FROM workspaces").fetchall()
            for row in existing:
                if row["workspace_id"] not in desired_ids:
                    conn.execute("UPDATE workspaces SET enabled = 0 WHERE workspace_id = ?", (row["workspace_id"],))
        return self.list_workspaces(enabled_only=True)

    def list_workspaces(self, *, enabled_only: bool = True) -> list[dict[str, Any]]:
        query = "SELECT * FROM workspaces"
        if enabled_only:
            query += " WHERE enabled = 1"
        query += " ORDER BY canonical_path"
        with self.read_conn() as conn:
            rows = conn.execute(query).fetchall()
            result = []
            for row in rows:
                item = dict(row)
                item["enabled"] = bool(item["enabled"])
                result.append(item)
            return result

    # --- tasks ---

    def create_task(
        self,
        *,
        task_id: str,
        parent_task_id: str | None,
        leader_agent: str,
        executor_agent: str,
        delegation_depth: int,
        workspace_id: str,
        workspace_path: str,
        prompt: str,
        mode: str,
        model: str | None = None,
        reasoning_effort: str | None = None,
        session_id: str | None = None,
        rework_round: int = 0,
        max_rework_rounds: int = 2,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO tasks(
                    task_id, parent_task_id, leader_agent, executor_agent, delegation_depth,
                    workspace_id, workspace_path, prompt, mode, status, model, reasoning_effort,
                    session_id, rework_round, max_rework_rounds, progress_note, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task_id,
                    parent_task_id,
                    leader_agent,
                    executor_agent,
                    delegation_depth,
                    workspace_id,
                    workspace_path,
                    prompt,
                    mode,
                    TaskStatus.QUEUED.value,
                    model,
                    reasoning_effort,
                    session_id,
                    rework_round,
                    max_rework_rounds,
                    "queued",
                    now,
                    now,
                ),
            )
        return self.get_task(task_id) or {}

    def update_task(self, task_id: str, **fields: Any) -> dict[str, Any] | None:
        if not fields:
            return self.get_task(task_id)
        allowed_cols = {
            "status",
            "model",
            "reasoning_effort",
            "session_id",
            "thread_id",
            "conversation_id",
            "pid",
            "progress_note",
            "started_at",
            "finished_at",
            "result_summary",
            "error_message",
            "result_json",
            "changed_files_json",
            "diff_stat",
            "diff_text",
            "test_result_json",
        }
        updates: dict[str, Any] = {}
        for k, v in fields.items():
            if k in allowed_cols:
                updates[k] = v
            elif k == "result":
                updates["result_json"] = json.dumps(v, ensure_ascii=False) if v is not None else None
            elif k == "changed_files":
                updates["changed_files_json"] = json.dumps(v, ensure_ascii=False) if v is not None else None
            elif k == "test_result":
                updates["test_result_json"] = json.dumps(v, ensure_ascii=False) if v is not None else None
        if not updates:
            return self.get_task(task_id)
        updates["updated_at"] = utc_now_iso()
        cols_sql = ", ".join(f"{col} = ?" for col in updates)
        values = list(updates.values()) + [task_id]
        with self.transaction() as conn:
            conn.execute(f"UPDATE tasks SET {cols_sql} WHERE task_id = ?", values)
        return self.get_task(task_id)

    def _hydrate_task(self, row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        item = dict(row)
        for src, dst, default in (
            ("result_json", "result", None),
            ("changed_files_json", "changed_files", []),
            ("test_result_json", "test_result", None),
        ):
            raw = item.pop(src, None)
            if raw:
                try:
                    item[dst] = json.loads(raw)
                except ValueError:
                    item[dst] = default
            else:
                item[dst] = default
        return item

    def get_task(self, task_id: str) -> dict[str, Any] | None:
        with self.read_conn() as conn:
            row = conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
            return self._hydrate_task(row)

    def list_tasks(
        self,
        *,
        limit: int = 50,
        status: str | None = None,
        workspace_id: str | None = None,
        executor_agent: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if status:
            clauses.append("status = ?")
            params.append(status)
        if workspace_id:
            clauses.append("workspace_id = ?")
            params.append(workspace_id)
        if executor_agent:
            clauses.append("executor_agent = ?")
            params.append(executor_agent)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(max(1, min(int(limit), 200)))
        with self.read_conn() as conn:
            rows = conn.execute(
                f"SELECT * FROM tasks {where} ORDER BY created_at DESC LIMIT ?",
                params,
            ).fetchall()
            return [t for t in (self._hydrate_task(r) for r in rows) if t is not None]

    def list_non_terminal_tasks(self) -> list[dict[str, Any]]:
        placeholders = ",".join("?" for _ in TERMINAL_TASK_STATUSES)
        with self.read_conn() as conn:
            rows = conn.execute(
                f"SELECT * FROM tasks WHERE status NOT IN ({placeholders}) ORDER BY created_at ASC",
                tuple(TERMINAL_TASK_STATUSES),
            ).fetchall()
            return [t for t in (self._hydrate_task(r) for r in rows) if t is not None]

    # --- workspace_locks ---

    def get_workspace_lock(self, workspace_id: str) -> dict[str, Any] | None:
        with self.read_conn() as conn:
            row = conn.execute("SELECT * FROM workspace_locks WHERE workspace_id = ?", (workspace_id,)).fetchone()
            return dict(row) if row is not None else None

    def list_workspace_locks(self) -> list[dict[str, Any]]:
        with self.read_conn() as conn:
            rows = conn.execute("SELECT * FROM workspace_locks ORDER BY lock_acquired_at ASC").fetchall()
            return [dict(r) for r in rows]

    def acquire_lock_row(
        self,
        *,
        workspace_id: str,
        workspace_path: str,
        owner_task_id: str,
        owner_agent: str,
        lock_token: str,
        owner_pid: int,
        lease_expires_at: str,
    ) -> bool:
        now = utc_now_iso()
        with self.transaction() as conn:
            existing = conn.execute(
                "SELECT workspace_id FROM workspace_locks WHERE workspace_id = ?",
                (workspace_id,),
            ).fetchone()
            if existing is not None:
                return False
            conn.execute(
                """
                INSERT INTO workspace_locks(
                    workspace_id, workspace_path, owner_task_id, owner_agent,
                    lock_token, owner_pid, lock_acquired_at, heartbeat_at, lease_expires_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    workspace_id,
                    workspace_path,
                    owner_task_id,
                    owner_agent,
                    lock_token,
                    owner_pid,
                    now,
                    now,
                    lease_expires_at,
                ),
            )
            return True

    def refresh_lock_heartbeat(self, workspace_id: str, lock_token: str, lease_expires_at: str) -> bool:
        now = utc_now_iso()
        with self.transaction() as conn:
            cur = conn.execute(
                """
                UPDATE workspace_locks
                SET heartbeat_at = ?, lease_expires_at = ?
                WHERE workspace_id = ? AND lock_token = ?
                """,
                (now, lease_expires_at, workspace_id, lock_token),
            )
            return cur.rowcount > 0

    def release_lock_row(self, workspace_id: str, lock_token: str | None = None) -> bool:
        with self.transaction() as conn:
            if lock_token is not None:
                cur = conn.execute(
                    "DELETE FROM workspace_locks WHERE workspace_id = ? AND lock_token = ?",
                    (workspace_id, lock_token),
                )
            else:
                cur = conn.execute("DELETE FROM workspace_locks WHERE workspace_id = ?", (workspace_id,))
            return cur.rowcount > 0

    # --- approvals ---

    def create_approval(
        self,
        *,
        task_id: str,
        agent_id: str,
        operation: str,
        details: str,
        risk_level: str,
    ) -> dict[str, Any]:
        approval_id = "apr_" + uuid.uuid4().hex[:10]
        now = utc_now_iso()
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO approvals(
                    approval_id, task_id, agent_id, operation, details, risk_level, status, requested_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (approval_id, task_id, agent_id, operation, details, risk_level, ApprovalStatus.PENDING.value, now),
            )
        return self.get_approval(approval_id) or {}

    def get_approval(self, approval_id: str) -> dict[str, Any] | None:
        with self.read_conn() as conn:
            row = conn.execute("SELECT * FROM approvals WHERE approval_id = ?", (approval_id,)).fetchone()
            return dict(row) if row is not None else None

    def list_approvals(self, *, status: str | None = None, task_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if status:
            clauses.append("status = ?")
            params.append(status)
        if task_id:
            clauses.append("task_id = ?")
            params.append(task_id)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(max(1, min(int(limit), 200)))
        with self.read_conn() as conn:
            rows = conn.execute(
                f"SELECT * FROM approvals {where} ORDER BY requested_at DESC LIMIT ?",
                params,
            ).fetchall()
            return [dict(r) for r in rows]

    def respond_approval(
        self,
        approval_id: str,
        *,
        status: str,
        reason: str | None = None,
    ) -> dict[str, Any] | None:
        now = utc_now_iso()
        with self.transaction() as conn:
            row = conn.execute("SELECT status FROM approvals WHERE approval_id = ?", (approval_id,)).fetchone()
            if row is None:
                return None
            if row["status"] != ApprovalStatus.PENDING.value:
                raise ValueError(f"Approval '{approval_id}' is already finalized with status '{row['status']}'.")
            conn.execute(
                """
                UPDATE approvals
                SET status = ?, decision_reason = ?, responded_at = ?
                WHERE approval_id = ?
                """,
                (status, reason, now, approval_id),
            )
        return self.get_approval(approval_id)

    # --- audit_events ---

    def append_audit_event(
        self,
        *,
        event_type: str,
        details: dict[str, Any],
        task_id: str | None = None,
        agent_id: str | None = None,
    ) -> dict[str, Any]:
        event_id = "evt_" + uuid.uuid4().hex[:12]
        now = utc_now_iso()
        payload = json.dumps(details, ensure_ascii=False)
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO audit_events(event_id, task_id, agent_id, event_type, details_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (event_id, task_id, agent_id, event_type, payload, now),
            )
        return {
            "event_id": event_id,
            "task_id": task_id,
            "agent_id": agent_id,
            "event_type": event_type,
            "details": details,
            "created_at": now,
        }

    def list_audit_events(
        self,
        *,
        task_id: str | None = None,
        agent_id: str | None = None,
        event_type: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if task_id:
            clauses.append("task_id = ?")
            params.append(task_id)
        if agent_id:
            clauses.append("agent_id = ?")
            params.append(agent_id)
        if event_type:
            clauses.append("event_type = ?")
            params.append(event_type)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(max(1, min(int(limit), 500)))
        with self.read_conn() as conn:
            rows = conn.execute(
                f"SELECT * FROM audit_events {where} ORDER BY created_at DESC LIMIT ?",
                params,
            ).fetchall()
            events: list[dict[str, Any]] = []
            for row in rows:
                item = dict(row)
                raw = item.pop("details_json", "{}")
                try:
                    item["details"] = json.loads(raw)
                except ValueError:
                    item["details"] = {"raw": raw}
                events.append(item)
            return events
