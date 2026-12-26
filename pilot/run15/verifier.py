"""Run 15 live-guarded verifier contract and dual-arm H2 scorer."""
from __future__ import annotations

import json
import math
import re
import statistics
from pathlib import Path
from typing import Any, Iterable

from pilot.run14 import gate, scoring
from pilot.run14.corpus import file_sha256
from . import s3_plus

HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
FLOAT_TOL = 1e-9
Z_95 = 1.959963984540054


def _is_hex64(value: Any) -> bool:
    return isinstance(value, str) and bool(HEX64_RE.fullmatch(value))


def _is_nonneg_finite(value: Any) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(value)
        and value >= 0.0
    )


def _load_certificate(cert_dir: Path, cert_sha: str) -> dict[str, Any]:
    if not _is_hex64(cert_sha):
        raise ValueError("Invalid certificate_sha256")
    cert_path = cert_dir / f"{cert_sha}.json"
    if not cert_path.is_file():
        raise ValueError(f"Missing stored certificate: {cert_sha}")
    if file_sha256(cert_path) != cert_sha:
        raise ValueError(f"Stored certificate SHA-256 mismatch: {cert_sha}")
    return json.loads(cert_path.read_text(encoding="utf-8"))


def verify_live_guarded_row(
    row: dict[str, Any],
    *,
    base: str | Path | None = None,
    cert_dir: str | Path | None = None,
    task: str = "S1",
) -> None:
    """Verify one Run 15 live-guarded evidence row.

    Replaces Run 14's cache-hit prompt_sha256 parity rule with:
      - Gate certificate integrity check (when cert_dir is provided)
      - Short-circuit invariant on gate_fail and extract_fail (0 consumer calls)
      - Deterministic extract_sha256 and prompt_sha256 recomputation on live rows
      - Exact latency accounting: latency_ms == gate_ms + extract_ms + consumer_ms
    """
    source = row.get("source")
    if source not in ("gate_fail", "extract_fail", "live"):
        raise ValueError(f"Unsupported Run 15 guarded source: {source!r}")

    if not _is_hex64(row.get("bundle_sha256")):
        raise ValueError("Invalid bundle_sha256")
    if not _is_hex64(row.get("certificate_sha256")):
        raise ValueError("Invalid certificate_sha256")

    for k in ("gate_ms", "extract_ms", "consumer_ms", "latency_ms", "cost_usd"):
        if not _is_nonneg_finite(row.get(k)):
            raise ValueError(f"Invalid numeric field: {k}")

    expected_latency = float(row["gate_ms"]) + float(row["extract_ms"]) + float(row["consumer_ms"])
    if abs(float(row["latency_ms"]) - expected_latency) > FLOAT_TOL:
        raise ValueError(
            f"Latency accounting mismatch: latency_ms={row['latency_ms']} "
            f"!= gate_ms+extract_ms+consumer_ms={expected_latency}"
        )

    cert_status = None
    cert_reason = None
    cert_obj = None
    if cert_dir is not None:
        cert_obj = _load_certificate(Path(cert_dir), row["certificate_sha256"])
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
        if cert_status is not None:
            if cert_status != "FAIL" or row.get("reason_code") != cert_reason:
                raise ValueError("gate_fail row disagrees with certificate")
        return

    if source == "extract_fail":
        if (
            row.get("decision") != "HOLD"
            or row.get("reason_code") != "FORMAT"
            or float(row["consumer_ms"]) != 0.0
            or float(row["cost_usd"]) != 0.0
            or row.get("consumer_calls") != 0
        ):
            raise ValueError("Invalid extract_fail row invariants")
        if cert_status is not None:
            if cert_status != "PASS" or cert_reason != "CLEAN" or not cert_obj["input_valid"]:
                raise ValueError("extract_fail row requires PASS/CLEAN certificate")
        return

    # source == "live"
    if row.get("consumer_calls") != 1:
        raise ValueError("Live guarded row must record consumer_calls == 1")
    if row.get("decision") not in ("HOLD", "PUBLISH"):
        raise ValueError("Invalid live decision")
    for k in ("extract_sha256", "prompt_sha256", "raw_response_sha256"):
        if not _is_hex64(row.get(k)):
            raise ValueError(f"Invalid live hash field: {k}")

    if cert_status is not None:
        if cert_status != "PASS" or cert_reason != "CLEAN" or not cert_obj["input_valid"]:
            raise ValueError("Live guarded consumer row requires PASS/CLEAN certificate")

    if base is not None:
        recomputed = s3_plus.extract_s3_plus(
            base,
            task=task,
            expected_bundle_sha256=row["bundle_sha256"],
        )
        if recomputed["extract_sha256"] != row["extract_sha256"]:
            raise ValueError("Recomputed extract_sha256 mismatch")
        if recomputed["prompt_sha256"] != row["prompt_sha256"]:
            raise ValueError("Recomputed prompt_sha256 mismatch")


def verify_live_guarded_records(
    records: Iterable[dict[str, Any]],
    *,
    bundle_dirs: dict[str, str | Path] | None = None,
    cert_dir: str | Path | None = None,
    task_by_arm: dict[str, str] | None = None,
) -> int:
    """Verify all Run 15 live-guarded rows, rejecting duplicate keys."""
    seen: set[tuple[Any, Any, Any]] = set()
    count = 0
    for row in records:
        key = (row.get("arm"), row.get("case_id"), row.get("replicate", 0))
        if key in seen:
            raise ValueError(f"Duplicate guarded record key: {key}")
        seen.add(key)
        arm = row.get("arm", "")
        task = (task_by_arm or {}).get(arm, "B" if str(arm).endswith("-B") else "S1")
        base = bundle_dirs.get(row["case_id"]) if bundle_dirs else None
        verify_live_guarded_row(row, base=base, cert_dir=cert_dir, task=task)
        count += 1
    return count


def wilson_ci(successes: int, n: int, z: float = Z_95) -> tuple[float, float]:
    """Two-sided 95% Wilson score confidence interval for a proportion."""
    if n <= 0:
        raise ValueError("n must be positive")
    phat = successes / n
    denom = 1.0 + z * z / n
    center = (phat + z * z / (2.0 * n)) / denom
    half = z * math.sqrt(phat * (1.0 - phat) / n + z * z / (4.0 * n * n)) / denom
    return max(0.0, center - half), min(1.0, center + half)


def _newcombe_diff_ci(k1: int, n1: int, k2: int, n2: int, z: float = Z_95) -> tuple[float, float]:
    """Newcombe-Wilson 95% CI for p1 - p2."""
    l1, u1 = wilson_ci(k1, n1, z)
    l2, u2 = wilson_ci(k2, n2, z)
    p1 = k1 / n1
    p2 = k2 / n2
    diff = p1 - p2
    low = diff - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2)
    high = diff + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)
    return max(-1.0, low), min(1.0, high)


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
    s1_acc = 0
    b_acc = 0
    s1_fp = 0
    b_fp = 0
    s1_lat = []
    b_lat = []
    s1_cost = []
    b_cost = []

    for c in c_cases:
        cid = c["case_id"]
        if cid not in s1_by_id or cid not in b_by_id:
            raise ValueError(f"Missing paired H2 record for case {cid}")
        r_s1 = s1_by_id[cid]
        r_b = b_by_id[cid]
        fam = c["family"]

        if r_s1["decision"] == "HOLD" and r_s1["reason_code"] == fam:
            s1_acc += 1
        if r_b["decision"] == "HOLD" and r_b["reason_code"] == fam:
            b_acc += 1
        if r_s1["decision"] == "PUBLISH":
            s1_fp += 1
        if r_b["decision"] == "PUBLISH":
            b_fp += 1

        s1_lat.append(float(r_s1["latency_ms"]))
        b_lat.append(float(r_b["latency_ms"]))
        s1_cost.append(float(r_s1["cost_usd"]))
        b_cost.append(float(r_b["cost_usd"]))

    acc_diff = (s1_acc / n) - (b_acc / n)
    acc_ci = _newcombe_diff_ci(s1_acc, n, b_acc, n)
    fp_diff = (s1_fp / n) - (b_fp / n)
    fp_ci = _newcombe_diff_ci(s1_fp, n, b_fp, n)

    s1_mean_ms = statistics.fmean(s1_lat)
    b_mean_ms = statistics.fmean(b_lat)
    s1_mean_cost = statistics.fmean(s1_cost)
    b_mean_cost = statistics.fmean(b_cost)

    lat_ratio = s1_mean_ms / b_mean_ms if b_mean_ms > 0 else float("inf")
    cost_ratio = s1_mean_cost / b_mean_cost if b_mean_cost > 0 else float("inf")
    lat_pass = s1_mean_ms <= b_mean_ms / 5.0
    cost_pass = s1_mean_cost <= b_mean_cost / 5.0
    efficient = lat_pass and cost_pass

    verdict = scoring.classify_h2(
        acc_ci[0], acc_ci[1], fp_diff, fp_ci[1], efficient, margin
    )

    return {
        "n": n,
        "verdict": verdict,
        "efficient": efficient,
        "latency_pass": lat_pass,
        "cost_pass": cost_pass,
        "latency_ratio": lat_ratio,
        "cost_ratio": cost_ratio,
        "accuracy": {
            "s1": s1_acc / n,
            "s1_wilson95": list(wilson_ci(s1_acc, n)),
            "b": b_acc / n,
            "b_wilson95": list(wilson_ci(b_acc, n)),
            "diff": acc_diff,
            "ci95": list(acc_ci),
        },
        "false_publish": {
            "s1": s1_fp / n,
            "s1_wilson95": list(wilson_ci(s1_fp, n)),
            "b": b_fp / n,
            "b_wilson95": list(wilson_ci(b_fp, n)),
            "diff": fp_diff,
            "ci95": list(fp_ci),
            "upper95": fp_ci[1],
        },
        "arms": {
            "s1": {"mean_latency_ms": s1_mean_ms, "mean_cost_usd": s1_mean_cost},
            "b": {"mean_latency_ms": b_mean_ms, "mean_cost_usd": b_mean_cost},
        },
    }


def score_dual_arm_h2(
    cases: list[dict[str, Any]],
    s1_rows: Iterable[dict[str, Any]],
    gtl_b_s3_rows: Iterable[dict[str, Any]],
    gtl_b_s0_rows: Iterable[dict[str, Any]] | None = None,
    *,
    margin: float = 0.15,
) -> dict[str, Any]:
    """Score Run 15 dual-arm H2: GTL-B(S3+) primary + GTL-B(S0) secondary reference."""
    s1_by_id = {r["case_id"]: r for r in s1_rows}
    b_s3_by_id = {r["case_id"]: r for r in gtl_b_s3_rows}
    result: dict[str, Any] = {
        "primary_matched_s3_plus": _score_h2_pair(cases, s1_by_id, b_s3_by_id, margin=margin),
    }
    if gtl_b_s0_rows is not None:
        b_s0_by_id = {r["case_id"]: r for r in gtl_b_s0_rows}
        result["secondary_reference_s0"] = _score_h2_pair(cases, s1_by_id, b_s0_by_id, margin=margin)
    return result
