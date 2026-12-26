"""Offline regression tests for PREREG-2026-12-13-run7-retry-worstcase.

A response-phase transport failure (ProviderError kind "transport") is retried once at
the guarded-client level and charged its per-call worst case instead of the full session
reservation. Fakes only; the network is blocked.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from unittest import mock
from decimal import ROUND_CEILING, Decimal
from pathlib import Path

from pilot import pipeline
from pilot.dryrun import DryRunBudget
from pilot.models.base import BudgetExceeded, Message, ProviderError, RateLimited, Request, RequestNotSent, Usage
from pilot.models.mock import MockClient
from pilot.spend import SpendGuard, cost_micro, from_micro, load_prices, to_micro
from pilot.tests import netguard
from pilot.tests.test_deepseek_adapter import FakeClock, FakeTransport, make_request
from pilot.tests.test_run6_errors import _calls, _ledger, _post, _resp, _run, _session_settles


def setUpModule():
    netguard.block()


def _boom(cls: str = "TimeoutError") -> ProviderError:
    return ProviderError(f"transport error: {cls}: x", kind="transport", exc_class=cls)


PRICES = load_prices()


class _SpyGuard(SpendGuard):
    """Records the charged value of every check_in_flight; never raises or aborts itself."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.seen: list[int] = []

    def check_in_flight(self, token, charged_micro):
        self.seen.append(charged_micro)
        return super().check_in_flight(token, charged_micro)


class _RecLog:
    def __init__(self):
        self.rows = []

    def write_failed_attempt(self, ctx, req, cost_usd, failure, retry_attempt, error_class, retried=False):
        self.rows.append((failure, retry_attempt, error_class, retried))

    def note_retry(self, *a, **k):
        pass


def _worst(req: Request, guard) -> int:
    w = pipeline.worst_case_call_micro(req, PRICES, guard.price_overrides)
    assert w is not None
    return w


class WorstCaseTests(unittest.TestCase):
    def test_equals_independent_calculation(self):
        req = make_request(messages=(Message("system", "sys é"), Message("user", "héllo ✓")), max_tokens=2048)
        payload = {
            "messages": [m.to_dict() for m in req.messages],
            "tools": [t.to_dict() for t in req.tools],
            "response_format": None,
        }
        text = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        n_bytes = len(text.encode("utf-8"))
        self.assertGreater(n_bytes, len(text))  # bytes, not characters
        p = PRICES["deepseek-flash"]
        # price per million tokens x tokens / 1e6 = USD; x 1e6 = micro-USD, rounded up.
        # Independent of the module constants: 1024 base + 16 per message and per tool.
        tokens = n_bytes + 1024 + 16 * (len(req.messages) + len(req.tools))
        micro = Decimal(tokens) * Decimal(str(p["cache_miss_input_per_m"])) + Decimal(2048) * Decimal(
            str(p["output_per_m"])
        )
        self.assertEqual(
            pipeline.worst_case_call_micro(req, PRICES, None), int(micro.to_integral_value(rounding=ROUND_CEILING))
        )

    def test_grows_with_input_and_is_small(self):
        small = pipeline.worst_case_call_micro(make_request(), PRICES, None)
        big = pipeline.worst_case_call_micro(make_request(messages=(Message("user", "x" * 5000),)), PRICES, None)
        self.assertGreater(big, small)
        self.assertLess(small, to_micro(0.01))

    def test_unpriceable_or_invalid_is_none(self):
        self.assertIsNone(pipeline.worst_case_call_micro(make_request(model="no-such-model"), PRICES, None))
        # Gemini output price is null: a nonzero max_tokens cannot be priced.
        self.assertIsNone(
            pipeline.worst_case_call_micro(make_request(provider="gemini-decision", model="gemini-decision-1"), PRICES, None)
        )
        self.assertIsNone(pipeline.worst_case_call_micro(make_request(), {}, None))

    def test_non_deepseek_provider_is_none(self):
        req = make_request(provider="gemini-decision", model="gemini-decision-1", max_tokens=2048)
        self.assertIsNone(pipeline.worst_case_call_micro(req, PRICES, None))

    def test_max_tokens_below_one_is_none(self):
        for bad in (0,):  # Request itself rejects negatives and non-ints
            self.assertIsNone(pipeline.worst_case_call_micro(make_request(max_tokens=bad), PRICES, None), bad)
        self.assertIsNotNone(pipeline.worst_case_call_micro(make_request(max_tokens=1), PRICES, None))

    def test_template_allowance_counts_messages_and_tools(self):
        one = make_request(messages=(Message("user", "a"),))
        two = make_request(messages=(Message("user", "a"), Message("user", "a")))
        w1 = pipeline.worst_case_call_micro(one, PRICES, None)
        w2 = pipeline.worst_case_call_micro(two, PRICES, None)
        self.assertGreater(w2, w1)
        self.assertEqual((pipeline.TEMPLATE_BASE_TOKENS, pipeline.TEMPLATE_TOKENS_PER_ITEM), (1024, 16))

    def test_cache_hit_override_above_miss_does_not_fail_open(self):
        req = make_request()
        overrides = {"deepseek-flash": {"cache_hit_input_per_m": 1.0}}
        n_in = pipeline.TEMPLATE_BASE_TOKENS + pipeline.TEMPLATE_TOKENS_PER_ITEM * (len(req.messages) + len(req.tools))
        w = pipeline.worst_case_call_micro(req, PRICES, overrides)
        all_hit = cost_micro("deepseek-flash", Usage(cache_hit_input=n_in, cache_miss_input=0, output=req.max_tokens),
                             PRICES, overrides)
        self.assertGreaterEqual(w, all_hit)
        self.assertGreater(w, pipeline.worst_case_call_micro(req, PRICES, None))

    def test_thinking_mode_has_no_worst_case(self):
        # Reasoning tokens are not bounded by max_tokens here, so thinking mode is fail closed.
        self.assertIsNone(pipeline.worst_case_call_micro(make_request(thinking_mode=True), PRICES, None))


class TransportRaiseSiteTests(unittest.TestCase):
    SECRET = "secret-detail-xyz"

    def test_response_phase_records_class_name_only(self):
        t, clk = FakeTransport([TimeoutError(self.SECRET)]), FakeClock()
        with self.assertRaises(ProviderError) as cm:
            _post(t, clk)
        e = cm.exception
        self.assertEqual((e.kind, e.exc_class), ("transport", "TimeoutError"))
        self.assertNotIn(self.SECRET, e.exc_class)
        self.assertEqual(pipeline._error_class(e), "TimeoutError")

    def test_send_phase_exhausted_records_class_name_only(self):
        t, clk = FakeTransport([RequestNotSent(self.SECRET) for _ in range(3)]), FakeClock()
        with self.assertRaises(ProviderError) as cm:
            _post(t, clk, max_retries=2)
        e = cm.exception
        self.assertEqual((e.kind, e.exc_class), ("transport_not_sent", "RequestNotSent"))
        self.assertNotIn(self.SECRET, e.exc_class)
        self.assertEqual(pipeline._error_class(e), "RequestNotSent")


class GuardedClientTests(unittest.TestCase):
    def _client(self, script, reservation):
        mock = MockClient(script)
        return mock, pipeline._SessionGuardedClient(mock, PRICES, None, reservation, None, False)

    def test_thinking_transport_failure_charges_full_reservation_and_is_not_retried(self):
        res = to_micro(0.30)
        mock, wrapped = self._client([_boom(), _resp()], res)
        with self.assertRaises(ProviderError):
            wrapped.complete(make_request(thinking_mode=True))
        self.assertEqual(wrapped.charged_micro, res)
        self.assertEqual(len(mock.requests), 1)
        self.assertEqual(wrapped.retries, 0)

    def test_failed_attempt_rows_say_whether_retried(self):
        res = to_micro(0.30)
        req = make_request()
        w = pipeline.worst_case_call_micro(req, PRICES, None)
        cases = [
            ("thinking", make_request(thinking_mode=True), [_boom(), _resp()], res, False),
            ("headroom", req, [_boom(), _resp()], 3 * w - 1, False),
            ("retried", req, [_boom(), _resp()], res, True),
        ]
        for name, r, script, reservation, retried in cases:
            mock, wrapped = self._client(script, reservation)
            log = _RecLog()
            wrapped.bind_call_log(log, "c", "a", 0)
            try:
                wrapped.complete(r)
            except ProviderError:
                pass
            self.assertEqual(log.rows, [("transport", 0, "TimeoutError", retried)], name)
            self.assertEqual(len(mock.requests), 2 if retried else 1, name)

    def test_retry_attempt_row_says_not_retried(self):
        mock, wrapped = self._client([_boom(), _boom("IncompleteRead")], to_micro(0.30))
        log = _RecLog()
        wrapped.bind_call_log(log, "c", "a", 0)
        with self.assertRaises(ProviderError):
            wrapped.complete(make_request())
        self.assertEqual(
            log.rows, [("transport", 0, "TimeoutError", True), ("transport", 1, "IncompleteRead", False)]
        )

    def test_non_thinking_failure_is_retried_and_charged_worst_case(self):
        mock, wrapped = self._client([_boom(), _resp()], to_micro(0.30))
        req = make_request()
        wrapped.complete(req)
        w = pipeline.worst_case_call_micro(req, PRICES, None)
        self.assertEqual(len(mock.requests), 2)
        self.assertEqual(mock.requests[0], mock.requests[1])
        self.assertEqual(wrapped.charged_micro, w + cost_micro("deepseek-flash", _resp().usage, PRICES))
        self.assertEqual((wrapped.retries, wrapped.retry_error_classes), (1, ["TimeoutError"]))

    def test_only_kind_transport_is_retried(self):
        for exc in (
            ProviderError("x", kind="transport_not_sent", exc_class="URLError"),
            ProviderError("x", 500, kind="http_500"),
            ProviderError("x", kind="parse"),
            ProviderError("x", kind="key"),
            ProviderError("x"),
            RateLimited("x", 429, kind="http_429"),
            RuntimeError("x"),
        ):
            res = to_micro(0.30)
            mock, wrapped = self._client([exc, _resp()], res)
            with self.assertRaises(type(exc)):
                wrapped.complete(make_request())
            self.assertEqual(len(mock.requests), 1, exc)
            self.assertEqual(wrapped.charged_micro, res, exc)
            self.assertEqual(wrapped.retries, 0)

    def test_retry_that_would_exceed_cap_is_not_made(self):
        req = make_request()
        w = pipeline.worst_case_call_micro(req, PRICES, None)
        # Headroom: the retry plus one more worst-case call must fit (charged + 2w <= reservation).
        mock, wrapped = self._client([_boom(), _resp()], 3 * w - 1)
        with self.assertRaises(ProviderError) as cm:
            wrapped.complete(req)
        self.assertEqual(cm.exception.kind, "transport")
        self.assertEqual(len(mock.requests), 1)
        self.assertEqual(wrapped.charged_micro, w)
        self.assertFalse(wrapped.last_call_retried)

    def test_retry_made_at_exact_headroom(self):
        req = make_request()
        w = pipeline.worst_case_call_micro(req, PRICES, None)
        mock, wrapped = self._client([_boom(), _resp()], 3 * w)
        wrapped.complete(req)
        self.assertEqual(len(mock.requests), 2)
        self.assertEqual(wrapped.retries, 1)

    def test_logging_failure_never_drops_charge_or_replaces_error(self):
        class _BadLog:
            def write_failed_attempt(self, *a, **k):
                raise OSError("disk full")

            def note_retry(self, *a, **k):
                raise OSError("note failed")

        req = make_request()
        w = pipeline.worst_case_call_micro(req, PRICES, None)
        # Transport failure, retry succeeds: both the first charge and the retry's price land.
        mock, wrapped = self._client([_boom(), _resp()], to_micro(0.30))
        wrapped.bind_call_log(_BadLog(), "c", "a", 0)
        wrapped.complete(req)
        self.assertEqual(wrapped.charged_micro, w + cost_micro("deepseek-flash", _resp().usage, PRICES))
        # Retry fails with a non-transport error: the original (retry's) error propagates and
        # both charges are kept.
        res = to_micro(0.30)
        mock, wrapped = self._client([_boom(), ProviderError("x", 500, kind="http_500")], res)
        wrapped.bind_call_log(_BadLog(), "c", "a", 0)
        with self.assertRaises(ProviderError) as cm:
            wrapped.complete(req)
        self.assertEqual(cm.exception.kind, "http_500")
        self.assertEqual(wrapped.charged_micro, w + res)


class PipelineRetryTests(unittest.TestCase):
    def _go(self, scripts, *, replicates=1, reservation=0.25, **guard_kwargs):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        clients: list[MockClient] = []
        scripts = list(scripts) + [[_resp()] for _ in range(replicates - len(scripts))]

        def factory():
            c = MockClient(scripts.pop(0))
            clients.append(c)
            return c

        guard = _SpyGuard(
            DryRunBudget(max_session_cost_usd=reservation), ledger_path=root / "spend.jsonl", **guard_kwargs
        )
        summary = _run(root, factory, guard, replicates=replicates)
        rows = [json.loads(line) for line in (root / "out" / "decisions.jsonl").read_text().splitlines()]
        return root, guard, summary, rows, clients

    def _assert_ledger_balances(self, root, guard, *, priced_sessions=True):
        self.assertEqual(guard.reserved_micro, 0)
        ledger = _ledger(root)
        reserves = [r["token"] for r in ledger if r["event"] == "reserve"]
        settles = [r["token"] for r in ledger if r["event"] == "settle"]
        self.assertEqual(sorted(reserves), sorted(settles))
        self.assertEqual(len(set(settles)), len(settles))
        self.assertEqual(sum(to_micro(r["usd"]) for r in ledger if r["event"] == "settle"), guard.spent_micro)
        for c in _calls(root):
            if c.get("usage_estimated") and c.get("cost_usd") is not None:
                self.assertIn(c.get("failure"), ("transport", "error"))
        if priced_sessions:
            by_session: dict[str, int] = {}
            for c in _calls(root):
                if c["provider"] == "deepseek":
                    by_session[c["session_id"]] = by_session.get(c["session_id"], 0) + to_micro(c["cost_usd"])
            self.assertEqual(list(by_session.values()), _session_settles(root))

    def test_mid_session_failure_retried_and_succeeds(self):
        scripts = [[_resp(tool=True), _resp(tool=True), _boom("RemoteDisconnected"), _resp()]]
        root, guard, summary, rows, clients = self._go(scripts)
        self.assertEqual(summary["errored"], [])
        req = clients[0].requests[2]
        self.assertEqual(clients[0].requests[3], req)
        w = _worst(req, guard)
        priced = cost_micro("deepseek-flash", _resp().usage, PRICES)
        self.assertEqual(_session_settles(root), [3 * priced + w])
        self.assertEqual(rows[0]["retries"], 1)
        self.assertEqual(rows[0]["retry_error_classes"], ["RemoteDisconnected"])
        self.assertNotEqual(rows[0]["session_outcome"], "error")
        reviewer = [c for c in _calls(root) if c["provider"] == "deepseek"]
        self.assertEqual(len(reviewer), 4)  # 3 successful calls + the failed attempt's row
        failed = [c for c in reviewer if c.get("failure") == "transport"]
        self.assertEqual(len(failed), 1)
        f = failed[0]
        self.assertEqual((f["retry_attempt"], f["error_class"], f["cost_usd"]), (0, "RemoteDisconnected", from_micro(w)))
        self.assertTrue(f["usage_estimated"])
        self.assertIs(f["retried"], True)
        retried = [c for c in reviewer if c.get("retry_attempt") == 1]
        self.assertEqual(len(retried), 1)
        self.assertEqual(retried[0]["retry_error_class"], "RemoteDisconnected")
        self.assertNotIn("failure", retried[0])
        plain = [c for c in reviewer if "retry_attempt" not in c]
        self.assertEqual(len(plain), 2)
        for c in plain:
            for k in ("error_class", "retry_error_class", "failure"):
                self.assertNotIn(k, c)
        self._assert_ledger_balances(root, guard)

    def test_two_separate_calls_each_retried_once_in_one_session(self):
        scripts = [[_boom("TimeoutError"), _resp(tool=True), _boom("RemoteDisconnected"), _resp()]]
        root, guard, summary, rows, clients = self._go(scripts)
        self.assertEqual(summary["errored"], [])
        self.assertEqual(len(clients[0].requests), 4)
        self.assertEqual(rows[0]["retries"], 2)
        self.assertEqual(rows[0]["retry_error_classes"], ["TimeoutError", "RemoteDisconnected"])
        self.assertNotEqual(rows[0]["session_outcome"], "error")
        reviewer = [c for c in _calls(root) if c["provider"] == "deepseek"]
        self.assertEqual(len(reviewer), 4)
        failed = [c for c in reviewer if c.get("failure") == "transport"]
        self.assertEqual(len(failed), 2)
        for f, cls in zip(failed, ("TimeoutError", "RemoteDisconnected")):
            self.assertEqual(f["retry_attempt"], 0)
            self.assertEqual(f["error_class"], cls)
            self.assertIs(f["retried"], True)
        succeeded = [c for c in reviewer if c.get("failure") != "transport"]
        self.assertEqual(len(succeeded), 2)
        for s, cls in zip(succeeded, ("TimeoutError", "RemoteDisconnected")):
            self.assertEqual(s["retry_attempt"], 1)
            self.assertEqual(s["retry_error_class"], cls)
        self._assert_ledger_balances(root, guard)

    def test_first_call_failure_is_retried_too(self):
        root, guard, summary, rows, clients = self._go([[_boom(), _resp()]])
        self.assertEqual(summary["errored"], [])
        self.assertEqual(len(clients[0].requests), 2)
        self.assertEqual(rows[0]["retries"], 1)
        self.assertEqual(
            _session_settles(root),
            [cost_micro("deepseek-flash", _resp().usage, PRICES) + _worst(clients[0].requests[0], guard)],
        )
        self._assert_ledger_balances(root, guard)

    def test_no_retry_keeps_rows_unchanged(self):
        root, _guard, _s, rows, _c = self._go([[_resp(tool=True), _resp()]])
        for k in ("retries", "retry_error_classes", "error_class", "retried"):
            self.assertNotIn(k, rows[0])
        for c in _calls(root):
            for k in ("retry_attempt", "retry_error_class", "error_class", "failure"):
                self.assertNotIn(k, c)

    def test_failure_on_attempt_and_retry_errors_session_but_not_run(self):
        scripts = [
            [_resp(tool=True), _boom("TimeoutError"), _boom("IncompleteRead")],
            [_resp()],
            [_resp()],
        ]
        root, guard, summary, rows, clients = self._go(scripts, replicates=3)
        self.assertEqual(len(summary["errored"]), 1)
        self.assertFalse(guard.aborted)
        bad = rows[0]
        self.assertEqual(
            (bad["session_outcome"], bad["error"], bad["error_kind"], bad["error_class"], bad["retried"]),
            ("error", "ProviderError", "transport", "IncompleteRead", True),
        )
        self.assertEqual((bad["retries"], bad["retry_error_classes"]), (1, ["TimeoutError"]))
        self.assertEqual([r["session_outcome"] for r in rows[1:]], ["answer", "answer"])
        for r in rows[1:]:
            self.assertNotIn("error_class", r)
        w = _worst(clients[0].requests[1], guard)
        priced = cost_micro("deepseek-flash", _resp().usage, PRICES)
        self.assertEqual(_session_settles(root), [priced + 2 * w, priced, priced])
        reviewer = [c for c in _calls(root) if c["provider"] == "deepseek"]
        attempts = [c for c in reviewer if c.get("failure") == "transport"]
        self.assertEqual(
            [(a["retry_attempt"], a["error_class"]) for a in attempts], [(0, "TimeoutError"), (1, "IncompleteRead")]
        )
        self.assertEqual([a["retried"] for a in attempts], [True, False])
        self._assert_ledger_balances(root, guard)

    def test_non_transport_errors_are_not_retried_and_charge_full_reservation(self):
        for exc in (ProviderError("x", 500, kind="http_500"), ProviderError("x", kind="parse"), RuntimeError("x")):
            with self.subTest(exc=repr(exc)):
                root, guard, summary, rows, clients = self._go([[_resp(tool=True), exc], [_resp()]], replicates=3)
                self.assertEqual(len(summary["errored"]), 1)
                self.assertEqual(len(clients[0].requests), 2)
                self.assertFalse(rows[0]["retried"])
                self.assertEqual(rows[0]["error_class"], type(exc).__name__)
                priced = cost_micro("deepseek-flash", _resp().usage, PRICES)
                self.assertEqual(_session_settles(root), [to_micro(0.25) + priced, priced, priced])
                self._assert_ledger_balances(root, guard, priced_sessions=False)

    def test_retry_failing_non_transport_charges_full_reservation_after_worst_case(self):
        root, guard, summary, rows, clients = self._go(
            [[_boom(), ProviderError("x", 500, kind="http_500")], [_resp()]], replicates=3
        )
        self.assertEqual(len(summary["errored"]), 1)
        self.assertTrue(rows[0]["retried"])
        self.assertEqual((rows[0]["error_kind"], rows[0]["error_class"]), ("http_500", "ProviderError"))
        w = _worst(clients[0].requests[0], guard)
        self.assertEqual(_session_settles(root)[0], w + to_micro(0.25))
        attempts = [c for c in _calls(root) if c.get("failure") in ("transport", "error")]
        self.assertEqual([a["failure"] for a in attempts], ["transport", "error"])
        self.assertEqual([a["retry_attempt"] for a in attempts], [0, 1])
        self.assertEqual([a["cost_usd"] for a in attempts], [from_micro(w), from_micro(to_micro(0.25))])
        self._assert_ledger_balances(root, guard)

    def test_logging_failure_keeps_charge_and_original_error_class(self):
        with mock.patch.object(pipeline._CheckingCallLog, "write_failed_attempt", side_effect=OSError("disk full")):
            root, guard, summary, rows, clients = self._go(
                [[_boom(), ProviderError("x", 500, kind="http_500")], [_resp()]], replicates=3
            )
        self.assertEqual(len(summary["errored"]), 1)
        self.assertEqual((rows[0]["error"], rows[0]["error_kind"]), ("ProviderError", "http_500"))
        w = _worst(clients[0].requests[0], guard)
        self.assertEqual(_session_settles(root)[0], w + to_micro(0.25))
        self.assertEqual(guard.reserved_micro, 0)

    def test_errored_row_after_earlier_successful_retry_carries_retry_fields(self):
        scripts = [[_boom("RemoteDisconnected"), _resp(tool=True), ProviderError("x", 500, kind="http_500")], [_resp()]]
        root, guard, summary, rows, _clients = self._go(scripts, replicates=3)
        self.assertEqual(len(summary["errored"]), 1)
        bad = rows[0]
        self.assertEqual(
            (bad["session_outcome"], bad["error_kind"], bad["error_class"], bad["retried"]),
            ("error", "http_500", "ProviderError", False),
        )
        self.assertEqual((bad["retries"], bad["retry_error_classes"]), (1, ["RemoteDisconnected"]))
        self.assertNotIn("retries", rows[1])
        self._assert_ledger_balances(root, guard, priced_sessions=False)

    def test_check_in_flight_sees_failed_attempt_before_retry(self):
        _root, guard, _s, _r, clients = self._go([[_resp(tool=True), _boom(), _resp()]])
        w = _worst(clients[0].requests[1], guard)
        priced = cost_micro("deepseek-flash", _resp().usage, PRICES)
        # Checks before call 1, call 2, then the retry (which must include the failed charge).
        self.assertEqual(guard.seen[:3], [0, priced, priced + w])

    def test_retry_that_would_exceed_session_cap_fails_closed(self):
        _r0, probe_guard, _s0, _rows0, probe = self._go([[_resp()]])
        w = _worst(probe[0].requests[0], probe_guard)
        root, guard, summary, rows, clients = self._go(
            [[_boom("TimeoutError"), _resp()], [_resp()]], replicates=3, reservation=from_micro(3 * w - 1)
        )
        self.assertEqual(len(clients[0].requests), 1)
        self.assertEqual(len(summary["errored"]), 1)
        self.assertEqual(
            (rows[0]["error"], rows[0]["error_kind"], rows[0]["error_class"], rows[0]["retried"]),
            ("ProviderError", "transport", "TimeoutError", False),
        )
        self.assertFalse(guard.aborted)
        self.assertEqual(rows[1]["session_outcome"], "answer")
        self.assertEqual(_session_settles(root)[0], w)
        self._assert_ledger_balances(root, guard)

    def test_global_stop_at_retry_check_propagates(self):
        # The real SpendGuard.check_in_flight refuses the retry: external spend appears during
        # the failed call, so spent + reservations + the failed attempt's worst-case charge w
        # reaches the threshold at the retry's check (but not at the first, charge 0, check).
        holder = {}

        class _ExternalSpendClient(MockClient):
            def complete(self, req):
                g = holder["guard"]
                if not self.requests:
                    g.spent_micro = g.threshold_micro - _worst(req, g)
                return super().complete(req)

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        clients = []
        scripts = [[_boom(), _resp()], [_resp()], [_resp()]]

        def factory():
            c = _ExternalSpendClient(scripts.pop(0))
            clients.append(c)
            return c

        guard = _SpyGuard(DryRunBudget(max_session_cost_usd=0.25), ledger_path=root / "spend.jsonl")
        holder["guard"] = guard
        summary = _run(root, factory, guard, replicates=3)
        rows = [json.loads(line) for line in (root / "out" / "decisions.jsonl").read_text().splitlines()]
        w = _worst(clients[0].requests[0], guard)
        self.assertEqual(guard.seen, [0, w])  # the retry's check saw the failed attempt's charge
        self.assertTrue(guard.aborted)
        self.assertEqual(len(clients[0].requests), 1)  # the retry was not made
        self.assertEqual(rows, [])  # incomplete: no decision row
        self.assertEqual(summary["errored"], [])
        self.assertEqual(guard.reserved_micro, 0)


if __name__ == "__main__":
    unittest.main()
