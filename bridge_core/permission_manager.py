"""Permission risk classifier, dangerous operation blocker, allowlist, and secret redactor."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any

from bridge_core.models import RiskLevel, SecurityConfig
from bridge_core.workspace_guard import WorkspaceGuard, WorkspaceSecurityError


@dataclass(slots=True)
class PermissionDecision:
    action: str  # "allow" | "deny" | "require_approval"
    risk_level: str
    reason: str
    matched_rule: str | None = None


# Strictly forbidden high-risk operations (default deny / require explicit approval where noted)
_HARD_DENY_COMMAND_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    ("git_reset_hard", re.compile(r"\bgit\s+reset\s+--hard\b", re.IGNORECASE), "git reset --hard is forbidden."),
    ("git_clean_force", re.compile(r"\bgit\s+clean\s+-[a-z]*f", re.IGNORECASE), "git clean -f/-fd is forbidden."),
    ("git_push", re.compile(r"\bgit\s+push\b", re.IGNORECASE), "Automatic git push is forbidden."),
    (
        "git_merge_main",
        re.compile(r"\bgit\s+merge\b.*\b(main|master)\b|\bgit\s+checkout\s+(main|master)\b.*\bmerge\b", re.IGNORECASE),
        "Automatic merge into main/master branch is forbidden.",
    ),
    (
        "bulk_delete_unix",
        re.compile(r"\brm\s+-[a-z]*r[a-z]*f|\brm\s+-[a-z]*f[a-z]*r", re.IGNORECASE),
        "Recursive force deletion (rm -rf) is forbidden.",
    ),
    (
        "bulk_delete_windows",
        re.compile(
            r"\bremove-item\b[^\n]*-recurse[^\n]*-force|\bremove-item\b[^\n]*-force[^\n]*-recurse|"
            r"\brmdir\s+/s\b|\brd\s+/s\b|\bdel\s+/[sqf]+",
            re.IGNORECASE,
        ),
        "Bulk destructive deletion command is forbidden.",
    ),
    (
        "system_install_or_service",
        re.compile(
            r"\b(winget|choco|scoop)\s+install\b|\bsc(\.exe)?\s+(create|config|delete|start|stop)\b|"
            r"\bnew-service\b|\breg(\.exe)?\s+(add|delete)\b|\bschtasks\b|\bmsiexec\b",
            re.IGNORECASE,
        ),
        "System package installation and service/registry modification are forbidden.",
    ),
    (
        "deploy_production",
        re.compile(
            r"\b(kubectl\s+apply|helm\s+upgrade|terraform\s+apply|docker\s+push|vercel\s+--prod|netlify\s+deploy\s+--prod)\b",
            re.IGNORECASE,
        ),
        "Automated deployment commands are forbidden.",
    ),
    (
        "real_robot_actuation",
        re.compile(
            r"\b(ros2?\s+(launch|run)\b[^\n]*(real|hardware|robot|spray|nozzle|actuator|motor|arm|chassis)|"
            r"cmd_vel|spray_enable|sprayer_start|motor_enable|robot_start|actuate_nozzle)\b",
            re.IGNORECASE,
        ),
        "Real robot startup, motion, and spraying actuation commands are strictly forbidden.",
    ),
]

_SECRET_PATH_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"(^|[\\/])\.env(\.[^\\/\s]+)?$", re.IGNORECASE),
    re.compile(r"(^|[\\/])(\.ssh|\.aws|\.gnupg|\.kube)([\\/]|$)", re.IGNORECASE),
    re.compile(r"(^|[\\/])(id_rsa|id_ed25519|credentials|credentials\.json|secrets\.ya?ml|auth\.json|cookies?\.sqlite|token\.json)$", re.IGNORECASE),
    re.compile(r"\.(pem|key|pfx|p12|jks|keystore)$", re.IGNORECASE),
    re.compile(r"(^|[\\/])\.codex[\\/]auth\.json$", re.IGNORECASE),
]

_SECRET_TEXT_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"(sk-[A-Za-z0-9_-]{16,})"),
    re.compile(r"(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})"),
    re.compile(r"(AIza[0-9A-Za-z\-_]{20,})"),
    re.compile(r"(?i)(api[_-]?key|access[_-]?token|refresh[_-]?token|token|password|cookie|authorization)\s*[:=]\s*['\"]?([^\s'\",;]{8,})"),
]

_READ_ONLY_COMMAND_PREFIXES = (
    "git status",
    "git diff",
    "git log",
    "git show",
    "git branch",
    "git rev-parse",
    "ls",
    "dir",
    "get-childitem",
    "cat",
    "type",
    "get-content",
    "rg ",
    "grep ",
    "findstr ",
    "python --version",
    "pytest --collect-only",
)

_SAFE_TEST_AND_BUILD_PREFIXES = (
    "python ",
    "python3 ",
    "py ",
    "pytest",
    "npm test",
    "npm run test",
    "npm run build",
    "npm run lint",
    "node ",
    "ruff ",
    "flake8 ",
    "mypy ",
)


def redact_secrets(text: str) -> str:
    """Redact potential API keys, tokens, cookies, and passwords before logging/storing."""
    if not text:
        return text
    out = text
    for pat in _SECRET_TEXT_PATTERNS:
        if pat.groups >= 2:
            out = pat.sub(r"\1=[REDACTED]", out)
        else:
            out = pat.sub("[REDACTED]", out)
    return out


class PermissionManager:
    """Evaluates file edits, commands, and prompts against Bridge security rules."""

    def __init__(self, security: SecurityConfig, workspace_guard: WorkspaceGuard) -> None:
        self.security = security
        self.workspace_guard = workspace_guard

    def is_secret_path(self, path_str: str) -> bool:
        normalized = path_str.strip()
        return any(pat.search(normalized) for pat in _SECRET_PATH_PATTERNS)

    def evaluate_file_operation(
        self,
        *,
        workspace_root: str,
        target_path: str,
        operation: str = "write",
        mode: str = "workspace-write",
    ) -> PermissionDecision:
        if self.is_secret_path(target_path):
            return PermissionDecision(
                action="deny",
                risk_level=RiskLevel.HIGH.value,
                reason=f"Access to credential/secret file '{target_path}' is denied by default.",
                matched_rule="secret_file_protection",
            )

        try:
            self.workspace_guard.validate_path_in_workspace(workspace_root, target_path, allow_nonexistent=True)
        except WorkspaceSecurityError as exc:
            return PermissionDecision(
                action="deny",
                risk_level=RiskLevel.HIGH.value,
                reason=str(exc),
                matched_rule="workspace_boundary",
            )

        op = operation.lower()
        if op in {"read", "stat", "list"}:
            return PermissionDecision(
                action="allow",
                risk_level=RiskLevel.LOW.value,
                reason="Read-only file inspection inside registered workspace.",
                matched_rule="workspace_read",
            )

        if mode == "read-only":
            return PermissionDecision(
                action="deny",
                risk_level=RiskLevel.HIGH.value,
                reason=f"Write/delete operation '{op}' is forbidden in read-only task mode.",
                matched_rule="read_only_mode",
            )

        if op in {"delete", "bulk_delete"}:
            return PermissionDecision(
                action="require_approval",
                risk_level=RiskLevel.HIGH.value,
                reason=f"Deleting '{target_path}' requires explicit user approval.",
                matched_rule="file_delete_approval",
            )

        return PermissionDecision(
            action="allow",
            risk_level=RiskLevel.MEDIUM.value,
            reason="Controlled file edit/create within registered workspace.",
            matched_rule="workspace_write",
        )

    def evaluate_command(
        self,
        *,
        command: str,
        workspace_root: str,
        cwd: str | None = None,
        agent_id: str = "codex",
        mode: str = "workspace-write",
    ) -> PermissionDecision:
        cmd = (command or "").strip()
        if not cmd:
            return PermissionDecision(
                action="deny",
                risk_level=RiskLevel.HIGH.value,
                reason="Empty command is not allowed.",
                matched_rule="empty_command",
            )

        if cwd:
            try:
                self.workspace_guard.validate_path_in_workspace(workspace_root, cwd, allow_nonexistent=False)
            except WorkspaceSecurityError as exc:
                return PermissionDecision(
                    action="deny",
                    risk_level=RiskLevel.HIGH.value,
                    reason=f"Command cwd escapes workspace: {exc}",
                    matched_rule="workspace_boundary",
                )

        # Check hard-denied dangerous patterns first.
        for rule_name, pattern, message in _HARD_DENY_COMMAND_PATTERNS:
            if pattern.search(cmd):
                return PermissionDecision(
                    action="deny",
                    risk_level=RiskLevel.HIGH.value,
                    reason=message,
                    matched_rule=rule_name,
                )

        # Check secret file references inside command string.
        for token in re.split(r"[\s\"']+", cmd):
            if token and self.is_secret_path(token):
                return PermissionDecision(
                    action="deny",
                    risk_level=RiskLevel.HIGH.value,
                    reason=f"Command references protected credential/secret path '{token}'.",
                    matched_rule="secret_file_protection",
                )

        lower_cmd = cmd.lower()

        # Check read-only commands.
        if any(lower_cmd == p.strip() or lower_cmd.startswith(p) for p in _READ_ONLY_COMMAND_PREFIXES):
            return PermissionDecision(
                action="allow",
                risk_level=RiskLevel.LOW.value,
                reason="Read-only inspection command.",
                matched_rule="read_only_command",
            )

        if mode == "read-only":
            return PermissionDecision(
                action="deny",
                risk_level=RiskLevel.HIGH.value,
                reason=f"Non-read-only command '{cmd[:120]}' is denied in read-only mode.",
                matched_rule="read_only_mode",
            )

        # Reject shell chaining with suspicious pipes/subshells if not allowlisted.
        has_shell_chain = any(op in cmd for op in ("&&", "||", ";", "|", "`", "$("))

        if agent_id == "antigravity":
            allowlist = [item.lower() for item in self.security.antigravity_command_allowlist]
            if not has_shell_chain and any(lower_cmd == p or lower_cmd.startswith(p + " ") for p in allowlist):
                return PermissionDecision(
                    action="allow",
                    risk_level=RiskLevel.MEDIUM.value,
                    reason="Command matches Antigravity CLI command allowlist.",
                    matched_rule="antigravity_allowlist",
                )
            return PermissionDecision(
                action="require_approval",
                risk_level=RiskLevel.HIGH.value,
                reason="Command is outside Antigravity CLI allowlist and requires explicit approval.",
                matched_rule="antigravity_non_allowlisted",
            )

        # For Codex (inside workspace-write sandbox): allow standard test/build commands without blocking,
        # require human approval for anything else (unknown executables, chained commands, network tools).
        if not has_shell_chain and any(
            lower_cmd == p.strip() or lower_cmd.startswith(p) for p in _SAFE_TEST_AND_BUILD_PREFIXES
        ):
            return PermissionDecision(
                action="allow",
                risk_level=RiskLevel.MEDIUM.value,
                reason="Standard local test/build command inside workspace.",
                matched_rule="safe_test_build_command",
            )

        return PermissionDecision(
            action="require_approval",
            risk_level=RiskLevel.HIGH.value,
            reason=f"Command '{cmd[:160]}' requires user approval before execution.",
            matched_rule="command_approval_required",
        )

    def check_prompt_for_forbidden_intent(self, prompt: str) -> PermissionDecision:
        """Preflight check on delegated prompts for explicitly forbidden system/robot/push commands."""
        # Exclude the '## 禁止事项' section of a structured Task Brief from positive intent matching.
        lines: list[str] = []
        in_forbidden_section = False
        for raw_line in (prompt or "").splitlines():
            stripped = raw_line.strip()
            if stripped.startswith("## "):
                in_forbidden_section = stripped.startswith("## 禁止事项")
            if in_forbidden_section:
                continue
            lines.append(raw_line)
        filtered = "\n".join(lines)
        for rule_name, pattern, message in _HARD_DENY_COMMAND_PATTERNS:
            if pattern.search(filtered):
                return PermissionDecision(
                    action="deny",
                    risk_level=RiskLevel.HIGH.value,
                    reason=f"Prompt requests a forbidden operation ({rule_name}): {message}",
                    matched_rule=rule_name,
                )
        return PermissionDecision(
            action="allow",
            risk_level=RiskLevel.LOW.value,
            reason="Prompt passed preflight safety checks.",
        )

    def evaluate_codex_server_request(
        self,
        *,
        method: str,
        params: dict[str, Any],
        workspace_root: str,
        mode: str,
    ) -> PermissionDecision:
        """Evaluate an official Codex app-server ServerRequest approval payload."""
        if method in {"item/commandExecution/requestApproval", "execCommandApproval"}:
            raw_cmd = params.get("command")
            if isinstance(raw_cmd, list):
                cmd_str = " ".join(str(x) for x in raw_cmd)
            else:
                cmd_str = str(raw_cmd or "")
            return self.evaluate_command(
                command=cmd_str,
                workspace_root=workspace_root,
                cwd=params.get("cwd"),
                agent_id="codex",
                mode=mode,
            )

        if method in {"item/fileChange/requestApproval", "applyPatchApproval"}:
            grant_root = params.get("grantRoot")
            if grant_root:
                decision = self.evaluate_file_operation(
                    workspace_root=workspace_root,
                    target_path=str(grant_root),
                    operation="write",
                    mode=mode,
                )
                if decision.action != "allow":
                    return decision
            file_changes = params.get("fileChanges")
            if isinstance(file_changes, dict):
                for path_key, change in file_changes.items():
                    op = "delete" if isinstance(change, dict) and change.get("type") == "delete" else "write"
                    decision = self.evaluate_file_operation(
                        workspace_root=workspace_root,
                        target_path=str(path_key),
                        operation=op,
                        mode=mode,
                    )
                    if decision.action != "allow":
                        return decision
            if mode == "read-only":
                return PermissionDecision(
                    action="deny",
                    risk_level=RiskLevel.HIGH.value,
                    reason="File modification is forbidden in read-only mode.",
                    matched_rule="read_only_mode",
                )
            return PermissionDecision(
                action="allow",
                risk_level=RiskLevel.MEDIUM.value,
                reason="Workspace-scoped file change request.",
                matched_rule="codex_workspace_file_change",
            )

        if method == "item/permissions/requestApproval":
            return PermissionDecision(
                action="require_approval",
                risk_level=RiskLevel.HIGH.value,
                reason="Additional sandbox/network permission escalation requires explicit user approval.",
                matched_rule="permission_escalation",
            )

        return PermissionDecision(
            action="deny",
            risk_level=RiskLevel.HIGH.value,
            reason=f"Unsupported server approval request method: {method}",
            matched_rule="unsupported_server_request",
        )
