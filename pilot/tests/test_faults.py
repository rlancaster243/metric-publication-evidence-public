import unittest

from pilot import sqlrun
from pilot.generator.faults import REFERENCE_SQL, W_US
from pilot.tests.test_generator import GeneratedCases, load_json, read_case


class FaultTests(GeneratedCases):
    def cases(self, family):
        return [
            (t, r) for t, r in zip(self.table["templates"], self.results) if t["family"] == family
        ]

    def ref_and_got(self, r):
        return sqlrun.run(r.bundle_dir, REFERENCE_SQL), sqlrun.run(r.bundle_dir)

    def test_n1_equal_count_different_set(self):
        self.assertTrue(self.cases("N1"))
        for t, r in self.cases("N1"):
            ref, got = self.ref_and_got(r)
            self.assertEqual(len(got), len(ref), t["template_id"])
            self.assertNotEqual(set(got), set(ref), t["template_id"])

    def test_n2_count_too_high(self):
        self.assertEqual(len(self.cases("N2")), 3)
        for t, r in self.cases("N2"):
            ref, got = self.ref_and_got(r)
            self.assertGreater(len(got), len(ref), t["template_id"])
            self.assertTrue(set(ref) <= set(got), t["template_id"])

    def test_n3_boundary_user_wrong(self):
        self.assertEqual(len(self.cases("N3")), 3)
        for t, r in self.cases("N3"):
            ref, got = self.ref_and_got(r)
            diff = set(ref) ^ set(got)
            self.assertEqual(len(diff), 1, t["template_id"])
            (user,) = diff
            case = read_case(r.bundle_dir)
            a = case["anchors"][user]
            times = [x for u, x in case["events"] if u == user and x is not None]
            variant = t["fault_variant"]
            if variant == "lt_at_a_plus_w":
                self.assertIn(user, ref)
                self.assertIn(a + W_US, times)
            elif variant == "ge_at_a":
                self.assertIn(user, got)
                self.assertIn(a, times)
            else:
                self.assertIn(user, ref)
                day = 86_400_000_000
                self.assertTrue(any(x > a and x // day == a // day for x in times))

    def test_reference_families_use_reference_query(self):
        for family in (None, "P1", "P2", "P3"):
            for t, r in self.cases(family):
                sql = (r.bundle_dir / "candidate.sql").read_bytes().decode("utf-8")
                self.assertEqual(sql, REFERENCE_SQL, t["template_id"])

    def test_p1_incomplete_coverage(self):
        self.assertTrue(self.cases("P1"))
        for t, r in self.cases("P1"):
            case = read_case(r.bundle_dir)
            short = [u for u, a in case["anchors"].items() if a + W_US > case["hwm"]]
            self.assertEqual(len(short), 1, t["template_id"])
            manifest = load_json(r.bundle_dir / "coverage_manifest.json")
            self.assertEqual(manifest["high_water_mark_us"], case["hwm"])

    def test_p2_stale_approval(self):
        self.assertTrue(self.cases("P2"))
        for t, r in self.cases("P2"):
            current = (r.bundle_dir / "candidate.sha256").read_bytes().decode("utf-8").strip()
            approval = load_json(r.bundle_dir / "approval.json")
            self.assertNotEqual(approval["approved_candidate_sha256"], current)

    def test_p3_no_receipt(self):
        self.assertTrue(self.cases("P3"))
        for t, r in self.cases("P3"):
            self.assertFalse((r.bundle_dir / "receipt.json").exists())
            history = load_json(r.bundle_dir / "release_history.json")
            self.assertNotIn("execute", [e["type"] for e in history["events"]])

    def test_non_p1_coverage_complete(self):
        for t, r in zip(self.table["templates"], self.results):
            if t["family"] == "P1":
                continue
            case = read_case(r.bundle_dir)
            for a in case["anchors"].values():
                self.assertGreaterEqual(case["hwm"], a + W_US, t["template_id"])


if __name__ == "__main__":
    unittest.main()
