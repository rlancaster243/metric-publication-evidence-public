import itertools
import json
import tempfile
import unittest
from pathlib import Path

from pilot import live
from pilot.canonical import sha256_file
from pilot.models.base import LiveCallRefused
from pilot.models.mock import CassetteClient, MockClient
from pilot.spend import PRICES_PATH
from pilot.tests import netguard


def setUpModule():
    netguard.block()


def budget_dict(**over):
    d = {
        "budget_version": 1,
        "run_id": "run-test",
        "abort_usd": 100.0,
        "gemini_cap_usd": 20.0,
        "deepseek_balance_usd": 25.54,
        "external_spend_usd": 0.5,
        "deepseek_external_spend_usd": 0.25,
        "max_session_cost_usd": 0.046,
        "price_table_sha256": sha256_file(PRICES_PATH),
        "approved_by": "rlancaster243",
        "approved_card": "synthetic-test-card",
    }
    d.update(over)
    return d


class BudgetFileMixin:
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def write_budget(self, name="budget.json", **over):
        path = self.dir / name
        path.write_text(json.dumps(budget_dict(**over), indent=2) + "\n", encoding="utf-8")
        return path, sha256_file(path)


class LoadBudgetTests(BudgetFileMixin, unittest.TestCase):
    def test_valid_budget_loads(self):
        path, sha = self.write_budget()
        b = live.load_budget(path, sha)
        self.assertTrue(b.loaded())
        self.assertEqual(b.abort_usd, 100.0)
        self.assertEqual(b.file_sha256, sha)

    def test_one_byte_changed_refuses(self):
        path, sha = self.write_budget()
        data = bytearray(path.read_bytes())
        idx = data.index(b"run-test") + 4
        data[idx] = ord("X")
        path.write_bytes(bytes(data))
        with self.assertRaises(live.BudgetRefused):
            live.load_budget(path, sha)

    def test_abort_over_100_refuses(self):
        path, sha = self.write_budget(abort_usd=100.01)
        with self.assertRaises(live.BudgetRefused):
            live.load_budget(path, sha)

    def test_gemini_cap_over_20_refuses(self):
        path, sha = self.write_budget(gemini_cap_usd=20.5)
        with self.assertRaises(live.BudgetRefused):
            live.load_budget(path, sha)

    def test_price_table_mismatch_refuses(self):
        path, sha = self.write_budget(price_table_sha256="0" * 64)
        with self.assertRaises(live.BudgetRefused):
            live.load_budget(path, sha)

    def test_wrong_approver_unknown_key_missing_key_refuse(self):
        path, sha = self.write_budget(approved_by="someone-else")
        with self.assertRaises(live.BudgetRefused):
            live.load_budget(path, sha)
        path, sha = self.write_budget(name="b2.json", surprise=1)
        with self.assertRaises(live.BudgetRefused):
            live.load_budget(path, sha)
        d = budget_dict()
        del d["run_id"]
        p3 = self.dir / "b3.json"
        p3.write_text(json.dumps(d), encoding="utf-8")
        with self.assertRaises(live.BudgetRefused):
            live.load_budget(p3, sha256_file(p3))

    def test_deepseek_external_spend_is_required(self):
        d = budget_dict()
        del d["deepseek_external_spend_usd"]
        path = self.dir / "no-dx.json"
        path.write_text(json.dumps(d), encoding="utf-8")
        with self.assertRaisesRegex(live.BudgetRefused, "deepseek_external_spend_usd"):
            live.load_budget(path, sha256_file(path))
        self.assertIn("deepseek_external_spend_usd", live.BUDGET_REQUIRED_KEYS)

    def test_deepseek_external_spend_checks(self):
        path, sha = self.write_budget(deepseek_external_spend_usd=0.5)  # equal to external_spend_usd: allowed
        self.assertEqual(live.load_budget(path, sha).deepseek_external_spend_usd, 0.5)
        for bad in (0.51, -0.01, "0.1", None, True):
            with self.subTest(bad=bad):
                path, sha = self.write_budget(name="dx.json", deepseek_external_spend_usd=bad)
                with self.assertRaises(live.BudgetRefused):
                    live.load_budget(path, sha)

    def test_price_overrides_fill_or_raise_load(self):
        overrides = {"gemini-decision-1": {"output_per_m": 0.4}, "deepseek-flash": {"output_per_m": 1.5}}
        path, sha = self.write_budget(price_overrides=overrides)
        self.assertEqual(live.load_budget(path, sha).price_overrides, overrides)

    def test_price_overrides_that_lower_a_price_refuse(self):
        for overrides in (
            {"deepseek-flash": {"output_per_m": 0}},
            {"deepseek-flash": {"cache_miss_input_per_m": 0.29}},
            {"gemini-decision-1": {"input_per_m": 0.0}},
        ):
            with self.subTest(overrides=overrides):
                path, sha = self.write_budget(price_overrides=overrides)
                with self.assertRaisesRegex(live.BudgetRefused, "lower"):
                    live.load_budget(path, sha)

    def test_price_overrides_unknown_model_or_non_object_refuse(self):
        for overrides in ({"nope": {"output_per_m": 1}}, ["x"], "x"):
            with self.subTest(overrides=overrides):
                path, sha = self.write_budget(price_overrides=overrides)
                with self.assertRaises(live.BudgetRefused):
                    live.load_budget(path, sha)

    def test_budget_refused_is_a_live_refusal(self):
        self.assertTrue(issubclass(live.BudgetRefused, LiveCallRefused))

    def test_hand_built_budget_is_not_loaded(self):
        path, sha = self.write_budget()
        real = live.load_budget(path, sha)
        fake = live.Budget(**{k: getattr(real, k) for k in (
            "budget_version", "run_id", "abort_usd", "gemini_cap_usd", "deepseek_balance_usd",
            "external_spend_usd", "deepseek_external_spend_usd", "max_session_cost_usd", "price_table_sha256", "approved_by",
            "approved_card", "file_sha256",
        )})
        self.assertFalse(fake.loaded())
        with self.assertRaises(LiveCallRefused):
            live.assert_live(True, {"MPE_LIVE": "1"}, fake)


class TripleSwitchTests(BudgetFileMixin, unittest.TestCase):
    def test_seven_partial_combinations_refuse_and_all_three_pass(self):
        path, sha = self.write_budget()
        budget = live.load_budget(path, sha)
        passed = 0
        for argv_live, env_on, have_budget in itertools.product((False, True), repeat=3):
            env = {"MPE_LIVE": "1"} if env_on else {}
            b = budget if have_budget else None
            with self.subTest(argv_live=argv_live, env=env_on, budget=have_budget):
                if argv_live and env_on and have_budget:
                    auth = live.assert_live(argv_live, env, b)
                    self.assertEqual(auth.budget_sha256, sha)
                    passed += 1
                else:
                    with self.assertRaises(LiveCallRefused) as cm:
                        live.assert_live(argv_live, env, b)
                    msg = str(cm.exception)
                    if not argv_live:
                        self.assertIn("--live", msg)
                    if not env_on:
                        self.assertIn("MPE_LIVE=1", msg)
                    if not have_budget:
                        self.assertIn("budget file", msg)
        self.assertEqual(passed, 1)

    def test_mpe_live_must_be_exactly_1(self):
        path, sha = self.write_budget()
        budget = live.load_budget(path, sha)
        for value in ("true", "yes", "01", " 1", ""):
            with self.subTest(value=value):
                with self.assertRaises(LiveCallRefused):
                    live.assert_live(True, {"MPE_LIVE": value}, budget)

    def test_truthy_non_bool_argv_refused(self):
        path, sha = self.write_budget()
        budget = live.load_budget(path, sha)
        with self.assertRaises(LiveCallRefused):
            live.assert_live(1, {"MPE_LIVE": "1"}, budget)


class MakeClientTests(BudgetFileMixin, unittest.TestCase):
    def test_default_is_replay(self):
        client = live.make_client("deepseek", cassette_dir=self.dir)
        self.assertIsInstance(client, CassetteClient)

    def test_mock_mode(self):
        self.assertIsInstance(live.make_client("mock", "mock"), MockClient)

    def test_live_without_switches_refuses(self):
        with self.assertRaises(LiveCallRefused):
            live.make_client("deepseek", "live")

    def test_live_with_switches_still_refuses_without_injected_transport(self):
        path, sha = self.write_budget()
        budget = live.load_budget(path, sha)
        with self.assertRaises(LiveCallRefused):
            live.make_client("deepseek", "live", argv_live=True, env={"MPE_LIVE": "1"}, budget=budget)
        with self.assertRaises(LiveCallRefused):
            live.make_client("gemini-decision", "live", argv_live=True, env={"MPE_LIVE": "1"}, budget=budget)

    def test_unknown_provider_or_mode_refused(self):
        with self.assertRaises(ValueError):
            live.make_client("openai", cassette_dir=self.dir)
        with self.assertRaises(ValueError):
            live.make_client("deepseek", "record", cassette_dir=self.dir)


if __name__ == "__main__":
    unittest.main()
