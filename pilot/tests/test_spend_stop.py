"""Offline tests for the mid-session spend stop (PIPE-4), errored-session rows and
ledger/call-log agreement on a returned-model mismatch. Mock clients only; the
network is blocked by pilot.tests.netguard."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from pilot import pipeline, score
from pilot.dryrun import DryRunBudget, MockRankerClient, OracleRunner
from pilot.generator.spec import load_table
from pilot.manifest import ManifestError
from pilot.models.base import BudgetExceeded, LiveCallRefused, Response, ToolCall, Usage
from pilot.models.mock import MockClient
from pilot.spend import SpendGuard, to_micro
from pilot.tests import netguard
from pilot.tools.specs import STEP_CAP, TOKEN_CAP

REPO_ROOT = Path(__file__).resolve().parents[2]
TEST_TABLE = REPO_ROOT / "pilot" / "tests" / "data" / "test_templates.json"
MANIFEST = {"models": {"deepseek": "deepseek-flash", "gemini-decision": "gemini-decision-1"}}


def setUpModule():
    netguard.block()


def _one_case_table() -> dict:
    table = load_table(TEST_TABLE)
    return {"spec_version": table["spec_version"], "templates": [table["templates"][0]]}


def _resp(*, model: str = "deepseek-flash", estimated: bool = False, tool: bool = False) -> Response:
    # An unknown tool name returns an error string without touching the bundle.
    calls = (ToolCall("call-1", "no_such_tool", json.dumps({})),) if tool else ()
    return Response(
        text="" if tool else "DECISION: PUBLISH\nEARLIEST: none\nCITED: none",
        tool_calls=calls,
        returned_model=model,
        usage=Usage(cache_hit_input=100, cache_miss_input=200, output=50),
        latency_ms=1,
        status=200,
        attempts=1,
        raw_sha256="a" * 64,
        usage_estimated=estimated,
    )


def _run(root: Path, factory, guard: SpendGuard, arms=("A",), replicates=1, **kw):
    return pipeline.run_pipeline(
        _one_case_table(),
        root / "out",
        root / "sealed",
        reviewer_client_factory=factory,
        ranker_client=MockRankerClient(),
        guard=guard,
        runner=OracleRunner(),
        arms=arms,
        replicates=replicates,
        **kw,
    )


class GuardInFlightTests(unittest.TestCase):
    def test_charges_reaching_reservation_stop_and_abort(self):
        guard = SpendGuard(DryRunBudget(max_session_cost_usd=0.25))
        token = guard.reserve_micro(to_micro(0.25), "deepseek")
        guard.check_in_flight(token, 0)
        guard.check_in_flight(token, to_micro(0.25) - 1)
        with self.assertRaises(BudgetExceeded):
            guard.check_in_flight(token, to_micro(0.25))
        self.assertTrue(guard.aborted)
        # The reservation is still open and settles normally.
        guard.settle_micro(token, to_micro(0.25))
        self.assertEqual(guard.reserved_micro, 0)
        self.assertEqual(guard.spent_micro, to_micro(0.25))

    def test_global_abort_crossing_stops_session(self):
        guard = SpendGuard(DryRunBudget(abort_usd=1.0, max_session_cost_usd=0.5))
        token = guard.reserve_micro(to_micro(0.5), "deepseek")
        other = guard.reserve_micro(to_micro(0.5), "deepseek")
        guard.settle_micro(other, to_micro(0.5))
        guard.check_in_flight(token, to_micro(0.4))
        guard.spent_micro += to_micro(0.1)  # external spend reaches the abort line
        with self.assertRaises(BudgetExceeded):
            guard.check_in_flight(token, to_micro(0.4))
        self.assertTrue(guard.aborted)

    def test_aborted_guard_stops_in_flight_session(self):
        guard = SpendGuard(DryRunBudget())
        token = guard.reserve_micro(guard.max_session_cost_micro, "deepseek")
        guard.aborted = True
        with self.assertRaises(BudgetExceeded):
            guard.check_in_flight(token, 0)

    def test_gemini_cap_is_checked(self):
        guard = SpendGuard(DryRunBudget(gemini_cap_usd=0.5, max_session_cost_usd=0.5))
        token = guard.reserve_micro(to_micro(0.5), "gemini-decision")
        guard.check_in_flight(token, to_micro(0.5) - 1)
        with self.assertRaises(BudgetExceeded):
            guard.check_in_flight(token, to_micro(0.5))


class MidSessionStopPipelineTests(unittest.TestCase):
    def test_estimated_usage_stops_before_next_call_and_aborts_later_sessions(self):
        clients: list[MockClient] = []

        def factory():
            # First call: a tool call with estimated usage (charged the full reservation);
            # the second call must never be made.
            client = MockClient([_resp(estimated=True, tool=True), _resp()])
            clients.append(client)
            return client

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            guard = SpendGuard(DryRunBudget(max_session_cost_usd=0.25), ledger_path=root / "spend.jsonl")
            summary = _run(root, factory, guard, arms=("A", "B"))
            self.assertTrue(guard.aborted)
            self.assertEqual(guard.reserved_micro, 0)
            self.assertEqual(guard.deepseek_spent_micro, to_micro(0.25))
            self.assertEqual(len(clients), 1)
            self.assertEqual(len(clients[0]._script), 1)  # the answer response was never requested
            self.assertEqual(len(summary["incomplete"]), 2)
            self.assertTrue(summary["incomplete"][0].endswith(":A:0"))
            self.assertTrue(summary["incomplete"][1].endswith(":B:0"))
            self.assertIsNone(summary["score"])
            self.assertEqual(summary["decisions"], 0)
            events = [json.loads(l)["event"] for l in (root / "spend.jsonl").read_text().splitlines()]
            # The stop is logged, then the stopped session's reservation is settled.
            self.assertEqual(events[-2:], ["refuse", "settle"])

    def test_spend_guard_blocks_the_final_turn_at_the_cap(self):
        # AMD-2026-12-12: the one final turn after the budget binds is a paid call
        # like any other; check_in_flight runs before it.
        clients: list[MockClient] = []
        binding = Response(
            text="",
            tool_calls=tuple(
                ToolCall(f"call-{i}", "no_such_tool", json.dumps({})) for i in range(STEP_CAP)
            ),
            returned_model="deepseek-flash",
            usage=Usage(cache_hit_input=100, cache_miss_input=200, output=50),
            latency_ms=1,
            status=200,
            attempts=1,
            raw_sha256="a" * 64,
            usage_estimated=True,
        )

        def factory():
            # One response with STEP_CAP parallel calls reaches the step cap and is charged
            # the full reservation; the final-turn answer must never be requested.
            client = MockClient([binding, _resp()])
            clients.append(client)
            return client

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            guard = SpendGuard(DryRunBudget(max_session_cost_usd=0.25), ledger_path=root / "spend.jsonl")
            summary = _run(root, factory, guard)
            self.assertTrue(guard.aborted)
            self.assertEqual(guard.reserved_micro, 0)
            self.assertEqual(guard.deepseek_spent_micro, to_micro(0.25))
            self.assertEqual(len(clients), 1)
            self.assertEqual(len(clients[0].requests), 1)
            self.assertEqual(len(clients[0]._script), 1)
            self.assertEqual(len(summary["incomplete"]), 1)
            self.assertEqual(summary["decisions"], 0)
            events = [json.loads(l)["event"] for l in (root / "spend.jsonl").read_text().splitlines()]
            self.assertEqual(events[-2:], ["refuse", "settle"])


class ErroredSessionTests(unittest.TestCase):
    def test_one_errored_session_is_recorded_and_run_continues(self):
        scripts = [[RuntimeError("boom")], [_resp()], [_resp()]]

        def factory():
            return MockClient(scripts.pop(0))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            guard = SpendGuard(DryRunBudget(max_session_cost_usd=0.25))
            summary = _run(root, factory, guard, replicates=3)
            self.assertEqual(summary["incomplete"], [])
            self.assertEqual(len(summary["errored"]), 1)
            self.assertTrue(summary["errored"][0].endswith(":A:0"))
            rows = score.load_decisions(root / "out" / "decisions.jsonl")
            self.assertEqual(len(rows), 3)
            bad = rows[0]
            self.assertEqual((bad["arm"], bad["replicate"]), ("A", 0))
            self.assertEqual(bad["session_outcome"], score.SESSION_ERROR)
            self.assertEqual(bad["label"], score.ESCALATE)
            self.assertEqual(bad["error"], "RuntimeError")
            self.assertEqual(bad["reviewer_session_outcome"], score.SESSION_ERROR)
            self.assertEqual([r["session_outcome"] for r in rows[1:]], ["answer", "answer"])
            self.assertEqual([r["reviewer_session_outcome"] for r in rows[1:]], ["answer", "answer"])
            self.assertEqual(summary["score"]["arms"]["A"]["errored_replicates"], 1)
            # The failed call was charged the full reservation and settled.
            self.assertEqual(guard.reserved_micro, 0)
            self.assertGreaterEqual(guard.deepseek_spent_micro, to_micro(0.25))
            self.assertFalse(guard.aborted)

    def test_errored_row_never_scores_as_correct(self):
        truth = {"expected_decision": "HOLD", "stratum": "numeric", "diagnostic_ids": ["D1"]}
        row = {
            "label": score.ESCALATE, "earliest_diagnostic_id": "D1", "evidence_tokens": 0,
            "budget_tokens": TOKEN_CAP, "session_outcome": score.SESSION_ERROR,
        }
        self.assertEqual(score.q_value(row, truth), 0)
        self.assertEqual(score.q_value(dict(row, label="PUBLISH"), dict(truth, expected_decision="PUBLISH")), 0)

    def test_safety_and_spend_errors_still_abort_the_run(self):
        for exc in (LiveCallRefused("no key"), ManifestError("seal")):
            with self.subTest(exc=type(exc).__name__):
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    guard = SpendGuard(DryRunBudget(max_session_cost_usd=0.25))
                    with self.assertRaises(type(exc)):
                        _run(root, lambda e=exc: MockClient([e]), guard)
                    self.assertEqual(guard.reserved_micro, 0)
                    self.assertFalse((root / "out" / "decisions.jsonl").exists())


class ReturnedModelMismatchTests(unittest.TestCase):
    def test_paid_mismatching_call_is_in_ledger_and_call_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            guard = SpendGuard(DryRunBudget(max_session_cost_usd=0.25), ledger_path=root / "spend.jsonl")
            with self.assertRaises(ManifestError):
                _run(root, lambda: MockClient([_resp(model="wrong-model")]), guard, arms=("C",), manifest=MANIFEST, live=True)
            self.assertEqual(guard.reserved_micro, 0)
            calls = [json.loads(l) for l in (root / "out" / "calls.jsonl").read_text().splitlines()]
            reviewer = [c for c in calls if c["role"] == "reviewer"]
            self.assertEqual(len(reviewer), 1)
            self.assertEqual(reviewer[0]["returned_model"], "wrong-model")
            self.assertEqual(reviewer[0]["failure"], pipeline.RETURNED_MODEL_MISMATCH)
            self.assertTrue(all("failure" not in c for c in calls if c["role"] != "reviewer"))
            ledger = [json.loads(l) for l in (root / "spend.jsonl").read_text().splitlines()]
            reserves = [e["token"] for e in ledger if e["event"] == "reserve"]
            settles = [e["token"] for e in ledger if e["event"] == "settle"]
            self.assertEqual(sorted(reserves), sorted(settles))
            self.assertGreater(ledger[-1]["usd"], 0)
            self.assertEqual(ledger[-1]["event"], "settle")
            self.assertGreater(guard.deepseek_spent_micro, 0)

    def test_matching_model_rows_have_no_failure_field(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            guard = SpendGuard(DryRunBudget(max_session_cost_usd=0.25))
            _run(root, lambda: MockClient([_resp()]), guard, arms=("C",), manifest=MANIFEST, live=True)
            for line in (root / "out" / "calls.jsonl").read_text().splitlines():
                self.assertNotIn("failure", json.loads(line))


if __name__ == "__main__":
    unittest.main()
