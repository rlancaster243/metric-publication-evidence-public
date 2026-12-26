import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from pilot import spend
from pilot.models.base import BudgetExceeded, Usage
from pilot.tests import netguard


def setUpModule():
    netguard.block()


def budget(**over):
    d = dict(
        abort_usd=100.0,
        gemini_cap_usd=20.0,
        deepseek_balance_usd=25.54,
        external_spend_usd=0.0,
        deepseek_external_spend_usd=0.0,
        max_session_cost_usd=0.046,
    )
    d.update(over)
    return SimpleNamespace(**d)


class MoneyTests(unittest.TestCase):
    def test_micro_dollars_have_no_float_drift(self):
        self.assertEqual(spend.to_micro(0.1) * 3, spend.to_micro(0.3))
        self.assertNotEqual(0.1 + 0.2, 0.3)  # the float drift being avoided
        g = spend.SpendGuard(budget(deepseek_balance_usd=1.0))
        for _ in range(10):
            g.settle(g.reserve(0.1), 0.1)
        self.assertEqual(g.spent_micro, 1_000_000)
        self.assertEqual(g.spent_usd, 1.0)

    def test_deepseek_cost(self):
        prices = spend.load_prices()
        usage = Usage(cache_hit_input=1_000_000, cache_miss_input=1_000_000, output=1_000_000)
        self.assertEqual(spend.cost_micro("deepseek-flash", usage, prices), 300_000 + 6_000 + 1_200_000)
        self.assertEqual(spend.cost_micro("deepseek-flash", Usage(0, 1, 0), prices), 1)  # rounds up

    def test_null_price_raises_unless_budget_gives_value(self):
        prices = spend.load_prices()
        self.assertIsNone(prices["gemini-decision-1"]["output_per_m"])
        with self.assertRaises(ValueError):
            spend.cost_micro("gemini-decision-1", Usage(0, 1000, 1), prices)
        overrides = {"gemini-decision-1": {"output_per_m": 0.4}}
        self.assertEqual(spend.cost_micro("gemini-decision-1", Usage(0, 1_000_000, 1_000_000), prices, overrides), 500_000)

    def test_zero_output_tokens_does_not_raise_on_null_output_price(self):
        prices = spend.load_prices()
        self.assertEqual(spend.cost_micro("gemini-decision-1", Usage(0, 1000, 0), prices), 100)  # 1000 * 0.10 / 1e6 USD
        self.assertEqual(spend.cost_micro("gemini-decision-1", Usage(0, 0, 0), prices), 0)
        with self.assertRaises(ValueError):  # a used null price still raises
            spend.cost_micro("gemini-decision-1", Usage(0, 1000, 1), prices)

    def test_override_may_fill_null_or_raise_but_never_lower(self):
        prices = spend.load_prices()
        usage = Usage(0, 1_000_000, 0)
        raised = {"deepseek-flash": {"cache_miss_input_per_m": 0.40}}
        self.assertEqual(spend.cost_micro("deepseek-flash", usage, prices, raised), 400_000)
        same = {"deepseek-flash": {"cache_miss_input_per_m": 0.30}}
        self.assertEqual(spend.cost_micro("deepseek-flash", usage, prices, same), 300_000)
        for lowered in (0, 0.0, 0.29, 0.299999):
            with self.subTest(lowered=lowered):
                bad = {"deepseek-flash": {"cache_miss_input_per_m": lowered}}
                with self.assertRaisesRegex(ValueError, "lower"):
                    spend.cost_micro("deepseek-flash", usage, prices, bad)
                with self.assertRaisesRegex(ValueError, "lower"):
                    spend.validate_overrides(prices, bad)

    def test_override_may_not_fill_a_null_price_with_zero(self):
        prices = spend.load_prices()
        with self.assertRaisesRegex(ValueError, "free"):
            spend.validate_overrides(prices, {"gemini-decision-1": {"output_per_m": 0}})
        spend.validate_overrides(prices, {"gemini-decision-1": {"output_per_m": 0.01}})

    def test_override_rejects_unknown_negative_and_non_numeric(self):
        prices = spend.load_prices()
        for bad in (
            {"nope": {"output_per_m": 1.0}},
            {"source": {"output_per_m": 1.0}},
            {"deepseek-flash": {"nope_per_m": 1.0}},
            {"deepseek-flash": {"output_per_m": "1.5"}},
            {"deepseek-flash": {"output_per_m": True}},
            {"deepseek-flash": {"output_per_m": -1}},
            {"deepseek-flash": "x"},
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    spend.validate_overrides(prices, bad)

    def test_overrides_sha256(self):
        empty = spend.overrides_sha256(None)
        self.assertEqual(empty, spend.overrides_sha256({}))
        self.assertEqual(empty, "44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a")  # sha256 of {}
        a = spend.overrides_sha256({"gemini-decision-1": {"output_per_m": 0.4}})
        b = spend.overrides_sha256({"gemini-decision-1": {"output_per_m": 0.5}})
        self.assertNotEqual(a, empty)
        self.assertNotEqual(a, b)

    def test_price_table_contents(self):
        prices = spend.load_prices()
        self.assertEqual(prices["source"], "public docs, unsigned until VE confirms")
        self.assertEqual(
            prices["deepseek-flash"],
            {"cache_miss_input_per_m": 0.30, "cache_hit_input_per_m": 0.006, "output_per_m": 1.20},
        )
        self.assertEqual(prices["gemini-decision-1"], {"input_per_m": 0.10, "output_per_m": None})


class ReservationTests(unittest.TestCase):
    def test_exact_boundary_equal_passes_one_micro_over_refuses(self):
        g = spend.SpendGuard(budget(deepseek_balance_usd=1.0))
        g.reserve(1.0)
        g2 = spend.SpendGuard(budget(deepseek_balance_usd=1.0))
        with self.assertRaises(BudgetExceeded):
            g2.reserve(1.000001)

    def test_combined_threshold_boundary(self):
        g = spend.SpendGuard(budget(abort_usd=2.0, deepseek_balance_usd=50.0))
        self.assertEqual(g.threshold_micro, 2_000_000)
        g.reserve_micro(2_000_000)
        g2 = spend.SpendGuard(budget(abort_usd=2.0, deepseek_balance_usd=50.0))
        with self.assertRaises(BudgetExceeded):
            g2.reserve_micro(2_000_001)

    def test_external_spend_reduces_headroom(self):
        # DeepSeek-side external spend counts toward the combined total and the DeepSeek counter.
        g = spend.SpendGuard(
            budget(abort_usd=1.0, deepseek_balance_usd=50.0, external_spend_usd=0.4, deepseek_external_spend_usd=0.4)
        )
        self.assertEqual(g.spent_micro, 400_000)
        self.assertEqual(g.deepseek_spent_micro, 400_000)
        self.assertEqual(g.gemini_spent_micro, 0)
        g.reserve(0.6)
        self.assertEqual(g.reserved_micro, 600_000)
        self.assertEqual(g.spent_micro + g.reserved_micro, g.threshold_micro)
        with self.assertRaisesRegex(BudgetExceeded, "combined"):
            g.reserve(0.000001)

    def test_non_deepseek_external_spend_reduces_combined_headroom_only(self):
        g = spend.SpendGuard(
            budget(abort_usd=1.0, deepseek_balance_usd=50.0, external_spend_usd=0.4, deepseek_external_spend_usd=0.0)
        )
        self.assertEqual(g.deepseek_spent_micro, 0)
        g.reserve(0.6)
        with self.assertRaises(BudgetExceeded):
            g.reserve(0.000001)

    def test_deepseek_external_spend_binds_the_balance_check(self):
        # PA's repro: abort 100, Gemini cap 20, balance 25.54, external 25.50 (all DeepSeek).
        b = budget(external_spend_usd=25.50, deepseek_external_spend_usd=25.50)
        g = spend.SpendGuard(b)
        self.assertEqual(g.deepseek_spent_micro, 25_500_000)
        with self.assertRaisesRegex(BudgetExceeded, "DeepSeek balance"):
            g.reserve(0.046)
        self.assertTrue(g.aborted)
        # The remaining 0.04 of balance is the exact boundary.
        ok = spend.SpendGuard(b)
        ok.reserve(0.04)
        over = spend.SpendGuard(b)
        with self.assertRaises(BudgetExceeded):
            over.reserve_micro(40_001)
        # Without the DeepSeek share the same external total would not bind (the old defect).
        loose = spend.SpendGuard(budget(external_spend_usd=25.50, deepseek_external_spend_usd=0.0))
        loose.reserve(0.046)

    def test_deepseek_external_spend_seen_by_settle_abort(self):
        g = spend.SpendGuard(budget(external_spend_usd=25.50, deepseek_external_spend_usd=25.50))
        tok = g.reserve(0.04)
        g.settle(tok, 0.05)  # 25.50 + 0.05 > 25.54
        self.assertTrue(g.aborted)
        with self.assertRaises(BudgetExceeded):
            g.reserve(0.001)

    def test_deepseek_external_spend_validation(self):
        with self.assertRaises(ValueError):
            spend.SpendGuard(budget(external_spend_usd=1.0, deepseek_external_spend_usd=1.01))
        with self.assertRaises(ValueError):
            spend.SpendGuard(budget(external_spend_usd=1.0, deepseek_external_spend_usd=-0.1))
        with self.assertRaises(AttributeError):  # the key is required, not defaulted
            spend.SpendGuard(SimpleNamespace(
                abort_usd=100.0, gemini_cap_usd=20.0, deepseek_balance_usd=25.54,
                external_spend_usd=0.0, max_session_cost_usd=0.046,
            ))

    def test_guard_carries_price_overrides(self):
        self.assertIsNone(spend.SpendGuard(budget()).price_overrides)
        self.assertEqual(spend.SpendGuard(budget()).overrides_sha256, spend.overrides_sha256(None))
        over = {"gemini-decision-1": {"output_per_m": 1.0}}
        g = spend.SpendGuard(budget(price_overrides=over))
        self.assertEqual(g.price_overrides, over)
        self.assertIsNot(g.price_overrides, over)  # a copy: later edits to the budget dict don't change pricing
        self.assertEqual(g.overrides_sha256, spend.overrides_sha256(over))
        with self.assertRaises(ValueError):
            spend.SpendGuard(budget(price_overrides={"deepseek-flash": {"output_per_m": 0}}))

    def test_max_session_cost_comes_from_the_budget(self):
        self.assertEqual(spend.SpendGuard(budget(max_session_cost_usd=0.1)).max_session_cost_micro, 100_000)

    def test_gemini_cap_enforced_separately(self):
        g = spend.SpendGuard(budget(gemini_cap_usd=1.0))
        g.reserve(1.0, provider="gemini-decision")
        with self.assertRaises(BudgetExceeded):
            g.reserve(0.01, provider="gemini-decision")

    def test_gemini_spend_does_not_use_deepseek_balance(self):
        g = spend.SpendGuard(budget(gemini_cap_usd=1.0, deepseek_balance_usd=0.5))
        g.reserve(0.9, provider="gemini-decision")
        g.reserve(0.5, provider="deepseek")
        self.assertEqual(g.gemini_reserved_micro, 900_000)
        self.assertEqual(g.deepseek_reserved_micro, 500_000)
        self.assertEqual(g.reserved_micro, 1_400_000)
        self.assertEqual(g.deepseek_spent_micro, 0)
        self.assertEqual(g.gemini_spent_micro, 0)
        self.assertFalse(g.aborted)
        with self.assertRaisesRegex(BudgetExceeded, "DeepSeek balance"):  # the 0.5 balance binds DeepSeek only
            g.reserve(0.000001, provider="deepseek")

    def test_deepseek_balance_binds_before_100(self):
        g = spend.SpendGuard(budget())
        self.assertEqual(g.threshold_micro, min(100_000_000, 25_540_000 + 20_000_000))
        count = 0
        with self.assertRaises(BudgetExceeded):
            while True:
                g.reserve(0.046)
                count += 1
        self.assertEqual(count, 25_540_000 // 46_000)  # 555 sessions
        self.assertLess(g.reserved_usd, 100.0)

    def test_abort_is_sticky(self):
        g = spend.SpendGuard(budget(deepseek_balance_usd=0.1))
        tok = g.reserve(0.05)
        with self.assertRaises(BudgetExceeded):
            g.reserve(0.06)
        self.assertTrue(g.aborted)
        g.settle(tok, 0.0)  # headroom comes back, abort stays
        with self.assertRaises(BudgetExceeded):
            g.reserve(0.01)

    def test_settle_frees_reservation_and_counts_actual(self):
        g = spend.SpendGuard(budget(deepseek_balance_usd=1.0))
        tok = g.reserve(0.046)
        g.settle(tok, 0.0052)
        self.assertEqual(g.reserved_micro, 0)
        self.assertEqual(g.spent_micro, 5_200)
        with self.assertRaises(KeyError):
            g.settle(tok, 0.0)

    def test_overrun_on_settle_aborts(self):
        g = spend.SpendGuard(budget(deepseek_balance_usd=0.1))
        tok = g.reserve(0.05)
        g.settle(tok, 0.2)
        self.assertTrue(g.aborted)

    def test_ledger_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.jsonl"
            g = spend.SpendGuard(budget(deepseek_balance_usd=0.05), ledger_path=path)
            tok = g.reserve(0.046)
            g.settle(tok, 0.01)
            with self.assertRaises(BudgetExceeded):
                g.reserve(0.046)
            lines = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
            self.assertEqual([l["event"] for l in lines], ["reserve", "settle", "refuse"])
            for l in lines:
                self.assertEqual(set(l), {"event", "token", "usd", "spent", "reserved"})
            self.assertEqual(lines[0], {"event": "reserve", "token": tok, "usd": 0.046, "spent": 0.0, "reserved": 0.046})
            self.assertEqual(lines[1]["spent"], 0.01)
            self.assertEqual(lines[1]["reserved"], 0.0)


if __name__ == "__main__":
    unittest.main()
