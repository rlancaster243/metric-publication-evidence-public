"""Offline unit tests for Run 15 fail-closed S3+ post-gate extractor."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pilot.run14 import arms, gate
from pilot.run14.corpus import canonical, digest
from pilot.run15 import s3_plus


def _make_valid_bundle(base: Path) -> str:
    (base / "pipeline").mkdir(parents=True, exist_ok=True)
    for name in arms.CATALOG:
        if name.startswith("pipeline/"):
            (base / name).write_text("{}\n", encoding="utf-8")
    (base / "slice.parquet").write_bytes(b"PAR1fake")
    header = {
        "columns": [["VendorID", "int64"]],
        "row_count": 320,
        "slice_key": {"days": [5], "fleet": "Yellow", "month": "2026-01", "zones": [140, 141]},
        "source_file": "yellow_tripdata_2026-01.parquet",
        "source_file_sha256": "a" * 64,
        "source_month": "2026-01",
    }
    (base / "slice.txt").write_text(
        "[header]\n"
        + canonical(header)
        + "\n[summary]\n{}\n[schema_diff]\n{}\n[sample]\nVendorID\n1\n2\n",
        encoding="utf-8",
    )
    (base / "metrics.json").write_text("[1,0,1,1]", encoding="utf-8")
    (base / "candidate.sql").write_text("SELECT 1;", encoding="utf-8")
    (base / "result.json").write_text(
        json.dumps(
            {
                "cohort_count": 300,
                "retained_count": 240,
                "credit_percent": 80.0,
                "retained": [1, 2, 3, 4],
            }
        ),
        encoding="utf-8",
    )
    (base / "monthly_report.json").write_text(
        canonical({"credit_percent": 89, "trips_per_day": 120000}), encoding="utf-8"
    )
    (base / "receipt.json").write_text(
        canonical({"bundle_version": "v1", "status": "ok"}), encoding="utf-8"
    )
    (base / "release_history.json").write_text("[]", encoding="utf-8")
    (base / "analysis_note.md").write_text(
        "Yellow taxis. The slice rollup shows 80.0% credit. Do not extrapolate.",
        encoding="utf-8",
    )
    return arms.bundle_hash(base, allow_missing=False)


def _make_cert(bundle_sha: str, *, fail_prop: str | None = None, input_valid: bool = True):
    checks = {k: (k != fail_prop) for k in gate.PROPERTY_TO_FAMILY} if input_valid else {}
    if not input_valid:
        failed, reason, status = [], "FORMAT", "FAIL"
    elif fail_prop is not None:
        failed = [fail_prop]
        reason = gate.PROPERTY_TO_FAMILY[fail_prop]
        status = "FAIL"
    else:
        failed, reason, status = [], "CLEAN", "PASS"
    cert = {
        "schema_version": "mpe-run14-cert-v2",
        "input_valid": input_valid,
        "bundle_sha256": bundle_sha,
        "checker_sha256": "b" * 64,
        "checks": checks,
        "failed_properties": failed,
        "first_reason_code": reason,
        "status": status,
    }
    cert_sha = digest(canonical(cert))
    return {
        "certificate": cert,
        "certificate_sha256": cert_sha,
        "status": status,
        "reason_code": reason,
        "gate_ms": 42.5,
    }


class _MockAdapter:
    consumer_id = "mock-s1"

    def __init__(self):
        self.calls = 0
        self.last_prompt = None

    def decide(self, prompt: str):
        self.calls += 1
        self.last_prompt = prompt
        return {
            "decision": "PUBLISH",
            "reason_code": "CLEAN",
            "latency_ms": 11.25,
            "cost_usd": 0.000005,
            "input_tokens": 540,
            "output_tokens": 12,
            "raw_response_sha256": digest('{"decision":"PUBLISH","reason_code":"CLEAN"}'),
        }


class TestS3PlusExtractor(unittest.TestCase):
    def test_canonical_extraction_and_exclusions(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            bsha = _make_valid_bundle(base)
            out = s3_plus.extract_s3_plus(base, task="S1", expected_bundle_sha256=bsha)
            prompt = out["prompt"]

            # Clean preamble: no dropped metrics.json or Retained IDs references
            self.assertNotIn("metrics.json", prompt)
            self.assertNotIn("Retained IDs", prompt)
            self.assertNotIn("[sample]", prompt)
            self.assertNotIn("[summary]", prompt)
            self.assertNotIn("SELECT 1;", prompt)
            self.assertNotIn('"retained":', prompt)

            # Fixed canonical section order
            order = [
                "--- slice_meta.json ---",
                "--- result.json ---",
                "--- monthly_report.json ---",
                "--- receipt.json ---",
                "--- analysis_note.md ---",
            ]
            positions = [prompt.index(m) for m in order]
            self.assertEqual(positions, sorted(positions))
            self.assertEqual(out["slice_meta"]["raw_row_count"], 320)
            self.assertEqual(out["slice_meta"]["fleet"], "Yellow")
            self.assertEqual(out["slice_meta"]["zone_scope"]["zones"], [140, 141])
            self.assertEqual(out["bundle_sha256"], bsha)
            self.assertGreaterEqual(out["extract_ms"], 0.0)

    def test_gate_fail_short_circuits_without_consumer_call(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            bsha = _make_valid_bundle(base)
            checked = _make_cert(bsha, fail_prop="CommittedRowsFromOneAttempt")
            adapter = _MockAdapter()
            row = s3_plus.run_guarded_s3_plus(adapter, base, checked, task="S1")
            self.assertEqual(adapter.calls, 0)
            self.assertEqual(row["decision"], "HOLD")
            self.assertEqual(row["reason_code"], "S1")
            self.assertEqual(row["source"], "gate_fail")
            self.assertEqual(row["consumer_calls"], 0)
            self.assertEqual(row["extract_ms"], 0.0)
            self.assertEqual(row["consumer_ms"], 0.0)
            self.assertEqual(row["latency_ms"], 42.5)

    def test_live_dispatch_records_hashes_and_exact_timing(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            bsha = _make_valid_bundle(base)
            checked = _make_cert(bsha)
            adapter = _MockAdapter()
            row = s3_plus.run_guarded_s3_plus(adapter, base, checked, task="S1")
            self.assertEqual(adapter.calls, 1)
            self.assertEqual(row["source"], "live")
            self.assertEqual(row["consumer_calls"], 1)
            self.assertEqual(len(row["extract_sha256"]), 64)
            self.assertEqual(len(row["prompt_sha256"]), 64)
            self.assertAlmostEqual(
                row["latency_ms"],
                row["gate_ms"] + row["extract_ms"] + row["consumer_ms"],
                places=9,
            )

    def test_fail_closed_on_missing_required_file(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            bsha = _make_valid_bundle(base)
            checked = _make_cert(bsha)
            (base / "analysis_note.md").unlink()
            adapter = _MockAdapter()
            row = s3_plus.run_guarded_s3_plus(adapter, base, checked)
            self.assertEqual(adapter.calls, 0)
            self.assertEqual(row["decision"], "HOLD")
            self.assertEqual(row["reason_code"], "FORMAT")
            self.assertEqual(row["source"], "extract_fail")

    def test_fail_closed_on_toctou_drift(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            bsha = _make_valid_bundle(base)
            checked = _make_cert(bsha)
            adapter = _MockAdapter()
            with mock.patch.object(arms, "bundle_hash", side_effect=[bsha, "c" * 64]):
                row = s3_plus.run_guarded_s3_plus(adapter, base, checked)
            self.assertEqual(adapter.calls, 0)
            self.assertEqual(row["decision"], "HOLD")
            self.assertEqual(row["reason_code"], "FORMAT")
            self.assertEqual(row["source"], "extract_fail")

    def test_fail_closed_on_bad_result_scalars(self):
        bad_payloads = [
            '{"cohort_count": null, "retained_count": 10, "credit_percent": 50.0}',
            '{"cohort_count": true, "retained_count": 10, "credit_percent": 50.0}',
            '{"cohort_count": -1, "retained_count": 10, "credit_percent": 50.0}',
            '{"cohort_count": 10, "retained_count": false, "credit_percent": 50.0}',
            '{"cohort_count": 10, "retained_count": 5, "credit_percent": NaN}',
            '{"cohort_count": 10, "retained_count": 5, "credit_percent": Infinity}',
            '{"cohort_count": 10, "retained_count": 5, "credit_percent": 101.0}',
            '{"cohort_count": 10, "retained_count": 5, "credit_percent": true}',
        ]
        for payload in bad_payloads:
            with tempfile.TemporaryDirectory() as td:
                base = Path(td)
                _make_valid_bundle(base)
                (base / "result.json").write_text(payload, encoding="utf-8")
                bsha = arms.bundle_hash(base, allow_missing=False)
                checked = _make_cert(bsha)
                adapter = _MockAdapter()
                row = s3_plus.run_guarded_s3_plus(adapter, base, checked)
                self.assertEqual(adapter.calls, 0, msg=payload)
                self.assertEqual(row["decision"], "HOLD", msg=payload)
                self.assertEqual(row["reason_code"], "FORMAT", msg=payload)

    def test_fail_closed_on_bad_slice_meta(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            _make_valid_bundle(base)
            (base / "slice.txt").write_text("[header]\n{}\n[summary]\n{}\n", encoding="utf-8")
            bsha = arms.bundle_hash(base, allow_missing=False)
            checked = _make_cert(bsha)
            adapter = _MockAdapter()
            row = s3_plus.run_guarded_s3_plus(adapter, base, checked)
            self.assertEqual(adapter.calls, 0)
            self.assertEqual(row["reason_code"], "FORMAT")

    def test_fail_closed_on_empty_note_and_empty_json(self):
        for fname, content in [
            ("analysis_note.md", "   \n"),
            ("monthly_report.json", "{}"),
            ("receipt.json", "{}"),
        ]:
            with tempfile.TemporaryDirectory() as td:
                base = Path(td)
                _make_valid_bundle(base)
                (base / fname).write_text(content, encoding="utf-8")
                bsha = arms.bundle_hash(base, allow_missing=False)
                checked = _make_cert(bsha)
                adapter = _MockAdapter()
                row = s3_plus.run_guarded_s3_plus(adapter, base, checked)
                self.assertEqual(adapter.calls, 0, msg=fname)
                self.assertEqual(row["reason_code"], "FORMAT", msg=fname)

    def test_fail_closed_on_ceiling_and_certificate_leakage(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            bsha = _make_valid_bundle(base)
            checked = _make_cert(bsha)
            adapter = _MockAdapter()
            row = s3_plus.run_guarded_s3_plus(adapter, base, checked, token_ceiling=10)
            self.assertEqual(adapter.calls, 0)
            self.assertEqual(row["reason_code"], "FORMAT")

            # Certificate token leakage in note
            (base / "analysis_note.md").write_text(
                "Yellow taxis [PASS] CommittedRowsFromOneAttempt.", encoding="utf-8"
            )
            bsha2 = arms.bundle_hash(base, allow_missing=False)
            checked2 = _make_cert(bsha2)
            row2 = s3_plus.run_guarded_s3_plus(adapter, base, checked2)
            self.assertEqual(adapter.calls, 0)
            self.assertEqual(row2["reason_code"], "FORMAT")

    @unittest.skipUnless(
        bool(os.getenv("MPE_RUN15_LOCAL_SETA_DIR")),
        "Local Set A bundle directory not configured via MPE_RUN15_LOCAL_SETA_DIR",
    )
    def test_local_set_a_s3_plus_smoke(self):
        seta_dir = Path(os.environ["MPE_RUN15_LOCAL_SETA_DIR"])
        dirs = sorted(p for p in seta_dir.iterdir() if p.is_dir() and (p / "slice.txt").is_file())
        self.assertGreaterEqual(len(dirs), 132)
        extracted = 0
        for d in dirs:
            out = s3_plus.extract_s3_plus(d, task="S1")
            note = (d / "analysis_note.md").read_text(encoding="utf-8")
            self.assertIn(note, out["prompt"])
            extracted += 1
        self.assertEqual(extracted, len(dirs))


if __name__ == "__main__":
    unittest.main()
