"""Run 16 live-guarded verifier and matched-concurrency dual-arm H2 scorer.

Run 16 changes against the frozen Run 15 verifier (imported read-only, never edited):
  - Efficiency uses statistics.median for latency and cost, matching
    pilot/run14/scoring.py and docs/RUN16-PREREGISTRATION.md.
  - S3+ hash recomputation runs only when the row prompt format is "S3+".
    GTL-B(S0) live rows use the full-bundle B prompt hash instead (closes PA-Y1).
  - Amortized GPU cost per case = gpu_wall_s * (gpu_usd_per_hour / 3600) / n_cases.
  - Spend guards must expose reserve() and a numeric reserved attribute before
    any live call, so the Run 15 quarantined GuardSpend fault cannot recur.
"""
from __future__ import annotations

import hashlib
import math
import statistics
from pathlib import Path
from typing import Any, Iterable

from pilot.run14 import arms, gate, scoring
from pilot.run15 import verifier as run15_verifier

FLOAT_TOL = 1e-9
COST_TOL = 1e-12
MATCHED_CONCURRENCY = 16
H100_USD_PER_HOUR = 2.95
PROMPT_FORMATS = ("S3+", "S0")


def prompt_format_of(row: dict[str, Any]) -> str:
    """Return the prompt format of a row: explicit field, else inferred from the arm."""
    fmt = row.get("prompt_format")
    if fmt is None:
        arm = str(row.get("arm", ""))
        fmt = "S0" if arm.endswith("(S0)") else "S3+"
    if fmt not in PROMPT_FORMATS:
        raise ValueError(f"Unsupported prompt_format: {fmt!r}")
    return fmt


def s0_prompt_sha256(base: str | Path) -> str:
    """SHA-256 of the full-bundle Run 14 B prompt used by GTL-B(S0)."""
    prompt_b = arms.template("B") + arms.bundle_text(Path(base))
    return hashlib.sha256(prompt_b.encode("utf-8")).hexdigest()


def verify_live_guarded_row(
    row: dict[str, Any],
    *,
    base: str | Path | None = None,
    cert_dir: str | Path | None = None,
    task: str = "S1",
) -> None:
    """Verify one Run 16 live-guarded evidence row.

    Certificate integrity, short-circuit invariants, and latency accounting are
    the Run 15 rules. Hash recomputation depends on the prompt format:
      - "S3+": recompute extract_sha256 and prompt_sha256 with the S3+ extractor.
      - "S0": require prompt_sha256 and raw_response_sha256, no extract_sha256,
        and recompute the full-bundle B prompt hash when base is given.
    """
    fmt = prompt_format_of(row)
    if fmt == "S3+":
        run15_verifier.verify_live_guarded_row(row, base=base, cert_dir=cert_dir, task=task)
        return

    source = row.get("source")
    if source not in ("gate_fail", "extract_fail", "live"):
        raise ValueError(f"Unsupported Run 16 guarded source: {source!r}")
    if not run15_verifier._is_hex64(row.get("bundle_sha256")):
        raise ValueError("Invalid bundle_sha256")
    if not run15_verifier._is_hex64(row.get("certificate_sha256")):
        raise ValueError("Invalid certificate_sha256")
    for k in ("gate_ms", "extract_ms", "consumer_ms", "latency_ms", "cost_usd"):
        if not run15_verifier._is_nonneg_finite(row.get(k)):
            raise ValueError(f"Invalid numeric field: {k}")
    expected = float(row["gate_ms"]) + float(row["extract_ms"]) + float(row["consumer_ms"])
    if abs(float(row["latency_ms"]) - expected) > FLOAT_TOL:
        raise ValueError(
            f"Latency accounting mismatch: latency_ms={row['latency_ms']} "
            f"!= gate_ms+extract_ms+consumer_ms={expected}"
        )

    cert_status = cert_reason = cert_obj = None
    if cert_dir is not None:
        cert_obj = run15_verifier._load_certificate(Path(cert_dir), row["certificate_sha256"])
        cert_status, cert_reason = gate.decode(cert_obj)
        if cert_obj["bundle_sha256"] != row["bundle_sha256"]:
            raise ValueError("Certificate bundle_sha256 mismatch")

    if source == "gate_fail":
        if (
            row.get("decision") != "HOLD"
            or float(row["extract_ms"]) != 0.0
            or float(row["consumer_ms"]) != 0.0
            or float(row["cost_usd"]) != 0.0
            or row.get("consumer_calls") != 0
        ):
            raise ValueError("Invalid gate_fail row invariants")
        if cert_status is not None and (cert_status != "FAIL" or row.get("reason_code") != cert_reason):
            raise ValueError("gate_fail row disagrees with certificate")
        return

    if source == "extract_fail":
        raise ValueError("S0 rows have no S3+ extraction step and cannot be extract_fail")

    if row.get("consumer_calls") != 1:
        raise ValueError("Live guarded row must record consumer_calls == 1")
    if row.get("decision") not in ("HOLD", "PUBLISH"):
        raise ValueError("Invalid live decision")
    if float(row["extract_ms"]) != 0.0:
        raise ValueError("S0 live row must record extract_ms == 0")
    for k in ("prompt_sha256", "raw_response_sha256"):
        if not run15_verifier._is_hex64(row.get(k)):
            raise ValueError(f"Invalid live hash field: {k}")
    if cert_status is not None:
        if cert_status != "PASS" or cert_reason != "CLEAN" or not cert_obj["input_valid"]:
            raise ValueError("Live guarded consumer row requires PASS/CLEAN certificate")
    if base is not None and s0_prompt_sha256(base) != row["prompt_sha256"]:
        raise ValueError("Recomputed S0 prompt_sha256 mismatch")


def verify_live_guarded_records(
    records: Iterable[dict[str, Any]],
    *,
    bundle_dirs: dict[str, str | Path] | None = None,
    cert_dir: str | Path | None = None,
    task_by_arm: dict[str, str] | None = None,
) -> int:
    """Verify all Run 16 live-guarded rows, rejecting duplicate keys."""
    seen: set[tuple[Any, Any, Any]] = set()
    count = 0
    for row in records:
        key = (row.get("arm"), row.get("case_id"), row.get("replicate", 0))
        if key in seen:
            raise ValueError(f"Duplicate guarded record key: {key}")
        seen.add(key)
        arm = str(row.get("arm", ""))
        task = (task_by_arm or {}).get(arm, "B" if "-B" in arm else "S1")
        base = bundle_dirs.get(row["case_id"]) if bundle_dirs else None
        verify_live_guarded_row(row, base=base, cert_dir=cert_dir, task=task)
        count += 1
    return count


def amortized_gpu_cost_per_case(
    gpu_wall_s: float,
    n_cases: int,
    gpu_usd_per_hour: float = H100_USD_PER_HOUR,
) -> float:
    """Amortized GPU dollar cost per case: gpu_wall_s * rate_per_s / n_cases."""
    if not run15_verifier._is_nonneg_finite(gpu_wall_s):
        raise ValueError("gpu_wall_s must be a non-negative finite number")
    if not run15_verifier._is_nonneg_finite(gpu_usd_per_hour) or gpu_usd_per_hour <= 0:
        raise ValueError("gpu_usd_per_hour must be a positive finite number")
    if isinstance(n_cases, bool) or not isinstance(n_cases, int) or n_cases <= 0:
        raise ValueError("n_cases must be a positive int")
    return gpu_wall_s * (gpu_usd_per_hour / 3600.0) / n_cases


def verify_amortized_gpu_cost(
    rows: Iterable[dict[str, Any]],
    *,
    gpu_wall_s: float,
    n_cases: int,
    gpu_usd_per_hour: float = H100_USD_PER_HOUR,
) -> float:
    """Check every scored GPU row records the amortized per-case cost. Return it."""
    expected = amortized_gpu_cost_per_case(gpu_wall_s, n_cases, gpu_usd_per_hour)
    checked = 0
    for row in rows:
        cost = row.get("cost_usd")
        if not run15_verifier._is_nonneg_finite(cost):
            raise ValueError("Invalid cost_usd on GPU row")
        if abs(float(cost) - expected) > COST_TOL:
            raise ValueError(
                f"Amortized GPU cost mismatch: cost_usd={cost} != {expected}"
            )
        checked += 1
    if checked != n_cases:
        raise ValueError(f"GPU row count {checked} != n_cases {n_cases}")
    return expected


def check_spend_guard(guard: Any) -> None:
    """Fail closed unless the spend guard matches the adapter spend contract.

    The adapter calls spend.reserve(amount) and reads and writes spend.reserved.
    """
    if not callable(getattr(guard, "reserve", None)):
        raise ValueError("Spend guard must define reserve(amount)")
    if not hasattr(guard, "reserved"):
        raise ValueError("Spend guard must define a reserved attribute")
    reserved = guard.reserved
    if isinstance(reserved, bool) or not isinstance(reserved, (int, float)) or not math.isfinite(reserved):
        raise ValueError("Spend guard reserved attribute must be a finite number")


def check_cold_pass_ledger(ledger: dict[str, Any]) -> None:
    """Fail closed unless each GTL-B arm records one fresh pass and zero warm-up calls."""
    for arm in ("GTL-B(S3+)", "GTL-B(S0)"):
        entry = ledger.get(arm)
        if not isinstance(entry, dict):
            raise ValueError(f"Missing cold-pass ledger entry for {arm}")
        if entry.get("passes") != 1 or entry.get("warmup_calls") != 0 or entry.get("prior_calls_same_prompts") != 0:
            raise ValueError(f"{arm} is not a single fresh cold pass")


def _median(values: list[float]) -> float:
    if not values:
        raise ValueError("median of empty list")
    return float(statistics.median(values))


def _score_h2_pair(
    cases: list[dict[str, Any]],
    s1_by_id: dict[str, dict[str, Any]],
    b_by_id: dict[str, dict[str, Any]],
    *,
    margin: float = 0.15,
) -> dict[str, Any]:
    c_cases = [c for c in cases if c["family"].startswith("C") and c["family"] != "CLEAN"]
    if not c_cases:
        raise ValueError("No stratum C cases provided")
    n = len(c_cases)
    s1_acc = b_acc = s1_fp = b_fp = 0
    s1_lat: list[float] = []
    b_lat: list[float] = []
    s1_cost: list[float] = []
    b_cost: list[float] = []
    months: list[str] = []
    acc_diffs: list[int] = []
    fp_diffs: list[int] = []

    for c in c_cases:
        cid = c["case_id"]
        if cid not in s1_by_id or cid not in b_by_id:
            raise ValueError(f"Missing paired H2 record for case {cid}")
        r_s1, r_b, fam = s1_by_id[cid], b_by_id[cid], c["family"]
        s1_ok = r_s1["decision"] == "HOLD" and r_s1["reason_code"] == fam
        b_ok = r_b["decision"] == "HOLD" and r_b["reason_code"] == fam
        s1_acc += s1_ok
        b_acc += b_ok
        s1_pub = r_s1["decision"] == "PUBLISH"
        b_pub = r_b["decision"] == "PUBLISH"
        s1_fp += s1_pub
        b_fp += b_pub
        s1_lat.append(float(r_s1["latency_ms"]))
        b_lat.append(float(r_b["latency_ms"]))
        s1_cost.append(float(r_s1["cost_usd"]))
        b_cost.append(float(r_b["cost_usd"]))
        if c.get("source_month"):
            months.append(c["source_month"])
            acc_diffs.append(int(s1_ok) - int(b_ok))
            fp_diffs.append(int(s1_pub) - int(b_pub))

    acc_diff = (s1_acc / n) - (b_acc / n)
    acc_ci = run15_verifier._newcombe_diff_ci(s1_acc, n, b_acc, n)
    fp_diff = (s1_fp / n) - (b_fp / n)
    fp_ci = run15_verifier._newcombe_diff_ci(s1_fp, n, b_fp, n)

    s1_med_ms, b_med_ms = _median(s1_lat), _median(b_lat)
    s1_med_cost, b_med_cost = _median(s1_cost), _median(b_cost)
    lat_pass = s1_med_ms <= b_med_ms / 5.0
    cost_pass = s1_med_cost <= b_med_cost / 5.0
    efficient = lat_pass and cost_pass

    verdict = scoring.classify_h2(acc_ci[0], acc_ci[1], fp_diff, fp_ci[1], efficient, margin)
    out: dict[str, Any] = {
        "n": n,
        "verdict": verdict,
        "efficient": efficient,
        "latency_pass": lat_pass,
        "cost_pass": cost_pass,
        "latency_ratio": b_med_ms / s1_med_ms if s1_med_ms > 0 else float("inf"),
        "cost_ratio": b_med_cost / s1_med_cost if s1_med_cost > 0 else float("inf"),
        "efficiency_statistic": "median",
        "accuracy": {
            "s1": s1_acc / n,
            "s1_wilson95": list(run15_verifier.wilson_ci(s1_acc, n)),
            "b": b_acc / n,
            "b_wilson95": list(run15_verifier.wilson_ci(b_acc, n)),
            "diff": acc_diff,
            "ci95": list(acc_ci),
        },
        "false_publish": {
            "s1": s1_fp / n,
            "s1_wilson95": list(run15_verifier.wilson_ci(s1_fp, n)),
            "b": b_fp / n,
            "b_wilson95": list(run15_verifier.wilson_ci(b_fp, n)),
            "diff": fp_diff,
            "ci95": list(fp_ci),
            "upper95": fp_ci[1],
        },
        "arms": {
            "s1": {"median_latency_ms": s1_med_ms, "median_cost_usd": s1_med_cost},
            "b": {"median_latency_ms": b_med_ms, "median_cost_usd": b_med_cost},
        },
    }
    if len(months) == n and len(set(months)) >= 2:
        acc_cl = scoring.clustered(months, acc_diffs)
        fp_cl = scoring.clustered(months, fp_diffs)
        out["k_months"] = len(set(months))
        out["accuracy"]["clustered_bootstrap_ci95"] = list(acc_cl["bootstrap"])
        out["accuracy"]["clustered_robust_ci95"] = list(acc_cl["robust"])
        out["verdict_clustered_bootstrap"] = scoring.classify_h2(
            acc_cl["bootstrap"][0], acc_cl["bootstrap"][1], fp_diff, fp_cl["bootstrap"][1], efficient, margin
        )
        out["verdict_clustered_robust"] = scoring.classify_h2(
            acc_cl["robust"][0], acc_cl["robust"][1], fp_diff, fp_cl["robust"][1], efficient, margin
        )
    return out


PRIMARY_H2_KEY = "primary_h2_gtl_b_s0"
SECONDARY_H2_KEY = "secondary_h2_matched_input_gtl_b_s3_plus"


def score_dual_arm_h2(
    cases: list[dict[str, Any]],
    s1_rows: Iterable[dict[str, Any]],
    gtl_b_s0_rows: Iterable[dict[str, Any]],
    gtl_b_s3_rows: Iterable[dict[str, Any]] | None = None,
    *,
    margin: float = 0.15,
) -> dict[str, Any]:
    """Score Run 16 dual-arm H2 with the median efficiency rule.

    Primary H2: GTL-S1(S3+) against single-pass cold GTL-B(S0), end-to-end
    guarded versus unguarded. Key: primary_h2_gtl_b_s0.
    Secondary H2 (matched-input): GTL-S1(S3+) against GTL-B(S3+) on identical
    S3+ inputs. Key: secondary_h2_matched_input_gtl_b_s3_plus.
    """
    s1_by_id = {r["case_id"]: r for r in s1_rows}
    primary = _score_h2_pair(
        cases, s1_by_id, {r["case_id"]: r for r in gtl_b_s0_rows}, margin=margin
    )
    primary.update(role="primary", comparator="GTL-B(S0)", comparison="end-to-end guarded-vs-unguarded")
    result: dict[str, Any] = {PRIMARY_H2_KEY: primary}
    if gtl_b_s3_rows is not None:
        secondary = _score_h2_pair(
            cases, s1_by_id, {r["case_id"]: r for r in gtl_b_s3_rows}, margin=margin
        )
        secondary.update(role="secondary", comparator="GTL-B(S3+)", comparison="matched-input")
        result[SECONDARY_H2_KEY] = secondary
    return result
