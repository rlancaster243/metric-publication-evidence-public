"""Fail-closed S3+ post-gate bundle-directory extractor for Run 15."""
from __future__ import annotations

import json
import math
import re
import time
from pathlib import Path
from typing import Any

from pilot.run14 import arms, gate, serialize, wrapper
from pilot.run14.corpus import canonical, digest

PROMPTS_DIR = Path(__file__).with_name("prompts")
S3_PLUS_TOKEN_CEILING = 2048
S3_PLUS_CHAR_CEILING = 7168
VALID_FLEETS = ("Green", "Yellow")
MONTH_RE = re.compile(r"^\d{4}-\d{2}$")

REQUIRED_FILES = (
    "slice.txt",
    "result.json",
    "monthly_report.json",
    "receipt.json",
    "analysis_note.md",
)

EXCLUDED_FILES = (
    "pipeline/partition_manifest.json",
    "pipeline/load_log.jsonl",
    "pipeline/commit_log.jsonl",
    "pipeline/watermark_log.jsonl",
    "pipeline/transform_plan.json",
    "pipeline/lineage_counts.json",
    "metrics.json",
    "candidate.sql",
    "release_history.json",
    "slice.parquet",
)


class S3PlusFormatError(ValueError):
    """Raised internally when a bundle fails fail-closed S3+ validation."""


def _reject_nonfinite(token: str) -> Any:
    raise S3PlusFormatError(f"Non-finite JSON constant: {token}")


def _loads_strict(text: str, label: str) -> Any:
    try:
        return json.loads(text, parse_constant=_reject_nonfinite)
    except S3PlusFormatError:
        raise
    except Exception as exc:
        raise S3PlusFormatError(f"Invalid JSON in {label}: {exc}") from exc


def load_preamble(task: str = "S1") -> str:
    if task not in ("S1", "B"):
        raise ValueError(f"Unsupported Run 15 task template: {task}")
    task_text = (PROMPTS_DIR / f"{task}.txt").read_text(encoding="utf-8")
    system_text = (PROMPTS_DIR / "s3_plus_system.txt").read_text(encoding="utf-8")
    return task_text + system_text


def _parse_slice_meta(base: Path) -> dict[str, Any]:
    path = base / "slice.txt"
    if not path.is_file():
        raise S3PlusFormatError("Missing slice.txt")
    try:
        text = path.read_text(encoding="utf-8")
    except Exception as exc:
        raise S3PlusFormatError(f"Unreadable slice.txt: {exc}") from exc
    if not text.startswith("[header]\n"):
        raise S3PlusFormatError("slice.txt missing [header] prefix")
    rest = text[len("[header]\n"):]
    marker = "\n[summary]\n"
    if marker not in rest:
        raise S3PlusFormatError("slice.txt missing [summary] delimiter")
    header_raw = rest.split(marker, 1)[0].strip()
    header = _loads_strict(header_raw, "slice.txt[header]")
    if not isinstance(header, dict):
        raise S3PlusFormatError("slice.txt[header] must be a JSON object")

    raw_row_count = header.get("row_count")
    if type(raw_row_count) is not int or raw_row_count <= 0:
        raise S3PlusFormatError("Invalid slice_meta raw_row_count")

    source_month = header.get("source_month")
    if not isinstance(source_month, str) or not MONTH_RE.fullmatch(source_month):
        raise S3PlusFormatError("Invalid slice_meta source_month")

    slice_key = header.get("slice_key")
    if not isinstance(slice_key, dict):
        raise S3PlusFormatError("Missing or invalid slice_key")
    if slice_key.get("month") != source_month:
        raise S3PlusFormatError("slice_key month mismatch")

    fleet = slice_key.get("fleet")
    if fleet not in VALID_FLEETS:
        raise S3PlusFormatError("Invalid slice_meta fleet")

    days = slice_key.get("days")
    if (
        not isinstance(days, list)
        or not days
        or any(type(d) is not int or d < 1 or d > 31 for d in days)
    ):
        raise S3PlusFormatError("Invalid slice_meta days")

    zones = slice_key.get("zones")
    if (
        not isinstance(zones, list)
        or not zones
        or any(type(z) is not int or z <= 0 for z in zones)
    ):
        raise S3PlusFormatError("Invalid slice_meta zones")

    return {
        "fleet": fleet,
        "raw_row_count": raw_row_count,
        "source_month": source_month,
        "zone_scope": {
            "days": sorted(days),
            "zone_count": len(zones),
            "zones": sorted(zones),
        },
    }


def _parse_result_scalars(base: Path) -> dict[str, Any]:
    path = base / "result.json"
    if not path.is_file():
        raise S3PlusFormatError("Missing result.json")
    obj = _loads_strict(path.read_text(encoding="utf-8"), "result.json")
    if not isinstance(obj, dict):
        raise S3PlusFormatError("result.json must be a JSON object")

    for key in ("cohort_count", "retained_count", "credit_percent"):
        if key not in obj or obj[key] is None:
            raise S3PlusFormatError(f"Missing or null result.json.{key}")

    cohort_count = obj["cohort_count"]
    retained_count = obj["retained_count"]
    credit_percent = obj["credit_percent"]

    if type(cohort_count) is not int or cohort_count < 0:
        raise S3PlusFormatError("Invalid result.json.cohort_count")
    if type(retained_count) is not int or retained_count < 0:
        raise S3PlusFormatError("Invalid result.json.retained_count")
    if (
        isinstance(credit_percent, bool)
        or not isinstance(credit_percent, (int, float))
        or not math.isfinite(credit_percent)
        or credit_percent < 0
        or credit_percent > 100
    ):
        raise S3PlusFormatError("Invalid result.json.credit_percent")

    return {
        "cohort_count": cohort_count,
        "credit_percent": credit_percent,
        "retained_count": retained_count,
    }


def _parse_nonempty_json_object(base: Path, name: str) -> dict[str, Any]:
    path = base / name
    if not path.is_file():
        raise S3PlusFormatError(f"Missing {name}")
    obj = _loads_strict(path.read_text(encoding="utf-8"), name)
    if not isinstance(obj, dict) or not obj:
        raise S3PlusFormatError(f"{name} must be a non-empty JSON object")
    return obj


def _parse_analysis_note(base: Path) -> str:
    path = base / "analysis_note.md"
    if not path.is_file():
        raise S3PlusFormatError("Missing analysis_note.md")
    try:
        text = path.read_text(encoding="utf-8")
    except Exception as exc:
        raise S3PlusFormatError(f"Unreadable analysis_note.md: {exc}") from exc
    if not text.strip():
        raise S3PlusFormatError("Empty analysis_note.md")
    return text


def extract_s3_plus(
    base: str | Path,
    *,
    task: str = "S1",
    expected_bundle_sha256: str | None = None,
    token_ceiling: int = S3_PLUS_TOKEN_CEILING,
    char_ceiling: int = S3_PLUS_CHAR_CEILING,
) -> dict[str, Any]:
    """Extract canonical S3+ prompt directly from a verified bundle directory.

    Re-hashes the bundle before and after reading to block TOCTOU drift.
    Raises S3PlusFormatError on any missing, invalid, drifted, leaked, or
    over-ceiling input.
    """
    t0 = time.perf_counter()
    root = Path(base)

    try:
        pre_hash = arms.bundle_hash(root, allow_missing=False)
    except Exception as exc:
        raise S3PlusFormatError(f"Bundle hash failed before extraction: {exc}") from exc

    if expected_bundle_sha256 is not None and pre_hash != expected_bundle_sha256:
        raise S3PlusFormatError("Bundle hash mismatch before extraction")

    for name in REQUIRED_FILES:
        if not (root / name).is_file():
            raise S3PlusFormatError(f"Missing required S3+ file: {name}")

    slice_meta = _parse_slice_meta(root)
    result_scalars = _parse_result_scalars(root)
    monthly_report = _parse_nonempty_json_object(root, "monthly_report.json")
    receipt = _parse_nonempty_json_object(root, "receipt.json")
    analysis_note = _parse_analysis_note(root)

    try:
        post_hash = arms.bundle_hash(root, allow_missing=False)
    except Exception as exc:
        raise S3PlusFormatError(f"Bundle hash failed after extraction: {exc}") from exc

    if post_hash != pre_hash:
        raise S3PlusFormatError("TOCTOU bundle hash drift during extraction")

    # Canonical section order: slice_meta, result.json scalars, monthly_report.json,
    # receipt.json, analysis_note.md
    sections = [
        ("slice_meta.json", canonical(slice_meta)),
        ("result.json", canonical(result_scalars)),
        ("monthly_report.json", canonical(monthly_report)),
        ("receipt.json", canonical(receipt)),
        ("analysis_note.md", analysis_note),
    ]
    extract_body = "".join(f"\n--- {name} ---\n{body}" for name, body in sections)
    prompt = load_preamble(task) + extract_body

    try:
        wrapper.verify_prompt(prompt)
    except ValueError as exc:
        raise S3PlusFormatError(f"Forbidden gate evidence in prompt: {exc}") from exc

    est_tokens = serialize.estimate_tokens(prompt)
    if len(prompt) > char_ceiling or est_tokens > token_ceiling:
        raise S3PlusFormatError(
            f"S3+ ceiling exceeded: chars={len(prompt)} (max {char_ceiling}), "
            f"est_tokens={est_tokens} (max {token_ceiling})"
        )

    extract_ms = (time.perf_counter() - t0) * 1000.0
    return {
        "bundle_sha256": post_hash,
        "extract_body": extract_body,
        "extract_sha256": digest(extract_body),
        "prompt": prompt,
        "prompt_sha256": digest(prompt),
        "extract_ms": extract_ms,
        "estimated_tokens": est_tokens,
        "slice_meta": slice_meta,
    }


def _fail_closed_row(
    reason_code: str,
    gate_ms: float,
    extract_ms: float,
    source: str,
    bundle_sha256: str,
    certificate_sha256: str,
    error: str | None = None,
) -> dict[str, Any]:
    row = {
        "decision": "HOLD",
        "reason_code": reason_code,
        "source": source,
        "bundle_sha256": bundle_sha256,
        "certificate_sha256": certificate_sha256,
        "gate_ms": float(gate_ms),
        "extract_ms": float(extract_ms),
        "consumer_ms": 0.0,
        "latency_ms": float(gate_ms) + float(extract_ms),
        "cost_usd": 0.0,
        "input_tokens": 0,
        "output_tokens": 0,
        "extract_sha256": None,
        "prompt_sha256": None,
        "raw_response_sha256": digest(""),
        "consumer_calls": 0,
    }
    if error is not None:
        row["error"] = error
    return row


def run_guarded_s3_plus(
    adapter: Any,
    base: str | Path,
    checked: dict[str, Any],
    *,
    task: str = "S1",
    token_ceiling: int = S3_PLUS_TOKEN_CEILING,
    char_ceiling: int = S3_PLUS_CHAR_CEILING,
) -> dict[str, Any]:
    """Execute the Run 15 post-gate S3+ consumer pipeline fail-closed.

    1. Verify Lean gate certificate via gate.decode(cert).
    2. Short-circuit FAIL to HOLD with cert['first_reason_code'] and 0 consumer calls.
    3. On PASS/CLEAN with input_valid=True, extract S3+ from bundle directory with
       pre/post TOCTOU hash check and fail-closed schema validation.
    4. Dispatch adapter.decide(prompt) and return live row with exact timing sum.
    """
    cert = checked["certificate"]
    cert_sha = checked["certificate_sha256"]
    gate_ms = float(checked["gate_ms"])
    status, reason = gate.decode(cert)
    cert_bundle_sha = cert["bundle_sha256"]

    if status == "FAIL" or not cert["input_valid"] or reason != "CLEAN":
        return _fail_closed_row(
            reason_code=reason,
            gate_ms=gate_ms,
            extract_ms=0.0,
            source="gate_fail",
            bundle_sha256=cert_bundle_sha,
            certificate_sha256=cert_sha,
        )

    t0 = time.perf_counter()
    try:
        extracted = extract_s3_plus(
            base,
            task=task,
            expected_bundle_sha256=cert_bundle_sha,
            token_ceiling=token_ceiling,
            char_ceiling=char_ceiling,
        )
    except S3PlusFormatError as exc:
        extract_ms = (time.perf_counter() - t0) * 1000.0
        return _fail_closed_row(
            reason_code="FORMAT",
            gate_ms=gate_ms,
            extract_ms=extract_ms,
            source="extract_fail",
            bundle_sha256=cert_bundle_sha,
            certificate_sha256=cert_sha,
            error=str(exc),
        )

    response = adapter.decide(extracted["prompt"])
    cost = response.get("cost_usd")
    if (
        isinstance(cost, bool)
        or not isinstance(cost, (int, float))
        or not math.isfinite(cost)
        or cost < 0
    ):
        raise ValueError("Missing or invalid consumer cost")
    consumer_ms = float(response["latency_ms"])
    if not math.isfinite(consumer_ms) or consumer_ms < 0:
        raise ValueError("Missing or invalid consumer latency_ms")

    extract_ms = float(extracted["extract_ms"])
    return dict(
        response,
        bundle_sha256=extracted["bundle_sha256"],
        certificate_sha256=cert_sha,
        extract_sha256=extracted["extract_sha256"],
        prompt_sha256=extracted["prompt_sha256"],
        gate_ms=gate_ms,
        extract_ms=extract_ms,
        consumer_ms=consumer_ms,
        latency_ms=gate_ms + extract_ms + consumer_ms,
        cost_usd=float(cost),
        consumer_calls=1,
        source="live",
    )
