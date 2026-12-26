"""Lean retention differential (brief 4.3).

Parses the seven-line `lake exe retention <bundle>` output strictly, compares
the recorded identity set (not counts) and counts with result.json, and returns
mandatory findings. Russell's decision (card t1499s15885, 9:48 PM CT Dec 8,
2026): a release line other than "OK" is a mandatory finding and forces HOLD in
B+ and I, even when the retained identity set and counts match. `mismatch`
records only identity/count differences; `release_hold` records the non-OK
release line.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from pilot.tools import Finding

_LINE_RE = re.compile(
    r"^retained: ?(?P<retained>.*)$|"
    r"^retained_count: (?P<retained_count>\d+)$|"
    r"^cohort_count: (?P<cohort_count>\d+)$|"
    r"^null_return_rows: (?P<null_return_rows>\d+)$|"
    r"^null_activation_users: (?P<null_activation_users>\d+)$|"
    r"^quarantined_rows: (?P<quarantined_rows>\d+)$|"
    r"^release: (?P<release>.+)$"
)

KEYS = (
    "retained",
    "retained_count",
    "cohort_count",
    "null_return_rows",
    "null_activation_users",
    "quarantined_rows",
    "release",
)


class RetentionParseError(ValueError):
    pass


@dataclass(frozen=True)
class RetentionOutput:
    retained: tuple[int, ...]
    retained_count: int
    cohort_count: int
    null_return_rows: int
    null_activation_users: int
    quarantined_rows: int
    release: str


@dataclass(frozen=True)
class LeanDiffResult:
    findings: tuple[Finding, ...]
    mismatch: bool
    output: RetentionOutput | None
    release_hold: bool


def _retained(raw: str) -> tuple[int, ...]:
    if raw.strip() == "":
        return ()
    parts = raw.split(",")
    out = []
    for part in parts:
        if not part.isdigit():
            raise RetentionParseError(f"retained holds a non-integer field: {part!r}")
        out.append(int(part))
    return tuple(out)


def parse_retention(stdout: str) -> RetentionOutput:
    """Parse exactly seven lines, in order. Raises RetentionParseError."""
    if not isinstance(stdout, str):
        raise RetentionParseError("retention output must be text")
    lines = stdout.splitlines()
    if len(lines) != len(KEYS):
        raise RetentionParseError(f"retention output must hold exactly 7 lines, got {len(lines)}")
    values: dict[str, object] = {}
    for key, line in zip(KEYS, lines):
        match = _LINE_RE.match(line)
        if match is None:
            raise RetentionParseError(f"unparseable retention line: {line!r}")
        groups = match.groupdict()
        found = next((name for name, value in groups.items() if value is not None), None)
        if found != key:
            raise RetentionParseError(f"retention line {key} is out of order: {line!r}")
        raw = groups[key]
        values[key] = _retained(raw) if key == "retained" else raw
    return RetentionOutput(
        retained=values["retained"],
        retained_count=int(values["retained_count"]),
        cohort_count=int(values["cohort_count"]),
        null_return_rows=int(values["null_return_rows"]),
        null_activation_users=int(values["null_activation_users"]),
        quarantined_rows=int(values["quarantined_rows"]),
        release=str(values["release"]),
    )


def _read_result(base: Path) -> dict:
    try:
        data = json.loads((base / "result.json").read_bytes().decode("utf-8"))
    except (OSError, ValueError) as exc:
        raise RetentionParseError("result.json could not be read as JSON") from exc
    if not isinstance(data, dict):
        raise RetentionParseError("result.json does not hold a JSON object")
    return data


def lean_diff(bundle: str | Path, runner) -> LeanDiffResult:
    """Compare result.json with the retention output. Never raises on bad output."""
    base = Path(bundle)
    findings: list[Finding] = []
    mismatch = False
    item_ids = ("result.json",)
    # Unreadable Lean output fails closed with mismatch=True, matching
    # unreadable result.json; release_hold is set only on the complete comparison path below.

    stdout, exit_code = runner.retention(base)
    if exit_code != 0:
        findings.append(
            Finding(
                "mandatory",
                "lean_diff",
                f"retention output unreadable: exit code {exit_code}",
                item_ids,
            )
        )
        return LeanDiffResult(tuple(findings), True, None, False)
    try:
        output = parse_retention(stdout)
    except RetentionParseError as exc:
        findings.append(
            Finding("mandatory", "lean_diff", f"retention output unreadable: {exc}", item_ids)
        )
        return LeanDiffResult(tuple(findings), True, None, False)

    try:
        result = _read_result(base)
        retained = result["retained"]
        retained_count = result["retained_count"]
        cohort_count = result["cohort_count"]
        if isinstance(retained, bool) or not isinstance(retained, list):
            raise RetentionParseError("result.json retained is not a list")
        for value in retained:
            if isinstance(value, bool) or not isinstance(value, int):
                raise RetentionParseError("result.json retained element is not an integer")
        retained_ids = tuple(retained)
        if isinstance(retained_count, bool) or not isinstance(retained_count, int):
            raise RetentionParseError("result.json retained_count is not an integer")
        if isinstance(cohort_count, bool) or not isinstance(cohort_count, int):
            raise RetentionParseError("result.json cohort_count is not an integer")
    except (KeyError, TypeError, ValueError, RetentionParseError):
        findings.append(
            Finding("mandatory", "lean_diff", "result.json could not be read", item_ids)
        )
        return LeanDiffResult(tuple(findings), True, output, False)

    lean_set = set(output.retained)
    result_set = set(retained_ids)
    if len(retained_ids) != len(result_set):
        findings.append(
            Finding(
                "mandatory",
                "lean_diff",
                f"result.json retained holds duplicate ids ({len(retained_ids)} entries, {len(result_set)} distinct)",
                item_ids,
            )
        )
        mismatch = True
    if lean_set != result_set:
        symmetric = sorted(lean_set.symmetric_difference(result_set))
        findings.append(
            Finding(
                "mandatory",
                "lean_diff",
                f"retained identity set mismatch: symmetric difference {symmetric}",
                item_ids,
            )
        )
        mismatch = True

    distinct = len(result_set)
    if retained_count != distinct:
        findings.append(
            Finding(
                "mandatory",
                "lean_diff",
                f"result.json retained_count {retained_count} does not match {distinct} distinct retained ids",
                item_ids,
            )
        )
        mismatch = True
    if retained_count != output.retained_count:
        findings.append(
            Finding(
                "mandatory",
                "lean_diff",
                f"result.json retained_count {retained_count} does not match the retention count {output.retained_count}",
                item_ids,
            )
        )
        mismatch = True
    if len(output.retained) != output.retained_count:
        findings.append(
            Finding(
                "mandatory",
                "lean_diff",
                f"retention retained_count {output.retained_count} does not match its {len(output.retained)} retained ids",
                item_ids,
            )
        )
        mismatch = True
    if cohort_count != output.cohort_count:
        findings.append(
            Finding(
                "mandatory",
                "lean_diff",
                f"result.json cohort_count {cohort_count} does not match the retention cohort count {output.cohort_count}",
                item_ids,
            )
        )
        mismatch = True

    release_hold = output.release != "OK"
    if release_hold:
        findings.append(
            Finding(
                "mandatory",
                "lean_diff",
                f"lean release line: {output.release}",
                item_ids,
            )
        )
    return LeanDiffResult(tuple(findings), mismatch, output, release_hold)
