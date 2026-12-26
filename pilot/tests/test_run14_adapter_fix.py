"""Offline regression tests for Gemini decision transport and billing."""
import hashlib
import json
import os
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from pilot.run14 import REASONS, adapters as a, serialize


DIAGNOSTIC = Path("/workspace/mpe-run14-live-results-setA/gemini_50k_diagnostic.json")
RESPONSE_SHA256 = "8d8d963b2b4a8a38d609fa3ad72838efcad9484ddf16273dbe63e8b1a7066f8e"
RAW_RESPONSE_TEXT = (
    '{"answers":{"decision":{"confidence":0.5929294952377897,"choice":"PUBLISH",'
    '"probabilities":{"HOLD":0.4070705047622103,"PUBLISH":0.5929294952377897},"type":"choice"},'
    '"reason_code":{"confidence":0.40235786879399893,"choice":"CLEAN",'
    '"probabilities":{"T4":0.009614773470069697,"T3":0.020241272870604527,'
    '"T2":0.02824187852450907,"FORMAT":0.007827258665669995,"S4":0.0279155127773461,'
    '"S1":0.2923524806000249,"C1":0.00412833533552013,"S2":0.17482087816604153,'
    '"S3":0.020090420511022947,"T1":0.0017691620544130634,"CLEAN":0.40235786879399893,'
    '"C3":0.0037082326226783474,"C4":0.003380476065871641,"C2":0.003551449542229269},'
    '"type":"choice"}},"usage":{"total_tokens":54216,"total_input_tokens":54216,'
    '"input_tokens_by_modality":[{"modality":"text","tokens":54216}],"total_output_tokens":0}}'
)


class AdapterFixTest(unittest.TestCase):
    def test_criteria(self):
        client = a.GeminiAdapter()
        dry = a.DryRunAdapter(a.S1)
        decisions = {"decision": ("PUBLISH", "HOLD"), "reason_code": REASONS}
        probes = {f"{k}_{i}": "0123456789" for k, width in a.DIGITS.items() for i in range(width)}
        for probe, options in ((False, decisions), (True, probes)):
            body = client.body("text", probe=probe)
            self.assertEqual(body["questions"], dry.questions(probe))
            for questions in (body["questions"], json.loads(json.dumps(body))["questions"]):
                self.assertEqual(questions.keys(), options.keys())
                for key, labels in options.items():
                    criteria = questions[key]["criteria"]
                    self.assertIsInstance(criteria, dict)
                    self.assertEqual(criteria, {label: label for label in labels})
                    self.assertEqual(list(criteria), list(labels))
            self.assertEqual(serialize.check_tokens("text", body["questions"]),
                             serialize.estimate_tokens("text", body["questions"]))

    def test_choices(self):
        criteria = a.QUESTIONS["decision"]["criteria"]
        expected = dict(decision="HOLD", reason_code="T2")
        for answer in ("HOLD", 1, "1"):
            self.assertEqual(a.choice(answer, criteria), "HOLD")
            self.assertEqual(a.choice(answer, list(criteria)), "HOLD")
        for answers in (expected, dict(decision={"choice": 1}, reason_code=5)):
            self.assertEqual(a.parse(a.S1, {"answers": answers}, False), expected)
        for invalid in ("UNKNOWN", -1, 2, True, {}, []):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                a.parse(a.S1, {"answers": dict(decision=invalid, reason_code="T2")}, False)

    def call_adapter(self, adapter, raw, expected_reserve):
        spend = a.Spend()
        transport = Mock(return_value=raw)
        client = adapter(transport, spend, model_version="fixture")
        with patch.object(spend, "reserve", wraps=spend.reserve) as reserve:
            with patch.dict(os.environ, MPE_LIVE="1"):
                record = client.decide("text")
            reserve.assert_called_once_with(expected_reserve)
        transport.assert_called_once()
        return record, spend

    def test_diagnostic_replay(self):
        text = RAW_RESPONSE_TEXT
        if DIAGNOSTIC.is_file():
            diagnostic = json.loads(DIAGNOSTIC.read_text())
            text = diagnostic["raw_response_text"]
            self.assertEqual(text, RAW_RESPONSE_TEXT)
            self.assertEqual(diagnostic["response_sha256"], RESPONSE_SHA256)
        raw = text.encode()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), RESPONSE_SHA256)
        record, spend = self.call_adapter(a.GeminiAdapter, raw, 0.02)
        self.assertEqual(record["status"], "ok")
        self.assertEqual(record["decision"], "PUBLISH")
        self.assertEqual(record["reason_code"], "CLEAN")
        self.assertEqual(record["input_tokens"], 54_216)
        self.assertAlmostEqual(record["cost_usd"], 0.0054216)
        self.assertAlmostEqual(spend.reserved, record["cost_usd"])

    def test_gemini_reservation_boundary(self):
        for tokens, status in ((60_000, "ok"), (200_000, "ok"), (200_001, "format_failure")):
            with self.subTest(tokens=tokens):
                raw = json.dumps(dict(answers=dict(decision="PUBLISH", reason_code="CLEAN"),
                                      usage=dict(total_input_tokens=tokens, total_output_tokens=0))).encode()
                record, spend = self.call_adapter(a.GeminiAdapter, raw, 0.02)
                self.assertEqual(record["status"], status)
                if status == "ok":
                    self.assertAlmostEqual(spend.reserved, a.price(a.S1, tokens, 0))
                else:
                    self.assertEqual(spend.reserved, 45)

    def test_deepseek_reservation(self):
        content = json.dumps(dict(decision="HOLD", reason_code="T2"))
        raw = json.dumps(dict(choices=[dict(message=dict(content=content))],
                              usage=dict(prompt_tokens=10, completion_tokens=8))).encode()
        record, _ = self.call_adapter(a.DeepSeekAdapter, raw, a.price(a.B, 50_000, 128))
        self.assertEqual(record["status"], "ok")

    def test_g7_preflight(self):
        self.assertEqual(serialize.TOKEN_CEILING, 50_000)
        prompt = "x" * 175_000
        self.assertEqual(serialize.estimate_tokens(prompt), 50_000)
        with self.assertRaises(ValueError):
            serialize.check_tokens(prompt)
        transport = Mock()
        client = a.GeminiAdapter(transport, a.Spend(), model_version="fixture")
        with self.assertRaisesRegex(ValueError, "Rebuild before freeze"):
            client.decide(prompt)
        transport.assert_not_called()
