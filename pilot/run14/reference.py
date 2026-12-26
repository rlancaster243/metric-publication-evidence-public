"""N1 independent audit of the original partition, event history and rollup."""
import hashlib
import json
from collections import defaultdict
from pathlib import Path


def reference_pipeline_sha256():
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def reference_pipeline(bundle, rows=None):
    base = Path(bundle)
    if rows is None:
        import pyarrow.parquet as pq
        rows = pq.read_table(base / "slice.parquet").to_pylist()
    folder = base / "pipeline"

    def read(name):
        return json.loads((folder / (name + ".json")).read_text())

    def log(name):
        return [json.loads(s) for s in (folder / (name + "_log.jsonl")).read_text().splitlines()]

    manifest = read("partition_manifest")
    parts = manifest["partitions"]
    publish = manifest["publish_at"]
    writes, first, ranges = defaultdict(list), {}, set()
    failures, ordinary = set(), set()
    for event in log("commit"):
        p, attempt, t = event["partition_id"], event["attempt_id"], event["committed_at"]
        writes[p, attempt].append(t)
        first[p] = min(t, first.get(p, t))
        span = event["backfill_range"]
        if span is None:
            if (p, attempt) in ordinary:
                failures.add("S1")
            ordinary.add((p, attempt))
        else:
            if span in ranges:
                failures.add("S2")
            ranges.add(span)
    if len(writes) != len(first):
        failures.add("S1")
    last_time, coverage = -1, 0
    for mark in log("watermark"):
        if not last_time < mark["at"] < publish or mark["coverage"] < coverage:
            failures.add("S3")
        last_time, coverage = mark["at"], mark["coverage"]
        prefix = parts[:mark["coverage"]]
        if len(prefix) != mark["coverage"] or any(
                first.get(p["partition_id"], mark["at"]) >= mark["at"] or
                p["out_of_month_rows"] != p["out_of_month_quarantined"] for p in prefix):
            failures.add("S3")
    if any(first.get(p["partition_id"], publish) >= publish for p in parts):
        failures.add("S4")
    for load in log("load"):
        if load["started_at"] > publish:
            continue
        abort = load["aborted_at"]
        if abort is not None and abort < publish:
            continue
        times = writes[load["partition_id"], load["attempt_id"]]
        if not times or max(times) >= publish:
            failures.add("S4")

    data, plan = read("lineage_counts"), read("transform_plan")
    if data["join_rows_before_dedup"] > data["join_left_rows"] or data["join_left_rows"] != len(rows):
        failures.add("T1")
    if data["rows_in"] != len(rows) or data["rows_out"] + data["rows_quarantined"] != len(rows):
        failures.add("T2")
    excluded = sum(not r["payment_type"] or r["fare_amount"] < 0 for r in rows)
    if (data["rows_quarantined"] < excluded or any(data[k] for k in
            ("rollup_null_rows", "rollup_flex_rows", "rollup_negative_fare_rows"))):
        failures.add("T3")
    if plan["cohort_snapshot_id"] != plan["numerator_snapshot_id"]:
        failures.add("T4")
    return sorted(failures)
