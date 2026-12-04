"""Bridge configuration loader, directory layout, logging, and backup helpers."""

from __future__ import annotations

from datetime import datetime
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import shutil
import sys
import tomllib
from typing import Any

from bridge_core.models import AgentBinaryConfig, BridgeConfig, SecurityConfig


DEFAULT_TOML_TEMPLATE = """# Bidirectional AI Bridge Configuration
# Security Note: Never store API keys, cookies, tokens, or passwords in this file.

[security]
default_mode = "workspace-write"
allow_workspace_only = true
allow_recursive_delegation = false
require_git_audit = true
max_rework_rounds = 2
lock_wait_timeout_sec = 0.0
lock_lease_sec = 90.0
lock_heartbeat_sec = 15.0
approval_timeout_sec = 300.0
codex_approval_policy = "on-request"
antigravity_sandbox = false
antigravity_command_allowlist = [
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
  "mypy"
]

[agents]
# Leave blank for automatic local binary discovery.
codex_bin = ""
antigravity_bin = ""
claude_bin = ""
workbuddy_bin = ""
default_timeout_sec = 600.0

[workspaces]
# Explicitly register allowed project directories before delegating write tasks.
allowed = []
"""


def default_data_dir() -> Path:
    """Resolve platform local app data directory for AgentBridge."""
    env_dir = os.environ.get("BRIDGE_DATA_DIR", "").strip()
    if env_dir:
        return Path(env_dir).expanduser()
    if sys.platform == "win32":
        local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
        if local_app_data:
            return Path(local_app_data) / "AgentBridge"
        return Path.home() / "AppData" / "Local" / "AgentBridge"
    xdg_data = os.environ.get("XDG_DATA_HOME", "").strip()
    if xdg_data:
        return Path(xdg_data) / "AgentBridge"
    return Path.home() / ".local" / "share" / "AgentBridge"


def ensure_data_layout(data_dir: Path) -> tuple[Path, Path, Path, Path]:
    """Create AgentBridge subdirectories (logs, locks, backups) and return paths."""
    data_dir.mkdir(parents=True, exist_ok=True)
    logs_dir = data_dir / "logs"
    locks_dir = data_dir / "locks"
    backups_dir = data_dir / "backups"
    logs_dir.mkdir(parents=True, exist_ok=True)
    locks_dir.mkdir(parents=True, exist_ok=True)
    backups_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / "bridge.db", logs_dir, locks_dir, backups_dir


def _clean_opt_str(value: Any) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def load_bridge_config(
    config_path: str | Path | None = None,
    *,
    data_dir: str | Path | None = None,
    create_default: bool = True,
) -> BridgeConfig:
    """Load bridge.toml and construct a normalized BridgeConfig."""
    env_cfg = os.environ.get("BRIDGE_CONFIG", "").strip()
    resolved_cfg: Path
    if config_path is not None:
        resolved_cfg = Path(config_path).expanduser()
    elif env_cfg:
        resolved_cfg = Path(env_cfg).expanduser()
    else:
        base_dir = Path(data_dir).expanduser() if data_dir is not None else default_data_dir()
        resolved_cfg = base_dir / "bridge.toml"

    if data_dir is not None:
        resolved_data_dir = Path(data_dir).expanduser()
    elif os.environ.get("BRIDGE_DATA_DIR", "").strip():
        resolved_data_dir = Path(os.environ["BRIDGE_DATA_DIR"].strip()).expanduser()
    else:
        resolved_data_dir = resolved_cfg.parent

    db_path, logs_dir, locks_dir, backups_dir = ensure_data_layout(resolved_data_dir)

    if not resolved_cfg.exists() and create_default:
        resolved_cfg.parent.mkdir(parents=True, exist_ok=True)
        resolved_cfg.write_text(DEFAULT_TOML_TEMPLATE, encoding="utf-8")

    raw: dict[str, Any] = {}
    if resolved_cfg.is_file():
        raw = tomllib.loads(resolved_cfg.read_text(encoding="utf-8"))

    sec_raw = raw.get("security") or {}
    ws_raw = raw.get("workspaces") or {}
    ag_raw = raw.get("agents") or {}

    default_security = SecurityConfig()
    allowlist = sec_raw.get("antigravity_command_allowlist")
    if isinstance(allowlist, list):
        clean_allowlist = [str(item).strip() for item in allowlist if str(item).strip()]
    else:
        clean_allowlist = list(default_security.antigravity_command_allowlist)

    security = SecurityConfig(
        default_mode=str(sec_raw.get("default_mode", default_security.default_mode)),
        allow_workspace_only=bool(sec_raw.get("allow_workspace_only", default_security.allow_workspace_only)),
        allow_recursive_delegation=bool(
            sec_raw.get("allow_recursive_delegation", default_security.allow_recursive_delegation)
        ),
        require_git_audit=bool(sec_raw.get("require_git_audit", default_security.require_git_audit)),
        max_rework_rounds=max(0, min(2, int(sec_raw.get("max_rework_rounds", default_security.max_rework_rounds)))),
        lock_wait_timeout_sec=max(0.0, float(sec_raw.get("lock_wait_timeout_sec", default_security.lock_wait_timeout_sec))),
        lock_lease_sec=max(10.0, float(sec_raw.get("lock_lease_sec", default_security.lock_lease_sec))),
        lock_heartbeat_sec=max(2.0, float(sec_raw.get("lock_heartbeat_sec", default_security.lock_heartbeat_sec))),
        approval_timeout_sec=max(10.0, float(sec_raw.get("approval_timeout_sec", default_security.approval_timeout_sec))),
        codex_approval_policy=str(sec_raw.get("codex_approval_policy", default_security.codex_approval_policy)),
        antigravity_sandbox=bool(sec_raw.get("antigravity_sandbox", default_security.antigravity_sandbox)),
        antigravity_command_allowlist=clean_allowlist,
    )

    agents = AgentBinaryConfig(
        codex_bin=_clean_opt_str(ag_raw.get("codex_bin")),
        antigravity_bin=_clean_opt_str(ag_raw.get("antigravity_bin")),
        claude_bin=_clean_opt_str(ag_raw.get("claude_bin")),
        workbuddy_bin=_clean_opt_str(ag_raw.get("workbuddy_bin")),
        default_timeout_sec=max(10.0, float(ag_raw.get("default_timeout_sec", 600.0))),
    )

    allowed_raw = ws_raw.get("allowed") or []
    allowed_workspaces = [str(p).strip() for p in allowed_raw if isinstance(p, str) and p.strip()]

    return BridgeConfig(
        data_dir=resolved_data_dir,
        config_path=resolved_cfg,
        db_path=db_path,
        logs_dir=logs_dir,
        locks_dir=locks_dir,
        backups_dir=backups_dir,
        allowed_workspaces=allowed_workspaces,
        security=security,
        agents=agents,
    )


def setup_bridge_logger(name: str, log_file: Path) -> logging.Logger:
    """Create or retrieve a rotating file logger (never writes to MCP stdout)."""
    logger_name = f"agent_bridge.{name}.{log_file}"
    logger = logging.getLogger(logger_name)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            str(log_file),
            maxBytes=2 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8",
        )
        handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", datefmt="%Y-%m-%dT%H:%M:%S")
        )
        logger.addHandler(handler)
    return logger


def backup_bridge_files(config: BridgeConfig) -> list[str]:
    """Create timestamped backups of bridge.toml and bridge.db in backups/."""
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    created: list[str] = []
    for src in (config.config_path, config.db_path):
        if src.is_file():
            dst = config.backups_dir / f"{src.stem}_{stamp}{src.suffix}"
            shutil.copy2(src, dst)
            created.append(str(dst))
    return created
