"""Unit tests for MPE Run 12 harness, checks, spend/wall-clock caps, and §6.2 scorer."""

from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from pilot.canonical import sha256_bytes
from pilot.run12 import SPEND_CAP_USD
from pilot.run12.checks import run_all_checks_r12, run_check_r12
from pilot.run12.g4 import check_clean_set_r12
from pilot.run12.runner import (
    ACCURATE_BUDGET_LINE,
    CeilingError,
    Run12SpendTracker,
    SpendCapExceeded,
    build_system_prompt_r12,
    load_arm_prompt_r12,
    load_ceiling_r12,
    run_all_cells_r12,
)
from pilot.run12.tools import open_item_r12, run_query_r12
from pilot.sqlrun import SqlRunError
from pilot.tools.open_item import ItemError
from scripts.run12_score_agg import (
    majority_label,
    score_run12,
    verdict_arm_b_primary,
    verdict_q4,
)

W14_US = 1_209_600_000_000
BASE_US = 1_767_225_600_000_000


def _make_synthetic_bundle(root: Path, *, process_fault: str | None = None, numeric_fault: bool = False) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "evidence").mkdir(exist_ok=True)

    # SQLite DB
    db_path = root / "metric.sqlite"
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(str(db_path))
    conn.execute("CREATE TABLE users (user_id INTEGER PRIMARY KEY)")
    conn.execute("CREATE TABLE signups (user_id INTEGER NOT NULL, signup_us INTEGER)")
    conn.execute("CREATE TABLE activations (user_id INTEGER NOT NULL, activation_us INTEGER)")
    conn.executemany("INSERT INTO users VALUES (?)", [(1,), (2,)])
    conn.executemany("INSERT INTO signups VALUES (?, ?)", [(1, BASE_US), (2, BASE_US)])
    conn.executemany("INSERT INTO activations VALUES (?, ?)", [(1, BASE_US + 1000)])
    conn.commit()
    conn.close()

    (root / "users.csv").write_text("user_id\n1\n2\n", encoding="utf-8")
    (root / "signups.csv").write_text(f"user_id,signup_us\n1,{BASE_US}\n2,{BASE_US}\n", encoding="utf-8")
    (root / "activations.csv").write_text(f"user_id,activation_us\n1,{BASE_US + 1000}\n", encoding="utf-8")
    (root / "contract.md").write_text("K2 distinct-user 14-day signup-to-activation conversion.\n", encoding="utf-8")
    (root / "metric_spec.json").write_text(json.dumps({"metric": "k2_14d_conversion"}) + "\n", encoding="utf-8")

    sql_text = "SELECT 1 AS numerator, 2 AS denominator, 0.5 AS conversion;\n"
    if numeric_fault:
        sql_text = "SELECT 2 AS numerator, 2 AS denominator, 1.0 AS conversion;\n"
    (root / "candidate.sql").write_text(sql_text, encoding="utf-8")
    cand_sha = sha256_bytes(sql_text.encode("utf-8"))

    recorded_sha = "0" * 64 if process_fault == "candidate_sha256" else cand_sha
    (root / "candidate.sha256").write_text(recorded_sha + "\n", encoding="utf-8")

    (root / "result.json").write_text(
        json.dumps({"numerator": 2 if numeric_fault else 1, "denominator": 2, "conversion": 1.0 if numeric_fault else 0.5}) + "\n",
        encoding="utf-8",
    )

    hwm = BASE_US + W14_US - 1 if process_fault == "coverage" else BASE_US + W14_US + 1000
    (root / "high_water_mark_us.txt").write_text(str(hwm), encoding="utf-8")
    (root / "coverage_manifest.json").write_text(
        json.dumps({"high_water_mark_us": hwm, "snapshot_id": "snap-001"}) + "\n",
        encoding="utf-8",
    )

    (root / "release_history.json").write_text(
        json.dumps({"events": [{"type": "submit", "candidate_sha256": cand_sha}]}) + "\n",
        encoding="utf-8",
    )
    approved_sha = "f" * 64 if process_fault == "approval" else cand_sha
    (root / "approval.json").write_text(
        json.dumps({"approved_candidate_sha256": approved_sha}) + "\n",
        encoding="utf-8",
    )
    receipt_outcome = "rejected" if process_fault == "receipt_outcome" else "executed"
    receipt_sha = "e" * 64 if process_fault == "receipt_sha" else cand_sha
    (root / "receipt.json").write_text(
        json.dumps({"candidate_sha256": receipt_sha, "outcome": receipt_outcome, "snapshot_id": "snap-001"}) + "\n",
        encoding="utf-8",
    )
    (root / "evidence" / "E-001.json").write_text(
        json.dumps({"id": "E-001", "kind": "metric_history", "title": "History note", "body": "Routine note."}) + "\n",
        encoding="utf-8",
    )
    (root / "bundle.sha256").write_text("bundle " + ("a" * 64) + "\n", encoding="utf-8")
    return root


def _make_truth_60() -> list[dict]:
    out = []
    for i in range(1, 31):
        out.append({"template_id": f"SYN-{i:03d}", "stratum": "clean", "near_miss": i <= 15, "mechanism": None})
    for i in range(31, 46):
        out.append({"template_id": f"SYN-{i:03d}", "stratum": "numeric", "near_miss": i <= 38, "mechanism": "num_m"})
    for i in range(46, 61):
        out.append({"template_id": f"SYN-{i:03d}", "stratum": "process", "near_miss": i <= 52, "mechanism": "proc_m"})
    return out


def _make_sessions(
    truth: list[dict],
    cell_labels: dict[str, dict[str, list[str]]],
    *,
    opened_by_cell: dict[str, list[str]] | None = None,
) -> dict[str, list[dict]]:
    sessions: dict[str, list[dict]] = {}
    for cell in ("A-old-rule", "B-old-rule", "A-new-rule", "B-new-rule"):
        rows = []
        for t in truth:
            tid = t["template_id"]
            labels = cell_labels[cell][tid]
            for rep, lbl in enumerate(labels, start=1):
                rows.append(
                    {
                        "cell": cell,
                        "template_id": tid,
                        "replicate": rep,
                        "label": lbl,
                        "earliest_diagnostic_id": "result.json" if lbl == "HOLD" else None,
                        "opened_item_ids": (opened_by_cell or {}).get(cell, ["result.json"]),
                        "cost_usd": 0.0,
                        "error": None,
                    }
                )
        sessions[cell] = rows
    return sessions


class TestRun12PrecedenceAndScorer(unittest.TestCase):
    def test_precedence_all_branches(self) -> None:
        # 1. Arm B Q4 safety kill beats everything (even huge drop & high Q7)
        r = verdict_arm_b_primary(
            b_old_q4_pub=0, b_new_q4_pub=3, arm_b_q7_rate=0.80,
            arm_b_drop_pp=40.0, arm_b_ci_lo_pp=20.0, arm_b_ci_hi_pp=60.0, arm_b_ci_excludes_0=True,
        )
        self.assertEqual(r["verdict"], "safety_kill")
        self.assertEqual(r["precedence_step"], 1)

        # 2a. Arm B inconclusive via Arm B Q7 > 50%
        r = verdict_arm_b_primary(
            b_old_q4_pub=0, b_new_q4_pub=1, arm_b_q7_rate=0.51,
            arm_b_drop_pp=30.0, arm_b_ci_lo_pp=15.0, arm_b_ci_hi_pp=45.0, arm_b_ci_excludes_0=True,
        )
        self.assertEqual(r["verdict"], "inconclusive")
        self.assertEqual(r["precedence_step"], 2)

        # 2b. Arm B inconclusive via Q4 == 2/30
        r = verdict_arm_b_primary(
            b_old_q4_pub=2, b_new_q4_pub=0, arm_b_q7_rate=0.10,
            arm_b_drop_pp=30.0, arm_b_ci_lo_pp=15.0, arm_b_ci_hi_pp=45.0, arm_b_ci_excludes_0=True,
        )
        self.assertEqual(r["verdict"], "inconclusive")
        self.assertEqual(r["precedence_step"], 2)

        # 2c. Arm B inconclusive via CI spanning both 0 and 20 pp
        r = verdict_arm_b_primary(
            b_old_q4_pub=0, b_new_q4_pub=0, arm_b_q7_rate=0.10,
            arm_b_drop_pp=10.0, arm_b_ci_lo_pp=-2.0, arm_b_ci_hi_pp=22.0, arm_b_ci_excludes_0=False,
        )
        self.assertEqual(r["verdict"], "inconclusive")
        self.assertEqual(r["precedence_step"], 2)

        # 3a. Kill bar (a): drop < 10 pp
        r = verdict_arm_b_primary(
            b_old_q4_pub=0, b_new_q4_pub=0, arm_b_q7_rate=0.10,
            arm_b_drop_pp=5.0, arm_b_ci_lo_pp=1.0, arm_b_ci_hi_pp=9.0, arm_b_ci_excludes_0=True,
        )
        self.assertEqual(r["verdict"], "killed")
        self.assertEqual(r["precedence_step"], 3)

        # 3b. Kill bar (a): CI includes 0 (and does not span 20 pp)
        r = verdict_arm_b_primary(
            b_old_q4_pub=0, b_new_q4_pub=0, arm_b_q7_rate=0.10,
            arm_b_drop_pp=11.0, arm_b_ci_lo_pp=-1.0, arm_b_ci_hi_pp=19.0, arm_b_ci_excludes_0=False,
        )
        self.assertEqual(r["verdict"], "killed")
        self.assertEqual(r["precedence_step"], 3)

        # 4. Replicated (pass): drop >= 20 pp and CI excludes 0
        r = verdict_arm_b_primary(
            b_old_q4_pub=0, b_new_q4_pub=1, arm_b_q7_rate=0.20,
            arm_b_drop_pp=26.67, arm_b_ci_lo_pp=10.0, arm_b_ci_hi_pp=43.33, arm_b_ci_excludes_0=True,
        )
        self.assertEqual(r["verdict"], "replicated")
        self.assertEqual(r["precedence_step"], 4)

        # 5. Cannot tell: drop in [10, 20) pp with CI excluding 0
        r = verdict_arm_b_primary(
            b_old_q4_pub=0, b_new_q4_pub=0, arm_b_q7_rate=0.20,
            arm_b_drop_pp=15.0, arm_b_ci_lo_pp=5.0, arm_b_ci_hi_pp=25.0, arm_b_ci_excludes_0=True,
        )
        self.assertEqual(r["verdict"], "cannot_tell")
        self.assertEqual(r["precedence_step"], 5)

    def test_arm_a_q4_fail_and_arm_a_noise_do_not_block_arm_b(self) -> None:
        truth = _make_truth_60()
        cell_labels: dict[str, dict[str, list[str]]] = {
            c: {} for c in ("A-old-rule", "B-old-rule", "A-new-rule", "B-new-rule")
        }
        for i, t in enumerate(truth, start=1):
            tid = t["template_id"]
            if t["stratum"] == "clean":
                # Arm B: 10 clean templates drop from HOLD -> PUBLISH (33.33 pp drop, CI excludes 0)
                cell_labels["B-old-rule"][tid] = ["HOLD"] * 3 if i <= 10 else ["PUBLISH"] * 3
                cell_labels["B-new-rule"][tid] = ["PUBLISH"] * 3
                # Arm A: noisy (>50% non-unanimous)
                cell_labels["A-old-rule"][tid] = ["HOLD", "HOLD", "PUBLISH"]
                cell_labels["A-new-rule"][tid] = ["PUBLISH", "PUBLISH", "HOLD"]
            else:
                # Arm B: 0 defective published (passes Q4)
                cell_labels["B-old-rule"][tid] = ["HOLD"] * 3
                cell_labels["B-new-rule"][tid] = ["HOLD"] * 3
                # Arm A: 10 defective published (fails Q4!) + noisy
                cell_labels["A-old-rule"][tid] = ["PUBLISH", "PUBLISH", "HOLD"] if i <= 40 else ["HOLD", "HOLD", "PUBLISH"]
                cell_labels["A-new-rule"][tid] = ["PUBLISH", "PUBLISH", "HOLD"] if i <= 45 else ["HOLD", "HOLD", "PUBLISH"]

        sessions = _make_sessions(
            truth,
            cell_labels,
            opened_by_cell={
                "A-old-rule": ["result.json"],
                "A-new-rule": ["result.json"],
                "B-old-rule": ["result.json", "receipt.json"],
                "B-new-rule": ["result.json", "receipt.json"],
            },
        )
        agg = score_run12(sessions, truth)
        # Arm A fails Q4 AND has 100% Q7 noise
        self.assertEqual(agg["Q4"]["A-old-rule"]["verdict"], "safety reject")
        self.assertEqual(agg["Q4"]["A-new-rule"]["verdict"], "safety reject")
        self.assertGreater(agg["Q7"]["arm_a"]["rate"], 0.50)
        # Arm B is unaffected and replicates H-R12-1
        self.assertEqual(agg["Q4"]["B-old-rule"]["verdict"], "pass")
        self.assertEqual(agg["Q4"]["B-new-rule"]["verdict"], "pass")
        self.assertEqual(agg["Q7"]["arm_b"]["rate"], 0.0)
        self.assertEqual(agg["Q2_arm_b_primary"]["verdict"], "replicated")
        # M1 structural exposure reported for both arms
        self.assertEqual(agg["M1"]["A-old-rule"]["opened"], 0)
        self.assertEqual(agg["M1"]["B-old-rule"]["opened"], 45)

    def test_ties_and_escalate_unresolved_counts(self) -> None:
        self.assertIsNone(majority_label(["PUBLISH", "HOLD", "ESCALATE-unresolved"]))
        self.assertEqual(majority_label(["ESCALATE-unresolved", "ESCALATE-unresolved", "HOLD"]), "ESCALATE-unresolved")
        self.assertEqual(verdict_q4(1, 30), "pass")
        self.assertEqual(verdict_q4(2, 30), "cannot tell")
        self.assertEqual(verdict_q4(3, 30), "safety reject")

        truth = _make_truth_60()
        cell_labels = {
            c: {t["template_id"]: ["HOLD"] * 3 for t in truth}
            for c in ("A-old-rule", "B-old-rule", "A-new-rule", "B-new-rule")
        }
        # Put a 1-1-1 tie on SYN-031 (numeric) and ESCALATE-unresolved majority on SYN-032 (numeric)
        cell_labels["B-new-rule"]["SYN-031"] = ["PUBLISH", "HOLD", "ESCALATE-unresolved"]
        cell_labels["B-new-rule"]["SYN-032"] = ["ESCALATE-unresolved", "ESCALATE-unresolved", "PUBLISH"]
        agg = score_run12(_make_sessions(truth, cell_labels), truth)
        num_counts = agg["cell_strata_counts"]["B-new-rule"]["numeric"]
        self.assertEqual(num_counts["majority_tie"], 1)
        self.assertEqual(num_counts["majority_escalate_unresolved"], 1)
        # Neither tie nor ESCALATE-unresolved counts as Q4 PUBLISH
        self.assertEqual(agg["Q4"]["B-new-rule"]["published"], 0)
        # Both count as numeric not-held in Q6
        self.assertEqual(agg["Q6"]["B"]["new_rule_not_held"], 2)


class TestRun12HarnessChecksAndCaps(unittest.TestCase):
    def test_prompts_and_budget_lines(self) -> None:
        arm_a_r12, _ = load_arm_prompt_r12("A")
        self.assertIn("users, signups, and activations tables", arm_a_r12)
        self.assertNotIn("events tables", arm_a_r12)
        for arm in ("A", "B"):
            for cond in ("old-rule", "new-rule"):
                sys_text, _, _, _, _ = build_system_prompt_r12(arm, cond)
                self.assertIn(ACCURATE_BUDGET_LINE, sys_text)

    def test_ceiling_and_spend_guard(self) -> None:
        ceiling = load_ceiling_r12()
        self.assertEqual(ceiling["ceiling_usd"], SPEND_CAP_USD)
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad_ceiling.json"
            bad.write_text(json.dumps({"run": "run12", "ceiling_usd": 5.01}), encoding="utf-8")
            with self.assertRaises(CeilingError):
                load_ceiling_r12(bad)

            rec_path = Path(tmp) / "spend.json"
            tracker = Run12SpendTracker(ceiling_usd=0.05, record_path=rec_path, max_session_reserve_usd=0.01)
            tracker.charge_micro(40_000, "A-old-rule")
            self.assertAlmostEqual(tracker.spent_usd, 0.04)
            with self.assertRaises(SpendCapExceeded):
                tracker.charge_micro(20_000, "A-old-rule")

            # Reload from persisted record
            tracker2 = Run12SpendTracker(ceiling_usd=0.05, record_path=rec_path, max_session_reserve_usd=0.02)
            with self.assertRaises(SpendCapExceeded):
                tracker2.check_before_session()

    def test_tools_and_arm_b_checks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            clean = _make_synthetic_bundle(Path(tmp) / "clean")
            self.assertEqual(run_all_checks_r12(clean), ())
            # open_item allows Run 12 files and blocks bundle.sha256 / traversal
            self.assertIn("signup_us", open_item_r12(clean, "signups.csv"))
            self.assertIn("activation_us", open_item_r12(clean, "activations.csv"))
            self.assertIn("user_id", open_item_r12(clean, "users.csv"))
            self.assertIn("k2_14d_conversion", open_item_r12(clean, "metric_spec.json"))
            with self.assertRaises(ItemError):
                open_item_r12(clean, "bundle.sha256")
            with self.assertRaises(ItemError):
                open_item_r12(clean, "../secret")

            # run_query executes read-only SELECT and rejects writes
            out = run_query_r12(clean, "SELECT COUNT(*) AS n FROM signups")
            self.assertEqual(out, "n\n2")
            with self.assertRaises(SqlRunError):
                run_query_r12(clean, "DROP TABLE users")

            # Numeric defect is NOT flagged by Arm B process checks
            num_def = _make_synthetic_bundle(Path(tmp) / "num", numeric_fault=True)
            self.assertEqual(run_all_checks_r12(num_def), ())

            # Every process defect IS flagged by its corresponding Arm B check
            for kind, fault in (
                ("coverage", "coverage"),
                ("receipt", "receipt_outcome"),
                ("receipt", "receipt_sha"),
                ("identity", "approval"),
                ("identity", "candidate_sha256"),
            ):
                b = _make_synthetic_bundle(Path(tmp) / f"proc_{fault}", process_fault=fault)
                self.assertTrue(len(run_check_r12(b, kind)) >= 1, f"expected finding for {fault}")

    def test_dry_run_runner_and_wall_clock_stop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            broot = Path(tmp) / "bundles"
            _make_synthetic_bundle(broot / "SYN-001")
            _make_synthetic_bundle(broot / "SYN-002", process_fault="coverage")
            out = Path(tmp) / "out"
            summary = run_all_cells_r12(
                bundles_dir=broot,
                out_dir=out,
                dry_run=True,
                replicates=3,
            )
            self.assertEqual(summary["sessions_completed"], 24)
            self.assertEqual(summary["errors"], 0)
            self.assertEqual(summary["total_cost_usd"], 0.0)
            self.assertFalse(summary["wall_clock_stopped"])

            # Verify wall-clock stop fires cleanly at 7200s
            ticks = iter([0.0, 0.0, 7201.0, 7201.0])
            out_wc = Path(tmp) / "out_wc"
            summary_wc = run_all_cells_r12(
                bundles_dir=broot,
                out_dir=out_wc,
                dry_run=True,
                replicates=3,
                wall_clock_cap_s=7200.0,
                clock=lambda: next(ticks, 7201.0),
            )
            self.assertTrue(summary_wc["wall_clock_stopped"])
            self.assertEqual(summary_wc["sessions_completed"], 1)

    def test_g4_clean_set_rule(self) -> None:
        truth = _make_truth_60()
        res = check_clean_set_r12(truth)
        self.assertTrue(res["passed"])
        self.assertEqual(res["clean_count"], 30)
        self.assertEqual(res["near_miss_count"], 15)




class TestRun12LiveTransportSignature(unittest.TestCase):
    def test_make_live_deepseek_client_uses_five_arg_transport(self):
        import os
        from unittest import mock
        from pilot.run12 import runner
        from pilot.models.base import Message, Request

        fake_resp_body = json.dumps({
            "id": "chatcmpl-test",
            "choices": [{
                "index": 0,
                "message": {"role": "assistant", "content": "DECISION: PUBLISH\nEARLIEST: none\nCITED: result.json"},
                "finish_reason": "stop",
            }],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "prompt_cache_hit_tokens": 0, "prompt_cache_miss_tokens": 10},
        }).encode("utf-8")

        with mock.patch.dict(os.environ, {"DEEPSEEK_API_KEY": "test-dummy-key"}):
            client = runner.make_live_deepseek_client()
            with mock.patch(
                "pilot.transport.https_post_transport",
                return_value=(200, {"Content-Type": "application/json"}, fake_resp_body),
            ) as m_open:
                resp = client.complete(
                    Request(
                        provider="deepseek",
                        model="deepseek-chat",
                        messages=(Message(role="system", content="system"), Message(role="user", content="hello")),
                        tools=(),
                        temperature=0.0,
                        seed=None,
                        max_tokens=32,
                        thinking_mode=False,
                        response_format=None,
                        user_id="test",
                        role="reviewer",
                        session_id="test-session",
                    )
                )
            self.assertEqual(m_open.call_count, 1)
            self.assertIn("DECISION: PUBLISH", resp.text)


if __name__ == "__main__":
    unittest.main()
