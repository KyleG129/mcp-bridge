"""Structured Task Brief & Rework Brief generator (no raw chat log dumping)."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class TaskBrief:
    goal: str
    background: str = ""
    allowed_scope: str = "Registered workspace only."
    forbidden: str = (
        "Do not modify files outside the workspace, do not touch credentials/secrets, "
        "do not push to remote or force-reset/clean git history, do not perform recursive delegation."
    )
    technical_constraints: str = ""
    acceptance_criteria: str = ""
    current_state: str = ""
    return_requirements: str = (
        "Return a concise summary of changes, modified file list, diff summary, "
        "verification/test results, and any remaining issues."
    )
    extra_notes: list[str] = field(default_factory=list)

    def render(self) -> str:
        sections = [
            ("# Task Brief", ""),
            ("## 目标", self.goal.strip()),
            ("## 项目背景", (self.background or "按当前工作区代码结构执行。").strip()),
            ("## 修改范围", self.allowed_scope.strip()),
            ("## 禁止事项", self.forbidden.strip()),
            ("## 技术约束", (self.technical_constraints or "保持与现有代码和依赖兼容。").strip()),
            ("## 验收标准", (self.acceptance_criteria or "代码可运行并通过相关测试。").strip()),
            ("## 当前状态", (self.current_state or "首次委派执行。").strip()),
            ("## 返回要求", self.return_requirements.strip()),
        ]
        lines: list[str] = []
        for header, body in sections:
            lines.append(header)
            if body:
                lines.append("")
                lines.append(body)
            lines.append("")
        if self.extra_notes:
            lines.append("## 补充说明")
            lines.append("")
            for note in self.extra_notes:
                lines.append(f"- {note}")
            lines.append("")
        return "\n".join(lines).strip() + "\n"


def ensure_structured_task_brief(
    prompt: str,
    *,
    workspace: str,
    mode: str,
    leader_agent: str,
    executor_agent: str,
) -> str:
    """Wrap plain prompts into the canonical 8-section Task Brief if not already structured."""
    stripped = (prompt or "").strip()
    if stripped.startswith("# Task Brief") and "## 目标" in stripped and "## 禁止事项" in stripped:
        return stripped
    scope = (
        f"Read-only inspection inside `{workspace}` (no file writes allowed)."
        if mode == "read-only"
        else f"Controlled edits strictly inside `{workspace}`."
    )
    brief = TaskBrief(
        goal=stripped,
        background=f"Delegated via Bidirectional AI Bridge (leader={leader_agent}, executor={executor_agent}, mode={mode}).",
        allowed_scope=scope,
    )
    return brief.render()


def build_rework_brief(
    *,
    original_prompt: str,
    previous_summary: str,
    failure_reason: str,
    acceptance_criteria: str,
    rework_round: int,
    max_rework_rounds: int,
    workspace: str,
) -> str:
    """Build a strict rework brief enforcing clear failure reasons and non-weakened tests."""
    brief = TaskBrief(
        goal=f"[Rework Round {rework_round}/{max_rework_rounds}] Fix review/verification issues from previous task.",
        background=f"Original task request:\n{original_prompt[:1500]}",
        allowed_scope=f"Controlled edits strictly inside `{workspace}`.",
        forbidden=(
            "Do NOT delete or weaken tests or acceptance criteria to make tests pass. "
            "Do NOT modify files outside the workspace, touch secrets, or push/force-reset git history."
        ),
        acceptance_criteria=acceptance_criteria.strip(),
        current_state=(
            f"Previous attempt summary:\n{(previous_summary or 'N/A')[:1200]}\n\n"
            f"Failure / Review Reason:\n{failure_reason.strip()}"
        ),
    )
    return brief.render()
