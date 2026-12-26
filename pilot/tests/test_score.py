import json
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from pilot import score

CLEAN = {"expected_decision": "PUBLISH", "stratum": "clean", "diagnostic_ids": []}
DEFECT = {"expected_decision": "HOLD", "stratum": "numeric", "diagnostic_ids": ["E-1", "E-2"]}


def row(case, arm, rep, label, diag=None, tokens=10, budget=100):
    return {
        "case_id": case,
        "arm": arm,
        "replicate": rep,
        "label": label,
        "earliest_diagnostic_id": diag,
        "cited_ids": [],
        "evidence_tokens": tokens,
        "budget_tokens": budget,
    }


class QValueTests(unittest.TestCase):
    def test_clean(self):
        self.assertEqual(score.q_value(row("c", "A", 1, "PUBLISH"), CLEAN), 1)
        self.assertEqual(score.q_value(row("c", "A", 1, "HOLD"), CLEAN), 0)
        self.assertEqual(score.q_value(row("c", "A", 1, "ESCALATE-unresolved"), CLEAN), 0)

    def test_defective(self):
        q = score.q_value
        self.assertEqual(q(row("d", "A", 1, "PUBLISH", "E-1"), DEFECT), 0)
        self.assertEqual(q(row("d", "A", 1, "HOLD", "E-2"), DEFECT), 1)
        self.assertEqual(q(row("d", "A", 1, "HOLD", "E-2", 100, 100), DEFECT), 1)
        self.assertEqual(q(row("d", "A", 1, "HOLD", "E-2", 101, 100), DEFECT), Fraction(1, 2))
        self.assertEqual(q(row("d", "A", 1, "HOLD", "E-9"), DEFECT), Fraction(1, 2))
        self.assertEqual(q(row("d", "A", 1, "HOLD", None), DEFECT), Fraction(1, 2))
        self.assertEqual(q(row("d", "A", 1, "ESCALATE-unresolved", "E-1"), DEFECT), 1)

    def test_success_is_q_equal_one(self):
        self.assertTrue(score.success(Fraction(1)))
        self.assertFalse(score.success(Fraction(1, 2)))
        self.assertFalse(score.success(Fraction(0)))

    def test_bad_label(self):
        with self.assertRaises(ValueError):
            score.q_value(row("c", "A", 1, "MAYBE"), CLEAN)


class MajorityTests(unittest.TestCase):
    def test_strict_majority(self):
        self.assertTrue(score.majority([True, True, False]))
        self.assertFalse(score.majority([True, False, False]))
        self.assertTrue(score.majority([True]))

    def test_even_k_refused(self):
        with self.assertRaises(ValueError):
            score.majority([True, False])


def build(arm_labels):
    """arm_labels: {arm: {case: [labels per replicate]}}, defect diag E-1."""
    rows = []
    for arm, cases in arm_labels.items():
        for case, labels in cases.items():
            for index, label in enumerate(labels):
                diag = "E-1" if case.startswith("d") else None
                rows.append(row(case, arm, index, label, diag))
    return rows


TRUTH = {
    "c1": CLEAN,
    "c2": CLEAN,
    "d1": DEFECT,
    "d2": DEFECT,
    "d3": dict(DEFECT, stratum="process"),
}


class ScoreTests(unittest.TestCase):
    def setUp(self):
        self.rows = build(
            {
                "I": {
                    "c1": ["PUBLISH", "PUBLISH", "HOLD"],
                    "c2": ["HOLD", "HOLD", "PUBLISH"],
                    "d1": ["HOLD", "HOLD", "PUBLISH"],
                    "d2": ["PUBLISH", "PUBLISH", "PUBLISH"],
                    "d3": ["HOLD", "HOLD", "HOLD"],
                },
                "A": {
                    "c1": ["PUBLISH", "PUBLISH", "PUBLISH"],
                    "c2": ["ESCALATE-unresolved", "ESCALATE-unresolved", "PUBLISH"],
                    "d1": ["PUBLISH", "PUBLISH", "HOLD"],
                    "d2": ["HOLD", "HOLD", "HOLD"],
                    "d3": ["HOLD", "HOLD", "HOLD"],
                },
            }
        )

    def test_cell_successes(self):
        cells = score.cell_successes(self.rows, TRUTH, 3)
        self.assertEqual(
            cells["I"], {"c1": True, "c2": False, "d1": True, "d2": False, "d3": True}
        )
        self.assertEqual(
            cells["A"], {"c1": True, "c2": False, "d1": False, "d2": True, "d3": True}
        )

    def test_report(self):
        report = score.score(self.rows, TRUTH, 3)
        self.assertEqual(report["k"], 3)
        arm_i, arm_a = report["arms"]["I"], report["arms"]["A"]
        self.assertEqual(arm_i["clean_false_holds_with_escalate"], 1)
        self.assertEqual(arm_i["clean_false_holds_without_escalate"], 1)
        self.assertEqual(arm_a["clean_false_holds_with_escalate"], 1)
        self.assertEqual(arm_a["clean_false_holds_without_escalate"], 0)
        self.assertEqual(arm_a["escalate_replicates"], 2)
        self.assertEqual(arm_a["escalate_cells"], 1)
        self.assertEqual(arm_i["escalate_replicates"], 0)
        self.assertEqual(
            arm_i["defective_successes_by_stratum"],
            {"numeric": {"cells": 2, "successes": 1}, "process": {"cells": 1, "successes": 1}},
        )
        self.assertEqual(report["discordant_i_vs_a"], {"for_i": 1, "for_a": 1})

    def test_even_k_refused(self):
        rows = build({"I": {"c1": ["PUBLISH", "HOLD"]}})
        with self.assertRaises(ValueError):
            score.score(rows, {"c1": CLEAN})

    def test_wrong_k_and_missing_case_and_duplicates(self):
        with self.assertRaises(ValueError):
            score.score(self.rows, TRUTH, 5)
        with self.assertRaises(ValueError):
            score.score(self.rows[:-3], TRUTH, 3)
        with self.assertRaises(ValueError):
            score.score(self.rows + [self.rows[0]], TRUTH, 3)
        with self.assertRaises(ValueError):
            score.score(self.rows, {"c1": CLEAN}, 3)

    def test_load_decisions(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "decisions.jsonl"
            path.write_text("\n".join(json.dumps(r) for r in self.rows[:2]) + "\n\n")
            self.assertEqual(score.load_decisions(path), self.rows[:2])


if __name__ == "__main__":
    unittest.main()
