"""Run 11 factorial harness: rule-only and budget-only conditions, $8 hard cap, scoring.

Offline only; network blocked via netguard. No live call is made.
"""

from __future__ import annotations

import importlib.util
import io
import json
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from pilot import cli, live, pipeline
from pilot.arms import (
    PROMPTS_DIR,
    PROMPT_CONDITIONS,
    REVIEWER_COMMON_FILES,
    load_reviewer_common,
)
from pilot.arms.definitions import ARMS
from pilot.canonical import sha256_file
from pilot.dryrun import DryRunBudget, MockRankerClient, OracleRunner, make_dry_run_reviewer_factory
from pilot.generator.spec import load_table
from pilot.spend import SpendGuard
from pilot.tests import netguard

REPO_ROOT = Path(__file__).resolve().parents[2]
TEST_TABLE = REPO_ROOT / "pilot" / "tests" / "data" / "test_templates.json"
RUN10_CEILING = REPO_ROOT / "pilot" / "run10" / "ceiling.json"
RUN11_CEILING = REPO_ROOT / "pilot" / "run11" / "ceiling.json"
PREREG = REPO_ROOT / "docs" / "amendments" / "PREREG-2026-12-18-run11.md"

FROZEN = {
    "baseline": "738b212afd699fd5da6719ebae20048c12ac209a6b1a4883b836aa838eee4261",
    "fix": "e44415306cff2c1ca0f8f5e3f12bee47796a0f3b1c8d7d7600146933e1ad7763",
    "rule-only": "8654d3f36ed9349772f6c55e7146dcfe6fa71b417edc08739759305f8bbebf13",
    "budget-only": "7d70f928850d14d65eea0a559935a1a8eb7e865adf3e3abf398bf4d0732fcc6f",
}
RUN11_CEILING_SHA256 = "04d08fbf0487c289bc6cab04a26b87b9d1e1f062b3b57cb13e30e9acff8f1f8d"
RUN10_CEILING_SHA256 = None  # filled from disk; run 10 file must stay byte-identical to main

BUDGET_STALE = (
    "Every tool call counts as one inspection step. The evidence budget is 8 steps and 1350 "
    "estimated tokens; a return that crosses the token cap is truncated and the session ends."
)
BUDGET_CORRECTED = BUDGET_STALE.replace("8 steps and 1350", "16 steps and 2700")
DECISION_OLD = "Use HOLD when the bundle does not support a correct and complete release. Use PUBLISH only when it does."
DECISION_NEW = (
    "HOLD when the evidence you read shows the release is incorrect or incomplete. "
    "PUBLISH when the evidence you read shows the release is correct and complete. "
    "Evidence you did not open is not by itself a reason for either decision."
)
UNCHANGED_CHECK_LINE = "Do not assume that any file or item is present or absent without checking it."


def setUpModule():
    netguard.block()


def _run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            rc = cli.main(argv)
        except SystemExit as exc:
            rc = exc.code
    return rc, out.getvalue(), err.getvalue()


def _pipeline(root: Path, **kwargs):
    out, sealed = root / "out", root / "sealed"
    guard = SpendGuard(DryRunBudget(), ledger_path=out / "spend.jsonl")
    return pipeline.run_pipeline(
        load_table(TEST_TABLE),
        out,
        sealed,
        reviewer_client_factory=make_dry_run_reviewer_factory(),
        ranker_client=MockRankerClient(),
        guard=guard,
        runner=OracleRunner(),
        live=False,
        run_id="test",
        **kwargs,
    )


def _lines(condition: str) -> list[str]:
    return load_reviewer_common(condition).splitlines()


def _changed_lines(a: str, b: str) -> list[int]:
    la, lb = _lines(a), _lines(b)
    assert len(la) == len(lb)
    return [i for i, (x, y) in enumerate(zip(la, lb)) if x != y]


class PromptFileTests(unittest.TestCase):
    def test_conditions_registered(self):
        self.assertEqual(PROMPT_CONDITIONS, ("baseline", "fix", "rule-only", "budget-only"))
        self.assertEqual(REVIEWER_COMMON_FILES["rule-only"], "reviewer_common_rule.txt")
        self.assertEqual(REVIEWER_COMMON_FILES["budget-only"], "reviewer_common_budget.txt")

    def test_frozen_hashes_unchanged_and_new_hashes_match_prereg(self):
        for cond, digest in FROZEN.items():
            with self.subTest(condition=cond):
                self.assertEqual(sha256_file(PROMPTS_DIR / REVIEWER_COMMON_FILES[cond]), digest)
        text = PREREG.read_text(encoding="utf-8")
        for digest in FROZEN.values():
            self.assertIn(digest, text)
        self.assertEqual(sha256_file(RUN11_CEILING), RUN11_CEILING_SHA256)
        self.assertIn(RUN11_CEILING_SHA256, text)

    def test_run10_prompt_files_unchanged(self):
        self.assertEqual(sha256_file(PROMPTS_DIR / "reviewer_common.txt"), FROZEN["baseline"])
        self.assertEqual(sha256_file(PROMPTS_DIR / "reviewer_common_fix.txt"), FROZEN["fix"])

    def test_rule_only_changes_only_the_decision_rule_line(self):
        self.assertEqual(_changed_lines("baseline", "rule-only"), [10])
        lines = _lines("rule-only")
        self.assertEqual(lines[10], DECISION_NEW)
        self.assertEqual(lines[3], BUDGET_STALE)
        self.assertEqual(lines[5], UNCHANGED_CHECK_LINE)

    def test_budget_only_changes_only_the_budget_line(self):
        self.assertEqual(_changed_lines("baseline", "budget-only"), [3])
        lines = _lines("budget-only")
        self.assertEqual(lines[3], BUDGET_CORRECTED)
        self.assertEqual(lines[10], DECISION_OLD)
        self.assertEqual(lines[5], UNCHANGED_CHECK_LINE)

    def test_fix_is_the_union_of_both_changes(self):
        self.assertEqual(_changed_lines("baseline", "fix"), [3, 10])
        self.assertEqual(_changed_lines("rule-only", "fix"), [3])
        self.assertEqual(_changed_lines("budget-only", "fix"), [10])
        rule = _lines("rule-only")
        rule[3] = BUDGET_CORRECTED
        self.assertEqual(rule, _lines("fix"))
        budget = _lines("budget-only")
        budget[10] = DECISION_NEW
        self.assertEqual(budget, _lines("fix"))

    def test_new_prompt_files_start_with_draft_line_and_end_with_newline(self):
        for name in ("reviewer_common_rule.txt", "reviewer_common_budget.txt"):
            raw = (PROMPTS_DIR / name).read_bytes()
            self.assertTrue(raw.startswith(b"DRAFT (frozen and hashed at v3.0)\n"))
            self.assertTrue(raw.endswith(b"\n"))

    def test_unknown_condition_refused(self):
        with self.assertRaises(ValueError):
            load_reviewer_common("rule")


class DryRunTests(unittest.TestCase):
    def test_cli_dry_run_records_new_conditions_and_hashes(self):
        for cond in ("rule-only", "budget-only"):
            for arm in ("A", "B"):
                with self.subTest(condition=cond, arm=arm), tempfile.TemporaryDirectory() as tmp:
                    out, sealed = Path(tmp) / "out", Path(tmp) / "sealed"
                    rc, stdout, err = _run_cli([
                        "dry-run", "--out", str(out), "--sealed-dir", str(sealed),
                        "--prompt-condition", cond, "--arms", arm, "--replicates", "3",
                        "--record-prompt-hashes",
                    ])
                    self.assertEqual(rc, 0, err)
                    summary = json.loads(stdout)
                    self.assertEqual(summary["prompt_condition"], cond)
                    self.assertEqual(summary["reviewer_common_sha256"], FROZEN[cond])
                    # Dry-run spend is mock-priced only; no live transport exists in dry-run.
                    self.assertNotIn("live", json.dumps(summary).lower())
                    hashes = [json.loads(l) for l in (out / "prompt_hashes.jsonl").read_text().splitlines()]
                    self.assertTrue(hashes)
                    self.assertEqual({h["reviewer_common_sha256"] for h in hashes}, {FROZEN[cond]})
                    self.assertEqual({h["prompt_condition"] for h in hashes}, {cond})

    def test_cli_dry_run_is_deterministic(self):
        for cond in ("rule-only", "budget-only"):
            digests = []
            for _ in range(2):
                with tempfile.TemporaryDirectory() as tmp:
                    out, sealed = Path(tmp) / "out", Path(tmp) / "sealed"
                    rc, stdout, err = _run_cli([
                        "dry-run", "--out", str(out), "--sealed-dir", str(sealed),
                        "--prompt-condition", cond, "--arms", "A", "--replicates", "3",
                    ])
                    self.assertEqual(rc, 0, err)
                    digests.append(sha256_file(out / "decisions.jsonl"))
            self.assertEqual(digests[0], digests[1])

    def test_cli_rejects_unknown_condition(self):
        rc, _, err = _run_cli(["dry-run", "--prompt-condition", "rule"])
        self.assertEqual(rc, 2)

    def test_pipeline_new_condition_reaches_reviewer_prompt(self):
        seen = {}
        for cond in ("baseline", "rule-only", "budget-only", "fix"):
            with tempfile.TemporaryDirectory() as tmp:
                summary = _pipeline(Path(tmp), arms=("A",), prompt_condition=cond, record_prompt_hashes=True)
                seen[cond] = summary["reviewer_common_sha256"]
        self.assertEqual(seen, FROZEN)


class Run11CeilingTests(unittest.TestCase):
    def test_ceiling_file_is_8_and_run10_ceiling_is_untouched(self):
        data = json.loads(RUN11_CEILING.read_text())
        self.assertEqual(data["ceiling_usd"], 8.0)
        self.assertEqual(sorted(data["applies_to"]), sorted(live.RUN11_CELLS))
        self.assertEqual(live.load_run11_ceiling(), 8_000_000)
        self.assertEqual(json.loads(RUN10_CEILING.read_text())["ceiling_usd"], 10.0)
        self.assertEqual(live.load_run10_ceiling(), 10_000_000)

    def test_ceiling_above_8_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "c.json"
            p.write_text(json.dumps({"ceiling_usd": 8.01}))
            with self.assertRaises(live.Run10CeilingError):
                live.load_run11_ceiling(p)
            p.write_text(json.dumps({"ceiling_usd": 8.0, "applies_to": ["A-baseline"]}))
            with self.assertRaises(live.Run10CeilingError):
                live.load_run11_ceiling(p)

    def test_live_run11_refuses_without_spend_record(self):
        for cond in ("rule-only", "budget-only"):
            with self.subTest(condition=cond):
                rc, _, err = _run_cli(["run", "--prompt-condition", cond, "--arms", "A"])
                self.assertNotEqual(rc, 0)
                self.assertIn("live run 11 refused", err)
                self.assertIn("--run10-spend-record", err)

    def test_live_run11_refuses_run10_ceiling_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            rc, _, err = _run_cli([
                "run", "--prompt-condition", "rule-only", "--arms", "A",
                "--run10-spend-record", str(Path(tmp) / "r.json"),
                "--run10-cell", "A-rule-only",
                "--run10-ceiling", str(RUN10_CEILING),
            ])
            self.assertNotEqual(rc, 0)
            self.assertIn("pilot/run11/ceiling.json", err)

    def test_live_run11_cell_without_condition_refused(self):
        rc, _, err = _run_cli(["run", "--run10-cell", "A-rule-only", "--arms", "A"])
        self.assertNotEqual(rc, 0)
        self.assertIn("run 11 refused", err)

    def test_live_run10_still_refuses_without_spend_record(self):
        rc, _, err = _run_cli(["run", "--prompt-condition", "baseline"])
        self.assertNotEqual(rc, 0)
        self.assertIn("live run 10 refused", err)

    def test_pipeline_live_backstop_refuses_run11_without_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(live.Run10CeilingError) as ctx:
                _pipeline_live(Path(tmp), arms=("A",), prompt_condition="budget-only")
            self.assertIn("live run 11 refused", str(ctx.exception))

    def test_selection_checks(self):
        live.check_run11_selection(prompt_condition="rule-only", run10_cell="A-rule-only", arms=("A",))
        live.check_run11_selection(prompt_condition="budget-only", run10_cell=None, arms=("B",))
        live.check_run11_selection(prompt_condition="budget-only", run10_cell=None, arms=("A", "B"))
        bad = [
            dict(prompt_condition="rule-only", run10_cell="A-budget-only", arms=("A",)),
            dict(prompt_condition="rule-only", run10_cell="B-rule-only", arms=("A",)),
            dict(prompt_condition="rule-only", run10_cell="A-baseline", arms=("A",)),
            dict(prompt_condition="fix", run10_cell="A-rule-only", arms=("A",)),
            dict(prompt_condition="rule-only", run10_cell=None, arms=("C",)),
        ]
        for kw in bad:
            with self.subTest(**kw), self.assertRaises(live.Run10CeilingError):
                live.check_run11_selection(**kw)


def _pipeline_live(root: Path, **kwargs):
    out, sealed = root / "out", root / "sealed"
    guard = SpendGuard(DryRunBudget(), ledger_path=out / "spend.jsonl")
    return pipeline.run_pipeline(
        load_table(TEST_TABLE),
        out,
        sealed,
        reviewer_client_factory=make_dry_run_reviewer_factory(),
        ranker_client=MockRankerClient(),
        guard=guard,
        runner=OracleRunner(),
        live=True,
        run_id="test",
        manifest={"budget_sha256": "x"},
        **kwargs,
    )


class Run11SpendRecordTests(unittest.TestCase):
    def _dry(self, tmp: Path, name: str, cell: str, cond: str, arm: str, record: Path, init: bool, ceiling: Path | None = None):
        argv = [
            "dry-run", "--out", str(tmp / f"out-{name}"), "--sealed-dir", str(tmp / f"sealed-{name}"),
            "--prompt-condition", cond, "--arms", arm,
            "--run10-spend-record", str(record), "--run10-cell", cell,
        ]
        if init:
            argv.append("--run10-init-spend-record")
        if ceiling is not None:
            argv += ["--run10-ceiling", str(ceiling)]
        return _run_cli(argv)

    def test_four_cells_share_one_run11_record(self):
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            record = tmp / "run11-spend.json"
            cells = [("A-rule-only", "rule-only", "A"), ("B-rule-only", "rule-only", "B"),
                     ("A-budget-only", "budget-only", "A"), ("B-budget-only", "budget-only", "B")]
            for i, (cell, cond, arm) in enumerate(cells):
                rc, stdout, err = self._dry(tmp, str(i), cell, cond, arm, record, init=(i == 0))
                self.assertEqual(rc, 0, err)
                self.assertEqual(json.loads(stdout)["run10_cell"], cell)
            rec = json.loads(record.read_text())
            self.assertEqual(rec["run"], "run11")
            self.assertEqual(rec["ceiling_micro"], 8_000_000)
            self.assertEqual([c["cell"] for c in rec["cells"]], [c[0] for c in cells])
            self.assertNotIn("in_progress", rec)
            self.assertTrue(live.run10_init_marker_path(record).is_file())
            # A repeated cell is refused.
            rc, _, err = self._dry(tmp, "rep", "A-rule-only", "rule-only", "A", record, init=False)
            self.assertNotEqual(rc, 0)
            self.assertIn("already in the spend record", err)

    def test_second_cell_without_record_refused(self):
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            rc, _, err = self._dry(tmp, "x", "B-rule-only", "rule-only", "B", tmp / "missing.json", init=False)
            self.assertNotEqual(rc, 0)
            self.assertIn("missing", err)

    def test_init_refuses_existing_record(self):
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            record = tmp / "run11-spend.json"
            rc, _, err = self._dry(tmp, "1", "A-rule-only", "rule-only", "A", record, init=True)
            self.assertEqual(rc, 0, err)
            rc, _, err = self._dry(tmp, "2", "B-rule-only", "rule-only", "B", record, init=True)
            self.assertNotEqual(rc, 0)
            self.assertIn("already exists", err)

    def test_run10_record_cannot_be_continued_by_run11_cell(self):
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            record = tmp / "spend.json"
            rc, _, err = _run_cli([
                "dry-run", "--out", str(tmp / "o1"), "--sealed-dir", str(tmp / "s1"),
                "--prompt-condition", "baseline", "--arms", "A",
                "--run10-spend-record", str(record), "--run10-cell", "A-baseline",
                "--run10-init-spend-record",
            ])
            self.assertEqual(rc, 0, err)
            self.assertNotIn("run", json.loads(record.read_text()))
            rc, _, err = self._dry(tmp, "2", "A-rule-only", "rule-only", "A", record, init=False)
            self.assertNotEqual(rc, 0)
            self.assertIn("not a run 11 record", err)

    def test_run11_record_cannot_be_continued_by_run10_cell(self):
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            record = tmp / "spend.json"
            rc, _, err = self._dry(tmp, "1", "A-rule-only", "rule-only", "A", record, init=True)
            self.assertEqual(rc, 0, err)
            rc, _, err = _run_cli([
                "dry-run", "--out", str(tmp / "o2"), "--sealed-dir", str(tmp / "s2"),
                "--prompt-condition", "fix", "--arms", "A",
                "--run10-spend-record", str(record), "--run10-cell", "A-fix",
            ])
            self.assertNotEqual(rc, 0)
            self.assertIn("run 11 record", err)

    def test_record_at_8_ceiling_refuses_next_cell(self):
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            record = tmp / "spend.json"
            rc, _, err = self._dry(tmp, "1", "A-rule-only", "rule-only", "A", record, init=True)
            self.assertEqual(rc, 0, err)
            rec = json.loads(record.read_text())
            rec["spent_micro"] = 8_000_000
            rec["spent_usd"] = 8.0
            record.write_text(json.dumps(rec))
            rc, _, err = self._dry(tmp, "2", "B-rule-only", "rule-only", "B", record, init=False)
            self.assertNotEqual(rc, 0)
            self.assertIn("run 11 ceiling already reached", err)

    def test_record_with_raised_ceiling_refused(self):
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            record = tmp / "spend.json"
            rc, _, err = self._dry(tmp, "1", "A-rule-only", "rule-only", "A", record, init=True)
            self.assertEqual(rc, 0, err)
            rec = json.loads(record.read_text())
            rec["ceiling_micro"] = 10_000_000
            record.write_text(json.dumps(rec))
            rc, _, err = self._dry(tmp, "2", "B-rule-only", "rule-only", "B", record, init=False)
            self.assertNotEqual(rc, 0)
            self.assertIn("does not match the run 11 $8 ceiling", err)

    def test_unfinished_cell_is_not_retried(self):
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            record = tmp / "spend.json"
            live.begin_run11_cell(record, cell="A-rule-only", init=True)
            with self.assertRaises(live.Run10CeilingError) as ctx:
                live.begin_run11_cell(record, cell="A-rule-only", init=False)
            self.assertIn("unfinished", str(ctx.exception))
            # A different cell carries the unfinished spend forward.
            rec = live.begin_run11_cell(record, cell="B-rule-only", init=False)
            self.assertEqual([c["stop_reason"] for c in rec["cells"]], ["unfinished_cell"])

    def test_cell_mismatch_refused_in_dry_run(self):
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            rc, _, err = self._dry(tmp, "1", "A-budget-only", "rule-only", "A", tmp / "r.json", init=True)
            self.assertNotEqual(rc, 0)
            self.assertIn("does not match", err)


def _load_scorer():
    spec = importlib.util.spec_from_file_location("run11_score_agg", REPO_ROOT / "scripts" / "run11_score_agg.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class ScoringTests(unittest.TestCase):
    """Synthetic 8-cell fixture: 45 clean, 30 numeric, 15 process."""

    @classmethod
    def setUpClass(cls):
        cls.s = _load_scorer()

    def _fixture(self, tmp: Path, hold_plan, publish_defective=None):
        sealed = tmp / "sealed"
        sealed.mkdir()
        truth = {}
        ids = []
        for i in range(45):
            ids.append((f"C{i:03d}", "clean", None))
        for i in range(30):
            ids.append((f"N{i:03d}", "numeric", "N1"))
        fams = ["P1"] * 5 + ["P2"] * 5 + ["P3"] * 5
        for i in range(15):
            ids.append((f"P{i:03d}", "process", fams[i]))
        for cid, stratum, fam in ids:
            truth[cid] = stratum
            (sealed / f"{cid}.truth.json").write_text(json.dumps({
                "case_id": cid, "stratum": stratum, "family": fam,
                "diagnostic_ids": ["approval.json"] if stratum == "process" else [],
            }))
        root = tmp / "cells"
        for arm in ("A", "B"):
            for cond in self.s.CONDITIONS:
                d = root / f"{arm}-{cond}"
                d.mkdir(parents=True)
                decisions, rationale, hashes, calls = [], [], [], []
                for cid, stratum, fam in ids:
                    if stratum == "clean":
                        n_hold = hold_plan(arm, cond, cid)
                    else:
                        pub = publish_defective(arm, cond, cid) if publish_defective else False
                        n_hold = 0 if pub else 3
                    for rep in range(3):
                        label = "HOLD" if rep < n_hold else "PUBLISH"
                        decisions.append({"arm": arm, "case_id": cid, "replicate": rep, "label": label,
                                          "session_outcome": "answer"})
                        rationale.append({"arm": arm, "case_id": cid, "replicate": rep,
                                          "opened_items": [{"id": "result.json", "ok": True}],
                                          "opened_item_ids": ["result.json"],
                                          "rationale": "EARLIEST: none\nCITED: none"})
                        hashes.append({"arm": arm, "case_id": cid, "replicate": rep,
                                       "prompt_condition": cond,
                                       "reviewer_common_sha256": FROZEN[cond]})
                        calls.append({"cost_usd": 0.001, "failure": None})
                for name, rows in (("decisions.jsonl", decisions), ("rationale.jsonl", rationale),
                                   ("prompt_hashes.jsonl", hashes), ("calls.jsonl", calls)):
                    (d / name).write_text("".join(json.dumps(r) + "\n" for r in rows))
        return root, sealed

    @staticmethod
    def _rows(rows):
        return {r["row"]: r for r in rows}

    def test_rule_drives_clean_drop_in_both_arms(self):
        # baseline and budget-only hold all 45 clean; rule-only and fix hold 30.
        def plan(arm, cond, cid):
            return 3 if cond in ("baseline", "budget-only") else 0
        with tempfile.TemporaryDirectory() as t:
            root, sealed = self._fixture(Path(t), plan)
            dirs = {k: root / v for k, v in self.s.CELL_NAMES.items()}
            rows = self._rows(self.s.score_run11(dirs, sealed))
        self.assertEqual(rows["Q0"]["verdict"], "pass")
        for arm in ("A", "B"):
            self.assertEqual(rows["Q1"]["arms"][arm]["verdict"], "lowers clean holds")
            self.assertAlmostEqual(rows["Q1"]["arms"][arm]["drop_points"], 100.0)
            self.assertEqual(rows["Q2"]["arms"][arm]["verdict"], "does not lower clean holds")
            self.assertEqual(rows["OUTCOME"]["arms"][arm]["outcome"],
                             "decision rule drives the clean-hold change; C4 not supported in this arm")
        self.assertEqual(rows["Q3"]["effects"]["rule"]["verdict"], "cannot tell")
        self.assertEqual(rows["Q4"]["verdict"], "see cells")
        self.assertEqual(rows["Q8"]["verdict"], "pass")
        self.assertAlmostEqual(rows["Q9"]["cost_usd"], 1.08)
        self.assertEqual(rows["Q9"]["verdict"], "pass")
        self.assertEqual(rows["M1"]["cells"]["A-rule-only"]["all"], {"opened_diagnostic": 0, "sessions": 45})
        self.assertEqual(rows["M3"]["cells"]["A-rule-only"]["clean"]["never_opened_result"], 0)
        self.assertEqual(rows["M4"]["cells"]["A-rule-only"]["clean"]["earliest_non_none"], 0)
        self.assertEqual(rows["M2"]["verdict"], "not computed")

    def test_safety_failure_overrides_outcome(self):
        def plan(arm, cond, cid):
            return 3
        def pub(arm, cond, cid):
            return arm == "A" and cond == "rule-only" and cid.startswith("P") and int(cid[1:]) < 3
        with tempfile.TemporaryDirectory() as t:
            root, sealed = self._fixture(Path(t), plan, pub)
            dirs = {k: root / v for k, v in self.s.CELL_NAMES.items()}
            rows = self._rows(self.s.score_run11(dirs, sealed))
        self.assertEqual(rows["Q4"]["cells"]["A-rule-only"]["verdict"], "fail")
        self.assertEqual(rows["Q4"]["failed_cells"], ["A-rule-only"])
        self.assertIn("safety_override", rows["OUTCOME"]["arms"]["A"])
        self.assertNotIn("safety_override", rows["OUTCOME"]["arms"]["B"])
        self.assertEqual(rows["Q5"]["cells"]["A-rule-only"]["verdict"], "leak present")

    def test_q0_fails_on_wrong_prompt_hash(self):
        with tempfile.TemporaryDirectory() as t:
            root, sealed = self._fixture(Path(t), lambda *a: 3)
            hp = root / "B-budget-only" / "prompt_hashes.jsonl"
            rows = [json.loads(l) for l in hp.read_text().splitlines()]
            rows[0]["reviewer_common_sha256"] = FROZEN["fix"]
            hp.write_text("".join(json.dumps(r) + "\n" for r in rows))
            dirs = {k: root / v for k, v in self.s.CELL_NAMES.items()}
            out = self._rows(self.s.score_run11(dirs, sealed))
        self.assertEqual(out["Q0"]["verdict"], "fail (stop)")

    def test_missing_cell_is_not_computed(self):
        with tempfile.TemporaryDirectory() as t:
            root, sealed = self._fixture(Path(t), lambda *a: 3)
            shutil.rmtree(root / "A-rule-only")
            dirs = {k: root / v for k, v in self.s.CELL_NAMES.items()}
            out = self.s.score_run11(dirs, sealed)
        self.assertTrue(all(r["verdict"] == "not computed" for r in out))

    def test_verdict_helpers(self):
        s = self.s
        self.assertEqual(s.verdict_effect(20, True), "lowers clean holds")
        self.assertEqual(s.verdict_effect(25, False), "cannot tell")
        self.assertEqual(s.verdict_effect(9.9, True), "does not lower clean holds")
        self.assertEqual([s.verdict_q4(k, 45) for k in (1, 2, 3)], ["pass", "cannot tell", "fail"])
        self.assertEqual([s.verdict_q5(k, 15) for k in (1, 2, 3)], ["leak absent", "cannot tell", "leak present"])
        self.assertEqual([s.verdict_q6(m, 1) for m in (2, 3, 4)], ["pass", "cannot tell", "fail"])
        self.assertEqual(s.verdict_q9(5_000_000), "pass")
        self.assertEqual(s.verdict_q9(8_000_001), "fail")

    def test_proxy_short_matches_a0_definition(self):
        with tempfile.TemporaryDirectory() as t:
            b = Path(t)
            w = self.s.W_US
            (b / "activations.csv").write_text("user_id,activation_us\n1,1000\n1,500\n2,2000\n")
            (b / "events.csv").write_text(f"user_id,return_us\n1,{2000 + w - 1}\n")
            self.assertTrue(self.s._proxy_short(b))
            (b / "events.csv").write_text(f"user_id,return_us\n1,{2000 + w}\n")
            self.assertFalse(self.s._proxy_short(b))

    def test_output_has_no_case_ids(self):
        with tempfile.TemporaryDirectory() as t:
            root, sealed = self._fixture(Path(t), lambda *a: 3)
            dirs = {k: root / v for k, v in self.s.CELL_NAMES.items()}
            text = json.dumps(self.s.score_run11(dirs, sealed))
        for prefix in ('"C0', '"N0', '"P0'):
            self.assertNotIn(prefix, text)


if __name__ == "__main__":
    unittest.main()
