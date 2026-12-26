"""release_history.json: build per history_shape, and check it (brief 4.3).

History: {"events": [{"seq": int, "type": t, "candidate_sha256": str|null}, ...]}
with t in submit/issue/deliver/authorize/execute. candidate_sha256 is set for
submit and issue and null otherwise. The candidate in the bundle is always the
last submit's candidate ("last-submit reading", plan section b :121).

check_consistency is family-blind; check_family adds the per-family rules.
"""

from __future__ import annotations

from typing import Any

EVENT_TYPES = ("submit", "issue", "deliver", "authorize", "execute")
CARRIES_CANDIDATE = ("submit", "issue")


def make_events(steps: list[tuple[str, str | None]]) -> dict:
    """Build a history from (type, candidate_sha256) steps; seq counts from 1."""
    return {
        "events": [
            {"seq": i, "type": kind, "candidate_sha256": cand}
            for i, (kind, cand) in enumerate(steps, start=1)
        ]
    }


def build_history(shape: str, family: str | None, current: str, earlier: list[str]) -> dict:
    """History for a template. `current` is the bundle's candidate hash; `earlier`
    holds at least two other distinct candidate hashes. The approved candidate is
    the issue event's candidate. P2 approves an earlier, different candidate; P3
    has no execute; every other family approves `current` and executes it."""
    x, y = earlier[0], earlier[1]
    s = current
    stale = family == "P2"
    if shape == "single":
        if stale:
            raise ValueError("P2 needs at least 2 candidates")
        steps = [("submit", s), ("issue", s), ("deliver", None)]
    elif shape == "revised_2":
        if stale:
            steps = [("submit", x), ("issue", x), ("deliver", None), ("submit", s)]
        else:
            steps = [("submit", x), ("submit", s), ("issue", s), ("deliver", None)]
    elif shape == "revised_3":
        if stale:
            steps = [("submit", x), ("submit", y), ("issue", y), ("deliver", None), ("submit", s)]
        else:
            steps = [("submit", x), ("submit", y), ("submit", s), ("issue", s), ("deliver", None)]
    elif shape == "rollback":
        if stale:
            steps = [("submit", s), ("submit", x), ("issue", x), ("deliver", None), ("submit", s)]
        else:
            steps = [("submit", s), ("submit", x), ("submit", s), ("issue", s), ("deliver", None)]
    else:
        raise ValueError(f"unknown history shape {shape!r}")
    steps.append(("authorize", None))
    if family != "P3":
        steps.append(("execute", None))
    return make_events(steps)


def approved_candidate(history: dict) -> str:
    return next(e["candidate_sha256"] for e in history["events"] if e["type"] == "issue")


def _last_submit(events: list[dict]) -> dict | None:
    submits = [e for e in events if e.get("type") == "submit"]
    return submits[-1] if submits else None


def check_consistency(history: Any, approval: Any, receipt: Any) -> list[str]:
    """Family-blind consistency of history, approval.json and receipt.json (or None)."""
    errors: list[str] = []
    if not isinstance(history, dict) or set(history) != {"events"}:
        return ["history must be an object with exactly the key 'events'"]
    events = history["events"]
    if not isinstance(events, list) or not events:
        return ["events must be a non-empty list"]
    for i, e in enumerate(events, start=1):
        if not isinstance(e, dict) or set(e) != {"seq", "type", "candidate_sha256"}:
            return [f"event {i}: must have exactly keys seq, type, candidate_sha256"]
        if e["seq"] != i or isinstance(e["seq"], bool):
            errors.append(f"event {i}: seq is {e['seq']!r}, expected {i}")
        if e["type"] not in EVENT_TYPES:
            errors.append(f"event {i}: unknown type {e['type']!r}")
        elif e["type"] in CARRIES_CANDIDATE:
            if not isinstance(e["candidate_sha256"], str):
                errors.append(f"event {i}: {e['type']} must carry candidate_sha256")
        elif e["candidate_sha256"] is not None:
            errors.append(f"event {i}: {e['type']} must have candidate_sha256 null")
    if errors:
        return errors

    types = [e["type"] for e in events]
    if "submit" not in types:
        errors.append("no submit event")
    for kind in ("issue", "deliver", "authorize"):
        if types.count(kind) != 1:
            errors.append(f"expected exactly one {kind}, found {types.count(kind)}")
    if errors:
        return errors
    i_issue, i_deliver, i_auth = types.index("issue"), types.index("deliver"), types.index("authorize")
    if not i_issue < i_deliver < i_auth:
        errors.append("order must be issue, then deliver, then authorize")

    issue = events[i_issue]
    if not isinstance(approval, dict):
        errors.append("approval must be an object")
    elif issue["candidate_sha256"] != approval.get("approved_candidate_sha256"):
        errors.append("issue candidate differs from approval.approved_candidate_sha256")

    n_exec = types.count("execute")
    last_submit = _last_submit(events)
    if receipt is None:
        if n_exec:
            errors.append("execute event present but no receipt")
    else:
        if n_exec != 1:
            errors.append(f"receipt present but {n_exec} execute events")
        elif types[-1] != "execute":
            errors.append("execute must be the last event")
        if not isinstance(receipt, dict):
            errors.append("receipt must be an object")
        elif receipt.get("candidate_sha256") != last_submit["candidate_sha256"]:
            errors.append("receipt candidate differs from the last submit's candidate")
    return errors


def check_family(history: dict, approval: dict, receipt: Any, family: str | None) -> list[str]:
    """Per-family rules. clean, N1-N3, P1: approval names the last submit's candidate
    and a receipt exists. P2: approval names an earlier submitted, different
    candidate, and a receipt exists. P3: receipt absent and no execute."""
    errors: list[str] = []
    events = history["events"]
    last = _last_submit(events)
    approved = approval.get("approved_candidate_sha256")
    has_execute = any(e["type"] == "execute" for e in events)
    if family == "P3":
        if receipt is not None:
            errors.append("P3: receipt must be absent")
        if has_execute:
            errors.append("P3: no execute event allowed")
        return errors
    if receipt is None:
        errors.append(f"{family or 'clean'}: receipt required")
    if family == "P2":
        last_seq = last["seq"] if last else 0
        earlier = {
            e["candidate_sha256"]
            for e in events
            if e["type"] == "submit" and e["seq"] < last_seq
        }
        if last is not None and approved == last["candidate_sha256"]:
            errors.append("P2: approval names the latest candidate (not stale)")
        elif approved not in earlier:
            errors.append("P2: approval does not name an earlier submitted candidate")
    elif last is None or approved != last["candidate_sha256"]:
        errors.append(f"{family or 'clean'}: approval must name the last submit's candidate")
    return errors
