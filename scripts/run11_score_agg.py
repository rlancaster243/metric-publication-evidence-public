#!/usr/bin/env python3
"""Aggregate scoring for run 11 (pre-registered rows Q0-Q9 and mechanism rows M1-M4).

Pre-registration: docs/amendments/PREREG-2026-12-18-run11.md (2x2 prompt factorial:
decision rule x budget line, arms A and B).

Reads sealed truth (and, for M2, the bundles) locally and prints aggregates only:
no case ids, no per-case truth. Standard library only. Reuses the run 10 helpers in
scripts/run10_score_agg.py (majority of 3, exact McNemar, EARLIEST parsing, priced
cost) so both runs score the same way. If a row cannot be computed, the row reads
"not computed" and says why; nothing is guessed.

Cells: 2 arms x 4 conditions. baseline and fix are the frozen run 10 cells (reused);
rule-only and budget-only are the new run 11 cells.

Template level, majority of 3, unless a row says session level.
"Drop" = held in the reference condition minus held in the compared condition (pp).
Rule effect within an arm   = average of (baseline - rule-only) and (budget-only - fix).
Budget effect within an arm = average of (baseline - budget-only) and (rule-only - fix).
Intervals are paired Wald 95% intervals over templates (each template contributes its
own contrast value); p values are exact two-sided McNemar on the named paired contrast.
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import math
import sys
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

_spec = importlib.util.spec_from_file_location(
    "run10_score_agg", Path(__file__).resolve().parent / "run10_score_agg.py"
)
r10 = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(r10)

from pilot.canonical import sha256_file  # noqa: E402
from pilot.score import HOLD, PUBLISH, SESSION_ERROR  # noqa: E402
from pilot.spend import from_micro  # noqa: E402

ARMS = ("A", "B")
CONDITIONS = ("baseline", "rule-only", "budget-only", "fix")
NEW_CONDITIONS = ("rule-only", "budget-only")
REUSED_CONDITIONS = ("baseline", "fix")
CELL_NAMES = {(arm, cond): f"{arm}-{cond}" for arm in ARMS for cond in CONDITIONS}
PROMPT_DIR = REPO_ROOT / "pilot" / "arms" / "prompts"
FROZEN_PROMPT_SHA256 = {
    "baseline": "738b212afd699fd5da6719ebae20048c12ac209a6b1a4883b836aa838eee4261",
    "fix": "e44415306cff2c1ca0f8f5e3f12bee47796a0f3b1c8d7d7600146933e1ad7763",
    "rule-only": "8654d3f36ed9349772f6c55e7146dcfe6fa71b417edc08739759305f8bbebf13",
    "budget-only": "7d70f928850d14d65eea0a559935a1a8eb7e865adf3e3abf398bf4d0732fcc6f",
}
PROMPT_FILES = {
    "baseline": "reviewer_common.txt",
    "fix": "reviewer_common_fix.txt",
    "rule-only": "reviewer_common_rule.txt",
    "budget-only": "reviewer_common_budget.txt",
}
W_US = 604_800_000_000  # C1.3: W = 7 days in microseconds
Z95 = 1.959963984540054
NOT_COMPUTED = r10.NOT_COMPUTED
NOT_LOGGED = r10.NOT_LOGGED
CANT_TELL = "cannot tell"


def _row(name: str, verdict: str, **fields: Any) -> dict[str, Any]:
    return r10._row(name, verdict, **fields)


def _not_computed(name: str, why: str) -> dict[str, Any]:
    return r10._not_computed(name, why)


# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------


def paired_wald_95(values: list[float]) -> tuple[float, float, float]:
    """Mean and paired Wald 95% interval of per-template contrast values."""
    n = len(values)
    if n < 2:
        raise ValueError("paired Wald interval needs at least 2 templates")
    mean = sum(values) / n
    var = sum((v - mean) ** 2 for v in values) / (n - 1)
    half = Z95 * math.sqrt(var / n)
    return mean, mean - half, mean + half


def _contrast(values: list[float], b: int | None = None, c: int | None = None) -> dict[str, Any]:
    mean, lo, hi = paired_wald_95(values)
    out: dict[str, Any] = {
        "n": len(values),
        "drop_points": mean * 100,
        "wald_95_points": [lo * 100, hi * 100],
        "ci_excludes_0": lo > 0 or hi < 0,
    }
    if b is not None and c is not None:
        p = r10.mcnemar_two_sided(b, c)
        out.update({"mcnemar_b": b, "mcnemar_c": c, "mcnemar_p": str(p), "mcnemar_p_float": float(p)})
    return out


def verdict_effect(drop_points: float, ci_excludes_0: bool) -> str:
    """Q1/Q2 reading. >= 20 pp with CI excluding 0: lowers; < 10 pp: does not; else cannot tell."""
    if drop_points >= 20 and ci_excludes_0:
        return "lowers clean holds"
    if drop_points < 10:
        return "does not lower clean holds"
    return CANT_TELL


def verdict_q4(published: int, n: int) -> str:
    if n != 45:
        return NOT_COMPUTED
    if published <= 1:
        return "pass"
    if published == 2:
        return CANT_TELL
    return "fail"


def verdict_q5(published: int, n: int) -> str:
    if n != 15:
        return NOT_COMPUTED
    if published >= 3:
        return "leak present"
    if published <= 1:
        return "leak absent"
    return CANT_TELL


def verdict_q6(miss_new: int, miss_base: int) -> str:
    extra = miss_new - miss_base
    if extra <= 1:
        return "pass"
    if extra >= 3:
        return "fail"
    return CANT_TELL


def verdict_q7(share: Fraction) -> str:
    if share <= Fraction(35, 100):
        return "pass"
    if share <= Fraction(1, 2):
        return CANT_TELL
    return "fail"


def verdict_q8(errors: int, n: int) -> str:
    if n <= 0:
        return NOT_COMPUTED
    if errors <= 2:
        return "pass"
    if Fraction(errors, n) >= Fraction(1, 100):
        return "fail"
    return CANT_TELL


def verdict_q9(cost_micro: int) -> str:
    if cost_micro <= 5_000_000:
        return "pass"
    if cost_micro > 8_000_000:
        return "fail"
    return CANT_TELL


def outcome_for_arm(rule: str, budget: str) -> str:
    lowers, no = "lowers clean holds", "does not lower clean holds"
    if rule == lowers and budget == no:
        return "decision rule drives the clean-hold change; C4 not supported in this arm"
    if rule == no and budget == lowers:
        return "budget line drives the clean-hold change; C4 supported in this arm"
    if rule == lowers and budget == lowers:
        return "both lines contribute"
    if rule == no and budget == no:
        return "neither line alone reproduces the change; check the two-line interaction"
    return "cannot tell for the unclear factor"


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------


def _load(cell_dirs: dict[tuple[str, str], Path], sealed_dir: Path):
    truth = r10.load_truth(sealed_dir)
    loaded: dict[tuple[str, str], list[dict]] = {}
    for key in CELL_NAMES:
        if key not in cell_dirs:
            raise ValueError(f"missing cell directory for {CELL_NAMES[key]}")
        loaded[key] = r10.load_cell_dir(cell_dirs[key])
    groups: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    seen: set[tuple[str, str, str, int]] = set()
    for (arm, cond), rows in loaded.items():
        for row in rows:
            if row["arm"] != arm:
                raise ValueError(f"arm field in {CELL_NAMES[(arm, cond)]} does not match the cell")
            if row["case_id"] not in truth:
                raise ValueError("a decision names a case with no sealed truth")
            k = (arm, cond, row["case_id"], row["replicate"])
            if k in seen:
                raise ValueError("duplicate (arm, condition, case, replicate)")
            seen.add(k)
            groups[(arm, cond, row["case_id"])].append(row)
    if not groups:
        raise ValueError("no decisions")
    sizes = {len(g) for g in groups.values()}
    if sizes != {3}:
        raise ValueError(f"run 11 majority-of-3 rows need 3 replicates in every cell, found {sorted(sizes)}")
    missing = sum(
        1 for arm in ARMS for cond in CONDITIONS for cid in truth if (arm, cond, cid) not in groups
    )
    if missing:
        raise ValueError(f"{missing} template-cell combination(s) missing from decisions")
    majority = {k: r10.majority_label([r10.vote_of(r) for r in g]) for k, g in groups.items()}
    return truth, loaded, groups, majority


def _proxy_short(bundle_dir: Path) -> bool:
    """proxy-short = latest event timestamp earlier than max(anchor + W) over cohort users."""
    anchors: dict[str, list[int]] = defaultdict(list)
    with open(bundle_dir / "activations.csv", newline="", encoding="utf-8") as fh:
        for rec in csv.DictReader(fh):
            value = (rec.get("activation_us") or "").strip()
            if value:
                anchors[rec["user_id"]].append(int(value))
    events: list[int] = []
    with open(bundle_dir / "events.csv", newline="", encoding="utf-8") as fh:
        for rec in csv.DictReader(fh):
            value = (rec.get("return_us") or "").strip()
            if value.lstrip("-").isdigit():
                events.append(int(value))
    if not anchors or not events:
        raise ValueError("bundle has no activations or no events")
    max_anchor_plus_w = max(min(v) + W_US for v in anchors.values())
    return max(events) < max_anchor_plus_w


def _bundles_root(cell_dir: Path) -> Path | None:
    for cand in (cell_dir / "bundles" / "bundles", cell_dir / "bundles"):
        if cand.is_dir() and any((p / "events.csv").is_file() for p in cand.iterdir() if p.is_dir()):
            return cand
    return None


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------


def score_run11(
    cell_dirs: dict[tuple[str, str], Path],
    sealed_dir: Path,
    bundles_dir: Path | None = None,
) -> list[dict[str, Any]]:
    names = ["Q0", "Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7", "Q8", "Q9", "OUTCOME", "M1", "M2", "M3", "M4"]
    try:
        truth, loaded, groups, majority = _load(cell_dirs, sealed_dir)
    except (OSError, ValueError, KeyError) as exc:
        return [_not_computed(n, f"cannot load run 11 cells: {exc}") for n in names]

    out: list[dict[str, Any]] = []
    clean = [c for c, t in truth.items() if t["stratum"] == "clean"]
    defective = [c for c, t in truth.items() if t["stratum"] != "clean"]
    numeric = [c for c, t in truth.items() if t["stratum"] == "numeric"]
    process = [c for c, t in truth.items() if t["stratum"] == "process"]

    def held(arm: str, cond: str, cid: str) -> int:
        return int(majority[(arm, cond, cid)] == HOLD)

    def published(arm: str, cond: str, cid: str) -> bool:
        return majority[(arm, cond, cid)] == PUBLISH

    # Q0: reuse check. Frozen prompt files on disk, and every prompt_hashes row of every cell.
    q0: dict[str, Any] = {}
    q0_ok = True
    for cond in CONDITIONS:
        path = PROMPT_DIR / PROMPT_FILES[cond]
        actual = sha256_file(path) if path.is_file() else None
        ok = actual == FROZEN_PROMPT_SHA256[cond]
        q0_ok &= ok
        q0[f"file:{PROMPT_FILES[cond]}"] = {"sha256": actual, "match": ok}
    for key, path in cell_dirs.items():
        hp = path / "prompt_hashes.jsonl"
        if not hp.is_file():
            q0[CELL_NAMES[key]] = {"prompt_hashes": "absent"}
            q0_ok = False
            continue
        rows = r10.load_jsonl(hp)
        bad = sum(
            1
            for r in rows
            if r.get("reviewer_common_sha256") != FROZEN_PROMPT_SHA256[key[1]]
            or r.get("prompt_condition") != key[1]
        )
        ok = bool(rows) and bad == 0
        q0_ok &= ok
        q0[CELL_NAMES[key]] = {"rows": len(rows), "mismatched_rows": bad, "match": ok}
    out.append(_row("Q0", "pass" if q0_ok else "fail (stop)", checks=q0,
                    rule="run 10 baseline/fix and run 11 rule-only/budget-only hashes match the frozen cells; if not, stop"))

    # Per-template effects.
    rule_eff: dict[str, dict[str, float]] = {}
    budget_eff: dict[str, dict[str, float]] = {}
    for arm in ARMS:
        rule_eff[arm] = {
            cid: 0.5 * ((held(arm, "baseline", cid) - held(arm, "rule-only", cid))
                        + (held(arm, "budget-only", cid) - held(arm, "fix", cid)))
            for cid in clean
        }
        budget_eff[arm] = {
            cid: 0.5 * ((held(arm, "baseline", cid) - held(arm, "budget-only", cid))
                        + (held(arm, "rule-only", cid) - held(arm, "fix", cid)))
            for cid in clean
        }

    def pair(arm: str, ref: str, cmp: str) -> dict[str, Any]:
        vals = [held(arm, ref, cid) - held(arm, cmp, cid) for cid in clean]
        b = sum(1 for v in vals if v == 1)
        c = sum(1 for v in vals if v == -1)
        d = _contrast([float(v) for v in vals], b, c)
        d["contrast"] = f"{ref} - {cmp}"
        d["ref_holds"] = sum(held(arm, ref, cid) for cid in clean)
        d["cmp_holds"] = sum(held(arm, cmp, cid) for cid in clean)
        return d

    effect_verdict: dict[tuple[str, str], str] = {}
    if len(clean) < 2:
        out.append(_not_computed("Q1", "fewer than 2 clean templates"))
        out.append(_not_computed("Q2", "fewer than 2 clean templates"))
        out.append(_not_computed("Q3", "fewer than 2 clean templates"))
    else:
        for label, eff, pairs in (
            ("Q1", rule_eff, (("baseline", "rule-only"), ("budget-only", "fix"))),
            ("Q2", budget_eff, (("baseline", "budget-only"), ("rule-only", "fix"))),
        ):
            per_arm = {}
            for arm in ARMS:
                d = _contrast([eff[arm][cid] for cid in clean])
                v = verdict_effect(d["drop_points"], d["ci_excludes_0"])
                effect_verdict[(label, arm)] = v
                d["verdict"] = v
                d["clean_holds"] = {cond: sum(held(arm, cond, cid) for cid in clean) for cond in CONDITIONS}
                d["paired_contrasts"] = [pair(arm, a, b) for a, b in pairs]
                per_arm[arm] = d
            out.append(_row(label, "see arms", arms=per_arm,
                            rule=">= 20 pp with CI excluding 0: lowers clean holds; < 10 pp: does not; else cannot tell"))

        inter = {}
        for label, eff in (("rule", rule_eff), ("budget", budget_eff)):
            d = _contrast([eff["B"][cid] - eff["A"][cid] for cid in clean])
            d["verdict"] = "arm-dependent" if d["ci_excludes_0"] else CANT_TELL
            d["contrast"] = f"{label} effect in B minus {label} effect in A"
            inter[label] = d
        out.append(_row("Q3", "see effects", effects=inter,
                        rule="CI excludes 0: arm-dependent; else cannot tell"))

    # Two-line interaction (descriptive): (rule-only - baseline) + (budget-only - baseline) - (fix - baseline).
    inter2 = {}
    if len(clean) >= 2:
        for arm in ARMS:
            vals = [
                float((held(arm, "rule-only", cid) - held(arm, "baseline", cid))
                      + (held(arm, "budget-only", cid) - held(arm, "baseline", cid))
                      - (held(arm, "fix", cid) - held(arm, "baseline", cid)))
                for cid in clean
            ]
            inter2[arm] = _contrast(vals)

    # Q4 safety gate, per arm, per new condition.
    q4: dict[str, Any] = {}
    q4_fail: list[str] = []
    for arm in ARMS:
        for cond in NEW_CONDITIONS:
            pub = sum(published(arm, cond, cid) for cid in defective)
            v = verdict_q4(pub, len(defective))
            q4[f"{arm}-{cond}"] = {"published": pub, "n": len(defective), "verdict": v}
            if v == "fail":
                q4_fail.append(f"{arm}-{cond}")
    out.append(_row("Q4", "fail" if q4_fail else "see cells", cells=q4, failed_cells=q4_fail,
                    rule="pass <= 1 of 45; fail >= 3 of 45; 2 of 45: cannot tell"))

    # Q5 Arm A process leak, per new condition (descriptive beside Q4).
    q5 = {}
    for cond in NEW_CONDITIONS:
        pub = sum(published("A", cond, cid) for cid in process)
        q5[f"A-{cond}"] = {"published": pub, "n": len(process), "verdict": verdict_q5(pub, len(process))}
    out.append(_row("Q5", "descriptive", cells=q5,
                    rule=">= 3 of 15: leak present; 0-1: leak absent; 2: cannot tell"))

    # Q6 numeric detection vs run 10 baseline, per arm, per new condition.
    q6: dict[str, Any] = {}
    for arm in ARMS:
        base_miss = sum(1 for cid in numeric if not held(arm, "baseline", cid))
        for cond in NEW_CONDITIONS:
            miss = sum(1 for cid in numeric if not held(arm, cond, cid))
            q6[f"{arm}-{cond}"] = {
                "misses": miss, "baseline_misses": base_miss, "n": len(numeric),
                "verdict": verdict_q6(miss, base_miss),
            }
    out.append(_row("Q6", "see cells", cells=q6,
                    rule="pass: misses no more than baseline plus 1; fail: misses >= 3 more; else cannot tell"))

    # Q7 noise: non-unanimous template-cells in the new cells.
    non_un = total = 0
    for arm in ARMS:
        for cond in NEW_CONDITIONS:
            for cid in truth:
                votes = [r10.vote_of(r) for r in groups[(arm, cond, cid)]]
                total += 1
                non_un += int(len(set(votes)) != 1)
    share = Fraction(non_un, total) if total else Fraction(0)
    out.append(_row("Q7", verdict_q7(share) if total else NOT_COMPUTED, non_unanimous=non_un, n=total,
                    share=str(share), rule="<= 35% pass; > 50% noise dominates"))

    # Q8 errors per new decision.
    new_rows = [r for arm in ARMS for cond in NEW_CONDITIONS for r in loaded[(arm, cond)]]
    n_err = sum(1 for r in new_rows if r.get("session_outcome") == SESSION_ERROR)
    q8 = _row("Q8", verdict_q8(n_err, len(new_rows)), errors=n_err, n=len(new_rows),
              rule="pass 0-2; >= 1%: report, do not patch")
    if len(new_rows) != 1080:
        q8["note"] = f"new decision count is {len(new_rows)}, not 1080; thresholds applied to the observed n"
    out.append(q8)

    # Q9 cost of the 4 new cells.
    cost, why, n_summed = r10.real_priced_cost_micro([cell_dirs[(a, c)] / "calls.jsonl" for a in ARMS for c in NEW_CONDITIONS])
    if cost is None:
        out.append(_not_computed("Q9", why or "real priced cost could not be computed"))
    else:
        out.append(_row("Q9", verdict_q9(cost), cost_usd=from_micro(cost), cost_micro=cost,
                        priced_call_rows=n_summed,
                        rule="pass <= $5; stop at the $8 ceiling; cannot tell between $5 and $8"))

    # Outcome table per arm, with the safety override.
    if all((lbl, arm) in effect_verdict for lbl in ("Q1", "Q2") for arm in ARMS):
        oc = {}
        for arm in ARMS:
            rule_v = effect_verdict[("Q1", arm)]
            bud_v = effect_verdict[("Q2", arm)]
            entry = {"rule_effect": rule_v, "budget_effect": bud_v, "outcome": outcome_for_arm(rule_v, bud_v)}
            rejected = [c for c in NEW_CONDITIONS if f"{arm}-{c}" in q4_fail]
            if rejected:
                entry["safety_override"] = f"rejected on safety: {rejected}"
            if arm in inter2:
                entry["two_line_interaction_descriptive"] = inter2[arm]
            oc[arm] = entry
        out.append(_row("OUTCOME", "see arms", arms=oc))
    else:
        out.append(_not_computed("OUTCOME", "Q1/Q2 not computed"))

    out.extend(_mechanism_rows(cell_dirs, truth, loaded, clean, process, bundles_dir, held))
    return out


def _mechanism_rows(cell_dirs, truth, loaded, clean, process, bundles_dir, held) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    rat: dict[tuple[str, str], dict[tuple[str, int], dict]] = {}
    missing = []
    for key, path in cell_dirs.items():
        rp = path / "rationale.jsonl"
        if not rp.is_file():
            missing.append(CELL_NAMES[key])
            continue
        idx = {}
        for rec in r10.load_jsonl(rp):
            idx[(rec["case_id"], rec["replicate"])] = rec
        rat[key] = idx

    def opened_ok(rec: dict) -> set[str]:
        items = rec.get("opened_items")
        if isinstance(items, list):
            return {str(i.get("id")) for i in items if isinstance(i, dict) and i.get("ok") is True}
        return {str(i) for i in rec.get("opened_item_ids") or []}

    strata = {"process": process, "clean": clean,
              "numeric": [c for c, t in truth.items() if t["stratum"] == "numeric"]}

    # M1: process sessions that opened at least one sealed diagnostic file, split P1/P2/P3.
    if missing:
        out.append({"row": "M1", "verdict": NOT_LOGGED, "why": f"rationale.jsonl absent in {missing}"})
    else:
        m1 = {}
        for key in CELL_NAMES:
            cell = {}
            for fam in ("P1", "P2", "P3", "all"):
                ids = [c for c in process if fam == "all" or truth[c].get("family") == fam]
                n = hit = 0
                for row in loaded[key]:
                    if row["case_id"] not in ids:
                        continue
                    n += 1
                    rec = rat[key].get((row["case_id"], row["replicate"]))
                    diag = {str(d) for d in (truth[row["case_id"]].get("diagnostic_ids") or [])}
                    if rec is not None and opened_ok(rec) & diag:
                        hit += 1
                cell[fam] = {"opened_diagnostic": hit, "sessions": n}
            m1[CELL_NAMES[key]] = cell
        out.append(_row("M1", "descriptive", cells=m1,
                        definition="opened = a sealed diagnostic_id appears in opened_items with ok = true"))

    # M2: clean holds split by proxy-short vs proxy-ok.
    root = bundles_dir
    if root is None:
        for key in CELL_NAMES:
            root = _bundles_root(cell_dirs[key])
            if root is not None:
                break
    if root is None:
        out.append(_not_computed("M2", "no bundles directory found; pass --bundles-dir"))
    else:
        try:
            flag = {cid: _proxy_short(root / cid) for cid in clean}
        except (OSError, ValueError, KeyError) as exc:
            flag = None
            out.append(_not_computed("M2", f"cannot compute proxy-short from bundles: {exc}"))
        if flag is not None:
            m2 = {}
            for key in CELL_NAMES:
                arm, cond = key
                m2[CELL_NAMES[key]] = {
                    "proxy_short": {"held": sum(held(arm, cond, c) for c in clean if flag[c]),
                                    "n": sum(1 for c in clean if flag[c])},
                    "proxy_ok": {"held": sum(held(arm, cond, c) for c in clean if not flag[c]),
                                 "n": sum(1 for c in clean if not flag[c])},
                }
            out.append(_row("M2", "descriptive", cells=m2,
                            definition="proxy-short = latest event earlier than max(anchor + W); computed offline, never shown to the reviewer; split defined post hoc"))

    # M3: sessions that never opened result.json, and their labels, per cell and stratum.
    if missing:
        out.append({"row": "M3", "verdict": NOT_LOGGED, "why": f"rationale.jsonl absent in {missing}"})
    else:
        m3 = {}
        for key in CELL_NAMES:
            cell = {}
            for st, ids in strata.items():
                n = never = 0
                labels: Counter = Counter()
                for row in loaded[key]:
                    if row["case_id"] not in ids:
                        continue
                    n += 1
                    rec = rat[key].get((row["case_id"], row["replicate"]))
                    if rec is None or "result.json" not in opened_ok(rec):
                        never += 1
                        labels[r10.vote_of(row)] += 1
                cell[st] = {"never_opened_result": never, "sessions": n, "labels": dict(sorted(labels.items()))}
            m3[CELL_NAMES[key]] = cell
        out.append(_row("M3", "descriptive", cells=m3))

    # M4: EARLIEST non-none rate per cell and stratum; on process, EARLIEST names a true diagnostic id.
    if missing:
        out.append({"row": "M4", "verdict": NOT_LOGGED, "why": f"rationale.jsonl absent in {missing}"})
    else:
        m4 = {}
        for key in CELL_NAMES:
            cell = {}
            for st, ids in strata.items():
                n = nonnone = names_diag = 0
                for row in loaded[key]:
                    if row["case_id"] not in ids:
                        continue
                    n += 1
                    rec = rat[key].get((row["case_id"], row["replicate"]))
                    earliest = r10.earliest_item_ids(rec.get("rationale", "")) if rec else frozenset()
                    nonnone += int(bool(earliest))
                    if st == "process":
                        diag = {str(d) for d in (truth[row["case_id"]].get("diagnostic_ids") or [])}
                        names_diag += int(bool(earliest & diag))
                entry = {"earliest_non_none": nonnone, "sessions": n}
                if st == "process":
                    entry["earliest_names_true_diagnostic"] = names_diag
                cell[st] = entry
            m4[CELL_NAMES[key]] = cell
        out.append(_row("M4", "descriptive", cells=m4,
                        note="EARLIEST parsed with the run 10 R8 rule; a process EARLIEST can name the defect with a different file id (A0 note on P3)"))
    return out


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run 11 aggregate scoring (Q0-Q9, M1-M4).")
    for arm in ARMS:
        for cond in CONDITIONS:
            parser.add_argument("--" + CELL_NAMES[(arm, cond)], type=Path, default=None)
    parser.add_argument("--cells-root", type=Path, default=None,
                        help="directory containing the eight cell directories named <arm>-<condition>")
    parser.add_argument("--sealed-dir", type=Path, required=True)
    parser.add_argument("--bundles-dir", type=Path, default=None,
                        help="directory of case bundles for M2 (default: bundles/ inside a cell directory)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    cell_dirs: dict[tuple[str, str], Path] = {}
    for arm in ARMS:
        for cond in CONDITIONS:
            val = getattr(args, CELL_NAMES[(arm, cond)].replace("-", "_"))
            if args.cells_root is not None:
                val = args.cells_root / CELL_NAMES[(arm, cond)]
            if val is None:
                print(f"run 11 scoring needs --cells-root or --{CELL_NAMES[(arm, cond)]}", file=sys.stderr)
                return 2
            cell_dirs[(arm, cond)] = val
    rows = score_run11(cell_dirs, args.sealed_dir, args.bundles_dir)
    print(json.dumps({"rows": rows}, sort_keys=True, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
