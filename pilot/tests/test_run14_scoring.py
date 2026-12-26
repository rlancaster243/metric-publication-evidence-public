import json
from pilot.run14 import adapters, corpus
import unittest
from unittest.mock import patch
from pilot.run14 import DE, scoring as s, slices


def evaluation(split="A"):
    cases, rows = [], []
    for m, i, family, public in slices.schedule(split):
        key = f"private-{m}-{i}"
        case = dict(case_id=key, split=split, bundle_sha256=corpus.digest(key), source_month=m, family=family, provenance_tag="example",
                    reference=[family] if family in DE else [])
        if public is not None:
            case["memorization"] = "memorizable" if public else "non_memorizable"
        cases.append(case)
        for arm in s.ARMS:
            guarded = arm.startswith("GTL")
            fail = guarded and family in DE
            hold = fail or family.startswith("C") and family != "CLEAN"
            for rep in range(3):
                model = adapters.S1 if arm.endswith("S1") else adapters.B
                ms = 0 if fail else 10 if arm.endswith("S1") else 100
                rows.append(dict(arm=arm, consumer_id=model, model_version=model+"-v1", split=split,
                                 run_mode="live", bundle_sha256=case["bundle_sha256"],
                                 certificate_sha256=corpus.digest("cert"+key), checker_sha256="a"*64,
                                 input_valid=True, replicate=rep, case_id=key, decision="HOLD" if hold else "PUBLISH",
                                 reason_code=family if hold else "CLEAN", source="gate_fail" if fail else "cache_hit" if guarded else "live",
                                 prompt_sha256="b"*64, raw_response_sha256="c"*64,
                                 consumer_ms=ms, latency_ms=ms+int(guarded),
                                 cost_usd=0 if fail else .001 if arm.endswith("S1") else .01,
                                 gate_ms=int(guarded)))
    return cases, rows


class Statistics(unittest.TestCase):
    def test_exact(self):
        self.assertEqual(s.mcnemar_two_sided(0, 0), 1.)
        self.assertEqual(s.mcnemar_two_sided(8, 0), .0078125)
        self.assertGreater(s.mcnemar_two_sided(7, 0), s.ALPHA)
        self.assertEqual(s.mcnemar_two_sided(1, 9), 22/1024)
        for i, value in enumerate((.0605, .0951, .1254)):
            self.assertAlmostEqual(s.cp_upper(i, 48), value, places=4)

    def test_newcombe(self):
        lo, hi = s.newcombe10(58, 5, 12, 9)
        self.assertAlmostEqual(lo, -.2014558366)
        self.assertAlmostEqual(hi, .0341130911)
        self.assertEqual(s.newcombe10(58, 12, 5, 9), (-hi, -lo))
        self.assertAlmostEqual(s.newcombe10(58, 5, 12, 9, s.Z95)[1], .0122709931)
        self.assertGreater(s.newcombe10(84, 0, 0, 0)[1], 0)

    def test_one_sided_cap(self):
        stats = s.paired([1]*9+[0]*75, [0]*9+[1]+[0]*74, list(range(12))*7, fp=True)
        self.assertEqual(stats["cells"], (0, 9, 1, 74))
        self.assertAlmostEqual(stats["diff"]*100, 9.52, places=2)
        self.assertAlmostEqual(stats["upper95"]*100, 16.45, places=2)
        self.assertEqual(s.classify_h2(0, .2, stats["diff"], stats["upper95"], True), s.YES)
        self.assertAlmostEqual(stats["robust"][1], stats["diff"] + s.Z_UPPER95 * stats["robust_se"])

    def test_h2_precedence_and_caps(self):
        for args, expected in [
            ((-.30, 0., .1, .18, True), s.UNKNOWN),
            ((-.15, -.001, .1, .18, True), s.NO),
            ((-.14, .02, .10, .18, True), s.YES),
            ((-.14, .02, .10, .18, False), s.UNKNOWN),
            ((-.31, .01, .100001, .18, True), s.NO),
            ((-.09, .1, 0., .180001, True), s.NO),
        ]:
            self.assertEqual(s.classify_h2(*args), expected)

    def test_ties_and_errors(self):
        right = dict(decision="HOLD", reason_code="S1")
        wrong = dict(decision="HOLD", reason_code="T1")
        publish = dict(decision="PUBLISH", reason_code="CLEAN")
        self.assertEqual(s.majority([right, wrong, publish], "S1"), "tie")
        for status in ("format_failure", "timeout", "escalation"):
            error = dict(publish, status=status)
            self.assertEqual(s.majority([right, wrong, error], "S1"), "wrong_reason")
            self.assertEqual(s.outcome(error, "CLEAN"), "false_hold")
        with self.assertRaises(ValueError):
            s.majority([right, wrong], "S1")

    def test_clustering(self):
        self.assertEqual(s.icc([[1]*3, [0]*3]), 1)
        self.assertIsNone(s.icc([[1]*3]*4))
        months = [m for m in range(12) for _ in range(6)]
        diffs = [1]*12+[0]*60
        stats = s.paired(diffs, [0]*72, months, superiority=True)
        self.assertEqual(stats, s.paired(diffs, [0]*72, months, superiority=True))
        self.assertAlmostEqual(stats["ICC_month"], 1)
        self.assertGreater(stats["robust_p"], s.ALPHA)
        verdict = s._superiority({"pair": stats})
        self.assertEqual(verdict["verdict"], s.YES)
        self.assertEqual(verdict["clustering_flag"], "cannot tell under clustering")


class Aggregate(unittest.TestCase):
    def test_balanced_full_report(self):
        cases, rows = evaluation()
        report = s.score(cases, rows, dict.fromkeys(s.LEDGER, True))
        self.assertNotIn("private-", json.dumps(report))
        for i in range(1, 7):
            self.assertEqual(report[f"H{i}"]["verdict"], s.YES)
        self.assertEqual(report["H2"]["accuracy"]["n"], 84)
        self.assertEqual(report["H2"]["by_memorization"]["memorizable"]["accuracy"]["n"], 42)
        self.assertEqual(report["H4"]["pairs"]["GTL-B vs AL-B"]["n"], 72)
        self.assertEqual(report["H5"]["pairs"]["GTL-S1 vs G0-B"]["n"], 156)
        self.assertEqual(set(report["H5"]["by_stratum"]), set("STC"))
        arm = report["arms"]["GTL-S1"]
        self.assertEqual(arm["n"], 204)
        self.assertEqual(len(arm["by_source_month"]), 12)
        self.assertEqual(arm["by_provenance_tag"]["example"]["correct"], 204)

    def test_ties_errors_and_missing_evidence(self):
        cases, rows = evaluation()
        ids = [c["case_id"] for c in cases if c["family"] == "CLEAN"][:2]
        tie_case = next(c["case_id"] for c in cases if c["family"] == "C1")
        for r in rows:
            if r["arm"].endswith("-S1"):
                if r["case_id"] in ids:
                    r["status"] = "timeout"
                if r["case_id"] == tie_case:
                    if r["replicate"] == 1:
                        r["error"] = "format_failure"
                    if r["replicate"] == 2:
                        r.update(decision="PUBLISH", reason_code="CLEAN")
        result = s.score(cases, rows)
        self.assertEqual(result["arms"]["GTL-S1"]["tie_count"], 1)
        self.assertEqual(result["arms"]["GTL-S1"]["disagreement_rate"], 1/204)
        self.assertEqual(result["H3"]["verdict"], s.NO)
        self.assertEqual(result["H6"]["verdict"], s.NO)

    def test_role_bindings(self):
        cases, rows = evaluation()
        for change in (dict(consumer_id=adapters.B), dict(model_version=adapters.B+"-v1"),
                       dict(consumer_id="unknown"), dict(model_version=adapters.B)):
            bad = [dict(r, **change) if r["arm"].endswith("-S1") else r for r in rows]
            with self.subTest(change=change), self.assertRaises(ValueError):
                s.score(cases, bad)

    def test_cached_latency_cannot_change_h2(self):
        cases, rows = evaluation()
        for row in rows:
            if row["arm"].endswith("-S1") and row["source"] != "gate_fail":
                row.update(consumer_ms=100, latency_ms=100+row["gate_ms"], cost_usd=.01)
        self.assertEqual(s.score(cases, rows)["H2"]["verdict"], s.UNKNOWN)
        for row in rows:
            if row["arm"] == "GTL-S1" and row["source"] == "cache_hit":
                row.update(consumer_ms=0, latency_ms=row["gate_ms"], cost_usd=0)
        with self.assertRaisesRegex(ValueError, "Cache parity"):
            s.score(cases, rows)

    def test_guarded_evidence(self):
        cases, rows = evaluation()
        for source, changes in (("cache_hit", {"prompt_sha256": "d"*64, "raw_response_sha256": "e"*64,
                                               "latency_ms": 0, "decision": "", "reason_code": ""}),
                                ("gate_fail", {"consumer_ms": 1, "cost_usd": .01, "decision": "PUBLISH"})):
            row = next(r for r in rows if r["arm"] == "GTL-B" and r["source"] == source)
            for field, value in changes.items():
                with self.subTest(field=field), self.assertRaises(ValueError), patch.dict(row, {field: value}):
                    s.score(cases, rows)

    def test_record_guards(self):
        cases, rows = evaluation()
        for changes in (dict(status="dry_run"), dict(run_mode="dry_run"), dict(consumer_id="different"),
                        dict(model_version="different"), dict(bundle_sha256="0"*64), dict(split="B")):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                s.score(cases, [dict(rows[0], **changes)] + rows[1:])
        mixed = [dict(r, bundle_sha256="0"*64) if r["arm"] == "GTL-S1" else r for r in rows]
        with self.assertRaises(ValueError):
            s.score(cases, mixed)
        dry = [dict(r, run_mode="dry_run") for r in rows]
        with self.assertRaises(ValueError):
            s.score(cases, dry)
        preview = s.score(cases, dry, allow_dry_preview=True, alpha=s.JOINT_ALPHA)
        self.assertEqual(preview["run_mode"], "dry_run")
        self.assertEqual(preview["alpha"], .05/12)

    def test_invalid_input_and_memorization(self):
        cases, rows = evaluation()
        key = next(c["case_id"] for c in cases if c["family"] == "S1")
        private = {c["case_id"] for c in cases if c.get("memorization") == "non_memorizable"}
        for r in rows:
            if r["case_id"] == key:
                r["input_valid"] = False
                self.assertEqual(s.outcome(r, "S1"), "wrong_reason")
            if r["case_id"] in private:
                r["decision"] = "PUBLISH"
        report = s.score(cases, rows, dict.fromkeys(s.LEDGER, True))
        self.assertEqual(report["H6"]["verdict"], s.NO)
        self.assertFalse(report["H6"]["items"]["valid_inputs"])
        self.assertTrue(report["arms"]["GTL-S1"]["memorization_risk"])

    def test_matching_and_drift(self):
        cases, rows = evaluation("B")
        lora = [dict(r, consumer_id=adapters.LORA, model_version=adapters.LORA+"-v1") if r["arm"].endswith("S1") else r for r in rows]
        result = s.compare_set_b(cases, rows, lora)
        self.assertEqual(result["GTL-S1"]["C"]["n"], 84)
        a = s.score(*evaluation())
        b = s.score(cases, rows)
        self.assertTrue(all(row["difference"] == 0 for row in s.drift_table(a, b)))
        with self.assertRaises(ValueError):
            s.compare_set_b(cases, rows, rows)
        with self.assertRaises(ValueError):
            s.compare_set_b(evaluation()[0], rows, lora)
        lora[0] = dict(lora[0], bundle_sha256="0"*64)
        with self.assertRaises(ValueError):
            s.compare_set_b(cases, rows, lora)

    def test_missing_duplicate_and_mixed(self):
        cases, rows = evaluation()
        for bad in (rows[:-1], rows+[rows[0]]):
            with self.assertRaises(ValueError):
                s.score(cases, bad)
        cases[0]["source_month"] = "2025-01"
        with self.assertRaises(ValueError):
            s.score(cases, rows)
