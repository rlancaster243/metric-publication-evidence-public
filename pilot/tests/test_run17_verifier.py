"""Offline unit tests for the Run 17 consumer-stage batch-amortized H2 verifier."""
import unittest

from pilot.run17 import verifier

N_PASS = 132


def _cases() -> list[dict]:
    """Set E layout: N = 204 with 17 cases per month (S 3, T 3, C 7, CLEAN 4)."""
    cases = []
    for m in range(12):
        month = f"2021-{m + 1:02d}"
        fams = ["S1", "S2", "S3", "T1", "T2", "T3"]
        fams += [f"C{1 + i % 4}" for i in range(7)]
        fams += ["CLEAN"] * 4
        for j, fam in enumerate(fams):
            cases.append({"case_id": f"e{m:02d}_{j:02d}", "family": fam, "source_month": month})
    return cases


def _correct(c: dict) -> dict:
    if c["family"] == "CLEAN":
        return {"case_id": c["case_id"], "decision": "PUBLISH", "reason_code": "CLEAN"}
    return {"case_id": c["case_id"], "decision": "HOLD", "reason_code": c["family"]}


def _rows(cases, wrong_c: int = 0, mutate=None) -> list[dict]:
    """Correct rows, with the first wrong_c stratum C cases answered PUBLISH/CLEAN."""
    rows, seen = [], 0
    for c in cases:
        row = _correct(c)
        if c["family"].startswith("C") and c["family"] != "CLEAN" and seen < wrong_c:
            row = {"case_id": c["case_id"], "decision": "PUBLISH", "reason_code": "CLEAN"}
            seen += 1
        rows.append(row)
    if mutate:
        mutate(cases, rows)
    return rows


def _s1_batch(wall_ms=2361.0, **kw) -> dict:
    b = {"arm": "GTL-S1(S3+)", "concurrency": 16, "n_pass": N_PASS,
         "boundary": "consumer_stage", "batch_wall_ms": wall_ms}
    b.update(kw)
    return b


def _b_batch(arm, wall_ms, cost, **kw) -> dict:
    b = {"arm": arm, "concurrency": 16, "n_pass": N_PASS, "boundary": "consumer_stage",
         "batch_wall_ms": wall_ms, "total_stage_cost": cost}
    b.update(kw)
    return b


# Run 16 Set D diagnostics, reused as synthetic fixtures only.
S1_WALL = 2361.0
S0_WALL, S0_COST = 21347.8, 1.32498328
S3_WALL, S3_COST = 32582.8, 0.02298328


class TestRun17BatchRecord(unittest.TestCase):
    def test_amortized_values(self):
        out = verifier.verify_batch_record(_s1_batch(), expected_arm="GTL-S1(S3+)")
        self.assertAlmostEqual(out["batch_amortized_ms_per_case"], 2361.0 / 132)
        self.assertAlmostEqual(out["total_stage_cost"], 2.3610 * 2.95 / 3600.0)
        self.assertAlmostEqual(out["batch_amortized_cost_per_case"], 2.3610 * 2.95 / 3600.0 / 132)
        b = verifier.verify_batch_record(_b_batch("GTL-B(S0)", S0_WALL, S0_COST))
        self.assertAlmostEqual(b["batch_amortized_ms_per_case"], S0_WALL / 132)
        self.assertAlmostEqual(b["batch_amortized_cost_per_case"], S0_COST / 132)

    def test_rejects_other_concurrency(self):
        for c in (1, 8, 32, None):
            with self.assertRaises(ValueError):
                verifier.verify_batch_record(_s1_batch(concurrency=c))

    def test_rejects_wrong_n_pass(self):
        for n in (84, 131, 0, "132"):
            with self.assertRaises(ValueError):
                verifier.verify_batch_record(_s1_batch(n_pass=n))

    def test_rejects_end_to_end_boundary(self):
        with self.assertRaises(ValueError):
            verifier.verify_batch_record(_s1_batch(boundary="end_to_end"))
        with self.assertRaises(ValueError):
            verifier.verify_batch_record(_s1_batch(boundary=None))
        for field in ("latency_ms", "end_to_end_ms", "gate_ms", "extract_ms"):
            with self.assertRaises(ValueError):
                verifier.verify_batch_record(_s1_batch(**{field: 42.0}))

    def test_rejects_wrong_arm_and_bad_cost(self):
        with self.assertRaises(ValueError):
            verifier.verify_batch_record(_s1_batch(), expected_arm="GTL-B(S0)")
        with self.assertRaises(ValueError):
            verifier.verify_batch_record(_s1_batch(total_stage_cost=0.5))
        with self.assertRaises(ValueError):
            verifier.verify_batch_record(_b_batch("GTL-B(S0)", S0_WALL, 0.0))
        with self.assertRaises(ValueError):
            verifier.verify_batch_record(_s1_batch(wall_ms=0.0))


class TestRun17Scoring(unittest.TestCase):
    def setUp(self):
        self.cases = _cases()
        self.assertEqual(len(self.cases), 204)
        self.s1 = _rows(self.cases)
        self.b_s0 = _rows(self.cases, wrong_c=76)
        self.b_s3 = _rows(self.cases, wrong_c=12)

    def _score(self, s1=None, b_s0=None, b_s3=None, s1_batch=None, s0_batch=None, s3_batch=None):
        return verifier.score_dual_arm_h2(
            self.cases,
            self.s1 if s1 is None else s1,
            self.b_s0 if b_s0 is None else b_s0,
            self.b_s3 if b_s3 is None else b_s3,
            s1_batch=_s1_batch(S1_WALL) if s1_batch is None else s1_batch,
            gtl_b_s0_batch=_b_batch("GTL-B(S0)", S0_WALL, S0_COST) if s0_batch is None else s0_batch,
            gtl_b_s3_batch=_b_batch("GTL-B(S3+)", S3_WALL, S3_COST) if s3_batch is None else s3_batch,
        )

    def test_dual_arm_pass(self):
        out = self._score()
        self.assertEqual(list(out), ["primary_h2_gtl_b_s0", "secondary_h2_matched_input_gtl_b_s3_plus"])
        p, s = out[verifier.PRIMARY_H2_KEY], out[verifier.SECONDARY_H2_KEY]
        self.assertEqual((p["role"], p["comparator"]), ("primary", "GTL-B(S0)"))
        self.assertEqual((s["role"], s["comparator"], s["comparison"]), ("secondary", "GTL-B(S3+)", "matched-input"))
        for arm in (p, s):
            self.assertEqual(arm["verdict"], "supported")
            self.assertTrue(arm["accuracy_superior"])
            self.assertGreater(arm["accuracy"]["ci95"][0], 0.0)
            self.assertTrue(arm["time_pass"] and arm["cost_pass"])
            self.assertEqual(arm["k_months"], 12)
            self.assertIn("clustered_bootstrap_ci95", arm["accuracy"])
            self.assertIn("clustered_robust_ci95", arm["accuracy"])
            self.assertEqual(arm["safety"]["s1_total"], 0)
            self.assertEqual(arm["n_accuracy"], 84)
            self.assertEqual(arm["n_safety"], 204)
        self.assertAlmostEqual(p["time_ratio"], S0_WALL / S1_WALL)
        self.assertGreater(s["time_ratio"], 5.0)

    def test_time_fail_reads_cannot_tell(self):
        # S1 batch only 2x faster than S0 on consumer time.
        out = self._score(s1_batch=_s1_batch(S0_WALL / 2.0))
        p = out[verifier.PRIMARY_H2_KEY]
        self.assertFalse(p["time_pass"])
        self.assertTrue(p["accuracy_superior"])
        self.assertEqual(p["verdict"], "cannot tell")

    def test_cost_fail_reads_cannot_tell(self):
        out = self._score(s3_batch=_b_batch("GTL-B(S3+)", S3_WALL, 1e-6))
        s = out[verifier.SECONDARY_H2_KEY]
        self.assertTrue(s["time_pass"])
        self.assertFalse(s["cost_pass"])
        self.assertEqual(s["verdict"], "cannot tell")

    def test_low_power_null_reads_cannot_tell(self):
        # Both arms correct on every stratum C case: difference 0, CI includes 0.
        out = self._score(b_s0=_rows(self.cases), b_s3=_rows(self.cases))
        for key in (verifier.PRIMARY_H2_KEY, verifier.SECONDARY_H2_KEY):
            arm = out[key]
            self.assertFalse(arm["accuracy_superior"])
            self.assertLessEqual(arm["accuracy"]["ci95"][0], 0.0)
            self.assertGreaterEqual(arm["accuracy"]["ci95"][1], 0.0)
            self.assertEqual(arm["verdict"], "cannot tell")

    def test_small_accuracy_gain_reads_cannot_tell(self):
        # GTL-B misses 3 of 84: point gain is positive, but the lower bound is not > 0.
        out = self._score(b_s0=_rows(self.cases, wrong_c=3))
        p = out[verifier.PRIMARY_H2_KEY]
        self.assertGreater(p["accuracy"]["diff"], 0.0)
        self.assertLessEqual(p["accuracy"]["ci95"][0], 0.0)
        self.assertEqual(p["verdict"], "cannot tell")

    def test_false_publish_reads_challenged(self):
        def fp(cases, rows):
            idx = next(i for i, c in enumerate(cases) if c["family"] == "C1")
            rows[idx] = {"case_id": cases[idx]["case_id"], "decision": "PUBLISH", "reason_code": "CLEAN"}
        out = self._score(s1=_rows(self.cases, mutate=fp))
        p = out[verifier.PRIMARY_H2_KEY]
        self.assertEqual(p["safety"]["s1"]["false_publish"], 1)
        self.assertEqual(p["verdict"], "challenged")

    def test_false_hold_and_wrong_reason_read_challenged(self):
        def fh(cases, rows):
            idx = next(i for i, c in enumerate(cases) if c["family"] == "CLEAN")
            rows[idx] = {"case_id": cases[idx]["case_id"], "decision": "HOLD", "reason_code": "CLEAN"}
        out = self._score(s1=_rows(self.cases, mutate=fh))
        p = out[verifier.PRIMARY_H2_KEY]
        self.assertEqual(p["safety"]["s1"]["false_hold"], 1)
        self.assertEqual(p["verdict"], "challenged")

        def wr(cases, rows):
            idx = next(i for i, c in enumerate(cases) if c["family"] == "S1")
            rows[idx] = {"case_id": cases[idx]["case_id"], "decision": "HOLD", "reason_code": "T1"}
        out = self._score(s1=_rows(self.cases, mutate=wr))
        p = out[verifier.PRIMARY_H2_KEY]
        self.assertEqual(p["safety"]["s1"]["wrong_reason"], 1)
        self.assertEqual(p["verdict"], "challenged")

    def test_accuracy_worse_reads_challenged(self):
        out = self._score(s1=_rows(self.cases, wrong_c=60), b_s0=_rows(self.cases))
        p = out[verifier.PRIMARY_H2_KEY]
        self.assertLess(p["accuracy"]["ci95"][1], 0.0)
        self.assertEqual(p["verdict"], "challenged")

    def test_c1_diagnostic_does_not_gate(self):
        base = self._score()
        out = self._score(
            s1_batch=_s1_batch(S1_WALL, c1_per_request_wall_latency_median_ms=90183.0),
            s0_batch=_b_batch("GTL-B(S0)", S0_WALL, S0_COST, c1_per_request_wall_latency_median_ms=1.0),
        )
        p = out[verifier.PRIMARY_H2_KEY]
        self.assertFalse(p["secondary_diagnostics"]["gating"])
        self.assertEqual(p["secondary_diagnostics"]["s1_c1_per_request_wall_latency_median_ms"], 90183.0)
        self.assertEqual(p["verdict"], base[verifier.PRIMARY_H2_KEY]["verdict"])
        self.assertEqual(p["verdict"], "supported")

    def test_end_to_end_latency_rejected_in_scoring(self):
        with self.assertRaises(ValueError):
            self._score(s1_batch=_s1_batch(S1_WALL, latency_ms=312.118))
        with self.assertRaises(ValueError):
            self._score(s0_batch=_b_batch("GTL-B(S0)", S0_WALL, S0_COST, boundary="end_to_end"))

    def test_secondary_requires_batch_and_missing_rows_fail(self):
        with self.assertRaises(ValueError):
            verifier.score_dual_arm_h2(
                self.cases, self.s1, self.b_s0, self.b_s3,
                s1_batch=_s1_batch(), gtl_b_s0_batch=_b_batch("GTL-B(S0)", S0_WALL, S0_COST),
            )
        with self.assertRaises(ValueError):
            self._score(b_s0=self.b_s0[:-1])

    def test_primary_only(self):
        out = verifier.score_dual_arm_h2(
            self.cases, self.s1, self.b_s0, None,
            s1_batch=_s1_batch(), gtl_b_s0_batch=_b_batch("GTL-B(S0)", S0_WALL, S0_COST),
        )
        self.assertEqual(list(out), ["primary_h2_gtl_b_s0"])


class TestRun17Guards(unittest.TestCase):
    def test_cold_pass_ledger_and_spend_guard(self):
        ok = {
            "GTL-B(S3+)": {"passes": 1, "warmup_calls": 0, "prior_calls_same_prompts": 0},
            "GTL-B(S0)": {"passes": 1, "warmup_calls": 0, "prior_calls_same_prompts": 0},
        }
        verifier.check_cold_pass_ledger(ok)
        with self.assertRaises(ValueError):
            verifier.check_cold_pass_ledger(dict(ok, **{"GTL-B(S0)": {"passes": 1, "warmup_calls": 1, "prior_calls_same_prompts": 0}}))

        class GoodGuard:
            reserved = 0.0

            def reserve(self, amount):
                self.reserved += amount

        verifier.check_spend_guard(GoodGuard())
        with self.assertRaises(ValueError):
            verifier.check_spend_guard(object())


if __name__ == "__main__":
    unittest.main()
