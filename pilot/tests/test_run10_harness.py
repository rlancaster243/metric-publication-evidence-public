"""Run 10 harness options (S2). Offline only; network blocked via netguard.

Every run 10 option is off by default. With no run 10 option the dry-run
outputs on the repo test table must match a0a392b1 byte-for-byte.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from pilot import cli, live, pipeline
from pilot.arms import PROMPTS_DIR, REVIEWER_COMMON_FILE, load_reviewer_common
from pilot.canonical import sha256_bytes, sha256_file, sha256_hex
from pilot.dryrun import DryRunBudget, MockRankerClient, OracleRunner, make_dry_run_reviewer_factory
from pilot.generator.spec import load_table
from pilot.models.base import Request, Response, ToolCall, Usage
from pilot.models.mock import MockClient
from pilot.models.redact import REDACTED
from pilot.spend import SpendGuard
from pilot.tests import netguard

REPO_ROOT = Path(__file__).resolve().parents[2]
TEST_TABLE = REPO_ROOT / "pilot" / "tests" / "data" / "test_templates.json"
CEILING_PATH = REPO_ROOT / "pilot" / "run10" / "ceiling.json"
LIVE_BUDGET = REPO_ROOT / "pilot" / "budget" / "live-budget.json"
LIVE_SCRIPT = REPO_ROOT / "scripts" / "pilot-live-local.sh"
REVIEWER_COMMON = PROMPTS_DIR / REVIEWER_COMMON_FILE

# Dry-run outputs on the repo test table at a0a392b143baa23a9ede456b3bb49f41f5e26aaa.
BASELINE_DECISIONS_SHA256 = "6c630e864a41d412319d0f1de3abe2fea37283ecae00d787e3cf7394d323a498"
BASELINE_CALLS_SHA256 = "377a21e0d777d3a7030797739e6934a9c9bc99eaae0a19da64192564d8d7b9c2"
BASELINE_SUMMARY_SHA256 = "818e27a72278d167ec959de0beaf4c50dc839dca584097c23afcd7b6f03418bd"
BASELINE_SPEND_SHA256 = "6a2b41140d03838d6662e8a1b22aceeb72fa2d73d59efdda7e69957b1ee8b228"
BASELINE_SUMMARY_KEYS = [
    "arms",
    "cases",
    "decisions",
    "decisions_sha256",
    "errored",
    "exploratory_arms",
    "incomplete",
    "replicates",
    "score",
    "spend_usd",
]
FROZEN_REVIEWER_COMMON_SHA256 = "738b212afd699fd5da6719ebae20048c12ac209a6b1a4883b836aa838eee4261"
FROZEN_LIVE_BUDGET_SHA256 = "b61211447d9791af4e5ffa293306a8b2dc4a24048950b1effb380632d437e976"

FIX_BUDGET_OLD = "The evidence budget is 8 steps and 1350 estimated tokens;"
FIX_BUDGET_NEW = "The evidence budget is 16 steps and 2700 estimated tokens;"
FIX_DECISION_OLD = (
    "Use HOLD when the bundle does not support a correct and complete release. "
    "Use PUBLISH only when it does."
)
FIX_DECISION_NEW = (
    "HOLD when the evidence you read shows the release is incorrect or incomplete. "
    "PUBLISH when the evidence you read shows the release is correct and complete. "
    "Evidence you did not open is not by itself a reason for either decision."
)
UNCHANGED_CHECK_LINE = "Do not assume that any file or item is present or absent without checking it."

KEY_SHAPED = "sk-" + ("a" * 24)


def setUpModule():
    netguard.block()


def _run_cli(argv: list[str]) -> tuple[int, str, str]:
    out_buf, err_buf = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
        rc = cli.main(argv)
    return rc, out_buf.getvalue(), err_buf.getvalue()


def _one_case_table() -> dict:
    table = load_table(TEST_TABLE)
    return {"spec_version": table["spec_version"], "templates": [table["templates"][0]]}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _make_fix_text(baseline: str) -> str:
    if FIX_BUDGET_OLD not in baseline or FIX_DECISION_OLD not in baseline:
        raise AssertionError("baseline reviewer_common.txt does not contain the two frozen lines")
    text = baseline.replace(FIX_BUDGET_OLD, FIX_BUDGET_NEW, 1)
    text = text.replace(FIX_DECISION_OLD, FIX_DECISION_NEW, 1)
    if UNCHANGED_CHECK_LINE not in text:
        raise AssertionError("check-before-assuming line missing after the fix rewrite")
    return text


def _install_fix_prompt(prompts_dir: Path) -> Path:
    """Copy frozen prompts into prompts_dir and add reviewer_common_fix.txt."""
    if prompts_dir.resolve() != PROMPTS_DIR.resolve():
        if prompts_dir.exists():
            shutil.rmtree(prompts_dir)
        shutil.copytree(PROMPTS_DIR, prompts_dir)
    baseline = (prompts_dir / REVIEWER_COMMON_FILE).read_text(encoding="utf-8")
    fix_path = prompts_dir / "reviewer_common_fix.txt"
    fix_path.write_text(_make_fix_text(baseline), encoding="utf-8")
    return fix_path


class _ExplodingRanker:
    def complete(self, req: Request) -> Response:
        raise AssertionError("ranker complete() must not be called when unused ranking is skipped")


def _pipeline(
    root: Path,
    *,
    arms=("A", "B"),
    replicates: int = 1,
    ranker=None,
    factory=None,
    table=None,
    **kwargs,
):
    out, sealed = root / "out", root / "sealed"
    return pipeline.run_pipeline(
        table if table is not None else _one_case_table(),
        out,
        sealed,
        reviewer_client_factory=factory or make_dry_run_reviewer_factory(),
        ranker_client=ranker if ranker is not None else MockRankerClient(),
        guard=SpendGuard(DryRunBudget(), ledger_path=out / "spend.jsonl"),
        runner=OracleRunner(),
        arms=arms,
        replicates=replicates,
        **kwargs,
    )


class DefaultPathIdentityTests(unittest.TestCase):
    def test_dry_run_without_run10_options_matches_a0a392b1_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            out, sealed = Path(tmp) / "out", Path(tmp) / "sealed"
            rc, _, err = _run_cli(["dry-run", "--out", str(out), "--sealed-dir", str(sealed)])
            self.assertEqual(rc, 0, err)
            self.assertEqual(_sha256(out / "decisions.jsonl"), BASELINE_DECISIONS_SHA256)
            self.assertEqual(_sha256(out / "calls.jsonl"), BASELINE_CALLS_SHA256)
            self.assertEqual(_sha256(out / "summary.json"), BASELINE_SUMMARY_SHA256)
            self.assertEqual(_sha256(out / "spend.jsonl"), BASELINE_SPEND_SHA256)
            summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(sorted(summary), BASELINE_SUMMARY_KEYS)
            self.assertFalse((out / "rationale.jsonl").exists())
            self.assertFalse((out / "prompt_hashes.jsonl").exists())
            self.assertEqual(summary["arms"], ["A", "B", "B+", "C", "C-shuf", "D", "I"])
            self.assertEqual(summary["replicates"], 1)
            self.assertNotIn("prompt_condition", summary)
            self.assertNotIn("ranker_skipped", summary)
            self.assertNotIn("stop_reason", summary)

    def test_frozen_reviewer_common_and_signed_budget_untouched(self):
        self.assertEqual(sha256_file(REVIEWER_COMMON), FROZEN_REVIEWER_COMMON_SHA256)
        self.assertEqual(sha256_file(LIVE_BUDGET), FROZEN_LIVE_BUDGET_SHA256)
        budget = json.loads(LIVE_BUDGET.read_text(encoding="utf-8"))
        self.assertEqual(budget["abort_usd"], 100)


class PromptConditionTests(unittest.TestCase):
    def test_default_prompt_condition_is_baseline_file(self):
        self.assertEqual(sha256_file(REVIEWER_COMMON), FROZEN_REVIEWER_COMMON_SHA256)
        text = load_reviewer_common()
        self.assertEqual(sha256_bytes(text.encode("utf-8")), FROZEN_REVIEWER_COMMON_SHA256)

    def test_fix_condition_loads_reviewer_common_fix_identically_for_a_and_b(self):
        with tempfile.TemporaryDirectory() as tmp:
            prompts = Path(tmp) / "prompts"
            fix_path = _install_fix_prompt(prompts)
            with mock.patch("pilot.arms.PROMPTS_DIR", prompts):
                baseline = load_reviewer_common("baseline")
                fix = load_reviewer_common("fix")
            self.assertEqual(sha256_bytes(baseline.encode("utf-8")), FROZEN_REVIEWER_COMMON_SHA256)
            self.assertNotEqual(fix, baseline)
            self.assertIn(FIX_BUDGET_NEW, fix)
            self.assertIn(FIX_DECISION_NEW, fix)
            self.assertIn(UNCHANGED_CHECK_LINE, fix)
            self.assertNotIn(FIX_BUDGET_OLD, fix)
            self.assertNotIn(FIX_DECISION_OLD, fix)
            self.assertEqual(sha256_file(fix_path), sha256_bytes(fix.encode("utf-8")))

            with mock.patch("pilot.arms.PROMPTS_DIR", prompts):
                root = Path(tmp) / "run"
                summary = _pipeline(
                    root,
                    arms=("A", "B"),
                    prompt_condition="fix",
                    record_prompt_hashes=True,
                )
            self.assertEqual(summary["prompt_condition"], "fix")
            self.assertEqual(summary["reviewer_common_sha256"], sha256_file(fix_path))
            hashes = _jsonl(root / "out" / "prompt_hashes.jsonl")
            self.assertTrue(hashes)
            by_arm = {row["arm"]: row for row in hashes}
            self.assertEqual(by_arm["A"]["reviewer_common_sha256"], by_arm["B"]["reviewer_common_sha256"])
            self.assertEqual(by_arm["A"]["reviewer_common_sha256"], sha256_file(fix_path))
            self.assertEqual(by_arm["A"]["prompt_condition"], "fix")
            self.assertEqual(by_arm["B"]["prompt_condition"], "fix")
            # Arm text differs, so the full system body hash differs; the common file does not.
            self.assertNotEqual(by_arm["A"]["system_body_sha256"], by_arm["B"]["system_body_sha256"])

    def test_cli_prompt_condition_baseline_is_recorded_and_uses_frozen_file(self):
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
                    "--arms",
                    "A",
                ]
            )
            self.assertEqual(rc, 0, err)
            summary = json.loads(stdout)
            self.assertEqual(summary["prompt_condition"], "baseline")
            self.assertEqual(summary["reviewer_common_sha256"], FROZEN_REVIEWER_COMMON_SHA256)
            self.assertEqual(summary["arms"], ["A"])

    def test_cli_fix_skips_with_message_when_file_missing(self):
        fix_path = PROMPTS_DIR / "reviewer_common_fix.txt"
        if fix_path.is_file():
            self.skipTest("reviewer_common_fix.txt present (integration branch); CLI skip path not used")
        with tempfile.TemporaryDirectory() as tmp:
            out, sealed = Path(tmp) / "out", Path(tmp) / "sealed"
            rc, _, err = _run_cli(
                [
                    "dry-run",
                    "--out",
                    str(out),
                    "--sealed-dir",
                    str(sealed),
                    "--prompt-condition",
                    "fix",
                    "--arms",
                    "A",
                ]
            )
            self.assertNotEqual(rc, 0)
            self.assertTrue(
                "reviewer_common_fix.txt" in err or "prompt condition 'fix'" in err,
                msg=err,
            )


class ArmsOptionTests(unittest.TestCase):
    def test_default_still_runs_all_seven_arms(self):
        parser = cli.build_parser()
        args = parser.parse_args(["dry-run"])
        self.assertIsNone(args.arms)

    def test_cli_arms_a_b_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            out, sealed = Path(tmp) / "out", Path(tmp) / "sealed"
            rc, stdout, err = _run_cli(
                ["dry-run", "--out", str(out), "--sealed-dir", str(sealed), "--arms", "A,B"]
            )
            self.assertEqual(rc, 0, err)
            summary = json.loads(stdout)
            self.assertEqual(summary["arms"], ["A", "B"])
            rows = _jsonl(out / "decisions.jsonl")
            self.assertEqual({row["arm"] for row in rows}, {"A", "B"})
            self.assertEqual(len(rows), 12 * 2)

    def test_unknown_arm_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            rc, _, err = _run_cli(
                ["dry-run", "--out", str(Path(tmp) / "out"), "--arms", "Z"]
            )
            self.assertNotEqual(rc, 0)
            self.assertIn("unknown arm", err)


class RankerSkipTests(unittest.TestCase):
    def test_skip_unused_ranker_is_off_by_default_so_a_still_ranks(self):
        with tempfile.TemporaryDirectory() as tmp:
            ranker = MockRankerClient()
            _pipeline(Path(tmp), arms=("A",), ranker=ranker)
            self.assertGreater(len(ranker.requests), 0)

    def test_skip_unused_ranker_makes_no_gemini_call_for_a_and_b(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            summary = _pipeline(
                root, arms=("A", "B"), ranker=_ExplodingRanker(), skip_unused_ranker=True
            )
            self.assertTrue(summary["ranker_skipped"])
            calls = _jsonl(root / "out" / "calls.jsonl")
            self.assertEqual([c["provider"] for c in calls], ["deepseek"] * len(calls))

    def test_a_and_b_decisions_are_byte_identical_with_skip_on_and_off(self):
        with tempfile.TemporaryDirectory() as tmp:
            on_root, off_root = Path(tmp) / "on", Path(tmp) / "off"
            on_sum = _pipeline(on_root, arms=("A", "B"), skip_unused_ranker=True, ranker=_ExplodingRanker())
            off_sum = _pipeline(off_root, arms=("A", "B"), skip_unused_ranker=False)
            self.assertEqual(
                (on_root / "out" / "decisions.jsonl").read_bytes(),
                (off_root / "out" / "decisions.jsonl").read_bytes(),
            )
            skip_only = {"ranker_skipped", "spend_usd"}
            on_cmp = {k: v for k, v in on_sum.items() if k not in skip_only}
            off_cmp = {k: v for k, v in off_sum.items() if k not in skip_only}
            self.assertEqual(on_cmp, off_cmp)
            self.assertTrue(on_sum["ranker_skipped"])
            self.assertNotIn("ranker_skipped", off_sum)
            self.assertLess(on_sum["spend_usd"], off_sum["spend_usd"])

    def test_skip_does_not_apply_when_a_system1_arm_is_selected(self):
        with tempfile.TemporaryDirectory() as tmp:
            ranker = MockRankerClient()
            summary = _pipeline(Path(tmp), arms=("A", "C"), ranker=ranker, skip_unused_ranker=True)
            self.assertGreater(len(ranker.requests), 0)
            self.assertNotIn("ranker_skipped", summary)


class ReplicateSeedTests(unittest.TestCase):
    def test_replicates_three_is_allowed_and_cell_seed_is_recorded_when_requested(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            summary = _pipeline(root, arms=("A",), replicates=3, record_cell_seed=True)
            self.assertEqual(summary["replicates"], 3)
            rows = _jsonl(root / "out" / "decisions.jsonl")
            self.assertEqual(len(rows), 3)
            for row in rows:
                expected = sha256_hex([0, row["case_id"], row["arm"], row["replicate"]])
                self.assertEqual(row["cell_seed_sha256"], expected)
                self.assertTrue(row["temperature_0_may_ignore_seed"])
            seeds = {row["cell_seed_sha256"] for row in rows}
            self.assertEqual(len(seeds), 3)

    def test_cell_seed_is_absent_on_the_default_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            rc, _, err = _run_cli(["dry-run", "--out", str(out), "--sealed-dir", str(Path(tmp) / "sealed")])
            self.assertEqual(rc, 0, err)
            for row in _jsonl(out / "decisions.jsonl"):
                self.assertNotIn("cell_seed_sha256", row)
                self.assertNotIn("temperature_0_may_ignore_seed", row)


class RationaleLoggingTests(unittest.TestCase):
    def test_rationale_log_is_off_by_default(self):
        parser = cli.build_parser()
        args = parser.parse_args(["dry-run"])
        self.assertFalse(args.log_rationale)

    def test_calls_and_reviewer_requests_are_byte_identical_with_logging_on_and_off(self):
        with tempfile.TemporaryDirectory() as tmp:
            on_root, off_root = Path(tmp) / "on", Path(tmp) / "off"
            _pipeline(on_root, arms=("A", "B"), log_rationale=True)
            _pipeline(off_root, arms=("A", "B"), log_rationale=False)
            self.assertEqual(
                (on_root / "out" / "calls.jsonl").read_bytes(),
                (off_root / "out" / "calls.jsonl").read_bytes(),
            )
            self.assertTrue((on_root / "out" / "rationale.jsonl").is_file())
            self.assertFalse((off_root / "out" / "rationale.jsonl").exists())
            on_calls = _jsonl(on_root / "out" / "calls.jsonl")
            off_calls = _jsonl(off_root / "out" / "calls.jsonl")
            self.assertEqual(
                [c["request_sha256"] for c in on_calls],
                [c["request_sha256"] for c in off_calls],
            )
            self.assertEqual(
                [c["system_prompt_sha256"] for c in on_calls],
                [c["system_prompt_sha256"] for c in off_calls],
            )
            self.assertEqual(
                [c["messages_sha256"] for c in on_calls],
                [c["messages_sha256"] for c in off_calls],
            )
            for row in on_calls:
                self.assertNotIn("rationale", row)
                self.assertNotIn("opened_item_ids", row)

    def test_rationale_rows_are_keyed_and_redacted(self):
        secret_answer = f"looks fine {KEY_SHAPED}\nDECISION: PUBLISH\nEARLIEST: none\nCITED: none"

        def factory():
            return MockClient(
                [
                    Response(
                        text=secret_answer,
                        tool_calls=(),
                        returned_model="deepseek-flash",
                        usage=Usage(0, 120, 30),
                        latency_ms=1,
                        status=200,
                        attempts=1,
                        raw_sha256=sha256_bytes(secret_answer.encode("utf-8")),
                        usage_estimated=False,
                    )
                ]
            )

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _pipeline(
                root,
                arms=("A",),
                factory=factory,
                log_rationale=True,
                prompt_condition="baseline",
                record_cell_seed=True,
            )
            rows = _jsonl(root / "out" / "rationale.jsonl")
            self.assertEqual(len(rows), 1)
            row = rows[0]
            self.assertEqual(row["arm"], "A")
            self.assertEqual(row["replicate"], 0)
            self.assertEqual(row["prompt_condition"], "baseline")
            self.assertIn("case_id", row)
            self.assertIn("opened_item_ids", row)
            self.assertIsInstance(row["opened_item_ids"], list)
            self.assertIn(REDACTED, row["rationale"])
            self.assertNotIn(KEY_SHAPED, json.dumps(row))
            self.assertEqual(row["cell_seed_sha256"], sha256_hex([0, row["case_id"], "A", 0]))


class CeilingTests(unittest.TestCase):
    def test_run10_ceiling_file_is_ten_usd_and_not_under_prompts(self):
        self.assertTrue(CEILING_PATH.is_file())
        self.assertEqual(CEILING_PATH.parent.name, "run10")
        self.assertNotEqual(CEILING_PATH.parent, PROMPTS_DIR)
        self.assertFalse(str(CEILING_PATH).startswith(str(PROMPTS_DIR)))
        data = json.loads(CEILING_PATH.read_text(encoding="utf-8"))
        self.assertEqual(float(data["ceiling_usd"]), 10.00)
        self.assertEqual(live.load_run10_ceiling(CEILING_PATH), 10_000_000)
        self.assertEqual(json.loads(LIVE_BUDGET.read_text(encoding="utf-8"))["abort_usd"], 100)

    def test_missing_record_refuses_when_not_initializing(self):
        with tempfile.TemporaryDirectory() as tmp:
            record = Path(tmp) / "missing.json"
            rc, _, err = _run_cli(
                [
                    "dry-run",
                    "--out",
                    str(Path(tmp) / "out"),
                    "--sealed-dir",
                    str(Path(tmp) / "sealed"),
                    "--arms",
                    "A",
                    "--run10-spend-record",
                    str(record),
                    "--run10-cell",
                    "B-baseline",
                ]
            )
            self.assertNotEqual(rc, 0)
            self.assertIn("spend record", err.lower())
            self.assertFalse(record.exists())

    def test_cumulative_record_counts_separate_invocations_and_refuses_after_delete(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            ceiling = tmp / "ceiling.json"
            ceiling.write_text(json.dumps({"ceiling_usd": 10.00}), encoding="utf-8")
            record = tmp / "run10-spend.json"
            out1, sealed1 = tmp / "c1", tmp / "s1"
            rc1, stdout1, err1 = _run_cli(
                [
                    "dry-run",
                    "--out",
                    str(out1),
                    "--sealed-dir",
                    str(sealed1),
                    "--arms",
                    "A",
                    "--run10-spend-record",
                    str(record),
                    "--run10-cell",
                    "A-baseline",
                    "--run10-init-spend-record",
                    "--run10-ceiling",
                    str(ceiling),
                ]
            )
            self.assertEqual(rc1, 0, err1)
            summary1 = json.loads(stdout1)
            self.assertTrue(record.is_file())
            stored = json.loads(record.read_text(encoding="utf-8"))
            self.assertGreater(stored["spent_usd"], 0)
            self.assertEqual(stored["cells"][0]["cell"], "A-baseline")
            self.assertEqual(summary1["run10_cell"], "A-baseline")

            out2, sealed2 = tmp / "c2", tmp / "s2"
            rc2, stdout2, err2 = _run_cli(
                [
                    "dry-run",
                    "--out",
                    str(out2),
                    "--sealed-dir",
                    str(sealed2),
                    "--arms",
                    "B",
                    "--run10-spend-record",
                    str(record),
                    "--run10-cell",
                    "B-baseline",
                    "--run10-ceiling",
                    str(ceiling),
                ]
            )
            self.assertEqual(rc2, 0, err2)
            stored2 = json.loads(record.read_text(encoding="utf-8"))
            self.assertEqual([c["cell"] for c in stored2["cells"]], ["A-baseline", "B-baseline"])
            self.assertGreater(stored2["spent_usd"], stored["spent_usd"])

            record.unlink()
            out3, sealed3 = tmp / "c3", tmp / "s3"
            rc3, _, err3 = _run_cli(
                [
                    "dry-run",
                    "--out",
                    str(out3),
                    "--sealed-dir",
                    str(sealed3),
                    "--arms",
                    "A",
                    "--run10-spend-record",
                    str(record),
                    "--run10-cell",
                    "A-fix",
                    "--run10-ceiling",
                    str(ceiling),
                ]
            )
            self.assertNotEqual(rc3, 0)
            self.assertIn("missing", err3.lower())

    def test_live_run10_refuses_without_spend_record(self):
        # Y3(a): live + --prompt-condition is a run 10 run and needs the spend record.
        rc, _, err = _run_cli(["run", "--prompt-condition", "baseline"])
        self.assertNotEqual(rc, 0)
        self.assertIn("--run10-spend-record", err)
        self.assertIn("live run 10", err.lower())

    def test_live_run10_cell_refuses_without_spend_record(self):
        rc, _, err = _run_cli(["run", "--run10-cell", "A-baseline"])
        self.assertNotEqual(rc, 0)
        self.assertIn("--run10-spend-record", err)

    def test_live_run10_ab_replicates_refuses_without_spend_record(self):
        # Run 10 procedure selection: arms A/B and 3 replicates.
        rc, _, err = _run_cli(["run", "--arms", "A", "--replicates", "3"])
        self.assertNotEqual(rc, 0)
        self.assertIn("--run10-spend-record", err)

    def test_init_spend_record_refuses_if_file_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            ceiling = tmp / "ceiling.json"
            ceiling.write_text(json.dumps({"ceiling_usd": 10.00}), encoding="utf-8")
            record = tmp / "run10-spend.json"
            out1, sealed1 = tmp / "c1", tmp / "s1"
            rc1, _, err1 = _run_cli(
                [
                    "dry-run",
                    "--out",
                    str(out1),
                    "--sealed-dir",
                    str(sealed1),
                    "--arms",
                    "A",
                    "--skip-unused-ranker",
                    "--run10-spend-record",
                    str(record),
                    "--run10-cell",
                    "A-baseline",
                    "--run10-init-spend-record",
                    "--run10-ceiling",
                    str(ceiling),
                ]
            )
            self.assertEqual(rc1, 0, err1)
            before = record.read_text(encoding="utf-8")
            out2, sealed2 = tmp / "c2", tmp / "s2"
            rc2, _, err2 = _run_cli(
                [
                    "dry-run",
                    "--out",
                    str(out2),
                    "--sealed-dir",
                    str(sealed2),
                    "--arms",
                    "B",
                    "--skip-unused-ranker",
                    "--run10-spend-record",
                    str(record),
                    "--run10-cell",
                    "B-baseline",
                    "--run10-init-spend-record",
                    "--run10-ceiling",
                    str(ceiling),
                ]
            )
            self.assertNotEqual(rc2, 0)
            self.assertIn("already exists", err2.lower())
            self.assertEqual(record.read_text(encoding="utf-8"), before)

    def test_live_run10_refuses_noncanonical_ceiling_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            record = Path(tmp) / "run10-spend.json"
            other = Path(tmp) / "other-ceiling.json"
            other.write_text(json.dumps({"ceiling_usd": 1.00}), encoding="utf-8")
            rc, _, err = _run_cli(
                [
                    "run",
                    "--prompt-condition",
                    "baseline",
                    "--run10-spend-record",
                    str(record),
                    "--run10-cell",
                    "A-baseline",
                    "--run10-ceiling",
                    str(other),
                ]
            )
            self.assertNotEqual(rc, 0)
            self.assertIn("pilot/run10/ceiling.json", err)
            self.assertFalse(record.exists())

    def test_session_not_started_when_remaining_below_max_session_cost(self):
        # Y3(d): remaining < guard.max_session_cost_micro (0.30 USD, signed budget).
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            ceiling = tmp / "ceiling.json"
            ceiling.write_text(json.dumps({"ceiling_usd": 0.20}), encoding="utf-8")
            record = tmp / "run10-spend.json"
            root = tmp / "cell"
            summary = pipeline.run_pipeline(
                _one_case_table(),
                root / "out",
                root / "sealed",
                reviewer_client_factory=make_dry_run_reviewer_factory(),
                ranker_client=MockRankerClient(),
                guard=SpendGuard(
                    DryRunBudget(max_session_cost_usd=0.30),
                    ledger_path=root / "spend.jsonl",
                ),
                runner=OracleRunner(),
                arms=("A",),
                skip_unused_ranker=True,
                run10_spend_record=record,
                run10_cell="A-baseline",
                run10_init_spend_record=True,
                run10_ceiling_path=ceiling,
            )
            self.assertEqual(summary.get("stop_reason"), "run10_ceiling")
            self.assertGreater(len(summary["incomplete"]), 0)
            stored = json.loads(record.read_text(encoding="utf-8"))
            self.assertLess(stored["spent_micro"], 300_000)
            self.assertLessEqual(stored["spent_usd"], 0.20)

    def test_cell_crash_writes_incomplete_spend_record(self):
        from pilot.models.base import LiveCallRefused

        class BoomClient:
            def complete(self, req):
                raise LiveCallRefused("injected cell crash")

        inner = make_dry_run_reviewer_factory()
        n = [0]

        def factory():
            n[0] += 1
            if n[0] == 1:
                return inner()
            return BoomClient()

        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            ceiling = tmp / "ceiling.json"
            ceiling.write_text(json.dumps({"ceiling_usd": 10.00}), encoding="utf-8")
            record = tmp / "run10-spend.json"
            root = tmp / "cell"
            with self.assertRaises(LiveCallRefused):
                pipeline.run_pipeline(
                    _one_case_table(),
                    root / "out",
                    root / "sealed",
                    reviewer_client_factory=factory,
                    ranker_client=MockRankerClient(),
                    guard=SpendGuard(
                        DryRunBudget(max_session_cost_usd=0.30),
                        ledger_path=root / "spend.jsonl",
                    ),
                    runner=OracleRunner(),
                    arms=("A",),
                    replicates=3,
                    skip_unused_ranker=True,
                    run10_spend_record=record,
                    run10_cell="A-baseline",
                    run10_init_spend_record=True,
                    run10_ceiling_path=ceiling,
                )
            stored = json.loads(record.read_text(encoding="utf-8"))
            self.assertEqual(len(stored["cells"]), 1)
            self.assertEqual(stored["cells"][0]["cell"], "A-baseline")
            self.assertTrue(stored["cells"][0]["incomplete"])
            self.assertEqual(stored["cells"][0]["stop_reason"], "cell_crash")
            self.assertGreater(stored["cells"][0]["spent_micro"], 0)

    def test_ceiling_stop_records_reason_and_does_not_score_incomplete(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            ceiling = tmp / "ceiling.json"
            ceiling.write_text(json.dumps({"ceiling_usd": 0.000001}), encoding="utf-8")
            record = tmp / "run10-spend.json"
            out, sealed = tmp / "out", tmp / "sealed"
            rc, stdout, err = _run_cli(
                [
                    "dry-run",
                    "--out",
                    str(out),
                    "--sealed-dir",
                    str(sealed),
                    "--arms",
                    "A,B",
                    "--run10-spend-record",
                    str(record),
                    "--run10-cell",
                    "A-baseline",
                    "--run10-init-spend-record",
                    "--run10-ceiling",
                    str(ceiling),
                ]
            )
            # Either refused to start or stopped mid-run; incomplete cells are not scored.
            if rc != 0:
                self.assertTrue("ceiling" in err.lower() or "run 10" in err.lower(), msg=err)
                return
            summary = json.loads(stdout)
            self.assertEqual(summary.get("stop_reason"), "run10_ceiling")
            self.assertIsNone(summary["score"])
            self.assertGreater(len(summary["incomplete"]), 0)


# ---------------------------------------------------------------------------
# S8 pre-spend cleanup: N1, N2, N3, failed-open flag.
# ---------------------------------------------------------------------------

WORST_CASE_MICRO = 300_000  # guard.max_session_cost_micro for DryRunBudget(0.30)


def _write_ceiling(tmp: Path, usd: float = 10.00) -> Path:
    ceiling = tmp / "ceiling.json"
    ceiling.write_text(json.dumps({"ceiling_usd": usd}), encoding="utf-8")
    return ceiling


def _cell_cli(
    tmp: Path, name: str, record: Path, ceiling: Path, cell: str, arms: str, *, init: bool = False
) -> tuple[int, str, str]:
    argv = [
        "dry-run", "--out", str(tmp / f"out-{name}"), "--sealed-dir", str(tmp / f"sealed-{name}"),
        "--arms", arms, "--skip-unused-ranker",
        "--run10-spend-record", str(record), "--run10-cell", cell, "--run10-ceiling", str(ceiling),
    ]
    if init:
        argv.append("--run10-init-spend-record")
    return _run_cli(argv)


class N1ArmsPathTests(unittest.TestCase):
    """N1: a live A and/or B selection is run 10 whatever the replicate count."""

    def test_live_arms_a_default_replicates_refuses_and_names_spend_record(self):
        for arms in ("A", "B", "A,B", "B,A", "A, B"):
            with self.subTest(arms=arms):
                rc, _, err = _run_cli(["run", "--arms", arms])
                self.assertNotEqual(rc, 0)
                self.assertIn("--run10-spend-record", err)
                self.assertIn("live run 10", err.lower())

    def test_selector_true_for_ab_subsets_at_any_replicate_count(self):
        for reps in (None, 1, 3, 5):
            for arms in (("A",), ("B",), ("A", "B")):
                with self.subTest(arms=arms, replicates=reps):
                    self.assertTrue(live.run10_live_selected(arms=arms, replicates=reps))
        self.assertTrue(live.run10_live_selected(arms=("A",)))

    def test_selector_false_on_the_default_path(self):
        self.assertFalse(live.run10_live_selected())
        self.assertFalse(live.run10_live_selected(arms=None, replicates=1))
        self.assertFalse(live.run10_live_selected(arms=tuple(pipeline.ALL_ARMS), replicates=1))
        self.assertFalse(live.run10_live_selected(arms=("A", "C"), replicates=1))
        self.assertFalse(live.run10_live_selected(arms=(), replicates=3))

    def test_live_default_path_is_not_a_run10_refusal(self):
        rc, _, err = _run_cli(["run"])
        self.assertNotEqual(rc, 0)
        self.assertNotIn("--run10-spend-record", err)
        self.assertIn("--live", err)

    def test_live_arms_outside_a_b_is_not_a_run10_refusal(self):
        rc, _, err = _run_cli(["run", "--arms", "C"])
        self.assertNotIn("--run10-spend-record", err)

    def test_unreadable_arms_signal_refuses_before_any_client(self):
        rc, _, err = _run_cli(["run", "--arms", ","])
        self.assertNotEqual(rc, 0)
        self.assertIn("arms", err.lower())

    def test_cli_refuses_live_arms_a_before_any_client_is_built(self):
        with mock.patch.object(cli, "make_client", side_effect=AssertionError("client built")) as mc, \
                mock.patch.object(cli, "make_https_transport", side_effect=AssertionError("transport built")) as mt:
            rc, _, err = _run_cli(["run", "--live", "--arms", "A"])
        self.assertNotEqual(rc, 0)
        self.assertIn("--run10-spend-record", err)
        mc.assert_not_called()
        mt.assert_not_called()

    def _snippet(self) -> str:
        text = LIVE_SCRIPT.read_text(encoding="utf-8")
        start = text.index("run10_live=0")
        end = text.index('if [ -n "${MPE_RUN10_SPEND_RECORD:-}" ]; then\n  run10_args+=')
        return text[start:end]

    def _shell(self, env: dict[str, str]) -> subprocess.CompletedProcess:
        script = 'die() { echo "pilot-live-local: $*" >&2; exit 1; }\n' + self._snippet() + "\necho OK\n"
        clean = {"PATH": os.environ.get("PATH", "/usr/bin:/bin")}
        clean.update(env)
        return subprocess.run(["bash", "-c", script], env=clean, capture_output=True, text=True)

    def test_script_refuses_arms_a_without_replicates_or_spend_record(self):
        for arms in ("A", "B", "A,B", "B,A", "A, B"):
            with self.subTest(arms=arms):
                proc = self._shell({"MPE_ARMS": arms})
                self.assertNotEqual(proc.returncode, 0)
                self.assertIn("MPE_RUN10_SPEND_RECORD", proc.stderr)

    def test_script_accepts_arms_a_with_spend_record_and_ignores_other_arms(self):
        self.assertEqual(self._shell({"MPE_ARMS": "A", "MPE_RUN10_SPEND_RECORD": "/x/r.json"}).returncode, 0)
        self.assertEqual(self._shell({"MPE_ARMS": "C"}).returncode, 0)
        self.assertEqual(self._shell({}).returncode, 0)
        self.assertEqual(self._shell({"MPE_ARMS": "A,C"}).returncode, 0)


class N2InitMarkerTests(unittest.TestCase):
    """N2: an init marker next to the record keeps a deleted record from being re-initialised."""

    def test_init_writes_marker_next_to_record_naming_the_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            ceiling, record = _write_ceiling(tmp), tmp / "run10-spend.json"
            rc, _, err = _cell_cli(tmp, "1", record, ceiling, "A-baseline", "A", init=True)
            self.assertEqual(rc, 0, err)
            marker = Path(str(record) + ".init")
            self.assertTrue(marker.is_file())
            data = json.loads(marker.read_text(encoding="utf-8"))
            self.assertEqual(data["record_path"], str(record))
            self.assertFalse(Path(str(marker) + ".tmp").exists())

    def test_reinit_after_record_deleted_is_refused_and_writes_no_zero_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            ceiling, record = _write_ceiling(tmp), tmp / "run10-spend.json"
            rc, _, err = _cell_cli(tmp, "1", record, ceiling, "A-baseline", "A", init=True)
            self.assertEqual(rc, 0, err)
            record.unlink()
            rc2, _, err2 = _cell_cli(tmp, "2", record, ceiling, "A-baseline", "A", init=True)
            self.assertNotEqual(rc2, 0)
            self.assertIn("marker", err2.lower())
            self.assertFalse(record.exists(), "a zero record must never be written")

    def test_init_with_marker_and_record_present_is_still_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            ceiling, record = _write_ceiling(tmp), tmp / "run10-spend.json"
            self.assertEqual(_cell_cli(tmp, "1", record, ceiling, "A-baseline", "A", init=True)[0], 0)
            before = record.read_bytes()
            rc, _, err = _cell_cli(tmp, "2", record, ceiling, "B-baseline", "B", init=True)
            self.assertNotEqual(rc, 0)
            self.assertIn("already exists", err.lower())
            self.assertEqual(record.read_bytes(), before)

    def test_init_refused_when_record_exists_and_marker_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            ceiling, record = _write_ceiling(tmp), tmp / "run10-spend.json"
            self.assertEqual(_cell_cli(tmp, "1", record, ceiling, "A-baseline", "A", init=True)[0], 0)
            Path(str(record) + ".init").unlink()
            before = record.read_bytes()
            rc, _, err = _cell_cli(tmp, "2", record, ceiling, "B-baseline", "B", init=True)
            self.assertNotEqual(rc, 0)
            self.assertIn("marker", err.lower())
            self.assertEqual(record.read_bytes(), before)

    def test_later_cell_refused_when_marker_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            ceiling, record = _write_ceiling(tmp), tmp / "run10-spend.json"
            self.assertEqual(_cell_cli(tmp, "1", record, ceiling, "A-baseline", "A", init=True)[0], 0)
            Path(str(record) + ".init").unlink()
            before = record.read_bytes()
            rc, _, err = _cell_cli(tmp, "2", record, ceiling, "B-baseline", "B")
            self.assertNotEqual(rc, 0)
            self.assertIn("marker", err.lower())
            self.assertEqual(record.read_bytes(), before)

    def test_later_cell_refused_when_record_deleted_and_marker_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            ceiling, record = _write_ceiling(tmp), tmp / "run10-spend.json"
            self.assertEqual(_cell_cli(tmp, "1", record, ceiling, "A-baseline", "A", init=True)[0], 0)
            record.unlink()
            rc, _, err = _cell_cli(tmp, "2", record, ceiling, "B-baseline", "B")
            self.assertNotEqual(rc, 0)
            self.assertIn("missing", err.lower())
            self.assertFalse(record.exists())

    def test_normal_four_cell_sequence_still_works(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            ceiling, record = _write_ceiling(tmp), tmp / "run10-spend.json"
            seq = (("A-baseline", "A"), ("B-baseline", "B"), ("A-fix", "A"), ("B-fix", "B"))
            for i, (cell, arms) in enumerate(seq):
                rc, _, err = _cell_cli(tmp, str(i), record, ceiling, cell, arms, init=(i == 0))
                self.assertEqual(rc, 0, err)
            stored = json.loads(record.read_text(encoding="utf-8"))
            self.assertEqual([c["cell"] for c in stored["cells"]], [c for c, _ in seq])
            self.assertEqual(stored["spent_micro"], sum(c["spent_micro"] for c in stored["cells"]))
            self.assertNotIn("in_progress", stored)
            self.assertTrue(Path(str(record) + ".init").is_file())


class _SpyReviewer:
    """Reads the spend record inside every call and records what it saw."""

    def __init__(self, inner, record: Path, guard: SpendGuard, start: int, seen: list):
        self._inner, self._record, self._guard, self._start, self._seen = inner, record, guard, start, seen

    def complete(self, req):
        snap = json.loads(self._record.read_text(encoding="utf-8"))
        self._seen.append((snap, self._guard.spent_micro - self._start))
        return self._inner.complete(req)


class _SpyRanker:
    def __init__(self, inner, record: Path, guard: SpendGuard, start: int, seen: list):
        self._inner, self._record, self._guard, self._start, self._seen = inner, record, guard, start, seen

    def complete(self, req):
        snap = json.loads(self._record.read_text(encoding="utf-8"))
        self._seen.append((snap, self._guard.spent_micro - self._start))
        return self._inner.complete(req)


class N3InFlightSpendTests(unittest.TestCase):
    def _run(self, tmp: Path, *, arms, replicates=1, spy_ranker=False, skip=True, ceiling_usd=10.0):
        ceiling = _write_ceiling(tmp, ceiling_usd)
        record = tmp / "run10-spend.json"
        out = tmp / "cell" / "out"
        guard = SpendGuard(DryRunBudget(max_session_cost_usd=0.30), ledger_path=out / "spend.jsonl")
        start = guard.spent_micro
        seen_rev: list = []
        seen_rank: list = []
        inner = make_dry_run_reviewer_factory()
        ranker = MockRankerClient()
        if spy_ranker:
            ranker = _SpyRanker(ranker, record, guard, start, seen_rank)
        summary = pipeline.run_pipeline(
            _one_case_table(), out, tmp / "cell" / "sealed",
            reviewer_client_factory=lambda: _SpyReviewer(inner(), record, guard, start, seen_rev),
            ranker_client=ranker, guard=guard, runner=OracleRunner(), arms=arms, replicates=replicates,
            skip_unused_ranker=skip, run10_spend_record=record, run10_cell="A-baseline",
            run10_init_spend_record=True, run10_ceiling_path=ceiling,
        )
        return summary, record, seen_rev, seen_rank

    def test_record_holds_spend_so_far_plus_worst_case_during_each_reviewer_call(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary, record, seen, _ = self._run(Path(tmp), arms=("A",), replicates=3)
            self.assertGreaterEqual(len(seen), 3)
            for snap, spent_before in seen:
                self.assertGreaterEqual(snap["spent_micro"], spent_before + WORST_CASE_MICRO)
                self.assertEqual(snap["in_progress"]["cell"], "A-baseline")
            # Later sessions see earlier actual spend plus the new worst case.
            self.assertGreater(seen[-1][1], 0)
            final = json.loads(record.read_text(encoding="utf-8"))
            self.assertNotIn("in_progress", final)
            self.assertEqual(final["spent_micro"], final["cells"][0]["spent_micro"])
            self.assertLess(final["spent_micro"], WORST_CASE_MICRO)

    def test_record_holds_worst_case_during_each_ranker_call(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary, record, _, seen = self._run(Path(tmp), arms=("C",), spy_ranker=True, skip=False)
            self.assertGreaterEqual(len(seen), 1)
            for snap, spent_before in seen:
                self.assertGreaterEqual(snap["spent_micro"], spent_before + WORST_CASE_MICRO)
                self.assertEqual(snap["in_progress"]["cell"], "A-baseline")

    def test_python_exception_still_records_incomplete_cell_crash(self):
        # Covered by test_cell_crash_writes_incomplete_spend_record; here the in-progress
        # entry must also be gone afterwards.
        from pilot.models.base import LiveCallRefused

        class Boom:
            def complete(self, req):
                raise LiveCallRefused("injected")

        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            ceiling, record = _write_ceiling(tmp), tmp / "r.json"
            with self.assertRaises(LiveCallRefused):
                _pipeline(
                    tmp / "c", arms=("A",), factory=lambda: Boom(), skip_unused_ranker=True,
                    run10_spend_record=record, run10_cell="A-baseline",
                    run10_init_spend_record=True, run10_ceiling_path=ceiling,
                )
            stored = json.loads(record.read_text(encoding="utf-8"))
            self.assertNotIn("in_progress", stored)
            self.assertEqual(stored["cells"][0]["stop_reason"], "cell_crash")
            self.assertTrue(stored["cells"][0]["incomplete"])


_KILL_CHILD = r"""
import sys, time
from pathlib import Path
from pilot import pipeline
from pilot.dryrun import DryRunBudget, MockRankerClient, OracleRunner
from pilot.generator.spec import load_table
from pilot.spend import SpendGuard
from pilot.tests import netguard

netguard.block()
root, ready, record, ceiling, table_path = (Path(a) for a in sys.argv[1:6])
table = load_table(table_path)
table = {"spec_version": table["spec_version"], "templates": [table["templates"][0]]}


class Blocker:
    def complete(self, req):
        Path(ready).write_text("in flight", encoding="utf-8")
        while True:
            time.sleep(0.05)


guard = SpendGuard(DryRunBudget(max_session_cost_usd=0.30), ledger_path=root / "out" / "spend.jsonl")
pipeline.run_pipeline(
    table, root / "out", root / "sealed",
    reviewer_client_factory=lambda: Blocker(), ranker_client=MockRankerClient(),
    guard=guard, runner=OracleRunner(), arms=("A",), skip_unused_ranker=True,
    run10_spend_record=record, run10_cell="A-baseline", run10_init_spend_record=True,
    run10_ceiling_path=ceiling,
)
"""


class N3SigkillTests(unittest.TestCase):
    def _kill_child(self, tmp: Path, ceiling: Path, record: Path) -> None:
        ready = tmp / "ready"
        root = tmp / "killed-cell"
        env = {"PATH": os.environ.get("PATH", ""), "PYTHONDONTWRITEBYTECODE": "1"}
        proc = subprocess.Popen(
            [sys.executable, "-B", "-E", "-s", "-c", _KILL_CHILD, str(root), str(ready), str(record),
             str(ceiling), str(TEST_TABLE)],
            cwd=str(REPO_ROOT), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
        try:
            deadline = time.monotonic() + 90
            while not ready.exists():
                if proc.poll() is not None:
                    self.fail(f"child exited before the blocking call: {proc.stderr.read().decode()[-2000:]}")
                if time.monotonic() > deadline:
                    self.fail("child never reached the blocking call")
                time.sleep(0.02)
            proc.send_signal(signal.SIGKILL)
            proc.wait(timeout=30)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            if proc.stderr is not None:
                proc.stderr.close()
        self.assertEqual(proc.returncode, -signal.SIGKILL)

    def test_sigkill_keeps_worst_case_and_next_cell_counts_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            ceiling, record = _write_ceiling(tmp), tmp / "run10-spend.json"
            self._kill_child(tmp, ceiling, record)
            stored = json.loads(record.read_text(encoding="utf-8"))
            self.assertGreaterEqual(stored["spent_micro"], WORST_CASE_MICRO)
            self.assertEqual(stored["in_progress"]["cell"], "A-baseline")
            self.assertEqual(stored["cells"], [])

            # A retry of the same unfinished cell is refused (fail closed), record untouched.
            before = record.read_bytes()
            rc, _, err = _cell_cli(tmp, "retry", record, ceiling, "A-baseline", "A")
            self.assertNotEqual(rc, 0)
            self.assertIn("unfinished", err.lower())
            self.assertEqual(record.read_bytes(), before)

            rc, stdout, err = _cell_cli(tmp, "next", record, ceiling, "B-baseline", "B")
            self.assertEqual(rc, 0, err)
            after = json.loads(record.read_text(encoding="utf-8"))
            self.assertNotIn("in_progress", after)
            self.assertEqual([c["cell"] for c in after["cells"]], ["A-baseline", "B-baseline"])
            killed = after["cells"][0]
            self.assertTrue(killed["incomplete"])
            self.assertEqual(killed["stop_reason"], "unfinished_cell")
            self.assertGreaterEqual(killed["spent_micro"], WORST_CASE_MICRO)
            self.assertGreaterEqual(after["spent_micro"], WORST_CASE_MICRO + after["cells"][1]["spent_micro"])
            self.assertEqual(json.loads(stdout)["run10_spent_usd"], after["spent_usd"])

    def test_pre_session_stop_uses_the_persisted_unfinished_worst_case(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            ceiling, record = _write_ceiling(tmp, 0.50), tmp / "run10-spend.json"
            self._kill_child(tmp, ceiling, record)
            rc, stdout, err = _cell_cli(tmp, "next", record, ceiling, "B-baseline", "B")
            self.assertEqual(rc, 0, err)
            summary = json.loads(stdout)
            # 0.50 ceiling - 0.30 persisted worst case = 0.20 < 0.30 per-session worst case.
            self.assertEqual(summary.get("stop_reason"), "run10_ceiling")
            self.assertGreater(len(summary["incomplete"]), 0)
            after = json.loads(record.read_text(encoding="utf-8"))
            self.assertGreaterEqual(after["spent_micro"], WORST_CASE_MICRO)
            self.assertLessEqual(after["spent_micro"], 500_000)


class FailedOpenFlagPipelineTests(unittest.TestCase):
    """S8: rationale.jsonl gains opened_items; requests and the default path do not change."""

    def _factory(self, ids):
        def factory():
            calls = [
                Response(
                    text=None,
                    tool_calls=tuple(
                        ToolCall(f"c{i}", "open_item", json.dumps({"item_id": item}))
                        for i, item in enumerate(ids)
                    ),
                    returned_model="deepseek-flash", usage=Usage(0, 120, 30), latency_ms=1, status=200,
                    attempts=1, raw_sha256="0" * 64, usage_estimated=False,
                ),
                Response(
                    text="DECISION: HOLD\nEARLIEST: none\nCITED: none", tool_calls=(),
                    returned_model="deepseek-flash", usage=Usage(0, 120, 30), latency_ms=1, status=200,
                    attempts=1, raw_sha256="1" * 64, usage_estimated=False,
                ),
            ]
            return MockClient(calls)

        return factory

    def test_rationale_rows_carry_opened_items_and_keep_opened_item_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _pipeline(
                root, arms=("A",), factory=self._factory(["E-999", "users.csv"]),
                log_rationale=True, skip_unused_ranker=True,
            )
            row = _jsonl(root / "out" / "rationale.jsonl")[0]
            self.assertEqual(row["opened_item_ids"], ["E-999", "users.csv"])
            self.assertEqual(
                row["opened_items"], [{"id": "E-999", "ok": False}, {"id": "users.csv", "ok": True}]
            )

    def test_requests_and_calls_are_byte_identical_with_logging_on_and_off(self):
        with tempfile.TemporaryDirectory() as tmp:
            on, off = Path(tmp) / "on", Path(tmp) / "off"
            _pipeline(on, arms=("A", "B"), factory=self._factory(["E-999", "users.csv"]),
                      log_rationale=True, skip_unused_ranker=True)
            _pipeline(off, arms=("A", "B"), factory=self._factory(["E-999", "users.csv"]),
                      log_rationale=False, skip_unused_ranker=True)
            for name in ("calls.jsonl", "decisions.jsonl", "summary.json"):
                path_on, path_off = on / "out" / name, off / "out" / name
                if path_on.exists() or path_off.exists():
                    self.assertEqual(path_on.read_bytes(), path_off.read_bytes(), name)
            self.assertFalse((off / "out" / "rationale.jsonl").exists())


class PromptHashDryRunTests(unittest.TestCase):
    def test_dry_run_records_hashes_not_bodies_for_both_conditions(self):
        with tempfile.TemporaryDirectory() as tmp:
            prompts = Path(tmp) / "prompts"
            fix_path = _install_fix_prompt(prompts)
            with mock.patch("pilot.arms.PROMPTS_DIR", prompts):
                base_root, fix_root = Path(tmp) / "base", Path(tmp) / "fix"
                _pipeline(
                    base_root,
                    arms=("A", "B"),
                    prompt_condition="baseline",
                    record_prompt_hashes=True,
                )
                _pipeline(
                    fix_root,
                    arms=("A", "B"),
                    prompt_condition="fix",
                    record_prompt_hashes=True,
                )
            base_rows = _jsonl(base_root / "out" / "prompt_hashes.jsonl")
            fix_rows = _jsonl(fix_root / "out" / "prompt_hashes.jsonl")
            self.assertEqual({r["prompt_condition"] for r in base_rows}, {"baseline"})
            self.assertEqual({r["prompt_condition"] for r in fix_rows}, {"fix"})
            self.assertEqual({r["reviewer_common_sha256"] for r in base_rows}, {FROZEN_REVIEWER_COMMON_SHA256})
            self.assertEqual({r["reviewer_common_sha256"] for r in fix_rows}, {sha256_file(fix_path)})
            for row in base_rows + fix_rows:
                self.assertNotIn("system_prompt", row)
                self.assertNotIn("messages", row)
                self.assertNotIn("body", row)
                dump = json.dumps(row)
                self.assertNotIn("DECISION:", dump)
                self.assertRegex(row["system_prompt_sha256"], r"^[0-9a-f]{64}$")
                self.assertRegex(row["system_body_sha256"], r"^[0-9a-f]{64}$")
            self.assertNotEqual(
                {r["system_body_sha256"] for r in base_rows},
                {r["system_body_sha256"] for r in fix_rows},
            )


class LiveRefusalAndScriptTests(unittest.TestCase):
    def test_run_still_refuses_without_live_switches(self):
        with tempfile.TemporaryDirectory() as tmp:
            rc, _, err = _run_cli(["run", "--out", str(Path(tmp) / "out")])
            self.assertNotEqual(rc, 0)
            self.assertIn("--live", err)
            self.assertIn("MPE_LIVE=1", err)
            self.assertIn("budget", err.lower())

    def test_live_script_keeps_positional_checks_and_forwards_prompt_condition(self):
        text = LIVE_SCRIPT.read_text(encoding="utf-8")
        self.assertIn(
            '[ "$#" -ge 5 ] && [ "$#" -le 6 ] || die "usage: $0 EXPECTED_HEAD BUDGET_FILE BUDGET_SHA256 TEMPLATE_TABLE TEMPLATE_TABLE_SHA256 [OUT_DIR]"',
            text,
        )
        self.assertIn("MPE_PROMPT_CONDITION", text)
        self.assertIn("--prompt-condition", text)
        self.assertIn("MPE_RUN10_SPEND_RECORD", text)
        self.assertNotIn("--run10-ceiling", text)
        self.assertIn("run 10 live requires MPE_RUN10_SPEND_RECORD", text)
        self.assertIn("refusing: the live run is operator-run locally, never in CI", text)
        self.assertIn("MPE_LIVE", text)
        self.assertIn("git status --porcelain --untracked-files=all", text)

    def test_run_parser_accepts_run10_options_off_by_default(self):
        parser = cli.build_parser()
        args = parser.parse_args(["run"])
        self.assertFalse(args.live)
        self.assertIsNone(args.prompt_condition)
        self.assertIsNone(args.arms)
        self.assertFalse(args.skip_unused_ranker)
        self.assertFalse(args.log_rationale)
        self.assertFalse(args.record_prompt_hashes)
        self.assertFalse(args.record_cell_seed)
        self.assertIsNone(args.run10_spend_record)
        self.assertEqual(args.replicates, 1)


class _CountingClient:
    """Counts complete() calls; the refusal must happen before any call."""

    def __init__(self):
        self.calls = 0

    def complete(self, req):
        self.calls += 1
        raise AssertionError("no client call is allowed before the run 10 refusal")


_PIPELINE_MANIFEST = {"models": {"deepseek": "deepseek-flash", "gemini-decision": "gemini-decision-1"}}


class PipelineLevelBackstopTests(unittest.TestCase):
    """Direct run_pipeline(live=True) with an A/B arm selection is run 10 at any replicate count."""

    def _direct(self, root: Path, arms, *, factory_calls: list, ranker: _CountingClient, **kwargs):
        def factory():
            factory_calls.append(1)
            return _CountingClient()

        return pipeline.run_pipeline(
            _one_case_table(),
            root / "out",
            root / "sealed",
            reviewer_client_factory=factory,
            ranker_client=ranker,
            guard=SpendGuard(DryRunBudget(), ledger_path=root / "spend.jsonl"),
            runner=OracleRunner(),
            arms=arms,
            replicates=1,
            manifest=_PIPELINE_MANIFEST,
            live=True,
            run10_spend_record=None,
            **kwargs,
        )

    def test_direct_live_ab_arms_at_one_replicate_refuse_before_any_client_call(self):
        for arms in (("A",), ("B",), ("A", "B"), ("B", "A")):
            with self.subTest(arms=arms), tempfile.TemporaryDirectory() as tmp:
                factory_calls: list = []
                ranker = _CountingClient()
                with self.assertRaises(live.Run10CeilingError):
                    self._direct(Path(tmp), arms, factory_calls=factory_calls, ranker=ranker)
                self.assertEqual(factory_calls, [])
                self.assertEqual(ranker.calls, 0)

    def test_direct_live_unreadable_arms_fail_closed_before_any_client_call(self):
        for arms in (123, None):
            with self.subTest(arms=arms), tempfile.TemporaryDirectory() as tmp:
                factory_calls: list = []
                ranker = _CountingClient()
                with self.assertRaises(TypeError):
                    self._direct(Path(tmp), arms, factory_calls=factory_calls, ranker=ranker)
                self.assertEqual(factory_calls, [])
                self.assertEqual(ranker.calls, 0)

    def test_default_path_is_not_refused_by_the_backstop(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(
            pipeline, "enforce_run10_live", side_effect=AssertionError("backstop fired")
        ):
            summary = pipeline.run_pipeline(
                _one_case_table(),
                Path(tmp) / "out",
                Path(tmp) / "sealed",
                reviewer_client_factory=make_dry_run_reviewer_factory(),
                ranker_client=MockRankerClient(),
                guard=SpendGuard(DryRunBudget(), ledger_path=Path(tmp) / "spend.jsonl"),
                runner=OracleRunner(),
            )
        self.assertEqual(tuple(summary["arms"]), tuple(pipeline.ALL_ARMS))

    def test_live_non_ab_arm_selection_is_not_refused_by_the_backstop(self):
        for arms in (("C",), ("A", "C"), ("B+",)):
            with self.subTest(arms=arms), tempfile.TemporaryDirectory() as tmp, mock.patch.object(
                pipeline, "enforce_run10_live", side_effect=AssertionError("backstop fired")
            ):
                factory_calls: list = []
                try:
                    self._direct(Path(tmp), arms, factory_calls=factory_calls, ranker=_CountingClient())
                except AssertionError as exc:
                    self.assertNotIn("backstop fired", str(exc))
                except Exception:
                    pass  # later offline failure from the counting clients is fine; no refusal


if __name__ == "__main__":
    unittest.main()
