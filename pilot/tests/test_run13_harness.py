"""Unit tests for the Run 13 aligned harness: PASS/FAIL receipts, bundle catalog parity,
SplitBudget isolation, System 1 cutoff sync, prompt neutrality, spend cap, and $0 dry run.
"""

from __future__ import annotations

import json
import os
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pilot.calllog import CallLog
from pilot.dryrun import DryRunBudget, MockRankerClient, OracleRunner
from pilot.generator.build import generate
from pilot.generator.spec import load_table
from pilot.models.base import LiveCallRefused, Response, ToolCall, Usage, new_session
from pilot.models.mock import MockClient
from pilot.run13 import (
    CORE_STEP_CAP,
    CORE_TOKEN_CAP,
    OPTIONAL_STEP_CAP,
    OPTIONAL_TOKEN_CAP,
    RUN13_ARMS,
    RUN13_DRAFT_LINE,
    TOTAL_STEP_CAP,
)
from pilot.run13.arms import (
    ARM_PROMPT_FILES_R13,
    COMMON_PROMPT_FILE_R13,
    FINAL_ANSWER_PROMPT_R13,
    PROMPTS_DIR_R13,
    TOOL_USAGE_LINE_R13,
    RunContextR13,
    build_system_prompt_r13,
    d_trigger_reason,
    first_user_message_r13,
    load_prompt_r13,
    run_arm_r13,
    run_session_r13,
)
from pilot.run13.budget import SplitBudget, SplitBudgetExceeded, classify_tool_pool
from pilot.run13.checks import (
    all_receipts_pass,
    format_check_receipts,
    has_fail_receipt,
    run_check_receipts,
    run_guard_receipts,
    run_lean_diff_receipts,
)
from pilot.run13.runner import (
    CeilingError,
    Run13SpendTracker,
    SpendCapExceeded,
    load_ceiling_r13,
    run_pipeline_r13,
)
from pilot.run13.tools import BUNDLE_FILE_CATALOG, TOOL_SPECS_R13, format_bundle_catalog
from pilot.spend import SpendGuard
from pilot.tests import netguard
from pilot.tests.test_prompts_clean import deny_hits
from pilot.tools.open_item import FILE_NAMES

REPO_ROOT = Path(__file__).resolve().parents[2]
TEST_TABLE_PATH = REPO_ROOT / "pilot" / "tests" / "data" / "test_templates.json"


def setUpModule():
    netguard.block()


def _resp(text: str, tool_calls: tuple[ToolCall, ...] = ()) -> Response:
    return Response(
        text=text,
        tool_calls=tool_calls,
        returned_model="deepseek-flash",
        usage=Usage(cache_hit_input=0, cache_miss_input=100, output=20),
        latency_ms=1,
        status=200,
        attempts=1,
        raw_sha256="0" * 64,
        usage_estimated=False,
    )


def _generate_one(tmp: Path, *, stratum: str, family: str | None = None) -> Path:
    table = load_table(TEST_TABLE_PATH)
    for tpl in table["templates"]:
        if tpl["stratum"] == stratum and (family is None or tpl["family"] == family):
            return generate(tpl, tmp).bundle_dir
    raise AssertionError(f"no template with stratum={stratum!r}, family={family!r}")


class TestRun13PromptsAndCatalogNeutrality(unittest.TestCase):
    def test_all_run13_prompts_are_neutral_and_versioned(self) -> None:
        all_files = [COMMON_PROMPT_FILE_R13, *ARM_PROMPT_FILES_R13.values()]
        for fname in all_files:
            with self.subTest(prompt=fname):
                text, digest = load_prompt_r13(fname)
                self.assertEqual(len(digest), 64)
                self.assertTrue(text.startswith(RUN13_DRAFT_LINE + "\n"))
                self.assertEqual(deny_hits(fname), [])
                self.assertEqual(deny_hits(text), [])

    def test_tool_specs_and_harness_texts_are_neutral(self) -> None:
        for spec in TOOL_SPECS_R13:
            self.assertEqual(deny_hits(spec.name), [])
            self.assertEqual(deny_hits(spec.description), [])
        self.assertEqual(deny_hits(format_bundle_catalog()), [])
        self.assertEqual(deny_hits(TOOL_USAGE_LINE_R13), [])
        self.assertEqual(deny_hits(FINAL_ANSWER_PROMPT_R13), [])

    def test_bundle_file_catalog_covers_every_openable_file(self) -> None:
        self.assertEqual(set(BUNDLE_FILE_CATALOG), set(FILE_NAMES))
        catalog_text = format_bundle_catalog()
        for name in FILE_NAMES:
            self.assertIn(name, catalog_text)

    def test_frozen_prompts_dir_untouched(self) -> None:
        frozen_dir = REPO_ROOT / "pilot" / "arms" / "prompts"
        self.assertEqual(len(list(frozen_dir.glob("*.txt"))), 17)


class TestRun13PassAndFailReceipts(unittest.TestCase):
    def test_clean_bundle_emits_explicit_pass_receipts_and_neutral_text(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            bdir = _generate_one(Path(td), stratum="clean")
            runner = OracleRunner()

            base_receipts = run_check_receipts(bdir)
            self.assertEqual([r.source for r in base_receipts], ["coverage", "receipt", "identity"])
            self.assertTrue(all_receipts_pass(base_receipts))
            self.assertFalse(has_fail_receipt(base_receipts))

            diff_receipts, forced, _raw = run_lean_diff_receipts(bdir, runner)
            self.assertEqual(len(diff_receipts), 1)
            self.assertEqual(diff_receipts[0].status, "PASS")
            self.assertEqual(forced, [])

            guard_receipts = run_guard_receipts(bdir, runner, Path(td) / "work")
            self.assertEqual(len(guard_receipts), 1)
            self.assertEqual(guard_receipts[0].status, "PASS")

            formatted = format_check_receipts(
                (*base_receipts, *diff_receipts, *guard_receipts), arm_runs_checks=True
            )
            self.assertIn("[PASS] coverage:", formatted)
            self.assertIn("[PASS] receipt:", formatted)
            self.assertIn("[PASS] identity:", formatted)
            self.assertIn("[PASS] lean_diff:", formatted)
            self.assertIn("[PASS] guard_trace:", formatted)
            self.assertEqual(deny_hits(formatted), [])

    def test_process_defect_emits_fail_receipt_and_preserves_other_passes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            bdir = _generate_one(Path(td), stratum="process", family="P1")
            receipts = run_check_receipts(bdir)
            by_src = {r.source: r.status for r in receipts}
            self.assertEqual(by_src["coverage"], "FAIL")
            self.assertEqual(by_src["receipt"], "PASS")
            self.assertEqual(by_src["identity"], "PASS")
            self.assertTrue(has_fail_receipt(receipts))
            self.assertFalse(all_receipts_pass(receipts))

    def test_numeric_defect_emits_lean_diff_fail_and_forced_hold(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            bdir = _generate_one(Path(td), stratum="numeric", family="N1")
            diff_receipts, forced, _raw = run_lean_diff_receipts(bdir, OracleRunner())
            self.assertTrue(any(r.status == "FAIL" for r in diff_receipts))
            self.assertTrue(len(forced) >= 1)

    def test_arm_a_first_user_message_has_catalog_and_explicit_no_prechecks_line(self) -> None:
        msg = first_user_message_r13("contract", (), [], arm_runs_checks=False)
        self.assertIn("this arm runs no pre-run checks", msg)
        self.assertIn("approval.json", msg)
        self.assertIn("coverage_manifest.json", msg)
        self.assertIn("release_history.json", msg)
        self.assertIn("receipt.json", msg)
        self.assertEqual(deny_hits(msg), [])


class TestRun13SplitBudgetIsolation(unittest.TestCase):
    def test_pool_classification(self) -> None:
        self.assertEqual(classify_tool_pool("open_item", "E-001"), "optional")
        self.assertEqual(classify_tool_pool("open_item", "E-123"), "optional")
        self.assertEqual(classify_tool_pool("open_item", "result.json"), "core")
        self.assertEqual(classify_tool_pool("open_item", "approval.json"), "core")
        self.assertEqual(classify_tool_pool("run_query", None), "core")

    def test_core_tokens_never_consume_optional_budget(self) -> None:
        b = SplitBudget()
        b.record_step("core")
        _txt, exhausted = b.record_text("core", "x" * 16000)  # 4000 tokens
        self.assertFalse(exhausted)
        self.assertEqual(b.core_tokens, 4000)
        self.assertEqual(b.optional_tokens, 0)
        self.assertFalse(b.optional_binding)
        self.assertEqual(b.remaining_tokens("optional"), OPTIONAL_TOKEN_CAP)

    def test_optional_exhaustion_still_allows_core_verification(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            bdir = _generate_one(tmp, stratum="clean")
            guard = SpendGuard(DryRunBudget(), ledger_path=tmp / "spend.jsonl")
            call_log = CallLog(tmp / "calls.jsonl", run_id="test", guard=guard)
            sys_text, *_ = build_system_prompt_r13("B", "nonce-1")

            # Tiny optional cap (50 tokens) binds on E-001, then turn 1 opens core result.json
            # and runs SQL — both must succeed without consuming optional tokens.
            budget = SplitBudget(optional_token_cap=50, core_token_cap=CORE_TOKEN_CAP)
            client = MockClient(
                [
                    _resp("", (ToolCall("t1", "open_item", '{"item_id":"E-001"}'),)),
                    _resp(
                        "",
                        (
                            ToolCall("t2", "open_item", '{"item_id":"result.json"}'),
                            ToolCall("t3", "run_query", '{"sql":"SELECT COUNT(*) AS n FROM users"}'),
                        ),
                    ),
                    _resp("DECISION: PUBLISH\nEARLIEST: none\nCITED: result.json"),
                ]
            )
            res = run_session_r13(
                new_session("reviewer", "C1", "B", 0, random.Random(1)),
                client,
                contract="contract",
                system_text=sys_text,
                call_log=call_log,
                receipts=run_check_receipts(bdir),
                arm_runs_checks=True,
                queue=(),
                bundle=bdir,
                budget=budget,
            )
            self.assertEqual(res.label, "PUBLISH")
            self.assertTrue(res.optional_binding)
            self.assertFalse(res.core_binding)
            self.assertEqual(res.evidence_tokens, 50)
            self.assertIn("result.json", res.opened_core_ids)
            self.assertEqual(res.sql_queries_run, 1)

    def test_all_skipped_turn_terminates_immediately_without_looping(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            bdir = _generate_one(tmp, stratum="clean")
            guard = SpendGuard(DryRunBudget(), ledger_path=tmp / "spend.jsonl")
            call_log = CallLog(tmp / "calls.jsonl", run_id="test", guard=guard)
            sys_text, *_ = build_system_prompt_r13("B", "nonce-2")
            budget = SplitBudget(optional_token_cap=10)
            client = MockClient(
                [
                    _resp("", (ToolCall("t1", "open_item", '{"item_id":"E-001"}'),)),
                    # Optional pool is now exhausted; asking only for another E-nnn triggers final turn.
                    _resp("", (ToolCall("t2", "open_item", '{"item_id":"E-002"}'),)),
                    _resp("DECISION: PUBLISH\nEARLIEST: none\nCITED: none"),
                ]
            )
            res = run_session_r13(
                new_session("reviewer", "C1", "B", 0, random.Random(2)),
                client,
                contract="contract",
                system_text=sys_text,
                call_log=call_log,
                receipts=(),
                arm_runs_checks=True,
                queue=(),
                bundle=bdir,
                budget=budget,
            )
            self.assertEqual(res.outcome, "answer_at_cap")
            self.assertEqual(res.label, "PUBLISH")

    def test_exhausted_pool_raises_on_direct_record_step(self) -> None:
        b = SplitBudget(optional_step_cap=1)
        b.record_step("optional")
        with self.assertRaises(SplitBudgetExceeded):
            b.record_step("optional")


class TestRun13ArmDTriggerAndSpendGuards(unittest.TestCase):
    def test_arm_d_contradiction_modes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            clean_bdir = _generate_one(tmp / "clean", stratum="clean")
            proc_bdir = _generate_one(tmp / "proc", stratum="process", family="P1")
            pass_receipts = run_check_receipts(clean_bdir)
            fail_receipts = run_check_receipts(proc_bdir)

            # Construct minimal LoopResultR13 via session run or direct checks.
            from pilot.run13.arms import LoopResultR13

            pub_res = LoopResultR13("PUBLISH", None, (), 1, 1, 0, 0, 10, 10, False, False, False, "")
            hold_res = LoopResultR13("HOLD", "result.json", ("result.json",), 1, 1, 0, 0, 10, 10, False, False, False, "")

            self.assertEqual(
                d_trigger_reason(pub_res, fail_receipts, mode="contradiction_v2"),
                "publish_contradicts_fail_receipt",
            )
            self.assertEqual(
                d_trigger_reason(hold_res, pass_receipts, mode="contradiction_v2"),
                "hold_contradicts_pass_receipts",
            )
            self.assertIsNone(d_trigger_reason(pub_res, pass_receipts, mode="contradiction_v2"))
            self.assertIsNone(d_trigger_reason(hold_res, pass_receipts, mode="legacy_publish_only"))

    def test_ceiling_loader_refuses_above_50_usd(self) -> None:
        data = load_ceiling_r13()
        self.assertEqual(data["run"], "run13")
        self.assertLessEqual(data["ceiling_usd"], 50.0)
        with tempfile.TemporaryDirectory() as td:
            bad = Path(td) / "bad.json"
            bad.write_text(json.dumps({"run": "run13", "ceiling_usd": 50.01}), encoding="utf-8")
            with self.assertRaises(CeilingError):
                load_ceiling_r13(bad)

    def test_spend_tracker_enforces_hard_cap(self) -> None:
        tracker = Run13SpendTracker(ceiling_usd=0.10, max_session_reserve_usd=0.05)
        tracker.check_before_session()
        tracker.charge_micro(60_000)  # $0.06
        with self.assertRaises(SpendCapExceeded):
            tracker.check_before_session()  # 0.06 + 0.05 > 0.10

    def test_live_mode_refused_without_env_flag(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            table = load_table(TEST_TABLE_PATH)
            with mock.patch.dict(os.environ, {}, clear=True):
                with self.assertRaises(LiveCallRefused):
                    run_pipeline_r13(
                        table,
                        tmp / "out",
                        tmp / "sealed",
                        arms=("A",),
                        dry_run=False,
                    )


class TestRun13DeterministicDryRun(unittest.TestCase):
    def test_full_7_arm_dry_run_is_deterministic_and_zero_leak(self) -> None:
        table = load_table(TEST_TABLE_PATH)
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            s1 = run_pipeline_r13(
                table,
                tmp / "out1",
                tmp / "sealed1",
                arms=RUN13_ARMS,
                replicates=1,
                design="P",
                dry_run=True,
                seed=7,
            )
            s2 = run_pipeline_r13(
                table,
                tmp / "out2",
                tmp / "sealed2",
                arms=RUN13_ARMS,
                replicates=1,
                design="P",
                dry_run=True,
                seed=7,
            )
            self.assertEqual(s1["decisions_sha256"], s2["decisions_sha256"])
            self.assertEqual(
                (tmp / "out1" / "decisions.jsonl").read_bytes(),
                (tmp / "out2" / "decisions.jsonl").read_bytes(),
            )
            self.assertEqual(
                (tmp / "out1" / "run13_agg.json").read_bytes(),
                (tmp / "out2" / "run13_agg.json").read_bytes(),
            )
            # Zero sealed truth files inside out_dir.
            self.assertEqual(list((tmp / "out1").rglob("*.truth.json")), [])
            # System 1 synced to 1,350 tokens (matching generator AGENT_BUDGET_TOKENS for H4 ~3x ratio).
            self.assertEqual(OPTIONAL_TOKEN_CAP, 1350)
            self.assertEqual(s1["system1_budget_tokens"], 1350)
            # Zero case IDs or template IDs leaked into aggregate JSON.
            agg_text = (tmp / "out1" / "run13_agg.json").read_text(encoding="utf-8")
            for tpl in table["templates"]:
                self.assertNotIn(tpl["template_id"], agg_text)
            for p in (tmp / "sealed1").glob("*.truth.json"):
                cid = p.name.removesuffix(".truth.json")
                self.assertNotIn(cid, agg_text)
            # All H1-H8 keys present in aggregate.
            agg = s1["aggregate"]
            for hyp in ("H1", "H2", "H3", "H4", "H5", "H6", "H7", "H8"):
                self.assertIn(hyp, agg["hypotheses"])
            # Arm A opened process diagnostic files (> 0 rate, unlike legacy 0/45 gap).
            self.assertGreater(agg["arms"]["A"]["m1_process_diagnostic_opened_rate"], 0.0)
            # Clean bundles had 0 false holds across all 7 arms in dry run.
            for arm in RUN13_ARMS:
                self.assertEqual(agg["arms"][arm]["clean_false_holds_with_escalate"], 0)


class TestRun13DesignQBuilderAndLiveLauncher(unittest.TestCase):
    def test_design_q_builder_passes_g4_and_refuses_inside_repo(self) -> None:
        from pilot.g4 import check as check_g4
        from scripts.run13_design_q_set import (
            WriteRefused,
            build_design_q_table,
            refuse_inside_repo,
        )

        t1 = build_design_q_table(
            424242,
            author="test-blinded",
            saw_arm_prompts=False,
            saw_predictions=False,
        )
        t2 = build_design_q_table(
            424242,
            author="test-blinded",
            saw_arm_prompts=False,
            saw_predictions=False,
        )
        self.assertEqual(t1, t2)
        self.assertEqual(len(t1["templates"]), 47)
        self.assertEqual(sum(1 for t in t1["templates"] if t["stratum"] == "clean"), 29)
        self.assertEqual(sum(1 for t in t1["templates"] if t["stratum"] == "numeric"), 9)
        self.assertEqual(sum(1 for t in t1["templates"] if t["stratum"] == "process"), 9)

        # Verify all 3 N2 and N3 variants are rotated.
        n2_vars = {t["fault_variant"] for t in t1["templates"] if t["family"] == "N2"}
        n3_vars = {t["fault_variant"] for t in t1["templates"] if t["family"] == "N3"}
        self.assertEqual(n2_vars, {"count_star", "fanout_join", "two_rows_rule"})
        self.assertEqual(n3_vars, {"lt_at_a_plus_w", "ge_at_a", "date_truncation"})

        rep = check_g4(t1)
        self.assertTrue(rep.pairwise_ok)
        self.assertGreaterEqual(rep.min_distance, 2)
        self.assertGreaterEqual(rep.near_miss_count, 15)
        self.assertTrue(rep.near_miss_ok)
        self.assertTrue(rep.authorship_ok)

        # Authorship failure is recorded honestly and fails enforce_g4.
        t_unblind = build_design_q_table(
            424242,
            author="test-unblinded",
            saw_arm_prompts=True,
            saw_predictions=False,
        )
        self.assertFalse(check_g4(t_unblind).authorship_ok)
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError):
                run_pipeline_r13(
                    t_unblind,
                    Path(td) / "out",
                    Path(td) / "sealed",
                    arms=("A",),
                    dry_run=True,
                    enforce_g4=True,
                )

        # Refuses writes inside repo root.
        with self.assertRaises(WriteRefused):
            refuse_inside_repo(REPO_ROOT / "pilot" / "run13" / "should_not_exist.json")

    def test_live_mode_requires_lean_binaries_and_script_refuses_ci(self) -> None:
        import subprocess
        from pilot.run13.runner import main as runner_main

        table = load_table(TEST_TABLE_PATH)
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            # Live mode with injected clients but missing retention/guard binaries must fail closed.
            with self.assertRaises(ValueError):
                run_pipeline_r13(
                    table,
                    tmp / "out",
                    tmp / "sealed",
                    arms=("A",),
                    dry_run=False,
                    enforce_g4=False,
                    reviewer_factory=lambda _a: MockClient([]),
                    ranker_client=MockRankerClient(),
                )
            # Wrong --table-sha256 fails closed immediately.
            with self.assertRaises(SystemExit):
                runner_main(
                    [
                        "--dry-run",
                        "--table",
                        str(TEST_TABLE_PATH),
                        "--table-sha256",
                        "0" * 64,
                        "--out-dir",
                        str(tmp / "o2"),
                        "--sealed-dir",
                        str(tmp / "s2"),
                    ]
                )

        # Live local launcher refuses CI and holds no GitHub secret references.
        script = REPO_ROOT / "scripts" / "run13-live-local.sh"
        self.assertTrue(script.is_file())
        proc = subprocess.run(
            ["bash", str(script), "0" * 40, str(TEST_TABLE_PATH), "0" * 64],
            cwd=str(REPO_ROOT),
            env={"PATH": os.environ.get("PATH", ""), "CI": "true"},
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("never in CI", proc.stderr)


if __name__ == "__main__":
    unittest.main()

