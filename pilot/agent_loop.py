"""One reviewer or reasoner session over an injected model client (brief 4.5).

The first user message carries the frozen contract, the mandatory findings and
the evidence queue; none of that counts as evidence. Tool returns count tokens,
one tool call is one step, and the cap is binding. PROVISIONAL: the final-answer
format is `DECISION: PUBLISH|HOLD`, `EARLIEST: <id or none>` and
`CITED: <ids or none>`; max_tokens is 2048; an absent or invalid decision line
gives ESCALATE-unresolved.

Final answer at the cap (docs/amendments/AMD-2026-12-12-final-answer-at-cap.md):
when the budget binds (step cap reached before the next request, a tool return
truncated at the token cap, or tool calls left over once a cap is reached) no
further tool runs and the budget does not change. Every tool call of the last
assistant message that was not run gets a SKIPPED_TOOL_TEXT tool message (not a
step, no tokens), the harness appends FINAL_ANSWER_PROMPT as a user message
(symmetric text since docs/amendments/AMD-2026-12-12-final-turn-text-v2.md), and
the model gets exactly one more request with the same tools list. A parseable
answer there is returned with outcome "answer_at_cap" (binding); tool calls (not
run) or no parseable answer give ESCALATE-unresolved with outcome "cap". The
same rule applies to every arm and role. A session therefore makes at most
STEP_CAP + 1 model requests (17 at STEP_CAP 16;
docs/amendments/AMD-2026-12-12-step-cap-16.md).
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from pilot.models import deepseek
from pilot.models.base import Message, Request, SessionContext, ToolCall, ToolSpec, system_prompt
from pilot.sqlrun import SqlRunError
from pilot.tools import Finding
from pilot.tools.open_item import ItemError, open_item
from pilot.tools.run_query import run_query
from pilot.tools.specs import MAX_TOKENS, STEP_CAP, TOKEN_CAP, Budget

_DECISION_RE = re.compile(r"^\s*DECISION:\s*(PUBLISH|HOLD)\s*$")
_EARLIEST_RE = re.compile(r"^\s*EARLIEST:\s*(\S+)\s*$")
_CITED_RE = re.compile(r"^\s*CITED:\s*(.*?)\s*$")

# Harness text (not a frozen prompt). Built from the caps so it cannot drift from
# them (docs/amendments/AMD-2026-12-12-token-cap-2700.md).
TOOL_USAGE_LINE = (
    f"Tool use: one tool call is one inspection step. The session has at most {STEP_CAP} "
    f"steps and {TOKEN_CAP:,} estimated evidence tokens; a return that crosses the token "
    "cap is truncated and the session ends."
)

# Tool message for a call that was not run because the budget had bound.
SKIPPED_TOOL_TEXT = "error: inspection budget exhausted; this call was not run"

# Harness user message for the one final turn once the budget binds; the same text
# for every arm and role (Arm D's reasoner included). Neutral: it names no decision
# preference and no arm. Mandatory findings are weighed as before (frozen
# reviewer_common.txt "weigh them with what you inspect"; not overridden). Symmetric:
# each decision has one "not by itself" guard and one positive rule, in the same
# order and pattern (HOLD: unopened or unverifiable items are not by themselves a
# reason to HOLD; HOLD when the evidence read shows the release is incorrect or
# incomplete. PUBLISH: a read that found no problem is not by itself a reason to
# PUBLISH; PUBLISH when the evidence read shows the release is correct and complete).
# Both positive rules use the same verb ("shows"), so neither sets a lower bar and
# neither decision is the default (docs/amendments/AMD-2026-12-12-final-turn-text-v2.md;
# wording from ADDENDUM 2 of docs/amendments/PREREG-2026-12-12-run6-final-turn.md).
FINAL_ANSWER_PROMPT = (
    "The inspection budget is spent. No further tool calls will be run. Decide now on "
    "the evidence you have gathered, weighing any mandatory findings as before. Not "
    "having opened every item, or being unable to verify a possible problem, is not by "
    "itself a reason to HOLD; HOLD when the evidence you read shows the release is "
    "incorrect or incomplete. Equally, a read that found no problem is not by itself a "
    "reason to PUBLISH; PUBLISH when the evidence you read shows the release is "
    "correct and complete. End with exactly these three lines:\n"
    "DECISION: <PUBLISH or HOLD>\n"
    "EARLIEST: <the id of the earliest diagnostic item or bundle file, or none>\n"
    "CITED: <comma-separated ids, or none>"
)


@dataclass(frozen=True)
class ParsedAnswer:
    decision: str
    earliest: str | None
    cited: tuple[str, ...]


@dataclass(frozen=True)
class LoopResult:
    label: str
    earliest_diagnostic_id: str | None
    cited_ids: tuple[str, ...]
    steps: int
    evidence_tokens: int
    binding: bool
    raw_answer: str
    # "answer" (parsed before any cap), "answer_at_cap" (parsed in the one final
    # turn after the budget bound), "cap" (the budget bound and the final turn gave
    # no parseable answer), or "format_failure" (the model ended without a
    # parseable answer before any cap; no retry is specified).
    outcome: str = "answer"
    # Item ids from executed open_item calls (not skipped). Observation only;
    # collecting them does not change requests, tools, or prompt text.
    opened_item_ids: tuple[str, ...] = ()
    # (item_id, ok) for each executed open_item call, in the same order as
    # opened_item_ids. ok is False when the call raised or its result starts with
    # "error: ". Observation only (S8 failed-open flag).
    opened_items: tuple[tuple[str, bool], ...] = ()


def parse_final_answer(text: str) -> ParsedAnswer | None:
    """Parse the three answer lines; None when any of them is absent or invalid."""
    if not isinstance(text, str):
        return None
    decision = None
    earliest: str | None = None
    earliest_seen = False
    cited: tuple[str, ...] | None = None
    for line in text.splitlines():
        match = _DECISION_RE.match(line)
        if match is not None:
            decision = match.group(1)
            continue
        match = _EARLIEST_RE.match(line)
        if match is not None:
            value = match.group(1)
            earliest = None if value.lower() == "none" else value
            earliest_seen = True
            continue
        match = _CITED_RE.match(line)
        if match is not None:
            raw = match.group(1).strip()
            if raw == "" or raw.lower() == "none":
                cited = ()
            else:
                cited = tuple(part.strip() for part in raw.split(",") if part.strip())
            continue
    if decision is None or not earliest_seen or cited is None:
        return None
    return ParsedAnswer(decision=decision, earliest=earliest, cited=cited)


def _item_field(entry, name: str):
    if isinstance(entry, Mapping):
        return entry.get(name)
    return getattr(entry, name, None)


def _format_findings(findings: Sequence[Finding]) -> str:
    if not findings:
        return "Mandatory findings: none"
    lines = ["Mandatory findings:"]
    for finding in findings:
        items = ",".join(finding.item_ids) if finding.item_ids else "none"
        lines.append(f"- [{finding.kind}] {finding.source}: {finding.text} (items: {items})")
    return "\n".join(lines)


def _format_queue(queue: Sequence) -> str:
    if not queue:
        return "Evidence queue: empty"
    lines = ["Evidence queue (in inspection order):"]
    for entry in queue:
        item_id = _item_field(entry, "id")
        kind = _item_field(entry, "kind")
        title = _item_field(entry, "title")
        if item_id is None:
            item_id = str(entry)
        if kind is None:
            lines.append(f"- {item_id}")
        else:
            lines.append(f"- {item_id} [{kind}] {title or ''}".rstrip())
    return "\n".join(lines)


def _first_user_message(
    contract: str,
    findings: Sequence[Finding],
    queue: Sequence,
    prior_answer: str | None,
) -> str:
    parts = [
        contract.rstrip("\n"),
        "",
        _format_findings(findings),
        "",
        _format_queue(queue),
        "",
        TOOL_USAGE_LINE,
    ]
    if prior_answer is not None:
        parts.extend(["", "Reviewer answer:", prior_answer.rstrip("\n")])
    return "\n".join(parts)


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


def _execute_tool(tool_call: ToolCall, bundle, tools_by_name: Mapping[str, ToolSpec]) -> str:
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


def _opened_item_id(tool_call: ToolCall) -> str | None:
    """Return the item_id of an executed open_item call, or None. Parse-only; no I/O."""
    if tool_call.name != "open_item":
        return None
    try:
        arguments = json.loads(tool_call.arguments_json)
    except (TypeError, ValueError):
        return None
    if isinstance(arguments, dict) and isinstance(arguments.get("item_id"), str):
        return arguments["item_id"]
    return None


def run_session(
    session: SessionContext,
    client,
    *,
    contract: str,
    system_body: str,
    call_log,
    findings: Sequence[Finding] = (),
    queue: Sequence = (),
    tools: Sequence[ToolSpec] = (),
    bundle: str | Path | None = None,
    thinking_mode: bool = False,
    role: str = "reviewer",
    budget: Budget | None = None,
    prior_answer: str | None = None,
) -> LoopResult:
    """Run one session until a valid answer or the binding cap."""
    budget = budget if budget is not None else Budget()
    tool_specs = tuple(tools)
    tools_by_name = {spec.name: spec for spec in tool_specs}
    messages: list[Message] = [
        Message("system", system_prompt(session.session_nonce, system_body)),
        Message("user", _first_user_message(contract, findings, queue, prior_answer)),
    ]
    opened_ids: list[str] = []
    opened_flags: list[tuple[str, bool]] = []
    # Optional observation hook: a client may expose note_open_item(item_id, ok). It is
    # told after the tool has run; it changes no request, tool result or message.
    note_open = getattr(client, "note_open_item", None)

    def final_turn() -> LoopResult:
        # The budget has bound: one more request, no tool is run, the budget is unchanged.
        messages.append(Message("user", FINAL_ANSWER_PROMPT))
        request = _build_request(session, messages, tool_specs, thinking_mode, role)
        response = client.complete(request)
        call_log.write(session, request, response, None)
        text = response.text or ""
        answer = None if response.tool_calls else parse_final_answer(text)
        if answer is None:
            return LoopResult(
                label="ESCALATE-unresolved",
                earliest_diagnostic_id=None,
                cited_ids=(),
                steps=budget.steps,
                evidence_tokens=budget.tokens,
                binding=budget.binding,
                raw_answer=text,
                outcome="cap",
                opened_item_ids=tuple(opened_ids),
                opened_items=tuple(opened_flags),
            )
        return LoopResult(
            label=answer.decision,
            earliest_diagnostic_id=answer.earliest,
            cited_ids=answer.cited,
            steps=budget.steps,
            evidence_tokens=budget.tokens,
            binding=budget.binding,
            raw_answer=text,
            outcome="answer_at_cap",
            opened_item_ids=tuple(opened_ids),
            opened_items=tuple(opened_flags),
        )

    while True:
        if budget.binding:
            return final_turn()

        request = _build_request(session, messages, tool_specs, thinking_mode, role)
        response = client.complete(request)
        call_log.write(session, request, response, None)

        if response.tool_calls:
            messages.append(
                Message("assistant", response.text or "", tool_calls=response.tool_calls)
            )
            for tool_call in response.tool_calls:
                if budget.binding:
                    # Every tool_call id still needs a tool message for a valid transcript.
                    messages.append(
                        Message("tool", SKIPPED_TOOL_TEXT, tool_call_id=tool_call.id)
                    )
                    continue
                budget.record_step()
                text = _execute_tool(tool_call, bundle, tools_by_name)
                opened = _opened_item_id(tool_call)
                if opened is not None:
                    opened_ids.append(opened)
                    ok = not text.startswith("error: ")
                    opened_flags.append((opened, ok))
                    if callable(note_open):
                        try:
                            note_open(opened, ok)
                        except Exception:  # noqa: BLE001 - observation must never change a session
                            pass
                text, _exhausted = budget.record_text(text)
                messages.append(Message("tool", text, tool_call_id=tool_call.id))
            continue

        answer = parse_final_answer(response.text or "")
        if answer is None:
            return LoopResult(
                label="ESCALATE-unresolved",
                earliest_diagnostic_id=None,
                cited_ids=(),
                steps=budget.steps,
                evidence_tokens=budget.tokens,
                binding=budget.binding,
                raw_answer=response.text or "",
                outcome="format_failure",
                opened_item_ids=tuple(opened_ids),
                opened_items=tuple(opened_flags),
            )
        return LoopResult(
            label=answer.decision,
            earliest_diagnostic_id=answer.earliest,
            cited_ids=answer.cited,
            steps=budget.steps,
            evidence_tokens=budget.tokens,
            binding=budget.binding,
            raw_answer=response.text or "",
            opened_item_ids=tuple(opened_ids),
            opened_items=tuple(opened_flags),
        )
