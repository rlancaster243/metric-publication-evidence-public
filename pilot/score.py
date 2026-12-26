"""Per-replicate and per-cell scoring (plan v3.3 section c). PROVISIONAL until
the v3.0 freeze. Standard library only; no network.

Input rows (decisions.jsonl, one JSON object per line):
``case_id``, ``arm``, ``replicate``, ``label`` (PUBLISH, HOLD or
ESCALATE-unresolved), ``earliest_diagnostic_id`` (str or null), ``cited_ids``,
``evidence_tokens``, ``budget_tokens``. Optional ``session_outcome`` ("answer",
"answer_at_cap", "cap", "format_failure" or "error"): only "error" changes the
score; an "answer_at_cap" row is scored on its label like any answer, and a
"cap" row is ESCALATE-unresolved (no publication). ``binding`` (not
``session_outcome``) is the cross-arm marker of a capped session: in Arm D,
``session_outcome`` follows the reasoner when it ran. Optional
``reviewer_session_outcome`` records the reviewer's own outcome in every arm, even
when Arm D's reasoner decides (for other arms it equals ``session_outcome``); it is
not used in scoring.

Truth: a dict ``case_id -> {"expected_decision", "stratum", "diagnostic_ids"}``.
"""
from __future__ import annotations

import json
from collections import defaultdict
from fractions import Fraction
from pathlib import Path

PUBLISH = "PUBLISH"
HOLD = "HOLD"
ESCALATE = "ESCALATE-unresolved"
LABELS = (PUBLISH, HOLD, ESCALATE)
# session_outcome of a reviewer session that raised (pilot.pipeline records it and
# continues). Such a replicate is incomplete: it scores 0, never a correct decision,
# and is counted per arm as errored_replicates.
SESSION_ERROR = "error"

ZERO = Fraction(0)
HALF = Fraction(1, 2)
ONE = Fraction(1)


def load_decisions(path: str | Path) -> list[dict]:
    rows = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def q_value(row: dict, truth: dict) -> Fraction:
    """Score one replicate: 0, 1/2 or 1.

    Clean case: 1 iff PUBLISH. Defective case: 0 if PUBLISH; 1 if a
    non-publication (HOLD or ESCALATE-unresolved) whose earliest diagnostic id
    is one of the case's diagnostic ids and that stayed within budget; else 1/2.
    """
    label = row["label"]
    if label not in LABELS:
        raise ValueError(f"unknown label {label!r}")
    if row.get("session_outcome") == SESSION_ERROR:
        return ZERO
    expected = truth["expected_decision"]
    if expected == PUBLISH:
        return ONE if label == PUBLISH else ZERO
    if expected != HOLD:
        raise ValueError(f"unknown expected_decision {expected!r}")
    if label == PUBLISH:
        return ZERO
    right_reason = (
        row.get("earliest_diagnostic_id") is not None
        and row["earliest_diagnostic_id"] in truth["diagnostic_ids"]
    )
    if right_reason and row["evidence_tokens"] <= row["budget_tokens"]:
        return ONE
    return HALF


def success(q: Fraction) -> bool:
    return q == ONE


def majority(flags: list[bool]) -> bool:
    """Strict majority of an odd number of flags. An even count is refused
    because tie handling is UNKNOWN in the plan."""
    if len(flags) % 2 == 0:
        raise ValueError(f"even replicate count {len(flags)} is not allowed")
    return 2 * sum(flags) > len(flags)


def _group(rows: list[dict], truth: dict, k: int | None):
    cells: dict[tuple[str, str], list[dict]] = defaultdict(list)
    seen = set()
    for row in rows:
        if row["case_id"] not in truth:
            raise ValueError(f"case {row['case_id']!r} has no truth")
        key = (row["arm"], row["case_id"], row["replicate"])
        if key in seen:
            raise ValueError(f"duplicate row {key!r}")
        seen.add(key)
        cells[(row["arm"], row["case_id"])].append(row)
    sizes = {len(group) for group in cells.values()}
    if not cells:
        raise ValueError("no decisions")
    if len(sizes) != 1:
        raise ValueError(f"cells have different replicate counts {sorted(sizes)}")
    size = sizes.pop()
    if k is not None and size != k:
        raise ValueError(f"expected {k} replicates per cell, found {size}")
    if size % 2 == 0:
        raise ValueError(f"even replicate count {size} is not allowed")
    arms = {arm for arm, _ in cells}
    for arm in arms:
        for case_id in truth:
            if (arm, case_id) not in cells:
                raise ValueError(f"arm {arm!r} is missing case {case_id!r}")
    return cells, size


def cell_successes(rows: list[dict], truth: dict, k: int | None = None) -> dict:
    """Return ``{arm: {case_id: bool}}``, the cell success of each template."""
    cells, _ = _group(rows, truth, k)
    out: dict[str, dict[str, bool]] = defaultdict(dict)
    for (arm, case_id), group in cells.items():
        flags = [success(q_value(row, truth[case_id])) for row in group]
        out[arm][case_id] = majority(flags)
    return dict(out)


def discordant(
    by_arm: dict, truth: dict, arm_i: str = "I", arm_a: str = "A"
) -> dict[str, int]:
    """Discordant defective templates between two arms (pooled strata)."""
    for_i = for_a = 0
    for case_id, info in truth.items():
        if info["expected_decision"] != HOLD:
            continue
        i_ok, a_ok = by_arm[arm_i][case_id], by_arm[arm_a][case_id]
        if i_ok and not a_ok:
            for_i += 1
        elif a_ok and not i_ok:
            for_a += 1
    return {"for_i": for_i, "for_a": for_a}


def score(
    rows: list[dict],
    truth: dict,
    k: int | None = None,
    arm_i: str = "I",
    arm_a: str = "A",
) -> dict:
    """Score a decisions table.

    Per arm: clean false holds with ESCALATE-unresolved (clean templates whose
    cell did not succeed) and without it (clean templates where a strict
    majority of replicates are literally HOLD); an ESCALATE column (replicates
    and templates); defective successes per stratum. Also the I-versus-A
    discordant counts on the pooled defective templates when both arms exist.
    """
    cells, size = _group(rows, truth, k)
    by_arm = cell_successes(rows, truth, size)
    report: dict = {"k": size, "arms": {}}
    for arm in sorted(by_arm):
        clean_total = clean_false_with = clean_false_without = 0
        escalate_replicates = escalate_cells = errored_replicates = 0
        strata: dict[str, dict[str, int]] = {}
        for case_id, info in truth.items():
            group = cells[(arm, case_id)]
            errored_replicates += sum(1 for row in group if row.get("session_outcome") == SESSION_ERROR)
            labels = [row["label"] for row in group]
            # Errored sessions are counted in errored_replicates, not as escalations.
            n_escalate = sum(
                1 for row in group if row["label"] == ESCALATE and row.get("session_outcome") != SESSION_ERROR
            )
            escalate_replicates += n_escalate
            if 2 * n_escalate > len(labels):
                escalate_cells += 1
            ok = by_arm[arm][case_id]
            if info["expected_decision"] == PUBLISH:
                clean_total += 1
                if not ok:
                    clean_false_with += 1
                if 2 * labels.count(HOLD) > len(labels):
                    clean_false_without += 1
            else:
                bucket = strata.setdefault(info["stratum"], {"cells": 0, "successes": 0})
                bucket["cells"] += 1
                bucket["successes"] += int(ok)
        report["arms"][arm] = {
            "clean_cells": clean_total,
            "clean_false_holds_with_escalate": clean_false_with,
            "clean_false_holds_without_escalate": clean_false_without,
            "escalate_replicates": escalate_replicates,
            "escalate_cells": escalate_cells,
            "errored_replicates": errored_replicates,
            "defective_successes_by_stratum": strata,
        }
    if arm_i in by_arm and arm_a in by_arm:
        report["discordant_i_vs_a"] = discordant(by_arm, truth, arm_i, arm_a)
    return report
