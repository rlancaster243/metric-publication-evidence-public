"""Offline regression tests for PREREG-2026-12-12-run6-errors (F1, F1b, F3).

F1: a request the transport could not send (RequestNotSent, from a urllib URLError
that is not an HTTPError) is retried with the usual backoff and max_retries; a
response-phase failure is not. F1b: ProviderError.kind and the errored decision
row's error_kind. F3: calls.jsonl cost_usd equals what the spend guard charges.
Fake transports, clocks and mock clients only; the network is blocked.
"""

from __future__ import annotations

import dataclasses
import http.client
import json
import socket
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from pilot import pipeline, transport
from pilot.dryrun import DryRunBudget, MockRankerClient, OracleRunner
from pilot.generator.spec import load_table
from pilot.manifest import ManifestError
from pilot.models import gemini_decision as gd
from pilot.models.base import ProviderError, RateLimited, RequestNotSent, Response, ToolCall, Usage, post_with_retries
from pilot.models.deepseek import BACKOFF_BASE_S, MAX_RETRIES, DeepSeekClient
from pilot.models.mock import MockClient
from pilot.spend import SpendGuard, cost_micro, load_prices, to_micro
from pilot.tests import netguard
from pilot.tests import test_gemini_adapter as gemini_tests
from pilot.tests.test_deepseek_adapter import FAKE_KEY, FakeClock, FakeTransport, client_with, make_request

REPO_ROOT = Path(__file__).resolve().parents[2]
TEST_TABLE = REPO_ROOT / "pilot" / "tests" / "data" / "test_templates.json"
FINAL_TEXT = "DECISION: PUBLISH\nEARLIEST: none\nCITED: none"


def setUpModule():
    netguard.block()


def _not_sent() -> RequestNotSent:
    return RequestNotSent(f"URLError: {socket.timeout('timed out')!r}")


def _post(t: FakeTransport, clk: FakeClock, max_retries: int = 2):
    return post_with_retries(
        t, "https://example.invalid/x", {}, b"{}",
        timeout=5.0, retry_statuses=frozenset({429, 500, 502, 503, 504}), max_retries=max_retries,
        backoff_base=1.0, backoff_cap=30.0, max_retry_after=60.0,
        sleep=clk.sleep, clock=clk.clock, redactor=lambda s: s,
    )


class PostWithRetriesTests(unittest.TestCase):
    def test_not_sent_then_200_succeeds_on_attempt_two(self):
        t, clk = FakeTransport([_not_sent(), (200, {}, b"ok")]), FakeClock()
        status, _h, body, attempts, _lat = _post(t, clk)
        self.assertEqual((status, body, attempts), (200, b"ok", 2))
        self.assertEqual(clk.sleeps, [1.0])

    def test_not_sent_every_attempt_exhausts_retries(self):
        t, clk = FakeTransport([_not_sent() for _ in range(3)]), FakeClock()
        with self.assertRaises(ProviderError) as cm:
            _post(t, clk, max_retries=2)
        self.assertEqual(cm.exception.kind, "transport_not_sent")
        self.assertNotIsInstance(cm.exception, RateLimited)
        self.assertIn("transport error", str(cm.exception))
        self.assertEqual(len(t.calls), 3)
        self.assertEqual(clk.sleeps, [1.0, 2.0])

    def test_backoff_is_capped(self):
        t, clk = FakeTransport([_not_sent() for _ in range(5)] + [(200, {}, b"ok")]), FakeClock()
        post_with_retries(
            t, "https://example.invalid/x", {}, b"{}",
            timeout=5.0, retry_statuses=frozenset(), max_retries=5,
            backoff_base=1.0, backoff_cap=3.0, max_retry_after=60.0,
            sleep=clk.sleep, clock=clk.clock, redactor=lambda s: s,
        )
        self.assertEqual(clk.sleeps, [1.0, 2.0, 3.0, 3.0, 3.0])

    def test_response_phase_errors_are_not_retried(self):
        for exc in (TimeoutError("timed out"), ConnectionResetError("reset"), http.client.RemoteDisconnected("x")):
            with self.subTest(exc=type(exc).__name__):
                t, clk = FakeTransport([exc, (200, {}, b"ok")]), FakeClock()
                with self.assertRaises(ProviderError) as cm:
                    _post(t, clk)
                self.assertEqual(cm.exception.kind, "transport")
                self.assertEqual(len(t.calls), 1)
                self.assertEqual(clk.sleeps, [])

    def test_http_kinds(self):
        t, clk = FakeTransport([(400, {}, b"bad")]), FakeClock()
        with self.assertRaises(ProviderError) as cm:
            _post(t, clk)
        self.assertEqual((cm.exception.kind, cm.exception.status), ("http_400", 400))
        t, clk = FakeTransport([(503, {}, b"down")] * 3), FakeClock()
        with self.assertRaises(ProviderError) as cm:
            _post(t, clk)
        self.assertEqual(cm.exception.kind, "http_503")
        t, clk = FakeTransport([(429, {}, b"slow")] * 3), FakeClock()
        with self.assertRaises(RateLimited) as cm:
            _post(t, clk)
        self.assertEqual(cm.exception.kind, "http_429")

    def test_provider_error_signature_backward_compatible(self):
        e = ProviderError("m", 500, 1.5)
        self.assertEqual((e.status, e.retry_after, e.kind), (500, 1.5, None))
        self.assertIsNone(RateLimited("m", status=429).kind)


class DeepSeekAdapterKindTests(unittest.TestCase):
    def test_not_sent_then_ok_through_adapter(self):
        body = json.dumps({
            "model": "deepseek-flash", "choices": [{"message": {"role": "assistant", "content": "done"}}],
            "usage": {"prompt_cache_hit_tokens": 1, "prompt_cache_miss_tokens": 2, "completion_tokens": 3},
        }).encode()
        t = FakeTransport([_not_sent(), (200, {}, body)])
        client, clk = client_with(t)
        resp = client.complete(make_request())
        self.assertEqual(resp.attempts, 2)
        self.assertEqual(clk.sleeps, [BACKOFF_BASE_S])

    def test_not_sent_exhausts_adapter_max_retries(self):
        t = FakeTransport([_not_sent() for _ in range(MAX_RETRIES + 1)])
        client, _ = client_with(t)
        with self.assertRaises(ProviderError) as cm:
            client.complete(make_request())
        self.assertEqual(cm.exception.kind, "transport_not_sent")
        self.assertEqual(len(t.calls), MAX_RETRIES + 1)
        self.assertNotIn(FAKE_KEY, str(cm.exception))

    def test_not_sent_message_containing_key_is_redacted(self):
        leaky = [RequestNotSent(f"URLError: bad host for key {FAKE_KEY}") for _ in range(MAX_RETRIES + 1)]
        t, clk = FakeTransport(leaky), FakeClock()
        client = DeepSeekClient(t, lambda: FAKE_KEY, sleep=clk.sleep, clock=clk.clock)
        with self.assertRaises(ProviderError) as cm:
            client.complete(make_request())
        self.assertEqual(cm.exception.kind, "transport_not_sent")
        self.assertEqual(len(t.calls), MAX_RETRIES + 1)
        self.assertNotIn(FAKE_KEY, str(cm.exception))

    def test_unparseable_200_is_parse(self):
        client, _ = client_with(FakeTransport([(200, {}, b"not json")]))
        with self.assertRaises(ProviderError) as cm:
            client.complete(make_request())
        self.assertEqual(cm.exception.kind, "parse")

    def test_key_provider_failure_is_key(self):
        def bad_key():
            raise RuntimeError("no")

        client = DeepSeekClient(FakeTransport([]), bad_key, sleep=lambda s: None, clock=lambda: 0.0)
        with self.assertRaises(ProviderError) as cm:
            client.complete(make_request())
        self.assertEqual(cm.exception.kind, "key")


class GeminiAdapterNotSentTests(unittest.TestCase):
    def test_not_sent_then_ok_retries_once(self):
        t = FakeTransport([_not_sent(), (200, {}, gemini_tests.ok_body())])
        client, clk = gemini_tests.client_with(t)
        resp = client.complete(gemini_tests.make_request())
        self.assertEqual(resp.attempts, 2)
        self.assertEqual(len(t.calls), 2)
        self.assertEqual(clk.sleeps, [gd.BACKOFF_BASE_S])


class _FakeHTTPResponse:
    status = 200
    headers: dict = {}

    def read(self):
        return b"ok"

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class HttpsTransportTests(unittest.TestCase):
    def _call(self, side_effect):
        with mock.patch.object(transport._NO_REDIRECT_OPENER, "open", side_effect=side_effect):
            return transport.https_post_transport("POST", "https://example.invalid/x", {"A": "b"}, b"{}", 5.0)

    def test_urlerror_is_request_not_sent(self):
        with self.assertRaises(RequestNotSent) as cm:
            self._call(urllib.error.URLError(socket.timeout("timed out")))
        self.assertEqual(str(cm.exception), "URLError: " + repr(socket.timeout("timed out")))
        self.assertIsNone(cm.exception.__cause__)

    def test_response_phase_timeout_propagates_raw(self):
        with self.assertRaises(TimeoutError) as cm:
            self._call(TimeoutError("read timed out"))
        self.assertNotIsInstance(cm.exception, RequestNotSent)

    def test_http_error_still_returned_as_tuple(self):
        err = urllib.error.HTTPError("https://example.invalid/x", 503, "down", {"Retry-After": "2"}, None)
        status, headers, _body = self._call(err)
        self.assertEqual((status, headers), (503, {"Retry-After": "2"}))

    def test_success(self):
        self.assertEqual(self._call(lambda *a, **k: _FakeHTTPResponse()), (200, {}, b"ok"))


def _one_case_table() -> dict:
    table = load_table(TEST_TABLE)
    return {"spec_version": table["spec_version"], "templates": [table["templates"][0]]}


def _resp(*, tool: bool = False, estimated: bool = False, out: int = 50) -> Response:
    calls = (ToolCall("call-1", "no_such_tool", json.dumps({})),) if tool else ()
    return Response(
        text="" if tool else FINAL_TEXT, tool_calls=calls, returned_model="deepseek-flash",
        usage=Usage(cache_hit_input=100, cache_miss_input=200, output=out), latency_ms=1, status=200,
        attempts=1, raw_sha256="a" * 64, usage_estimated=estimated,
    )


def _run(root: Path, factory, guard: SpendGuard, replicates: int = 1):
    return pipeline.run_pipeline(
        _one_case_table(), root / "out", root / "sealed",
        reviewer_client_factory=factory, ranker_client=MockRankerClient(), guard=guard,
        runner=OracleRunner(), arms=("A",), replicates=replicates,
    )


def _ledger(root: Path) -> list[dict]:
    return [json.loads(line) for line in (root / "spend.jsonl").read_text().splitlines()]


def _session_settles(root: Path) -> list[int]:
    """Settle micro of each reviewer session, in run order.

    Ranking runs first with one reservation per ranker call, so the reviewer
    sessions' reservations are the ones after those.
    """
    rows = _ledger(root)
    n_rank = sum(1 for c in _calls(root) if c["provider"] != "deepseek")
    session_tokens = [r["token"] for r in rows if r["event"] == "reserve"][n_rank:]
    by_token = {r["token"]: to_micro(r["usd"]) for r in rows if r["event"] == "settle"}
    return [by_token[t] for t in session_tokens]


def _calls(root: Path) -> list[dict]:
    return [json.loads(line) for line in (root / "out" / "calls.jsonl").read_text().splitlines()]


class PipelineErroredKindTests(unittest.TestCase):
    def test_transport_failure_mid_session_records_kind_and_charges_worst_case(self):
        # Run 7 rule (PREREG-2026-12-13): a response-phase transport failure is retried once
        # and charged its per-call worst case, not the full reservation. The session still
        # errors when the retry fails too, so the retry here fails as well.
        prices = load_prices()
        earlier = cost_micro("deepseek-flash", _resp(tool=True).usage, prices)
        boom = ProviderError("transport error: TimeoutError: read timed out", kind="transport", exc_class="TimeoutError")
        boom2 = ProviderError("transport error: TimeoutError: read timed out", kind="transport", exc_class="TimeoutError")
        scripts = [[_resp(tool=True), _resp(tool=True), boom, boom2], [_resp()], [_resp()]]
        clients = []

        def factory():
            clients.append(MockClient(scripts.pop(0)))
            return clients[-1]

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            guard = SpendGuard(DryRunBudget(max_session_cost_usd=0.25), ledger_path=root / "spend.jsonl")
            summary = _run(root, factory, guard, replicates=3)
            self.assertEqual(len(summary["errored"]), 1)
            rows = [json.loads(line) for line in (root / "out" / "decisions.jsonl").read_text().splitlines()]
            bad = rows[0]
            self.assertEqual(
                (bad["session_outcome"], bad["error"], bad["error_kind"]), ("error", "ProviderError", "transport")
            )
            self.assertNotIn("error_kind", rows[1])
            worst = pipeline.worst_case_call_micro(clients[0].requests[2], prices, guard.price_overrides)
            self.assertLess(worst, to_micro(0.25))
            settles = _session_settles(root)
            self.assertEqual(settles[0], 2 * earlier + 2 * worst)
            self.assertEqual(guard.reserved_micro, 0)

    def test_non_transport_failure_mid_session_still_charges_reservation(self):
        # The old assertion (full reservation, session errors) still holds for any failure
        # that is not kind "transport": it is not retried.
        prices = load_prices()
        earlier = cost_micro("deepseek-flash", _resp(tool=True).usage, prices)
        boom = ProviderError("http 500", 500, kind="http_500")
        scripts = [[_resp(tool=True), _resp(tool=True), boom], [_resp()], [_resp()]]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            guard = SpendGuard(DryRunBudget(max_session_cost_usd=0.25), ledger_path=root / "spend.jsonl")
            summary = _run(root, lambda: MockClient(scripts.pop(0)), guard, replicates=3)
            self.assertEqual(len(summary["errored"]), 1)
            rows = [json.loads(line) for line in (root / "out" / "decisions.jsonl").read_text().splitlines()]
            self.assertEqual((rows[0]["session_outcome"], rows[0]["error_kind"]), ("error", "http_500"))
            self.assertEqual(_session_settles(root)[0], to_micro(0.25) + 2 * earlier)
            self.assertEqual(guard.reserved_micro, 0)

    def test_non_provider_error_kind_is_other(self):
        self.assertEqual(pipeline._errored_row("c", "A", 0, RuntimeError("x"))["error_kind"], "other")
        self.assertEqual(pipeline._errored_row("c", "A", 0, ProviderError("x"))["error_kind"], "other")
        odd = ProviderError("x", kind="provider said: secret text")
        self.assertEqual(pipeline._errored_row("c", "A", 0, odd)["error_kind"], "other")
        for kind in ("transport_not_sent", "transport", "http_400", "http_503", "parse", "key"):
            row = pipeline._errored_row("c", "A", 0, ProviderError("x", kind=kind))
            self.assertEqual(row["error_kind"], kind)

    def test_not_sent_once_then_success_is_not_errored(self):
        body = json.dumps({
            "model": "deepseek-flash", "choices": [{"message": {"role": "assistant", "content": FINAL_TEXT}}],
            "usage": {"prompt_cache_hit_tokens": 100, "prompt_cache_miss_tokens": 200, "completion_tokens": 50},
        }).encode()

        def factory():
            clk = FakeClock()
            t = FakeTransport([_not_sent(), (200, {}, body)])
            return DeepSeekClient(t, lambda: FAKE_KEY, sleep=clk.sleep, clock=clk.clock)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            guard = SpendGuard(DryRunBudget(max_session_cost_usd=0.25), ledger_path=root / "spend.jsonl")
            summary = _run(root, factory, guard)
            self.assertEqual(summary["errored"], [])
            rows = [json.loads(line) for line in (root / "out" / "decisions.jsonl").read_text().splitlines()]
            self.assertEqual([r["session_outcome"] for r in rows], ["answer"])
            reviewer = [c for c in _calls(root) if c["provider"] == "deepseek"]
            self.assertEqual([c["attempts"] for c in reviewer], [2])
            # Not billed twice: the session settles one call's exact cost.
            self.assertEqual(_session_settles(root), [cost_micro("deepseek-flash", _resp().usage, load_prices())])


class CallCostTests(unittest.TestCase):
    def test_cost_usd_sums_to_session_settle(self):
        scripts = [[_resp(tool=True, out=7), _resp(tool=True, out=1234), _resp(out=99)], [_resp(out=3)]]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            guard = SpendGuard(DryRunBudget(max_session_cost_usd=0.25), ledger_path=root / "spend.jsonl")
            _run(root, lambda: MockClient(scripts.pop(0)), guard, replicates=1)
            settles = _session_settles(root)
            reviewer = [c for c in _calls(root) if c["provider"] == "deepseek"]
            self.assertEqual(len(reviewer), 3)
            self.assertTrue(all(c["cost_usd"] is not None for c in reviewer))
            self.assertEqual(sum(to_micro(c["cost_usd"]) for c in reviewer), settles[0])

    def test_usage_estimated_row_has_null_cost(self):
        scripts = [[_resp(tool=True), _resp(estimated=True)]]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            guard = SpendGuard(DryRunBudget(max_session_cost_usd=0.25), ledger_path=root / "spend.jsonl")
            _run(root, lambda: MockClient(scripts.pop(0)), guard)
            reviewer = [c for c in _calls(root) if c["provider"] == "deepseek"]
            self.assertEqual([c["usage_estimated"] for c in reviewer], [False, True])
            self.assertIsNotNone(reviewer[0]["cost_usd"])
            self.assertIsNone(reviewer[1]["cost_usd"])

    def test_ranker_cost_usd_equals_per_call_settle(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            guard = SpendGuard(DryRunBudget(max_session_cost_usd=0.25), ledger_path=root / "spend.jsonl")
            _run(root, lambda: MockClient([_resp()]), guard)
            ranker = [c for c in _calls(root) if c["provider"] == "gemini-decision"]
            self.assertGreater(len(ranker), 0)
            rows = _ledger(root)
            # Ranking runs first, one reserve/settle per ranker call, in call order.
            tokens = [r["token"] for r in rows if r["event"] == "reserve"][: len(ranker)]
            by_token = {r["token"]: to_micro(r["usd"]) for r in rows if r["event"] == "settle"}
            self.assertTrue(all(c["cost_usd"] is not None for c in ranker))
            self.assertEqual([to_micro(c["cost_usd"]) for c in ranker], [by_token[t] for t in tokens])

    def test_returned_model_mismatch_row_carries_cost(self):
        manifest = {"models": {"deepseek": "deepseek-flash", "gemini-decision": "gemini-decision-1"}}
        wrong = dataclasses.replace(_resp(), returned_model="wrong-model")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            guard = SpendGuard(DryRunBudget(max_session_cost_usd=0.25), ledger_path=root / "spend.jsonl")
            with self.assertRaises(ManifestError):
                pipeline.run_pipeline(
                    _one_case_table(), root / "out", root / "sealed",
                    reviewer_client_factory=lambda: MockClient([wrong]), ranker_client=MockRankerClient(),
                    guard=guard, runner=OracleRunner(), arms=("C",), replicates=1, manifest=manifest, live=True,
                )
            reviewer = [c for c in _calls(root) if c["provider"] == "deepseek"]
            self.assertEqual(len(reviewer), 1)
            self.assertEqual(reviewer[0]["failure"], pipeline.RETURNED_MODEL_MISMATCH)
            expected = cost_micro("deepseek-flash", wrong.usage, load_prices())
            self.assertIsNotNone(reviewer[0]["cost_usd"])
            self.assertEqual(to_micro(reviewer[0]["cost_usd"]), expected)
            # The row's cost is what the ledger settled for this session's reservation.
            self.assertEqual(_session_settles(root), [expected])

    def test_unknown_price_leaves_cost_null_and_explicit_cost_is_kept(self):
        log = pipeline._CheckingCallLog(mock.Mock(path=None, run_id=None, overrides_sha256=None), None, False,
                                        prices=load_prices(), overrides=None)
        req = mock.Mock(model="no-such-model")
        self.assertIsNone(log._cost_usd(req, _resp()))
        captured = []
        log._inner.write = lambda ctx, rq, rs, cost, failure: captured.append(cost) or {}
        log.write(None, req, _resp(), 0.5)
        log.write(None, req, _resp(), None)
        self.assertEqual(captured, [0.5, None])


if __name__ == "__main__":
    unittest.main()
