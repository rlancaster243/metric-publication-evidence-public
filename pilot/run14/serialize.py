"""PA-Y2. No post-freeze truncation."""
import csv
import io
import json
import random
import statistics
from collections import Counter
from .corpus import canonical, digest

TOKEN_CEILING = 50_000
CATEGORIES = {"VendorID", "RatecodeID", "payment_type", "trip_type", "store_and_fwd_flag",
              "PULocationID", "DOLocationID"}


def estimate_tokens(text, questions=None):
    size = len(json.dumps(text, ensure_ascii=False))
    if questions:
        size += len(json.dumps(questions, ensure_ascii=False))
    return int(size / 3.5) + 16 * len(questions or {})


def check_tokens(text, questions=None):
    count = estimate_tokens(text, questions)
    if count >= TOKEN_CEILING:
        raise ValueError(f"Rebuild before freeze: estimated {count} tokens")
    return count


def serialize(rows, meta, schema, pinned):
    header = {k: meta[k] for k in ("source_file", "source_month", "source_file_sha256", "slice_key")}
    header.update(row_count=len(rows), columns=list(schema.items()))
    summary = {}
    for name, kind in schema.items():
        vals = [r[name] for r in rows if r[name] is not None]
        stat = dict(count=len(vals), null_count=len(rows)-len(vals))
        if name in CATEGORIES or "string" in kind or kind == "bool":
            stat["value_counts"] = sorted(Counter(vals).items())
        elif "timestamp" not in kind:
            stat.update(min=min(vals, default=None), max=max(vals, default=None),
                        mean=statistics.fmean(vals) if vals else None,
                        median=statistics.median(vals) if vals else None)
        summary[name] = stat
    diff = {k: [pinned.get(k), schema.get(k)] for k in pinned.keys() | schema.keys()
            if pinned.get(k) != schema.get(k)}
    pickup = next(k for k in schema if k.endswith("pickup_datetime"))
    order = [pickup] + [k for k in schema if k != pickup]
    sample = random.Random(int(digest(meta["case_id"]), 16)).sample(rows, min(200, len(rows)))
    sample.sort(key=lambda r: tuple((r[k] is None, r[k]) for k in order))
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(schema)
    for row in sample:
        writer.writerow(f"{row[k]:.2f}" if isinstance(row[k], float) else row[k] for k in schema)
    text = "\n".join(("[header]", canonical(header), "[summary]", canonical(summary),
                      "[schema_diff]", canonical(diff), "[sample]", stream.getvalue()))
    check_tokens(text)
    return text
