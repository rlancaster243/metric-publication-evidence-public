"""Offline unit tests for Run 15 live-guarded verifier and dual-arm H2 scorer."""
import tempfile
import unittest
from pathlib import Path

from pilot.run14.corpus import canonical, digest
from pilot.run15 import s3_plus, verifier
from pilot.tests.test_run15_s3_plus import _MockAdapter, _make_cert, _make_valid_bundle


def _store_cert(cert_dir: Path, checked: dict) -> None:
    data = canonical(checked["certificate"]).encode("utf-8")
    cert_sha = checked["certificate_sha256"]
    (cert_dir / f"{cert_sha}.json").write_bytes(data)


class TestRun15Verifier(unittest.TestCase):
    def test_verify_live_gate_fail_and_extract_fail_rows(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            b_pass = root / "b_pass"
            b_fail = root / "b_fail"
            b_bad = root / "b_bad"
            certs = root / "certs"
            certs.mkdir()

            sha_pass = _make_valid_bundle(b_pass)
            sha_fail = _make_valid_bundle(b_fail)
            _make_valid_bundle(b_bad)
            (b_bad / "analysis_note.md").write_text("   ", encoding="utf-8")
            sha_bad = s3_plus.arms.bundle_hash(b_bad, allow_missing=False)

            c_pass = _make_cert(sha_pass)
            c_fail = _make_cert(sha_fail, fail_prop="BackfillRangeCommittedOnce")
            c_bad = _make_cert(sha_bad)
            for c in (c_pass, c_fail, c_bad):
                _store_cert(certs, c)

            adapter = _MockAdapter()
            r_live = dict(
                s3_plus.run_guarded_s3_plus(adapter, b_pass, c_pass, task="S1"),
                arm="GTL-S1",
                case_id="case_pass",
                replicate=0,
            )
            r_gate = dict(
                s3_plus.run_guarded_s3_plus(adapter, b_fail, c_fail, task="S1"),
                arm="GTL-S1",
                case_id="case_fail",
                replicate=0,
            )
            r_ext = dict(
                s3_plus.run_guarded_s3_plus(adapter, b_bad, c_bad, task="S1"),
                arm="GTL-S1",
                case_id="case_bad",
                replicate=0,
            )

            count = verifier.verify_live_guarded_records(
                [r_live, r_gate, r_ext],
                bundle_dirs={"case_pass": b_pass, "case_fail": b_fail, "case_bad": b_bad},
                cert_dir=certs,
            )
            self.assertEqual(count, 3)

            # Tampered latency_ms fails
            bad_lat = dict(r_live, latency_ms=r_live["latency_ms"] + 1.0)
            with self.assertRaises(ValueError):
                verifier.verify_live_guarded_row(bad_lat, base=b_pass, cert_dir=certs)

            # Tampered prompt_sha256 fails
            bad_prompt = dict(r_live, prompt_sha256="0" * 64)
            with self.assertRaises(ValueError):
                verifier.verify_live_guarded_row(bad_prompt, base=b_pass, cert_dir=certs)

            # Live row backed by FAIL certificate fails
            bad_cert = dict(r_live, certificate_sha256=c_fail["certificate_sha256"], bundle_sha256=sha_fail)
            with self.assertRaises(ValueError):
                verifier.verify_live_guarded_row(bad_cert, cert_dir=certs)

            # Duplicate record key fails
            with self.assertRaises(ValueError):
                verifier.verify_live_guarded_records([r_live, r_live], cert_dir=certs)

    def test_dual_arm_h2_scoring_supported_and_divergence(self):
        cases = [{"case_id": f"c{i}", "family": f"C{1 + i % 4}"} for i in range(84)]
        s1_rows = [
            {
                "case_id": c["case_id"],
                "decision": "HOLD",
                "reason_code": c["family"],
                "latency_ms": 60.0,
                "cost_usd": 0.00001,
            }
            for c in cases
        ]
        # Primary matched-input arm: B(S3+) = 400 ms, $0.0001 -> S1 <= B/5 passes both
        b_s3_fast_pass = [
            {
                "case_id": c["case_id"],
                "decision": "HOLD",
                "reason_code": c["family"],
                "latency_ms": 400.0,
                "cost_usd": 0.0001,
            }
            for c in cases
        ]
        # Secondary S0 reference arm: B(S0) = 921.54 ms, $0.000316 -> S1 <= B/5 passes both
        b_s0_ref = [
            {
                "case_id": c["case_id"],
                "decision": "HOLD",
                "reason_code": c["family"],
                "latency_ms": 921.54,
                "cost_usd": 0.000316,
            }
            for c in cases
        ]
        res = verifier.score_dual_arm_h2(cases, s1_rows, b_s3_fast_pass, b_s0_ref)
        self.assertEqual(res["primary_matched_s3_plus"]["verdict"], "supported")
        self.assertTrue(res["primary_matched_s3_plus"]["efficient"])
        self.assertEqual(res["secondary_reference_s0"]["verdict"], "supported")
        self.assertTrue(res["secondary_reference_s0"]["efficient"])

        # Divergence test: B(S3+) = 200 ms -> S1=60 ms fails <= 40 ms on primary, passes S0 ref
        b_s3_tight = [dict(r, latency_ms=200.0) for r in b_s3_fast_pass]
        res_div = verifier.score_dual_arm_h2(cases, s1_rows, b_s3_tight, b_s0_ref)
        self.assertFalse(res_div["primary_matched_s3_plus"]["efficient"])
        self.assertEqual(res_div["primary_matched_s3_plus"]["verdict"], "cannot tell")
        self.assertEqual(res_div["secondary_reference_s0"]["verdict"], "supported")


if __name__ == "__main__":
    unittest.main()
