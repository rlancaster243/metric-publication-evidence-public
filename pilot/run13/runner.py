"""Run 13 end-to-end full-ladder pipeline and $0 offline G7 dry-run runner.

Executes Arms A, B, B+, C, C-shuf, D, and I with:
- System 1 synced to OPTIONAL_TOKEN_CAP (1,350 tokens)
- Explicit [PASS]/[FAIL] pre-run check receipts
- Static canonical bundle file catalog for all arms
- Dual-pool SplitBudget (core bundle verification separate from optional E-nnn cap)
- Automated Protocol v2 H1-H7 + Plan v3.3 H8 aggregate scoring

Live calls are refused unless --live, MPE_LIVE=1, valid ceiling <= $50.00, and
operator environment keys are present.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from pilot.calllog import CallLog
from pilot.canonical import sha256_bytes, sha256_file, sha256_hex
from pilot.dryrun import DryRunBudget, MockRankerClient, OracleRunner
from pilot.generator.spec import load_table
from pilot.models import deepseek, gemini_decision
from pilot.models.base import (
    LiveCallRefused,
    ModelClient,
    Response,
    ToolCall,
    Usage,
    new_session,
)
from pilot.models.mock import MockClient
from pilot.pipeline import generate_to_dirs
from pilot.run13 import (
    OPTIONAL_TOKEN_CAP,
    RUN13_ARMS,
    RUN13_EXPLORATORY_ARMS,
    SPEND_CAP_USD,
    WALL_CLOCK_CAP_S,
)
from pilot.run13.arms import (
    ARMS_R13,
    DecisionR13,
    RunContextR13,
    run_arm_r13,
)
from pilot.run13.scoring import score_run13
from pilot.spend import SpendGuard, cost_micro, from_micro, load_prices, to_micro
from pilot.system1 import System1, System1Error
from pilot.tools.ranked_queue import load_evidence
from pilot.tools.runner import Runner, SubprocessRunner
from pilot.transport import env_api_key_provider, make_https_transport

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CEILING_PATH = Path(__file__).resolve().parent / "ceiling.json"
DEFAULT_TEST_TABLE = REPO_ROOT / "pilot" / "tests" / "data" / "test_templates.json"

_QUEUE_EID_RE = re.compile(r"^- (E-\d{3})\b", re.MULTILINE)
_FAIL_LINE_RE = re.compile(r"^- \[FAIL\]\s+(\S+):.*?\(items:\s*([^)]+)\)", re.MULTILINE)


class CeilingError(ValueError):
    """Raised when ceiling.json is missing, malformed, or exceeds $50.00."""


class SpendCapExceeded(RuntimeError):
    """Raised when cumulative spend would exceed the Run 13 hard cap."""


def load_ceiling_r13(path: str | Path = DEFAULT_CEILING_PATH) -> dict[str, Any]:
    """Load Run 13 ceiling.json and refuse any ceiling above SPEND_CAP_USD ($50.00)."""
    p = Path(path)
    try:
        data = json.loads(p.read_bytes().decode("utf-8"))
    except (OSError, ValueError) as exc:
        raise CeilingError(f"could not read ceiling file {p}: {exc}") from exc
    if not isinstance(data, dict):
        raise CeilingError("ceiling file must be a JSON object")
    if data.get("run") != "run13":
        raise CeilingError(f"ceiling file run must be 'run13', got {data.get('run')!r}")
    ceiling_usd = data.get("ceiling_usd")
    if isinstance(ceiling_usd, bool) or not isinstance(ceiling_usd, (int, float)):
        raise CeilingError("ceiling_usd must be a number")
    if float(ceiling_usd) <= 0 or float(ceiling_usd) > SPEND_CAP_USD:
        raise CeilingError(
            f"Run 13 refuses ceiling_usd={ceiling_usd}; must be in (0, {SPEND_CAP_USD:.2f}]"
        )
    return data


class Run13SpendTracker:
    """Cumulative spend guard enforcing the Run 13 hard ceiling (<= $50.00)."""

    def __init__(
        self,
        ceiling_usd: float,
        *,
        record_path: Path | None = None,
        max_session_reserve_usd: float = 0.05,
    ) -> None:
        if ceiling_usd <= 0 or ceiling_usd > SPEND_CAP_USD:
            raise CeilingError(f"ceiling_usd {ceiling_usd} out of bounds (0, {SPEND_CAP_USD:.2f}]")
        self.ceiling_micro = to_micro(ceiling_usd)
        self.reserve_micro = to_micro(max_session_reserve_usd)
        self.record_path = record_path
        self.spent_micro = 0
        if record_path is not None and record_path.exists():
            data = json.loads(record_path.read_bytes().decode("utf-8"))
            if data.get("run") != "run13":
                raise CeilingError(f"spend record {record_path} is not tagged run='run13'")
            self.spent_micro = int(data.get("spent_micro", 0))

    @property
    def spent_usd(self) -> float:
        return from_micro(self.spent_micro)

    @property
    def ceiling_usd(self) -> float:
        return from_micro(self.ceiling_micro)

    def check_before_session(self) -> None:
        if self.spent_micro + self.reserve_micro > self.ceiling_micro:
            raise SpendCapExceeded(
                f"Run 13 spend cap reached: spent {self.spent_usd:.6f} USD + reserve "
                f"{from_micro(self.reserve_micro):.6f} USD > ceiling {self.ceiling_usd:.2f} USD"
            )

    def charge_micro(self, delta_micro: int) -> None:
        if delta_micro < 0:
            raise ValueError("spend delta must be non-negative")
        if self.spent_micro + delta_micro > self.ceiling_micro:
            raise SpendCapExceeded(
                f"Run 13 call would exceed ceiling: {from_micro(self.spent_micro + delta_micro):.6f} USD "
                f"> {self.ceiling_usd:.2f} USD"
            )
        self.spent_micro += delta_micro
        self.save()

    def save(self) -> None:
        if self.record_path is None:
            return
        self.record_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "run": "run13",
            "ceiling_usd": self.ceiling_usd,
            "ceiling_micro": self.ceiling_micro,
            "spent_usd": self.spent_usd,
            "spent_micro": self.spent_micro,
        }
        self.record_path.write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )


class _SpendTrackedClient(ModelClient):
    """Wraps a ModelClient to price and charge each call against Run13SpendTracker."""

    def __init__(
        self,
        inner: ModelClient,
        tracker: Run13SpendTracker,
        prices: dict[str, Any],
        *,
        dry_run: bool,
    ) -> None:
        self._inner = inner
        self._tracker = tracker
        self._prices = prices
        self._dry_run = dry_run

    def __getattr__(self, name: str):
        return getattr(self._inner, name)

    def complete(self, req) -> Response:
        if not self._dry_run:
            self._tracker.check_before_session()
        resp = self._inner.complete(req)
        if not self._dry_run:
            try:
                delta = cost_micro(req.model, resp.usage, self._prices)
            except Exception:  # noqa: BLE001 - fail closed using session reservation
                delta = self._tracker.reserve_micro
            self._tracker.charge_micro(delta)
        return resp


def _mock_resp(text: str, tool_calls: tuple[ToolCall, ...] = ()) -> Response:
    raw = text.encode("utf-8")
    return Response(
        text=text,
        tool_calls=tool_calls,
        returned_model="deepseek-flash",
        usage=Usage(cache_hit_input=0, cache_miss_input=120, output=30),
        latency_ms=1,
        status=200,
        attempts=1,
        raw_sha256=sha256_bytes(raw),
        usage_estimated=False,
    )


class DryRunReviewerClientR13(ModelClient):
    """Deterministic $0 offline reviewer simulating Run 13 core + optional inspection.

    Inspects the first user message's [PASS]/[FAIL] receipts and optional queue:
    - Always verifies core bundle files (Arm A checks process metadata + result.json + SQL;
      pre-checked arms open result.json + SQL, relying on [PASS] receipts for process files).
    - Opens optional E-nnn items in queue order until either the queue finishes or the
      optional 1,350-token pool binds (exercising SplitBudget isolation).
    - If a [FAIL] receipt is present, emits HOLD citing the first failing receipt item.
    - Otherwise emits PUBLISH citing result.json (and in Arm D reasoner turns, confirms
      the decision cleanly).
    """

    def __init__(self, *, arm_name: str, simulate_d_contradiction: bool = False) -> None:
        self.arm_name = arm_name
        self.simulate_d_contradiction = simulate_d_contradiction
        self._turn_by_session: dict[str, int] = {}

    def complete(self, req) -> Response:
        sid = req.session_id
        turn = self._turn_by_session.get(sid, 0)
        self._turn_by_session[sid] = turn + 1

        first_user = req.messages[1].content if len(req.messages) > 1 else ""
        fail_matches = _FAIL_LINE_RE.findall(first_user)
        queue_eids = _QUEUE_EID_RE.findall(first_user)

        # Reasoner second session (Arm D): no tools, finalize directly.
        if req.role == "reasoner":
            if fail_matches:
                first_item = fail_matches[0][1].split(",")[0].strip()
                return _mock_resp(
                    f"DECISION: HOLD\nEARLIEST: {first_item}\nCITED: {first_item}, result.json"
                )
            return _mock_resp("DECISION: PUBLISH\nEARLIEST: none\nCITED: result.json")

        # Turn 0: core verification calls (demonstrating core pool does not eat optional cap).
        if turn == 0:
            if self.arm_name == "A":
                calls = (
                    ToolCall("r13-c1", "open_item", '{"item_id":"result.json"}'),
                    ToolCall("r13-c2", "open_item", '{"item_id":"coverage_manifest.json"}'),
                    ToolCall("r13-c3", "open_item", '{"item_id":"high_water_mark_us.txt"}'),
                    ToolCall("r13-c4", "open_item", '{"item_id":"receipt.json"}'),
                    ToolCall("r13-c5", "open_item", '{"item_id":"approval.json"}'),
                    ToolCall("r13-c6", "open_item", '{"item_id":"release_history.json"}'),
                    ToolCall("r13-c7", "run_query", '{"sql":"SELECT COUNT(*) AS n FROM users"}'),
                )
            else:
                calls = (
                    ToolCall("r13-c1", "open_item", '{"item_id":"result.json"}'),
                    ToolCall("r13-c2", "run_query", '{"sql":"SELECT COUNT(*) AS n FROM users"}'),
                )
            return _mock_resp("", calls)

        # Turn 1: inspect optional E-nnn items in queue order (up to 10 items to bind 1350 cap).
        if turn == 1 and queue_eids:
            calls = tuple(
                ToolCall(f"r13-o{i}", "open_item", json.dumps({"item_id": eid}))
                for i, eid in enumerate(queue_eids[:10], start=1)
            )
            return _mock_resp("", calls)

        # Final answer turn.
        if fail_matches:
            first_item = fail_matches[0][1].split(",")[0].strip()
            if self.arm_name == "D" and self.simulate_d_contradiction:
                # Deliberate initial contradiction so dry-run exercises Arm D reasoner path.
                return _mock_resp(
                    f"DECISION: PUBLISH\nEARLIEST: none\nCITED: {first_item}, result.json"
                )
            return _mock_resp(
                f"DECISION: HOLD\nEARLIEST: {first_item}\nCITED: {first_item}, result.json"
            )

        # In Arm A, check if any core tool return reported an error (e.g. receipt.json absent).
        if self.arm_name == "A":
            for msg in req.messages:
                if msg.role == "tool" and "receipt.json is not present" in (msg.content or ""):
                    return _mock_resp(
                        "DECISION: HOLD\nEARLIEST: release_history.json\nCITED: release_history.json"
                    )

        return _mock_resp("DECISION: PUBLISH\nEARLIEST: none\nCITED: result.json")


def _decision_row_r13(case_id: str, arm: str, rep: int, dec: DecisionR13) -> dict[str, Any]:
    return {
        "run": "run13",
        "case_id": case_id,
        "arm": arm,
        "replicate": rep,
        "label": dec.label,
        "earliest_diagnostic_id": dec.earliest_diagnostic_id,
        "cited_ids": list(dec.cited_ids),
        "steps": dec.steps,
        "core_steps": dec.core_steps,
        "optional_steps": dec.optional_steps,
        "evidence_tokens": dec.evidence_tokens,
        "budget_tokens": dec.budget_tokens,
        "core_tokens": dec.core_tokens,
        "core_budget_tokens": dec.core_budget_tokens,
        "total_tokens": dec.total_tokens,
        "binding": dec.binding,
        "optional_binding": dec.optional_binding,
        "core_binding": dec.core_binding,
        "flagged": dec.flagged,
        "forced_hold_reasons": list(dec.forced_hold_reasons),
        "session_outcome": dec.session_outcome,
        "reviewer_session_outcome": dec.reviewer_session_outcome,
        "opened_item_ids": list(dec.opened_item_ids),
        "opened_items": [[k, ok] for k, ok in dec.opened_items],
        "opened_optional_ids": list(dec.opened_optional_ids),
        "opened_core_ids": list(dec.opened_core_ids),
        "sql_queries_run": dec.sql_queries_run,
        "check_receipts": [r.to_dict() for r in dec.check_receipts],
        "queue_order": list(dec.queue_order),
        "optional_item_tokens": dict(dec.optional_item_tokens),
        "d_triggered": dec.d_triggered,
        "d_trigger_reason": dec.d_trigger_reason,
        "d_initial_label": dec.d_initial_label,
        "d_revised": dec.d_revised,
        "system_prompt_sha256": dec.system_prompt_sha256,
        "system_body_sha256": dec.system_body_sha256,
        "arm_prompt_sha256": dec.arm_prompt_sha256,
        "common_prompt_sha256": dec.common_prompt_sha256,
    }


def _make_live_clients() -> tuple[Callable[[str], ModelClient], ModelClient]:
    if os.environ.get("MPE_LIVE", "").strip() != "1":
        raise LiveCallRefused("Run 13 live mode requires MPE_LIVE=1")
    ds_provider = env_api_key_provider(deepseek.KEY_ENV_NAME)
    gm_provider = env_api_key_provider(gemini_decision.KEY_ENV_NAME)
    # Fail fast before starting any session if keys are absent.
    ds_provider()
    gm_provider()
    transport = make_https_transport()

    def _reviewer_factory(_arm_name: str) -> ModelClient:
        return deepseek.DeepSeekClient(transport=transport, api_key_provider=ds_provider)

    ranker = gemini_decision.GeminiDecisionClient(transport=transport, api_key_provider=gm_provider)
    return _reviewer_factory, ranker


def run_pipeline_r13(
    table: dict[str, Any],
    out_dir: str | Path,
    sealed_dir: str | Path,
    *,
    arms: Sequence[str] = RUN13_ARMS,
    replicates: int = 1,
    design: str = "Q",
    dry_run: bool = True,
    seed: int = 0,
    ceiling_path: str | Path = DEFAULT_CEILING_PATH,
    spend_record_path: str | Path | None = None,
    wall_clock_cap_s: float = WALL_CLOCK_CAP_S,
    d_trigger_mode: str = "contradiction_v2",
    enforce_g4: bool | None = None,
    retention_bin: str | Path | None = None,
    guard_bin: str | Path | None = None,
    reviewer_factory: Callable[[str], ModelClient] | None = None,
    ranker_client: ModelClient | None = None,
    runner: Runner | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> dict[str, Any]:
    """Run the full Run 13 hypothesis-aligned pipeline and return summary + aggregate H1-H8."""
    from pilot.g4 import check as check_g4

    if isinstance(replicates, bool) or not isinstance(replicates, int) or replicates < 1 or replicates % 2 == 0:
        raise ValueError("replicates must be a positive odd integer")
    arm_list = tuple(arms)
    for name in arm_list:
        if name not in ARMS_R13:
            raise ValueError(f"unknown Run 13 arm: {name!r}")

    should_check_g4 = (not dry_run) if enforce_g4 is None else bool(enforce_g4)
    g4_report = None
    if should_check_g4:
        g4_report = check_g4(table)
        if not (g4_report.pairwise_ok and g4_report.near_miss_ok and g4_report.authorship_ok):
            raise ValueError(
                f"Gate G4 failed: pairwise_ok={g4_report.pairwise_ok}, "
                f"near_miss_ok={g4_report.near_miss_ok}, authorship_ok={g4_report.authorship_ok}"
            )

    ceiling = load_ceiling_r13(ceiling_path)
    out_path = Path(out_dir)
    sealed_path = Path(sealed_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    prices = load_prices()
    tracker = Run13SpendTracker(
        ceiling_usd=float(ceiling["ceiling_usd"]),
        record_path=Path(spend_record_path) if spend_record_path is not None else out_path / "run13_spend.json",
    )

    if dry_run:
        rev_factory = reviewer_factory or (
            lambda arm_name: DryRunReviewerClientR13(
                arm_name=arm_name, simulate_d_contradiction=(arm_name == "D")
            )
        )
        rank_client = ranker_client or MockRankerClient()
        exec_runner = runner or OracleRunner()
        guard = SpendGuard(DryRunBudget(abort_usd=float(ceiling["ceiling_usd"])), ledger_path=out_path / "spend.jsonl")
    else:
        if reviewer_factory is not None and ranker_client is not None:
            rev_factory, rank_client = reviewer_factory, ranker_client
        else:
            rev_factory, rank_client = _make_live_clients()
        if runner is not None:
            exec_runner = runner
        else:
            if retention_bin is None or guard_bin is None:
                raise ValueError("Run 13 live mode requires --retention-bin and --guard-bin")
            rbin, gbin = Path(retention_bin), Path(guard_bin)
            if not (rbin.is_file() and os.access(rbin, os.X_OK)):
                raise ValueError(f"retention binary is not executable: {rbin}")
            if not (gbin.is_file() and os.access(gbin, os.X_OK)):
                raise ValueError(f"guard binary is not executable: {gbin}")
            exec_runner = SubprocessRunner(rbin, gbin)
        guard = SpendGuard(DryRunBudget(abort_usd=float(ceiling["ceiling_usd"])), ledger_path=out_path / "spend.jsonl")

    tracked_ranker = _SpendTrackedClient(rank_client, tracker, prices, dry_run=dry_run)
    call_log = CallLog(out_path / "calls.jsonl", run_id="run13-dry-run" if dry_run else "run13-live", guard=guard)
    cases = generate_to_dirs(table, out_path, sealed_path)

    start_ts = clock()
    wall_clock_stopped = False
    spend_cap_stopped = False
    incomplete: list[str] = []

    # Rank optional evidence with System 1 synced to OPTIONAL_TOKEN_CAP (1,350 tokens).
    needs_ranker = any(ARMS_R13[name].system1 for name in arm_list)
    ranked_by_case: dict[str, Any] = {}
    if needs_ranker:
        for case in cases:
            if clock() - start_ts >= wall_clock_cap_s:
                wall_clock_stopped = True
                incomplete.append(f"rank:{case.case_id}")
                continue
            if spend_cap_stopped:
                incomplete.append(f"rank:{case.case_id}")
                continue
            items = load_evidence(case.bundle_dir)
            try:
                ranked_by_case[case.case_id] = System1(
                    tracked_ranker,
                    budget_tokens=OPTIONAL_TOKEN_CAP,
                    call_log=call_log,
                ).rank(case.case_id, items, bundle=case.bundle_dir)
            except SpendCapExceeded:
                spend_cap_stopped = True
                incomplete.append(f"rank:{case.case_id}")
            except System1Error:
                incomplete.append(f"rank:{case.case_id}")

    rows: list[dict[str, Any]] = []
    prompt_hashes: dict[str, dict[str, str]] = {}

    for case in cases:
        rank_result = ranked_by_case.get(case.case_id)
        for arm_name in arm_list:
            spec = ARMS_R13[arm_name]
            if spec.system1 and rank_result is None:
                incomplete.extend(f"{case.case_id}:{arm_name}:{r}" for r in range(replicates))
                continue
            for rep in range(replicates):
                if clock() - start_ts >= wall_clock_cap_s:
                    wall_clock_stopped = True
                    incomplete.append(f"{case.case_id}:{arm_name}:{rep}")
                    continue
                if spend_cap_stopped:
                    incomplete.append(f"{case.case_id}:{arm_name}:{rep}")
                    continue
                cell_seed = sha256_hex(["run13", seed, case.case_id, arm_name, rep])
                cseed = int(cell_seed[:16], 16)
                rng = random.Random(cseed)
                ctx = RunContextR13(
                    session=new_session("reviewer", case.case_id, arm_name, rep, rng),
                    call_log=call_log,
                    order_seed=cseed,
                    workdir=out_path / "work" / case.case_id / arm_name / f"rep_{rep}",
                    session_factory=lambda role, _c=case.case_id, _a=arm_name, _r=rep, _g=rng: new_session(
                        role, _c, _a, _r, _g
                    ),
                    d_trigger_mode=d_trigger_mode,
                )
                tracked_reviewer = _SpendTrackedClient(
                    rev_factory(arm_name), tracker, prices, dry_run=dry_run
                )
                try:
                    decision = run_arm_r13(
                        arm_name,
                        case.bundle_dir,
                        rank_result,
                        tracked_reviewer,
                        exec_runner,
                        ctx,
                    )
                except SpendCapExceeded:
                    spend_cap_stopped = True
                    incomplete.append(f"{case.case_id}:{arm_name}:{rep}")
                    continue
                prompt_hashes.setdefault(
                    arm_name,
                    {
                        "arm_prompt_sha256": decision.arm_prompt_sha256,
                        "common_prompt_sha256": decision.common_prompt_sha256,
                        "system_body_sha256": decision.system_body_sha256,
                    },
                )
                rows.append(_decision_row_r13(case.case_id, arm_name, rep, decision))

    decisions_path = out_path / "decisions.jsonl"
    with decisions_path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(
                json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
                + "\n"
            )
    decisions_sha = sha256_file(decisions_path)
    (out_path / "decisions.sha256").write_text(f"{decisions_sha}  decisions.jsonl\n", encoding="utf-8")

    truth = {
        c.case_id: json.loads((sealed_path / f"{c.case_id}.truth.json").read_bytes().decode("utf-8"))
        for c in cases
    }
    agg = score_run13(rows, truth, k=replicates, design=design) if not incomplete else None

    if agg is not None:
        (out_path / "run13_agg.json").write_text(
            json.dumps(agg, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
            encoding="utf-8",
        )

    summary = {
        "run": "run13",
        "dry_run": dry_run,
        "design": design,
        "arms": list(arm_list),
        "exploratory_arms": [a for a in arm_list if a in RUN13_EXPLORATORY_ARMS],
        "cases": len(cases),
        "replicates": replicates,
        "decisions": len(rows),
        "decisions_sha256": decisions_sha,
        "system1_budget_tokens": OPTIONAL_TOKEN_CAP,
        "d_trigger_mode": d_trigger_mode,
        "ceiling_usd": float(ceiling["ceiling_usd"]),
        "total_cost_usd": tracker.spent_usd,
        "spend_cap_stopped": spend_cap_stopped,
        "wall_clock_stopped": wall_clock_stopped,
        "incomplete": incomplete,
        "prompt_hashes": prompt_hashes,
        "aggregate": agg,
    }
    if g4_report is not None:
        summary["g4"] = {
            "pairwise_ok": g4_report.pairwise_ok,
            "min_distance": g4_report.min_distance,
            "near_miss_count": g4_report.near_miss_count,
            "near_miss_ok": g4_report.near_miss_ok,
            "authorship_ok": g4_report.authorship_ok,
            "table_sha256": g4_report.table_sha256,
        }
    (out_path / "run_summary.json").write_text(
        json.dumps(summary, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return summary


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="MPE Run 13 hypothesis-aligned runner")
    parser.add_argument("--table", type=Path, default=DEFAULT_TEST_TABLE)
    parser.add_argument("--table-sha256", default=None, help="Optional expected SHA-256 of table file bytes")
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--sealed-dir", required=True, type=Path)
    parser.add_argument("--arms", default=",".join(RUN13_ARMS))
    parser.add_argument("--replicates", type=int, default=1)
    parser.add_argument("--design", choices=("Q", "P"), default="Q")
    parser.add_argument("--ceiling", type=Path, default=DEFAULT_CEILING_PATH)
    parser.add_argument("--spend-record", type=Path, default=None)
    parser.add_argument("--retention-bin", type=Path, default=None)
    parser.add_argument("--guard-bin", type=Path, default=None)
    parser.add_argument("--check-g4", action="store_true", default=False)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args(argv)

    if args.live and args.dry_run:
        raise SystemExit("pass either --dry-run or --live, not both")
    dry_run = not args.live
    if args.table_sha256 is not None:
        actual = sha256_file(args.table)
        if actual != args.table_sha256.strip().lower():
            raise SystemExit(
                f"template table sha256 mismatch: expected {args.table_sha256}, got {actual}"
            )
    arm_list = tuple(p.strip() for p in args.arms.split(",") if p.strip())
    table = load_table(args.table)
    summary = run_pipeline_r13(
        table,
        args.out_dir,
        args.sealed_dir,
        arms=arm_list,
        replicates=args.replicates,
        design=args.design,
        dry_run=dry_run,
        seed=args.seed,
        ceiling_path=args.ceiling,
        spend_record_path=args.spend_record,
        enforce_g4=(True if args.check_g4 else None),
        retention_bin=args.retention_bin,
        guard_bin=args.guard_bin,
    )
    print(json.dumps(summary, sort_keys=True, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
