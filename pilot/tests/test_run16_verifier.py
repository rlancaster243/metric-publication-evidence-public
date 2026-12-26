"""Offline unit tests for the Run 16 verifier and median dual-arm H2 scorer."""
import hashlib
import tempfile
import unittest
from pathlib import Path

from pilot.run14 import arms
from pilot.run14.corpus import canonical
from pilot.run15 import s3_plus
from pilot.run16 import verifier
from pilot.tests.test_run15_s3_plus import _MockAdapter, _make_cert, _make_valid_bundle


def _store_cert(cert_dir: Path, checked: dict) -> None:
    data = canonical(checked["certificate"]).encode("utf-8")
    (cert_dir / f"{checked['certificate_sha256']}.json").write_bytes(data)


def _cases(n: int = 84) -> list[dict]:
    months = [f"2022-{1 + i % 12:02d}" for i in range(n)]
    return [
        {"case_id": f"c{i}", "family": f"C{1 + i % 4}", "source_month": months[i]}
        for i in range(n)
    ]


def _rows(cases, latency, cost, decision="HOLD"):
    return [
        {
            "case_id": c["case_id"],
            "decision": decision,
            "reason_code": c["family"],
            "latency_ms": latency(i) if callable(latency) else latency,
            "cost_usd": cost(i) if callable(cost) else cost,
        }
        for i, c in enumerate(cases)
    ]


class TestRun16MedianRule(unittest.TestCase):
    def test_skewed_latency_and_cost_use_median_not_mean(self):
        cases = _cases()
        # 76 fast rows and 8 very slow rows: mean is pulled far above the median.
        s1 = _rows(cases, lambda i: 100.0 if i < 76 else 5000.0, lambda i: 1e-5 if i < 76 else 1e-2)
        b_s0 = _rows(cases, 780.675, 0.00893672)
        b_s3 = _rows(cases, 600.0, 1e-4)
        out = verifier.score_dual_arm_h2(cases, s1, b_s0, b_s3)
        self.assertEqual(
            list(out),
            ["primary_h2_gtl_b_s0", "secondary_h2_matched_input_gtl_b_s3_plus"],
        )
        self.assertNotIn("primary_matched_s3_plus", out)
        self.assertNotIn("secondary_reference_s0", out)
        res = out[verifier.PRIMARY_H2_KEY]
        self.assertEqual(res["role"], "primary")
        self.assertEqual(res["comparator"], "GTL-B(S0)")
        sec = out[verifier.SECONDARY_H2_KEY]
        self.assertEqual(sec["role"], "secondary")
        self.assertEqual(sec["comparator"], "GTL-B(S3+)")
        self.assertEqual(sec["comparison"], "matched-input")
        self.assertAlmostEqual(sec["arms"]["b"]["median_latency_ms"], 600.0)
        self.assertEqual(res["efficiency_statistic"], "median")
        self.assertAlmostEqual(res["arms"]["s1"]["median_latency_ms"], 100.0)
        self.assertAlmostEqual(res["arms"]["s1"]["median_cost_usd"], 1e-5)
        self.assertNotIn("mean_latency_ms", res["arms"]["s1"])
        # Median passes the 5x bar (100 <= 120, 1e-5 <= 2e-5); the mean would fail.
        self.assertTrue(res["latency_pass"])
        self.assertTrue(res["cost_pass"])
        self.assertEqual(res["verdict"], "supported")
        self.assertEqual(res["k_months"], 12)
        self.assertIn("clustered_bootstrap_ci95", res["accuracy"])

    def test_median_failure_reads_cannot_tell_with_non_inferior_accuracy(self):
        cases = _cases()
        s1 = _rows(cases, 134.325, 7.389e-5)
        b = _rows(cases, 634.549, 5.87e-5)
        out = verifier.score_dual_arm_h2(cases, s1, b)
        self.assertEqual(list(out), ["primary_h2_gtl_b_s0"])
        res = out["primary_h2_gtl_b_s0"]
        self.assertEqual(res["comparator"], "GTL-B(S0)")
        self.assertFalse(res["efficient"])
        self.assertEqual(res["verdict"], "cannot tell")


class TestRun16PromptFormatGate(unittest.TestCase):
    def test_s0_live_row_does_not_fail_s3_plus_hash_check(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            base = root / "bundle"
            certs = root / "certs"
            certs.mkdir()
            sha = _make_valid_bundle(base)
            cert = _make_cert(sha)
            _store_cert(certs, cert)
            s0_sha = hashlib.sha256((arms.template("B") + arms.bundle_text(base)).encode("utf-8")).hexdigest()
            row = {
                "arm": "GTL-B(S0)",
                "case_id": "case_s0",
                "bundle_sha256": sha,
                "certificate_sha256": cert["certificate_sha256"],
                "source": "live",
                "consumer_calls": 1,
                "decision": "PUBLISH",
                "reason_code": "CLEAN",
                "gate_ms": 40.0,
                "extract_ms": 0.0,
                "consumer_ms": 700.0,
                "latency_ms": 740.0,
                "cost_usd": 0.0003,
                "prompt_sha256": s0_sha,
                "raw_response_sha256": "c" * 64,
            }
            verifier.verify_live_guarded_row(row, base=base, cert_dir=certs, task="B")
            verifier.verify_live_guarded_row(dict(row, prompt_format="S0"), base=base, cert_dir=certs, task="B")
            self.assertEqual(
                verifier.verify_live_guarded_records([row], bundle_dirs={"case_s0": base}, cert_dir=certs), 1
            )
            # The frozen Run 15 verifier rejects the same S0 row (PA-Y1).
            from pilot.run15 import verifier as run15_verifier
            with self.assertRaises((ValueError, KeyError)):
                run15_verifier.verify_live_guarded_row(row, base=base, cert_dir=certs, task="B")
            # A tampered S0 prompt hash still fails.
            with self.assertRaises(ValueError):
                verifier.verify_live_guarded_row(dict(row, prompt_sha256="0" * 64), base=base, cert_dir=certs)
            # S0 latency accounting still applies.
            with self.assertRaises(ValueError):
                verifier.verify_live_guarded_row(dict(row, latency_ms=741.0), base=base, cert_dir=certs)

    def test_s3_plus_rows_still_recompute_hashes(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            base = root / "bundle"
            certs = root / "certs"
            certs.mkdir()
            sha = _make_valid_bundle(base)
            cert = _make_cert(sha)
            _store_cert(certs, cert)
            live = dict(
                s3_plus.run_guarded_s3_plus(_MockAdapter(), base, cert, task="S1"),
                arm="GTL-S1(S3+)",
                case_id="case_pass",
            )
            verifier.verify_live_guarded_row(live, base=base, cert_dir=certs)
            with self.assertRaises(ValueError):
                verifier.verify_live_guarded_row(dict(live, prompt_sha256="0" * 64), base=base, cert_dir=certs)


class TestRun16CostAndGuards(unittest.TestCase):
    def test_amortized_gpu_cost_accounting(self):
        # Run 15 Set A batched wall 1.2992 s over 132 cases at $2.95/hr.
        per_case = verifier.amortized_gpu_cost_per_case(1.2992, 132, 2.95)
        self.assertAlmostEqual(per_case, 1.2992 * (2.95 / 3600.0) / 132, places=15)
        self.assertLess(per_case, 0.0000587 / 5.0)
        rows = [{"cost_usd": per_case} for _ in range(132)]
        self.assertAlmostEqual(
            verifier.verify_amortized_gpu_cost(rows, gpu_wall_s=1.2992, n_cases=132), per_case
        )
        # Per-request c = 1 billing (about $0.0000739) is rejected as not amortized.
        bad = [dict(r) for r in rows]
        bad[0]["cost_usd"] = 0.0000739
        with self.assertRaises(ValueError):
            verifier.verify_amortized_gpu_cost(bad, gpu_wall_s=1.2992, n_cases=132)
        with self.assertRaises(ValueError):
            verifier.verify_amortized_gpu_cost(rows[:-1], gpu_wall_s=1.2992, n_cases=132)
        with self.assertRaises(ValueError):
            verifier.amortized_gpu_cost_per_case(1.0, 0)

    def test_spend_guard_attribute_check(self):
        class GoodGuard:
            reserved = 0.0

            def reserve(self, amount):
                self.reserved += amount

        class Run15BrokenGuard:
            def __init__(self):
                self.held = 0.0

            def reserve(self, amount):
                self.held = amount

        verifier.check_spend_guard(GoodGuard())
        with self.assertRaises(ValueError):
            verifier.check_spend_guard(Run15BrokenGuard())
        with self.assertRaises(ValueError):
            verifier.check_spend_guard(object())

    def test_cold_pass_ledger(self):
        ok = {
            "GTL-B(S3+)": {"passes": 1, "warmup_calls": 0, "prior_calls_same_prompts": 0},
            "GTL-B(S0)": {"passes": 1, "warmup_calls": 0, "prior_calls_same_prompts": 0},
        }
        verifier.check_cold_pass_ledger(ok)
        warm = dict(ok, **{"GTL-B(S0)": {"passes": 2, "warmup_calls": 0, "prior_calls_same_prompts": 132}})
        with self.assertRaises(ValueError):
            verifier.check_cold_pass_ledger(warm)


if __name__ == "__main__":
    unittest.main()
