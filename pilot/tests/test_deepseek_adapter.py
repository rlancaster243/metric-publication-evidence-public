import json
import unittest

from pilot.models.base import LiveCallRefused, Message, ProviderError, RateLimited, Request, ToolCall, ToolSpec
from pilot.models.deepseek import DEEPSEEK_API, DeepSeekClient, build_body
from pilot.tests import netguard

FAKE_KEY = "sk-test" + "Q" * 24
FAKE_KEY_ODD = "sk-test-not-pattern-shaped"


def setUpModule():
    netguard.block()


def make_request(**over):
    base = dict(
        provider="deepseek",
        model="deepseek-flash",
        messages=(
            Message("system", "nonce\nbe terse"),
            Message("user", "count rows"),
            Message("assistant", "", tool_calls=(ToolCall("c1", "count", '{"table":"t"}'),)),
            Message("tool", "42", tool_call_id="c1"),
        ),
        tools=(ToolSpec("count", "Count rows.", '{"type":"object","properties":{"table":{"type":"string"}}}'),),
        temperature=0.0,
        seed=None,
        max_tokens=256,
        thinking_mode=False,
        response_format=None,
        user_id="u-1",
        role="reviewer",
        session_id="s-1",
    )
    base.update(over)
    return Request(**base)


def ok_body(**over):
    body = {
        "model": "deepseek-flash-returned",
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": "done",
                    "tool_calls": [
                        {"id": "c2", "type": "function", "function": {"name": "count", "arguments": '{"table":"u"}'}}
                    ],
                }
            }
        ],
        "usage": {"prompt_cache_hit_tokens": 10, "prompt_cache_miss_tokens": 20, "completion_tokens": 5},
    }
    body.update(over)
    return json.dumps(body).encode("utf-8")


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


def client_with(transport, key=FAKE_KEY, clk=None):
    clk = clk or FakeClock()
    return DeepSeekClient(transport, lambda: key, sleep=clk.sleep, clock=clk.clock), clk


class BodyTests(unittest.TestCase):
    def test_transport_receives_expected_body(self):
        t = FakeTransport([(200, {}, ok_body())])
        client, _ = client_with(t)
        client.complete(make_request())
        call = t.calls[0]
        self.assertEqual(call["method"], "POST")
        self.assertEqual(call["url"], DEEPSEEK_API["base_url"] + DEEPSEEK_API["chat_path"])
        self.assertEqual(call["headers"]["Authorization"], "Bearer " + FAKE_KEY)
        expected = {
            "model": "deepseek-flash",
            "messages": [
                {"role": "system", "content": "nonce\nbe terse"},
                {"role": "user", "content": "count rows"},
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {"id": "c1", "type": "function", "function": {"name": "count", "arguments": '{"table":"t"}'}}
                    ],
                },
                {"role": "tool", "content": "42", "tool_call_id": "c1"},
            ],
            "tools": [
                {
                    "type": "function",
                    "function": {
                        "name": "count",
                        "description": "Count rows.",
                        "parameters": {"type": "object", "properties": {"table": {"type": "string"}}},
                    },
                }
            ],
            "temperature": 0.0,
            "max_tokens": 256,
            "user": "u-1",
            "stream": False,
            "thinking": {"type": "disabled"},
        }
        self.assertEqual(json.loads(call["body"].decode("utf-8")), expected)

    def test_seed_only_when_set_and_response_format_and_thinking(self):
        body = build_body(make_request(seed=11, response_format="json_object", thinking_mode=True))
        self.assertEqual(body["seed"], 11)
        self.assertEqual(body["response_format"], {"type": "json_object"})
        self.assertEqual(body["thinking"], {"type": "enabled"})
        self.assertNotIn("seed", build_body(make_request()))
        self.assertNotIn("response_format", build_body(make_request()))

    def test_no_tools_key_without_tools(self):
        self.assertNotIn("tools", build_body(make_request(tools=())))

    def test_wrong_provider_refused(self):
        client, _ = client_with(FakeTransport([]))
        with self.assertRaises(ValueError):
            client.complete(make_request(provider="mock"))


class ParseTests(unittest.TestCase):
    def test_text_tool_calls_model_usage_parse(self):
        client, _ = client_with(FakeTransport([(200, {}, ok_body())]))
        resp = client.complete(make_request())
        self.assertEqual(resp.text, "done")
        self.assertEqual(resp.tool_calls, (ToolCall("c2", "count", '{"table":"u"}'),))
        self.assertEqual(resp.returned_model, "deepseek-flash-returned")
        self.assertEqual((resp.usage.cache_hit_input, resp.usage.cache_miss_input, resp.usage.output), (10, 20, 5))
        self.assertEqual(resp.status, 200)
        self.assertEqual(resp.attempts, 1)
        self.assertEqual(len(resp.raw_sha256), 64)

    def test_complete_usage_is_not_flagged(self):
        client, _ = client_with(FakeTransport([(200, {}, ok_body())]))
        self.assertFalse(client.complete(make_request()).usage_estimated)

    def test_zero_token_counts_are_real_usage_not_estimated(self):
        usage = {"prompt_cache_hit_tokens": 0, "prompt_cache_miss_tokens": 12, "completion_tokens": 0}
        client, _ = client_with(FakeTransport([(200, {}, ok_body(usage=usage))]))
        resp = client.complete(make_request())
        self.assertFalse(resp.usage_estimated)
        self.assertEqual((resp.usage.cache_hit_input, resp.usage.cache_miss_input, resp.usage.output), (0, 12, 0))

    def test_missing_or_malformed_usage_is_flagged_estimated(self):
        full = {"prompt_cache_hit_tokens": 10, "prompt_cache_miss_tokens": 20, "completion_tokens": 5}
        cases = {
            "absent": None,
            "null": "null",
            "not an object": [1, 2],
            "empty": {},
            "missing hit": {k: v for k, v in full.items() if k != "prompt_cache_hit_tokens"},
            "missing miss": {k: v for k, v in full.items() if k != "prompt_cache_miss_tokens"},
            "missing output": {k: v for k, v in full.items() if k != "completion_tokens"},
            "null field": dict(full, completion_tokens=None),
            "string field": dict(full, completion_tokens="5"),
            "negative field": dict(full, prompt_cache_hit_tokens=-1),
            "bool field": dict(full, completion_tokens=True),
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
                self.assertEqual(resp.text, "done")  # the paid call is still returned

    def test_unparseable_body_raises_provider_error(self):
        client, _ = client_with(FakeTransport([(200, {}, b"not json")]))
        with self.assertRaises(ProviderError):
            client.complete(make_request())


class RetryTests(unittest.TestCase):
    def test_429_then_200_retries_once_with_retry_after(self):
        t = FakeTransport([(429, {"Retry-After": "2"}, b"slow down"), (200, {}, ok_body())])
        client, clk = client_with(t)
        resp = client.complete(make_request())
        self.assertEqual(len(t.calls), 2)
        self.assertEqual(clk.sleeps, [2.0])
        self.assertEqual(resp.attempts, 2)

    def test_5xx_backoff_is_exponential_without_retry_after(self):
        t = FakeTransport([(500, {}, b""), (502, {}, b""), (503, {}, b""), (200, {}, ok_body())])
        client, clk = client_with(t)
        client.complete(make_request())
        self.assertEqual(clk.sleeps, [1.0, 2.0, 4.0])

    def test_persistent_429_raises_rate_limited(self):
        t = FakeTransport([(429, {}, b"")] * 5)
        client, clk = client_with(t)
        with self.assertRaises(RateLimited):
            client.complete(make_request())
        self.assertEqual(len(t.calls), 5)
        self.assertEqual(len(clk.sleeps), 4)

    def test_400_not_retried(self):
        t = FakeTransport([(400, {}, b"bad")])
        client, _ = client_with(t)
        with self.assertRaises(ProviderError) as cm:
            client.complete(make_request())
        self.assertEqual(cm.exception.status, 400)
        self.assertEqual(len(t.calls), 1)


class RefusalAndRedactionTests(unittest.TestCase):
    def test_default_transport_refuses(self):
        client = DeepSeekClient(api_key_provider=lambda: FAKE_KEY)
        with self.assertRaises(LiveCallRefused) as cm:
            client.complete(make_request())
        self.assertNotIn(FAKE_KEY, str(cm.exception))

    def test_default_key_provider_refuses(self):
        client = DeepSeekClient(FakeTransport([(200, {}, ok_body())]))
        with self.assertRaises(LiveCallRefused):
            client.complete(make_request())

    def test_error_body_echoing_key_is_redacted(self):
        for key in (FAKE_KEY, FAKE_KEY_ODD):
            with self.subTest(key=key):
                t = FakeTransport([(401, {}, ("invalid key " + key + " and AIza" + "B" * 30).encode())])
                client, _ = client_with(t, key=key)
                with self.assertRaises(ProviderError) as cm:
                    client.complete(make_request())
                msg = str(cm.exception)
                self.assertNotIn(key, msg)
                self.assertNotIn("AIza" + "B" * 30, msg)

    def test_transport_exception_echoing_key_is_redacted(self):
        t = FakeTransport([RuntimeError("boom Bearer " + FAKE_KEY_ODD)])
        client, _ = client_with(t, key=FAKE_KEY_ODD)
        with self.assertRaises(ProviderError) as cm:
            client.complete(make_request())
        self.assertNotIn(FAKE_KEY_ODD, str(cm.exception))
        self.assertIsNone(cm.exception.__cause__)

    def test_refusal_from_transport_is_redacted(self):
        t = FakeTransport([LiveCallRefused("refused " + FAKE_KEY)])
        client, _ = client_with(t)
        with self.assertRaises(LiveCallRefused) as cm:
            client.complete(make_request())
        self.assertNotIn(FAKE_KEY, str(cm.exception))


if __name__ == "__main__":
    unittest.main()
