"""Run 10 S5: cross-run checks that only make sense after S1-S4 are merged.

S2's own tests copy reviewer_common_fix.txt into a temp prompts dir because
that file lived on S1. After the merge, S2 must load the S1 file in-tree, and
a dry run with --record-prompt-hashes must record that file's sha256.
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path

from pilot import cli, live
from pilot.arms import (
    PROMPTS_DIR,
    REVIEWER_COMMON_FILE,
    REVIEWER_COMMON_FIX_FILE,
    load_reviewer_common,
)
from pilot.canonical import sha256_file
from pilot.tests import netguard

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = REPO_ROOT / "scripts"
CEILING_PATH = REPO_ROOT / "pilot" / "run10" / "ceiling.json"
LIVE_BUDGET = REPO_ROOT / "pilot" / "budget" / "live-budget.json"
FIX_PATH = PROMPTS_DIR / REVIEWER_COMMON_FIX_FILE
BASELINE_PATH = PROMPTS_DIR / REVIEWER_COMMON_FILE

# S1 reported sha256 of reviewer_common_fix.txt.
S1_FIX_SHA256 = "e44415306cff2c1ca0f8f5e3f12bee47796a0f3b1c8d7d7600146933e1ad7763"
FROZEN_BASELINE_SHA256 = "738b212afd699fd5da6719ebae20048c12ac209a6b1a4883b836aa838eee4261"
FROZEN_LIVE_BUDGET_SHA256 = "b61211447d9791af4e5ffa293306a8b2dc4a24048950b1effb380632d437e976"


def setUpModule():
    netguard.block()


def _load_script(name: str):
    path = SCRIPTS / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run_cli(argv: list[str]) -> tuple[int, str, str]:
    out_buf, err_buf = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
        rc = cli.main(argv)
    return rc, out_buf.getvalue(), err_buf.getvalue()


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


class S1FixFileLoadedByS2Tests(unittest.TestCase):
    def test_s1_fix_file_is_in_tree_at_the_s2_path(self):
        self.assertTrue(FIX_PATH.is_file())
        self.assertEqual(FIX_PATH.name, "reviewer_common_fix.txt")
        self.assertEqual(sha256_file(FIX_PATH), S1_FIX_SHA256)
        self.assertEqual(
            hashlib.sha256(FIX_PATH.read_bytes()).hexdigest(),
            S1_FIX_SHA256,
        )

    def test_s2_load_reviewer_common_fix_reads_the_s1_file(self):
        loaded = load_reviewer_common("fix")
        self.assertEqual(
            hashlib.sha256(loaded.encode("utf-8")).hexdigest(),
            S1_FIX_SHA256,
        )
        self.assertEqual(loaded, FIX_PATH.read_text(encoding="utf-8"))

    def test_cli_fix_dry_run_records_s1_sha256(self):
        with tempfile.TemporaryDirectory() as tmp:
            out, sealed = Path(tmp) / "out", Path(tmp) / "sealed"
            rc, stdout, err = _run_cli(
                [
                    "dry-run",
                    "--out",
                    str(out),
                    "--sealed-dir",
                    str(sealed),
                    "--prompt-condition",
                    "fix",
                    "--record-prompt-hashes",
                    "--arms",
                    "A,B",
                    "--skip-unused-ranker",
                ]
            )
            self.assertEqual(rc, 0, err)
            summary = json.loads(stdout)
            self.assertEqual(summary["prompt_condition"], "fix")
            self.assertEqual(summary["reviewer_common_sha256"], S1_FIX_SHA256)
            hashes = _jsonl(out / "prompt_hashes.jsonl")
            self.assertTrue(hashes)
            self.assertEqual({row["prompt_condition"] for row in hashes}, {"fix"})
            self.assertEqual({row["reviewer_common_sha256"] for row in hashes}, {S1_FIX_SHA256})
            by_arm = {row["arm"]: row for row in hashes}
            self.assertEqual(by_arm["A"]["reviewer_common_sha256"], by_arm["B"]["reviewer_common_sha256"])
            for row in hashes:
                self.assertNotIn("system_prompt", row)
                self.assertNotIn("body", row)

    def test_cli_baseline_dry_run_records_frozen_sha256(self):
        with tempfile.TemporaryDirectory() as tmp:
            out, sealed = Path(tmp) / "out", Path(tmp) / "sealed"
            rc, stdout, err = _run_cli(
                [
                    "dry-run",
                    "--out",
                    str(out),
                    "--sealed-dir",
                    str(sealed),
                    "--prompt-condition",
                    "baseline",
                    "--record-prompt-hashes",
                    "--arms",
                    "A",
                    "--skip-unused-ranker",
                ]
            )
            self.assertEqual(rc, 0, err)
            summary = json.loads(stdout)
            self.assertEqual(summary["prompt_condition"], "baseline")
            self.assertEqual(summary["reviewer_common_sha256"], FROZEN_BASELINE_SHA256)
            hashes = _jsonl(out / "prompt_hashes.jsonl")
            self.assertEqual({row["reviewer_common_sha256"] for row in hashes}, {FROZEN_BASELINE_SHA256})


class CrossRunNamesAndCeilingTests(unittest.TestCase):
    def test_s3_cell_directory_names_match_s2_run10_cells(self):
        score_agg = _load_script("run10_score_agg")
        s3_names = tuple(score_agg.CELL_NAMES[key] for key in (("A", "baseline"), ("B", "baseline"), ("A", "fix"), ("B", "fix")))
        self.assertEqual(s3_names, live.RUN10_CELLS)
        self.assertEqual(s3_names, ("A-baseline", "B-baseline", "A-fix", "B-fix"))

    def test_ceiling_applies_to_all_four_cells_together(self):
        data = json.loads(CEILING_PATH.read_text(encoding="utf-8"))
        self.assertEqual(float(data["ceiling_usd"]), 10.00)
        self.assertEqual(tuple(data["applies_to"]), live.RUN10_CELLS)
        self.assertEqual(live.load_run10_ceiling(CEILING_PATH), 10_000_000)
        self.assertEqual(sha256_file(BASELINE_PATH), FROZEN_BASELINE_SHA256)
        self.assertEqual(sha256_file(LIVE_BUDGET), FROZEN_LIVE_BUDGET_SHA256)
        self.assertEqual(json.loads(LIVE_BUDGET.read_text(encoding="utf-8"))["abort_usd"], 100)


if __name__ == "__main__":
    unittest.main()
