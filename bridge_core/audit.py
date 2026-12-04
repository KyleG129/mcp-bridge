"""Git change auditor (pre/post task isolation, unified diff, boundary check) and safe test runner."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import shlex
import subprocess
import time
from typing import Any

from codex_mcp.git_audit import GitSnapshot, _git_root, _run_git, compute_git_delta, get_git_status_map
from bridge_core.permission_manager import PermissionManager, redact_secrets
from bridge_core.workspace_guard import WorkspaceGuard


@dataclass(slots=True)
class PreTaskGitState:
    is_git_repo: bool
    git_root: str | None
    branch: str | None
    head_commit: str | None
    pre_existing_dirty: list[str]
    snapshot: GitSnapshot | None


class GitAuditor:
    """Captures pre/post workspace Git state without misattributing pre-existing edits."""

    def __init__(self, workspace_guard: WorkspaceGuard) -> None:
        self.workspace_guard = workspace_guard

    def capture_before(self, workspace: str) -> PreTaskGitState:
        root = _git_root(workspace)
        if root is None:
            return PreTaskGitState(
                is_git_repo=False,
                git_root=None,
                branch=None,
                head_commit=None,
                pre_existing_dirty=[],
                snapshot=None,
            )
        snapshot = get_git_status_map(workspace)
        branch_proc = _run_git(root, ["rev-parse", "--abbrev-ref", "HEAD"])
        branch = branch_proc.stdout.strip() if branch_proc and branch_proc.returncode == 0 else None
        head_commit = getattr(snapshot, "head", None) if snapshot is not None else None
        dirty = sorted(snapshot.keys()) if snapshot is not None else []
        return PreTaskGitState(
            is_git_repo=True,
            git_root=root,
            branch=branch,
            head_commit=head_commit,
            pre_existing_dirty=dirty,
            snapshot=snapshot,
        )

    def capture_after(self, workspace: str, before: PreTaskGitState) -> dict[str, Any]:
        if not before.is_git_repo or before.snapshot is None:
            return {
                "is_git_repo": False,
                "branch": None,
                "head_before": None,
                "head_after": None,
                "pre_existing_dirty": [],
                "changed_files": [],
                "added_files": [],
                "modified_files": [],
                "deleted_files": [],
                "diff_stat": "",
                "diff_text": "",
                "out_of_workspace_files": [],
            }

        delta = compute_git_delta(workspace, before.snapshot)
        changed_files: list[dict[str, str]] = delta.get("changed_files") or []
        added_files: list[str] = []
        modified_files: list[str] = []
        deleted_files: list[str] = []

        for item in changed_files:
            path = item["path"]
            status = item.get("status", "")
            if status in {"??", "A", "AM"}:
                added_files.append(path)
            elif "D" in status:
                deleted_files.append(path)
            else:
                modified_files.append(path)

        # Build unified diff strictly for files changed during THIS task (not untouched pre-existing dirty files).
        diff_chunks: list[str] = []
        root = before.git_root or _git_root(workspace)
        if root and changed_files:
            tracked_paths = [item["path"] for item in changed_files if item.get("status") != "??"]
            if tracked_paths:
                head_ref = before.head_commit
                args = ["--literal-pathspecs", "diff", *([head_ref] if head_ref else ["--cached"]), "--", *tracked_paths]
                diff_proc = _run_git(root, args, timeout_sec=15.0)
                if diff_proc and diff_proc.returncode == 0 and diff_proc.stdout.strip():
                    diff_chunks.append(diff_proc.stdout.strip())

            # Include previews of newly created untracked files (capped to prevent huge binary dumps).
            for rel_path in added_files:
                full_path = Path(root) / rel_path
                if full_path.is_file():
                    try:
                        raw = full_path.read_bytes()
                        if b"\x00" in raw[:4096]:
                            diff_chunks.append(f"--- /dev/null\n+++ b/{rel_path}\n[binary file, {len(raw)} bytes]")
                        else:
                            text = raw[:16000].decode("utf-8", errors="replace")
                            plus_lines = "\n".join("+" + ln for ln in text.splitlines())
                            diff_chunks.append(f"--- /dev/null\n+++ b/{rel_path}\n@@ -0,0 +1,{len(text.splitlines())} @@\n{plus_lines}")
                    except OSError:
                        pass

        diff_text = redact_secrets("\n\n".join(diff_chunks))
        if len(diff_text) > 120_000:
            diff_text = diff_text[:120_000] + "\n...[diff truncated]"

        # Verify all changed paths stay within workspace root.
        candidate_abs = [
            os.path.join(root, item["path"]) if root else item["path"]
            for item in changed_files
        ]
        out_of_workspace = self.workspace_guard.check_changed_files_within_workspace(workspace, candidate_abs)

        return {
            "is_git_repo": True,
            "branch": before.branch,
            "head_before": delta.get("head_before"),
            "head_after": delta.get("head_after"),
            "pre_existing_dirty": list(before.pre_existing_dirty),
            "changed_files": changed_files,
            "added_files": added_files,
            "modified_files": modified_files,
            "deleted_files": deleted_files,
            "diff_stat": delta.get("diff_stat", ""),
            "diff_text": diff_text,
            "out_of_workspace_files": out_of_workspace,
        }


def run_workspace_test_command(
    *,
    workspace: str,
    command: str,
    permission_manager: PermissionManager,
    timeout_sec: float = 300.0,
) -> dict[str, Any]:
    """Execute a verified, non-destructive test/lint/build command inside a workspace."""
    decision = permission_manager.evaluate_command(
        command=command,
        workspace_root=workspace,
        cwd=workspace,
        agent_id="antigravity",
        mode="workspace-write",
    )
    if decision.action != "allow":
        raise PermissionError(f"Test command rejected by permission policy: {decision.reason}")

    argv = shlex.split(command, posix=(os.name != "nt"))
    if not argv:
        raise ValueError("Test command cannot be empty.")

    t0 = time.monotonic()
    try:
        proc = subprocess.run(
            argv,
            cwd=workspace,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=max(5.0, float(timeout_sec)),
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        return {
            "command": command,
            "passed": False,
            "exit_code": -1,
            "duration_ms": int((time.monotonic() - t0) * 1000),
            "stdout": redact_secrets((exc.stdout or "")[-8000:]) if isinstance(exc.stdout, str) else "",
            "stderr": f"Test command timed out after {timeout_sec:.0f}s.",
        }

    return {
        "command": command,
        "passed": proc.returncode == 0,
        "exit_code": proc.returncode,
        "duration_ms": int((time.monotonic() - t0) * 1000),
        "stdout": redact_secrets(proc.stdout[-8000:]),
        "stderr": redact_secrets(proc.stderr[-8000:]),
    }
