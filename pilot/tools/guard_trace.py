"""Release-history -> guard-step mapping M-prime (brief 4.2, plan b).

The latest submitted candidate is `v2`; every other submitted candidate is
`v1`; an issue is labelled by the candidate it names, even when that candidate
is submitted later in the history (H-T4). `version_fold` is true iff three or
more distinct candidates occur in submit and issue events. An absent receipt
drops every `execute` step.

PROVISIONAL: `dropped_execute` is the number of execute events removed.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

EVENT_TYPES = ("submit", "issue", "deliver", "authorize", "execute")
CANDIDATE_EVENTS = ("submit", "issue")


class HistoryError(ValueError):
    pass


@dataclass(frozen=True)
class GuardTrace:
    lines: tuple[str, ...]
    version_fold: bool
    labels: dict[str, str]
    dropped_execute: int = 0


def map_history(history: dict, receipt_present: bool) -> GuardTrace:
    """Translate a release history to guard steps under M-prime."""
    if not isinstance(history, dict):
        raise HistoryError("history must be a JSON object")
    events = history.get("events")
    if not isinstance(events, list):
        raise HistoryError("history needs an events list")

    submitted: list[str] = []
    named: list[str] = []
    for event in events:
        if not isinstance(event, dict):
            raise HistoryError("every history event must be an object")
        event_type = event.get("type")
        if event_type not in EVENT_TYPES:
            raise HistoryError(f"unknown history event type: {event_type!r}")
        if event_type in CANDIDATE_EVENTS:
            candidate = event.get("candidate_sha256")
            if not isinstance(candidate, str) or not candidate:
                raise HistoryError(f"{event_type} event has no candidate_sha256")
            named.append(candidate)
            if event_type == "submit":
                submitted.append(candidate)

    if not submitted:
        raise HistoryError("history holds no submit event")

    latest = submitted[-1]
    labels: dict[str, str] = {}
    for candidate in submitted:
        labels[candidate] = "v2" if candidate == latest else "v1"

    for event in events:
        if event["type"] == "issue" and event["candidate_sha256"] not in labels:
            # Only the last submit is v2; any other candidate the issue names is v1.
            labels[event["candidate_sha256"]] = "v1"

    lines: list[str] = []
    dropped = 0
    for event in events:
        event_type = event["type"]
        if event_type in CANDIDATE_EVENTS:
            lines.append(f"{event_type}:{labels[event['candidate_sha256']]}")
        elif event_type == "execute" and not receipt_present:
            dropped += 1
        else:
            lines.append(event_type)

    return GuardTrace(
        lines=tuple(lines),
        version_fold=len(set(named)) >= 3,
        labels=dict(labels),
        dropped_execute=dropped,
    )


def render(trace: GuardTrace) -> str:
    """One step per line, LF line endings, trailing LF."""
    if not trace.lines:
        return ""
    return "\n".join(trace.lines) + "\n"


def trace_from_bundle(bundle_dir: str | Path) -> GuardTrace:
    """Read release_history.json and receipt presence from a bundle directory."""
    base = Path(bundle_dir)
    try:
        history = json.loads((base / "release_history.json").read_bytes().decode("utf-8"))
    except (OSError, ValueError) as exc:
        raise HistoryError("release_history.json could not be read as JSON") from exc
    receipt_present = (base / "receipt.json").is_file()
    return map_history(history, receipt_present)


def write_trace(trace: GuardTrace, path: str | Path) -> Path:
    target = Path(path)
    target.write_text(render(trace), encoding="utf-8")
    return target
