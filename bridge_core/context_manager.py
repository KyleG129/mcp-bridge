"""Crew Context Manager v1 — Layered, token-budget-aware context assembly, pruning, and usage metering.

Design principles (Crew Context Manager v1 spec):
- Zero-LLM-call optimizations first: deduplication, agent-specific assembly, tool output pruning,
  token-budget-aware recent message selection, and structured Handoff Briefs.
- Preserve native CLI session/compaction ownership (`context_owner="native"`); Crew manages full
  request compaction for read-only custom API agents (`context_owner="crew"`).
- Never fabricate exact percentages when a model's context window is unknown (`None`).
- Never delete raw chat messages, tool outputs, tasks, or audit logs; compaction only updates the
  prompt view via versioned `room_summaries`.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import re
import threading
import time
from typing import TYPE_CHECKING, Any

from bridge_core.models import TaskMode
from bridge_core.permission_manager import redact_secrets

if TYPE_CHECKING:
    from bridge_core.coordinator import BridgeCoordinator


VALID_CONTEXT_MODES = frozenset({"light", "balanced", "deep"})
_CJK_RE = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
_CODE_FENCE_RE = re.compile(r"```.*?```", re.DOTALL)
_CONTEXT_OVERFLOW_RE = re.compile(
    r"(context[_ ]length[_ ]exceeded|maximum context length|prompt is too long|too many tokens|input is too long|context window)",
    re.IGNORECASE,
)
_IMPORTANT_LINE_RE = re.compile(
    r"(error|exception|traceback|failed|assertionerror|denied|forbidden|secret|security|exit code|warning)",
    re.IGNORECASE,
)


@dataclass(slots=True)
class AgentContextCapabilities:
    handle: str
    agent_kind: str  # "cli" | "api"
    context_window_tokens: int | None
    max_output_tokens: int | None
    supports_usage_metadata: bool
    supports_session_resume: bool
    supports_native_compaction: bool
    supports_context_inspection: bool
    supports_tool_output_streaming: bool
    context_owner: str  # "native" | "crew"
    token_count_quality: str  # "exact" | "reported" | "estimated" | "unknown"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ContextPolicy:
    """Configurable budget thresholds (never hardcoded globally to 6000 or a single vendor's constant)."""

    warning_ratio: float = 0.70
    compact_ratio: float = 0.80
    hard_guard_ratio: float = 0.90
    recent_ratio_light: float = 0.10
    recent_ratio_balanced: float = 0.16
    recent_ratio_deep: float = 0.24
    # Conservative soft caps used ONLY when model context window is unknown (never shown as exact %).
    soft_cap_light: int = 2400
    soft_cap_balanced: int = 5600
    soft_cap_deep: int = 11000
    compact_cooldown_sec: float = 20.0


@dataclass(slots=True)
class PrunedOutput:
    text: str
    pruned: bool
    original_lines: int
    omitted_lines: int
    ref_id: str | None = None


def estimate_tokens(text: str) -> int:
    """Conservative category-aware token estimator (distinguishes CJK, code/JSON, and Latin prose)."""
    if not text:
        return 0
    code_tokens = 0
    def _count_code(match: re.Match[str]) -> str:
        nonlocal code_tokens
        chunk = match.group(0)
        cjk = len(_CJK_RE.findall(chunk))
        other = max(0, len(chunk) - cjk)
        code_tokens += int(cjk / 1.4) + int(other / 3.1) + 4
        return ""

    remaining = _CODE_FENCE_RE.sub(_count_code, text)
    cjk_count = len(_CJK_RE.findall(remaining))
    non_cjk = max(0, len(remaining) - cjk_count)
    # Slightly conservative for CJK (~1.45 chars/token) & mixed JSON/paths (~3.8 chars/token)
    prose_tokens = int(cjk_count / 1.45) + int(non_cjk / 3.8)
    return max(1, code_tokens + prose_tokens)


def is_context_overflow_error(message: str | None) -> bool:
    if not message:
        return False
    return bool(_CONTEXT_OVERFLOW_RE.search(message))


def prune_tool_output(
    raw_output: str,
    *,
    command: str = "",
    exit_code: int | None = None,
    max_lines: int = 40,
    max_chars: int = 2400,
    ref_id: str | None = None,
) -> PrunedOutput:
    """Zero-LLM-call Tool Output Pruner preserving head, tail, and error/security lines without touching raw logs."""
    clean = (raw_output or "").replace("\r\n", "\n")
    lines = clean.split("\n")
    total = len(lines)
    if total <= max_lines and len(clean) <= max_chars:
        return PrunedOutput(text=clean, pruned=False, original_lines=total, omitted_lines=0, ref_id=ref_id)

    head_n = max(6, min(12, max_lines // 3))
    tail_n = max(10, min(20, max_lines // 2))
    head = lines[:head_n]
    tail = lines[-tail_n:] if total > head_n else []

    middle = lines[head_n : max(head_n, total - tail_n)]
    kept_mid: list[str] = []
    for ln in middle:
        if _IMPORTANT_LINE_RE.search(ln) and len(kept_mid) < 12:
            kept_mid.append(ln)

    omitted = max(0, len(middle) - len(kept_mid))
    header_parts = ["[TOOL OUTPUT PRUNED]"]
    if command:
        header_parts.append(f"Command: {command}")
    if exit_code is not None:
        header_parts.append(f"Exit code: {exit_code}")
    if ref_id:
        header_parts.append(f"Reference: {ref_id}")

    header_block = "\n".join(header_parts)
    mid_block = ("--- Key Errors / Warnings ---\n" + "\n".join(kept_mid)) if kept_mid else ""
    omitted_note = f"[... {omitted} lines omitted (pruned=true, ref={ref_id or 'raw'}) ...]" if omitted > 0 else f"[... pruned=true, ref={ref_id or 'raw'} ...]"

    def _assemble(h_lines: list[str], t_lines: list[str]) -> str:
        blocks = [header_block]
        if h_lines:
            blocks.append("--- Beginning ---\n" + "\n".join(h_lines))
        if mid_block:
            blocks.append(mid_block)
        blocks.append(omitted_note)
        if t_lines:
            blocks.append("--- Ending ---\n" + "\n".join(t_lines))
        return "\n\n".join(blocks)

    h_cur = list(head)
    t_cur = list(tail)
    result = _assemble(h_cur, t_cur)
    # Trim non-essential head first, then leading tail lines — NEVER drop mid_block (errors/security) or final line.
    while len(result) > max_chars and (len(h_cur) > 2 or len(t_cur) > 3):
        if len(h_cur) > 2:
            h_cur.pop()
        elif len(t_cur) > 3:
            t_cur.pop(0)
        result = _assemble(h_cur, t_cur)
    if len(result) > max_chars:
        # Preserve header + key errors/warnings + final 2 lines even under very small max_chars
        h_cur = h_cur[:1]
        t_cur = t_cur[-2:] if len(t_cur) >= 2 else t_cur
        result = _assemble(h_cur, t_cur)

    return PrunedOutput(
        text=result,
        pruned=True,
        original_lines=total,
        omitted_lines=omitted,
        ref_id=ref_id,
    )


def build_handoff_brief(
    *,
    from_agent: str,
    target_agent: str,
    suggested_prompt: str,
    suggested_mode: str,
    workspace_path: str | None,
    source_message: dict[str, Any] | None = None,
    recent_completed: list[dict[str, Any]] | None = None,
) -> str:
    """Build structured Handoff Brief (spec §4.4) tagging confirmed / observed / proposed / unknown."""
    completed_lines: list[str] = []
    file_refs: list[str] = []
    for m in (recent_completed or [])[-4:]:
        if m.get("sender_type") == "agent" and m.get("status") == "completed":
            snippet = str(m.get("content") or "").strip().replace("\n", " ")[:180]
            if snippet:
                completed_lines.append(f"- [observed] {m.get('sender_name')} ({m.get('message_id')}): {snippet}")
            if m.get("task_id"):
                file_refs.append(f"- task_id={m['task_id']} (changed_files={m.get('diff_files_count', 0)})")

    if source_message and source_message.get("task_id"):
        ref = f"- source task_id={source_message['task_id']} (message_id={source_message.get('message_id')})"
        if ref not in file_refs:
            file_refs.insert(0, ref)

    constraints = [
        f"- [confirmed] Execution mode: {suggested_mode}",
        f"- [confirmed] Workspace: {workspace_path or 'none (discussion only)'}",
        "- [confirmed] Never auto-commit or push changes; stay strictly inside allowlisted workspace.",
    ]

    blocks = [
        "[HANDOFF BRIEF]",
        f"Objective:\n- [confirmed] User-approved handoff from @{from_agent} to @{target_agent}",
        "Completed:\n" + ("\n".join(completed_lines) if completed_lines else "- [unknown] No prior completed tasks recorded in this room."),
        f"Remaining:\n- [confirmed] {suggested_prompt.strip()}",
        "Decisions:\n- [confirmed] User explicitly approved this handoff.",
        "Constraints:\n" + "\n".join(constraints),
        "Relevant Files:\n" + ("\n".join(file_refs) if file_refs else "- [unknown] Inspect bound workspace as needed."),
        "Risks:\n- [proposed] Verify assumptions directly against workspace files before editing.",
        f"Requested Action:\n- {suggested_prompt.strip()}",
    ]
    return "\n\n".join(blocks)


def capabilities_for_agent(agent_meta: dict[str, Any]) -> AgentContextCapabilities:
    """Build honest AgentContextCapabilities without guessing unknown model windows."""
    aid = str(agent_meta.get("agent_id") or "").lower()
    handle = str(agent_meta.get("handle") or aid).lower()
    kind = str(agent_meta.get("agent_kind") or ("api" if aid.startswith("api_") else "cli"))

    if kind == "api":
        # Custom API agent: Crew constructs full prompt and manages compaction.
        # Context window stays None unless explicitly configured so we never show fake percentages.
        win = agent_meta.get("context_window_tokens")
        return AgentContextCapabilities(
            handle=handle,
            agent_kind="api",
            context_window_tokens=int(win) if isinstance(win, int) and win > 0 else None,
            max_output_tokens=2048,
            supports_usage_metadata=True,
            supports_session_resume=False,
            supports_native_compaction=False,
            supports_context_inspection=True,
            supports_tool_output_streaming=False,
            context_owner="crew",
            token_count_quality="estimated",
        )

    if aid in {"antigravity", "codex", "claude"}:
        return AgentContextCapabilities(
            handle=handle,
            agent_kind="cli",
            context_window_tokens=None,
            max_output_tokens=None,
            supports_usage_metadata=True,
            supports_session_resume=True,
            supports_native_compaction=True,
            supports_context_inspection=True,
            supports_tool_output_streaming=True,
            context_owner="native",
            token_count_quality="estimated",
        )

    # WorkBuddy or other CLI: conservative honest profile
    return AgentContextCapabilities(
        handle=handle,
        agent_kind="cli",
        context_window_tokens=None,
        max_output_tokens=None,
        supports_usage_metadata=True,
        supports_session_resume=True,
        supports_native_compaction=False,
        supports_context_inspection=True,
        supports_tool_output_streaming=True,
        context_owner="native",
        token_count_quality="estimated",
    )


def extract_actual_token_usage(raw_usage: dict[str, Any] | None) -> tuple[int | None, int | None, str]:
    """Normalize provider/CLI token usage dicts into (input_tokens, output_tokens, quality)."""
    if not isinstance(raw_usage, dict) or not raw_usage:
        return None, None, "estimated"
    inp = raw_usage.get("input_tokens")
    if inp is None:
        inp = raw_usage.get("prompt_tokens")
    out = raw_usage.get("output_tokens")
    if out is None:
        out = raw_usage.get("completion_tokens")
    inp_val = int(inp) if isinstance(inp, (int, float)) and inp >= 0 else None
    out_val = int(out) if isinstance(out, (int, float)) and out >= 0 else None
    if inp_val is not None or out_val is not None:
        return inp_val, out_val, "reported"
    return None, None, "estimated"


class ContextManager:
    """Manages layered room/project context assembly, pruning, rolling summaries, and usage telemetry."""

    def __init__(self, coordinator: BridgeCoordinator, policy: ContextPolicy | None = None) -> None:
        self.coordinator = coordinator
        self.policy = policy or ContextPolicy()
        self._compact_lock = threading.Lock()
        self._last_compact_at: dict[str, float] = {}

    def _effective_budget(self, caps: AgentContextCapabilities, context_mode: str) -> tuple[int | None, int]:
        """Return (known_input_budget_or_None, assembly_token_budget)."""
        mode = context_mode if context_mode in VALID_CONTEXT_MODES else "balanced"
        if caps.context_window_tokens:
            out_reserve = caps.max_output_tokens or int(caps.context_window_tokens * 0.15)
            safety_margin = max(512, int(caps.context_window_tokens * 0.08))
            known_budget = max(1024, caps.context_window_tokens - out_reserve - safety_margin)
            scale = 0.45 if mode == "light" else 0.75 if mode == "balanced" else 0.92
            return known_budget, max(1024, int(known_budget * scale))

        soft_cap = (
            self.policy.soft_cap_light
            if mode == "light"
            else self.policy.soft_cap_deep
            if mode == "deep"
            else self.policy.soft_cap_balanced
        )
        return None, soft_cap

    def build_shared_room_context(
        self,
        *,
        room: dict[str, Any],
        recent_messages: list[dict[str, Any]],
        workspace_path: str | None,
        context_mode: str,
    ) -> dict[str, Any]:
        """Compute shared room-level context ONCE per user turn (reused across parallel mentions)."""
        mode = context_mode if context_mode in VALID_CONTEXT_MODES else "balanced"
        summary_row = self.coordinator.store.get_latest_room_summary(room["room_id"])
        memories: list[dict[str, Any]] = []
        if workspace_path and mode != "light":
            ws_key = workspace_path.lower()
            memories = self.coordinator.store.list_project_memories(ws_key, limit=12)

        # Deduplicate project memories by normalized content
        seen_mem: set[str] = set()
        dedup_memories: list[str] = []
        for mem in memories:
            norm = str(mem.get("content") or "").strip()
            key = norm.lower()
            if norm and key not in seen_mem:
                seen_mem.add(key)
                dedup_memories.append(f"- [{mem.get('confidence', 'observed')}] ({mem.get('category', 'note')}) {norm}")

        return {
            "room": room,
            "workspace_path": workspace_path,
            "context_mode": mode,
            "project_memory_text": "\n".join(dedup_memories),
            "room_summary_row": summary_row,
            "room_summary_text": str(summary_row.get("summary_text") or "").strip() if summary_row else "",
            "recent_messages": recent_messages,
        }

    def assemble_prompt(
        self,
        *,
        shared: dict[str, Any],
        target: dict[str, Any],
        members: list[dict[str, Any]],
        user_content: str,
        effective_mode: str,
        extra_task_context: str = "",
        handoff_brief: str = "",
    ) -> dict[str, Any]:
        """Assemble agent-specific layered prompt (L0–L4 + current user request) with exact token breakdown."""
        room = shared["room"]
        workspace_path = shared["workspace_path"]
        context_mode = shared["context_mode"]
        caps = capabilities_for_agent(target)
        known_budget, assembly_budget = self._effective_budget(caps, context_mode)

        # L0: System & Safety (always required, never dropped by compaction)
        other_handles = [f"@{m['handle']}" for m in members if m["agent_id"] != target["agent_id"]]
        constraint_line = (
            "Constraint: Read-only turn. Do NOT modify files or run destructive commands."
            if effective_mode == TaskMode.READ_ONLY.value
            else "Constraint: Stay strictly inside the bound workspace. Leave repository staging and remote commits to the user."
        )
        l0_parts = [
            f"[L0 SYSTEM & SAFETY]\nYou are {target['display_name']} (@{target['handle']}) collaborating inside Crew ('{room['title']}').",
            f"Execution mode: {effective_mode}. Bound workspace: {workspace_path or 'none (discussion only)'}.",
            constraint_line,
            "If another team member should take a concrete next step, optionally append at most one block at the end:\n"
            '[HANDOFF target="@<handle>" mode="read-only|workspace-write"]concise next-step request[/HANDOFF]\n'
            f"Other handles: {', '.join(other_handles) or 'none'}. Handoffs require user approval.",
        ]
        l0_text = "\n".join(l0_parts)

        # L1: Relevant Project Memory (deduplicated, omitted in Light mode unless empty)
        l1_text = f"[L1 PROJECT MEMORY]\n{shared['project_memory_text']}" if shared["project_memory_text"] else ""

        # L2: Room Rolling Summary
        l2_text = f"[L2 ROOM SUMMARY]\n{shared['room_summary_text']}" if shared["room_summary_text"] else ""

        # Current user request (ALWAYS preserved verbatim!)
        req_text = f"[CURRENT USER REQUEST]\n{user_content.strip()}"

        # L4: Task-specific context / Handoff Brief (pruned if oversized)
        l4_chunks: list[str] = []
        if handoff_brief.strip():
            l4_chunks.append(handoff_brief.strip())
        if extra_task_context.strip():
            pruned = prune_tool_output(extra_task_context.strip(), max_lines=45, max_chars=2400)
            l4_chunks.append(pruned.text)
        l4_text = f"[L4 TASK CONTEXT]\n" + "\n\n".join(l4_chunks) if l4_chunks else ""

        # Compute remaining budget for L3 Recent Raw Messages (Token-aware, NOT fixed 6 messages!)
        fixed_tokens = sum(estimate_tokens(t) for t in (l0_text, l1_text, l2_text, l4_text, req_text))
        ratio = (
            self.policy.recent_ratio_light
            if context_mode == "light"
            else self.policy.recent_ratio_deep
            if context_mode == "deep"
            else self.policy.recent_ratio_balanced
        )
        recent_budget = max(320, min(max(320, assembly_budget - fixed_tokens), int(assembly_budget * max(ratio, 0.35))))

        # Filter relevant recent messages for THIS agent (avoid broadcasting unrelated intermediate chatter)
        covered_until = (shared.get("room_summary_row") or {}).get("covered_until_message_id")
        all_msgs = [m for m in shared["recent_messages"] if m.get("status") == "completed" and m.get("content")]
        if covered_until:
            idx_cov = next((i for i, m in enumerate(all_msgs) if m.get("message_id") == covered_until), -1)
            if idx_cov >= 0 and idx_cov + 1 < len(all_msgs):
                all_msgs = all_msgs[idx_cov + 1 :]

        # Prioritize newest messages + messages mentioning/authored by this target agent
        selected_lines: list[str] = []
        used_recent_tokens = 0
        compaction_applied = False
        compaction_reason = ""
        for msg in reversed(all_msgs):
            is_user = msg.get("sender_type") == "user"
            is_self = msg.get("sender_id") == target["agent_id"]
            mentions_self = target["handle"] in [str(x).lower() for x in (msg.get("mentions") or [])]
            if context_mode == "light" and not (is_user or is_self or mentions_self):
                continue

            raw_body = str(msg.get("content") or "").strip().replace("\r", "")
            # Prune oversized tool/code dumps inside historical messages without touching DB history
            if len(raw_body) > 900 or raw_body.count("\n") > 24:
                pr = prune_tool_output(
                    raw_body,
                    max_lines=16,
                    max_chars=700,
                    ref_id=msg.get("message_id"),
                )
                raw_body = pr.text
                compaction_applied = True
                compaction_reason = compaction_reason or "tool_output_pruned"

            diff_note = f" [task={msg.get('task_id')}, changed_files={msg['diff_files_count']}]" if msg.get("diff_files_count") else ""
            line = f"- {msg.get('sender_name')} (@{msg.get('sender_id')}, {msg.get('message_id')}){diff_note}: {raw_body}"
            line_toks = estimate_tokens(line)
            if used_recent_tokens + line_toks > recent_budget:
                compaction_applied = True
                compaction_reason = compaction_reason or "token_budget_recent_window"
                break
            selected_lines.append(line)
            used_recent_tokens += line_toks

        selected_lines.reverse()
        l3_text = "[L3 RECENT MESSAGES]\n" + "\n".join(selected_lines) if selected_lines else ""

        # Final assembled prompt
        assembled_sections = [s for s in (l0_text, l1_text, l2_text, l3_text, l4_text, req_text) if s]
        prompt = "\n\n".join(assembled_sections)

        sys_toks = estimate_tokens(l0_text)
        mem_toks = estimate_tokens(l1_text)
        sum_toks = estimate_tokens(l2_text)
        rec_toks = estimate_tokens(l3_text)
        task_toks = estimate_tokens(l4_text) + estimate_tokens(req_text)
        total_est = sys_toks + mem_toks + sum_toks + rec_toks + task_toks

        usage_ratio: float | None = (total_est / known_budget) if known_budget else None
        if usage_ratio is None:
            status_label = "unknown" if total_est < assembly_budget else "warning"
        elif usage_ratio >= self.policy.hard_guard_ratio:
            status_label = "hard_guard"
        elif usage_ratio >= self.policy.compact_ratio:
            status_label = "compact_recommended"
        elif usage_ratio >= self.policy.warning_ratio:
            status_label = "warning"
        else:
            status_label = "healthy"

        breakdown = {
            "system": sys_toks,
            "project_memory": mem_toks,
            "room_summary": sum_toks,
            "recent_messages": rec_toks,
            "task_context": task_toks,
            "tool_output": 0,
            "total_estimated": total_est,
            "input_budget": known_budget,
            "soft_cap": assembly_budget,
            "usage_ratio": round(usage_ratio, 4) if usage_ratio is not None else None,
            "status": status_label,
            "token_count_quality": caps.token_count_quality,
            "context_mode": context_mode,
            "context_owner": caps.context_owner,
            "compaction_applied": compaction_applied,
            "compaction_reason": compaction_reason or None,
            "recent_messages_included": len(selected_lines),
            "recent_messages_total": len(all_msgs),
        }
        return {
            "prompt": prompt,
            "capabilities": caps.to_dict(),
            "breakdown": breakdown,
        }

    def compact_room(self, room_id: str, *, reason: str = "manual", force: bool = False) -> dict[str, Any]:
        """Generate a versioned, zero-LLM-cost structured Rolling Summary without deleting raw messages."""
        with self._compact_lock:
            now = time.monotonic()
            last = self._last_compact_at.get(room_id, 0.0)
            if not force and (now - last) < self.policy.compact_cooldown_sec:
                latest = self.coordinator.store.get_latest_room_summary(room_id)
                return {
                    "compacted": False,
                    "reason": "cooldown_active",
                    "summary": latest,
                }

            room = self.coordinator.store.get_chat_room(room_id)
            if room is None:
                raise ValueError(f"Unknown room_id: {room_id}")

            messages = self.coordinator.store.list_chat_messages(room_id, limit=120)
            completed = [m for m in messages if m.get("status") == "completed" and m.get("content")]
            if not completed:
                return {"compacted": False, "reason": "no_messages_to_compact", "summary": None}

            # Keep the most recent 2 messages as raw L3; summarize everything up through the rest
            # (or summarize all if manual force with <= 2 messages).
            to_summarize = completed[:-2] if len(completed) > 2 else completed
            source_ids = [m["message_id"] for m in to_summarize]
            covered_until = to_summarize[-1]["message_id"]

            prev = self.coordinator.store.get_latest_room_summary(room_id)
            if prev and prev.get("covered_until_message_id") == covered_until and not force:
                return {"compacted": False, "reason": "already_up_to_date", "summary": prev}

            user_msgs = [m for m in to_summarize if m.get("sender_type") == "user"]
            agent_msgs = [m for m in to_summarize if m.get("sender_type") == "agent"]
            failed_msgs = [m for m in messages if m.get("status") == "failed"]
            handoffs = self.coordinator.store.list_chat_handoffs(room_id)

            objective = user_msgs[-1]["content"].strip().replace("\n", " ")[:240] if user_msgs else room["title"]
            decisions = [
                f"- [confirmed] ({m['message_id']}) {m['content'].strip().replace(chr(10), ' ')[:180]}"
                for m in user_msgs[-4:]
            ]
            completed_items = [
                f"- [observed] {m['sender_name']} ({m['message_id']}"
                + (f", task={m['task_id']}" if m.get("task_id") else "")
                + (f", files={m['diff_files_count']}" if m.get("diff_files_count") else "")
                + f"): {str(m['content']).strip().replace(chr(10), ' ')[:180]}"
                for m in agent_msgs[-6:]
            ]
            open_issues = [
                f"- [observed] Failed ({m['message_id']}): {str(m.get('error_message') or 'unknown error')[:160]}"
                for m in failed_msgs[-3:]
            ]
            for h in handoffs:
                if h.get("status") == "pending":
                    open_issues.append(
                        f"- [proposed] Pending handoff {h['handoff_id']} ({h['from_agent']} -> {h['target_agent']}): {str(h['suggested_prompt'])[:140]}"
                    )

            refs = [f"- message_ids: {', '.join(source_ids[-8:])}"]
            task_ids = [m["task_id"] for m in to_summarize if m.get("task_id")]
            if task_ids:
                refs.append(f"- task_ids: {', '.join(task_ids[-8:])}")

            summary_text = "\n\n".join(
                [
                    f"[ROOM SUMMARY]\nRoom: {room['title']}\nWorkspace: {room.get('workspace_path') or 'none'}",
                    f"[CURRENT OBJECTIVE]\n- {objective}",
                    "[CONFIRMED DECISIONS]\n" + ("\n".join(decisions) if decisions else "- None recorded."),
                    "[COMPLETED]\n" + ("\n".join(completed_items) if completed_items else "- None yet."),
                    "[OPEN ISSUES]\n" + ("\n".join(open_issues) if open_issues else "- None."),
                    "[IMPORTANT CONSTRAINTS]\n- Stay strictly inside allowlisted workspace; never auto-commit/push; handoffs require approval.",
                    "[REFERENCES]\n" + "\n".join(refs),
                ]
            )
            summary_text = redact_secrets(summary_text)
            est_tokens = estimate_tokens(summary_text)

            # Check savings vs raw source text when non-forced
            raw_tokens = sum(estimate_tokens(str(m.get("content") or "")) for m in to_summarize)
            if not force and raw_tokens > 0 and est_tokens >= int(raw_tokens * 0.92):
                return {
                    "compacted": False,
                    "reason": "insufficient_savings",
                    "raw_tokens": raw_tokens,
                    "summary_tokens": est_tokens,
                    "summary": prev,
                }

            saved = self.coordinator.store.create_room_summary(
                room_id=room_id,
                summary_text=summary_text,
                covered_until_message_id=covered_until,
                source_message_ids=source_ids,
                token_estimate=est_tokens,
                model_used="crew-deterministic-v1",
            )
            self._last_compact_at[room_id] = now
            self.coordinator.store.append_audit_event(
                event_type="room_context_compacted",
                details={
                    "room_id": room_id,
                    "version": saved["version"],
                    "reason": reason,
                    "raw_tokens_estimated": raw_tokens,
                    "summary_tokens_estimated": est_tokens,
                    "messages_covered": len(source_ids),
                },
            )
            return {
                "compacted": True,
                "reason": reason,
                "raw_tokens_estimated": raw_tokens,
                "summary_tokens_estimated": est_tokens,
                "summary": saved,
            }

    def inspect_room_context(self, room_id: str, *, agent_id: str | None = None) -> dict[str, Any]:
        """Return live Context Inspector payload for a room (summaries, mode, per-agent capabilities & latest usage)."""
        room = self.coordinator.store.get_chat_room(room_id)
        if room is None:
            raise ValueError(f"Unknown room_id: {room_id}")

        members = self.coordinator.chat_room.list_members(refresh=False)
        messages = self.coordinator.store.list_chat_messages(room_id, limit=80)
        latest_summary = self.coordinator.store.get_latest_room_summary(room_id)
        usage_rows = self.coordinator.store.list_context_usage(room_id=room_id, limit=25)

        latest_by_agent: dict[str, dict[str, Any]] = {}
        for row in usage_rows:
            h = str(row.get("agent_handle") or "")
            if h and h not in latest_by_agent:
                latest_by_agent[h] = row

        context_mode = str(room.get("context_mode") or "balanced")
        shared = self.build_shared_room_context(
            room=room,
            recent_messages=messages,
            workspace_path=room.get("workspace_path"),
            context_mode=context_mode,
        )

        agents_view: list[dict[str, Any]] = []
        for m in members:
            preview = self.assemble_prompt(
                shared=shared,
                target=m,
                members=members,
                user_content="(next turn preview)",
                effective_mode=room.get("default_mode") or TaskMode.READ_ONLY.value,
            )
            last_u = latest_by_agent.get(m["handle"]) or latest_by_agent.get(m["agent_id"])
            agents_view.append(
                {
                    "agent_id": m["agent_id"],
                    "handle": m["handle"],
                    "display_name": m["display_name"],
                    "agent_kind": m["agent_kind"],
                    "capabilities": preview["capabilities"],
                    "estimated_breakdown": preview["breakdown"],
                    "last_usage": last_u,
                }
            )

        selected = next(
            (a for a in agents_view if agent_id and (a["agent_id"] == agent_id or a["handle"] == agent_id)),
            agents_view[0] if agents_view else None,
        )
        return {
            "room_id": room_id,
            "context_mode": context_mode,
            "policy": asdict(self.policy),
            "latest_summary": latest_summary,
            "agents": agents_view,
            "selected_agent": selected,
            "recent_usage": usage_rows[:10],
        }
