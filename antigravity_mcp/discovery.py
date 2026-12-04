"""Antigravity CLI (`agy`) binary discovery, version detection, and model listing."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from typing import Any

from antigravity_mcp.models import AntigravityModel


def find_antigravity_exe(explicit_path: str | None = None) -> str:
    """Locate the local official Antigravity CLI executable (`agy` / `agy.exe`)."""
    candidates: list[str] = []

    if explicit_path and explicit_path.strip():
        candidates.append(explicit_path.strip())

    env_bin = os.environ.get("AGY_BIN", "").strip()
    if env_bin:
        candidates.append(env_bin)

    which_bin = shutil.which("agy")
    if which_bin:
        candidates.append(which_bin)

    if sys.platform == "win32":
        local_app = os.environ.get("LOCALAPPDATA", "").strip()
        if local_app:
            candidates.append(str(Path(local_app) / "agy" / "bin" / "agy.exe"))
        candidates.append(str(Path.home() / "AppData" / "Local" / "agy" / "bin" / "agy.exe"))
    else:
        candidates.extend(
            [
                str(Path.home() / ".local" / "bin" / "agy"),
                "/usr/local/bin/agy",
                "/opt/homebrew/bin/agy",
            ]
        )

    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return os.path.normpath(candidate)

    raise FileNotFoundError(
        "Unable to locate Antigravity CLI (`agy`). Install Antigravity CLI or set AGY_BIN."
    )


def get_antigravity_version(exe: str, *, timeout_sec: float = 10.0) -> str | None:
    """Query `agy --version` and return the trimmed version string or None."""
    try:
        proc = subprocess.run(
            [exe, "--version"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_sec,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    output = (proc.stdout or proc.stderr or "").strip()
    if proc.returncode != 0 or not output:
        return None
    return output.splitlines()[0].strip()


def list_antigravity_models(exe: str, *, timeout_sec: float = 20.0) -> list[dict[str, Any]]:
    """Query `agy models` and parse `<model_id>\\t<display_name>` entries."""
    proc = subprocess.run(
        [exe, "models"],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_sec,
        check=False,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"Failed to list Antigravity models: {err or f'exit {proc.returncode}'}")

    models: list[AntigravityModel] = []
    for raw_line in proc.stdout.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if "\t" in line:
            model_id, display_name = line.split("\t", 1)
            model_id = model_id.strip()
            display_name = display_name.strip() or model_id
        else:
            parts = line.split(None, 1)
            model_id = parts[0].strip()
            display_name = parts[1].strip() if len(parts) > 1 else model_id
        if model_id:
            models.append(AntigravityModel(id=model_id, display_name=display_name))

    return [{"id": m.id, "display_name": m.display_name} for m in models]


def get_antigravity_usage(exe: str, *, timeout_sec: float = 20.0) -> dict[str, Any]:
    """Query `agy usage --json` and normalize Gemini + Claude/GPT 5h & weekly quotas."""
    try:
        proc = subprocess.run(
            [exe, "usage", "--json"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_sec,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return {
            "available": False,
            "reason": str(exc),
            "groups": [],
            "fetched_at": int(time.time()),
        }

    raw_out = (proc.stdout or "").strip()
    if proc.returncode != 0 or not raw_out:
        err = (proc.stderr or raw_out or f"exit {proc.returncode}").strip()
        return {
            "available": False,
            "reason": err,
            "groups": [],
            "fetched_at": int(time.time()),
        }

    groups: list[dict[str, Any]] = []
    description = ""
    try:
        parsed = json.loads(raw_out)
        cmd_data = (parsed.get("command") or {}).get("data") or {}
        description = str(cmd_data.get("description") or "")
        for grp in cmd_data.get("groups") or []:
            buckets_out: list[dict[str, Any]] = []
            for b in grp.get("buckets") or []:
                frac = b.get("remaining_fraction")
                rem_pct = max(0, min(100, round(float(frac) * 100))) if frac is not None else None
                reset_time = b.get("reset_time")
                if reset_time == "1970-01-01T00:00:00Z":
                    reset_time = None
                buckets_out.append(
                    {
                        "id": b.get("id") or "",
                        "name": b.get("name") or "",
                        "window": b.get("window") or "",
                        "remaining_percent": rem_pct,
                        "used_percent": (100 - rem_pct) if rem_pct is not None else None,
                        "reset_time": reset_time,
                        "description": b.get("description") or "",
                    }
                )
            groups.append(
                {
                    "name": grp.get("name") or "",
                    "description": grp.get("description") or "",
                    "buckets": buckets_out,
                }
            )
    except (ValueError, TypeError):
        # Fallback: parse tab-separated text lines `<group>\t<bucket>\t<pct>%\t<reset>`
        by_group: dict[str, list[dict[str, Any]]] = {}
        for line in raw_out.splitlines():
            parts = [p.strip() for p in line.split("\t")]
            if len(parts) < 3:
                continue
            g_name, b_name, pct_raw = parts[0], parts[1], parts[2]
            reset_t = parts[3] if len(parts) >= 4 and parts[3] != "1970-01-01T00:00:00Z" else None
            m = re.search(r"(\d+)", pct_raw)
            rem_pct = max(0, min(100, int(m.group(1)))) if m else None
            win = "5h" if "five hour" in b_name.lower() or "5h" in b_name.lower() else "weekly"
            by_group.setdefault(g_name, []).append(
                {
                    "id": f"{g_name}-{win}",
                    "name": b_name,
                    "window": win,
                    "remaining_percent": rem_pct,
                    "used_percent": (100 - rem_pct) if rem_pct is not None else None,
                    "reset_time": reset_t,
                    "description": "",
                }
            )
        groups = [{"name": k, "description": "", "buckets": v} for k, v in by_group.items()]

    return {
        "available": bool(groups),
        "description": description,
        "groups": groups,
        "fetched_at": int(time.time()),
    }
