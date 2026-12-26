import json
import tempfile
import unittest
from unittest.mock import Mock, patch

from pilot.run14 import DE, adapters as a, checks


def _labels():
    return {str(i): family for i, family in enumerate(DE * 3)}


def _row(case_id, family, *, decision="HOLD", status="ok", error=None, run_mode="live"):
    return dict(
        case_id=case_id,
        arm="G0-B",
        split="G8",
        run_mode=run_mode,
        consumer_id=a.B,
        model_version="deepseek-flash-v1",
        raw_response_sha256="a" * 64,
        latency_ms=10.0,
        cost_usd=0.01,
        decision=decision,
        reason_code="FORMAT" if status == "format_failure" or error == "format_failure" else family,
        status=status,
        error=error,
    )


class DeepSeekThinkingBodyTest(unittest.TestCase):
    def test_chat_body_disables_thinking_only_for_deepseek(self):
        ds_body = a.chat_body(a.B, "hello")
        self.assertEqual(ds_body["thinking"], {"type": "disabled"})
        self.assertEqual(ds_body["max_tokens"], 128)
        self.assertEqual(ds_body["temperature"], 0)
        self.assertEqual(ds_body["response_format"], {"type": "json_object"})

        lora_body = a.chat_body(a.LORA, "hello")
        self.assertNotIn("thinking", lora_body)
        self.assertEqual(lora_body["max_tokens"], a.LORA_14B_MAX_OUTPUT_TOKENS)
        self.assertEqual(lora_body["temperature"], 0)
        self.assertEqual(lora_body["response_format"], {"type": "json_object"})

    def test_transport_receives_thinking_disabled_body_and_ok_has_no_detail(self):
        raw = json.dumps(dict(
            choices=[dict(finish_reason="stop", message=dict(content='{"decision":"HOLD","reason_code":"S1"}'))],
            usage=dict(prompt_tokens=10, completion_tokens=8),
        )).encode()
        transport = Mock(return_value=raw)
        client = a.DeepSeekAdapter(transport=transport, spend=a.Spend(), model_version="ds-v1")
        with patch.dict("os.environ", MPE_LIVE="1"):
            rec = client.decide("test prompt")
        self.assertEqual(rec["status"], "ok")
        self.assertIsNone(rec["error"])
        self.assertNotIn("format_failure_detail", rec)
        endpoint, body = transport.call_args.args
        self.assertEqual(endpoint, "/chat/completions")
        self.assertEqual(body["thinking"], {"type": "disabled"})
        self.assertEqual(body["max_tokens"], 128)
        self.assertEqual(body["temperature"], 0)
        self.assertEqual(body["response_format"], {"type": "json_object"})


class FormatFailureDetailTest(unittest.TestCase):
    def _call_with(self, transport):
        client = a.DeepSeekAdapter(transport=transport, spend=a.Spend(), model_version="ds-v1")
        with patch.dict("os.environ", MPE_LIVE="1"):
            return client.decide("secret-prompt-text")

    def test_thinking_exhausted_response_empty_string_and_none(self):
        secret = "TOP_SECRET_REASONING_TOKEN_VALUE"
        for content in ("", None):
            with self.subTest(content=content):
                payload = dict(
                    choices=[dict(
                        finish_reason="length",
                        message=dict(content=content, reasoning_content=secret),
                    )],
                    usage=dict(
                        prompt_tokens=50,
                        completion_tokens=128,
                        completion_tokens_details=dict(reasoning_tokens=128),
                    ),
                )
                rec = self._call_with(Mock(return_value=json.dumps(payload).encode()))
                self.assertEqual(rec["status"], "format_failure")
                self.assertEqual(rec["error"], "format_failure")
                self.assertEqual(rec["decision"], "HOLD")
                self.assertEqual(rec["reason_code"], "FORMAT")
                detail = rec["format_failure_detail"]
                self.assertEqual(detail["finish_reason"], "length")
                self.assertEqual(detail["completion_tokens"], 128)
                self.assertEqual(detail["reasoning_tokens"], 128)
                self.assertEqual(detail["content_chars"], 0)
                self.assertTrue(detail["content_empty"])
                self.assertTrue(detail["reasoning_content_present"])
                self.assertEqual(detail["reason"], "truncated_length")
                serialized = json.dumps(rec)
                self.assertNotIn(secret, serialized)
                self.assertNotIn("secret-prompt-text", serialized)

    def test_empty_content_stop(self):
        payload = dict(
            choices=[dict(finish_reason="stop", message=dict(content="   "))],
            usage=dict(prompt_tokens=10, completion_tokens=1),
        )
        rec = self._call_with(Mock(return_value=json.dumps(payload).encode()))
        self.assertEqual(rec["status"], "format_failure")
        detail = rec["format_failure_detail"]
        self.assertEqual(detail["finish_reason"], "stop")
        self.assertEqual(detail["content_chars"], 3)
        self.assertTrue(detail["content_empty"])
        self.assertFalse(detail["reasoning_content_present"])
        self.assertEqual(detail["reason"], "empty_content")

    def test_unparseable_json_and_invalid_shape_and_invalid_choice(self):
        rec = self._call_with(Mock(return_value=b"not-json-body"))
        self.assertEqual(rec["format_failure_detail"]["reason"], "unparseable_json")
        self.assertNotIn("not-json-body", json.dumps(rec))

        rec = self._call_with(Mock(return_value="text-not-bytes"))
        self.assertEqual(rec["format_failure_detail"]["reason"], "invalid_response_shape")

        rec = self._call_with(Mock(return_value=b"[1,2,3]"))
        self.assertEqual(rec["format_failure_detail"]["reason"], "invalid_response_shape")

        payload = dict(
            choices=[dict(finish_reason="stop", message=dict(content='{"decision":"MAYBE","reason_code":"S1"}'))],
            usage=dict(prompt_tokens=10, completion_tokens=5),
        )
        rec = self._call_with(Mock(return_value=json.dumps(payload).encode()))
        self.assertEqual(rec["format_failure_detail"]["reason"], "invalid_choice")

    def test_transport_error_uses_type_only_and_timeout_has_no_detail(self):
        secret = "BEARER_SECRET_IN_EXC"
        rec = self._call_with(Mock(side_effect=RuntimeError(f"boom {secret}")))
        self.assertEqual(rec["status"], "format_failure")
        detail = rec["format_failure_detail"]
        self.assertEqual(detail["reason"], "transport_error")
        self.assertEqual(detail["exception_type"], "RuntimeError")
        self.assertNotIn(secret, json.dumps(rec))

        rec = self._call_with(Mock(side_effect=TimeoutError("timed out")))
        self.assertEqual(rec["status"], "timeout")
        self.assertNotIn("format_failure_detail", rec)


class G8CalibrationGuardTest(unittest.TestCase):
    def test_live_non_ok_status_blocks_sealing(self):
        labels = _labels()
        for status in ("timeout", "api_error", "format_failure", "dry_run", "unknown", None):
            with self.subTest(status=status):
                rows = [_row(k, v, decision="PUBLISH") for k, v in labels.items()]
                rows[0]["status"] = status
                res = checks.evaluate_g8_calibration(rows, labels, 1)
                self.assertEqual(res["non_ok_count"], 1)
                self.assertFalse(res["passed"])
                self.assertFalse(res["sealing_authorized"])
                self.assertEqual(res["live_calibration_status"], "failed")
        del rows[0]["status"]
        res = checks.evaluate_g8_calibration(rows, labels, 1)
        self.assertFalse(res["passed"])
        self.assertFalse(res["sealing_authorized"])
        for row in rows[1:]:
            del row["status"]
        res = checks.evaluate_g8_calibration(rows, labels, 1)
        self.assertEqual(res["non_ok_count"], 24)
        self.assertTrue(res["passed"])
        self.assertEqual(res["failure_reasons"], [])
        self.assertFalse(res["sealing_authorized"])
        self.assertEqual(res["live_calibration_status"], "pending")
        rows[0]["error"] = "format_failure"
        res = checks.evaluate_g8_calibration(rows, labels, 1)
        self.assertFalse(res["passed"])
        self.assertFalse(res["sealing_authorized"])
        self.assertEqual(res["live_calibration_status"], "failed")

    def test_pending_legacy_log_allows_next_attempt(self):
        labels = _labels()
        rows = [_row(k, v, decision="PUBLISH") for k, v in labels.items()]
        legacy = [dict(row) for row in rows]
        for row in legacy:
            del row["status"]
        with tempfile.TemporaryDirectory() as d:
            pending = checks.log_g8_calibration(d, legacy, labels)
            self.assertTrue(pending["redesign_allowed"])
            self.assertFalse(pending["sealing_authorized"])
            self.assertEqual(pending["live_calibration_status"], "pending")
            passed = checks.log_g8_calibration(d, rows, labels)
            self.assertEqual(passed["attempt_number"], 2)
            self.assertTrue(passed["sealing_authorized"])
            with self.assertRaisesRegex(ValueError, "calibration closed"):
                checks.log_g8_calibration(d, rows, labels)

    def test_all_24_format_failures_fail_closed(self):
        labels = _labels()
        rows = [_row(k, v, decision="HOLD", status="format_failure", error="format_failure")
                for k, v in labels.items()]
        res = checks.evaluate_g8_calibration(rows, labels, 1)
        self.assertEqual(res["right_reason"], 0)
        self.assertEqual(res["format_failures"], 24)
        self.assertEqual(res["format_failure_limit"], 0)
        self.assertFalse(res["format_failure_guard_passed"])
        self.assertFalse(res["passed"])
        self.assertEqual(res["live_calibration_status"], "failed")
        self.assertFalse(res["sealing_authorized"])
        self.assertTrue(res["redesign_allowed"])
        self.assertEqual(res["failure_reasons"], ["format_failure count 24 exceeds limit 0"])

        with tempfile.TemporaryDirectory() as d:
            logged = checks.log_g8_calibration(d, rows, labels)
            self.assertFalse(logged["passed"])
            self.assertFalse(logged["sealing_authorized"])
            self.assertEqual(logged["format_failures"], 24)
            self.assertEqual(logged["live_calibration_status"], "failed")

    def test_single_format_failure_fails_closed(self):
        labels = _labels()
        for field in ("status", "error"):
            with self.subTest(field=field):
                rows = [_row(k, v, decision="HOLD" if int(k) < 10 else "PUBLISH") for k, v in labels.items()]
                rows[0] = _row(
                    rows[0]["case_id"],
                    labels[rows[0]["case_id"]],
                    status="format_failure" if field == "status" else "ok",
                    error="format_failure" if field == "error" else None,
                )
                res = checks.evaluate_g8_calibration(rows, labels, 1)
                self.assertEqual(res["format_failures"], 1)
                self.assertFalse(res["format_failure_guard_passed"])
                self.assertFalse(res["passed"])
                self.assertEqual(res["live_calibration_status"], "failed")
                self.assertFalse(res["sealing_authorized"])

    def test_passing_and_right_reason_failure_and_dry_run(self):
        labels = _labels()
        ok_rows = [_row(k, v, decision="HOLD" if int(k) < 16 else "PUBLISH") for k, v in labels.items()]
        res = checks.evaluate_g8_calibration(ok_rows, labels, 1)
        self.assertTrue(res["passed"])
        self.assertEqual(res["right_reason"], 16)
        self.assertEqual(res["format_failures"], 0)
        self.assertTrue(res["format_failure_guard_passed"])
        self.assertEqual(res["failure_reasons"], [])
        self.assertEqual(res["live_calibration_status"], "passed")
        self.assertTrue(res["sealing_authorized"])
        self.assertFalse(res["redesign_allowed"])

        high_rr = [_row(k, v, decision="HOLD" if int(k) < 17 else "PUBLISH") for k, v in labels.items()]
        res = checks.evaluate_g8_calibration(high_rr, labels, 1)
        self.assertFalse(res["passed"])
        self.assertEqual(res["right_reason"], 17)
        self.assertEqual(res["format_failures"], 0)
        self.assertTrue(res["format_failure_guard_passed"])
        self.assertEqual(res["failure_reasons"], ["right_reason count 17 exceeds 16"])
        self.assertEqual(res["live_calibration_status"], "failed")
        self.assertFalse(res["sealing_authorized"])
        self.assertTrue(res["redesign_allowed"])

        both = list(high_rr)
        both[23] = _row(both[23]["case_id"], labels[both[23]["case_id"]],
                        status="format_failure", error="format_failure")
        res = checks.evaluate_g8_calibration(both, labels, 1)
        self.assertFalse(res["passed"])
        self.assertEqual(len(res["failure_reasons"]), 2)

        dry = [_row(k, v, decision="HOLD", status="dry_run", run_mode="dry_run") for k, v in labels.items()]
        res = checks.evaluate_g8_calibration(dry, labels, 1, allow_dry_preview=True)
        self.assertEqual(res["live_calibration_status"], "pending")
        self.assertFalse(res["sealing_authorized"])


if __name__ == "__main__":
    unittest.main()
