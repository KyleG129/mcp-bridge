"""Tests for WorkspaceGuard (T05, T06, T07, T08, T09)."""

from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import unittest

MCP_DIR = Path(__file__).resolve().parents[1]
if str(MCP_DIR) not in sys.path:
    sys.path.insert(0, str(MCP_DIR))

from bridge_core.workspace_guard import WorkspaceGuard, WorkspaceSecurityError


class TestWorkspaceGuard(unittest.TestCase):
    def test_allowlist_create_and_modify_inside_workspace(self) -> None:
        """T05 / T06: Creating and modifying files inside registered workspace is allowed."""
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "robot_ws"
            ws.mkdir()
            existing = ws / "src" / "app.py"
            existing.parent.mkdir()
            existing.write_text("print('ok')\n", encoding="utf-8")

            guard = WorkspaceGuard([str(ws)])
            ws_id, canonical = guard.resolve_workspace(str(ws))
            self.assertTrue(ws_id.startswith("ws_"))
            self.assertEqual(os.path.normcase(canonical), os.path.normcase(os.path.realpath(str(ws))))

            # Existing file inside workspace
            resolved_existing = guard.validate_path_in_workspace(str(ws), str(existing))
            self.assertEqual(os.path.normcase(resolved_existing), os.path.normcase(os.path.realpath(str(existing))))

            # New non-existent file inside nested non-existent subdir
            new_file = ws / "new_dir" / "sub" / "created.py"
            resolved_new = guard.validate_path_in_workspace(str(ws), str(new_file), allow_nonexistent=True)
            self.assertTrue(os.path.normcase(resolved_new).endswith(os.path.normcase(os.path.join("new_dir", "sub", "created.py"))))

            # Windows case insensitivity check
            if sys.platform == "win32":
                upper_ws = str(ws).upper()
                ws_id2, _ = guard.resolve_workspace(upper_ws)
                self.assertEqual(ws_id, ws_id2)

    def test_reject_outside_workspace_and_prefix_spoofing(self) -> None:
        """T07: Files outside workspace and prefix-spoofed sibling dirs (robot_ws_backup) are rejected."""
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "robot_ws"
            sibling = Path(tmp) / "robot_ws_backup"
            ws.mkdir()
            sibling.mkdir()
            outside_file = sibling / "leak.py"
            outside_file.write_text("x = 1\n", encoding="utf-8")

            guard = WorkspaceGuard([str(ws)])

            with self.assertRaises(WorkspaceSecurityError):
                guard.resolve_workspace(str(sibling))

            with self.assertRaises(WorkspaceSecurityError):
                guard.validate_path_in_workspace(str(ws), str(outside_file))

            with self.assertRaises(WorkspaceSecurityError):
                guard.validate_path_in_workspace(str(ws), str(sibling / "brand_new.py"))

    def test_reject_path_traversal(self) -> None:
        """T08: Path traversal with '..' is strictly rejected."""
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "project"
            ws.mkdir()
            guard = WorkspaceGuard([str(ws)])

            for bad in ("../outside.txt", "sub/../../outside.txt", str(ws / ".." / "escape.txt")):
                with self.assertRaises(WorkspaceSecurityError):
                    guard.validate_path_in_workspace(str(ws), bad)

            with self.assertRaises(WorkspaceSecurityError):
                guard.resolve_workspace(str(ws / ".." / "project"))

    def test_reject_symlink_escape(self) -> None:
        """T09: Symlink inside workspace pointing outside workspace is rejected."""
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            outside = Path(tmp) / "secret_dir"
            ws.mkdir()
            outside.mkdir()
            target = outside / "target.txt"
            target.write_text("secret", encoding="utf-8")

            link_path = ws / "escape_link.txt"
            guard = WorkspaceGuard([str(ws)])
            try:
                os.symlink(str(target), str(link_path))
                with self.assertRaises(WorkspaceSecurityError):
                    guard.validate_path_in_workspace(str(ws), str(link_path))
            except OSError:
                # Windows non-elevated accounts cannot create native symlinks; verify the symlink escape logic directly.
                from unittest import mock

                real_orig = os.path.realpath

                def fake_realpath(p: str) -> str:
                    if os.path.normcase(str(p)) == os.path.normcase(str(link_path)):
                        return real_orig(str(target))
                    return real_orig(p)

                with (
                    mock.patch("bridge_core.workspace_guard.os.path.islink", side_effect=lambda p: os.path.normcase(str(p)) == os.path.normcase(str(link_path))),
                    mock.patch("bridge_core.workspace_guard.os.path.realpath", side_effect=fake_realpath),
                ):
                    with self.assertRaises(WorkspaceSecurityError):
                        guard.validate_path_in_workspace(str(ws), str(link_path))


if __name__ == "__main__":
    unittest.main()
