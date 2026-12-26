import hashlib
import json
import random
import tempfile
import unittest
from pathlib import Path

from pilot.calllog import CALL_FIELDS, CallLog
from pilot import spend
from pilot.models.base import Message, Request, Response, ToolSpec, Usage, new_session, system_prompt
from pilot.tests import netguard

FAKE_KEY = "sk-test" + "Z" * 24

EXPECTED_FIELDS = {
    "run_id",
    "session_id",
    "case_id",
    "arm",
    "replicate",
    "role",
    "provider",
    "requested_model",
    "returned_model",
    "temperature",
    "seed",
    "max_tokens",
    "thinking_mode",
    "system_prompt_sha256",
    "messages_sha256",
    "tools_sha256",
    "tool_names",
    "usage",
    "cost_usd",
    "latency_ms",
    "attempts",
    "http_status",
    "request_sha256",
    "usage_estimated",
    "overrides_sha256",
}


def setUpModule():
    netguard.block()


class CallLogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "calls.jsonl"
        self.ctx = new_session("reviewer", "case-7", "B", 2, random.Random(3))
        self.sys = system_prompt(self.ctx.session_nonce, "SECRET BODY TEXT")
        self.req = Request(
            provider="deepseek",
            model="deepseek-flash",
            messages=(Message("system", self.sys), Message("user", "PRIVATE USER TEXT")),
            tools=(ToolSpec("lookup", "d", '{"type":"object"}'), ToolSpec("count", "d", '{"type":"object"}')),
            temperature=0.0,
            seed=None,
            max_tokens=128,
            thinking_mode=False,
            response_format=None,
            user_id=self.ctx.user_id,
            role="reviewer",
            session_id=self.ctx.session_id,
        )
        self.resp = Response("MODEL OUTPUT TEXT", (), "deepseek-flash-0", Usage(1, 2, 3), 17, 200, 2, "a" * 64)

    def test_field_set_exact(self):
        self.assertEqual(set(CALL_FIELDS), EXPECTED_FIELDS)
        CallLog(self.path, run_id="run-1").write(self.ctx, self.req, self.resp, 0.0001)
        lines = self.path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 1)
        rec = json.loads(lines[0])
        self.assertEqual(set(rec), EXPECTED_FIELDS)
        self.assertEqual(rec["run_id"], "run-1")
        self.assertEqual(rec["case_id"], "case-7")
        self.assertEqual(rec["arm"], "B")
        self.assertEqual(rec["replicate"], 2)
        self.assertEqual(rec["requested_model"], "deepseek-flash")
        self.assertEqual(rec["returned_model"], "deepseek-flash-0")
        self.assertEqual(rec["tool_names"], ["lookup", "count"])
        self.assertEqual(rec["usage"], {"cache_hit_input": 1, "cache_miss_input": 2, "output": 3})
        self.assertEqual(rec["attempts"], 2)
        self.assertEqual(rec["http_status"], 200)
        self.assertEqual(rec["request_sha256"], self.req.request_sha256())
        self.assertIs(rec["usage_estimated"], False)
        self.assertEqual(rec["overrides_sha256"], spend.overrides_sha256(None))
        self.assertEqual(rec["system_prompt_sha256"], hashlib.sha256(self.sys.encode("utf-8")).hexdigest())

    def test_usage_estimated_flag_is_logged(self):
        est = Response("t", (), "m", Usage(0, 0, 0), 1, 200, 1, "c" * 64, usage_estimated=True)
        rec = CallLog(self.path).write(self.ctx, self.req, est, 0.046)
        self.assertIs(rec["usage_estimated"], True)
        self.assertIs(json.loads(self.path.read_text(encoding="utf-8").splitlines()[0])["usage_estimated"], True)

    def test_overrides_sha256_logged_on_every_call(self):
        overrides = {"gemini-decision-1": {"output_per_m": 0.4}}
        log = CallLog(self.path, price_overrides=overrides)
        log.write(self.ctx, self.req, self.resp, None)
        log.write(self.ctx, self.req, self.resp, None)
        recs = [json.loads(x) for x in self.path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([r["overrides_sha256"] for r in recs], [spend.overrides_sha256(overrides)] * 2)
        self.assertNotEqual(recs[0]["overrides_sha256"], spend.overrides_sha256(None))

    def test_overrides_sha256_comes_from_the_guard(self):
        from types import SimpleNamespace

        overrides = {"gemini-decision-1": {"output_per_m": 1.0}}
        budget = SimpleNamespace(
            abort_usd=100.0, gemini_cap_usd=20.0, deepseek_balance_usd=25.54, external_spend_usd=0.0,
            deepseek_external_spend_usd=0.0, max_session_cost_usd=0.046, price_overrides=overrides,
        )
        guard = spend.SpendGuard(budget)
        self.assertEqual(guard.overrides_sha256, spend.overrides_sha256(overrides))
        log = CallLog(self.path, guard=guard)
        rec = log.write(self.ctx, self.req, self.resp, None)
        self.assertEqual(rec["overrides_sha256"], spend.overrides_sha256(overrides))
        self.assertNotEqual(rec["overrides_sha256"], spend.overrides_sha256(None))
        with self.assertRaises(ValueError):
            CallLog(self.path, guard=guard, price_overrides=overrides)

    def test_no_message_bodies_written(self):
        CallLog(self.path).write(self.ctx, self.req, self.resp, None)
        text = self.path.read_text(encoding="utf-8")
        for body in ("SECRET BODY TEXT", "PRIVATE USER TEXT", "MODEL OUTPUT TEXT"):
            self.assertNotIn(body, text)

    def test_appends_one_line_per_call(self):
        log = CallLog(self.path)
        log.write(self.ctx, self.req, self.resp, None)
        log.write(self.ctx, self.req, self.resp, None)
        self.assertEqual(len(self.path.read_text(encoding="utf-8").splitlines()), 2)

    def test_keys_redacted_from_string_fields(self):
        leaky = Response(None, (), "model-" + FAKE_KEY, Usage(0, 0, 0), 0, 200, 1, "b" * 64)
        CallLog(self.path, run_id="run-" + "odd-secret-value", secrets=("odd-secret-value",)).write(
            self.ctx, self.req, leaky, None
        )
        text = self.path.read_text(encoding="utf-8")
        self.assertNotIn(FAKE_KEY, text)
        self.assertNotIn("odd-secret-value", text)
        self.assertIn("[REDACTED]", text)


if __name__ == "__main__":
    unittest.main()
