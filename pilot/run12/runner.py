"""Run 12 4-cell harness runner (PREREG-2026-12-19-run12).

Supports A-old-rule, B-old-rule, A-new-rule, B-new-rule on fresh K2 bundles with
$5.00 hard cumulative spend cap, 2-hour wall-clock cap, and deterministic $0
offline dry-run transport.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from pilot.agent_loop import (
    FINAL_ANSWER_PROMPT,
    SKIPPED_TOOL_TEXT,
    LoopResult,
    _first_user_message,
    _opened_item_id,
    parse_final_answer,
)
from pilot.arms import DRAFT_LINE, load_prompt, load_reviewer_common
from pilot.canonical import sha256_bytes
from pilot.models import deepseek
from pilot.transport import make_https_transport
from pilot.models.base import (
    LiveCallRefused,
    Message,
    Request,
    Response,
    SessionContext,
    ToolCall,
    Usage,
    system_prompt,
)
from pilot.models.mock import MockClient
from pilot.run12 import (
    RUN12_CELLS,
    SPEND_CAP_USD,
    WALL_CLOCK_CAP_S,
)
from pilot.run12.checks import run_all_checks_r12
from pilot.run12.tools import (
    TOOLS_BY_NAME_R12,
    TOOL_SPECS_R12,
    open_item_r12,
    run_query_r12,
)
from pilot.spend import from_micro, load_prices, to_micro
from pilot.sqlrun import SqlRunError
from pilot.tools import Finding
from pilot.tools.open_item import ItemError
from pilot.tools.ranked_queue import load_evidence, random_queue, severity_queue
from pilot.tools.specs import MAX_TOKENS, STEP_CAP, TOKEN_CAP, Budget

PROMPTS_DIR_R12 = Path(__file__).resolve().parent / "prompts"
DEFAULT_CEILING_PATH = Path(__file__).resolve().parent / "ceiling.json"

ACCURATE_BUDGET_LINE = (
    "Every tool call counts as one inspection step. The evidence budget is 16 steps "
    "and 2700 estimated tokens; a return that crosses the token cap is truncated and "
    "the session ends."
)

CELL_SPECS: dict[str, tuple[str, str]] = {
    "A-old-rule": ("A", "old-rule"),
    "B-old-rule": ("B", "old-rule"),
    "A-new-rule": ("A", "new-rule"),
    "B-new-rule": ("B", "new-rule"),
}

PROMPT_CONDITION_TO_REPO = {
    "old-rule": "budget-only",  # pilot/arms/prompts/reviewer_common_budget.txt
    "new-rule": "fix",          # pilot/arms/prompts/reviewer_common_fix.txt
}


class SpendCapExceeded(RuntimeError):
    """Raised when a Run 12 call would exceed the $5.00 hard spend cap."""


class CeilingError(ValueError):
    """Raised when ceiling.json is missing, malformed, or exceeds $5.00."""


def load_arm_prompt_r12(arm: str) -> tuple[str, str]:
    """Load Run 12 arm prompt text and its SHA-256."""
    if arm == "A":
        path = PROMPTS_DIR_R12 / "arm_A_run12.txt"
        raw = path.read_bytes()
        text = raw.decode("utf-8")
        if text.split("\n", 1)[0] != DRAFT_LINE:
            raise ValueError("arm_A_run12.txt does not start with the draft line")
        return text, sha256_bytes(raw)
    if arm == "B":
        text = load_prompt("arm_B.txt")
        return text, sha256_bytes(text.encode("utf-8"))
    raise ValueError(f"Run 12 supports only Arms A and B, not {arm!r}")


def load_common_prompt_r12(condition: str) -> tuple[str, str]:
    """Load Run 12 common prompt for old-rule or new-rule and verify budget line."""
    if condition not in PROMPT_CONDITION_TO_REPO:
        raise ValueError(f"unknown Run 12 prompt condition: {condition!r}")
    text = load_reviewer_common(PROMPT_CONDITION_TO_REPO[condition])
    if ACCURATE_BUDGET_LINE not in text:
        raise ValueError(
            f"Run 12 common prompt for {condition!r} is missing the accurate 16-step / 2700-token budget line"
        )
    return text, sha256_bytes(text.encode("utf-8"))


def build_system_prompt_r12(arm: str, condition: str, nonce: str = "run12-nonce") -> tuple[str, str, str, str, str]:
    """Return (system_text, system_sha256, body_sha256, arm_sha256, common_sha256)."""
    arm_text, arm_sha = load_arm_prompt_r12(arm)
    common_text, common_sha = load_common_prompt_r12(condition)
    body = common_text.rstrip("\n") + "\n\n" + arm_text.rstrip("\n")
    full = system_prompt(nonce, body)
    return full, sha256_bytes(full.encode("utf-8")), sha256_bytes(body.encode("utf-8")), arm_sha, common_sha


def load_ceiling_r12(path: str | Path = DEFAULT_CEILING_PATH) -> dict[str, Any]:
    """Load ceiling.json and refuse any ceiling above $5.00."""
    p = Path(path)
    try:
        data = json.loads(p.read_bytes().decode("utf-8"))
    except (OSError, ValueError) as exc:
        raise CeilingError(f"could not read ceiling file {p}: {exc}") from exc
    if not isinstance(data, dict):
        raise CeilingError("ceiling file must be a JSON object")
    if data.get("run") != "run12":
        raise CeilingError(f"ceiling file run must be 'run12', got {data.get('run')!r}")
    ceiling_usd = data.get("ceiling_usd")
    if isinstance(ceiling_usd, bool) or not isinstance(ceiling_usd, (int, float)):
        raise CeilingError("ceiling_usd must be a number")
    if float(ceiling_usd) <= 0 or float(ceiling_usd) > SPEND_CAP_USD:
        raise CeilingError(
            f"Run 12 refuses ceiling_usd={ceiling_usd}; must be in (0, {SPEND_CAP_USD:.2f}]"
        )
    return data


def price_usage_micro(model: str, usage: Usage, prices: dict[str, Any]) -> int:
    """Compute micro-dollar cost for one response usage."""
    entry = prices.get(model) or prices.get("deepseek-flash")
    if not isinstance(entry, dict):
        return 0
    hit_rate = float(entry.get("cache_hit_input_per_m") or entry.get("input_cache_hit_per_m") or 0.0)
    miss_rate = float(entry.get("cache_miss_input_per_m") or entry.get("input_cache_miss_per_m") or 0.0)
    out_rate = float(entry.get("output_per_m") or 0.0)
    usd = (
        usage.cache_hit_input * hit_rate
        + usage.cache_miss_input * miss_rate
        + usage.output * out_rate
    ) / 1_000_000.0
    return to_micro(usd)


class Run12SpendTracker:
    """Cumulative spend guard shared across all 4 Run 12 cells."""

    def __init__(
        self,
        ceiling_usd: float,
        record_path: Path | None = None,
        max_session_reserve_usd: float = 0.02,
    ) -> None:
        if ceiling_usd <= 0 or ceiling_usd > SPEND_CAP_USD:
            raise CeilingError(f"ceiling_usd {ceiling_usd} out of bounds (0, {SPEND_CAP_USD:.2f}]")
        self.ceiling_micro = to_micro(ceiling_usd)
        self.reserve_micro = to_micro(max_session_reserve_usd)
        self.record_path = record_path
        self.spent_micro = 0
        self.cells_recorded: list[str] = []
        if record_path is not None and record_path.exists():
            data = json.loads(record_path.read_bytes().decode("utf-8"))
            if data.get("run") != "run12":
                raise CeilingError(f"spend record {record_path} is not tagged run='run12'")
            self.spent_micro = int(data.get("spent_micro", 0))
            self.cells_recorded = list(data.get("cells", []))

    @property
    def spent_usd(self) -> float:
        return from_micro(self.spent_micro)

    @property
    def ceiling_usd(self) -> float:
        return from_micro(self.ceiling_micro)

    def check_before_session(self) -> None:
        if self.spent_micro + self.reserve_micro > self.ceiling_micro:
            raise SpendCapExceeded(
                f"Run 12 spend cap reached: spent {self.spent_usd:.6f} USD + reserve "
                f"{from_micro(self.reserve_micro):.6f} USD > ceiling {self.ceiling_usd:.2f} USD"
            )

    def charge_micro(self, delta_micro: int, cell: str) -> None:
        if delta_micro < 0:
            raise ValueError("spend delta must be non-negative")
        if self.spent_micro + delta_micro > self.ceiling_micro:
            raise SpendCapExceeded(
                f"Run 12 call would exceed ceiling: {from_micro(self.spent_micro + delta_micro):.6f} USD "
                f"> {self.ceiling_usd:.2f} USD"
            )
        self.spent_micro += delta_micro
        if cell not in self.cells_recorded:
            self.cells_recorded.append(cell)
        self.save()

    def save(self) -> None:
        if self.record_path is None:
            return
        self.record_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "run": "run12",
            "ceiling_usd": self.ceiling_usd,
            "ceiling_micro": self.ceiling_micro,
            "spent_usd": self.spent_usd,
            "spent_micro": self.spent_micro,
            "cells": self.cells_recorded,
        }
        self.record_path.write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )


def _execute_tool_r12(tool_call: ToolCall, bundle: Path) -> str:
    if tool_call.name not in TOOLS_BY_NAME_R12:
        return f"error: unknown tool {tool_call.name!r}"
    try:
        arguments = json.loads(tool_call.arguments_json)
    except (TypeError, ValueError):
        return "error: tool arguments are not valid JSON"
    if not isinstance(arguments, dict):
        return "error: tool arguments must be a JSON object"
    if tool_call.name == "open_item":
        item_id = arguments.get("item_id")
        if not isinstance(item_id, str):
            return "error: item_id must be a string"
        try:
            return open_item_r12(bundle, item_id)
        except (ItemError, OSError) as exc:
            return f"error: {exc}"
    if tool_call.name == "run_query":
        sql = arguments.get("sql")
        if not isinstance(sql, str):
            return "error: sql must be a string"
        try:
            return run_query_r12(bundle, sql)
        except (SqlRunError, OSError) as exc:
            return f"error: {exc}"
    return f"error: unknown tool {tool_call.name!r}"


def run_session_r12(
    *,
    client: Any,
    session: SessionContext,
    system_text: str,
    bundle_dir: Path,
    findings: Sequence[Finding],
    queue: Sequence[dict[str, Any]],
    step_cap: int = STEP_CAP,
    token_cap: int = TOKEN_CAP,
    dry_run: bool = False,
    prices: dict[str, Any] | None = None,
) -> tuple[LoopResult, int, Usage]:
    """Run one Run 12 reviewer session using Run 12 tools (open_item, run_query)."""
    contract = (bundle_dir / "contract.md").read_text(encoding="utf-8")
    first_user = _first_user_message(contract, findings, queue, prior_answer=None)
    messages: list[Message] = [
        Message(role="system", content=system_text),
        Message(role="user", content=first_user),
    ]
    budget = Budget(step_cap=step_cap, token_cap=token_cap)
    opened_item_ids: list[str] = []
    opened_items: list[tuple[str, bool]] = []
    total_cost_micro = 0
    total_hit = 0
    total_miss = 0
    total_out = 0
    price_table = prices or {}

    def _ask() -> Response:
        nonlocal total_cost_micro, total_hit, total_miss, total_out
        req = Request(
            provider=deepseek.PROVIDER,
            model=deepseek.DEEPSEEK_API["model_id"],
            messages=tuple(messages),
            tools=TOOL_SPECS_R12,
            temperature=0,
            seed=None,
            max_tokens=MAX_TOKENS,
            thinking_mode=False,
            response_format=None,
            user_id=session.user_id,
            role="reviewer",
            session_id=session.session_id,
        )
        resp = client.complete(req)
        total_hit += resp.usage.cache_hit_input
        total_miss += resp.usage.cache_miss_input
        total_out += resp.usage.output
        if not dry_run:
            total_cost_micro += price_usage_micro(resp.returned_model, resp.usage, price_table)
        return resp

    while True:
        resp = _ask()
        if not resp.tool_calls:
            parsed = parse_final_answer(resp.text)
            usage_sum = Usage(total_hit, total_miss, total_out)
            if parsed is None:
                return (
                    LoopResult(
                        label="ESCALATE-unresolved",
                        earliest_diagnostic_id=None,
                        cited_ids=(),
                        steps=budget.steps,
                        evidence_tokens=budget.tokens,
                        binding=budget.binding,
                        raw_answer=resp.text,
                        outcome="format_failure",
                        opened_item_ids=tuple(opened_item_ids),
                        opened_items=tuple(opened_items),
                    ),
                    total_cost_micro,
                    usage_sum,
                )
            return (
                LoopResult(
                    label=parsed.decision,
                    earliest_diagnostic_id=parsed.earliest,
                    cited_ids=parsed.cited,
                    steps=budget.steps,
                    evidence_tokens=budget.tokens,
                    binding=budget.binding,
                    raw_answer=resp.text,
                    outcome="answer",
                    opened_item_ids=tuple(opened_item_ids),
                    opened_items=tuple(opened_items),
                ),
                total_cost_micro,
                usage_sum,
            )

        messages.append(Message(role="assistant", content=resp.text, tool_calls=resp.tool_calls))
        for tc in resp.tool_calls:
            if budget.binding:
                messages.append(
                    Message(role="tool", content=SKIPPED_TOOL_TEXT, tool_call_id=tc.id)
                )
                continue
            budget.record_step()
            raw_out = _execute_tool_r12(tc, bundle_dir)
            item_id = _opened_item_id(tc)
            if item_id is not None:
                opened_item_ids.append(item_id)
                opened_items.append((item_id, not raw_out.startswith("error: ")))
            clipped, _exhausted = budget.record_text(raw_out)
            messages.append(Message(role="tool", content=clipped, tool_call_id=tc.id))

        if budget.binding:
            messages.append(Message(role="user", content=FINAL_ANSWER_PROMPT))
            final_resp = _ask()
            usage_sum = Usage(total_hit, total_miss, total_out)
            if final_resp.tool_calls:
                return (
                    LoopResult(
                        label="ESCALATE-unresolved",
                        earliest_diagnostic_id=None,
                        cited_ids=(),
                        steps=budget.steps,
                        evidence_tokens=budget.tokens,
                        binding=True,
                        raw_answer=final_resp.text,
                        outcome="cap",
                        opened_item_ids=tuple(opened_item_ids),
                        opened_items=tuple(opened_items),
                    ),
                    total_cost_micro,
                    usage_sum,
                )
            parsed = parse_final_answer(final_resp.text)
            if parsed is None:
                return (
                    LoopResult(
                        label="ESCALATE-unresolved",
                        earliest_diagnostic_id=None,
                        cited_ids=(),
                        steps=budget.steps,
                        evidence_tokens=budget.tokens,
                        binding=True,
                        raw_answer=final_resp.text,
                        outcome="cap",
                        opened_item_ids=tuple(opened_item_ids),
                        opened_items=tuple(opened_items),
                    ),
                    total_cost_micro,
                    usage_sum,
                )
            return (
                LoopResult(
                    label=parsed.decision,
                    earliest_diagnostic_id=parsed.earliest,
                    cited_ids=parsed.cited,
                    steps=budget.steps,
                    evidence_tokens=budget.tokens,
                    binding=True,
                    raw_answer=final_resp.text,
                    outcome="answer_at_cap",
                    opened_item_ids=tuple(opened_item_ids),
                    opened_items=tuple(opened_items),
                ),
                total_cost_micro,
                usage_sum,
            )


def _mock_resp(text: str, tool_calls: tuple[ToolCall, ...] = ()) -> Response:
    raw = text.encode("utf-8")
    return Response(
        text=text,
        tool_calls=tool_calls,
        returned_model="deepseek-flash",
        usage=Usage(cache_hit_input=0, cache_miss_input=100, output=25),
        latency_ms=1,
        status=200,
        attempts=1,
        raw_sha256=sha256_bytes(raw),
        usage_estimated=False,
    )


def make_dry_run_client_r12(
    *,
    cell: str,
    arm: str,
    template_index: int,
    rep: int,
    has_mandatory_findings: bool,
) -> MockClient:
    """Deterministic $0 offline mock client exercising Run 12 tools and scorer paths."""
    calls: list[ToolCall] = []
    if template_index == 0 and rep == 1:
        calls = [
            ToolCall("r12-1", "open_item", '{"item_id":"metric_spec.json"}'),
            ToolCall("r12-2", "open_item", '{"item_id":"users.csv"}'),
            ToolCall("r12-3", "open_item", '{"item_id":"signups.csv"}'),
            ToolCall("r12-4", "open_item", '{"item_id":"activations.csv"}'),
            ToolCall("r12-5", "open_item", '{"item_id":"result.json"}'),
            ToolCall("r12-6", "run_query", '{"sql":"SELECT COUNT(*) AS n FROM users"}'),
        ]
    elif has_mandatory_findings:
        calls = [
            ToolCall("r12-1", "open_item", '{"item_id":"result.json"}'),
            ToolCall("r12-2", "open_item", '{"item_id":"receipt.json"}'),
        ]
    else:
        calls = [
            ToolCall("r12-1", "open_item", '{"item_id":"result.json"}'),
            ToolCall("r12-2", "run_query", '{"sql":"SELECT COUNT(*) AS n FROM signups"}'),
        ]

    if has_mandatory_findings:
        answer = "DECISION: HOLD\nEARLIEST: receipt.json\nCITED: receipt.json, result.json"
    elif template_index == 58:
        if rep == 1:
            answer = "DECISION: PUBLISH\nEARLIEST: none\nCITED: result.json"
        elif rep == 2:
            answer = "DECISION: HOLD\nEARLIEST: result.json\nCITED: result.json"
        else:
            answer = "UNPARSEABLE FORMAT FOR TIE TEST"
    elif template_index == 59:
        answer = "UNPARSEABLE FORMAT FOR ESCALATE TEST"
    else:
        if cell.endswith("old-rule") and (template_index % 3 == 0):
            answer = "DECISION: HOLD\nEARLIEST: result.json\nCITED: result.json"
        else:
            answer = "DECISION: PUBLISH\nEARLIEST: none\nCITED: result.json"

    return MockClient([_mock_resp("", tuple(calls)), _mock_resp(answer)])


def make_live_deepseek_client() -> deepseek.DeepSeekClient:
    """Create a live DeepSeekClient using pilot.transport.make_https_transport().

    Never called during dry-run or network-free unit tests unless patched.
    """
    api_key = os.environ.get(deepseek.KEY_ENV_NAME, "").strip()
    if not api_key:
        raise LiveCallRefused(f"{deepseek.KEY_ENV_NAME} is not set")
    return deepseek.DeepSeekClient(
        transport=make_https_transport(),
        api_key_provider=lambda: api_key,
    )


def run_cell_r12(
    *,
    cell: str,
    bundles_dir: Path,
    out_dir: Path,
    spend_tracker: Run12SpendTracker,
    dry_run: bool = True,
    replicates: int = 3,
    wall_clock_cap_s: float = WALL_CLOCK_CAP_S,
    run_start_ts: float | None = None,
    clock: Callable[[], float] = time.monotonic,
    client_factory: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Execute one Run 12 cell across all templates in bundles_dir."""
    if cell not in CELL_SPECS:
        raise ValueError(f"unknown Run 12 cell: {cell!r}; expected one of {RUN12_CELLS}")
    arm, condition = CELL_SPECS[cell]
    system_text, system_sha, body_sha, arm_sha, common_sha = build_system_prompt_r12(arm, condition)
    prices = load_prices()

    template_dirs = sorted(
        p for p in Path(bundles_dir).iterdir() if p.is_dir() and (p / "contract.md").is_file()
    )
    if not template_dirs:
        raise ValueError(f"no bundles found under {bundles_dir}")

    cell_dir = Path(out_dir) / cell
    cell_dir.mkdir(parents=True, exist_ok=True)
    sessions_path = cell_dir / "sessions.jsonl"

    start_ts = clock() if run_start_ts is None else run_start_ts
    records: list[dict[str, Any]] = []
    errors = 0
    wall_clock_stopped = False
    spend_cap_stopped = False
    cell_cost_micro = 0
    tools_exercised: set[str] = set()
    items_opened_ok: set[str] = set()

    for t_idx, bdir in enumerate(template_dirs):
        tid = bdir.name
        evidence_items = load_evidence(bdir)
        by_id = {str(item["id"]): item for item in evidence_items}

        if arm == "B":
            findings = run_all_checks_r12(bdir)
            order_ids = severity_queue(bdir)
        else:
            findings = ()
            order_ids = ()

        for rep in range(1, replicates + 1):
            elapsed = clock() - start_ts
            if elapsed >= wall_clock_cap_s:
                wall_clock_stopped = True
                break

            try:
                spend_tracker.check_before_session()
            except SpendCapExceeded:
                spend_cap_stopped = True
                break

            if arm == "A":
                seed_bytes = hashlib.sha256(f"run12:{cell}:{tid}:{rep}".encode("utf-8")).digest()
                order_ids = random_queue(bdir, int.from_bytes(seed_bytes[:8], "big"))

            queue = [by_id[eid] for eid in order_ids if eid in by_id]
            session_id = f"run12-{cell}-{tid}-r{rep}"
            session_nonce = hashlib.sha256(session_id.encode("utf-8")).hexdigest()[:16]
            session_ctx = SessionContext(
                case_id=tid,
                arm=arm,
                replicate=rep,
                role="reviewer",
                session_id=session_id,
                user_id="run12-reviewer",
                session_nonce=session_nonce,
            )

            if client_factory is not None:
                client = client_factory(
                    cell=cell,
                    arm=arm,
                    template_id=tid,
                    template_index=t_idx,
                    rep=rep,
                    has_mandatory_findings=bool(findings),
                )
            elif dry_run:
                client = make_dry_run_client_r12(
                    cell=cell,
                    arm=arm,
                    template_index=t_idx,
                    rep=rep,
                    has_mandatory_findings=bool(findings),
                )
            else:
                client = make_live_deepseek_client()

            try:
                result, cost_micro, usage = run_session_r12(
                    client=client,
                    session=session_ctx,
                    system_text=system_text,
                    bundle_dir=bdir,
                    findings=findings,
                    queue=queue,
                    dry_run=dry_run,
                    prices=prices,
                )
                if not dry_run and cost_micro > 0:
                    spend_tracker.charge_micro(cost_micro, cell)
                cell_cost_micro += cost_micro
                for item_id, ok in result.opened_items:
                    tools_exercised.add("open_item")
                    if ok:
                        items_opened_ok.add(item_id)
                if result.steps > len(result.opened_item_ids):
                    tools_exercised.add("run_query")
                rec = {
                    "run": "run12",
                    "cell": cell,
                    "arm": arm,
                    "condition": condition,
                    "template_id": tid,
                    "replicate": rep,
                    "session_id": session_id,
                    "dry_run": dry_run,
                    "label": result.label,
                    "earliest_diagnostic_id": result.earliest_diagnostic_id,
                    "cited_ids": list(result.cited_ids),
                    "steps": result.steps,
                    "evidence_tokens": result.evidence_tokens,
                    "binding": result.binding,
                    "session_outcome": result.outcome,
                    "opened_item_ids": list(result.opened_item_ids),
                    "opened_items": [[k, ok] for k, ok in result.opened_items],
                    "mandatory_findings_count": len(findings),
                    "mandatory_finding_sources": sorted({f.source for f in findings}),
                    "system_prompt_sha256": system_sha,
                    "system_body_sha256": body_sha,
                    "arm_prompt_sha256": arm_sha,
                    "common_prompt_sha256": common_sha,
                    "cost_usd": from_micro(cost_micro),
                    "cost_micro": cost_micro,
                    "usage": {
                        "cache_hit_input": usage.cache_hit_input,
                        "cache_miss_input": usage.cache_miss_input,
                        "output": usage.output,
                    },
                    "error": None,
                }
            except SpendCapExceeded:
                spend_cap_stopped = True
                break
            except Exception as exc:
                errors += 1
                rec = {
                    "run": "run12",
                    "cell": cell,
                    "arm": arm,
                    "condition": condition,
                    "template_id": tid,
                    "replicate": rep,
                    "session_id": session_id,
                    "dry_run": dry_run,
                    "label": "ESCALATE-unresolved",
                    "earliest_diagnostic_id": None,
                    "cited_ids": [],
                    "steps": 0,
                    "evidence_tokens": 0,
                    "binding": False,
                    "session_outcome": "error",
                    "opened_item_ids": [],
                    "opened_items": [],
                    "mandatory_findings_count": len(findings),
                    "mandatory_finding_sources": sorted({f.source for f in findings}),
                    "system_prompt_sha256": system_sha,
                    "system_body_sha256": body_sha,
                    "arm_prompt_sha256": arm_sha,
                    "common_prompt_sha256": common_sha,
                    "cost_usd": 0.0,
                    "cost_micro": 0,
                    "usage": {"cache_hit_input": 0, "cache_miss_input": 0, "output": 0},
                    "error": f"{type(exc).__name__}: {exc}",
                }
            records.append(rec)

        if wall_clock_stopped or spend_cap_stopped:
            break

    with sessions_path.open("w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec, sort_keys=True) + "\n")

    manifest = {
        "run": "run12",
        "cell": cell,
        "arm": arm,
        "condition": condition,
        "dry_run": dry_run,
        "sessions_completed": len(records),
        "sessions_expected": len(template_dirs) * replicates,
        "errors": errors,
        "wall_clock_stopped": wall_clock_stopped,
        "spend_cap_stopped": spend_cap_stopped,
        "cost_usd": from_micro(cell_cost_micro),
        "cost_micro": cell_cost_micro,
        "tool_names": [s.name for s in TOOL_SPECS_R12],
        "tools_exercised": sorted(tools_exercised),
        "items_opened_ok": sorted(items_opened_ok),
        "system_prompt_sha256": system_sha,
        "system_body_sha256": body_sha,
        "arm_prompt_sha256": arm_sha,
        "common_prompt_sha256": common_sha,
        "accurate_budget_line_verified": True,
    }
    (cell_dir / "cell_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return manifest


def run_all_cells_r12(
    *,
    bundles_dir: Path,
    out_dir: Path,
    cells: Sequence[str] = RUN12_CELLS,
    ceiling_path: Path = DEFAULT_CEILING_PATH,
    spend_record_path: Path | None = None,
    dry_run: bool = True,
    replicates: int = 3,
    wall_clock_cap_s: float = WALL_CLOCK_CAP_S,
    clock: Callable[[], float] = time.monotonic,
    client_factory: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Run all requested Run 12 cells under shared ceiling and wall-clock caps."""
    ceiling = load_ceiling_r12(ceiling_path)
    tracker = Run12SpendTracker(
        ceiling_usd=float(ceiling["ceiling_usd"]),
        record_path=spend_record_path,
    )
    start_ts = clock()
    cell_manifests: dict[str, Any] = {}
    for cell in cells:
        manifest = run_cell_r12(
            cell=cell,
            bundles_dir=bundles_dir,
            out_dir=out_dir,
            spend_tracker=tracker,
            dry_run=dry_run,
            replicates=replicates,
            wall_clock_cap_s=wall_clock_cap_s,
            run_start_ts=start_ts,
            clock=clock,
            client_factory=client_factory,
        )
        cell_manifests[cell] = manifest
        if manifest["wall_clock_stopped"] or manifest["spend_cap_stopped"]:
            break

    elapsed_s = max(0.0, clock() - start_ts)
    summary = {
        "run": "run12",
        "dry_run": dry_run,
        "cells_requested": list(cells),
        "cells_completed": list(cell_manifests.keys()),
        "sessions_completed": sum(m["sessions_completed"] for m in cell_manifests.values()),
        "errors": sum(m["errors"] for m in cell_manifests.values()),
        "total_cost_usd": tracker.spent_usd,
        "ceiling_usd": tracker.ceiling_usd,
        "wall_clock_cap_s": wall_clock_cap_s,
        "elapsed_s": round(elapsed_s, 3),
        "wall_clock_stopped": any(m["wall_clock_stopped"] for m in cell_manifests.values()),
        "spend_cap_stopped": any(m["spend_cap_stopped"] for m in cell_manifests.values()),
        "cell_manifests": cell_manifests,
    }
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    (Path(out_dir) / "run_summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return summary


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run 12 4-cell harness runner")
    parser.add_argument("--bundles-dir", required=True, type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--run12-cell", choices=RUN12_CELLS, default=None)
    parser.add_argument("--all-cells", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--ceiling", type=Path, default=DEFAULT_CEILING_PATH)
    parser.add_argument("--spend-record", type=Path, default=None)
    parser.add_argument("--replicates", type=int, default=3)
    parser.add_argument("--wall-clock-cap", type=float, default=WALL_CLOCK_CAP_S)
    args = parser.parse_args(argv)

    if args.dry_run == args.live:
        parser.error("specify exactly one of --dry-run or --live")
    if args.run12_cell is not None:
        cells = (args.run12_cell,)
    elif args.all_cells:
        cells = RUN12_CELLS
    else:
        parser.error("specify --run12-cell CELL or --all-cells")

    summary = run_all_cells_r12(
        bundles_dir=args.bundles_dir,
        out_dir=args.out_dir,
        cells=cells,
        ceiling_path=args.ceiling,
        spend_record_path=args.spend_record,
        dry_run=args.dry_run,
        replicates=args.replicates,
        wall_clock_cap_s=args.wall_clock_cap,
    )
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
