"""Read-only custom API model adapter (OpenAI-compatible & Anthropic Messages) using Python stdlib.

Security guarantees:
- NEVER stores, logs, or returns plaintext API keys. Only stores environment variable names (`api_key_env`).
- Always read-only (`can_write_workspace = False`): participates in group chat discussion, architecture,
  and code review without executing local commands or mutating workspace files.
- Enforces HTTPS for remote endpoints (allows plain HTTP only for localhost / 127.0.0.1 local LLM servers).
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from bridge_core.models import AgentAdapter, TaskMode, TaskRequest, TaskStatus
from bridge_core.permission_manager import redact_secrets


HANDLE_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,23}$")
ENV_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
RESERVED_HANDLES = frozenset({"antigravity", "agy", "codex", "claude", "claudecode", "workbuddy", "codebuddy", "wb", "all", "user", "system"})
VALID_PROVIDERS = frozenset({"openai_compatible", "anthropic"})


def is_local_base_url(base_url: str) -> bool:
    parsed = urlparse(base_url)
    host = (parsed.hostname or "").lower()
    return host in {"127.0.0.1", "localhost", "::1"}


def validate_custom_agent_spec(
    *,
    handle: str,
    display_name: str,
    provider_type: str,
    base_url: str,
    model: str,
    api_key_env: str,
) -> dict[str, str]:
    """Validate and normalize custom API agent definition."""
    norm_handle = handle.strip().lstrip("@").lower()
    if not HANDLE_RE.match(norm_handle):
        raise ValueError("Handle must be 2-24 chars: lowercase letters, digits, '-' or '_'.")
    if norm_handle in RESERVED_HANDLES:
        raise ValueError(f"Handle '@{norm_handle}' is reserved for a built-in agent.")

    clean_name = display_name.strip() or norm_handle
    prov = provider_type.strip().lower()
    if prov not in VALID_PROVIDERS:
        raise ValueError(f"Unsupported provider_type '{provider_type}'. Must be 'openai_compatible' or 'anthropic'.")

    clean_url = base_url.strip().rstrip("/")
    parsed = urlparse(clean_url)
    if parsed.scheme == "https":
        if not parsed.netloc:
            raise ValueError("base_url must include a valid host.")
    elif parsed.scheme == "http":
        if not is_local_base_url(clean_url):
            raise ValueError("Plain http:// base_url is only allowed for localhost / 127.0.0.1; use https:// for remote APIs.")
    else:
        raise ValueError("base_url must start with https:// (or http://localhost for local servers).")

    clean_model = model.strip()
    if not clean_model:
        raise ValueError("Model name is required.")

    clean_env = api_key_env.strip()
    if clean_env:
        if not ENV_NAME_RE.match(clean_env):
            raise ValueError(
                "api_key_env must be an environment variable name (e.g. DEEPSEEK_API_KEY), NOT a raw secret key."
            )
    elif not is_local_base_url(clean_url):
        raise ValueError("Remote API endpoints require an api_key_env environment variable name.")

    return {
        "handle": norm_handle,
        "display_name": clean_name,
        "provider_type": prov,
        "base_url": clean_url,
        "model": clean_model,
        "api_key_env": clean_env,
    }


def _resolve_endpoint(provider_type: str, base_url: str) -> str:
    clean = base_url.rstrip("/")
    if provider_type == "anthropic":
        if clean.endswith("/messages"):
            return clean
        if clean.endswith("/v1"):
            return f"{clean}/messages"
        return f"{clean}/v1/messages"
    # openai_compatible
    if clean.endswith("/chat/completions"):
        return clean
    if clean.endswith("/v1"):
        return f"{clean}/chat/completions"
    return f"{clean}/v1/chat/completions"


class ApiAgentAdapter(AgentAdapter):
    """Read-only HTTP API model adapter for group chat discussion & review."""

    adapter_type = "custom_api"
    agent_kind = "api"
    can_write_workspace = False

    def __init__(self, spec: dict[str, Any]) -> None:
        self.agent_id = str(spec["agent_id"])
        self.handle = str(spec["handle"]).lower()
        self.display_name = str(spec["display_name"])
        self.provider_type = str(spec["provider_type"])
        self.base_url = str(spec["base_url"])
        self.model = str(spec["model"])
        self.api_key_env = str(spec.get("api_key_env") or "")
        self.system_prompt = str(spec.get("system_prompt") or "")
        self.enabled = bool(spec.get("enabled", True))
        self._lock = threading.Lock()
        self._task_states: dict[str, dict[str, Any]] = {}

    def _read_api_key(self) -> str:
        if not self.api_key_env:
            return ""
        return os.environ.get(self.api_key_env, "").strip()

    def env_configured(self) -> bool:
        if not self.api_key_env and is_local_base_url(self.base_url):
            return True
        return bool(self._read_api_key())

    def health_check(self) -> dict[str, Any]:
        configured = self.env_configured()
        errors: list[str] = []
        if not configured:
            errors.append(f"Environment variable '{self.api_key_env}' is not set.")
        return {
            "agent_id": self.agent_id,
            "display_name": self.display_name,
            "adapter_type": self.adapter_type,
            "agent_kind": self.agent_kind,
            "handle": self.handle,
            "can_write_workspace": False,
            "ok": bool(self.enabled and configured),
            "binary_path": self.base_url,
            "version": f"{self.provider_type} · {self.model}",
            "api_key_env": self.api_key_env,
            "env_configured": configured,
            "errors": errors,
        }

    def list_models(self) -> dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "models": [{"id": self.model, "display_name": self.model}],
            "supported_reasoning_efforts": [],
        }

    def _call_api(self, prompt: str, *, model_override: str | None = None, timeout_sec: float = 120.0) -> tuple[str, str, dict[str, Any] | None]:
        api_key = self._read_api_key()
        if self.api_key_env and not api_key:
            raise RuntimeError(f"Environment variable '{self.api_key_env}' is not set on this machine.")

        chosen_model = (model_override or self.model).strip()
        endpoint = _resolve_endpoint(self.provider_type, self.base_url)
        sys_msg = (
            self.system_prompt.strip()
            or "You are a concise, technically rigorous software engineering advisor in a multi-agent group chat. You are read-only and do not directly execute local commands."
        )

        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.provider_type == "anthropic":
            if api_key:
                headers["x-api-key"] = api_key
            headers["anthropic-version"] = "2023-06-01"
            body: dict[str, Any] = {
                "model": chosen_model,
                "max_tokens": 2048,
                "system": sys_msg,
                "messages": [{"role": "user", "content": prompt}],
            }
        else:
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"
            body = {
                "model": chosen_model,
                "messages": [
                    {"role": "system", "content": sys_msg},
                    {"role": "user", "content": prompt},
                ],
            }

        req = Request(endpoint, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST")
        try:
            with urlopen(req, timeout=max(5.0, float(timeout_sec))) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
        except HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read().decode("utf-8", errors="replace")[:500]
            except Exception:
                pass
            raise RuntimeError(redact_secrets(f"API HTTP {exc.code}: {err_body or exc.reason}")) from exc
        except URLError as exc:
            raise RuntimeError(redact_secrets(f"API connection error: {exc.reason}")) from exc

        data = json.loads(raw)
        if self.provider_type == "anthropic":
            blocks = data.get("content") or []
            text_parts = [b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("type") == "text"]
            text = "\n".join(p for p in text_parts if p).strip()
            usage = data.get("usage") if isinstance(data.get("usage"), dict) else None
            actual_model = str(data.get("model") or chosen_model)
            return redact_secrets(text), actual_model, usage

        choices = data.get("choices") or []
        text = ""
        if choices and isinstance(choices[0], dict):
            msg = choices[0].get("message") or {}
            if isinstance(msg, dict) and isinstance(msg.get("content"), str):
                text = msg["content"].strip()
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else None
        actual_model = str(data.get("model") or chosen_model)
        return redact_secrets(text), actual_model, usage

    def test_connection(self) -> dict[str, Any]:
        t0 = time.monotonic()
        try:
            text, actual_model, _ = self._call_api("Reply with OK.", timeout_sec=20.0)
            return {
                "ok": True,
                "agent_id": self.agent_id,
                "model": actual_model,
                "latency_ms": int((time.monotonic() - t0) * 1000),
                "preview": text[:120],
            }
        except Exception as exc:
            return {
                "ok": False,
                "agent_id": self.agent_id,
                "latency_ms": int((time.monotonic() - t0) * 1000),
                "error": redact_secrets(str(exc)),
            }

    def start_task(self, task: TaskRequest) -> dict[str, Any]:
        if task.mode == TaskMode.WORKSPACE_WRITE.value:
            return {
                "status": TaskStatus.FAILED.value,
                "text": "",
                "model": self.model,
                "error": f"API agent '@{self.handle}' is read-only and cannot modify workspace files directly.",
            }
        with self._lock:
            self._task_states[task.task_id] = {"task_id": task.task_id, "status": TaskStatus.RUNNING.value}
        if task.progress_cb:
            task.progress_cb(f"Calling {self.display_name} ({self.model})")
        try:
            text, actual_model, usage = self._call_api(
                task.prompt,
                model_override=task.model,
                timeout_sec=min(180.0, float(task.timeout_sec)),
            )
            with self._lock:
                cancelled = self._task_states.get(task.task_id, {}).get("cancelled", False)
                self._task_states[task.task_id]["status"] = (
                    TaskStatus.CANCELLED.value if cancelled else TaskStatus.COMPLETED.value
                )
            if cancelled:
                return {"status": TaskStatus.CANCELLED.value, "text": "", "model": actual_model, "error": "Task cancelled."}
            return {
                "status": TaskStatus.COMPLETED.value,
                "text": text,
                "model": actual_model,
                "reasoning_effort": None,
                "session_id": None,
                "conversation_id": None,
                "token_usage": usage,
                "error": None,
            }
        except Exception as exc:
            err = redact_secrets(str(exc))
            with self._lock:
                self._task_states[task.task_id]["status"] = TaskStatus.FAILED.value
            return {
                "status": TaskStatus.FAILED.value,
                "text": "",
                "model": task.model or self.model,
                "error": err,
            }

    def get_task_status(self, task_id: str) -> dict[str, Any]:
        with self._lock:
            return dict(self._task_states.get(task_id) or {"task_id": task_id, "status": "unknown"})

    def cancel_task(self, task_id: str) -> dict[str, Any]:
        with self._lock:
            entry = self._task_states.setdefault(task_id, {"task_id": task_id})
            entry["cancelled"] = True
            entry["status"] = TaskStatus.CANCELLED.value
        return {"task_id": task_id, "status": TaskStatus.CANCELLED.value}
