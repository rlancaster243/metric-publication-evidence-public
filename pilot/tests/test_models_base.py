import random
import unittest
import uuid
from dataclasses import replace

from pilot.canonical import sha256_hex
from pilot.models.base import (
    Message,
    Request,
    ToolCall,
    ToolSpec,
    new_session,
    system_prompt,
)
from pilot.tests import netguard


def setUpModule():
    netguard.block()


TOOL_A = ToolSpec("lookup", "Look up a metric.", '{"type":"object","properties":{"q":{"type":"string"}}}')
TOOL_B = ToolSpec("count", "Count rows.", '{"properties":{},"type":"object"}')


def make_request(**over):
    base = dict(
        provider="deepseek",
        model="deepseek-flash",
        messages=(Message("system", "nonce\nbe terse"), Message("user", "hello")),
        tools=(TOOL_A, TOOL_B),
        temperature=0.0,
        seed=None,
        max_tokens=512,
        thinking_mode=False,
        response_format=None,
        user_id="u-1",
        role="reviewer",
        session_id="s-1",
    )
    base.update(over)
    return Request(**base)


class RequestKeyTests(unittest.TestCase):
    def test_canonical_has_provider_and_nine_keyed_fields(self):
        self.assertEqual(
            set(make_request().canonical()),
            {
                "provider",
                "model",
                "messages",
                "tools",
                "temperature",
                "seed",
                "max_tokens",
                "thinking_mode",
                "response_format",
                "user_id",
            },
        )

    def test_request_sha256_is_sha_of_canonical(self):
        req = make_request()
        self.assertEqual(req.request_sha256(), sha256_hex(req.canonical()))

    def test_each_keyed_field_changes_the_hash(self):
        base = make_request()
        variants = {
            "messages": dict(messages=(Message("system", "nonce\nbe terse"), Message("user", "hello!"))),
            "tools": dict(tools=(TOOL_A,)),
            "model": dict(model="deepseek-other"),
            "temperature": dict(temperature=0.5),
            "seed": dict(seed=7),
            "max_tokens": dict(max_tokens=513),
            "thinking_mode": dict(thinking_mode=True),
            "response_format": dict(response_format="json_object"),
            "user_id": dict(user_id="u-2"),
        }
        self.assertEqual(len(variants), 9)
        for name, over in variants.items():
            with self.subTest(field=name):
                self.assertNotEqual(base.request_sha256(), replace(base, **over).request_sha256())

    def test_provider_changes_the_hash(self):
        self.assertNotEqual(make_request().request_sha256(), make_request(provider="mock").request_sha256())

    def test_role_and_session_id_do_not_change_the_hash(self):
        base = make_request()
        self.assertEqual(base.request_sha256(), make_request(role="arm-d").request_sha256())
        self.assertEqual(base.request_sha256(), make_request(session_id="s-other").request_sha256())

    def test_tool_order_matters(self):
        self.assertNotEqual(
            make_request(tools=(TOOL_A, TOOL_B)).request_sha256(),
            make_request(tools=(TOOL_B, TOOL_A)).request_sha256(),
        )

    def test_tool_schema_whitespace_is_canonicalised(self):
        spaced = ToolSpec("lookup", "Look up a metric.", '{ "type": "object", "properties": { "q": { "type": "string" } } }')
        self.assertEqual(make_request(tools=(TOOL_A,)).request_sha256(), make_request(tools=(spaced,)).request_sha256())

    def test_int_and_float_temperature_key_the_same(self):
        self.assertEqual(make_request(temperature=0).request_sha256(), make_request(temperature=0.0).request_sha256())

    def test_tool_calls_and_tool_call_id_change_the_hash(self):
        a = Message("assistant", "", tool_calls=(ToolCall("c1", "lookup", '{"q":"x"}'),))
        b = Message("assistant", "", tool_calls=(ToolCall("c1", "lookup", '{"q":"y"}'),))
        self.assertNotEqual(
            make_request(messages=(a,)).request_sha256(), make_request(messages=(b,)).request_sha256()
        )
        t1 = Message("tool", "42", tool_call_id="c1")
        t2 = Message("tool", "42", tool_call_id="c2")
        self.assertNotEqual(
            make_request(messages=(t1,)).request_sha256(), make_request(messages=(t2,)).request_sha256()
        )

    def test_lists_are_normalised_to_tuples(self):
        req = make_request(messages=[Message("user", "hi")], tools=[TOOL_A])
        self.assertIsInstance(req.messages, tuple)
        self.assertIsInstance(req.tools, tuple)

    def test_invalid_values_refused(self):
        with self.assertRaises(ValueError):
            make_request(provider="openai")
        with self.assertRaises(ValueError):
            Message("robot", "x")
        with self.assertRaises(ValueError):
            make_request(temperature=float("nan"))
        with self.assertRaises(TypeError):
            make_request(seed=True)
        with self.assertRaises(ValueError):
            make_request(max_tokens=-1)
        with self.assertRaises(ValueError):
            ToolSpec("x", "y", "not json")


class SessionTests(unittest.TestCase):
    def test_system_prompt_starts_with_nonce(self):
        ctx = new_session("reviewer", "case-1", "A", 0, random.Random(1))
        prompt = system_prompt(ctx.session_nonce, "You review metrics.")
        self.assertTrue(prompt.startswith(ctx.session_nonce))
        self.assertTrue(prompt.encode("utf-8").startswith(ctx.session_nonce.encode("utf-8")))
        self.assertEqual(prompt, ctx.session_nonce + "\nYou review metrics.")

    def test_nonce_is_uuid4_from_injected_rng(self):
        a = new_session("reviewer", "case-1", "A", 0, random.Random(42))
        b = new_session("reviewer", "case-1", "A", 0, random.Random(42))
        self.assertEqual(a, b)
        self.assertEqual(uuid.UUID(a.session_nonce).version, 4)

    def test_sessions_get_unique_user_ids(self):
        rng = random.Random(7)
        ctxs = [new_session("reviewer", f"case-{i}", "A", i, rng) for i in range(50)]
        self.assertEqual(len({c.user_id for c in ctxs}), 50)
        self.assertEqual(len({c.session_id for c in ctxs}), 50)
        self.assertEqual(len({c.session_nonce for c in ctxs}), 50)

    def test_context_records_bookkeeping(self):
        ctx = new_session("reviewer", "case-9", "D", 3, random.Random(0))
        self.assertEqual((ctx.role, ctx.case_id, ctx.arm, ctx.replicate), ("reviewer", "case-9", "D", 3))


if __name__ == "__main__":
    unittest.main()
