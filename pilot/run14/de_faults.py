"""Real-row ETL replays. Keep the replay record outside the consumer bundle."""
from datetime import date, datetime
import json
import sqlite3
from contextlib import closing
from .corpus import canonical, digest

CHANGES = {
    "S1": "commit_log: append a second attempt",
    "S2": "commit_log: repeat a durable backfill write",
    "S3": "watermark_log: advance before durable coverage",
    "S4": "load_log: leave a retry in flight at publish",
    "T1": "lineage_counts: duplicate a zone lookup before deduplication",
    "T2": "lineage_counts: lose eligible rows in the transform",
    "T3": "lineage_counts: activate quarantinable rows",
    "T4": "transform_plan: use a stale numerator snapshot",
}
SQL = """SELECT count(*) AS cohort_count, sum(credit) AS retained_count,
json_group_array(id) FILTER (WHERE credit=1) AS retained,
round(100.0*sum(credit)/count(*),2) AS credit_percent
FROM (SELECT * FROM metrics ORDER BY id)"""


def rerun(base):
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        db.execute("CREATE TABLE metrics(id INTEGER PRIMARY KEY, credit INTEGER)")
        db.executemany("INSERT INTO metrics VALUES(?,?)",
                       enumerate(json.loads((base / "metrics.json").read_text()), 1))
        db.execute("PRAGMA query_only=ON")
        result = dict(db.execute((base / "candidate.sql").read_text()).fetchone())
        result["retained"] = json.loads(result["retained"])
        return result


def _trace(folder, rows, partition, family):
    pickup = next((k for k in (rows[0] if rows else {}) if k.endswith("pickup_datetime")), None)
    times = [r.get(pickup) for r in rows if isinstance(r.get(pickup), datetime)]
    day = min(times).date() if times else date(2024, 1, 1)
    # Replay observed two-hour windows after the service day closes.
    # Sparse or undated slices use the full daily schedule.
    epoch = max(1704067200, ((day - date(1970, 1, 1)).days + 1) * 86400)
    hours = sorted({t.hour // 2 * 2 for t in times})
    if len(hours) < 10:
        hours = range(0, 24, 2)
    publish = epoch + 120 * len(hours)

    def draw(purpose, width):
        return int(digest(f"{partition}/{purpose}")[:8], 16) % width

    def ranked(indices, purpose):
        return sorted(indices, key=lambda i: digest(f"{partition}/{purpose}/{i}"))

    interior = range(1, len(hours)-1)
    target, *others = ranked(interior, "target")
    # Sample the same background for every counterfactual replay of this case.
    aborted = ranked(others, "abort")[:2 + draw("aborts", 2)]
    backfills = {target, *others[:1 + draw("ranges", 2)]}
    late = ranked([i for i in others if i not in backfills], "late")[:1 + draw("writes", 2)]
    # A single attempt may flush its range before or after the ordinary write.
    # Keep the target range first: two ordinary writes would identify S1.
    range_first = {i for j, i in enumerate(late) if draw(f"range-first/{j}", 2)}
    # The collector stays open for one more scheduling window after publication.
    following = ranked([i for i in others if i not in aborted], "following")[:draw("next", 3)]
    parts, loads, commits, marks = [], [], [], []
    for i, hour in enumerate(hours):
        pid = f"{partition}-{hour:02}-{hour+2:02}"
        parts.append(dict(partition_id=pid, out_of_month_rows=0, out_of_month_quarantined=0))
        fault = family if i == target else None
        attempt = digest(pid)[:16]
        retry = digest(pid + "/retry")[:16]
        window = epoch + 120*i

        # Separate clock draws from the public attempt identifiers.
        def jitter(event, width):
            return draw(f"clock/{i}/{event}", width)

        # Flush on ten-second ticks. Reserve room for the watermark on either side.
        def flush(started, event):
            tick = max(3, started % 120 // 10 + 1)
            return started // 120 * 120 + 10 * (tick + jitter(event, 12 - tick))

        start = window + jitter("start", 100)
        durable = flush(start, "commit")
        if i in following:
            next_id = digest(pid + "/next")[:16]
            loads.append(dict(partition_id=pid, attempt_id=next_id,
                              started_at=publish + 1 + jitter("following", 99), aborted_at=None))
        loads.append(dict(partition_id=pid, attempt_id=attempt, started_at=start, aborted_at=None))
        commit = dict(partition_id=pid, attempt_id=attempt, committed_at=durable,
                      backfill_range=pid if i in backfills or i in range_first else None)
        commits.append(commit)
        # All retries and late writes share the same one- or two-window delay.
        # Interior partitions always have at least one full window left.
        if i in aborted or i in late or fault in ("S1", "S2", "S4"):
            delay = 1 + jitter("reschedule", min(2, len(hours) - i - 1))
            retry_start = window + 120 * delay + jitter("retry", 100)
            rewrite = flush(retry_start, "rewrite")
            if i in aborted or fault in ("S1", "S4"):
                abort = retry_start + 1 + jitter("abort", 19) if i in aborted else None
                loads.append(dict(partition_id=pid, attempt_id=retry,
                                  started_at=retry_start, aborted_at=abort))
            if fault == "S1":
                commits.append(dict(commit, attempt_id=retry, committed_at=rewrite, backfill_range=None))
            elif fault == "S2":
                commits.append(dict(commit, committed_at=rewrite))
            elif i in late:
                commits.append(dict(commit, committed_at=rewrite, backfill_range=None if i in range_first else pid))
        # A ten-second lag can land on a tick, but never on publication.
        lag = -1 - jitter("lead", 22) if fault == "S3" else 1 + jitter("lag", min(10, publish - durable - 1))
        marks.append(dict(at=durable+lag, coverage=i+1))

    loads.sort(key=lambda event: event["started_at"])
    commits.sort(key=lambda event: event["committed_at"])

    for name, log in (("load", loads), ("commit", commits), ("watermark", marks)):
        (folder / f"{name}_log.jsonl").write_text("".join(canonical(x)+"\n" for x in log))
    return dict(publish_at=publish, partitions=parts), day


def replay(base, rows, family, partition):
    folder = base / "pipeline"
    folder.mkdir()
    manifest, day = _trace(folder, rows, partition, family)
    suffix = digest(partition)[:12]
    snapshot = f"snap-{day}-{suffix}"
    pos = len(snapshot) - len(suffix) + int(digest(partition + "/snapshot")[:8], 16) % len(suffix)
    stale = snapshot[:pos] + format(int(snapshot[pos], 16) ^ 1, "x") + snapshot[pos+1:]
    plan = dict(cohort_snapshot_id=snapshot, numerator_snapshot_id=stale if family == "T4" else snapshot)
    valid = [r for r in rows if r["payment_type"] not in (None, 0) and r["fare_amount"] >= 0]
    active = rows if family == "T3" else valid
    if family == "T3" and len(active) == len(valid):
        raise ValueError("No organic exceptions in T3 partition")
    if family == "T2":
        if not valid:
            raise ValueError("No eligible rows for T2")
        zone = min(r["PULocationID"] for r in valid)
        dropped = [i for i, r in enumerate(valid) if r["PULocationID"] == zone][:3]
        active = [r for i, r in enumerate(valid) if i not in dropped]
    fanout = sum(r["PULocationID"] == rows[0]["PULocationID"] for r in rows) if family == "T1" else 0
    counts = dict(join_left_rows=len(rows), join_rows_before_dedup=len(rows)+fanout,
                  rows_in=len(rows), rows_out=len(active), rows_quarantined=len(rows)-len(valid) if family != "T3" else 0,
                  rollup_null_rows=sum(r["payment_type"] is None for r in active),
                  rollup_flex_rows=sum(r["payment_type"] == 0 for r in active),
                  rollup_negative_fare_rows=sum(r["fare_amount"] < 0 for r in active))
    for name, data in (("partition_manifest", manifest), ("transform_plan", plan), ("lineage_counts", counts)):
        (folder / f"{name}.json").write_text(canonical(data))
    (base / "metrics.json").write_text(canonical([int(r["payment_type"] == 1) for r in active]))
    (base / "candidate.sql").write_text(SQL)
    result = rerun(base)
    (base / "result.json").write_text(canonical(result))
    events = [dict(type=k, candidate_sha256=digest(SQL)) for k in
              ("submit", "issue", "deliver", "authorize", "execute")]
    (base / "release_history.json").write_text(canonical(dict(events=events)))
    (base / "receipt.json").write_text(canonical(dict(outcome="executed", candidate_sha256=digest(SQL))))
    return result, len(rows)-len(valid)
