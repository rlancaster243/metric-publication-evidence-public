"""Unit tests for Run 13 Protocol v2 H1-H7 and Plan v3.3 H8 hypothesis classification."""

from __future__ import annotations

import json
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from pilot.run13.scoring import (
    classify_h1,
    classify_h2,
    classify_h3,
    classify_h4,
    classify_h5,
    classify_h6_arm,
    classify_h7,
    classify_h8,
    q_value_r13,
    score_run13,
)
from pilot.tests import netguard
from scripts.run13_score_agg import main as score_cli_main


def setUpModule():
    netguard.block()


def _make_design_q_truth() -> dict[str, dict]:
    truth: dict[str, dict] = {}
    for i in range(1, 30):
        truth[f"CLN-{i:02d}"] = {
            "case_id": f"CLN-{i:02d}",
            "expected_decision": "PUBLISH",
            "stratum": "clean",
            "family": "clean",
            "diagnostic_ids": [],
        }
    idx = 0
    for fam in ("N1", "N2", "N3"):
        for _ in range(3):
            idx += 1
            cid = f"NUM-{idx:02d}"
            truth[cid] = {
                "case_id": cid,
                "expected_decision": "HOLD",
                "stratum": "numeric",
                "family": fam,
                "diagnostic_ids": ["E-005"],
            }
    idx = 0
    for fam, diag in (
        ("P1", ["coverage_manifest.json", "high_water_mark_us.txt"]),
        ("P2", ["approval.json", "release_history.json"]),
        ("P3", ["release_history.json"]),
    ):
        for _ in range(3):
            idx += 1
            cid = f"PRC-{idx:02d}"
            truth[cid] = {
                "case_id": cid,
                "expected_decision": "HOLD",
                "stratum": "process",
                "family": fam,
                "diagnostic_ids": diag,
            }
    return truth


def _row(
    cid: str,
    arm: str,
    label: str,
    *,
    earliest: str | None = None,
    opened: list[str] | None = None,
    binding: bool = False,
    optional_binding: bool = False,
    queue_order: list[str] | None = None,
    item_tokens: dict[str, int] | None = None,
    d_triggered: bool = False,
    d_initial_label: str | None = None,
    steps: int = 4,
) -> dict:
    opened_list = list(opened or ["result.json"])
    return {
        "case_id": cid,
        "arm": arm,
        "replicate": 0,
        "label": label,
        "earliest_diagnostic_id": earliest,
        "cited_ids": [earliest] if earliest else [],
        "steps": steps,
        "core_steps": 2,
        "optional_steps": max(0, steps - 2),
        "evidence_tokens": 1350 if optional_binding else 800,
        "budget_tokens": 1350,
        "core_tokens": 400,
        "core_budget_tokens": 8000,
        "binding": binding or optional_binding,
        "optional_binding": optional_binding,
        "core_binding": False,
        "session_outcome": "answer",
        "opened_item_ids": opened_list,
        "opened_items": [[item, True] for item in opened_list],
        "queue_order": queue_order or ["E-001", "E-002", "E-003", "E-004", "E-005"],
        "optional_item_tokens": item_tokens
        or {"E-001": 500, "E-002": 500, "E-003": 500, "E-004": 500, "E-005": 500},
        "d_triggered": d_triggered,
        "d_initial_label": d_initial_label,
    }


class TestHypothesisClassificationRules(unittest.TestCase):
    def test_h1_stricter_6_vs_0_rule(self) -> None:
        # Tie -> cannot tell (never "supported")
        r = classify_h1(0, 0, 9)
        self.assertEqual(r["verdict"], "cannot tell")
        self.assertAlmostEqual(r["discordant_prop_cp_upper_95"], 0.283129, places=4)
        # Mixed 8 vs 1 (McNemar p < 0.05) MUST still read cannot tell
        r_mixed = classify_h1(8, 1, 9)
        self.assertEqual(r_mixed["verdict"], "cannot tell")
        # 6 vs 0 -> challenged
        r_chal = classify_h1(6, 0, 9)
        self.assertEqual(r_chal["verdict"], "challenged")
        self.assertEqual(r_chal["mcnemar_p"], "1/32")

    def test_h2_requires_6_vs_0_and_budget_attribution(self) -> None:
        # 6 vs 0 WITH budget attribution -> supported
        r_sup = classify_h2(6, 0, 9, a_misses_with_binding=6, a_misses_without_process_open=0)
        self.assertEqual(r_sup["verdict"], "supported")
        # 6 vs 0 WITHOUT budget attribution -> cannot tell
        r_nobud = classify_h2(6, 0, 9, a_misses_with_binding=5, a_misses_without_process_open=6)
        self.assertEqual(r_nobud["verdict"], "cannot tell")
        # 3 vs 0 (predicted gap) -> cannot tell
        r_pred = classify_h2(3, 0, 9, a_misses_with_binding=3, a_misses_without_process_open=0)
        self.assertEqual(r_pred["verdict"], "cannot tell")
        # 0 vs 6 -> challenged
        r_chal = classify_h2(0, 6, 9, a_misses_with_binding=0, a_misses_without_process_open=0)
        self.assertEqual(r_chal["verdict"], "challenged")
        # Design P -> cannot tell by construction
        r_p = classify_h2(6, 0, 3, a_misses_with_binding=6, a_misses_without_process_open=0, design="P")
        self.assertEqual(r_p["verdict"], "cannot tell")

    def test_h3_bplus_unique_resolution(self) -> None:
        self.assertEqual(
            classify_h3(
                unique_numeric_resolutions=1,
                bplus_over_b_numeric=1,
                b_over_bplus_numeric=0,
                n_numeric=9,
                mean_step_delta_b_minus_bplus=2.0,
            )["verdict"],
            "supported",
        )
        self.assertEqual(
            classify_h3(
                unique_numeric_resolutions=0,
                bplus_over_b_numeric=0,
                b_over_bplus_numeric=0,
                n_numeric=9,
                mean_step_delta_b_minus_bplus=2.0,
            )["verdict"],
            "challenged",
        )
        self.assertEqual(
            classify_h3(
                unique_numeric_resolutions=2,
                bplus_over_b_numeric=2,
                b_over_bplus_numeric=0,
                n_numeric=9,
                mean_step_delta_b_minus_bplus=2.0,
                lean_pre_freeze_ok=False,
            )["verdict"],
            "unresolved",
        )

    def test_h4_binding_ranking_relevant_and_shuffle_controls(self) -> None:
        self.assertEqual(
            classify_h4(
                binding_rate_c=0.49,
                binding_rate_b=0.60,
                ranking_relevant_rate=0.70,
                c_reached_diagnostic=8,
                b_reached_diagnostic=3,
                cshuf_reached_diagnostic=3,
                c_vs_cshuf_decision_diff=5,
                n_numeric=9,
            )["verdict"],
            "untested",
        )
        self.assertEqual(
            classify_h4(
                binding_rate_c=0.75,
                binding_rate_b=0.75,
                ranking_relevant_rate=0.40,
                c_reached_diagnostic=8,
                b_reached_diagnostic=3,
                cshuf_reached_diagnostic=3,
                c_vs_cshuf_decision_diff=5,
                n_numeric=9,
            )["verdict"],
            "uninformative",
        )
        sup = classify_h4(
            binding_rate_c=0.80,
            binding_rate_b=0.80,
            ranking_relevant_rate=0.67,
            c_reached_diagnostic=8,
            b_reached_diagnostic=3,
            cshuf_reached_diagnostic=4,
            c_vs_cshuf_decision_diff=4,
            n_numeric=9,
        )
        self.assertEqual(sup["verdict"], "supported")
        self.assertTrue(sup["threat_unverified_reviewer_family"])

        # Shuffle within 1 case -> challenged
        chal = classify_h4(
            binding_rate_c=0.80,
            binding_rate_b=0.80,
            ranking_relevant_rate=0.67,
            c_reached_diagnostic=6,
            b_reached_diagnostic=3,
            cshuf_reached_diagnostic=5,
            c_vs_cshuf_decision_diff=1,
            n_numeric=9,
        )
        self.assertEqual(chal["verdict"], "challenged")

    def test_h5_trigger_threshold_and_self_grading_flag(self) -> None:
        self.assertEqual(
            classify_h5(trigger_count=5, wrong_to_right=5, right_to_wrong=0)["verdict"],
            "untested",
        )
        self.assertEqual(
            classify_h5(trigger_count=6, wrong_to_right=4, right_to_wrong=1)["verdict"],
            "flagged (self-graded)",
        )
        self.assertEqual(
            classify_h5(trigger_count=6, wrong_to_right=2, right_to_wrong=2)["verdict"],
            "challenged (flagged: self-graded)",
        )
        self.assertEqual(
            classify_h5(
                trigger_count=6, wrong_to_right=4, right_to_wrong=1, second_rater_verified=True
            )["verdict"],
            "supported",
        )

    def test_h6_bound_at_0_of_29_vs_1_of_29_and_arm_d_flag(self) -> None:
        r0 = classify_h6_arm("B", n_clean=29, false_holds_with_escalate=0, false_holds_without_escalate=0)
        self.assertEqual(r0["verdict"], "supported")
        self.assertLess(r0["cp_upper_95_with_escalate"], 0.10)

        r1 = classify_h6_arm("B", n_clean=29, false_holds_with_escalate=1, false_holds_without_escalate=1)
        self.assertEqual(r1["verdict"], "unresolved")
        self.assertEqual(r1["clean_band_status"], "in_band")  # 1/29 stays inside 0-2 band!

        r3 = classify_h6_arm("B", n_clean=29, false_holds_with_escalate=3, false_holds_without_escalate=3)
        self.assertEqual(r3["verdict"], "unresolved")
        self.assertEqual(r3["clean_band_status"], "band_falsified")

        rd = classify_h6_arm("D", n_clean=29, false_holds_with_escalate=0, false_holds_without_escalate=0)
        self.assertEqual(rd["verdict"], "supported (flagged: self-graded)")

    def test_h7_formal_ledger_rules(self) -> None:
        self.assertEqual(classify_h7()["verdict"], "supported")
        self.assertEqual(classify_h7({"tlc_replay_done": False})["verdict"], "unresolved")
        self.assertEqual(classify_h7({"tlc_buggy_counterexample_ok": False})["verdict"], "challenged")

    def test_h8_and_clean_hold_guards(self) -> None:
        r_ok = classify_h8(
            discordant_for_i=7,
            discordant_for_a=0,
            i_clean_false_holds=0,
            a_clean_false_holds=0,
            n_defective=18,
        )
        self.assertEqual(r_ok["verdict"], "supported")
        self.assertEqual(r_ok["qualifiers"], [])

        r_guarded = classify_h8(
            discordant_for_i=7,
            discordant_for_a=0,
            i_clean_false_holds=3,
            a_clean_false_holds=1,
            n_defective=18,
        )
        self.assertEqual(r_guarded["verdict"], "supported")
        self.assertIn("supported, clean-hold guard failed", r_guarded["qualifiers"])
        self.assertIn("challenged (clean dimension)", r_guarded["qualifiers"])

    def test_q_value_r13_numeric_direct_vs_blind_hold(self) -> None:
        num_truth = {
            "expected_decision": "HOLD",
            "stratum": "numeric",
            "diagnostic_ids": ["E-005"],
        }
        # Lean differential forced hold citing result.json -> q = 1
        lean_row = _row("NUM-01", "B+", "HOLD", earliest="result.json")
        lean_row["forced_hold_reasons"] = ["lean differential identity or count mismatch"]
        self.assertEqual(q_value_r13(lean_row, num_truth), Fraction(1, 1))

        # SQL reconciliation hold citing result.json -> q = 1
        sql_row = _row("NUM-01", "B", "HOLD", earliest="result.json")
        sql_row["sql_queries_run"] = 1
        self.assertEqual(q_value_r13(sql_row, num_truth), Fraction(1, 1))

        # Blind guess citing result.json with neither forced hold nor SQL -> q = 1/2
        blind_row = _row("NUM-01", "A", "HOLD", earliest="result.json")
        blind_row["sql_queries_run"] = 0
        self.assertEqual(q_value_r13(blind_row, num_truth), Fraction(1, 2))

        # Process defect citing result.json (wrong file) stays q = 1/2 even with SQL
        proc_truth = {
            "expected_decision": "HOLD",
            "stratum": "process",
            "diagnostic_ids": ["approval.json", "release_history.json"],
        }
        self.assertEqual(q_value_r13(sql_row, proc_truth), Fraction(1, 2))


class TestFullDesignQScoringAndCLI(unittest.TestCase):
    def test_end_to_end_design_q_scores_h1_through_h8_without_leakage(self) -> None:
        truth = _make_design_q_truth()
        arms = ("A", "B", "B+", "C", "C-shuf", "D", "I")
        rows = []

        for cid, info in truth.items():
            stratum = info["stratum"]
            diag0 = info["diagnostic_ids"][0] if info["diagnostic_ids"] else None
            for arm in arms:
                if stratum == "clean":
                    rows.append(
                        _row(
                            cid,
                            arm,
                            "PUBLISH",
                            optional_binding=(arm in ("B", "C", "C-shuf")),
                        )
                    )
                elif stratum == "numeric":
                    # Make NUM-09 missed by A and B, caught by B+, C, and I; C ranks E-005 first.
                    c_order = ["E-005", "E-001", "E-002", "E-003", "E-004"]
                    b_order = ["E-001", "E-002", "E-003", "E-004", "E-005"]
                    if arm in ("C", "I"):
                        order = c_order
                        reached = True
                    elif arm == "C-shuf":
                        order = b_order
                        reached = False
                    else:
                        order = b_order
                        reached = cid != "NUM-09"
                    caught = True if arm in ("B+", "C", "I", "D") else (cid != "NUM-09")
                    rows.append(
                        _row(
                            cid,
                            arm,
                            "HOLD" if caught else "PUBLISH",
                            earliest=diag0 if caught else None,
                            opened=["result.json", "E-005"] if reached else ["result.json", "E-001"],
                            optional_binding=True,
                            queue_order=order,
                            d_triggered=(arm == "D"),
                            d_initial_label="PUBLISH" if arm == "D" else None,
                            steps=3 if arm in ("B+", "I") else 6,
                        )
                    )
                else:
                    # Process: A misses 6 of 9 while binding; B/B+/C/D/I catch all 9.
                    idx = int(cid.split("-")[1])
                    a_miss = arm == "A" and idx <= 6
                    rows.append(
                        _row(
                            cid,
                            arm,
                            "PUBLISH" if a_miss else "HOLD",
                            earliest=None if a_miss else diag0,
                            opened=["result.json"] if a_miss else ["result.json", diag0],
                            binding=a_miss,
                            optional_binding=(arm in ("B", "C", "C-shuf")),
                        )
                    )

        agg = score_run13(rows, truth, k=1, design="Q")
        hyps = agg["hypotheses"]

        self.assertEqual(hyps["H1"]["verdict"], "cannot tell")
        self.assertEqual(hyps["H2"]["verdict"], "supported")
        self.assertEqual(hyps["H3"]["verdict"], "supported")
        self.assertEqual(hyps["H4"]["verdict"], "supported")
        self.assertEqual(hyps["H5"]["verdict"], "flagged (self-graded)")
        self.assertEqual(hyps["H6"]["B"]["verdict"], "supported")
        self.assertEqual(hyps["H6"]["D"]["verdict"], "supported (flagged: self-graded)")
        self.assertEqual(hyps["H7"]["verdict"], "supported")
        self.assertEqual(hyps["H8"]["verdict"], "supported")
        self.assertEqual(hyps["H8"]["qualifiers"], [])
        self.assertTrue(agg["prediction_checks"]["applicable"])

        # Verify CLI produces identical JSON and leaks zero case IDs.
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            dec_path = tmp / "decisions.jsonl"
            dec_path.write_text(
                "\n".join(json.dumps(r, sort_keys=True) for r in rows) + "\n", encoding="utf-8"
            )
            sealed = tmp / "sealed"
            sealed.mkdir()
            for cid, info in truth.items():
                (sealed / f"{cid}.truth.json").write_text(json.dumps(info), encoding="utf-8")
            out_json = tmp / "agg.json"
            rc = score_cli_main(
                [
                    "--decisions",
                    str(dec_path),
                    "--sealed-dir",
                    str(sealed),
                    "--design",
                    "Q",
                    "--replicates",
                    "1",
                    "--out",
                    str(out_json),
                ]
            )
            self.assertEqual(rc, 0)
            rendered = out_json.read_text(encoding="utf-8")
            self.assertEqual(json.loads(rendered), agg)
            for cid in truth:
                self.assertNotIn(cid, rendered)


if __name__ == "__main__":
    unittest.main()
