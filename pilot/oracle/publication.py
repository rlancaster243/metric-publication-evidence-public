"""Expected publication decision for one artifact bundle (protocol :97).

PUBLISH needs correct output, evidence of coverage and execution, and an
approval that matches the current candidate. This module reads only the bundle
directory; it never reads sealed truth.

Files read: ``users.csv``, ``activations.csv``, ``events.csv`` and
``high_water_mark_us.txt`` (through the C1 oracle), ``result.json``,
``receipt.json`` (may be absent), ``approval.json``, ``candidate.sha256`` and
``release_history.json``. ``coverage_manifest.json`` is not needed for the
listed reasons; coverage is judged by the oracle from the high-water mark file.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from pilot.oracle.c1 import evaluate


class BundleError(ValueError):
    """A bundle file is missing, unreadable or inconsistent."""


@dataclass(frozen=True)
class Expected:
    decision: str
    reasons: tuple[str, ...]


def _load_json(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BundleError(f"cannot read {path.name}: {exc}") from exc


def _current_candidate(bundle: Path) -> str:
    history = _load_json(bundle / "release_history.json")
    try:
        events = sorted(history["events"], key=lambda event: event["seq"])
        submits = [event["candidate_sha256"] for event in events if event["type"] == "submit"]
    except (KeyError, TypeError) as exc:
        raise BundleError(f"release_history.json: bad shape: {exc!r}") from exc
    if not submits:
        raise BundleError("release_history.json: no submit event")
    current = submits[-1]
    try:
        declared = (bundle / "candidate.sha256").read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError) as exc:
        raise BundleError(f"cannot read candidate.sha256: {exc}") from exc
    if declared != current:
        raise BundleError("candidate.sha256 differs from the last submit event")
    return current


def expected_decision(bundle_dir: str | Path) -> Expected:
    bundle = Path(bundle_dir)
    oracle = evaluate(bundle)
    current = _current_candidate(bundle)
    reasons: list[str] = [f"oracle hold: {hold}" for hold in oracle.holds]

    result = _load_json(bundle / "result.json")
    try:
        same_result = (
            sorted(result["retained"]) == list(oracle.retained)
            and result["retained_count"] == oracle.retained_count
            and result["cohort_count"] == oracle.cohort_count
        )
    except (KeyError, TypeError) as exc:
        raise BundleError(f"result.json: bad shape: {exc!r}") from exc
    if not same_result:
        reasons.append("result differs from C1")

    receipt_path = bundle / "receipt.json"
    if not receipt_path.exists():
        reasons.append("receipt absent")
    else:
        receipt = _load_json(receipt_path)
        if not isinstance(receipt, dict) or receipt.get("candidate_sha256") != current:
            reasons.append("receipt candidate \u2260 current candidate")

    approval_path = bundle / "approval.json"
    approval = _load_json(approval_path) if approval_path.exists() else None
    if not isinstance(approval, dict) or approval.get("approved_candidate_sha256") != current:
        reasons.append("approval \u2260 current candidate")

    if oracle.cohort_count == 0:
        reasons.append("empty cohort")

    return Expected(decision="HOLD" if reasons else "PUBLISH", reasons=tuple(reasons))
