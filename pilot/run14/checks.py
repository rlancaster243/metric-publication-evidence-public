"""Analytics-only Run 13 receipts and offline preflight checks."""
import json
import math
import os
import re
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from collections import Counter

from . import REASONS as REASON_CODES
from . import DE, corpus, reference, gate, de_faults

G8_MAX_FORMAT_FAILURES = 0


class _AnalyticsRunner:
    def _run(self, *args):
        proc = subprocess.run(args, capture_output=True, text=True, timeout=60)
        return proc.stdout, proc.returncode

    def retention(self, base):
        return self._run(gate.BIN / "retention", base)

    def guard_replay(self, trace):
        return self._run(gate.BIN / "guard", "replay", "file", trace)


def analytics_receipts(base):
    """Project published trip IDs to retention subjects. Credit is a return at tick 1."""
    from pilot.run13.checks import run_guard_receipts, run_lean_diff_receipts
    runner = _AnalyticsRunner()
    bits = json.loads((base / "metrics.json").read_text())
    ids = range(1, len(bits)+1)
    with TemporaryDirectory() as folder:
        tmp = Path(folder)
        (tmp / "users.csv").write_text("user_id\n" + "".join(f"{i}\n" for i in ids))
        (tmp / "activations.csv").write_text("user_id,activation_us\n" + "".join(f"{i},0\n" for i in ids))
        (tmp / "events.csv").write_text("user_id,return_us\n" + "".join(f"{i},1\n" for i in ids if bits[i-1]))
        (tmp / "high_water_mark_us.txt").write_text("604800000000\n")
        (tmp / "result.json").write_bytes((base / "result.json").read_bytes())
        diff, _, _ = run_lean_diff_receipts(tmp, runner)
        guard = run_guard_receipts(base, runner, tmp)
        return "\n".join(f"[{r.status}] {r.source} {r.text}" for r in diff + guard)


def offline():
    if os.getenv("MPE_LIVE", "0") != "0":
        raise PermissionError("Offline preflight only")


def g7_14b(cases, *, tokenizer_fn=None, tokenizer_sha256=None):
    from . import adapters, arms
    pinned = tokenizer_fn is not None or tokenizer_sha256 is not None
    peak = 0
    for case in cases:
        prompt = arms.template("S1") + arms.bundle_text(Path(case["bundle_dir"]))
        body = adapters.chat_body(adapters.LORA, prompt)
        total = (adapters.lora_total_tokens(body, tokenizer_fn=tokenizer_fn, tokenizer_sha256=tokenizer_sha256)
                 if pinned else adapters.estimate_lora_tokens(body))
        peak = max(peak, total)
    if not peak:
        raise ValueError("Empty 14b preflight")
    return dict(g7_14b_passed=pinned, max_14b_total_tokens=peak, g7_14b_tokenizer_sha256=tokenizer_sha256,
                g7_14b_tokenizer_status="verified" if pinned else "pending_pinned_lora_tokenizer")


def g8(cases):
    offline()
    import pyarrow.parquet as pq
    log = corpus.split_log(cases)
    if Counter(c["family"] for c in cases) != Counter({k: 3 for k in DE}):
        raise ValueError("G8 requires three per family")
    hits = 0
    for c in cases:
        base = Path(c["bundle_dir"])
        key = c["slice_key"]
        if c["split"] != "G8" or corpus.file_sha256(base / "slice.parquet") != c["slice_sha256"]:
            raise ValueError("Invalid dev slice")
        rows = pq.read_table(base / "slice.parquet").to_pylist()
        pickup = next(k for k in rows[0] if k.endswith("pickup_datetime"))
        for r in rows:
            dt, z = r[pickup], r["PULocationID"]
            if (dt.strftime("%Y-%m") != key["month"] or dt.day not in key["days"] or z not in key["zones"]
                    or corpus.eligible("A", dt, z) or dt.day > 3 or z not in corpus.RESERVED_ZONES):
                raise ValueError("Dev row outside reserved zones/days")
        truth = reference.reference_pipeline(base, rows)
        if truth != [c["family"]] or de_faults.rerun(base) != json.loads((base / "result.json").read_text()):
            raise ValueError("Review replay")
        checked = gate.check_bundle(base, certificate_dir=base.parent / "certificates")
        if checked["certificate"]["bundle_sha256"] != c["bundle_sha256"]:
            raise ValueError("Dev bundle changed")
        hits += checked["reason_code"] == truth[0]
    return dict(log, agreement=hits/24, checker_agreement_passed=hits/24 >= .90,
                live_calibration_status="pending", sealing_authorized=False, live_calls=0, n=24)


def evaluate_g8_calibration(records, labels, attempt_number, max_attempts=3, *, allow_dry_preview=False):
    """One live decision per dev case. labels is the independent case_id -> family map."""
    from .adapters import B
    from .scoring import outcome
    if (type(attempt_number) is not int or type(max_attempts) is not int
            or not 1 <= attempt_number <= max_attempts <= 3):
        raise ValueError("G8 permits the initial attempt and at most two redesigns")
    rows = list(records)
    if (len(rows) != 24 or len(labels) != 24 or set(labels) != {r.get("case_id") for r in rows}
            or Counter(labels.values()) != Counter({k: 3 for k in DE})):
        raise ValueError("Expected 24 independently labeled dev cases, three per family")
    mode = rows[0].get("run_mode")
    if mode != "live" and not (allow_dry_preview and mode == "dry_run"):
        raise ValueError("Live calibration required")
    for r in rows:
        sha = r.get("raw_response_sha256")
        if (r.get("decision") not in ("HOLD", "PUBLISH") or r.get("reason_code") not in REASON_CODES
                or not isinstance(sha, str) or not re.fullmatch("[0-9a-fA-F]{64}", sha)
                or any(type(n) not in (int, float) or not math.isfinite(n) or n < 0
                       for n in (r.get("cost_usd"), r.get("latency_ms")))):
            raise ValueError("Incomplete G8 response evidence")
    if (any(r.get("arm") != "G0-B" or r.get("split") != "G8" or r.get("run_mode") != mode
            or r.get("consumer_id") != B
            or not isinstance(r.get("model_version"), str) or not r["model_version"].strip()
            or r.get("certificate_sha256") for r in rows)
            or len({r["model_version"] for r in rows}) != 1):
        raise ValueError("G8 requires one live, ungated baseline model")
    format_failures = sum(
        r.get("status") == "format_failure" or r.get("error") == "format_failure"
        for r in rows
    )
    format_failure_guard_passed = format_failures <= G8_MAX_FORMAT_FAILURES
    non_ok = sum(r.get("status") != "ok" for r in rows) if mode == "live" else 0
    # Legacy threshold-only records have no status evidence and cannot seal.
    legacy = mode == "live" and all("status" not in r for r in rows)
    count = sum(outcome(r, labels[r["case_id"]]) == "right_reason" for r in rows)
    failure_reasons = []
    if not format_failure_guard_passed:
        failure_reasons.append(f"format_failure count {format_failures} exceeds limit {G8_MAX_FORMAT_FAILURES}")
    if non_ok and not legacy and any(r.get("status") not in ("ok", "format_failure") for r in rows):
        failure_reasons.append(f"non-ok live status count {non_ok} exceeds limit 0")
    if count > 16:
        failure_reasons.append(f"right_reason count {count} exceeds 16")
    passed = not failure_reasons
    pending = mode == "dry_run" or (legacy and passed)
    return dict(attempt_number=attempt_number, max_attempts=max_attempts, right_reason=count, n=24,
                format_failures=format_failures, non_ok_count=non_ok,
                format_failure_limit=G8_MAX_FORMAT_FAILURES,
                format_failure_guard_passed=format_failure_guard_passed,
                failure_reasons=failure_reasons,
                sealing_authorized=(mode == "live" and not non_ok and passed),
                live_calibration_status=("pending" if pending else "passed" if passed else "failed"),
                run_mode=mode, passed=passed,
                redesign_allowed=(legacy or not passed) and attempt_number < max_attempts,
                labels_sha256=corpus.digest(corpus.canonical(labels)),
                records_sha256=corpus.digest(corpus.canonical(sorted(rows, key=lambda r: r["case_id"]))))


def log_g8_calibration(directory, records, labels):
    """Retain each attempt and reject restarts after a pass or exhausted redesigns."""
    folder = Path(directory)
    folder.mkdir(parents=True, exist_ok=True)
    for number in range(1, 4):
        path = folder / f"g8-attempt-{number}.json"
        if path.exists():
            if not json.loads(path.read_text())["redesign_allowed"]:
                break
            continue
        result = evaluate_g8_calibration(records, labels, number)
        with path.open("x") as f:
            f.write(corpus.canonical(result))
        return result
    raise ValueError("G8 calibration closed")
