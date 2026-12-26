"""CLI tests for pilot.cli (offline only, network blocked via netguard)."""

from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pilot import cli
from pilot.canonical import sha256_bytes, sha256_file
from pilot.generator.spec import load_table
from pilot.manifest import build_manifest, write_manifest
from pilot.spend import PRICES_PATH
from pilot.tests import netguard
from pilot.tools.specs import TOKEN_CAP

REPO_ROOT = Path(__file__).resolve().parents[2]
TEST_TABLE = REPO_ROOT / "pilot" / "tests" / "data" / "test_templates.json"


def setUpModule():
    netguard.block()


def _run_cli(argv: list[str]) -> tuple[int, str, str]:
    out_buf, err_buf = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
        rc = cli.main(argv)
    return rc, out_buf.getvalue(), err_buf.getvalue()


def _write_valid_budget(path: Path) -> str:
    data = {
        "budget_version": 1,
        "run_id": "test-run-001",
        "abort_usd": 10.0,
        "gemini_cap_usd": 2.0,
        "deepseek_balance_usd": 10.0,
        "external_spend_usd": 0.0,
        "deepseek_external_spend_usd": 0.0,
        "max_session_cost_usd": 0.5,
        "price_table_sha256": sha256_file(PRICES_PATH),
        "approved_by": "rlancaster243",
        "approved_card": "t-test-001",
    }
    raw = json.dumps(data, sort_keys=True).encode("utf-8")
    path.write_bytes(raw)
    return sha256_bytes(raw)


class DryRunCliTests(unittest.TestCase):
    def test_dry_run_end_to_end_and_deterministic(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out1, sealed1 = root / "run1", root / "sealed1"
            out2, sealed2 = root / "run2", root / "sealed2"

            rc1, stdout1, stderr1 = _run_cli(
                ["dry-run", "--out", str(out1), "--sealed-dir", str(sealed1)]
            )
            self.assertEqual(rc1, 0, stderr1)
            summary1 = json.loads(stdout1)

            self.assertEqual(summary1["cases"], 12)
            self.assertEqual(summary1["replicates"], 1)
            self.assertEqual(summary1["decisions"], 12 * 7)
            self.assertEqual(summary1["incomplete"], [])
            self.assertEqual(summary1["errored"], [])
            self.assertEqual(len(summary1["score"]["arms"]), 7)
            for arm_stats in summary1["score"]["arms"].values():
                self.assertEqual(arm_stats["clean_cells"], 2)
                self.assertEqual(arm_stats["defective_successes_by_stratum"]["numeric"]["cells"], 7)
                self.assertEqual(arm_stats["defective_successes_by_stratum"]["process"]["cells"], 3)

            decisions_path = out1 / "decisions.jsonl"
            seal_path = out1 / "decisions.sha256"
            self.assertTrue(decisions_path.is_file())
            self.assertTrue(seal_path.is_file())
            self.assertEqual(
                seal_path.read_text(encoding="utf-8").strip().split()[0],
                sha256_file(decisions_path),
            )
            self.assertEqual(summary1["decisions_sha256"], sha256_file(decisions_path))

            # The mock reviewer exercises both the direct answer and the final turn at the cap.
            rows = [json.loads(line) for line in decisions_path.read_text(encoding="utf-8").splitlines()]
            outcomes = {row["session_outcome"] for row in rows}
            self.assertIn("answer", outcomes)
            self.assertIn("answer_at_cap", outcomes)
            self.assertNotIn("cap", outcomes)
            for row in rows:
                if row["session_outcome"] == "answer_at_cap":
                    self.assertTrue(row["binding"])
                    self.assertLessEqual(row["evidence_tokens"], TOKEN_CAP)
                    self.assertEqual(row["budget_tokens"], TOKEN_CAP)
                # Always set; equals session_outcome outside Arm D.
                self.assertIn(row["reviewer_session_outcome"], ("answer", "answer_at_cap"))
                if row["arm"] != "D":
                    self.assertEqual(row["reviewer_session_outcome"], row["session_outcome"])
                if row["reviewer_session_outcome"] == "answer_at_cap":
                    self.assertTrue(row["binding"])

            # Sealed truth exists ONLY under sealed1, never under out1.
            self.assertEqual(len(list(sealed1.glob("*.truth.json"))), 12)
            self.assertEqual(list(out1.rglob("*.truth.json")), [])

            # Determinism across independent runs.
            rc2, stdout2, stderr2 = _run_cli(
                ["dry-run", "--out", str(out2), "--sealed-dir", str(sealed2)]
            )
            self.assertEqual(rc2, 0, stderr2)
            self.assertEqual(stdout1, stdout2)
            self.assertEqual(decisions_path.read_bytes(), (out2 / "decisions.jsonl").read_bytes())

    def test_dry_run_default_sealed_dir_keeps_bundles_truth_free(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "run_default"
            rc, stdout, stderr = _run_cli(["dry-run", "--out", str(out_dir)])
            self.assertEqual(rc, 0, stderr)
            self.assertEqual(json.loads(stdout)["cases"], 12)
            self.assertEqual(len(list((out_dir / "sealed").glob("*.truth.json"))), 12)
            self.assertEqual(list((out_dir / "bundles").rglob("*.truth.json")), [])


class SubcommandTests(unittest.TestCase):
    def test_g4_pass_and_fail_exit_codes(self):
        rc, stdout, stderr = _run_cli(["g4", "--table", str(TEST_TABLE)])
        self.assertEqual(rc, 0, stderr)
        report = json.loads(stdout)
        self.assertTrue(report["pairwise_ok"])
        self.assertTrue(report["near_miss_ok"])
        self.assertEqual(report["near_miss_count"], 2)
        self.assertEqual(report["min_distance"], 7)

        with tempfile.TemporaryDirectory() as tmp:
            table = load_table(TEST_TABLE)
            for t in table["templates"]:
                if t["stratum"] == "clean":
                    t["near_miss"] = []
            bad_nm = Path(tmp) / "bad_nm.json"
            bad_nm.write_text(json.dumps(table), encoding="utf-8")
            rc_nm, out_nm, _ = _run_cli(["g4", "--table", str(bad_nm)])
            self.assertEqual(rc_nm, 1)
            self.assertFalse(json.loads(out_nm)["near_miss_ok"])

            table2 = load_table(TEST_TABLE)
            clean = [t for t in table2["templates"] if t["stratum"] == "clean"]
            clean[1]["params"] = dict(clean[0]["params"])
            clean[1]["near_miss"] = list(clean[0]["near_miss"])
            bad_pw = Path(tmp) / "bad_pw.json"
            bad_pw.write_text(json.dumps(table2), encoding="utf-8")
            rc_pw, out_pw, _ = _run_cli(["g4", "--table", str(bad_pw)])
            self.assertEqual(rc_pw, 1)
            self.assertFalse(json.loads(out_pw)["pairwise_ok"])

    def test_generate_and_manifest_subcommands(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out_dir, sealed_dir = root / "gen_out", root / "gen_sealed"
            rc, stdout, stderr = _run_cli(
                ["generate", "--table", str(TEST_TABLE), "--out", str(out_dir), "--sealed-dir", str(sealed_dir)]
            )
            self.assertEqual(rc, 0, stderr)
            self.assertEqual(json.loads(stdout)["cases"], 12)
            self.assertEqual(len(list(sealed_dir.glob("*.truth.json"))), 12)
            self.assertEqual(list(out_dir.rglob("*.truth.json")), [])

            table_copy = root / "table.json"
            table_copy.write_bytes(TEST_TABLE.read_bytes())
            table_sha = sha256_file(table_copy)
            mpath = root / "manifest.json"
            rc_b, out_b, err_b = _run_cli(
                ["manifest-build", "--table", str(table_copy), "--table-sha256", table_sha, "--out", str(mpath)]
            )
            self.assertEqual(rc_b, 0, err_b)
            self.assertEqual(json.loads(out_b)["sha256"], sha256_file(mpath))

            rc_v, out_v, err_v = _run_cli(
                ["manifest-verify", "--manifest", str(mpath), "--table", str(table_copy)]
            )
            self.assertEqual(rc_v, 0, err_v)
            self.assertTrue(json.loads(out_v)["ok"])

            table_copy.write_text("{}", encoding="utf-8")
            rc_bad, _, err_bad = _run_cli(
                ["manifest-verify", "--manifest", str(mpath), "--table", str(table_copy)]
            )
            self.assertEqual(rc_bad, 1)
            self.assertIn("sha256 mismatch", err_bad)


class RunRefusalTests(unittest.TestCase):
    def test_run_refuses_without_each_switch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            budget_path = root / "budget.json"
            budget_sha = _write_valid_budget(budget_path)
            mpath = root / "manifest.json"
            m = build_manifest(
                REPO_ROOT,
                template_table_path=TEST_TABLE,
                template_table_sha256=sha256_file(TEST_TABLE),
                budget_sha256=budget_sha,
            )
            write_manifest(m, mpath)
            out_dir = root / "live_out"

            # Missing --live
            with mock.patch.dict(os.environ, {"MPE_LIVE": "1"}, clear=False):
                rc, _, err = _run_cli(
                    [
                        "run", "--budget-file", str(budget_path), "--budget-sha256", budget_sha,
                        "--table", str(TEST_TABLE), "--manifest", str(mpath), "--out", str(out_dir),
                    ]
                )
            self.assertNotEqual(rc, 0)
            self.assertIn("--live", err)

            # Missing MPE_LIVE=1
            env_without_live = {k: v for k, v in os.environ.items() if k != "MPE_LIVE"}
            with mock.patch.dict(os.environ, env_without_live, clear=True):
                rc, _, err = _run_cli(
                    [
                        "run", "--live", "--budget-file", str(budget_path), "--budget-sha256", budget_sha,
                        "--table", str(TEST_TABLE), "--manifest", str(mpath), "--out", str(out_dir),
                    ]
                )
            self.assertNotEqual(rc, 0)
            self.assertIn("MPE_LIVE=1", err)

            # Missing budget
            with mock.patch.dict(os.environ, {"MPE_LIVE": "1"}, clear=False):
                rc, _, err = _run_cli(
                    ["run", "--live", "--table", str(TEST_TABLE), "--manifest", str(mpath), "--out", str(out_dir)]
                )
            self.assertNotEqual(rc, 0)
            self.assertIn("budget", err.lower())

            # Bad budget sha256
            with mock.patch.dict(os.environ, {"MPE_LIVE": "1"}, clear=False):
                rc, _, err = _run_cli(
                    [
                        "run", "--live", "--budget-file", str(budget_path), "--budget-sha256", "0" * 64,
                        "--table", str(TEST_TABLE), "--manifest", str(mpath), "--out", str(out_dir),
                    ]
                )
            self.assertNotEqual(rc, 0)
            self.assertIn("sha256", err.lower())


if __name__ == "__main__":
    unittest.main()
