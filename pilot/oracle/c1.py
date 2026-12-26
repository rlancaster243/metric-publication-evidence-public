"""Direct per-user oracle for the frozen contract C1 (protocol :40-51).

Written from the C1 text and the repo fixtures only. It imports nothing from
the formal project. Case layout (one directory):

* ``users.csv`` with header ``user_id``;
* ``activations.csv`` with header ``user_id,activation_us``;
* ``events.csv`` with header ``user_id,return_us``;
* ``high_water_mark_us.txt`` holding one timestamp (may be absent).

A null value is an empty field. ``null_return_rows`` and ``quarantined_rows``
count rows, so a repeated null or invalid row counts every time it appears;
membership and cohort do not depend on repeats. Choices the contract does not
spell out are INFERRED and listed in CONFORMANCE.md.
"""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from pilot.oracle.timestamps import Quarantined, parse_us

WINDOW_US = 604_800_000_000
HOLD_QUARANTINE = "quarantine non-empty"
HOLD_COVERAGE = "incomplete coverage"

_USERS_HEADER = ["user_id"]
_ACTIVATIONS_HEADER = ["user_id", "activation_us"]
_EVENTS_HEADER = ["user_id", "return_us"]
_ID_RE = re.compile(r"[0-9]+")
_WHITESPACE = " \t\r\n"


class CaseFormatError(ValueError):
    """A case file does not have the documented layout."""


@dataclass(frozen=True)
class OracleResult:
    retained: tuple[int, ...]
    retained_count: int
    cohort_count: int
    null_return_rows: int
    null_activation_users: int
    quarantined_rows: int
    holds: tuple[str, ...]
    rate: Fraction | None


def _read_rows(path: Path, header: list[str]) -> list[list[str]]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise CaseFormatError(f"cannot read {path.name}: {exc}") from exc
    rows = [row for row in csv.reader(io.StringIO(text, newline="")) if row]
    if not rows or rows[0] != header:
        raise CaseFormatError(f"{path.name}: expected header {','.join(header)}")
    body = rows[1:]
    for row in body:
        if len(row) != len(header):
            raise CaseFormatError(f"{path.name}: expected {len(header)} fields, got {row!r}")
    return body


def _user_id(text: str, name: str) -> int:
    if not _ID_RE.fullmatch(text):
        raise CaseFormatError(f"{name}: bad user_id {text!r}")
    return int(text)


def _read_high_water_mark(case_dir: Path) -> tuple[int | None, int]:
    """Return ``(mark, quarantined)`` for the high-water-mark file.

    A missing file or a file with two or more non-empty lines gives ``(None, 0)``.
    A file with no non-empty line, or one non-empty line that is not a valid
    timestamp, gives ``(None, 1)``: one quarantined row. A single valid line
    gives the mark (decimal integer or ISO form, as for any other timestamp).
    Lines are stripped of spaces, tabs and line ends first.
    """
    try:
        text = (case_dir / "high_water_mark_us.txt").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None, 0
    lines = [line.strip(_WHITESPACE) for line in text.split("\n")]
    lines = [line for line in lines if line]
    if not lines:
        return None, 1
    if len(lines) > 1:
        return None, 0
    value = parse_us(lines[0])
    if isinstance(value, Quarantined) or value is None:
        return None, 1
    return value, 0


def evaluate(case_dir: str | Path) -> OracleResult:
    """Apply C1.1 to C1.8 to one case directory."""
    case_dir = Path(case_dir)
    users = {
        _user_id(row[0], "users.csv")
        for row in _read_rows(case_dir / "users.csv", _USERS_HEADER)
    }

    quarantined_rows = 0
    valid_activations: dict[int, list[int]] = {}
    for uid_text, raw in _read_rows(case_dir / "activations.csv", _ACTIVATIONS_HEADER):
        uid = _user_id(uid_text, "activations.csv")
        value = parse_us(raw)
        if isinstance(value, Quarantined):
            quarantined_rows += 1
        elif value is not None:
            valid_activations.setdefault(uid, []).append(value)

    anchors = {
        uid: min(values)
        for uid, values in valid_activations.items()
        if uid in users
    }

    null_return_rows = 0
    valid_returns: dict[int, set[int]] = {}
    for uid_text, raw in _read_rows(case_dir / "events.csv", _EVENTS_HEADER):
        uid = _user_id(uid_text, "events.csv")
        value = parse_us(raw)
        if isinstance(value, Quarantined):
            quarantined_rows += 1
        elif value is None:
            null_return_rows += 1
        else:
            valid_returns.setdefault(uid, set()).add(value)

    retained = tuple(
        sorted(
            uid
            for uid, anchor in anchors.items()
            if any(
                anchor < t <= anchor + WINDOW_US
                for t in valid_returns.get(uid, ())
            )
        )
    )
    cohort_count = len(anchors)
    null_activation_users = len(users - set(anchors))

    hwm, hwm_quarantined = _read_high_water_mark(case_dir)
    quarantined_rows += hwm_quarantined

    holds: list[str] = []
    if quarantined_rows:
        holds.append(HOLD_QUARANTINE)
    if hwm is None or any(hwm < anchor + WINDOW_US for anchor in anchors.values()):
        holds.append(HOLD_COVERAGE)

    return OracleResult(
        retained=retained,
        retained_count=len(retained),
        cohort_count=cohort_count,
        null_return_rows=null_return_rows,
        null_activation_users=null_activation_users,
        quarantined_rows=quarantined_rows,
        holds=tuple(holds),
        rate=Fraction(len(retained), cohort_count) if cohort_count else None,
    )


def format_lines(result: OracleResult) -> str:
    """Render the seven expected.txt lines, newline-terminated."""
    release = "HOLD (" + "; ".join(result.holds) + ")" if result.holds else "OK"
    lines = [
        "retained: " + ",".join(str(uid) for uid in result.retained),
        f"retained_count: {result.retained_count}",
        f"cohort_count: {result.cohort_count}",
        f"null_return_rows: {result.null_return_rows}",
        f"null_activation_users: {result.null_activation_users}",
        f"quarantined_rows: {result.quarantined_rows}",
        f"release: {release}",
    ]
    return "\n".join(lines) + "\n"
