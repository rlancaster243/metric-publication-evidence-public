"""Strict Stage 1 certificate decoding, including the precedence of multiple failures."""
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import subprocess
import time
from types import MappingProxyType

from .corpus import canonical, digest, file_sha256

BIN = Path(__file__).resolve().parents[2] / ".lake/build/bin"
PROPERTY_TO_FAMILY = MappingProxyType({
    "CommittedRowsFromOneAttempt": "S1",
    "BackfillRangeCommittedOnce": "S2",
    "WatermarkLeCommittedCoverage": "S3",
    "PublishAfterAllCommits": "S4",
    "join_card_le_left": "T1",
    "rows_in_eq_rows_out_plus_quarantined": "T2",
    "null_activation_excluded": "T3",
    "cohort_snapshot_eq_numerator_snapshot": "T4",
})


def decode(cert):
    checks = cert["checks"]
    if (cert["schema_version"] != "mpe-run14-cert-v2" or type(cert["input_valid"]) is not bool
            or not all(re.fullmatch("[0-9a-f]{64}", cert[k]) for k in ("bundle_sha256", "checker_sha256"))):
        raise ValueError("Invalid certificate identity")
    if not cert["input_valid"]:
        if (checks, cert["failed_properties"], cert["first_reason_code"], cert["status"]) != ({}, [], "FORMAT", "FAIL"):
            raise ValueError("Invalid parse failure")
        return "FAIL", "FORMAT"
    if (checks.keys() != PROPERTY_TO_FAMILY.keys()
            or any(type(v) is not bool for v in checks.values())):
        raise ValueError("Invalid certificate")
    failed = [k for k in PROPERTY_TO_FAMILY if not checks[k]]
    reason = PROPERTY_TO_FAMILY[failed[0]] if failed else "CLEAN"
    status = "FAIL" if failed else "PASS"
    if (cert["failed_properties"], cert["first_reason_code"], cert["status"]) != (failed, reason, status):
        raise ValueError("Inconsistent certificate")
    return status, reason


@lru_cache(maxsize=4)
def _binary_digest(path, stat_key):
    return file_sha256(path)


def checker_hash(path):
    st = path.stat()
    return _binary_digest(path, (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns))


def verify_guarded(row, baseline):
    """PA-Y1 preserves consumer latency. Each arm adds its own gate time."""
    if row.get("source") == "gate_fail":
        if (row.get("decision") != "HOLD" or row.get("consumer_ms") != 0
                or row.get("cost_usd") != 0 or row.get("consumer_calls", 0) != 0):
            raise ValueError("Invalid gate failure")
        return
    if row.get("source") != "cache_hit":
        raise ValueError("Expected a guarded cache hit or gate failure")
    fields = ("bundle_sha256", "prompt_sha256", "raw_response_sha256", "decision",
              "reason_code", "consumer_ms", "cost_usd", "consumer_id", "model_version")
    if (baseline is None or baseline.get("source") != "live" or row.get("consumer_calls", 0) != 0
            or baseline.get("gate_ms") != 0
            or any(row.get(k) != baseline.get(k) for k in ("status", "error"))
            or row.get("template_id", row["case_id"]) != baseline.get("template_id", baseline["case_id"])
            or any(row.get(k) is None or row[k] != baseline.get(k) for k in fields)
            or any(not isinstance(row[k], str) or not re.fullmatch("[0-9a-f]{64}", row[k])
                   for k in ("prompt_sha256", "raw_response_sha256"))):
        raise ValueError("Cache parity violation")
    for record in (baseline, row):
        if record.get("latency_ms") != record["consumer_ms"] + record["gate_ms"]:
            raise ValueError("Cache latency mismatch")


def verify_records(records, directory):
    """Verify persisted evidence once per certificate before aggregate scoring."""
    records = list(records)
    baselines = {}
    for row in records:
        if row["arm"] in ("G0-B", "G0-S1"):
            key = row["arm"], row["case_id"], row["replicate"]
            if key in baselines:
                raise ValueError("Duplicate baseline")
            baselines[key] = row
    stored = {}
    for row in records:
        if row["arm"] not in ("GTL-B", "GTL-S1", "GT-", "GL-"):
            continue
        key = row.get("certificate_sha256")
        if not isinstance(key, str) or not re.fullmatch("[0-9a-f]{64}", key):
            raise ValueError("Missing certificate ID")
        if key not in stored:
            data = (Path(directory) / (key + ".json")).read_bytes()
            if digest(data.decode()) != key:
                raise ValueError("Certificate hash mismatch")
            cert = json.loads(data)
            decode(cert)
            stored[key] = cert
        cert = stored[key]
        if any(row.get(k) != cert[k] for k in ("bundle_sha256", "checker_sha256", "input_valid")):
            raise ValueError("Decision and certificate disagree")
        if row["arm"].startswith("GTL"):
            key = row["arm"].replace("GTL", "G0"), row["case_id"], row["replicate"]
            verify_guarded(row, baselines.get(key))
            failed = cert["status"] == "FAIL"
            if failed != (row["source"] == "gate_fail") or failed and (
                    row["decision"] != "HOLD" or row["reason_code"] != cert["first_reason_code"]):
                raise ValueError("Gate outcome disagrees with certificate")


def check_bundle(bundle, *, certificate_dir=None):
    from .arms import bundle_hash
    start = time.perf_counter()
    base = Path(bundle)
    binary = Path(os.getenv("MPE_PIPELINE_BIN", BIN / "pipeline")).resolve()
    checker = checker_hash(binary)
    sha = bundle_hash(base, allow_missing=True)
    proc = subprocess.run([binary, "check", base],
                          capture_output=True, check=True, timeout=30)
    cert = json.loads(proc.stdout)
    if checker != checker_hash(binary) or sha != bundle_hash(base, allow_missing=True):
        raise ValueError("Checker or input changed during evaluation")
    cert.update(bundle_sha256=sha, checker_sha256=checker)
    status, reason = decode(cert)
    data = canonical(cert)
    cert_id = digest(data)
    elapsed = (time.perf_counter()-start)*1000
    if certificate_dir is not None:
        folder = Path(certificate_dir).resolve()
        if folder.is_relative_to(base.resolve()):
            raise ValueError("Certificate store inside bundle")
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / (cert_id + ".json")
        if not path.exists():
            path.write_bytes(data.encode())
        if file_sha256(path) != cert_id:
            raise ValueError("Certificate storage mismatch")
    return dict(certificate=cert, certificate_sha256=cert_id, status=status, reason_code=reason,
                gate_ms=elapsed)
