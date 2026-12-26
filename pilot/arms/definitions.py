"""Arm definitions (brief 4.4).

An arm differs in procedure and tooling only. Pre-run checks, the Lean
differential and the guard replay run before the reviewer starts and do not use
reviewer steps. A Lean identity/count difference, or a release line other than
"OK", forces HOLD in B+ and I and is named in `forced_hold_reasons`.
PROVISIONAL: D's trigger is "reviewer PUBLISH while a mandatory
finding exists" (the reviewer answer contradicts a mandatory finding); a HOLD
with no mandatory findings does not trigger it. D is exploratory and always
flagged. `thinking_mode` records the reasoner session's setting; the reviewer
session is never in thinking mode. PROVISIONAL: C-shuf is exploratory and
consumes the score-grouped permuted queue produced by pilot.tools.ranked_queue
with the case order seed; the arm itself does not re-group the System 1 order.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from pilot.agent_loop import run_session
from pilot.arms import DRAFT_LINE, load_reviewer_common, prompt_text
from pilot.calllog import CallLog
from pilot.canonical import sha256_bytes
from pilot.models.base import SessionContext, system_prompt
from pilot.system1 import RankResult
from pilot.tools import Finding
from pilot.tools.guard_wrapper import guard_findings
from pilot.tools.lean_diff import lean_diff
from pilot.tools.ranked_queue import (
    load_evidence,
    random_queue,
    ranked_queue as order_queue,
    severity_queue,
)
from pilot.tools.run_check import run_check
from pilot.tools.specs import specs_for

REASONER_BODY = (
    "You are the second reasoning session. The reviewer answer is included in the first "
    "user message. Reconcile it with the mandatory findings and the frozen contract, then "
    "answer in the same three-line format. Your answer is final."
)


@dataclass(frozen=True)
class ArmSpec:
    name: str
    tools: tuple[str, ...]
    mandatory_checks: tuple[str, ...]
    lean_diff: bool
    guard_trace: bool
    system1: bool
    d_trigger: bool
    thinking_mode: bool

    def run(self, bundle, ranked_queue, client, runner, ctx: "RunContext") -> "Decision":
        return Arm(self).run(bundle, ranked_queue, client, runner, ctx)


@dataclass(frozen=True)
class Decision:
    label: str
    earliest_diagnostic_id: str | None
    cited_ids: tuple[str, ...]
    steps: int
    evidence_tokens: int
    binding: bool
    flagged: bool
    forced_hold_reasons: tuple[str, ...]
    # The session outcome of the reviewer (or the reasoner when D ran):
    # "answer", "answer_at_cap", "cap" or "format_failure" (pilot.agent_loop.LoopResult).
    # "answer_at_cap" sessions are binding (binding=True) and carry a parsed label.
    # The cross-arm marker of a capped session is `binding`, not session_outcome.
    session_outcome: str = "answer"
    # The reviewer's own session outcome, even when Arm D's reasoner decided.
    # Equals session_outcome for arms without a reasoner session.
    reviewer_session_outcome: str = "answer"
    raw_answer: str = ""
    opened_item_ids: tuple[str, ...] = ()
    system_body_sha256: str = ""
    system_prompt_sha256: str = ""


@dataclass(frozen=True)
class RunContext:
    session: SessionContext
    call_log: CallLog
    order_seed: int
    workdir: Path
    session_factory: Callable[[str], SessionContext] | None = None
    prompt_condition: str = "baseline"

    def __post_init__(self) -> None:
        object.__setattr__(self, "workdir", Path(self.workdir))


ARMS = {
    "A": ArmSpec("A", ("open_item", "run_query"), (), False, False, False, False, False),
    "B": ArmSpec(
        "B",
        ("open_item", "run_query"),
        ("coverage", "receipt", "identity"),
        False,
        False,
        False,
        False,
        False,
    ),
    "B+": ArmSpec(
        "B+",
        ("open_item", "run_query"),
        ("coverage", "receipt", "identity"),
        True,
        False,
        False,
        False,
        False,
    ),
    "C": ArmSpec(
        "C",
        ("open_item", "run_query"),
        ("coverage", "receipt", "identity"),
        False,
        False,
        True,
        False,
        False,
    ),
    "C-shuf": ArmSpec(
        "C-shuf",
        ("open_item", "run_query"),
        ("coverage", "receipt", "identity"),
        False,
        False,
        True,
        False,
        False,
    ),
    "D": ArmSpec(
        "D",
        ("open_item", "run_query"),
        ("coverage", "receipt", "identity"),
        False,
        False,
        False,
        True,
        True,
    ),
    "I": ArmSpec(
        "I",
        ("open_item", "run_query"),
        ("coverage", "receipt", "identity"),
        True,
        True,
        True,
        False,
        False,
    ),
}


def _d_triggers(result, findings: Sequence[Finding]) -> bool:
    has_mandatory = any(finding.kind == "mandatory" for finding in findings)
    return result.label == "PUBLISH" and has_mandatory


def _read_contract(bundle: Path) -> str:
    return (bundle / "contract.md").read_text(encoding="utf-8")


def _strip_draft_line(text: str) -> str:
    """Drop a leading DRAFT_LINE header so the system prompt carries it once."""
    first, _sep, rest = text.partition("\n")
    if first == DRAFT_LINE:
        return rest
    return text


def _queue_ids(bundle: Path, ranked_queue, spec: ArmSpec, order_seed: int) -> tuple[str, ...]:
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


@dataclass(frozen=True)
class Arm:
    spec: ArmSpec

    @property
    def name(self) -> str:
        return self.spec.name

    def run(self, bundle, ranked_queue, client, runner, ctx: RunContext) -> Decision:
        base = Path(bundle)
        findings: list[Finding] = []
        forced: list[str] = []

        for kind in self.spec.mandatory_checks:
            findings.extend(run_check(base, kind))
        if self.spec.lean_diff:
            differential = lean_diff(base, runner)
            findings.extend(differential.findings)
            if differential.mismatch:
                forced.append("lean differential identity or count mismatch")
            if differential.release_hold and differential.output is not None:
                forced.append(f"lean release line: {differential.output.release}")
        if self.spec.guard_trace:
            findings.extend(guard_findings(base, runner, ctx.workdir))

        evidence = {str(item["id"]): item for item in load_evidence(base)}
        queue_ids = _queue_ids(base, ranked_queue, self.spec, ctx.order_seed)
        queue = [evidence[item_id] for item_id in queue_ids if item_id in evidence]

        # Both files open with the DRAFT line; keep one header in the system prompt.
        arm_text = _strip_draft_line(prompt_text(self.spec.name))
        system_body = load_reviewer_common(ctx.prompt_condition) + "\n" + arm_text
        system_text = system_prompt(ctx.session.session_nonce, system_body)
        contract = _read_contract(base)
        tools = specs_for(self.spec.tools)

        reviewer = run_session(
            ctx.session,
            client,
            contract=contract,
            system_body=system_body,
            call_log=ctx.call_log,
            findings=tuple(findings),
            queue=queue,
            tools=tools,
            bundle=base,
            thinking_mode=False,
            role="reviewer",
        )

        label = reviewer.label
        earliest = reviewer.earliest_diagnostic_id
        cited = reviewer.cited_ids
        steps = reviewer.steps
        tokens = reviewer.evidence_tokens
        binding = reviewer.binding
        session_outcome = reviewer.outcome

        if self.spec.d_trigger and _d_triggers(reviewer, findings):
            if ctx.session_factory is None:
                raise ValueError("arm D needs a session factory for the reasoner")
            reasoner_session = ctx.session_factory("reasoner")
            reasoner = run_session(
                reasoner_session,
                client,
                contract=contract,
                system_body=system_body + "\n\n" + REASONER_BODY,
                call_log=ctx.call_log,
                findings=tuple(findings),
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
            tokens += reasoner.evidence_tokens
            binding = binding or reasoner.binding
            session_outcome = reasoner.outcome

        if forced:
            label = "HOLD"

        return Decision(
            label=label,
            earliest_diagnostic_id=earliest,
            cited_ids=tuple(cited),
            steps=steps,
            evidence_tokens=tokens,
            binding=binding,
            flagged=self.spec.name == "D",
            forced_hold_reasons=tuple(forced),
            session_outcome=session_outcome,
            reviewer_session_outcome=reviewer.outcome,
            raw_answer=reviewer.raw_answer,
            opened_item_ids=tuple(reviewer.opened_item_ids),
            system_body_sha256=sha256_bytes(system_body.encode("utf-8")),
            system_prompt_sha256=sha256_bytes(system_text.encode("utf-8")),
        )
