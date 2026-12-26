import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from pilot.canonical import canonical_bytes
from pilot.models import deepseek, gemini_decision
from pilot.models.base import CassetteMiss, Message, Request, Response, Usage
from pilot.models.mock import CassetteClient, MockClient, RecordingClient, cassette_path
from pilot.tests import netguard

DATA = Path(__file__).resolve().parent / "data" / "cassettes"
GOLDEN_SHA = "5daa6844e8d62af4d85d17015a9f181b086d05de311ae172b1ef2d8cc8a2d990"


def setUpModule():
    netguard.block()


def golden_request(**over):
    base = dict(
        provider="mock",
        model="mock-1",
        messages=(Message("system", "n\nx"), Message("user", "ping")),
        tools=(),
        temperature=0.0,
        seed=None,
        max_tokens=16,
        thinking_mode=False,
        response_format=None,
        user_id="u-golden",
        role="reviewer",
        session_id="s-golden",
    )
    base.update(over)
    return Request(**base)


def make_response(text="pong"):
    return Response(
        text=text,
        tool_calls=(),
        returned_model="mock-1",
        usage=Usage(0, 5, 1),
        latency_ms=0,
        status=200,
        attempts=1,
        raw_sha256="0" * 64,
    )


def _fail(*_a, **_k):
    raise AssertionError("a live client or transport was called during replay")


class NoLiveMixin:
    """Patch every live entry point to fail the test if replay ever reaches one."""

    def setUp(self):
        patches = [
            mock.patch.object(deepseek.DeepSeekClient, "complete", _fail),
            mock.patch.object(deepseek.DeepSeekClient, "__init__", _fail),
            mock.patch.object(gemini_decision.GeminiDecisionClient, "complete", _fail),
            mock.patch.object(gemini_decision.GeminiDecisionClient, "__init__", _fail),
            mock.patch.object(deepseek, "refusing_transport", _fail),
            mock.patch.object(gemini_decision, "refusing_transport", _fail),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)


class GoldenCassetteTests(NoLiveMixin, unittest.TestCase):
    def test_golden_request_hash_is_stable(self):
        self.assertEqual(golden_request().request_sha256(), GOLDEN_SHA)
        self.assertTrue((DATA / f"{GOLDEN_SHA}.json").is_file())

    def test_hit_returns_stored_response(self):
        resp = CassetteClient(DATA).complete(golden_request())
        self.assertEqual(resp.text, "pong")
        self.assertEqual(resp.usage, Usage(0, 5, 1))
        self.assertEqual(resp.returned_model, "mock-1")
        self.assertEqual(resp.attempts, 1)

    def test_role_and_session_do_not_affect_replay(self):
        resp = CassetteClient(DATA).complete(golden_request(role="other", session_id="s-x"))
        self.assertEqual(resp.text, "pong")

    def test_miss_raises(self):
        with self.assertRaises(CassetteMiss):
            CassetteClient(DATA).complete(golden_request(user_id="u-unknown"))


class StrictMatchTests(NoLiveMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def _plant(self, req, stored_request):
        path = cassette_path(self.dir, req)
        path.write_bytes(canonical_bytes({"request": stored_request, "response": make_response().to_dict()}))

    def test_stored_request_differing_in_user_id_raises(self):
        req = golden_request()
        self._plant(req, replace(req, user_id="u-other").canonical())
        with self.assertRaises(CassetteMiss):
            CassetteClient(self.dir).complete(req)

    def test_stored_request_differing_in_max_tokens_raises(self):
        req = golden_request()
        self._plant(req, replace(req, max_tokens=17).canonical())
        with self.assertRaises(CassetteMiss):
            CassetteClient(self.dir).complete(req)

    def test_malformed_cassette_raises_miss(self):
        req = golden_request()
        cassette_path(self.dir, req).write_text("{not json", encoding="utf-8")
        with self.assertRaises(CassetteMiss):
            CassetteClient(self.dir).complete(req)

    def test_missing_dir_raises_miss(self):
        with self.assertRaises(CassetteMiss):
            CassetteClient(self.dir / "absent").complete(golden_request())


class RecordingTests(NoLiveMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_record_then_replay_round_trip(self):
        req = golden_request(user_id="u-rec")
        inner = MockClient([make_response("recorded")])
        resp = RecordingClient(inner, self.dir).complete(req)
        self.assertEqual(resp.text, "recorded")
        self.assertEqual(inner.requests, [req])
        data = json.loads(cassette_path(self.dir, req).read_text(encoding="utf-8"))
        self.assertEqual(data["request"], req.canonical())
        self.assertEqual(CassetteClient(self.dir).complete(req), resp)

    def test_recorded_bytes_match_golden_format(self):
        req = golden_request()
        stored = json.loads((DATA / f"{GOLDEN_SHA}.json").read_text(encoding="utf-8"))
        inner = MockClient([Response.from_dict(stored["response"])])
        RecordingClient(inner, self.dir).complete(req)
        self.assertEqual(cassette_path(self.dir, req).read_bytes(), (DATA / f"{GOLDEN_SHA}.json").read_bytes())

    def test_existing_different_cassette_not_overwritten(self):
        req = golden_request(user_id="u-rec2")
        RecordingClient(MockClient([make_response("a")]), self.dir).complete(req)
        with self.assertRaises(FileExistsError):
            RecordingClient(MockClient([make_response("b")]), self.dir).complete(req)
        self.assertEqual(CassetteClient(self.dir).complete(req).text, "a")

    def test_extra_keys_stored_and_reserved_keys_refused(self):
        req = golden_request(user_id="u-rec3")
        RecordingClient(MockClient([make_response()]), self.dir, extra=lambda r: {"questions": {"q": 1}}).complete(req)
        data = json.loads(cassette_path(self.dir, req).read_text(encoding="utf-8"))
        self.assertEqual(data["questions"], {"q": 1})
        with self.assertRaises(ValueError):
            RecordingClient(
                MockClient([make_response()]), self.dir, extra=lambda r: {"request": {}}
            ).complete(golden_request(user_id="u-rec4"))


class MockClientTests(unittest.TestCase):
    def test_response_round_trip_keeps_usage_estimated(self):
        est = Response("t", (), "m", Usage(0, 0, 0), 1, 200, 1, "0" * 64, usage_estimated=True)
        self.assertTrue(Response.from_dict(est.to_dict()).usage_estimated)
        self.assertFalse(Response.from_dict(make_response().to_dict()).usage_estimated)
        legacy = make_response().to_dict()
        del legacy["usage_estimated"]  # a cassette written before the field existed
        self.assertFalse(Response.from_dict(legacy).usage_estimated)

    def test_scripted_order_and_exceptions(self):
        boom = RuntimeError("scripted")
        client = MockClient([make_response("one"), boom, make_response("two")])
        self.assertEqual(client.complete(golden_request()).text, "one")
        with self.assertRaises(RuntimeError):
            client.complete(golden_request())
        self.assertEqual(client.complete(golden_request()).text, "two")
        with self.assertRaises(IndexError):
            client.complete(golden_request())
        self.assertEqual(len(client.requests), 4)


if __name__ == "__main__":
    unittest.main()
