"""Install or sync the mcp-bridge skill into Antigravity and Codex skill folders."""

from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import sys


SKILL_NAME = "mcp-bridge"
LEGACY_SKILL_NAMES = ("bidirectional-bridge",)

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL_SRC_MD = REPO_ROOT / "examples" / "skills" / SKILL_NAME / "SKILL.md"
SETUP_SCRIPT_SRC = REPO_ROOT / "scripts" / "bridge_setup.py"


def _copy_if_different(src: Path, dst: Path) -> None:
    if dst.exists() and src.resolve() == dst.resolve():
        return
    shutil.copy2(src, dst)


def install_skill_to(target_skill_dir: Path, *, write_repo_pointer: bool = False) -> Path:
    target_skill_dir.mkdir(parents=True, exist_ok=True)
    scripts_dir = target_skill_dir / "scripts"
    scripts_dir.mkdir(parents=True, exist_ok=True)
    _copy_if_different(SKILL_SRC_MD, target_skill_dir / "SKILL.md")
    _copy_if_different(SETUP_SCRIPT_SRC, scripts_dir / "bridge_setup.py")
    pointer_file = target_skill_dir / ".repo_root"
    if write_repo_pointer:
        pointer_file.write_text(str(REPO_ROOT.resolve()) + "\n", encoding="utf-8")
    elif pointer_file.exists():
        pointer_file.unlink()
    return target_skill_dir


def cleanup_legacy_dirs(parent_skills_dir: Path) -> None:
    for old_name in LEGACY_SKILL_NAMES:
        old_dir = parent_skills_dir / old_name
        if old_dir.is_dir():
            shutil.rmtree(old_dir, ignore_errors=True)
            print(f"[CLEAN] removed legacy skill dir: {old_dir}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="安装 mcp-bridge Skill 到 Antigravity 和 Codex")
    parser.add_argument("--antigravity-only", action="store_true")
    parser.add_argument("--codex-only", action="store_true")
    args = parser.parse_args(argv)

    home = Path.home()
    roots: list[tuple[str, Path]] = [("repo-example", REPO_ROOT / "examples" / "skills")]
    if not args.codex_only:
        roots.append(("antigravity", home / ".agents" / "skills"))
    if not args.antigravity_only:
        roots.append(("codex", home / ".codex" / "skills"))

    for label, parent_dir in roots:
        cleanup_legacy_dirs(parent_dir)
        installed = install_skill_to(
            parent_dir / SKILL_NAME,
            write_repo_pointer=(label != "repo-example"),
        )
        print(f"[OK] {label}: {installed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
