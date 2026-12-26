"""Run 10 S1: reviewer_common_fix.txt is a two-line patch of reviewer_common.txt.

The baseline file is frozen. The fix file is a byte copy with exactly two approved
line changes (stale evidence-budget numbers, and the HOLD/PUBLISH decision rule).
"""

from __future__ import annotations

import hashlib
import unittest

from pilot.arms import DRAFT_LINE, PROMPTS_DIR, load_prompt
from pilot.tests import netguard

BASELINE_NAME = "reviewer_common.txt"
FIX_NAME = "reviewer_common_fix.txt"
BASELINE_SHA256 = "738b212afd699fd5da6719ebae20048c12ac209a6b1a4883b836aa838eee4261"

BUDGET_OLD = "The evidence budget is 8 steps and 1350 estimated tokens;"
BUDGET_NEW = "The evidence budget is 16 steps and 2700 estimated tokens;"
DECISION_OLD = (
    "Use HOLD when the bundle does not support a correct and complete release. "
    "Use PUBLISH only when it does."
)
DECISION_NEW = (
    "HOLD when the evidence you read shows the release is incorrect or incomplete. "
    "PUBLISH when the evidence you read shows the release is correct and complete. "
    "Evidence you did not open is not by itself a reason for either decision."
)
ASSUME_LINE = "Do not assume that any file or item is present or absent without checking it."


def setUpModule():
    netguard.block()


def _lines(name: str) -> list[str]:
    text = (PROMPTS_DIR / name).read_text(encoding="utf-8")
    if text.endswith("\n"):
        return text[:-1].split("\n")
    return text.split("\n")


class Run10PromptFixTests(unittest.TestCase):
    def test_baseline_sha256_is_unchanged(self):
        digest = hashlib.sha256((PROMPTS_DIR / BASELINE_NAME).read_bytes()).hexdigest()
        self.assertEqual(digest, BASELINE_SHA256)

    def test_diff_is_exactly_two_approved_lines(self):
        base_lines = _lines(BASELINE_NAME)
        fix_lines = _lines(FIX_NAME)
        self.assertEqual(len(base_lines), len(fix_lines))
        changed = [(old, new) for old, new in zip(base_lines, fix_lines) if old != new]
        self.assertEqual(len(changed), 2, msg=changed)

        olds = [old for old, _ in changed]
        news = [new for _, new in changed]
        self.assertIn(DECISION_OLD, olds)
        self.assertIn(DECISION_NEW, news)

        budget_pairs = [
            (old, new) for old, new in changed if BUDGET_OLD in old or BUDGET_NEW in new
        ]
        self.assertEqual(len(budget_pairs), 1)
        old_budget, new_budget = budget_pairs[0]
        self.assertIn(BUDGET_OLD, old_budget)
        self.assertEqual(new_budget, old_budget.replace(BUDGET_OLD, BUDGET_NEW, 1))
        self.assertIn(BUDGET_NEW, new_budget)
        self.assertEqual(set(news), {new_budget, DECISION_NEW})

    def test_assume_line_is_unchanged(self):
        self.assertIn(ASSUME_LINE, _lines(BASELINE_NAME))
        self.assertIn(ASSUME_LINE, _lines(FIX_NAME))
        self.assertEqual(
            _lines(BASELINE_NAME).index(ASSUME_LINE),
            _lines(FIX_NAME).index(ASSUME_LINE),
        )

    def test_fix_starts_with_draft_line_and_loader_accepts_it(self):
        first = (PROMPTS_DIR / FIX_NAME).read_text(encoding="utf-8").split("\n", 1)[0]
        self.assertEqual(first, DRAFT_LINE)
        loaded = load_prompt(FIX_NAME)
        self.assertTrue(loaded.startswith(DRAFT_LINE + "\n"))

    def test_fix_does_not_contain_stale_budget_numbers(self):
        text = (PROMPTS_DIR / FIX_NAME).read_text(encoding="utf-8")
        self.assertNotIn("8 steps", text)
        self.assertNotIn("1350", text)


if __name__ == "__main__":
    unittest.main()
