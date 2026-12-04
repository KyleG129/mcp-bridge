"""Strict workspace allowlist and path boundary guard (Windows & POSIX safe)."""

from __future__ import annotations

import os
from pathlib import Path
import re
from typing import Iterable

from bridge_core.state_store import workspace_id_for_path


class WorkspaceSecurityError(PermissionError):
    """Raised when a workspace or file path violates security boundaries."""


_TRAVERSAL_PART_RE = re.compile(r"(?:^|[\\/])\.\.(?:[\\/]|$)")


def _is_within(root_real: str, candidate_real: str) -> bool:
    """Return True iff candidate_real is root_real or strictly inside it."""
    norm_root = os.path.normcase(os.path.normpath(root_real))
    norm_cand = os.path.normcase(os.path.normpath(candidate_real))
    try:
        common = os.path.commonpath([norm_root, norm_cand])
    except ValueError:
        # Different drives on Windows (e.g. C:\ vs E:\)
        return False
    return common == norm_root


def _resolve_including_nonexistent(path: Path) -> str:
    """Resolve symlinks/junctions for existing ancestors while preserving non-existent tail."""
    # Walk up until we find an existing ancestor so symlinks anywhere in the prefix are resolved.
    tail_parts: list[str] = []
    cur = path
    while not cur.exists():
        parent = cur.parent
        if parent == cur:
            break
        tail_parts.append(cur.name)
        cur = parent
    resolved_base = os.path.realpath(str(cur))
    if not tail_parts:
        return resolved_base
    return os.path.normpath(os.path.join(resolved_base, *reversed(tail_parts)))


class WorkspaceGuard:
    """Validates workspace registration, canonical paths, symlinks, and file boundaries."""

    def __init__(self, allowed_workspaces: Iterable[str]) -> None:
        self._roots: dict[str, str] = {}  # workspace_id -> canonical real path
        self.set_allowed_workspaces(allowed_workspaces)

    def set_allowed_workspaces(self, allowed_workspaces: Iterable[str]) -> None:
        roots: dict[str, str] = {}
        for raw in allowed_workspaces:
            if not raw or not isinstance(raw, str):
                continue
            cleaned = raw.strip()
            if not cleaned:
                continue
            real = os.path.realpath(os.path.abspath(os.path.expanduser(cleaned)))
            ws_id = workspace_id_for_path(real)
            roots[ws_id] = real
        self._roots = roots

    @property
    def registered_workspaces(self) -> list[dict[str, str]]:
        return [
            {
                "workspace_id": ws_id,
                "canonical_path": real_path,
                "display_name": Path(real_path).name or real_path,
            }
            for ws_id, real_path in sorted(self._roots.items(), key=lambda kv: kv[1].lower())
        ]

    def resolve_workspace(self, workspace: str) -> tuple[str, str]:
        """Validate a workspace path or workspace_id against the allowlist.

        Returns (workspace_id, canonical_workspace_path).
        """
        if not isinstance(workspace, str) or not workspace.strip():
            raise WorkspaceSecurityError("Workspace must be a non-empty registered path or workspace_id.")
        raw = workspace.strip()

        if raw in self._roots:
            root = self._roots[raw]
            if not os.path.isdir(root):
                raise WorkspaceSecurityError(f"Registered workspace directory does not exist: {root}")
            return raw, root

        if _TRAVERSAL_PART_RE.search(raw):
            raise WorkspaceSecurityError(f"Path traversal ('..') is forbidden in workspace path: {raw}")

        if not os.path.isabs(raw):
            raise WorkspaceSecurityError(f"Workspace path must be absolute or a registered workspace_id: {raw}")

        real_target = os.path.realpath(raw)
        if not os.path.isdir(real_target):
            raise WorkspaceSecurityError(f"Workspace directory does not exist: {raw}")

        for ws_id, root in self._roots.items():
            if _is_within(root, real_target):
                return ws_id, root

        raise WorkspaceSecurityError(
            f"Workspace '{raw}' is not in the registered allowlist. "
            "Add it to [workspaces].allowed in bridge.toml before delegating tasks."
        )

    def validate_path_in_workspace(
        self,
        workspace_root: str,
        target_path: str | Path,
        *,
        allow_nonexistent: bool = True,
    ) -> str:
        """Validate that target_path (existing or new) resolves strictly inside workspace_root."""
        if target_path is None:
            raise WorkspaceSecurityError("Target path cannot be empty.")
        raw_str = str(target_path).strip()
        if not raw_str:
            raise WorkspaceSecurityError("Target path cannot be empty.")
        if "\x00" in raw_str:
            raise WorkspaceSecurityError("Null byte is forbidden in file paths.")
        if _TRAVERSAL_PART_RE.search(raw_str):
            raise WorkspaceSecurityError(f"Path traversal ('..') is rejected: {raw_str}")

        _, registered_root = self.resolve_workspace(workspace_root)
        ws_real = os.path.realpath(registered_root)

        candidate = Path(raw_str)
        if not candidate.is_absolute():
            candidate = Path(ws_real) / candidate

        # Also check symlink target directly if the final leaf itself is a symlink (even broken symlink).
        if os.path.islink(str(candidate)):
            resolved_leaf = os.path.realpath(str(candidate))
            if not _is_within(ws_real, resolved_leaf):
                raise WorkspaceSecurityError(
                    f"Symlink '{raw_str}' escapes workspace boundary '{ws_real}' -> '{resolved_leaf}'."
                )

        if not allow_nonexistent and not candidate.exists():
            raise WorkspaceSecurityError(f"Target path does not exist: {raw_str}")

        resolved_target = _resolve_including_nonexistent(candidate)
        if not _is_within(ws_real, resolved_target):
            raise WorkspaceSecurityError(
                f"Target path '{raw_str}' resolves outside workspace '{ws_real}' (resolved: '{resolved_target}')."
            )

        return resolved_target

    def check_changed_files_within_workspace(
        self,
        workspace_root: str,
        changed_paths: Iterable[str],
    ) -> list[str]:
        """Return any paths from changed_paths that escape workspace_root."""
        violations: list[str] = []
        for rel_or_abs in changed_paths:
            try:
                self.validate_path_in_workspace(workspace_root, rel_or_abs, allow_nonexistent=True)
            except WorkspaceSecurityError:
                violations.append(rel_or_abs)
        return violations
