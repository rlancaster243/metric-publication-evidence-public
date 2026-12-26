"""Run 13 explicit PASS and FAIL pre-run check receipts (AMD-2026-12-22).

Wraps the frozen deterministic checks (`run_check`, `lean_diff`, `guard_findings`) without
modifying them, adding an explicit `[PASS]` receipt whenever a check produces zero failure
findings. Every receipt text stays strictly free of deny-listed words.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from pilot.tools import Finding
from pilot.tools.guard_wrapper import guard_findings
from pilot.tools.lean_diff import LeanDiffResult, lean_diff
from pilot.tools.run_check import CHECK_KINDS, run_check

RECEIPT_STATUSES = ("PASS", "FAIL")

_PASS_RECEIPTS: dict[str, tuple[str, tuple[str, ...]]] = {
    "coverage": (
        "verified high_water_mark_us.txt matches coverage_manifest.json and covers every cohort user window",
        ("coverage_manifest.json", "high_water_mark_us.txt"),
    ),
    "receipt": (
        "verified receipt.json is present with outcome 'executed' and matches current candidate and snapshot",
        ("receipt.json", "release_history.json", "coverage_manifest.json"),
    ),
    "identity": (
        "verified approval.json, candidate.sha256, and candidate.sql hash match the current submitted candidate",
        ("approval.json", "release_history.json", "candidate.sha256", "candidate.sql"),
    ),
    "lean_diff": (
        "verified compiled retention program matches result.json identity set, retained_count, cohort_count, and release OK",
        ("result.json",),
    ),
    "guard_trace": (
        "verified release guard replay accepted release_history.json with matching executed version",
        ("release_history.json",),
    ),
}


@dataclass(frozen=True)
class CheckReceipt:
    """One explicit PASS or FAIL receipt emitted by a pre-run deterministic check."""

    source: str
    status: str  # "PASS" or "FAIL"
    text: str
    item_ids: tuple[str, ...] = ()
    kind: str = "mandatory"

    def __post_init__(self) -> None:
        if self.status not in RECEIPT_STATUSES:
            raise ValueError(f"unknown check receipt status: {self.status!r}")
        if not isinstance(self.source, str) or not self.source:
            raise ValueError("receipt source must be a non-empty string")
        object.__setattr__(self, "item_ids", tuple(self.item_ids))

    def to_dict(self) -> dict:
        return {
            "source": self.source,
            "status": self.status,
            "kind": self.kind,
            "text": self.text,
            "item_ids": list(self.item_ids),
        }


def _from_findings(source: str, findings: Sequence[Finding]) -> tuple[CheckReceipt, ...]:
    if not findings:
        pass_text, pass_items = _PASS_RECEIPTS[source]
        return (CheckReceipt(source=source, status="PASS", text=pass_text, item_ids=pass_items),)
    return tuple(
        CheckReceipt(
            source=f.source,
            status="FAIL",
            text=f.text,
            item_ids=tuple(f.item_ids),
            kind=f.kind,
        )
        for f in findings
    )


def run_check_receipts(bundle: str | Path, kinds: Sequence[str] = CHECK_KINDS) -> tuple[CheckReceipt, ...]:
    """Run each requested release check and emit explicit PASS or FAIL receipts."""
    receipts: list[CheckReceipt] = []
    for kind in kinds:
        findings = run_check(bundle, kind)
        receipts.extend(_from_findings(kind, findings))
    return tuple(receipts)


def run_lean_diff_receipts(bundle: str | Path, runner) -> tuple[tuple[CheckReceipt, ...], list[str], LeanDiffResult]:
    """Run the Lean retention differential and return (receipts, forced_hold_reasons, raw_result)."""
    differential = lean_diff(bundle, runner)
    forced: list[str] = []
    if differential.mismatch:
        forced.append("lean differential identity or count mismatch")
    if differential.release_hold and differential.output is not None:
        forced.append(f"lean release line: {differential.output.release}")
    return _from_findings("lean_diff", differential.findings), forced, differential


def run_guard_receipts(bundle: str | Path, runner, workdir: str | Path) -> tuple[CheckReceipt, ...]:
    """Run the release-guard replay and emit explicit PASS or FAIL receipts."""
    findings = guard_findings(bundle, runner, workdir)
    return _from_findings("guard_trace", findings)


def format_check_receipts(receipts: Sequence[CheckReceipt], *, arm_runs_checks: bool) -> str:
    """Format pre-run check receipts for the first user message."""
    if not arm_runs_checks:
        return (
            "Pre-run automated check receipts: none "
            "(this arm runs no pre-run checks; inspect core bundle files directly)."
        )
    if not receipts:
        return "Pre-run automated check receipts: none"
    lines = ["Pre-run automated check receipts:"]
    for receipt in receipts:
        items = ",".join(receipt.item_ids) if receipt.item_ids else "none"
        lines.append(f"- [{receipt.status}] {receipt.source}: {receipt.text} (items: {items})")
    return "\n".join(lines)


def has_fail_receipt(receipts: Sequence[CheckReceipt]) -> bool:
    return any(r.status == "FAIL" for r in receipts)


def all_receipts_pass(receipts: Sequence[CheckReceipt]) -> bool:
    return bool(receipts) and all(r.status == "PASS" for r in receipts)
