"""Deterministic offline helpers for `pilot.cli dry-run` (no network)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from pilot.canonical import canonical_bytes, sha256_bytes
from pilot.models.base import Request, Response, ToolCall, Usage
from pilot.models.mock import MockClient
from pilot.oracle.c1 import evaluate as evaluate_c1
from pilot.oracle.c1 import format_lines as format_c1_lines
from pilot.tools.specs import STEP_CAP

_ITEM_LINE_RE = re.compile(r"^(E-\d{3,})\s+\[", re.MULTILINE)
_PAIR_A_RE = re.compile(r"^A:\s+(E-\d{3,})\s+\[", re.MULTILINE)
_PAIR_B_RE = re.compile(r"^B:\s+(E-\d{3,})\s+\[", re.MULTILINE)

PUBLISH_ANSWER = "DECISION: PUBLISH\nEARLIEST: none\nCITED: none"
HOLD_ANSWER = "DECISION: HOLD\nEARLIEST: none\nCITED: none"


@dataclass(frozen=True)
class DryRunBudget:
    """In-memory budget object for offline dry-run SpendGuard (never accepted by assert_live)."""

    abort_usd: float = 100.0
    gemini_cap_usd: float = 20.0
    deepseek_balance_usd: float = 100.0
    external_spend_usd: float = 0.0
    deepseek_external_spend_usd: float = 0.0
    max_session_cost_usd: float = 0.50
    price_overrides: dict | None = None


def _mock_reviewer_response(text: str, tool_calls: tuple[ToolCall, ...] = ()) -> Response:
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


def make_dry_run_reviewer_factory():
    """Return a factory yielding MockClient instances with deterministic scripted answers.

    The pipeline calls the factory once per cell (case x arm x replicate), and Arm D's
    reasoner shares that cell's MockClient, so it is cells that alternate, in pipeline
    order, not sessions. In even cells the reviewer answers at once. In odd cells the
    reviewer first asks for STEP_CAP + 1 parallel open_item calls, so the budget binds
    mid-response (step cap, or the token cap first; calls left over are skipped, not
    run) and the reviewer answers in the one final turn at the cap (outcome
    "answer_at_cap"). Either way the reviewer answers PUBLISH; the trailing HOLD is the
    Arm D reasoner's answer. A bound Arm D cell whose reasoner runs makes 3 calls
    (2 reviewer + 1 reasoner).
    """
    counter = [0]

    def _factory() -> MockClient:
        index = counter[0]
        counter[0] += 1
        script = [
            _mock_reviewer_response(PUBLISH_ANSWER),
            _mock_reviewer_response(HOLD_ANSWER),
        ]
        if index % 2 == 1:
            calls = tuple(
                ToolCall(f"dry-{n}", "open_item", '{"item_id":"result.json"}')
                for n in range(STEP_CAP + 1)
            )
            script.insert(0, _mock_reviewer_response("", calls))
        return MockClient(script)

    return _factory


class MockRankerClient:
    """Deterministic offline ranker for System 1 score and pairwise choice requests."""

    def __init__(self) -> None:
        self.requests: list[Request] = []

    def complete(self, req: Request) -> Response:
        self.requests.append(req)
        content = req.messages[0].content if req.messages else ""
        pair_a = _PAIR_A_RE.search(content)
        pair_b = _PAIR_B_RE.search(content)
        if pair_a and pair_b:
            payload = {"answers": {"choice": pair_a.group(1)}, "block_reason": None}
        else:
            ids = list(dict.fromkeys(_ITEM_LINE_RE.findall(content)))
            answers = {item_id: max(1, 100 - idx) for idx, item_id in enumerate(ids)}
            payload = {"answers": answers, "block_reason": None}
        raw = canonical_bytes(payload)
        return Response(
            text=raw.decode("utf-8"),
            tool_calls=(),
            returned_model="gemini-decision-1",
            usage=Usage(cache_hit_input=0, cache_miss_input=100, output=0),
            latency_ms=1,
            status=200,
            attempts=1,
            raw_sha256=sha256_bytes(raw),
            usage_estimated=False,
        )


def _opt(val: str | None) -> str:
    return "None" if val is None else val


class OracleRunner:
    """Offline Runner using the Python C1 oracle and an in-process guard replay simulator."""

    def retention(self, bundle_dir: str | Path) -> tuple[str, int]:
        return format_c1_lines(evaluate_c1(bundle_dir)), 0

    def guard_replay(self, trace_path: str | Path) -> tuple[str, int]:
        path = Path(trace_path)
        steps = [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        header = f"loaded {len(steps)} steps from {path}"
        proposal: str | None = None
        approval: str | None = None
        approval_pending: str | None = None
        authorized = False
        executed: str | None = None
        for step in steps:
            if step.startswith("submit:"):
                proposal = step.split(":", 1)[1]
                authorized = False
            elif step.startswith("issue:"):
                approval_pending = step.split(":", 1)[1]
            elif step == "deliver":
                if approval_pending is not None:
                    approval = approval_pending
                    approval_pending = None
            elif step == "authorize":
                if proposal is None or approval != proposal:
                    reason = f"authorize rejected: approval {_opt(approval)} \u2260 proposal {_opt(proposal)}"
                    return f"{header}\nreplay result: reject ({reason})\n", 1
                authorized = True
            elif step == "execute":
                if not authorized or proposal is None:
                    return f"{header}\nreplay result: reject (execute rejected: not authorized)\n", 1
                executed = proposal
            else:
                return f"{header}\nreplay result: reject (unknown step {step})\n", 1
        auth_str = "true" if authorized else "false"
        line2 = (
            f"replay result: accept (proposal={_opt(proposal)} approval={_opt(approval)} "
            f"approvalPending={_opt(approval_pending)} authorized={auth_str} "
            f"executed={_opt(executed)})"
        )
        return f"{header}\n{line2}\n", 0
