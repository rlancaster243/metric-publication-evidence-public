import datetime
from collections import Counter
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pilot.run14 import DE, arms, checks, corpus, de_faults, gate, reference, runner, serialize, slices


def require_corpus(test):
    manifest = corpus.root() / "corpus_manifest_v3.json"
    if not manifest.is_file():
        test.skipTest(f"External NYC TLC corpus manifest missing at {manifest}")


def require_binaries(test, *, analytics=False):
    names = ("pipeline", "retention", "guard") if analytics else ("pipeline",)
    paths = {}
    missing = []
    for name in names:
        var = f"MPE_{name.upper()}_BIN"
        path = Path(os.getenv(var, gate.BIN / name)).resolve()
        if not path.is_file():
            if var in os.environ:
                test.fail(f"{var} points to missing {name} binary: {path}")
            missing.append(f"missing {name} binary at {path} ({var} unset)")
        paths[name] = path
    if missing:
        test.skipTest(", ".join(missing))

    # Analytics resolves both executables relative to gate.BIN.
    if analytics and ("MPE_RETENTION_BIN" in os.environ or "MPE_GUARD_BIN" in os.environ):
        folder = Path(test.enterContext(tempfile.TemporaryDirectory()))
        for name, path in paths.items():
            (folder / name).symlink_to(path)
        test.enterContext(patch.object(gate, "BIN", folder))
    return paths["pipeline"]


def fixture(base, family):
    rows = [dict(PULocationID=z, payment_type=p, fare_amount=f) for z, p, f in
            [(10, 1, 8), (11, 2, 7), (11, 1, 2), (10, 0, 5), (11, None, -2)]]
    result, _ = de_faults.replay(base, rows, family, "p")
    return rows, result


def activity_features(case):
    folder = Path(case["bundle_dir"]) / "pipeline"
    manifest = json.loads((folder/"partition_manifest.json").read_text())
    k = len(manifest["partitions"])
    zero = json.loads((folder/"lineage_counts.json").read_text())["rows_quarantined"] == 0
    loads, commits, marks = [
        [json.loads(line) for line in (folder/f"{name}_log.jsonl").read_text().splitlines()]
        for name in ("load", "commit", "watermark")]
    origin = min(e["started_at"] for e in loads) // 120
    index = {p["partition_id"]: i for i, p in enumerate(manifest["partitions"])}
    writes = Counter(c["partition_id"] for c in commits)
    delayed = []
    for e in loads:
        pid = e["partition_id"]
        offset = e["started_at"] // 120 - origin - index[pid]
        if offset > 0 and e["started_at"] < manifest["publish_at"]:
            if e["attempt_id"] != corpus.digest(pid + "/retry")[:16]:
                raise AssertionError("Unexpected delayed attempt ID")
            delayed.append((offset, writes[pid], e["aborted_at"] is not None))
    active = [e for e in loads if e["aborted_at"] is None]
    attempts = Counter(e["partition_id"] for e in loads)
    first, retries = {}, []
    for event in active:
        if event["started_at"] <= manifest["publish_at"]:
            pid = event["partition_id"]
            residue = event["started_at"] % 120
            if pid in first:
                retries.append(residue)
            else:
                first[pid] = residue
    written = {(c["partition_id"], c["attempt_id"]) for c in commits}
    orders = {}
    for c in commits:
        pid = c["partition_id"]
        orders[pid] = orders.get(pid, "") + ("B" if c["backfill_range"] else "O")
    pairs = Counter(orders.values())
    if set(pairs) - {"O", "B", "OB", "BO", "BB"}:
        raise AssertionError(f"Unexpected partition write order: {pairs}")
    ranges = [c["backfill_range"] for c in commits if c["backfill_range"] is not None]
    gaps = [b["committed_at"] - a["committed_at"] for a, b in zip(commits, commits[1:])]
    return dict(starts=list(first.values()), retries=retries, month=case["source_month"], k=k, zero=zero, loads=len(loads), commits=len(commits),
                delayed=delayed, tick=sum(m["at"] % 10 == 0 for m in marks),
                extra_loads=len(loads)-k, extra_commits=len(commits)-k,
                aborted=len(loads)-len(active), active=len(active), extra_active=len(active)-k,
                ordinary=len(commits)-len(ranges), backfills=len(ranges), distinct=len(set(ranges)),
                range_first=pairs["BO"], ordinary_first=pairs["OB"],
                repeated=len(ranges)-len(set(ranges)), attempts=tuple(sorted(attempts.values())),
                uncommitted=sum((e["partition_id"], e["attempt_id"]) not in written for e in active),
                late=sum(e["started_at"] % 120 > 16 for e in loads),
                late_active=sum(e["started_at"] % 120 > 16 for e in active),
                short_gaps=sum(g < 30 for g in gaps), min_gap=min(gaps))


def lookup_groups(cases, names):
    groups = {}
    for family, features in cases:
        key = tuple(features[n] for n in names.split())
        groups.setdefault(key, Counter())[family] += 1
    return groups


class CorpusTest(unittest.TestCase):
    def test_pins(self):
        require_corpus(self)
        manifest = corpus.load_manifest(False)
        self.assertEqual(sum(p["valid"] for p in manifest["parquets"]), 72)
        self.assertEqual(len(set(corpus.RESERVED_ZONES)), 25)
        self.assertEqual(tuple(sorted(corpus.RESERVED_ZONES)), corpus.RESERVED_ZONES)
        self.assertEqual(corpus.reserved_zones_sha256(), corpus.digest(corpus.canonical(corpus.RESERVED_ZONES)))
        self.assertEqual(corpus.monthly_reports()["2024-01", "Yellow"],
                         dict(credit_percent=82, trips_per_day=94742))
        self.assertEqual(corpus.slice_keys_sha256(["a", "b"]), corpus.slice_keys_sha256(["b", "a"]))

    def test_manifest_tampering(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, MPE_RUN14_CORPUS_DIR=d):
            (Path(d)/"corpus_manifest_v3.json").write_text("{}")
            with self.assertRaises(ValueError):
                corpus.load_manifest()

    def test_splits(self):
        for year in (2024, 2025):
            for zone in (74, 141):
                for day in (1, 3, 4, 29):
                    dt = datetime.date(year, 1, day)
                    dev = zone == 74 or day <= 3
                    self.assertEqual(corpus.eligible("G8", dt, zone), year == 2024 and zone == 74 and day <= 3)
                    self.assertEqual(corpus.eligible("A", dt, zone), year == 2024 and not dev)
                    self.assertEqual(corpus.eligible("B", dt, zone), year == 2025 and not dev)
        self.assertFalse(corpus.eligible("train", datetime.date(2023, 3, 31), 74))
        self.assertTrue(corpus.eligible("train", datetime.date(2023, 4, 1), 74))

    def test_quotas(self):
        for split in ("A", "B"):
            plan = list(slices.schedule(split))
            self.assertEqual(len(plan), 204)
            self.assertEqual(Counter(m for m, *_ in plan).most_common(), [(f"{corpus.YEARS[split]}-{i:02}", 17)
                                                                         for i in range(1, 13)])
            self.assertEqual(Counter(f for _, _, f, _ in plan),
                             {**{k: 9 for k in DE}, **{f"C{i}": 21 for i in range(1, 5)}, "CLEAN": 48})
            self.assertEqual(sum(p is True for *_, p in plan), 42)

    def test_serialization(self):
        rows = [dict(tpep_pickup_datetime=i, amount=i+.125 if i else None,
                     payment_type=i % 3) for i in reversed(range(250))]
        meta = dict(case_id="xyz", source_file="x", source_month="2024-01", source_file_sha256="f", slice_key={})
        schema = dict(tpep_pickup_datetime="timestamp[us]", amount="double", payment_type="int64")
        def render():
            return serialize.serialize(rows, meta, schema, dict(schema, amount="int"))
        text = render()
        self.assertEqual(text, render())
        summary = json.loads(text.splitlines()[3])
        self.assertEqual(summary["amount"]["median"], 125.125)
        self.assertEqual(summary["amount"]["null_count"], 1)
        self.assertEqual(summary["payment_type"]["value_counts"], [[0, 84], [1, 83], [2, 83]])
        self.assertEqual(json.loads(text.splitlines()[5]), {"amount": ["int", "double"]})
        sample = text.splitlines()[8:]
        self.assertEqual(len(sample), 200)
        self.assertEqual(sample, sorted(sample, key=lambda s: int(s.split(",")[0])))
        self.assertIn(".12,", text)
        meta["case_id"] = "different"
        self.assertNotEqual(text, render())
        with self.assertRaises(ValueError):
            serialize.check_tokens("a"*175000)


class GateTest(unittest.TestCase):
    def test_partition_activity(self):
        for family in ("S1", "S2", "S3", "S4"):
            with self.subTest(family=family), tempfile.TemporaryDirectory() as d:
                base = Path(d)
                rows, _ = fixture(base, family)
                folder = base / "pipeline"
                manifest = json.loads((folder/"partition_manifest.json").read_text())
                ids = [p["partition_id"] for p in manifest["partitions"]]
                self.assertTrue(10 <= len(ids) <= 12)
                self.assertEqual(len(set(ids)), len(ids))
                publish = manifest["publish_at"]

                def log(name):
                    return [json.loads(line) for line in (folder/f"{name}_log.jsonl").read_text().splitlines()]

                loads, commits, marks = map(log, ("load", "commit", "watermark"))
                for event in loads + commits:
                    self.assertRegex(event["attempt_id"], r"^[0-9a-f]{16}$")
                for load in loads:
                    self.assertGreaterEqual(load["started_at"], 1704067200)
                    if load["aborted_at"] is not None:
                        self.assertTrue(load["started_at"] < load["aborted_at"] < publish)
                self.assertGreaterEqual(sum(e["aborted_at"] is not None for e in loads), 2)
                ranges = Counter(c["backfill_range"] for c in commits if c["backfill_range"])
                self.assertGreaterEqual(list(ranges.values()).count(1), 2)
                self.assertEqual([m["coverage"] for m in marks], list(range(1, len(ids)+1)))
                times = [m["at"] for m in marks]
                self.assertEqual(times, sorted(set(times)))
                self.assertTrue(1704067200 <= times[0] < times[-1] < publish)
                first = {p: min(c["committed_at"] for c in commits if c["partition_id"] == p) for p in ids}
                attempts = {(e["partition_id"], e["attempt_id"]): e for e in loads}
                self.assertEqual(len(attempts), len(loads))
                for c in commits:
                    load = attempts[c["partition_id"], c["attempt_id"]]
                    self.assertIsNone(load["aborted_at"])
                    self.assertTrue(load["started_at"] < c["committed_at"] < publish)
                if family == "S1":
                    target, = [p for p in ids if len({c["attempt_id"] for c in commits
                                                      if c["partition_id"] == p}) > 1]
                elif family == "S2":
                    span, = [r for r, count in ranges.items() if count > 1]
                    target = next(c["partition_id"] for c in commits if c["backfill_range"] == span)
                elif family == "S3":
                    target, = [p for p, t in zip(ids, times) if first[p] >= t]
                else:
                    written = {c["attempt_id"] for c in commits}
                    target, = [e["partition_id"] for e in loads
                               if e["started_at"] <= publish and e["aborted_at"] is None and e["attempt_id"] not in written]
                self.assertIn(target, ids[1:-1])
                self.assertEqual(reference.reference_pipeline(base, rows), [family])

    def test_small_loss_and_snapshot(self):
        rows = [dict(PULocationID=10, payment_type=1, fare_amount=9,
                     lpep_pickup_datetime=datetime.datetime(2024, 4, 1, h)) for h in range(24)]
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            de_faults.replay(base, rows, "T2", "p")
            counts = json.loads((base/"pipeline/lineage_counts.json").read_text())
            delta = counts["rows_in"] - counts["rows_out"] - counts["rows_quarantined"]
            self.assertIn(delta, (1, 2, 3))
            self.assertEqual(len(json.loads((base/"metrics.json").read_text())), len(rows)-delta)
        with tempfile.TemporaryDirectory() as d, self.assertRaisesRegex(ValueError, "No eligible"):
            de_faults.replay(Path(d), [dict(rows[0], payment_type=None)], "T2", "p")
        positions = set()
        for key in ("p", "q", "r"):
            with tempfile.TemporaryDirectory() as d:
                base = Path(d)
                de_faults.replay(base, rows, "T4", key)
                plan = json.loads((base/"pipeline/transform_plan.json").read_text())
                cohort, numerator = plan["cohort_snapshot_id"], plan["numerator_snapshot_id"]
                for snapshot in (cohort, numerator):
                    self.assertRegex(snapshot, r"^snap-2024-04-01-[0-9a-f]{12}$")
                pos, = [i for i, (x, y) in enumerate(zip(cohort, numerator)) if x != y]
                positions.add(pos)
        self.assertGreater(len(positions), 1)

    def test_activity_budget_and_timing(self):
        budgets = set()
        offsets = {f: set() for f in ("S1", "S2", "S3", "S4")}
        for month in range(1, 13):
            key = f"2024-{month:02}-01-Green"
            for family in ("CLEAN", *DE):
                with tempfile.TemporaryDirectory() as d:
                    folder = Path(d)
                    manifest, _ = de_faults._trace(folder, [], key, family)
                    k = len(manifest["partitions"])
                    loads, commits, marks = [
                        [json.loads(line) for line in (folder/f"{name}_log.jsonl").read_text().splitlines()]
                        for name in ("load", "commit", "watermark")]
                    if family == "CLEAN":
                        background = loads, commits
                        budgets.add((len(loads)-k, len(commits)-k))
                    for log, benign, extra in ((loads, background[0], family in ("S1", "S4")),
                                               (commits, background[1], family in ("S1", "S2"))):
                        self.assertEqual(len(log), len(benign) + extra)
                        self.assertTrue(all(event in log for event in benign))
                    first = {}
                    for c in commits:
                        pid = c["partition_id"]
                        first.setdefault(pid, c["committed_at"])
                        if family in ("S1", "S2") and c["committed_at"] > first[pid]:
                            if c not in background[1]:
                                offsets[family].add(c["committed_at"] - first[pid])
                    if family == "S3":
                        offsets[family].update(t-m["at"] for t, m in zip(first.values(), marks) if t > m["at"])
                    if family == "S4":
                        offsets[family].update(e["started_at"]-first[e["partition_id"]] for e in loads
                                               if e["aborted_at"] is None and
                                               first[e["partition_id"]] < e["started_at"] < manifest["publish_at"])
        self.assertGreater(len(budgets), 1)
        for family, values in offsets.items():
            self.assertGreater(len(values), 1, family)

    def test_clocks_independent_of_attempt_ids(self):
        # Change only the public IDs, keeping case and clock seeds fixed.
        def relabel(key):
            if key.startswith("2024-01-01-Green-"):
                return corpus.digest("renamed/" + key)
            return corpus.digest(key)

        def clocks(folder, family):
            de_faults._trace(folder, [], "2024-01-01-Green", family)
            events, ids = [], []
            for name in ("load", "commit", "watermark"):
                for line in (folder/f"{name}_log.jsonl").read_text().splitlines():
                    event = json.loads(line)
                    if "attempt_id" in event:
                        ids.append(event.pop("attempt_id"))
                    events.append(event)
            return events, set(ids)

        for family in ("CLEAN", "S1", "S2", "S3", "S4"):
            with self.subTest(family=family), tempfile.TemporaryDirectory() as d:
                original, ids = clocks(Path(d), family)
                with patch.object(de_faults, "digest", relabel):
                    renamed, new_ids = clocks(Path(d), family)
                self.assertTrue(ids.isdisjoint(new_ids))
                self.assertEqual(original, renamed)

    def test_catalog_and_cache(self):
        require_binaries(self, analytics=True)
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)/"bundle"
            base.mkdir()
            fixture(base, "CLEAN")
            for name in ("slice.txt", "slice.parquet", "monthly_report.json", "analysis_note.md"):
                (base/name).write_text("fixture")
            self.assertEqual(len(set(arms.CATALOG)), 14)
            self.assertEqual([n.startswith("pipeline/") for n in arms.CATALOG], [True]*6 + [False]*8)
            self.assertEqual(arms.CATALOG[6], "slice.txt")
            prompts = arms.prompts(base)
            for prompt in prompts.values():
                self.assertTrue(prompt.endswith(arms.bundle_text(base)))
            case = dict(case_id="fixture", bundle_dir=str(base), split="G8", bundle_sha256=arms.bundle_hash(base))
            records = runner.g7([case])["records"]
            for rep in range(3):
                group = {r["arm"]: r for r in records if r["replicate"] == rep}
                for role in ("B", "S1"):
                    hit, baseline = group["GTL-"+role], group["G0-"+role]
                    self.assertEqual(hit["source"], "cache_hit")
                    gate.verify_guarded(hit, baseline)
                self.assertEqual(group["AL-B"]["consumer_calls"], 1)
                self.assertEqual(group["AL-B"]["prompt_sha256"], corpus.digest(prompts["AL-B"]))
                self.assertNotEqual(group["AL-B"]["prompt_sha256"], group["G0-B"]["prompt_sha256"])

    def test_live_checker_all_families_and_sql(self):
        require_binaries(self, analytics=True)
        for family in (*DE, "C1", "C2", "C3", "C4", "CLEAN"):
            with self.subTest(family=family), tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp)
                rows, result = fixture(base, family)
                self.assertEqual(de_faults.rerun(base), result)
                self.assertEqual(json.loads((base/"result.json").read_text()), result)
                errors = [family] if family in DE else []
                self.assertEqual(reference.reference_pipeline(base, rows), errors)
                check = gate.check_bundle(base)
                self.assertEqual(check["status"], "FAIL" if errors else "PASS")
                self.assertEqual(check["reason_code"], family if errors else "CLEAN")
                self.assertGreater(check["gate_ms"], 0.)
                self.assertEqual(len(check["certificate"]["failed_properties"]), len(errors))
                self.assertNotIn("[FAIL]", checks.analytics_receipts(base))

    def test_repeated_writes(self):
        require_binaries(self)
        for family, expected in (("CLEAN", "S1"), ("S2", "S2")):
            with tempfile.TemporaryDirectory() as d:
                base = Path(d)
                rows, _ = fixture(base, family)
                log = base / "pipeline/commit_log.jsonl"
                lines = log.read_text().splitlines()
                repeated = next(line for line in lines
                                if bool(json.loads(line)["backfill_range"]) == (family == "S2"))
                log.write_text(log.read_text() + repeated + "\n")
                self.assertEqual(reference.reference_pipeline(base, rows), [expected])
                self.assertEqual(gate.check_bundle(base)["reason_code"], expected)

    def test_mark_order_and_boundary(self):
        require_binaries(self)
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            rows, _ = fixture(base, "CLEAN")
            publish = json.loads((base/"pipeline/partition_manifest.json").read_text())["publish_at"]
            for marks in ([(4, 1), (5, 0)], [(5, 1), (4, 1)], [(4, 1), (4, 1)], [(7, 1)], [(8, 1)],
                          [(4, 0), (5, 1), (6, 1)]):
                log = base / "pipeline/watermark_log.jsonl"
                log.write_text("".join(json.dumps(dict(at=publish-7+t, coverage=k))+"\n" for t, k in marks))
                expected = [] if len(marks) == 3 else ["S3"]
                self.assertEqual(reference.reference_pipeline(base, rows), expected)
                self.assertEqual(gate.check_bundle(base)["reason_code"], expected[0] if expected else "CLEAN")

    def test_early_mark_and_abort(self):
        require_binaries(self)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            rows, _ = fixture(base, "S4")
            folder = base/"pipeline"
            loads = folder/"load_log.jsonl"
            commits = [json.loads(line) for line in (folder/"commit_log.jsonl").read_text().splitlines()]
            attempts = {c["attempt_id"] for c in commits}
            events = [json.loads(line) for line in loads.read_text().splitlines()]
            publish = json.loads((folder/"partition_manifest.json").read_text())["publish_at"]
            retry, = [e for e in events if e["started_at"] <= publish
                      and e["aborted_at"] is None and e["attempt_id"] not in attempts]
            retry["aborted_at"] = retry["started_at"] + 1
            loads.write_text("".join(json.dumps(e)+"\n" for e in events))
            (folder/"watermark_log.jsonl").write_text(json.dumps(dict(coverage=1, at=commits[0]["committed_at"])))
            self.assertEqual(reference.reference_pipeline(base, rows), ["S3"])
            self.assertEqual(gate.check_bundle(base)["reason_code"], "S3")
            self.assertIn("T2", reference.reference_pipeline(base, rows[:-1]))
            self.assertEqual(len(reference.reference_pipeline_sha256()), 64)

    def test_malformed_bundle_fails_closed(self):
        require_binaries(self)
        with tempfile.TemporaryDirectory() as d:
            check = gate.check_bundle(d)
            self.assertEqual(check["reason_code"], "FORMAT")
            self.assertFalse(check["certificate"]["input_valid"])
            self.assertEqual(check["certificate"]["failed_properties"], [])
            with self.assertRaises(ValueError):
                gate.decode(dict(check["certificate"], status="PASS"))


@unittest.skipUnless(importlib.util.find_spec("pyarrow"), "pyarrow required for real TLC parquet extraction")
class RealCorpusTest(unittest.TestCase):
    def test_g8(self):
        require_binaries(self)
        require_corpus(self)
        with tempfile.TemporaryDirectory() as d:
            cases = slices.build_cases(d)
            rows = [(case["family"], activity_features(case)) for case in cases]
            starts = {r for _, features in rows for r in features["starts"]}
            for family in ("S1", "S4"):
                retries = [r for f, features in rows if f == family for r in features["retries"]]
                self.assertEqual(len(retries), 3)
                self.assertGreater(len(set(retries)), 1)
                self.assertTrue(starts.issuperset(retries))
            # The next-window classifier must also flag benign retries for
            # both predictions (two commits for S1, one for S4).
            benign = {(offset, writes) for f, x in rows if f not in ("S1", "S4")
                      for offset, writes, aborted in x["delayed"] if aborted}
            self.assertTrue({(1, 2), (1, 1)} <= benign)
            for family in ("S1", "S4"):
                delays = [offset for f, x in rows if f == family
                          for offset, _, aborted in x["delayed"] if not aborted]
                self.assertEqual(len(delays), 3)
                self.assertGreater(len(set(delays)), 1)
            self.assertTrue(any(x["tick"] for f, x in rows if f != "S3"))
            limits = {
                "loads": 10, "commits": 9, "extra_loads": 9, "extra_commits": 8,
                "aborted": 5, "active": 9, "extra_active": 8, "ordinary": 8,
                "backfills": 8, "distinct": 7, "attempts": 11, "uncommitted": 8,
                "late": 12, "late_active": 10, "short_gaps": 7, "min_gap": 9,
                "extra_loads extra_commits": 11, "loads commits": 12,
                "k loads commits": 13, "k loads commits aborted distinct": 18,
                "month k loads commits zero aborted distinct": 23,
            }
            for names, limit in limits.items():
                groups = lookup_groups(rows, names)
                self.assertLessEqual(sum(max(v.values()) for v in groups.values()), limit, names)
                if " " not in names:
                    for family in ("S1", "S2", "S4"):
                        self.assertTrue(any(family in v and len(v) > 1 for v in groups.values()),
                                        (names, family))
            # Each mixed ordering count must occur in more than one family.
            # A second ordinary write on a partition would itself violate S1.
            for name in ("range_first", "ordinary_first"):
                groups = lookup_groups(rows, name)
                self.assertGreater(len(groups), 1)
                for count, families in groups.items():
                    self.assertGreater(len(families), 1, (name, count, families))
            for family in ("S1", "S4"):
                self.assertTrue(all(f["range_first"] for label, f in rows if label == family))
            # A repeated non-null range is the S2 predicate itself.
            for family, features in rows:
                self.assertEqual(features["repeated"], int(family == "S2"))
            report = checks.g8(cases)
            self.assertEqual((report["agreement"], report["live_calls"], report["n"]), (1., 0, 24))
            self.assertNotIn("passed", report)
            self.assertTrue(report["checker_agreement_passed"])
            self.assertFalse(report["sealing_authorized"])
            self.assertEqual(report["live_calibration_status"], "pending")
            self.assertEqual(len(report["source_hashes"]), 12)
            self.assertEqual(reference.reference_pipeline(cases[0]["bundle_dir"]), [cases[0]["family"]])

    def test_g7_token_ceiling_g8(self):
        require_binaries(self, analytics=True)
        require_corpus(self)
        with tempfile.TemporaryDirectory() as d:
            cases = slices.build_cases(d, "G8")
            report = runner.g7(cases)
            self.assertLess(report["max_tokens"], 50_000)
            self.assertLess(report["max_14b_total_tokens"], 32_768)
            self.assertEqual(report["sources"]["gate_fail"], 24*6)

    def test_both_years_and_g7(self):
        require_binaries(self, analytics=True)
        require_corpus(self)
        with tempfile.TemporaryDirectory() as d:
            corpus.load_manifest()
            all_cases = []
            for split in ("A", "B"):
                cases = slices.build_cases(Path(d)/split, split)
                all_cases.extend(cases)
                self.assertEqual(len(cases), 204)
                self.assertGreaterEqual(sum(c["near_miss"] for c in cases), 24)
                self.assertEqual(len({c["source_file"] for c in cases}), 24)
                for c in cases:
                    self.assertEqual(gate.check_bundle(c["bundle_dir"])["reason_code"],
                                     c["family"] if c["family"] in DE else "CLEAN")
                report = runner.g7([next(c for c in cases if c["family"] == k) for k in ("T3", "C1", "CLEAN")])
                self.assertEqual(report["sources"]["cache_hit"], 12)
                self.assertEqual(report["sources"]["gate_fail"], 6)
                self.assertLess(report["max_tokens"], 50_000)
            self.assertEqual(len(corpus.split_log(all_cases)["slice_hashes"]), 408)
