"""One-command setup & workspace registration helper for the bidirectional-bridge skill.

Usage examples:
  python bridge_setup.py status --workspace "C:/path/to/project"
  python bridge_setup.py setup --workspace "C:/path/to/project" --leader antigravity --register-mcp
  python bridge_setup.py switch-leader --leader codex
  python bridge_setup.py remove-workspace --workspace "C:/path/to/project"
  python bridge_setup.py console --port 8765
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tomllib
from typing import Any


def _read_repo_root_pointer(script_path: Path) -> Path | None:
    """Read optional local .repo_root pointer written by install_skill.py in user skill dirs."""
    for pointer in (script_path.parent.parent / ".repo_root", script_path.parent / ".repo_root"):
        if pointer.is_file():
            raw = pointer.read_text(encoding="utf-8").strip()
            if raw:
                return Path(raw).expanduser()
    return None


def resolve_repo_root(explicit: str | None = None) -> Path:
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit).expanduser())
    env_root = os.environ.get("BRIDGE_REPO_ROOT", "").strip()
    if env_root:
        candidates.append(Path(env_root).expanduser())
    here = Path(__file__).resolve()
    # Local pointer file written by install_skill.py inside ~/.agents/skills/mcp-bridge/ or ~/.codex/skills/mcp-bridge/
    pointer_path = _read_repo_root_pointer(here)
    if pointer_path:
        candidates.append(pointer_path)
    # Running directly inside repo's scripts/ or examples/skills/mcp-bridge/scripts/
    for parent in here.parents:
        if (parent / "run_server.py").is_file() and (parent / "bridge_core").is_dir():
            candidates.append(parent)
            break
    # Running from inside the cloned repo working directory
    cwd = Path.cwd().resolve()
    for parent in (cwd, *cwd.parents):
        if (parent / "run_server.py").is_file() and (parent / "bridge_core").is_dir():
            candidates.append(parent)
            break

    for cand in candidates:
        if (cand / "run_server.py").is_file() and (cand / "bridge_core").is_dir():
            return cand.resolve()
    raise FileNotFoundError(
        "无法定位 mcp-bridge 仓库目录，请先运行 python scripts/install_skill.py，或设置环境变量 BRIDGE_REPO_ROOT / 传入 --repo-root。"
    )


def _format_toml_allowed_array(paths: list[str]) -> str:
    if not paths:
        return "allowed = []"
    lines = ["allowed = ["]
    for idx, p in enumerate(paths):
        escaped = p.replace("\\", "/")
        comma = "," if idx + 1 < len(paths) else ""
        lines.append(f'  {json.dumps(escaped, ensure_ascii=False)}{comma}')
    lines.append("]")
    return "\n".join(lines)


def update_allowed_workspaces_toml(
    config_path: Path,
    *,
    add_workspace: str | None = None,
    remove_workspace: str | None = None,
) -> tuple[list[str], bool]:
    """Safely add/remove a workspace path in bridge.toml while preserving all other settings."""
    if not config_path.is_file():
        raise FileNotFoundError(f"配置文件不存在: {config_path}")

    raw_text = config_path.read_text(encoding="utf-8")
    parsed = tomllib.loads(raw_text)
    existing_raw = list((parsed.get("workspaces") or {}).get("allowed") or [])

    normalized_map: dict[str, str] = {}
    ordered: list[str] = []
    for item in existing_raw:
        if not isinstance(item, str) or not item.strip():
            continue
        real = os.path.realpath(os.path.abspath(os.path.expanduser(item.strip())))
        key = os.path.normcase(real)
        if key not in normalized_map:
            normalized_map[key] = real.replace("\\", "/")
            ordered.append(key)

    changed = False
    if add_workspace:
        real_add = os.path.realpath(os.path.abspath(os.path.expanduser(add_workspace.strip())))
        if not os.path.isdir(real_add):
            raise ValueError(f"目标工作区目录不存在: {add_workspace}")
        key = os.path.normcase(real_add)
        if key not in normalized_map:
            normalized_map[key] = real_add.replace("\\", "/")
            ordered.append(key)
            changed = True

    if remove_workspace:
        real_rm = os.path.realpath(os.path.abspath(os.path.expanduser(remove_workspace.strip())))
        key = os.path.normcase(real_rm)
        if key in normalized_map:
            del normalized_map[key]
            ordered = [k for k in ordered if k != key]
            changed = True

    final_paths = [normalized_map[k] for k in ordered]
    if not changed:
        return final_paths, False

    new_block = _format_toml_allowed_array(final_paths)

    ws_section_re = re.compile(r"(?ms)(^\[workspaces\]\s*\n)(.*?)(?=^\[|\Z)")
    allowed_re = re.compile(r"(?ms)^allowed\s*=\s*\[.*?\]")

    match = ws_section_re.search(raw_text)
    if match:
        header, body = match.group(1), match.group(2)
        if allowed_re.search(body):
            new_body = allowed_re.sub(new_block, body, count=1)
        else:
            new_body = body.rstrip() + ("\n" if body.strip() else "") + new_block + "\n"
        updated = raw_text[: match.start()] + header + new_body + raw_text[match.end() :]
    else:
        updated = raw_text.rstrip() + f"\n\n[workspaces]\n{new_block}\n"

    # Validate TOML before writing atomically
    tomllib.loads(updated)
    tmp_path = config_path.with_suffix(".toml.tmp")
    tmp_path.write_text(updated, encoding="utf-8")
    tmp_path.replace(config_path)
    return final_paths, True


def _run_cmd(argv: list[str], timeout_sec: float = 20.0) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            argv,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_sec,
            check=False,
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except (OSError, subprocess.SubprocessError) as exc:
        return -1, "", str(exc)


def _find_launchable_codex_exe(repo_root: Path) -> str | None:
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))
    from codex_mcp.discovery import find_codex_exe_candidates

    for cand in find_codex_exe_candidates():
        code, _, _ = _run_cmd([cand, "--version"], timeout_sec=5.0)
        if code == 0:
            return cand
    return None


def _find_agy_exe(repo_root: Path) -> str | None:
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))
    from antigravity_mcp.discovery import find_antigravity_exe

    try:
        return find_antigravity_exe()
    except FileNotFoundError:
        return None


def inspect_mcp_registrations(repo_root: Path, server_name: str = "agent-bridge") -> dict[str, Any]:
    agy_exe = _find_agy_exe(repo_root)
    codex_exe = _find_launchable_codex_exe(repo_root)

    agy_registered = False
    if agy_exe:
        code, out, err = _run_cmd([agy_exe, "mcp", "list"])
        combined = f"{out}\n{err}"
        agy_registered = code == 0 and bool(re.search(rf"\b{re.escape(server_name)}\b", combined))

    codex_registered = False
    if codex_exe:
        code, out, err = _run_cmd([codex_exe, "mcp", "list"])
        combined = f"{out}\n{err}"
        codex_registered = code == 0 and bool(re.search(rf"\b{re.escape(server_name)}\b", combined))

    return {
        "server_name": server_name,
        "antigravity": {"available": bool(agy_exe), "binary": agy_exe, "registered": agy_registered},
        "codex": {"available": bool(codex_exe), "binary": codex_exe, "registered": codex_registered},
    }


def register_mcp_servers(
    repo_root: Path,
    config_path: Path,
    *,
    server_name: str = "agent-bridge",
    force: bool = False,
) -> dict[str, Any]:
    run_server_py = str((repo_root / "run_server.py").resolve())
    python_exe = sys.executable
    env_arg = f"BRIDGE_CONFIG={config_path.resolve()}"
    current = inspect_mcp_registrations(repo_root, server_name=server_name)
    results: dict[str, Any] = {}

    # 1. Antigravity
    agy_info = current["antigravity"]
    if not agy_info["available"]:
        results["antigravity"] = {"status": "skipped", "reason": "未找到 agy 可执行文件"}
    elif agy_info["registered"] and not force:
        results["antigravity"] = {"status": "already_registered"}
    else:
        code, out, err = _run_cmd(
            [agy_info["binary"], "mcp", "add", "--env", env_arg, server_name, python_exe, run_server_py]
        )
        results["antigravity"] = {
            "status": "registered" if code == 0 else "failed",
            "returncode": code,
            "message": out or err,
        }

    # 2. Codex
    codex_info = current["codex"]
    if not codex_info["available"]:
        results["codex"] = {"status": "skipped", "reason": "未找到可执行的 codex.exe"}
    elif codex_info["registered"] and not force:
        results["codex"] = {"status": "already_registered"}
    else:
        if codex_info["registered"] and force:
            _run_cmd([codex_info["binary"], "mcp", "remove", server_name])
        code, out, err = _run_cmd(
            [codex_info["binary"], "mcp", "add", server_name, "--env", env_arg, "--", python_exe, run_server_py]
        )
        results["codex"] = {
            "status": "registered" if code == 0 else "failed",
            "returncode": code,
            "message": out or err,
        }

    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="双向 AI 编程协作桥接一键配置工具")
    parser.add_argument("--repo-root", default=None, help="antigravity-codex-mcp 仓库路径")
    parser.add_argument("--config", default=None, help="自定义 bridge.toml 路径")
    sub = parser.add_subparsers(dest="command", required=True)

    p_status = sub.add_parser("status", help="查看当前主控、工作区白名单和 MCP 注册状态")
    p_status.add_argument("--workspace", default=os.getcwd(), help="要检查的当前工作目录")

    p_setup = sub.add_parser("setup", help="一键登记工作区、设置主控并可选注册双端 MCP")
    p_setup.add_argument("--workspace", default=os.getcwd(), help="要加入白名单的工作目录")
    p_setup.add_argument("--leader", choices=["antigravity", "codex"], default=None, help="手动选择主控")
    p_setup.add_argument("--register-mcp", action="store_true", help="自动在 Antigravity 和 Codex 中注册 agent-bridge MCP")
    p_setup.add_argument("--force-mcp", action="store_true", help="强制覆盖已存在的 agent-bridge MCP 配置")
    p_setup.add_argument("--doctor", action="store_true", help="配置完成后运行双 Agent 诊断")

    p_leader = sub.add_parser("switch-leader", help="手动切换当前主控")
    p_leader.add_argument("--leader", choices=["antigravity", "codex"], required=True)

    p_rm = sub.add_parser("remove-workspace", help="从工作区白名单移除指定目录")
    p_rm.add_argument("--workspace", required=True)

    p_ui = sub.add_parser("console", help="启动中文双 Agent 本地网页控制台")
    p_ui.add_argument("--port", type=int, default=8765)

    args = parser.parse_args(argv)
    repo_root = resolve_repo_root(args.repo_root)
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))

    from bridge_core.config import load_bridge_config
    from bridge_core.state_store import BridgeStateStore
    from bridge_core.task_router import TaskRouter
    from bridge_core.workspace_guard import WorkspaceGuard

    cfg = load_bridge_config(config_path=args.config, create_default=True)
    store = BridgeStateStore(cfg.db_path)

    if args.command == "status":
        ws_real = os.path.realpath(os.path.abspath(args.workspace))
        guard = WorkspaceGuard(cfg.allowed_workspaces)
        ws_registered = False
        try:
            guard.resolve_workspace(ws_real)
            ws_registered = True
        except Exception:
            ws_registered = False
        report = {
            "repo_root": str(repo_root),
            "config_path": str(cfg.config_path),
            "db_path": str(cfg.db_path),
            "leader_agent": store.get_leader(),
            "checked_workspace": ws_real,
            "checked_workspace_registered": ws_registered,
            "registered_workspaces": guard.registered_workspaces,
            "mcp_registrations": inspect_mcp_registrations(repo_root),
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    if args.command == "switch-leader":
        router = TaskRouter(store, cfg.security)
        res = router.select_leader(args.leader, initiated_by="user")
        print(json.dumps({"ok": True, **res}, ensure_ascii=False, indent=2))
        return 0

    if args.command == "remove-workspace":
        final_paths, changed = update_allowed_workspaces_toml(cfg.config_path, remove_workspace=args.workspace)
        store.sync_workspaces(final_paths)
        print(
            json.dumps(
                {"ok": True, "removed": changed, "registered_workspaces": final_paths},
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    if args.command == "setup":
        final_paths, ws_added = update_allowed_workspaces_toml(cfg.config_path, add_workspace=args.workspace)
        store.sync_workspaces(final_paths)

        leader_result = None
        if args.leader:
            router = TaskRouter(store, cfg.security)
            leader_result = router.select_leader(args.leader, initiated_by="user")

        mcp_result = None
        if args.register_mcp or args.force_mcp:
            mcp_result = register_mcp_servers(repo_root, cfg.config_path, force=args.force_mcp)

        doctor_result = None
        if args.doctor:
            from bridge_core.coordinator import BridgeCoordinator

            coord = BridgeCoordinator(config_path=cfg.config_path)
            try:
                doctor_result = coord.run_doctor()
            finally:
                coord.shutdown()

        needs_reload = bool(
            mcp_result
            and any(
                isinstance(v, dict) and v.get("status") == "registered"
                for v in mcp_result.values()
            )
        )
        output = {
            "ok": True,
            "config_path": str(cfg.config_path),
            "workspace_added": ws_added,
            "workspace": os.path.realpath(os.path.abspath(args.workspace)),
            "registered_workspaces": final_paths,
            "leader_agent": store.get_leader(),
            "leader_change": leader_result,
            "mcp_registration": mcp_result,
            "needs_client_reload_for_mcp": needs_reload,
            "doctor": doctor_result,
        }
        print(json.dumps(output, ensure_ascii=False, indent=2))
        return 0

    if args.command == "console":
        from bridge_core.coordinator import BridgeCoordinator
        from bridge_core.web_console import create_console_server

        coord = BridgeCoordinator(config_path=cfg.config_path)
        server = create_console_server(coord, host="127.0.0.1", port=args.port)
        print(f"双向 AI 编程协作中文控制台已启动: http://127.0.0.1:{args.port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
            coord.shutdown()
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
