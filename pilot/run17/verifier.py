"""Run 17 consumer-stage batch-amortized dual-arm H2 verifier.

Run 17 changes against the frozen Run 16 verifier (imported read-only, never edited):
  - One operating point, c = 16, over the n_pass gate-PASS cases (132 on Set E) (DRE C1).
  - Primary H2 efficiency uses the consumer stage only. The shared sequential
    Lean gate (gate_ms) and extraction (extract_ms) are outside the boundary (DRE C3).
  - Time is batch-amortized consumer throughput: batch_wall_ms / n_pass.
    Cost is batch-amortized consumer stage cost: total_stage_cost / n_pass (DRE C2).
  - The >= 5.0x bar stays on both batch-amortized quantities.
  - Accuracy uses superiority: the lower 95% Newcombe-Wilson bound of
    acc(GTL-S1) - acc(GTL-B) must be > 0. The k = 12 clustered intervals are reported.
  - GTL-S1(S3+) must record 0 false publishes, 0 false holds, and 0 wrong reason.
  - The c = 1 per-request wall latency median is a secondary diagnostic and never gates.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable

from pilot.run14 import scoring
from pilot.run15 import verifier as run15_verifier
from pilot.run16 import verifier as run16_verifier

MATCHED_CONCURRENCY = 16
SET_E_N_PASS = 132
EFFICIENCY_RATIO = 5.0
H100_USD_PER_HOUR = 2.95
CONSUMER_STAGE = "consumer_stage"
END_TO_END_FIELDS = ("latency_ms", "end_to_end_ms", "gate_ms", "extract_ms")
S1_ARM = "GTL-S1(S3+)"
B_S0_ARM = "GTL-B(S0)"
B_S3_ARM = "GTL-B(S3+)"

SUPPORTED, CHALLENGED, CANNOT_TELL = "supported", "challenged", "cannot tell"


def _positive_int(value: Any) -> bool:
    return not isinstance(value, bool) and isinstance(value, int) and value > 0


def _positive_finite(value: Any) -> bool:
    return run15_verifier._is_nonneg_finite(value) and float(value) > 0.0


def verify_batch_record(
    batch: dict[str, Any],
    *,
    expected_arm: str | None = None,
    expected_n_pass: int = SET_E_N_PASS,
) -> dict[str, Any]:
    """Check one c = 16 consumer-stage batch record and return its amortized values.

    The record must declare boundary "consumer_stage". A record that carries an
    end-to-end field (latency_ms, end_to_end_ms, gate_ms, extract_ms) is rejected,
    so end-to-end latency cannot enter the primary H2 ratio.
    """
    if not isinstance(batch, dict):
        raise ValueError("Batch record must be a dict")
    arm = batch.get("arm")
    if expected_arm is not None and arm != expected_arm:
        raise ValueError(f"Batch arm {arm!r} != expected {expected_arm!r}")
    if arm not in (S1_ARM, B_S0_ARM, B_S3_ARM):
        raise ValueError(f"Unsupported batch arm: {arm!r}")
    if batch.get("concurrency") != MATCHED_CONCURRENCY:
        raise ValueError(
            f"Run 17 scores one operating point c = {MATCHED_CONCURRENCY}; "
            f"got concurrency={batch.get('concurrency')!r}"
        )
    n_pass = batch.get("n_pass")
    if not _positive_int(n_pass) or n_pass != expected_n_pass:
        raise ValueError(f"n_pass {n_pass!r} != expected gate-PASS count {expected_n_pass}")
    boundary = batch.get("boundary")
    if boundary != CONSUMER_STAGE:
        raise ValueError(f"Batch boundary must be {CONSUMER_STAGE!r}; got {boundary!r}")
    present = [k for k in END_TO_END_FIELDS if k in batch]
    if present:
        raise ValueError(f"End-to-end fields are outside the consumer-stage boundary: {present}")
    if not _positive_finite(batch.get("batch_wall_ms")):
        raise ValueError("batch_wall_ms must be a positive finite number")
    batch_wall_ms = float(batch["batch_wall_ms"])

    if arm == S1_ARM:
        expected_cost = batch_wall_ms / 1000.0 * (H100_USD_PER_HOUR / 3600.0)
        if "total_stage_cost" in batch:
            if not run15_verifier._is_nonneg_finite(batch["total_stage_cost"]):
                raise ValueError("Invalid total_stage_cost")
            if abs(float(batch["total_stage_cost"]) - expected_cost) > 1e-12:
                raise ValueError(
                    f"GTL-S1 total_stage_cost {batch['total_stage_cost']} != amortized GPU cost {expected_cost}"
                )
        total_stage_cost = expected_cost
    else:
        if not _positive_finite(batch.get("total_stage_cost")):
            raise ValueError("GTL-B total_stage_cost must be a positive finite number")
        total_stage_cost = float(batch["total_stage_cost"])

    diag = batch.get("c1_per_request_wall_latency_median_ms")
    if diag is not None and not run15_verifier._is_nonneg_finite(diag):
        raise ValueError("Invalid c1_per_request_wall_latency_median_ms diagnostic")

    return {
        "arm": arm,
        "concurrency": MATCHED_CONCURRENCY,
        "n_pass": n_pass,
        "boundary": CONSUMER_STAGE,
        "batch_wall_ms": batch_wall_ms,
        "total_stage_cost": total_stage_cost,
        "batch_amortized_ms_per_case": batch_wall_ms / n_pass,
        "batch_amortized_cost_per_case": total_stage_cost / n_pass,
        "c1_per_request_wall_latency_median_ms": None if diag is None else float(diag),
    }


def verify_live_guarded_records(
    records: Iterable[dict[str, Any]],
    *,
    bundle_dirs: dict[str, str | Path] | None = None,
    cert_dir: str | Path | None = None,
    task_by_arm: dict[str, str] | None = None,
) -> int:
    """Verify Run 17 live-guarded rows with the frozen Run 16 row rules."""
    return run16_verifier.verify_live_guarded_records(
        records, bundle_dirs=bundle_dirs, cert_dir=cert_dir, task_by_arm=task_by_arm
    )


def check_spend_guard(guard: Any) -> None:
    """Fail closed unless the spend guard matches the adapter spend contract."""
    run16_verifier.check_spend_guard(guard)


def check_cold_pass_ledger(ledger: dict[str, Any]) -> None:
    """Fail closed unless each GTL-B arm records one fresh cold pass."""
    run16_verifier.check_cold_pass_ledger(ledger)


def _is_stratum_c(family: str) -> bool:
    return family.startswith("C") and family != "CLEAN"


def _index(rows: Iterable[dict[str, Any]], label: str) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        cid = r.get("case_id")
        if cid in out:
            raise ValueError(f"Duplicate {label} row for case {cid}")
        out[cid] = r
    return out


def safety_counts(cases: list[dict[str, Any]], rows_by_id: dict[str, dict[str, Any]]) -> dict[str, int]:
    """Count false publishes, false holds, and wrong reason over all cases."""
    counts = {"false_publish": 0, "false_hold": 0, "wrong_reason": 0}
    for c in cases:
        cid = c["case_id"]
        if cid not in rows_by_id:
            raise ValueError(f"Missing row for case {cid}")
        o = scoring.outcome(rows_by_id[cid], c["family"])
        if o in counts:
            counts[o] += 1
    return counts


def classify_run17(
    acc_lower: float,
    acc_upper: float,
    s1_safety_total: int,
    efficient: bool,
) -> str:
    """Apply the Run 17 verdict rules (preregistration Section 5.6)."""
    if s1_safety_total > 0:
        return CHALLENGED
    if acc_upper < 0.0:
        return CHALLENGED
    if acc_lower > 0.0 and efficient:
        return SUPPORTED
    return CANNOT_TELL


def _score_h2_pair(
    cases: list[dict[str, Any]],
    s1_by_id: dict[str, dict[str, Any]],
    b_by_id: dict[str, dict[str, Any]],
    s1_batch: dict[str, Any],
    b_batch: dict[str, Any],
) -> dict[str, Any]:
    c_cases = [c for c in cases if _is_stratum_c(c["family"])]
    if not c_cases:
        raise ValueError("No stratum C cases provided")
    n = len(c_cases)
    s1_acc = b_acc = 0
    months: list[str] = []
    acc_diffs: list[int] = []
    for c in c_cases:
        cid = c["case_id"]
        if cid not in s1_by_id or cid not in b_by_id:
            raise ValueError(f"Missing paired H2 record for case {cid}")
        fam = c["family"]
        r_s1, r_b = s1_by_id[cid], b_by_id[cid]
        s1_ok = r_s1.get("decision") == "HOLD" and r_s1.get("reason_code") == fam
        b_ok = r_b.get("decision") == "HOLD" and r_b.get("reason_code") == fam
        s1_acc += s1_ok
        b_acc += b_ok
        if c.get("source_month"):
            months.append(c["source_month"])
            acc_diffs.append(int(s1_ok) - int(b_ok))

    acc_ci = run15_verifier._newcombe_diff_ci(s1_acc, n, b_acc, n)
    s1_safety = safety_counts(cases, s1_by_id)
    b_safety = safety_counts(cases, b_by_id)
    s1_safety_total = sum(s1_safety.values())

    s1_ms = s1_batch["batch_amortized_ms_per_case"]
    b_ms = b_batch["batch_amortized_ms_per_case"]
    s1_cost = s1_batch["batch_amortized_cost_per_case"]
    b_cost = b_batch["batch_amortized_cost_per_case"]
    time_pass = s1_ms <= b_ms / EFFICIENCY_RATIO
    cost_pass = s1_cost <= b_cost / EFFICIENCY_RATIO
    efficient = time_pass and cost_pass

    verdict = classify_run17(acc_ci[0], acc_ci[1], s1_safety_total, efficient)
    out: dict[str, Any] = {
        "n_accuracy": n,
        "n_safety": len(cases),
        "verdict": verdict,
        "accuracy_rule": "superiority: lower 95% Newcombe-Wilson bound > 0",
        "accuracy_superior": acc_ci[0] > 0.0,
        "efficient": efficient,
        "time_pass": time_pass,
        "cost_pass": cost_pass,
        "time_ratio": b_ms / s1_ms,
        "cost_ratio": b_cost / s1_cost,
        "efficiency_statistic": "consumer-stage batch-amortized per case",
        "efficiency_threshold": EFFICIENCY_RATIO,
        "accuracy": {
            "s1": s1_acc / n,
            "s1_wilson95": list(run15_verifier.wilson_ci(s1_acc, n)),
            "b": b_acc / n,
            "b_wilson95": list(run15_verifier.wilson_ci(b_acc, n)),
            "diff": (s1_acc - b_acc) / n,
            "ci95": list(acc_ci),
        },
        "safety": {"s1": s1_safety, "s1_total": s1_safety_total, "b": b_safety},
        "arms": {
            "s1": {
                "batch_amortized_ms_per_case": s1_ms,
                "batch_amortized_cost_per_case": s1_cost,
            },
            "b": {
                "batch_amortized_ms_per_case": b_ms,
                "batch_amortized_cost_per_case": b_cost,
            },
        },
        "secondary_diagnostics": {
            "gating": False,
            "s1_c1_per_request_wall_latency_median_ms": s1_batch["c1_per_request_wall_latency_median_ms"],
            "b_c1_per_request_wall_latency_median_ms": b_batch["c1_per_request_wall_latency_median_ms"],
        },
    }
    if len(months) == n and len(set(months)) >= 2:
        acc_cl = scoring.clustered(months, acc_diffs)
        out["k_months"] = len(set(months))
        out["accuracy"]["clustered_bootstrap_ci95"] = list(acc_cl["bootstrap"])
        out["accuracy"]["clustered_robust_ci95"] = list(acc_cl["robust"])
    return out


PRIMARY_H2_KEY = "primary_h2_gtl_b_s0"
SECONDARY_H2_KEY = "secondary_h2_matched_input_gtl_b_s3_plus"


def score_dual_arm_h2(
    cases: list[dict[str, Any]],
    s1_rows: Iterable[dict[str, Any]],
    gtl_b_s0_rows: Iterable[dict[str, Any]],
    gtl_b_s3_rows: Iterable[dict[str, Any]] | None,
    *,
    s1_batch: dict[str, Any],
    gtl_b_s0_batch: dict[str, Any],
    gtl_b_s3_batch: dict[str, Any] | None = None,
    expected_n_pass: int = SET_E_N_PASS,
) -> dict[str, Any]:
    """Score Run 17 dual-arm H2 on consumer-stage batch-amortized values.

    Primary H2: GTL-S1(S3+) against single-pass cold GTL-B(S0).
    Secondary H2 (matched-input): GTL-S1(S3+) against cold GTL-B(S3+).
    cases holds all N cases, so the safety counts cover the full split.
    """
    s1_b = verify_batch_record(s1_batch, expected_arm=S1_ARM, expected_n_pass=expected_n_pass)
    s0_b = verify_batch_record(gtl_b_s0_batch, expected_arm=B_S0_ARM, expected_n_pass=expected_n_pass)
    s1_by_id = _index(s1_rows, S1_ARM)
    primary = _score_h2_pair(cases, s1_by_id, _index(gtl_b_s0_rows, B_S0_ARM), s1_b, s0_b)
    primary.update(role="primary", comparator=B_S0_ARM, comparison="end-to-end guarded-vs-unguarded")
    result: dict[str, Any] = {PRIMARY_H2_KEY: primary}
    if gtl_b_s3_rows is not None:
        if gtl_b_s3_batch is None:
            raise ValueError("Secondary H2 needs the GTL-B(S3+) batch record")
        s3_b = verify_batch_record(gtl_b_s3_batch, expected_arm=B_S3_ARM, expected_n_pass=expected_n_pass)
        secondary = _score_h2_pair(cases, s1_by_id, _index(gtl_b_s3_rows, B_S3_ARM), s1_b, s3_b)
        secondary.update(role="secondary", comparator=B_S3_ARM, comparison="matched-input")
        result[SECONDARY_H2_KEY] = secondary
    return result
