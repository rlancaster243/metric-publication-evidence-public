import dataclasses
import json
import tempfile
import unittest
from pathlib import Path

from pilot.canonical import sha256_hex
from pilot.manifest import DEFAULT_MODELS, ManifestError, check_returned_model
from pilot.models import gemini_decision as gd
from pilot.models.base import LiveCallRefused, ProviderError, Response, Usage
from pilot.models.mock import CassetteClient, MockClient, RecordingClient, cassette_path
from pilot.tests import netguard

FAKE_KEY = "AIza" + "T" * 35


def setUpModule():
    netguard.block()


QUESTIONS = {
    "faithful": {"type": "score", "instructions": "Rate faithfulness.", "criteria": {"1": "poor", "5": "exact"}},
    "verdict": {"type": "choice", "instructions": "Pick one.", "criteria": ["pass", "fail"]},
}


def ok_body():
    return json.dumps(
        {
            "answers": {
                "faithful": {"score": 4, "confidence": 0.8, "probabilities": {"4": 0.8}},
                "verdict": {"choice": "pass", "confidence": 0.9},
            },
            "usage": {
                "total_tokens": 129,
                "total_input_tokens": 120,
                "input_tokens_by_modality": [{"modality": "text", "tokens": 120}],
                "total_output_tokens": 0,
            },
            "prompt_feedback": None,
        }
    ).encode("utf-8")


class FakeTransport:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, method, url, headers, body, timeout):
        self.calls.append({"method": method, "url": url, "headers": dict(headers), "body": body, "timeout": timeout})
        reply = self.replies.pop(0)
        if isinstance(reply, BaseException):
            raise reply
        return reply


class FakeClock:
    def __init__(self):
        self.t = 0.0
        self.sleeps = []

    def clock(self):
        return self.t

    def sleep(self, s):
        self.sleeps.append(s)
        self.t += s


def client_with(transport, key=FAKE_KEY):
    clk = FakeClock()
    client = gd.GeminiDecisionClient(transport, lambda: key, sleep=clk.sleep, clock=clk.clock)
    client.register_questions(QUESTIONS)
    return client, clk


def make_request(text="Metric X rose 4%.", questions=QUESTIONS):
    return gd.build_request(text, questions, user_id="u-g", role="judge", session_id="s-g")


class MappingTests(unittest.TestCase):
    def test_request_mapping(self):
        req = make_request()
        self.assertEqual(req.provider, "gemini-decision")
        self.assertEqual(req.model, gd.MODEL)
        self.assertEqual(len(req.messages), 1)
        self.assertEqual(req.messages[0].role, "user")
        self.assertEqual(req.messages[0].content, "Metric X rose 4%.")
        self.assertEqual(req.tools, ())
        self.assertEqual(req.response_format, "decisions:" + sha256_hex(QUESTIONS))
        self.assertFalse(req.thinking_mode)
        self.assertIsNone(req.seed)

    def test_questions_change_the_request_hash(self):
        other = dict(QUESTIONS)
        other["extra"] = {"type": "choice", "instructions": "x", "criteria": ["a"]}
        self.assertNotEqual(make_request().request_sha256(), make_request(questions=other).request_sha256())

    def test_constants_match_decide_py(self):
        self.assertEqual(gd.MODEL, "gemini-decision-1")
        self.assertEqual(gd.ENDPOINT, "https://generativelanguage.googleapis.com/v1beta/decisions")
        self.assertEqual(gd.KEY_HEADER, "x-goog-api-key")
        self.assertEqual(gd.KEY_ENV_NAME, "GEMINI_API_KEY")
        self.assertEqual(gd.PRICE_PER_M_INPUT, 0.10)
        self.assertEqual(gd.TOKEN_CEILING, 50_000)
        self.assertEqual(gd.TIMEOUT_S, 30.0)
        self.assertEqual(gd.MAX_RETRIES, 4)
        self.assertEqual(gd.RETRY_STATUSES, frozenset({429, 500, 502, 503, 504}))

    def test_token_estimate_formula(self):
        text = "héllo"
        expected = int(
            (len(json.dumps(text, ensure_ascii=False)) + len(json.dumps(QUESTIONS, ensure_ascii=False))) / 3.5
        ) + 16 * len(QUESTIONS)
        self.assertEqual(gd.estimate_tokens(text, QUESTIONS), expected)

    def test_question_validation(self):
        for bad in (
            {},
            {"bad key!": {"type": "score", "instructions": "x", "criteria": []}},
            {"q1\n": {"type": "score", "instructions": "x", "criteria": []}},
            {"k": {"type": "rank", "instructions": "x", "criteria": []}},
            {"k": {"type": "score", "criteria": []}},
            {"k" * 65: {"type": "score", "instructions": "x", "criteria": []}},
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    gd.validate_questions(bad)
        too_many = {f"q{i}": {"type": "choice", "instructions": "x", "criteria": ["a"]} for i in range(1001)}
        with self.assertRaises(ValueError):
            gd.validate_questions(too_many)


class CallTests(unittest.TestCase):
    def test_transport_receives_expected_body(self):
        t = FakeTransport([(200, {}, ok_body())])
        client, _ = client_with(t)
        client.complete(make_request())
        call = t.calls[0]
        self.assertEqual(call["url"], gd.ENDPOINT)
        self.assertEqual(call["headers"]["x-goog-api-key"], FAKE_KEY)
        self.assertEqual(call["timeout"], 30.0)
        self.assertEqual(
            json.loads(call["body"].decode("utf-8")),
            {"model": "gemini-decision-1", "input": "Metric X rose 4%.", "questions": QUESTIONS},
        )

    def test_answers_parse(self):
        client, _ = client_with(FakeTransport([(200, {}, ok_body())]))
        resp = client.complete(make_request())
        parsed = json.loads(resp.text)
        self.assertEqual(parsed["answers"]["verdict"]["choice"], "pass")
        self.assertIsNone(parsed["block_reason"])
        self.assertEqual(resp.usage.cache_miss_input, 120)
        self.assertEqual(resp.usage.output, 0)
        self.assertFalse(resp.usage_estimated)
        self.assertEqual(resp.tool_calls, ())

    def test_docs_shaped_response_without_model_key(self):
        """Fails on the pre-fix code (returned_model None, usage estimated)."""
        self.assertNotIn("model", json.loads(ok_body()))
        client, _ = client_with(FakeTransport([(200, {}, ok_body())]))
        resp = client.complete(make_request())
        self.assertEqual(resp.returned_model, "gemini-decision-1")
        self.assertFalse(resp.usage_estimated)
        self.assertEqual(resp.usage.cache_miss_input, 120)
        self.assertEqual(resp.usage.output, 0)

    def test_present_model_key_is_kept(self):
        for echoed in ("other", None):
            with self.subTest(model=echoed):
                body = json.loads(ok_body())
                body["model"] = echoed
                client, _ = client_with(FakeTransport([(200, {}, json.dumps(body).encode("utf-8"))]))
                self.assertEqual(client.complete(make_request()).returned_model, echoed)

    def test_returned_model_against_manifest(self):
        self.assertEqual(gd.MODEL, DEFAULT_MODELS["gemini-decision"])
        manifest = {"models": dict(DEFAULT_MODELS)}

        def returned(body, req):
            client, _ = client_with(FakeTransport([(200, {}, body)]))
            return client.complete(req).returned_model

        check_returned_model(manifest, "gemini-decision", returned(ok_body(), make_request()))
        echo = json.loads(ok_body())
        echo["model"] = "other"
        with self.assertRaises(ManifestError):
            check_returned_model(manifest, "gemini-decision", returned(json.dumps(echo).encode("utf-8"), make_request()))
        off_pin = dataclasses.replace(make_request(), model="gemini-2.5-flash")
        with self.assertRaises(ManifestError):
            check_returned_model(manifest, "gemini-decision", returned(ok_body(), off_pin))

    def test_missing_or_malformed_usage_is_flagged_estimated(self):
        cases = {
            "absent": None,
            "null": "null",
            "empty": {},
            "missing output": {"total_input_tokens": 120},
            "missing input": {"total_output_tokens": 0},
            "null input": {"total_input_tokens": None, "total_output_tokens": 0},
            "string output": {"total_input_tokens": 120, "total_output_tokens": "0"},
            "old guessed names": {"input_tokens": 120, "output_tokens": 9},
        }
        for name, usage in cases.items():
            with self.subTest(case=name):
                body = json.loads(ok_body())
                if usage is None:
                    del body["usage"]
                elif usage == "null":
                    body["usage"] = None
                else:
                    body["usage"] = usage
                client, _ = client_with(FakeTransport([(200, {}, json.dumps(body).encode("utf-8"))]))
                resp = client.complete(make_request())
                self.assertTrue(resp.usage_estimated)
                self.assertEqual(json.loads(resp.text)["answers"]["verdict"]["choice"], "pass")
                # input falls back to decide.py's estimate for information only unless reported
                if not (isinstance(usage, dict) and usage.get("total_input_tokens") is not None):
                    self.assertEqual(resp.usage.cache_miss_input, gd.estimate_tokens("Metric X rose 4%.", QUESTIONS))

    def test_429_then_200_retries_once_with_retry_after(self):
        t = FakeTransport([(429, {"retry-after": "3"}, b""), (200, {}, ok_body())])
        client, clk = client_with(t)
        resp = client.complete(make_request())
        self.assertEqual(clk.sleeps, [3.0])
        self.assertEqual(resp.attempts, 2)
        self.assertEqual(len(t.calls), 2)

    def test_unregistered_questions_refused(self):
        client = gd.GeminiDecisionClient(FakeTransport([]), lambda: FAKE_KEY)
        with self.assertRaises(ValueError):
            client.complete(make_request())

    def test_token_ceiling_refused_before_any_call(self):
        t = FakeTransport([])
        client, _ = client_with(t)
        with self.assertRaises(ValueError):
            client.complete(make_request(text="x" * 200_000))
        self.assertEqual(t.calls, [])

    def test_default_transport_refuses(self):
        client = gd.GeminiDecisionClient(api_key_provider=lambda: FAKE_KEY)
        client.register_questions(QUESTIONS)
        with self.assertRaises(LiveCallRefused) as cm:
            client.complete(make_request())
        self.assertNotIn(FAKE_KEY, str(cm.exception))

    def test_default_key_provider_refuses(self):
        client = gd.GeminiDecisionClient(FakeTransport([(200, {}, ok_body())]))
        client.register_questions(QUESTIONS)
        with self.assertRaises(LiveCallRefused):
            client.complete(make_request())

    def test_error_echoing_key_is_redacted(self):
        t = FakeTransport([(403, {}, ("key " + FAKE_KEY + " rejected").encode())])
        client, _ = client_with(t)
        with self.assertRaises(ProviderError) as cm:
            client.complete(make_request())
        self.assertNotIn(FAKE_KEY, str(cm.exception))


class CassetteTests(unittest.TestCase):
    def test_cassette_stores_questions_and_replays(self):
        with tempfile.TemporaryDirectory() as tmp:
            live_like, _ = client_with(FakeTransport([]))
            req = make_request()
            resp = Response("{}", (), gd.MODEL, Usage(0, 10, 0), 0, 200, 1, "0" * 64)
            RecordingClient(MockClient([resp]), tmp, extra=live_like.cassette_extra).complete(req)
            data = json.loads(cassette_path(Path(tmp), req).read_text(encoding="utf-8"))
            self.assertEqual(data["questions"], QUESTIONS)
            self.assertEqual(sha256_hex(data["questions"]), req.response_format.split(":", 1)[1])
            self.assertEqual(CassetteClient(tmp).complete(req), resp)


if __name__ == "__main__":
    unittest.main()
