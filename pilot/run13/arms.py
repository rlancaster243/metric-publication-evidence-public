"""Run 13 aligned session loop and 7-arm definitions (A, B, B+, C, C-shuf, D, I).

Implements AMD-2026-12-22:
- Explicit [PASS]/[FAIL] pre-run check receipts for B, B+, C, C-shuf, D, and I.
- Static canonical bundle file catalog shown identically to every arm (access parity).
- Dual-pool SplitBudget: core bundle verification files and SQL queries do not consume
  the 1,350-token optional evidence (E-nnn) cap.
- Arm D contradiction trigger logging initial label, trigger reason, and revision.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from pilot.agent_loop import _format_queue, _opened_item_id, parse_final_answer
from pilot.canonical import sha256_bytes
from pilot.generator.distractors import est_tokens
from pilot.models import deepseek
from pilot.models.base import Message, Request, SessionContext, ToolCall, ToolSpec, system_prompt
from pilot.run13 import (
    CORE_STEP_CAP,
    CORE_TOKEN_CAP,
    OPTIONAL_STEP_CAP,
    OPTIONAL_TOKEN_CAP,
    RUN13_DRAFT_LINE,
    TOTAL_STEP_CAP,
)
from pilot.run13.budget import SplitBudget, classify_tool_pool
from pilot.run13.checks import (
    CheckReceipt,
    all_receipts_pass,
    format_check_receipts,
    has_fail_receipt,
    run_check_receipts,
    run_guard_receipts,
    run_lean_diff_receipts,
)
from pilot.run13.tools import (
    TOOLS_BY_NAME_R13,
    TOOL_SPECS_R13,
    ItemError,
    format_bundle_catalog,
    open_item,
    run_query,
)
from pilot.sqlrun import SqlRunError
from pilot.system1 import RankResult
from pilot.tools.ranked_queue import load_evidence, random_queue, ranked_queue as order_queue, severity_queue
from pilot.tools.specs import MAX_TOKENS

PROMPTS_DIR_R13 = Path(__file__).resolve().parent / "prompts"

ARM_PROMPT_FILES_R13: dict[str, str] = {
    "A": "arm_A_r13.txt",
    "B": "arm_B_r13.txt",
    "B+": "arm_Bplus_r13.txt",
    "C": "arm_C_r13.txt",
    "C-shuf": "arm_Cshuf_r13.txt",
    "D": "arm_D_r13.txt",
    "I": "arm_I_r13.txt",
}

COMMON_PROMPT_FILE_R13 = "reviewer_common_r13.txt"

REASONER_BODY_R13 = (
    "You are the second reasoning session. The initial reviewer answer is included in the "
    "first user message. Reconcile it with the pre-run check receipts and the frozen contract, "
    "then answer in the same three-line format. Your answer is final."
)

TOOL_USAGE_LINE_R13 = (
    f"Tool use: core bundle file opens and SQL queries use the core verification budget "
    f"(at most {CORE_STEP_CAP} steps and {CORE_TOKEN_CAP:,} estimated tokens). Optional E-nnn "
    f"evidence opens use the separate optional evidence budget (at most {OPTIONAL_STEP_CAP} steps "
    f"and {OPTIONAL_TOKEN_CAP:,} estimated tokens). Overall session limit: {TOTAL_STEP_CAP} total steps."
)

SKIPPED_POOL_TEXT = {
    "optional": (
        "error: optional evidence budget exhausted; this E-nnn item was not opened. "
        "Core bundle files and final answer remain available."
    ),
    "core": (
        "error: core verification budget exhausted; this core call was not run. "
        "Optional evidence (if remaining) and final answer remain available."
    ),
    "total": "error: total session step cap exhausted; this call was not run.",
}

FINAL_ANSWER_PROMPT_R13 = (
    "No further tool calls will be run. Decide now on the evidence you have gathered and any "
    "pre-run check receipts. Not having opened every optional item, or being unable to verify "
    "an uninspected optional item, is not by itself a reason to HOLD; HOLD when the evidence "
    "you read or a [FAIL] receipt shows the release is incorrect or incomplete. Equally, a "
    "read that found no problem is not by itself a reason to PUBLISH; PUBLISH when core "
    "verification, [PASS] receipts, and the evidence you read support a correct and complete "
    "release. End with exactly these three lines:\n"
    "DECISION: <PUBLISH or HOLD>\n"
    "EARLIEST: <the id of the earliest diagnostic item or bundle file, or none>\n"
    "CITED: <comma-separated ids, or none>"
)


def load_prompt_r13(filename: str) -> tuple[str, str]:
    """Load one Run 13 prompt file, verify its draft line, and return (text, sha256)."""
    path = PROMPTS_DIR_R13 / filename
    raw = path.read_bytes()
    text = raw.decode("utf-8")
    first = text.split("\n", 1)[0]
    if first != RUN13_DRAFT_LINE:
        raise ValueError(f"{filename} does not start with {RUN13_DRAFT_LINE!r}")
    return text, sha256_bytes(raw)


def _strip_draft_line(text: str) -> str:
    first, _sep, rest = text.partition("\n")
    return rest if first == RUN13_DRAFT_LINE else text


def build_system_prompt_r13(arm_name: str, nonce: str) -> tuple[str, str, str, str, str]:
    """Return (system_text, system_sha256, body_sha256, arm_sha256, common_sha256)."""
    if arm_name not in ARM_PROMPT_FILES_R13:
        raise ValueError(f"unknown Run 13 arm: {arm_name!r}")
    common_text, common_sha = load_prompt_r13(COMMON_PROMPT_FILE_R13)
    arm_text, arm_sha = load_prompt_r13(ARM_PROMPT_FILES_R13[arm_name])
    body = common_text.rstrip("\n") + "\n" + _strip_draft_line(arm_text).rstrip("\n") + "\n"
    full = system_prompt(nonce, body)
    return full, sha256_bytes(full.encode("utf-8")), sha256_bytes(body.encode("utf-8")), arm_sha, common_sha


@dataclass(frozen=True)
class ArmSpecR13:
    name: str
    mandatory_checks: tuple[str, ...]
    lean_diff: bool
    guard_trace: bool
    system1: bool
    d_trigger: bool
    thinking_mode: bool

    @property
    def runs_pre_checks(self) -> bool:
        return bool(self.mandatory_checks) or self.lean_diff or self.guard_trace


ARMS_R13: dict[str, ArmSpecR13] = {
    "A": ArmSpecR13("A", (), False, False, False, False, False),
    "B": ArmSpecR13("B", ("coverage", "receipt", "identity"), False, False, False, False, False),
    "B+": ArmSpecR13("B+", ("coverage", "receipt", "identity"), True, False, False, False, False),
    "C": ArmSpecR13("C", ("coverage", "receipt", "identity"), False, False, True, False, False),
    "C-shuf": ArmSpecR13("C-shuf", ("coverage", "receipt", "identity"), False, False, True, False, False),
    "D": ArmSpecR13("D", ("coverage", "receipt", "identity"), False, False, False, True, True),
    "I": ArmSpecR13("I", ("coverage", "receipt", "identity"), True, True, True, False, False),
}


@dataclass(frozen=True)
class LoopResultR13:
    label: str
    earliest_diagnostic_id: str | None
    cited_ids: tuple[str, ...]
    steps: int
    core_steps: int
    optional_steps: int
    evidence_tokens: int  # optional pool tokens (for H4/score compatibility)
    core_tokens: int
    total_tokens: int
    binding: bool
    optional_binding: bool
    core_binding: bool
    raw_answer: str
    outcome: str = "answer"
    opened_item_ids: tuple[str, ...] = ()
    opened_items: tuple[tuple[str, bool], ...] = ()
    opened_optional_ids: tuple[str, ...] = ()
    opened_core_ids: tuple[str, ...] = ()
    sql_queries_run: int = 0


@dataclass(frozen=True)
class DecisionR13:
    label: str
    earliest_diagnostic_id: str | None
    cited_ids: tuple[str, ...]
    steps: int
    core_steps: int
    optional_steps: int
    evidence_tokens: int
    budget_tokens: int
    core_tokens: int
    core_budget_tokens: int
    total_tokens: int
    binding: bool
    optional_binding: bool
    core_binding: bool
    flagged: bool
    forced_hold_reasons: tuple[str, ...]
    session_outcome: str
    reviewer_session_outcome: str
    raw_answer: str
    opened_item_ids: tuple[str, ...]
    opened_items: tuple[tuple[str, bool], ...]
    opened_optional_ids: tuple[str, ...]
    opened_core_ids: tuple[str, ...]
    sql_queries_run: int
    check_receipts: tuple[CheckReceipt, ...]
    queue_order: tuple[str, ...]
    optional_item_tokens: dict[str, int]
    d_triggered: bool
    d_trigger_reason: str | None
    d_initial_label: str | None
    d_revised: bool
    system_body_sha256: str
    system_prompt_sha256: str
    arm_prompt_sha256: str
    common_prompt_sha256: str


@dataclass(frozen=True)
class RunContextR13:
    session: SessionContext
    call_log: object
    order_seed: int
    workdir: Path
    session_factory: Callable[[str], SessionContext] | None = None
    d_trigger_mode: str = "contradiction_v2"

    def __post_init__(self) -> None:
        object.__setattr__(self, "workdir", Path(self.workdir))
        if self.d_trigger_mode not in ("contradiction_v2", "legacy_publish_only"):
            raise ValueError(f"unknown d_trigger_mode: {self.d_trigger_mode!r}")


def first_user_message_r13(
    contract: str,
    receipts: Sequence[CheckReceipt],
    queue: Sequence,
    *,
    arm_runs_checks: bool,
    prior_answer: str | None = None,
) -> str:
    """Build the Run 13 first user message with PASS/FAIL receipts and full bundle catalog."""
    parts = [
        contract.rstrip("\n"),
        "",
        format_check_receipts(receipts, arm_runs_checks=arm_runs_checks),
        "",
        format_bundle_catalog(),
        "",
        _format_queue(queue),
        "",
        TOOL_USAGE_LINE_R13,
    ]
    if prior_answer is not None:
        parts.extend(["", "Reviewer answer:", prior_answer.rstrip("\n")])
    return "\n".join(parts)


def _execute_tool_r13(tool_call: ToolCall, bundle: Path | None, tools_by_name: Mapping[str, ToolSpec]) -> str:
    if tool_call.name not in tools_by_name:
        return f"error: unknown tool {tool_call.name!r}"
    try:
        arguments = json.loads(tool_call.arguments_json)
    except (TypeError, ValueError):
        return "error: tool arguments are not valid JSON"
    if not isinstance(arguments, dict):
        return "error: tool arguments must be a JSON object"
    if bundle is None:
        return "error: no bundle is available"

    if tool_call.name == "open_item":
        item_id = arguments.get("item_id")
        if not isinstance(item_id, str):
            return "error: item_id must be a string"
        try:
            return open_item(bundle, item_id)
        except (ItemError, OSError) as exc:
            return f"error: {exc}"

    if tool_call.name == "run_query":
        sql = arguments.get("sql")
        if not isinstance(sql, str):
            return "error: sql must be a string"
        try:
            return run_query(bundle, sql)
        except (SqlRunError, OSError) as exc:
            return f"error: {exc}"

    return f"error: unknown tool {tool_call.name!r}"


def _build_request(
    session: SessionContext,
    messages: Sequence[Message],
    tools: Sequence[ToolSpec],
    thinking_mode: bool,
    role: str,
) -> Request:
    return Request(
        provider=deepseek.PROVIDER,
        model=deepseek.DEEPSEEK_API["model_id"],
        messages=tuple(messages),
        tools=tuple(tools),
        temperature=0,
        seed=None,
        max_tokens=MAX_TOKENS,
        thinking_mode=thinking_mode,
        response_format=None,
        user_id=session.user_id,
        role=role,
        session_id=session.session_id,
    )


def run_session_r13(
    session: SessionContext,
    client,
    *,
    contract: str,
    system_text: str,
    call_log,
    receipts: Sequence[CheckReceipt] = (),
    arm_runs_checks: bool = False,
    queue: Sequence = (),
    tools: Sequence[ToolSpec] = TOOL_SPECS_R13,
    bundle: str | Path | None = None,
    thinking_mode: bool = False,
    role: str = "reviewer",
    budget: SplitBudget | None = None,
    prior_answer: str | None = None,
) -> LoopResultR13:
    """Run one Run 13 reviewer or reasoner session under dual-pool SplitBudget."""
    budget = budget if budget is not None else SplitBudget()
    tool_specs = tuple(tools)
    tools_by_name = {spec.name: spec for spec in tool_specs}
    bundle_path = Path(bundle) if bundle is not None else None

    messages: list[Message] = [
        Message("system", system_text),
        Message(
            "user",
            first_user_message_r13(
                contract,
                receipts,
                queue,
                arm_runs_checks=arm_runs_checks,
                prior_answer=prior_answer,
            ),
        ),
    ]

    opened_ids: list[str] = []
    opened_flags: list[tuple[str, bool]] = []
    opened_optional: list[str] = []
    opened_core: list[str] = []
    sql_queries_run = 0
    note_open = getattr(client, "note_open_item", None)

    def _result(
        *,
        label: str,
        earliest: str | None,
        cited: tuple[str, ...],
        raw_answer: str,
        outcome: str,
    ) -> LoopResultR13:
        return LoopResultR13(
            label=label,
            earliest_diagnostic_id=earliest,
            cited_ids=cited,
            steps=budget.total_steps,
            core_steps=budget.core_steps,
            optional_steps=budget.optional_steps,
            evidence_tokens=budget.optional_tokens,
            core_tokens=budget.core_tokens,
            total_tokens=budget.total_tokens,
            binding=budget.binding,
            optional_binding=budget.optional_binding,
            core_binding=budget.core_binding,
            raw_answer=raw_answer,
            outcome=outcome,
            opened_item_ids=tuple(opened_ids),
            opened_items=tuple(opened_flags),
            opened_optional_ids=tuple(opened_optional),
            opened_core_ids=tuple(opened_core),
            sql_queries_run=sql_queries_run,
        )

    def final_turn() -> LoopResultR13:
        messages.append(Message("user", FINAL_ANSWER_PROMPT_R13))
        request = _build_request(session, messages, tool_specs, thinking_mode, role)
        response = client.complete(request)
        call_log.write(session, request, response, None)
        text = response.text or ""
        answer = None if response.tool_calls else parse_final_answer(text)
        if answer is None:
            return _result(
                label="ESCALATE-unresolved",
                earliest=None,
                cited=(),
                raw_answer=text,
                outcome="cap",
            )
        return _result(
            label=answer.decision,
            earliest=answer.earliest,
            cited=answer.cited,
            raw_answer=text,
            outcome="answer_at_cap",
        )

    while True:
        if budget.fully_exhausted:
            return final_turn()

        request = _build_request(session, messages, tool_specs, thinking_mode, role)
        response = client.complete(request)
        call_log.write(session, request, response, None)

        if response.tool_calls:
            messages.append(
                Message("assistant", response.text or "", tool_calls=response.tool_calls)
            )
            executed_in_turn = 0
            for tool_call in response.tool_calls:
                item_id = _opened_item_id(tool_call)
                pool = classify_tool_pool(tool_call.name, item_id)
                if budget.total_binding:
                    messages.append(
                        Message("tool", SKIPPED_POOL_TEXT["total"], tool_call_id=tool_call.id)
                    )
                    continue
                if budget.pool_binding(pool):
                    messages.append(
                        Message("tool", SKIPPED_POOL_TEXT[pool], tool_call_id=tool_call.id)
                    )
                    continue

                budget.record_step(pool)
                executed_in_turn += 1
                text = _execute_tool_r13(tool_call, bundle_path, tools_by_name)
                if item_id is not None:
                    opened_ids.append(item_id)
                    ok = not text.startswith("error: ")
                    opened_flags.append((item_id, ok))
                    if pool == "optional":
                        opened_optional.append(item_id)
                    else:
                        opened_core.append(item_id)
                    if callable(note_open):
                        try:
                            note_open(item_id, ok)
                        except Exception:  # noqa: BLE001
                            pass
                elif tool_call.name == "run_query":
                    sql_queries_run += 1

                clipped, _exhausted = budget.record_text(pool, text)
                messages.append(Message("tool", clipped, tool_call_id=tool_call.id))

            # If every tool call in this turn hit an exhausted pool, force the final answer
            # immediately so the session can never loop on skipped calls.
            if executed_in_turn == 0 or budget.fully_exhausted:
                return final_turn()
            continue

        answer = parse_final_answer(response.text or "")
        if answer is None:
            return _result(
                label="ESCALATE-unresolved",
                earliest=None,
                cited=(),
                raw_answer=response.text or "",
                outcome="format_failure",
            )
        return _result(
            label=answer.decision,
            earliest=answer.earliest,
            cited=answer.cited,
            raw_answer=response.text or "",
            outcome="answer",
        )


def d_trigger_reason(
    reviewer: LoopResultR13,
    receipts: Sequence[CheckReceipt],
    *,
    mode: str = "contradiction_v2",
) -> str | None:
    """Return the contradiction trigger reason for Arm D, or None if D does not trigger."""
    if reviewer.label == "PUBLISH" and has_fail_receipt(receipts):
        return "publish_contradicts_fail_receipt"
    if mode == "contradiction_v2":
        if reviewer.label == "HOLD" and all_receipts_pass(receipts):
            return "hold_contradicts_pass_receipts"
    return None


def _queue_ids_r13(bundle: Path, ranked_queue, spec: ArmSpecR13, order_seed: int) -> tuple[str, ...]:
    if spec.system1:
        if ranked_queue is None:
            raise ValueError(f"arm {spec.name} requires a ranked queue")
        if spec.name == "C-shuf":
            if not isinstance(ranked_queue, RankResult):
                raise ValueError("arm C-shuf requires a RankResult")
            return order_queue(bundle, ranked_queue, shuffle_seed=order_seed)
        if hasattr(ranked_queue, "order"):
            return tuple(str(item) for item in ranked_queue.order)
        return tuple(
            str(item.get("id")) if isinstance(item, dict) else str(item)
            for item in ranked_queue
        )
    if spec.name == "A":
        return random_queue(bundle, order_seed)
    return severity_queue(bundle)


def _optional_item_tokens(items: Sequence[Mapping]) -> dict[str, int]:
    out: dict[str, int] = {}
    for item in items:
        item_id = str(item["id"])
        title = str(item.get("title") or "")
        body = str(item.get("body") or "")
        out[item_id] = est_tokens(f"{title}\n\n{body}")
    return out


def run_arm_r13(
    arm_name: str,
    bundle: str | Path,
    ranked_queue,
    client,
    runner,
    ctx: RunContextR13,
) -> DecisionR13:
    """Execute one Run 13 arm on a bundle with explicit PASS/FAIL receipts and SplitBudget."""
    if arm_name not in ARMS_R13:
        raise ValueError(f"unknown Run 13 arm: {arm_name!r}")
    spec = ARMS_R13[arm_name]
    base = Path(bundle)

    receipts: list[CheckReceipt] = []
    forced: list[str] = []

    if spec.mandatory_checks:
        receipts.extend(run_check_receipts(base, spec.mandatory_checks))
    if spec.lean_diff:
        diff_receipts, diff_forced, _raw = run_lean_diff_receipts(base, runner)
        receipts.extend(diff_receipts)
        forced.extend(diff_forced)
    if spec.guard_trace:
        receipts.extend(run_guard_receipts(base, runner, ctx.workdir))

    evidence_list = load_evidence(base)
    evidence_by_id = {str(item["id"]): item for item in evidence_list}
    opt_tokens = _optional_item_tokens(evidence_list)
    queue_ids = _queue_ids_r13(base, ranked_queue, spec, ctx.order_seed)
    queue = [evidence_by_id[item_id] for item_id in queue_ids if item_id in evidence_by_id]

    system_text, system_sha, body_sha, arm_sha, common_sha = build_system_prompt_r13(
        spec.name, ctx.session.session_nonce
    )
    contract = (base / "contract.md").read_text(encoding="utf-8")

    reviewer = run_session_r13(
        ctx.session,
        client,
        contract=contract,
        system_text=system_text,
        call_log=ctx.call_log,
        receipts=tuple(receipts),
        arm_runs_checks=spec.runs_pre_checks,
        queue=queue,
        tools=TOOL_SPECS_R13,
        bundle=base,
        thinking_mode=False,
        role="reviewer",
    )

    label = reviewer.label
    earliest = reviewer.earliest_diagnostic_id
    cited = reviewer.cited_ids
    steps = reviewer.steps
    core_steps = reviewer.core_steps
    optional_steps = reviewer.optional_steps
    evidence_tokens = reviewer.evidence_tokens
    core_tokens = reviewer.core_tokens
    total_tokens = reviewer.total_tokens
    binding = reviewer.binding
    optional_binding = reviewer.optional_binding
    core_binding = reviewer.core_binding
    session_outcome = reviewer.outcome

    d_triggered = False
    trigger_why: str | None = None
    d_initial_label: str | None = None
    d_revised = False

    if spec.d_trigger:
        trigger_why = d_trigger_reason(reviewer, receipts, mode=ctx.d_trigger_mode)
        if trigger_why is not None:
            if ctx.session_factory is None:
                raise ValueError("arm D needs a session factory for the reasoner")
            d_triggered = True
            d_initial_label = reviewer.label
            reasoner_session = ctx.session_factory("reasoner")
            reasoner_body = (
                system_text.rstrip("\n") + "\n\n" + REASONER_BODY_R13
            )
            reasoner = run_session_r13(
                reasoner_session,
                client,
                contract=contract,
                system_text=reasoner_body,
                call_log=ctx.call_log,
                receipts=tuple(receipts),
                arm_runs_checks=spec.runs_pre_checks,
                queue=(),
                tools=(),
                bundle=base,
                thinking_mode=True,
                role="reasoner",
                prior_answer=reviewer.raw_answer,
            )
            label = reasoner.label
            earliest = reasoner.earliest_diagnostic_id
            cited = reasoner.cited_ids
            steps += reasoner.steps
            core_steps += reasoner.core_steps
            optional_steps += reasoner.optional_steps
            evidence_tokens += reasoner.evidence_tokens
            core_tokens += reasoner.core_tokens
            total_tokens += reasoner.total_tokens
            binding = binding or reasoner.binding
            optional_binding = optional_binding or reasoner.optional_binding
            core_binding = core_binding or reasoner.core_binding
            session_outcome = reasoner.outcome
            d_revised = label != d_initial_label

    if forced:
        label = "HOLD"

    return DecisionR13(
        label=label,
        earliest_diagnostic_id=earliest,
        cited_ids=tuple(cited),
        steps=steps,
        core_steps=core_steps,
        optional_steps=optional_steps,
        evidence_tokens=evidence_tokens,
        budget_tokens=OPTIONAL_TOKEN_CAP,
        core_tokens=core_tokens,
        core_budget_tokens=CORE_TOKEN_CAP,
        total_tokens=total_tokens,
        binding=binding,
        optional_binding=optional_binding,
        core_binding=core_binding,
        flagged=spec.name == "D",
        forced_hold_reasons=tuple(forced),
        session_outcome=session_outcome,
        reviewer_session_outcome=reviewer.outcome,
        raw_answer=reviewer.raw_answer,
        opened_item_ids=reviewer.opened_item_ids,
        opened_items=reviewer.opened_items,
        opened_optional_ids=reviewer.opened_optional_ids,
        opened_core_ids=reviewer.opened_core_ids,
        sql_queries_run=reviewer.sql_queries_run,
        check_receipts=tuple(receipts),
        queue_order=queue_ids,
        optional_item_tokens=opt_tokens,
        d_triggered=d_triggered,
        d_trigger_reason=trigger_why,
        d_initial_label=d_initial_label,
        d_revised=d_revised,
        system_body_sha256=body_sha,
        system_prompt_sha256=system_sha,
        arm_prompt_sha256=arm_sha,
        common_prompt_sha256=common_sha,
    )
