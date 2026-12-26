"""Deterministic internal previews. Keep truth, adjudication and freeze metadata outside bundles."""
import random
from pathlib import Path
from . import corpus, de_faults, notes, serialize, reference


def schedule(split):
    if split not in ("G8", "A", "B"):
        raise ValueError("Expected G8, A or B")
    for m in range(12):
        month = f"{corpus.YEARS[split]}-{m+1:02}"
        families = [s + str(1 + (m+i) % 4) for s in "ST"
                    for i in range(1 if split == "G8" else 3)]
        if split != "G8":
            families += [f"C{1+(m+i)%4}" for i in range(7)] + ["CLEAN"] * 4
        rng = random.Random("run14-" + month)
        rng.shuffle(families)
        c_index = 0
        for i, family in enumerate(families):
            public = None
            if family.startswith("C") and family != "CLEAN":
                public = (c_index + m) % 2 == 0
                c_index += 1
            yield month, i, family, public


def extract(entry, split, month, days):
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    path = corpus.verify_file(entry["file"], entry)
    source = pq.ParquetFile(path)
    schema = source.schema_arrow
    if source.metadata.num_rows != entry["rows"] or schema.names != entry["columns"]:
        raise ValueError("Pinned footer mismatch")
    pickup = next(k for k in schema.names if k.endswith("pickup_datetime"))
    yellow = pickup.startswith("tpep")
    batches = []
    for batch in source.iter_batches(batch_size=131072):
        zones = batch.column("PULocationID")
        reserved = pc.is_in(zones, value_set=pa.array(corpus.RESERVED_ZONES))
        mask = reserved if split == "G8" else pc.invert(reserved)
        if yellow:
            mask = pc.and_(mask, pc.is_in(zones, value_set=pa.array([140, 141])))
        small = batch.filter(mask)
        times = small.column(pickup)
        keep = pc.and_(pc.equal(pc.year(times), int(month[:4])), pc.equal(pc.month(times), int(month[-2:])))
        batches.append(small.filter(pc.and_(keep, pc.is_in(pc.day(times), value_set=pa.array(days)))))
    table = pa.Table.from_batches(batches)
    for day in days:
        part = table.filter(pc.equal(pc.day(table[pickup]), day))
        rows = part.to_pylist()
        if len(rows) < 200 or not all(corpus.eligible(split, r[pickup], r["PULocationID"]) for r in rows):
            raise ValueError(f"Review quota or split for {path.name} day {day}: {len(rows)}")
        yield day, part, rows, {f.name: str(f.type) for f in schema}


def build_cases(directory, split="G8"):
    import pyarrow.parquet as pq
    from .arms import bundle_hash
    output = Path(directory)
    entries = {e["file"]: e for e in corpus.load_manifest(False)["parquets"] if e["valid"]}
    reports = corpus.monthly_reports()
    groups = {}
    for month, index, family, public in schedule(split):
        fleet = "Green" if split == "G8" or index % 2 == 0 else "Yellow"
        day = index + (1 if split == "G8" else 4)
        groups.setdefault((month, fleet), {})[day] = (family, public)
    cases = []
    for (month, fleet), specs in groups.items():
        name = f"{fleet.lower()}_tripdata_{month}.parquet"
        entry = entries[name]
        for day, part, rows, pinned in extract(entry, split, month, list(specs)):
            family, public = specs[day]
            key = dict(month=month, fleet=fleet, days=[day], zones=sorted({r["PULocationID"] for r in rows}))
            case_id = corpus.digest(corpus.canonical(key))[:20]
            base = output / case_id
            base.mkdir(parents=True)
            pq.write_table(part, base / "slice.parquet")
            meta = dict(case_id=case_id, split=split, source_month=month, source_file=name,
                        source_file_sha256=entry["sha256"], slice_key=key, row_count=len(rows),
                        slice_sha256=corpus.file_sha256(base / "slice.parquet"))
            schema = {f.name: str(f.type) for f in part.schema}
            text = serialize.serialize(rows, meta, schema, pinned)
            (base / "slice.txt").write_text(text)
            result, excluded = de_faults.replay(base, rows, family, f"{month}-{day:02}-{fleet}")
            report = reports[month, fleet]
            (base / "analysis_note.md").write_text(notes.note(family, result, rows, report, fleet, public))
            (base / "monthly_report.json").write_text(corpus.canonical(report))
            replay = de_faults.CHANGES.get(family)
            found = reference.reference_pipeline(base, rows)
            if found != ([family] if replay else []):
                raise ValueError(f"Blind adjudication required for {case_id}: {found}")
            near = family == "CLEAN" and excluded > 0
            tag = "real_table_etl_replay" if replay else "organic_wild" if near else "analysis_note_authored"
            meta.update(bundle_sha256=bundle_hash(base), family=family, provenance_tag=tag, near_miss=near, replay=replay,
                        reference=found, bundle_dir=str(base.resolve()))
            if public is not None:
                meta["memorization"] = "memorizable" if public else "non_memorizable"
            cases.append(meta)
    if split != "G8" and sum(c["near_miss"] for c in cases) < 24:
        raise ValueError("Near-miss quota unmet")
    log = corpus.split_log(cases)
    log["reference_sha256"] = reference.reference_pipeline_sha256()
    (output / "split_log.json").write_text(corpus.canonical(log))
    (output / "cases.json").write_text(corpus.canonical(cases))
    return cases
