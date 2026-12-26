"""Unit tests for pilot.pipeline, pilot.dryrun.OracleRunner, and pilot.transport."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pilot import pipeline
from pilot.dryrun import DryRunBudget, MockRankerClient, OracleRunner
from pilot.generator.spec import load_table
from pilot.manifest import ManifestError, seal_decisions as real_seal_decisions
from pilot.models.base import LiveCallRefused, Response, Usage
from pilot.models.mock import MockClient
from pilot.spend import SpendGuard, cost_micro, load_prices, to_micro
from pilot.tests import netguard
from pilot.transport import env_api_key_provider, https_post_transport

REPO_ROOT = Path(__file__).resolve().parents[2]
TEST_TABLE = REPO_ROOT / "pilot" / "tests" / "data" / "test_templates.json"
GUARD_DATA = REPO_ROOT / "pilot" / "tests" / "data" / "guard"


def setUpModule():
    netguard.block()


def _one_case_table() -> dict:
    table = load_table(TEST_TABLE)
    return {"spec_version": table["spec_version"], "templates": [table["templates"][0]]}


def _resp(model: str = "deepseek-flash", *, estimated: bool = False) -> Response:
    return Response(
        text="DECISION: PUBLISH\nEARLIEST: none\nCITED: none",
        tool_calls=(),
        returned_model=model,
        usage=Usage(cache_hit_input=100, cache_miss_input=200, output=50),
        latency_ms=1,
        status=200,
        attempts=1,
        raw_sha256="a" * 64,
        usage_estimated=estimated,
    )


class PipelineTests(unittest.TestCase):
    def test_spend_guard_exact_cost_and_usage_estimated_reservation(self):
        one_case = _one_case_table()
        prices = load_prices()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Exact usage pricing
            guard_exact = SpendGuard(DryRunBudget(max_session_cost_usd=0.25))
            resp_exact = _resp(estimated=False)
            pipeline.run_pipeline(
                one_case,
                root / "out1",
                root / "sealed1",
                reviewer_client_factory=lambda: MockClient([resp_exact]),
                ranker_client=MockRankerClient(),
                guard=guard_exact,
                runner=OracleRunner(),
                arms=("A",),
                replicates=1,
            )
            expected_micro = cost_micro("deepseek-flash", resp_exact.usage, prices)
            self.assertEqual(guard_exact.deepseek_spent_micro, expected_micro)
            self.assertEqual(guard_exact.reserved_micro, 0)

            # usage_estimated=True settles full reservation
            guard_est = SpendGuard(DryRunBudget(max_session_cost_usd=0.25))
            pipeline.run_pipeline(
                one_case,
                root / "out2",
                root / "sealed2",
                reviewer_client_factory=lambda: MockClient([_resp(estimated=True)]),
                ranker_client=MockRankerClient(),
                guard=guard_est,
                runner=OracleRunner(),
                arms=("A",),
                replicates=1,
            )
            self.assertEqual(guard_est.deepseek_spent_micro, to_micro(0.25))
            self.assertEqual(guard_est.reserved_micro, 0)

    def test_live_mode_checks_returned_model_and_still_settles_spend(self):
        one_case = _one_case_table()
        manifest = {"models": {"deepseek": "deepseek-flash", "gemini-decision": "gemini-decision-1"}}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            guard = SpendGuard(DryRunBudget(max_session_cost_usd=0.25))
            with self.assertRaises(ManifestError):
                pipeline.run_pipeline(
                    one_case,
                    root / "out",
                    root / "sealed",
                    reviewer_client_factory=lambda: MockClient([_resp(model="wrong-model")]),
                    ranker_client=MockRankerClient(),
                    guard=guard,
                    runner=OracleRunner(),
                    arms=("C",),
                    replicates=1,
                    manifest=manifest,
                    live=True,
                )
            self.assertGreater(guard.deepseek_spent_micro, 0)
            self.assertEqual(guard.reserved_micro, 0)

    def test_decisions_sealed_before_truth_loaded(self):
        one_case = _one_case_table()
        events: list[str] = []

        def _spy_seal(mpath, dpath):
            self.assertTrue(Path(dpath).is_file())
            self.assertGreater(Path(dpath).stat().st_size, 0)
            events.append("seal")
            return real_seal_decisions(mpath, dpath)

        orig_score = pipeline.score

        def _spy_score(*args, **kwargs):
            events.append("score")
            return orig_score(*args, **kwargs)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with mock.patch.object(pipeline, "seal_decisions", side_effect=_spy_seal), mock.patch.object(
                pipeline, "score", side_effect=_spy_score
            ):
                pipeline.run_pipeline(
                    one_case,
                    root / "out",
                    root / "sealed",
                    reviewer_client_factory=lambda: MockClient([_resp()]),
                    ranker_client=MockRankerClient(),
                    guard=SpendGuard(DryRunBudget()),
                    runner=OracleRunner(),
                    arms=("A",),
                    replicates=1,
                )
        self.assertEqual(events, ["seal", "score"])


class OracleRunnerAndTransportTests(unittest.TestCase):
    def test_oracle_runner_guard_replay_matches_recorded_fixtures(self):
        runner = OracleRunner()
        recorded = json.loads((GUARD_DATA / "recorded.json").read_text(encoding="utf-8"))
        for name, expected in recorded.items():
            with self.subTest(trace=name):
                stdout, code = runner.guard_replay(GUARD_DATA / f"{name}.trace")
                lines = stdout.splitlines()
                self.assertEqual(len(lines), 2)
                self.assertEqual(lines[1], expected["line2"])
                self.assertEqual(code, expected["exit"])

    def test_transport_validation_and_lazy_key_provider(self):
        with self.assertRaises(ValueError):
            https_post_transport("GET", "https://example.com/v1", {}, b"{}", 5.0)
        with self.assertRaises(ValueError):
            https_post_transport("POST", "http://example.com/v1", {}, b"{}", 5.0)
        with self.assertRaises(ValueError):
            https_post_transport("POST", "https://example.com/v1", {}, b"{}", 0.0)

        fake_env: dict[str, str] = {}
        provider = env_api_key_provider("SYNTHETIC_TEST_KEY", env=fake_env)
        with self.assertRaises(LiveCallRefused):
            provider()
        fake_env["SYNTHETIC_TEST_KEY"] = "synthetic-value"
        self.assertEqual(provider(), "synthetic-value")


if __name__ == "__main__":
    unittest.main()
