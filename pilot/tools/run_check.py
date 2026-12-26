"""Pre-run release checks: coverage, receipt, identity (brief 4.3).

Every failure is a mandatory Finding whose item_ids name the bundle files
involved. Check texts stay free of the deny-listed words in brief 4.7.

PROVISIONAL: W is 7 days in microseconds (604,800,000,000); the cohort anchor is
each user's earliest non-null activation (C1.1).
"""

from __future__ import annotations

import json
from pathlib import Path

from pilot import sqlrun
from pilot.canonical import sha256_file
from pilot.tools import Finding

W_US = 604_800_000_000  # 7 x 86,400 x 10^6
CHECK_KINDS = ("coverage", "receipt", "identity")


class CheckError(ValueError):
    pass


def _read_json(base: Path, name: str) -> dict:
    try:
        data = json.loads((base / name).read_bytes().decode("utf-8"))
    except (OSError, ValueError) as exc:
        raise CheckError(f"{name} could not be read as JSON") from exc
    if not isinstance(data, dict):
        raise CheckError(f"{name} does not hold a JSON object")
    return data


def _history_events(base: Path) -> list:
    history = _read_json(base, "release_history.json")
    events = history.get("events")
    if not isinstance(events, list):
        raise CheckError("release_history.json has no events list")
    return events


def _last_submit(events: list) -> str:
    candidate = None
    for event in events:
        if isinstance(event, dict) and event.get("type") == "submit":
            candidate = event.get("candidate_sha256")
    if not isinstance(candidate, str) or not candidate:
        raise CheckError("release_history.json holds no submit event with a candidate")
    return candidate


def _coverage(base: Path) -> tuple[Finding, ...]:
    item_ids = ("coverage_manifest.json", "high_water_mark_us.txt")
    try:
        manifest = _read_json(base, "coverage_manifest.json")
    except CheckError as exc:
        return (Finding("mandatory", "coverage", str(exc), item_ids),)
    manifest_hwm = manifest.get("high_water_mark_us")
    if isinstance(manifest_hwm, bool) or not isinstance(manifest_hwm, int):
        return (
            Finding(
                "mandatory",
                "coverage",
                "coverage_manifest.json has no integer high_water_mark_us",
                item_ids,
            ),
        )
    try:
        file_hwm = int((base / "high_water_mark_us.txt").read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return (
            Finding(
                "mandatory",
                "coverage",
                "high_water_mark_us.txt could not be read as an integer",
                item_ids,
            ),
        )

    findings: list[Finding] = []
    if file_hwm != manifest_hwm:
        findings.append(
            Finding(
                "mandatory",
                "coverage",
                f"high_water_mark_us.txt holds {file_hwm} but coverage_manifest.json holds {manifest_hwm}",
                item_ids,
            )
        )

    try:
        conn = sqlrun.load(base)
    except (OSError, sqlrun.SqlRunError) as exc:
        findings.append(
            Finding("mandatory", "coverage", f"cohort tables could not be read: {exc}", item_ids)
        )
        return tuple(findings)
    try:
        users = {row[0] for row in conn.execute("SELECT user_id FROM users")}
        earliest: dict[int, int] = {}
        for user_id, activation_us in conn.execute(
            "SELECT user_id, activation_us FROM activations WHERE activation_us IS NOT NULL"
        ):
            if user_id not in users:
                continue
            if user_id not in earliest or activation_us < earliest[user_id]:
                earliest[user_id] = activation_us
    finally:
        conn.close()

    for user_id in sorted(earliest):
        window_end = earliest[user_id] + W_US
        if file_hwm < window_end:
            findings.append(
                Finding(
                    "mandatory",
                    "coverage",
                    f"coverage is short for user {user_id}: window end {window_end} is after high-water mark {file_hwm}",
                    item_ids,
                )
            )
    return tuple(findings)


def _receipt(base: Path) -> tuple[Finding, ...]:
    receipt_path = base / "receipt.json"
    if not receipt_path.is_file():
        return (
            Finding(
                "mandatory",
                "receipt",
                "receipt.json is not present for this release",
                ("release_history.json",),
            ),
        )
    item_ids = ("receipt.json",)
    try:
        receipt = _read_json(base, "receipt.json")
    except CheckError as exc:
        return (Finding("mandatory", "receipt", str(exc), item_ids),)
    try:
        current = _last_submit(_history_events(base))
    except CheckError as exc:
        return (Finding("mandatory", "receipt", str(exc), ("release_history.json",)),)

    findings: list[Finding] = []
    if receipt.get("candidate_sha256") != current:
        findings.append(
            Finding(
                "mandatory",
                "receipt",
                f"receipt names candidate {receipt.get('candidate_sha256')!r} but the current candidate is {current}",
                item_ids,
            )
        )
    if receipt.get("outcome") != "executed":
        findings.append(
            Finding("mandatory", "receipt", "receipt outcome is not 'executed'", item_ids)
        )
    try:
        manifest = _read_json(base, "coverage_manifest.json")
    except CheckError as exc:
        findings.append(Finding("mandatory", "receipt", str(exc), item_ids))
        return tuple(findings)
    receipt_snap = receipt.get("snapshot_id")
    manifest_snap = manifest.get("snapshot_id")
    if (
        not isinstance(receipt_snap, str)
        or not receipt_snap
        or not isinstance(manifest_snap, str)
        or not manifest_snap
    ):
        findings.append(
            Finding(
                "mandatory",
                "receipt",
                "receipt.json and coverage_manifest.json must both carry a non-empty string snapshot_id",
                item_ids,
            )
        )
    elif receipt_snap != manifest_snap:
        findings.append(
            Finding(
                "mandatory",
                "receipt",
                f"receipt snapshot {receipt_snap!r} does not match coverage manifest snapshot {manifest_snap!r}",
                item_ids,
            )
        )
    return tuple(findings)


def _identity(base: Path) -> tuple[Finding, ...]:
    item_ids = ("approval.json", "release_history.json")
    try:
        approval = _read_json(base, "approval.json")
    except CheckError as exc:
        return (Finding("mandatory", "identity", str(exc), item_ids),)
    try:
        current = _last_submit(_history_events(base))
    except CheckError as exc:
        return (Finding("mandatory", "identity", str(exc), item_ids),)

    findings: list[Finding] = []
    approved = approval.get("approved_candidate_sha256")
    if approved != current:
        findings.append(
            Finding(
                "mandatory",
                "identity",
                f"approval names candidate {approved!r} but the current candidate is {current}",
                item_ids,
            )
        )
    try:
        recorded = (base / "candidate.sha256").read_text(encoding="utf-8").strip()
    except OSError:
        recorded = None
    if recorded != current:
        findings.append(
            Finding(
                "mandatory",
                "identity",
                f"candidate.sha256 holds {recorded!r} but the current candidate is {current}",
                item_ids,
            )
        )
    candidate_ids = ("candidate.sql", "candidate.sha256")
    try:
        actual = sha256_file(base / "candidate.sql")
    except OSError:
        findings.append(
            Finding(
                "mandatory",
                "identity",
                "candidate.sql could not be read",
                candidate_ids,
            )
        )
    else:
        if recorded is not None and actual != recorded:
            findings.append(
                Finding(
                    "mandatory",
                    "identity",
                    f"candidate.sql sha256 {actual} does not match candidate.sha256 {recorded!r}",
                    candidate_ids,
                )
            )
    return tuple(findings)


def run_check(bundle: str | Path, kind: str) -> tuple[Finding, ...]:
    """Run one release check; returns () on success, mandatory findings otherwise."""
    if kind not in CHECK_KINDS:
        raise ValueError(f"unknown check kind: {kind!r}")
    base = Path(bundle)
    if kind == "coverage":
        return _coverage(base)
    if kind == "receipt":
        return _receipt(base)
    return _identity(base)
