import tempfile
import unittest
from pathlib import Path

from pilot import bundle as bundle_mod
from pilot.generator.distractors import AGENT_BUDGET_TOKENS, est_tokens
from pilot.sqlrun import SqlRunError
from pilot.tests import netguard
from pilot.tools.open_item import ItemError, open_item
from pilot.tools.run_query import run_query
from pilot.tools.specs import STEP_CAP, TOKEN_CAP, Budget, BudgetExceeded, specs_for


def setUpModule():
    netguard.block()


def make_bundle(base: Path) -> Path:
    base.mkdir(parents=True, exist_ok=True)
    (base / "users.csv").write_text("user_id\n1\n2\n", encoding="utf-8")
    (base / "activations.csv").write_text(
        "user_id,activation_us\n1,1000\n2,2000\n", encoding="utf-8"
    )
    (base / "events.csv").write_text(
        "user_id,return_us\n1,1001\n2,\n", encoding="utf-8"
    )
    (base / "evidence").mkdir(exist_ok=True)
    (base / "evidence" / "E-001.json").write_text(
        '{"id":"E-001","kind":"ticket","title":"Note","body":"Body"}', encoding="utf-8"
    )
    (base / "receipt.json").write_text('{"receipt_id":"RC-1"}\n', encoding="utf-8")
    bundle_mod.write(base)
    return base


class OpenItemTests(unittest.TestCase):
    def test_evidence_returns_title_and_body(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle")
            self.assertEqual(open_item(base, "E-001"), "Note\n\nBody")

    def test_plain_file_is_returned_verbatim(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle")
            self.assertEqual(open_item(base, "users.csv"), "user_id\n1\n2\n")

    def test_written_receipt_json_is_returned_verbatim(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle")
            self.assertEqual(open_item(base, "receipt.json"), '{"receipt_id":"RC-1"}\n')

    def test_unaccepted_ids_raise(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle")
            for item_id in (
                "bundle.sha256",
                "../users.csv",
                "evidence/E-001.json",
                "unknown.json",
                "E-999",
                "",
            ):
                with self.subTest(item_id=item_id):
                    with self.assertRaises(ItemError):
                        open_item(base, item_id)


class RunQueryTests(unittest.TestCase):
    def test_returns_every_column_and_row(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle")
            text = run_query(base, "SELECT user_id, activation_us FROM activations ORDER BY user_id")
            self.assertEqual(text, "user_id | activation_us\n1 | 1000\n2 | 2000")
            text = run_query(base, "SELECT * FROM users ORDER BY user_id")
            self.assertEqual(text, "user_id\n1\n2")

    def test_rejected_queries_raise(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle")
            with self.assertRaises(SqlRunError):
                run_query(base, "DELETE FROM users")
            with self.assertRaises(SqlRunError):
                run_query(base, "SELECT * FROM no_such_table")


class BudgetTests(unittest.TestCase):
    def test_constants(self):
        self.assertEqual(STEP_CAP, 16)
        self.assertEqual(TOKEN_CAP, 2700)

    def test_default_budget_caps_decoupled_from_generator_sizing(self):
        # AMD-2026-12-12-token-cap-2700: the reviewer cap is 2700; the generator's
        # distractor sizing constant stays 1350, so bundles do not change.
        # AMD-2026-12-12-step-cap-16: the step cap is 16.
        budget = Budget()
        self.assertEqual(budget.token_cap, 2700)
        self.assertEqual(budget.step_cap, STEP_CAP)
        self.assertEqual(AGENT_BUDGET_TOKENS, 1350)

    def test_ninth_step_no_longer_binds(self):
        # AMD-2026-12-12-step-cap-16: 8 steps would have bound; now 16 do.
        budget = Budget()
        for _ in range(8):
            budget.record_step()
        self.assertFalse(budget.binding)
        budget.record_step()
        self.assertEqual(budget.steps, 9)
        for _ in range(STEP_CAP - 9):
            budget.record_step()
        self.assertEqual(budget.steps, 16)
        self.assertTrue(budget.binding)
        with self.assertRaises(BudgetExceeded):
            budget.record_step()

    def test_return_that_would_have_bound_at_1350_does_not_bind(self):
        budget = Budget()
        budget.record_step()
        returned, exhausted = budget.record_text("x" * (4 * 2000))
        self.assertFalse(exhausted)
        self.assertFalse(budget.binding)
        self.assertEqual(budget.tokens, 2000)
        self.assertEqual(est_tokens(returned), 2000)

    def test_step_and_token_accounting(self):
        budget = Budget()
        budget.record_step()
        self.assertEqual(budget.steps, 1)
        self.assertFalse(budget.binding)
        text = "x" * 12000
        returned, exhausted = budget.record_text(text)
        self.assertTrue(exhausted)
        self.assertEqual(budget.tokens, 2700)
        self.assertTrue(budget.binding)
        self.assertEqual(len(returned.encode("utf-8")), 10800)
        self.assertEqual(est_tokens(returned), 2700)
        with self.assertRaises(Exception):
            budget.record_step()

    def test_small_return_counts_exactly(self):
        budget = Budget()
        returned, exhausted = budget.record_text("abcde")
        self.assertEqual(returned, "abcde")
        self.assertFalse(exhausted)
        self.assertEqual(budget.tokens, est_tokens("abcde"))

    def test_character_boundary_truncation(self):
        budget = Budget(token_cap=10)
        returned, exhausted = budget.record_text("x" + "é" * 1000)
        self.assertTrue(exhausted)
        self.assertEqual(budget.tokens, 10)
        self.assertEqual(len(returned.encode("utf-8")), 40)
        self.assertEqual(est_tokens(returned), 10)

    def test_specs_have_json_schemas(self):
        specs = specs_for(("open_item", "run_query"))
        self.assertEqual([spec.name for spec in specs], ["open_item", "run_query"])
        for spec in specs:
            self.assertIsInstance(spec.parameters(), dict)
            self.assertEqual(spec.parameters()["type"], "object")
        with self.assertRaises(ValueError):
            specs_for(("unknown",))


if __name__ == "__main__":
    unittest.main()
