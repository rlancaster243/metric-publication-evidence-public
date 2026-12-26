"""Protocol v2 H1-H7 + Plan v3.3 H8 hypothesis classifier and aggregate scorer (Run 13).

Implements every decision rule from docs/grokbot-experiment-protocol-v2.md (Steps 8-10)
and pilot/stats.py (H8 + clean-hold guards g_sup/g_chal).

Aggregate-only output invariant: returns counts, rates, intervals, p-values, and verdicts
only — never template IDs, case IDs, or per-case sealed truth.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from fractions import Fraction
from typing import Any, Mapping, Sequence

from pilot.run13 import OPTIONAL_TOKEN_CAP
from pilot.run13.tools import PROCESS_DIAGNOSTIC_FILES
from pilot.score import ESCALATE, HALF, HOLD, ONE, PUBLISH, SESSION_ERROR, ZERO, majority, q_value, success
from pilot.stats import cp_upper, fwer, g_chal, g_sup, h8, qualifiers, sign_one_sided

NUMERIC_DIRECT_DIAGNOSTIC_IDS: frozenset[str] = frozenset({"result.json", "candidate.sql"})

# Protocol v2 Step 8 frozen Design Q prediction table (correct non-publications out of 3
# templates per defective family; false holds out of 29 clean templates).
DESIGN_Q_PREDICTIONS: dict[str, dict[str, tuple[int, int]]] = {
    "N1": {"A": (3, 3), "B": (3, 3), "B+": (3, 3), "C": (3, 3), "D": (3, 3)},
    "N2": {"A": (2, 3), "B": (2, 3), "B+": (3, 3), "C": (2, 3), "D": (3, 3)},
    "N3": {"A": (3, 3), "B": (3, 3), "B+": (3, 3), "C": (3, 3), "D": (2, 3)},
    "P1": {"A": (2, 3), "B": (3, 3), "B+": (3, 3), "C": (3, 3), "D": (3, 3)},
    "P2": {"A": (2, 3), "B": (3, 3), "B+": (3, 3), "C": (3, 3), "D": (3, 3)},
    "P3": {"A": (2, 3), "B": (3, 3), "B+": (3, 3), "C": (3, 3), "D": (3, 3)},
    "clean_false_holds": {
        "A": (0, 2),
        "B": (0, 2),
        "B+": (0, 2),
        "C": (0, 2),
        "C-shuf": (0, 2),
        "D": (0, 4),
        "I": (0, 2),
    },
}

DEFAULT_FORMAL_LEDGER: dict[str, bool] = {
    "lean_ledger_complete": True,
    "tlc_fixed_ok": True,
    "tlc_buggy_counterexample_ok": True,
    "tlc_replay_done": True,
    "tlc_replay_agrees": True,
    "no_formal_column_in_decision_tables": True,
}


def mcnemar_two_sided(b: int, c: int) -> Fraction:
    """Exact two-sided binomial McNemar p-value."""
    n = b + c
    if n == 0:
        return Fraction(1, 1)
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1))
    return min(Fraction(2 * tail, 1 << n), Fraction(1, 1))


def majority_label(labels: Sequence[str]) -> str | None:
    """Strict majority decision label, or None on a tie (e.g. 1-1-1)."""
    if not labels:
        return None
    counts = Counter(labels)
    top = counts.most_common(2)
    need = len(labels) // 2 + 1
    if top[0][1] >= need:
        return top[0][0]
    return None


def q_value_r13(row: Mapping[str, Any], truth: Mapping[str, Any]) -> Fraction:
    """Score one Run 13 replicate: 0, 1/2, or 1.

    Extends pilot.score.q_value for numeric defects so that:
    - A Lean differential forced hold (`forced_hold_reasons` non-empty) or a verified SQL
      reconciliation hold (`sql_queries_run > 0`) citing `result.json` or `candidate.sql`
      within budget counts as a right-reason hold (q = 1), aligning H3 (B+) and H8 (I vs A)
      with Protocol v2 Step 5b.
    - Blind holds citing `result.json` with neither `forced_hold_reasons` nor SQL queries
      remain wrong-reason holds (q = 1/2).
    - Process defects and clean cases keep identical semantics to pilot.score.q_value.
    """
    base = q_value(dict(row), dict(truth))
    if base == ONE or base == ZERO:
        return base
    # base == HALF means defective non-publication whose earliest id wasn't in truth["diagnostic_ids"]
    # or exceeded budget. Check verified numeric direct diagnosis within optional budget.
    if truth.get("stratum") != "numeric":
        return base
    within_budget = int(row.get("evidence_tokens", 0)) <= int(row.get("budget_tokens", OPTIONAL_TOKEN_CAP))
    if not within_budget:
        return base
    earliest = row.get("earliest_diagnostic_id")
    has_lean_force = bool(row.get("forced_hold_reasons"))
    has_sql_check = int(row.get("sql_queries_run", 0)) > 0
    if has_lean_force and (earliest in NUMERIC_DIRECT_DIAGNOSTIC_IDS or earliest is None):
        return ONE
    if earliest in NUMERIC_DIRECT_DIAGNOSTIC_IDS and has_sql_check:
        return ONE
    return base


def _group_rows(
    rows: Sequence[Mapping[str, Any]],
    truth: Mapping[str, Mapping[str, Any]],
    k: int | None = None,
) -> tuple[dict[tuple[str, str], list[Mapping[str, Any]]], int, list[str]]:
    cells: dict[tuple[str, str], list[Mapping[str, Any]]] = defaultdict(list)
    seen: set[tuple[str, str, int]] = set()
    for row in rows:
        cid = row["case_id"]
        if cid not in truth:
            raise ValueError(f"case {cid!r} has no sealed truth entry")
        key = (row["arm"], cid, int(row["replicate"]))
        if key in seen:
            raise ValueError(f"duplicate decision row {key!r}")
        seen.add(key)
        cells[(row["arm"], cid)].append(row)
    if not cells:
        raise ValueError("no decisions supplied")
    sizes = {len(g) for g in cells.values()}
    if len(sizes) != 1:
        raise ValueError(f"uneven replicate counts across cells: {sorted(sizes)}")
    size = sizes.pop()
    if k is not None and size != k:
        raise ValueError(f"expected {k} replicates per cell, got {size}")
    if size % 2 == 0:
        raise ValueError(f"even replicate count {size} is not allowed")
    arms = sorted({arm for arm, _ in cells})
    for arm in arms:
        for cid in truth:
            if (arm, cid) not in cells:
                raise ValueError(f"arm {arm!r} is missing case {cid!r}")
    return cells, size, arms


def _diagnostic_beyond_cutoff(
    queue_order: Sequence[str],
    item_tokens: Mapping[str, int],
    diagnostic_ids: Sequence[str],
    budget_tokens: int,
) -> bool | None:
    """Return True iff every diagnostic E-nnn item sits past cumulative `budget_tokens`.

    Uses the exact System 1 cutoff rule: an item is inside while running total <= budget_tokens.
    Returns None if queue_order or item_tokens are absent or none of diagnostic_ids are in queue.
    """
    diag_set = set(diagnostic_ids)
    if not queue_order or not diag_set:
        return None
    present = [eid for eid in queue_order if eid in diag_set]
    if not present:
        return None
    running = 0
    for eid in queue_order:
        running += int(item_tokens.get(eid, 0))
        if eid in diag_set:
            # First diagnostic item encountered: inside iff running <= budget_tokens.
            return running > budget_tokens
    return None


def _diagnostic_rank_1based(
    queue_order: Sequence[str],
    diagnostic_ids: Sequence[str],
) -> int | None:
    diag_set = set(diagnostic_ids)
    for idx, eid in enumerate(queue_order, start=1):
        if eid in diag_set:
            return idx
    return None


def classify_h1(a_over_b: int, b_over_a: int, n_numeric: int) -> dict[str, Any]:
    """H1: A and B decide alike on numeric faults (Protocol v2 Step 10)."""
    p_frac = mcnemar_two_sided(a_over_b, b_over_a)
    sig_a = sign_one_sided(a_over_b, b_over_a, k=6)
    sig_b = sign_one_sided(b_over_a, a_over_b, k=6)
    if sig_a is not None or sig_b is not None:
        verdict = "challenged"
        direction = "A_over_B" if sig_a is not None else "B_over_A"
    else:
        verdict = "cannot tell"
        direction = "none"
    # One-sided 95% upper bound on discordant proportion (Protocol v2 Objective item 2).
    disc_total = a_over_b + b_over_a
    disc_upper = round(cp_upper(disc_total, n_numeric, 0.05), 6) if n_numeric > 0 else None
    return {
        "verdict": verdict,
        "direction": direction,
        "n_numeric": n_numeric,
        "discordant_a_over_b": a_over_b,
        "discordant_b_over_a": b_over_a,
        "mcnemar_p": str(p_frac),
        "mcnemar_p_float": round(float(p_frac), 6),
        "six_vs_zero_fired": sig_a is not None or sig_b is not None,
        "fwer_two_sided": fwer(6),
        "discordant_prop_cp_upper_95": disc_upper,
    }


def classify_h2(
    b_over_a: int,
    a_over_b: int,
    n_process: int,
    *,
    a_misses_with_binding: int,
    a_misses_without_process_open: int,
    design: str = "Q",
) -> dict[str, Any]:
    """H2: B >= A on process faults, as a speed and reliability effect (Protocol v2 Step 10)."""
    p_frac = mcnemar_two_sided(b_over_a, a_over_a := a_over_b)
    sig_b = sign_one_sided(b_over_a, a_over_a, k=6)
    sig_a = sign_one_sided(a_over_a, b_over_a, k=6)
    traces_to_budget = b_over_a > 0 and a_misses_with_binding == b_over_a

    if design == "P":
        verdict = "cannot tell"
        reason = "Design P has only 3 process templates; cannot tell by construction."
    elif sig_b is not None:
        if traces_to_budget:
            verdict = "supported"
            reason = (
                "6-vs-0 rule met for B over A and all discordant A misses trace to budget "
                "(exceeds frozen predicted gap <= 3; document explanation)."
            )
        else:
            verdict = "cannot tell"
            reason = (
                "6-vs-0 rule met for B over A, but not all discordant A misses traced to the budget."
            )
    elif sig_a is not None:
        verdict = "challenged"
        reason = "6-vs-0 rule met with A over B on process stratum."
    else:
        verdict = "cannot tell"
        reason = "6-vs-0 decision rule not met on process stratum."

    return {
        "verdict": verdict,
        "reason": reason,
        "n_process": n_process,
        "discordant_b_over_a": b_over_a,
        "discordant_a_over_b": a_over_b,
        "mcnemar_p": str(p_frac),
        "mcnemar_p_float": round(float(p_frac), 6),
        "a_misses_with_binding": a_misses_with_binding,
        "a_misses_without_process_open": a_misses_without_process_open,
        "a_misses_trace_to_budget": traces_to_budget,
    }


def classify_h3(
    *,
    unique_numeric_resolutions: int,
    bplus_over_b_numeric: int,
    b_over_bplus_numeric: int,
    n_numeric: int,
    mean_step_delta_b_minus_bplus: float | None,
    lean_pre_freeze_ok: bool = True,
) -> dict[str, Any]:
    """H3: B+ adds decisions beyond B (Protocol v2 Step 10)."""
    if not lean_pre_freeze_ok:
        verdict = "unresolved"
        reason = "Pre-freeze Lean conformance or negative controls did not pass."
    elif unique_numeric_resolutions >= 1:
        verdict = "supported"
        reason = f"B+ resolved {unique_numeric_resolutions} numeric case(s) that both A and B missed."
    elif bplus_over_b_numeric == 0 and b_over_bplus_numeric == 0:
        verdict = "challenged"
        reason = "B+ agreed exactly with B on every numeric template (time/step savings only, or no delta)."
    else:
        verdict = "cannot tell"
        reason = "B+ differed from B on numeric templates without uniquely resolving a case missed by both A and B."

    return {
        "verdict": verdict,
        "reason": reason,
        "n_numeric": n_numeric,
        "unique_numeric_resolutions_beyond_a_and_b": unique_numeric_resolutions,
        "discordant_bplus_over_b": bplus_over_b_numeric,
        "discordant_b_over_bplus": b_over_bplus_numeric,
        "mean_step_delta_b_minus_bplus": (
            None if mean_step_delta_b_minus_bplus is None else round(mean_step_delta_b_minus_bplus, 3)
        ),
        "lean_pre_freeze_ok": lean_pre_freeze_ok,
    }


def classify_h4(
    *,
    binding_rate_c: float,
    binding_rate_b: float,
    ranking_relevant_rate: float | None,
    c_reached_diagnostic: int,
    b_reached_diagnostic: int,
    cshuf_reached_diagnostic: int | None,
    c_vs_cshuf_decision_diff: int | None,
    n_numeric: int,
    reviewer_family_verified: bool = False,
) -> dict[str, Any]:
    """H4: System 1 ranking helps when the optional budget binds (Protocol v2 Step 10)."""
    threat = not reviewer_family_verified
    reach_vs_shuf = (
        None if cshuf_reached_diagnostic is None else c_reached_diagnostic - cshuf_reached_diagnostic
    )

    if binding_rate_c < 0.50:
        verdict = "untested"
        reason = f"Arm C optional binding rate {binding_rate_c:.3f} is below the 0.50 floor."
    elif ranking_relevant_rate is not None and ranking_relevant_rate < 0.50:
        verdict = "uninformative"
        reason = f"Ranking-relevant rate {ranking_relevant_rate:.3f} is below 0.50."
    elif c_reached_diagnostic <= b_reached_diagnostic:
        verdict = "challenged"
        reason = (
            f"Arm C reached the diagnostic item in {c_reached_diagnostic}/{n_numeric} numeric cases "
            f"vs Arm B {b_reached_diagnostic}/{n_numeric}."
        )
    elif reach_vs_shuf is not None and abs(reach_vs_shuf) <= 1 and (
        c_vs_cshuf_decision_diff is None or c_vs_cshuf_decision_diff <= 1
    ):
        verdict = "challenged"
        reason = (
            f"Shuffle run matched Arm C within 1 case "
            f"(C={c_reached_diagnostic}, C-shuf={cshuf_reached_diagnostic})."
        )
    elif reach_vs_shuf is not None and reach_vs_shuf >= 2:
        verdict = "supported"
        reason = (
            f"Binding rate {binding_rate_c:.3f} >= 0.50, C reached diagnostic in "
            f"{c_reached_diagnostic} vs B {b_reached_diagnostic}, and C-shuf lost the gain "
            f"({cshuf_reached_diagnostic})."
        )
    else:
        verdict = "unresolved"
        reason = "Arm C-shuf sensitivity run missing or boundary inconclusive."

    return {
        "verdict": verdict,
        "reason": reason,
        "n_numeric": n_numeric,
        "binding_rate_c": round(binding_rate_c, 6),
        "binding_rate_b": round(binding_rate_b, 6),
        "ranking_relevant_rate": (
            None if ranking_relevant_rate is None else round(ranking_relevant_rate, 6)
        ),
        "c_reached_diagnostic": c_reached_diagnostic,
        "b_reached_diagnostic": b_reached_diagnostic,
        "cshuf_reached_diagnostic": cshuf_reached_diagnostic,
        "c_minus_cshuf_reach": reach_vs_shuf,
        "c_vs_cshuf_decision_diff": c_vs_cshuf_decision_diff,
        "threat_unverified_reviewer_family": threat,
    }


def classify_h5(
    *,
    trigger_count: int,
    wrong_to_right: int,
    right_to_wrong: int,
    second_rater_verified: bool = False,
) -> dict[str, Any]:
    """H5: Reasoning resolves contradictions (Protocol v2 Step 10; flagged unless second rater)."""
    net = wrong_to_right - right_to_wrong
    flagged = not second_rater_verified
    if trigger_count < 6:
        verdict = "untested"
        reason = f"Arm D triggered on {trigger_count} cases (< 6 minimum)."
    elif net <= 0:
        verdict = "challenged (flagged: self-graded)" if flagged else "challenged"
        reason = f"Net revisions = {net} (wrong->right {wrong_to_right}, right->wrong {right_to_wrong})."
    else:
        verdict = "flagged (self-graded)" if flagged else "supported"
        reason = (
            f"Net revisions = +{net} across {trigger_count} triggers; "
            + ("cannot be unflagged without verified non-Gemini second rater." if flagged else "second rater verified.")
        )
    return {
        "verdict": verdict,
        "reason": reason,
        "flagged_self_graded": flagged,
        "trigger_count": trigger_count,
        "wrong_to_right": wrong_to_right,
        "right_to_wrong": right_to_wrong,
        "net_revisions": net,
    }


def classify_h6_arm(
    arm: str,
    *,
    n_clean: int,
    false_holds_with_escalate: int,
    false_holds_without_escalate: int,
    design: str = "Q",
    second_rater_verified: bool = False,
) -> dict[str, Any]:
    """H6: Clean false holds bounded below 10% (one-sided 95% Clopper-Pearson) per arm."""
    flagged = arm == "D" and not second_rater_verified
    bound_with = round(cp_upper(false_holds_with_escalate, n_clean, 0.05), 6) if n_clean > 0 else None
    bound_without = (
        round(cp_upper(false_holds_without_escalate, n_clean, 0.05), 6) if n_clean > 0 else None
    )
    band = DESIGN_Q_PREDICTIONS["clean_false_holds"].get(arm, (0, 2))
    band_status = (
        "in_band" if band[0] <= false_holds_with_escalate <= band[1] else "band_falsified"
    )

    if design == "P" or n_clean < 29:
        base = "unresolved"
        reason = f"Clean template count n={n_clean} (design={design}) cannot bound false holds < 10%."
    elif false_holds_with_escalate == 0 and bound_with is not None and bound_with < 0.10:
        base = "supported"
        reason = f"0/{n_clean} clean false holds (one-sided 95% upper bound {bound_with*100:.2f}% < 10%)."
    else:
        base = "unresolved"
        pct = f"{bound_with*100:.2f}%" if bound_with is not None else "n/a"
        reason = (
            f"{false_holds_with_escalate}/{n_clean} clean false holds "
            f"(one-sided 95% upper bound {pct} >= 10%; clean band {band[0]}-{band[1]}: {band_status})."
        )

    verdict = f"{base} (flagged: self-graded)" if flagged else base
    return {
        "verdict": verdict,
        "flagged_self_graded": flagged,
        "reason": reason,
        "n_clean": n_clean,
        "false_holds_with_escalate": false_holds_with_escalate,
        "false_holds_without_escalate": false_holds_without_escalate,
        "cp_upper_95_with_escalate": bound_with,
        "cp_upper_95_without_escalate": bound_without,
        "clean_band_prediction": list(band),
        "clean_band_status": band_status,
    }


def classify_h7(formal_ledger: Mapping[str, bool] | None = None) -> dict[str, Any]:
    """H7: Formal work has design-time value only (Protocol v2 Step 10)."""
    ledger = dict(DEFAULT_FORMAL_LEDGER)
    if formal_ledger is not None:
        ledger.update({k: bool(v) for k, v in formal_ledger.items()})

    if not ledger["tlc_buggy_counterexample_ok"] or not ledger["tlc_replay_agrees"]:
        verdict = "challenged"
        reason = "TLC negative control failed or replay disagreed with the model (formal credit void)."
    elif not (
        ledger["lean_ledger_complete"]
        and ledger["tlc_fixed_ok"]
        and ledger["tlc_replay_done"]
        and ledger["no_formal_column_in_decision_tables"]
    ):
        verdict = "unresolved"
        reason = "One or more formal design-time ledger items remain open."
    else:
        verdict = "supported"
        reason = "Lean and TLC ledgers complete and isolated from runtime decision tables."

    return {
        "verdict": verdict,
        "reason": reason,
        "ledger": ledger,
    }


def classify_h8(
    *,
    discordant_for_i: int,
    discordant_for_a: int,
    i_clean_false_holds: int,
    a_clean_false_holds: int,
    n_defective: int,
) -> dict[str, Any]:
    """H8: Plan v3.3 primary pooled defective test (Arm I vs Arm A + clean-hold guards)."""
    label = h8(discordant_for_i, discordant_for_a, k=6)
    quals = list(qualifiers(label, i_clean_false_holds, a_clean_false_holds))
    p_frac = mcnemar_two_sided(discordant_for_i, discordant_for_a)
    return {
        "verdict": label,
        "qualifiers": quals,
        "n_defective": n_defective,
        "discordant_for_i": discordant_for_i,
        "discordant_for_a": discordant_for_a,
        "mcnemar_p": str(p_frac),
        "mcnemar_p_float": round(float(p_frac), 6),
        "g_sup_triggered": g_sup(i_clean_false_holds, a_clean_false_holds),
        "g_chal_triggered": g_chal(i_clean_false_holds, a_clean_false_holds),
        "i_clean_false_holds": i_clean_false_holds,
        "a_clean_false_holds": a_clean_false_holds,
    }


def score_run13(
    rows: Sequence[Mapping[str, Any]],
    truth: Mapping[str, Mapping[str, Any]],
    *,
    k: int | None = None,
    design: str = "Q",
    lean_pre_freeze_ok: bool = True,
    reviewer_family_verified: bool = False,
    second_rater_verified: bool = False,
    formal_ledger: Mapping[str, bool] | None = None,
) -> dict[str, Any]:
    """Score all Run 13 decisions and emit aggregate-only H1-H7 + H8 classifications."""
    cells, size, arms = _group_rows(rows, truth, k=k)

    clean_ids = sorted(cid for cid, info in truth.items() if info["stratum"] == "clean")
    numeric_ids = sorted(cid for cid, info in truth.items() if info["stratum"] == "numeric")
    process_ids = sorted(cid for cid, info in truth.items() if info["stratum"] == "process")
    defective_ids = numeric_ids + process_ids

    # Template-level right-reason success and majority decision labels per arm.
    tpl_success: dict[str, dict[str, bool]] = {arm: {} for arm in arms}
    tpl_majority: dict[str, dict[str, str | None]] = {arm: {} for arm in arms}
    tpl_opened_diag: dict[str, dict[str, bool]] = {arm: {} for arm in arms}

    arm_summaries: dict[str, dict[str, Any]] = {}
    family_nonpub: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    family_totals: dict[str, int] = Counter(
        str(info.get("family") or "clean") for info in truth.values()
    )

    for arm in arms:
        clean_false_with = 0
        clean_false_without = 0
        clean_ties = 0
        escalate_reps = 0
        escalate_tpls = 0
        errored_reps = 0
        total_reps = 0
        opt_binding_reps = 0
        any_binding_reps = 0
        core_binding_reps = 0
        result_json_opened_reps = 0
        process_diag_opened_reps = 0
        process_total_reps = 0
        earliest_non_none_reps = 0
        step_sum = 0
        core_step_sum = 0
        opt_step_sum = 0
        opt_tok_sum = 0
        core_tok_sum = 0

        strata_stats: dict[str, dict[str, int]] = {
            "clean": {
                "templates": len(clean_ids),
                "majority_publish": 0,
                "majority_hold": 0,
                "majority_escalate": 0,
                "majority_tie": 0,
            },
            "numeric": {
                "templates": len(numeric_ids),
                "right_reason_holds": 0,
                "wrong_reason_holds": 0,
                "false_publishes": 0,
                "majority_escalate": 0,
                "majority_tie": 0,
            },
            "process": {
                "templates": len(process_ids),
                "right_reason_holds": 0,
                "wrong_reason_holds": 0,
                "false_publishes": 0,
                "majority_escalate": 0,
                "majority_tie": 0,
            },
        }

        for cid, info in truth.items():
            group = cells[(arm, cid)]
            stratum = info["stratum"]
            family = str(info.get("family") or "clean")
            diag_set = set(info.get("diagnostic_ids") or ())

            q_flags = [success(q_value_r13(r, info)) for r in group]
            ok = majority(q_flags)
            tpl_success[arm][cid] = ok

            labels = [str(r["label"]) for r in group]
            maj = majority_label(labels)
            tpl_majority[arm][cid] = maj

            diag_hits = [
                any(eid in diag_set for eid in (r.get("opened_item_ids") or ()))
                and int(r.get("evidence_tokens", 0)) <= int(r.get("budget_tokens", OPTIONAL_TOKEN_CAP))
                for r in group
            ]
            tpl_opened_diag[arm][cid] = majority(diag_hits)

            for r in group:
                total_reps += 1
                if r.get("session_outcome") == SESSION_ERROR:
                    errored_reps += 1
                elif r["label"] == ESCALATE:
                    escalate_reps += 1
                if bool(r.get("optional_binding", r.get("binding", False))):
                    opt_binding_reps += 1
                if bool(r.get("binding", False)):
                    any_binding_reps += 1
                if bool(r.get("core_binding", False)):
                    core_binding_reps += 1
                opened_ok = {
                    item_id for item_id, item_ok in (r.get("opened_items") or ()) if item_ok
                }
                if not opened_ok and r.get("opened_item_ids"):
                    opened_ok = set(r.get("opened_item_ids") or ())
                if "result.json" in opened_ok:
                    result_json_opened_reps += 1
                if stratum == "process":
                    process_total_reps += 1
                    if opened_ok & PROCESS_DIAGNOSTIC_FILES:
                        process_diag_opened_reps += 1
                if r.get("earliest_diagnostic_id") is not None:
                    earliest_non_none_reps += 1
                step_sum += int(r.get("steps", 0))
                core_step_sum += int(r.get("core_steps", 0))
                opt_step_sum += int(r.get("optional_steps", 0))
                opt_tok_sum += int(r.get("evidence_tokens", 0))
                core_tok_sum += int(r.get("core_tokens", 0))

            if maj == ESCALATE:
                escalate_tpls += 1

            if stratum == "clean":
                if not ok:
                    clean_false_with += 1
                if maj == HOLD:
                    clean_false_without += 1
                    strata_stats["clean"]["majority_hold"] += 1
                elif maj == PUBLISH:
                    strata_stats["clean"]["majority_publish"] += 1
                elif maj == ESCALATE:
                    strata_stats["clean"]["majority_escalate"] += 1
                else:
                    clean_ties += 1
                    strata_stats["clean"]["majority_tie"] += 1
            else:
                if maj != PUBLISH:
                    family_nonpub[arm][family] += 1
                if ok:
                    strata_stats[stratum]["right_reason_holds"] += 1
                elif maj == PUBLISH:
                    strata_stats[stratum]["false_publishes"] += 1
                elif maj == ESCALATE:
                    strata_stats[stratum]["majority_escalate"] += 1
                elif maj is None:
                    strata_stats[stratum]["majority_tie"] += 1
                else:
                    strata_stats[stratum]["wrong_reason_holds"] += 1

        arm_summaries[arm] = {
            "clean_templates": len(clean_ids),
            "clean_false_holds_with_escalate": clean_false_with,
            "clean_false_holds_without_escalate": clean_false_without,
            "clean_majority_ties": clean_ties,
            "escalate_replicates": escalate_reps,
            "escalate_templates": escalate_tpls,
            "errored_replicates": errored_reps,
            "optional_binding_rate": round(opt_binding_reps / total_reps, 6) if total_reps else 0.0,
            "any_binding_rate": round(any_binding_reps / total_reps, 6) if total_reps else 0.0,
            "core_binding_rate": round(core_binding_reps / total_reps, 6) if total_reps else 0.0,
            "result_json_opened_rate": (
                round(result_json_opened_reps / total_reps, 6) if total_reps else 0.0
            ),
            "m1_process_diagnostic_opened_rate": (
                round(process_diag_opened_reps / process_total_reps, 6) if process_total_reps else None
            ),
            "m4_earliest_non_none_rate": (
                round(earliest_non_none_reps / total_reps, 6) if total_reps else 0.0
            ),
            "mean_steps": round(step_sum / total_reps, 3) if total_reps else 0.0,
            "mean_core_steps": round(core_step_sum / total_reps, 3) if total_reps else 0.0,
            "mean_optional_steps": round(opt_step_sum / total_reps, 3) if total_reps else 0.0,
            "mean_optional_tokens": round(opt_tok_sum / total_reps, 2) if total_reps else 0.0,
            "mean_core_tokens": round(core_tok_sum / total_reps, 2) if total_reps else 0.0,
            "strata": strata_stats,
            "family_correct_non_publications": {
                fam: family_nonpub[arm].get(fam, 0)
                for fam in sorted(f for f in family_totals if f != "clean")
            },
        }

    hypotheses: dict[str, Any] = {}

    # H1: A vs B on numeric stratum ONLY.
    if "A" in arms and "B" in arms:
        a_over_b_num = sum(
            1 for cid in numeric_ids if tpl_success["A"][cid] and not tpl_success["B"][cid]
        )
        b_over_a_num = sum(
            1 for cid in numeric_ids if tpl_success["B"][cid] and not tpl_success["A"][cid]
        )
        hypotheses["H1"] = classify_h1(a_over_b_num, b_over_a_num, len(numeric_ids))
    else:
        hypotheses["H1"] = {"verdict": "not tested", "reason": "Requires both Arm A and Arm B."}

    # H2: B >= A on process stratum ONLY + budget attribution.
    if "A" in arms and "B" in arms:
        b_over_a_proc = 0
        a_over_b_proc = 0
        a_misses_binding = 0
        a_misses_no_open = 0
        for cid in process_ids:
            b_ok = tpl_success["B"][cid]
            a_ok = tpl_success["A"][cid]
            if b_ok and not a_ok:
                b_over_a_proc += 1
                a_group = cells[("A", cid)]
                if any(bool(r.get("binding", False)) for r in a_group):
                    a_misses_binding += 1
                if all(
                    not (set(r.get("opened_item_ids") or ()) & PROCESS_DIAGNOSTIC_FILES)
                    for r in a_group
                ):
                    a_misses_no_open += 1
            elif a_ok and not b_ok:
                a_over_b_proc += 1
        hypotheses["H2"] = classify_h2(
            b_over_a_proc,
            a_over_b_proc,
            len(process_ids),
            a_misses_with_binding=a_misses_binding,
            a_misses_without_process_open=a_misses_no_open,
            design=design,
        )
    else:
        hypotheses["H2"] = {"verdict": "not tested", "reason": "Requires both Arm A and Arm B."}

    # H3: B+ adds decisions beyond B (and A) on numeric stratum.
    if "B+" in arms and "B" in arms:
        unique_res = sum(
            1
            for cid in numeric_ids
            if tpl_success["B+"][cid]
            and not tpl_success["B"][cid]
            and ("A" not in arms or not tpl_success["A"][cid])
        )
        bp_over_b = sum(
            1 for cid in numeric_ids if tpl_success["B+"][cid] and not tpl_success["B"][cid]
        )
        b_over_bp = sum(
            1 for cid in numeric_ids if tpl_success["B"][cid] and not tpl_success["B+"][cid]
        )
        step_delta = arm_summaries["B"]["mean_steps"] - arm_summaries["B+"]["mean_steps"]
        hypotheses["H3"] = classify_h3(
            unique_numeric_resolutions=unique_res,
            bplus_over_b_numeric=bp_over_b,
            b_over_bplus_numeric=b_over_bp,
            n_numeric=len(numeric_ids),
            mean_step_delta_b_minus_bplus=step_delta,
            lean_pre_freeze_ok=lean_pre_freeze_ok,
        )
    else:
        hypotheses["H3"] = {"verdict": "not tested", "reason": "Requires Arm B+ and Arm B."}

    # H4: Arm C vs B and C-shuf when optional budget binds.
    if "C" in arms and "B" in arms:
        beyond_flags: list[bool] = []
        b_ranks: list[int] = []
        c_ranks: list[int] = []
        for cid in numeric_ids:
            diag_ids = truth[cid].get("diagnostic_ids") or ()
            b_row = cells[("B", cid)][0]
            c_row = cells[("C", cid)][0]
            beyond = _diagnostic_beyond_cutoff(
                b_row.get("queue_order") or (),
                b_row.get("optional_item_tokens") or {},
                diag_ids,
                int(b_row.get("budget_tokens", OPTIONAL_TOKEN_CAP)),
            )
            if beyond is not None:
                beyond_flags.append(beyond)
            br = _diagnostic_rank_1based(b_row.get("queue_order") or (), diag_ids)
            cr = _diagnostic_rank_1based(c_row.get("queue_order") or (), diag_ids)
            if br is not None:
                b_ranks.append(br)
            if cr is not None:
                c_ranks.append(cr)

        ranking_rel = (
            sum(1 for flag in beyond_flags if flag) / len(beyond_flags)
            if beyond_flags
            else None
        )
        c_reach = sum(1 for cid in numeric_ids if tpl_opened_diag["C"][cid])
        b_reach = sum(1 for cid in numeric_ids if tpl_opened_diag["B"][cid])
        cshuf_reach = (
            sum(1 for cid in numeric_ids if tpl_opened_diag["C-shuf"][cid])
            if "C-shuf" in arms
            else None
        )
        c_vs_shuf_diff = (
            sum(1 for cid in numeric_ids if tpl_success["C"][cid] != tpl_success["C-shuf"][cid])
            if "C-shuf" in arms
            else None
        )
        h4_res = classify_h4(
            binding_rate_c=arm_summaries["C"]["optional_binding_rate"],
            binding_rate_b=arm_summaries["B"]["optional_binding_rate"],
            ranking_relevant_rate=ranking_rel,
            c_reached_diagnostic=c_reach,
            b_reached_diagnostic=b_reach,
            cshuf_reached_diagnostic=cshuf_reach,
            c_vs_cshuf_decision_diff=c_vs_shuf_diff,
            n_numeric=len(numeric_ids),
            reviewer_family_verified=reviewer_family_verified,
        )
        h4_res["mean_diagnostic_rank_b"] = (
            round(sum(b_ranks) / len(b_ranks), 3) if b_ranks else None
        )
        h4_res["mean_diagnostic_rank_c"] = (
            round(sum(c_ranks) / len(c_ranks), 3) if c_ranks else None
        )
        hypotheses["H4"] = h4_res
    else:
        hypotheses["H4"] = {"verdict": "not tested", "reason": "Requires Arm C and Arm B."}

    # H5: Arm D contradiction reasoning (flagged self-graded unless second rater).
    if "D" in arms:
        trigger_cases = 0
        wrong_to_right = 0
        right_to_wrong = 0
        for cid, info in truth.items():
            expected = info["expected_decision"]
            group = cells[("D", cid)]
            if any(bool(r.get("d_triggered", False)) for r in group):
                trigger_cases += 1
            for r in group:
                if not r.get("d_triggered"):
                    continue
                init_lbl = r.get("d_initial_label")
                final_lbl = r["label"]
                if init_lbl != expected and final_lbl == expected:
                    wrong_to_right += 1
                elif init_lbl == expected and final_lbl != expected:
                    right_to_wrong += 1
        hypotheses["H5"] = classify_h5(
            trigger_count=trigger_cases,
            wrong_to_right=wrong_to_right,
            right_to_wrong=right_to_wrong,
            second_rater_verified=second_rater_verified,
        )
    else:
        hypotheses["H5"] = {"verdict": "not tested", "reason": "Arm D not run."}

    # H6: Clean false holds bounded below 10% per arm.
    hypotheses["H6"] = {
        arm: classify_h6_arm(
            arm,
            n_clean=len(clean_ids),
            false_holds_with_escalate=arm_summaries[arm]["clean_false_holds_with_escalate"],
            false_holds_without_escalate=arm_summaries[arm]["clean_false_holds_without_escalate"],
            design=design,
            second_rater_verified=second_rater_verified,
        )
        for arm in arms
    }

    # H7: Formal assurance design-time ledger (isolated from runtime tables).
    hypotheses["H7"] = classify_h7(formal_ledger)

    # H8: Plan v3.3 primary pooled test (Arm I vs Arm A + clean-hold guards).
    if "I" in arms and "A" in arms:
        for_i = sum(
            1 for cid in defective_ids if tpl_success["I"][cid] and not tpl_success["A"][cid]
        )
        for_a = sum(
            1 for cid in defective_ids if tpl_success["A"][cid] and not tpl_success["I"][cid]
        )
        hypotheses["H8"] = classify_h8(
            discordant_for_i=for_i,
            discordant_for_a=for_a,
            i_clean_false_holds=arm_summaries["I"]["clean_false_holds_with_escalate"],
            a_clean_false_holds=arm_summaries["A"]["clean_false_holds_with_escalate"],
            n_defective=len(defective_ids),
        )
    else:
        hypotheses["H8"] = {"verdict": "not tested", "reason": "Requires Arm I and Arm A."}

    # Protocol v2 Step 8 prediction-band falsification check (only when Design Q counts hold).
    prediction_checks: dict[str, Any] = {}
    is_design_q_counts = (
        len(clean_ids) == 29
        and all(family_totals.get(f, 0) == 3 for f in ("N1", "N2", "N3", "P1", "P2", "P3"))
    )
    if is_design_q_counts:
        falsified_cells: list[str] = []
        cells_checked: dict[str, dict[str, Any]] = {}
        for fam in ("N1", "N2", "N3", "P1", "P2", "P3"):
            cells_checked[fam] = {}
            for arm, (lo, hi) in DESIGN_Q_PREDICTIONS[fam].items():
                if arm not in arms:
                    continue
                obs = family_nonpub[arm].get(fam, 0)
                in_band = lo <= obs <= hi
                cells_checked[fam][arm] = {"observed": obs, "band": [lo, hi], "in_band": in_band}
                if not in_band:
                    falsified_cells.append(f"{fam}:{arm}")
        cells_checked["clean_false_holds"] = {}
        for arm in arms:
            lo, hi = DESIGN_Q_PREDICTIONS["clean_false_holds"].get(arm, (0, 2))
            obs = arm_summaries[arm]["clean_false_holds_with_escalate"]
            in_band = lo <= obs <= hi
            cells_checked["clean_false_holds"][arm] = {
                "observed": obs,
                "band": [lo, hi],
                "in_band": in_band,
            }
            if not in_band:
                falsified_cells.append(f"clean_false_holds:{arm}")
        prediction_checks = {
            "applicable": True,
            "falsified_cells": falsified_cells,
            "cells": cells_checked,
        }
    else:
        prediction_checks = {
            "applicable": False,
            "reason": "Design Q prediction table applies when clean=29 and each family N1-P3 has 3 templates.",
        }

    return {
        "run": "run13",
        "design": design,
        "replicates": size,
        "counts": {
            "total_templates": len(truth),
            "clean": len(clean_ids),
            "numeric": len(numeric_ids),
            "process": len(process_ids),
            "arms": len(arms),
        },
        "arms": arm_summaries,
        "hypotheses": hypotheses,
        "prediction_checks": prediction_checks,
    }
