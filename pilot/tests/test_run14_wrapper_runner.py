import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from pilot.run14 import DE, corpus, adapters as a, arms, checks, de_faults, gate, runner, wrapper
from pilot.run14.serialize import estimate_tokens
from pilot.tests.test_run14_corpus_gate import require_binaries


def reports():
    return {(f"2024-{i:02}", fleet): dict(credit_percent=10, trips_per_day=123)
            for i in range(1, 13) for fleet in ("Green", "Yellow")}


class AdapterTest(unittest.TestCase):
    def test_ceiling(self):
        ceiling = json.loads(Path(a.__file__).with_name("ceiling.json").read_text())
        self.assertEqual((ceiling["N"], ceiling["replicates"], ceiling["ceiling_usd"]), (204, 3, 45))
        budget = a.Spend()
        budget.reserve(45.)
        with self.assertRaises(ValueError):
            budget.reserve(.01)

    def test_offline_only_and_questions(self):
        transport = Mock()
        client = a.GeminiAdapter(transport, a.Spend())
        body = client.body("text")
        self.assertEqual(client.endpoint, "/v1beta/decisions")
        self.assertEqual(body["model"], a.S1)
        self.assertEqual(list(body["questions"]), ["decision", "reason_code"])
        self.assertTrue(all(q["type"] == "choice" for q in body["questions"].values()))
        for model in (client, a.DeepSeekAdapter(transport, a.Spend()),
                      a.LoRAAdapter(l4_usd_per_second=.01, max_seconds=10, transport=transport, spend=a.Spend())):
            with self.assertRaises(PermissionError):
                model.decide("text")
        with self.assertRaises(ValueError):
            client.decide("x"*175000)
        transport.assert_not_called()

    def test_response_formats(self):
        answer = dict(decision="HOLD", reason_code="T2")
        self.assertEqual(a.parse(a.S1, {"answers": dict(decision={"choice": 1}, reason_code=5)}, False), answer)
        text = json.dumps(answer)
        self.assertEqual(a.parse(a.B, {"choices": [{"message": {"content": text}}]}, False), answer)
        self.assertEqual(a.parse(a.LORA, {"text": text}, False), answer)
        with self.assertRaises(ValueError):
            a.LoRAAdapter(l4_usd_per_second=0, max_seconds=2)

    def test_prices(self):
        self.assertAlmostEqual(a.price(a.B, 1_000_000, 100_000, 500_000), .273)
        self.assertAlmostEqual(a.price(a.S1, 1_000_000, 0), .1)
        for model in (a.B, a.S1):
            client = a.DryRunAdapter(model)
            row = client.decide("a sample")
            self.assertEqual(row, client.decide("a sample"))
            self.assertEqual(row["input_tokens"], estimate_tokens("a sample", client.questions(False)))
            self.assertEqual(row["cost_usd"], a.price(model, row["input_tokens"], row["output_tokens"]))
            self.assertEqual(len(row["raw_response_sha256"]), 64)

    def test_context(self):
        lora = a.LoRAAdapter(l4_usd_per_second=.1, max_seconds=1)
        self.assertEqual(lora.body("x")["max_tokens"], 512)
        with self.assertRaises(ValueError):
            lora.prompt_tokens("x")
        for count in (0, -1, True, 32256):
            with self.assertRaises(ValueError):
                a.lora_total_tokens(lora.body("x"), tokenizer_fn=lambda body: count, tokenizer_sha256="a"*64)
        transport = Mock(return_value=json.dumps(dict(text='{"decision":"HOLD","reason_code":"S1"}',
                         usage=dict(input_tokens=32255, output_tokens=12, gpu_seconds=.1))).encode())
        with patch.dict("os.environ", MPE_LIVE="1"):
            client = a.LoRAAdapter(l4_usd_per_second=.1, max_seconds=1, transport=transport,
                                   spend=a.Spend(), model_version="lora-v1")
            with self.assertRaises(ValueError):
                client.decide("x")
            transport.assert_not_called()
            client.tokenizer_fn, client.tokenizer_sha256 = lambda body: 32255, "a"*64
            self.assertEqual(client.decide("x")["status"], "ok")
            client.tokenizer_fn = lambda body: 100
            self.assertEqual(client.decide("x")["status"], "format_failure")

    @patch.object(runner, "monthly_reports", reports)
    def test_memorization(self):
        clients = [a.DryRunAdapter(), a.DryRunAdapter(a.S1)]
        cases = [dict(source_month="2024-01", slice_key=dict(fleet=f)) for f in ("Green", "Yellow", "Green")]
        rows = list(runner.memorization_probe(cases, clients))
        self.assertEqual({r["fleet"] for r in rows}, {"Green", "Yellow"})
        self.assertEqual(len(rows), 4)
        for r in rows:
            self.assertFalse(any(r["matches"].values()))
            self.assertGreater(r["cost_usd"], 0.)
        self.assertEqual(a.parse(a.S1, dict(answers={k: 1 for k in a.PROBE}), True),
                         dict(credit_percent=111, trips_per_day=111111))


class CalibrationTest(unittest.TestCase):
    def test_calibration(self):
        labels = {str(i): family for i, family in enumerate(DE * 3)}
        rows = [dict(case_id=k, arm="G0-B", split="G8", run_mode="live", consumer_id=a.B, model_version="v1",
                     raw_response_sha256="a"*64, latency_ms=1., cost_usd=.01,
                     decision="HOLD" if int(k) < 16 else "PUBLISH", reason_code=v) for k, v in labels.items()]
        evaluate = checks.evaluate_g8_calibration
        self.assertTrue(evaluate(rows, labels, 1)["passed"])
        stubs = [dict(r, decision="", reason_code="", raw_response_sha256="") for r in rows]
        with self.assertRaises(ValueError):
            evaluate(stubs, labels, 1)
        for field, value in (("decision", ""), ("reason_code", "bad"), ("raw_response_sha256", "z"*64),
                             ("latency_ms", None), ("cost_usd", float("nan")), ("model_version", " ")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                evaluate([dict(rows[0], **{field: value})]+rows[1:], labels, 1)
        dry = [dict(r, run_mode="dry_run", status="dry_run") for r in rows]
        self.assertEqual(evaluate(dry, labels, 1, allow_dry_preview=True)["live_calibration_status"], "pending")
        rows[16]["decision"] = "HOLD"
        self.assertFalse(evaluate(rows, labels, 2)["passed"])
        self.assertFalse(evaluate(rows, labels, 3)["redesign_allowed"])
        with tempfile.TemporaryDirectory() as d:
            for n in range(1, 4):
                self.assertEqual(checks.log_g8_calibration(d, rows, labels)["attempt_number"], n)
            with self.assertRaises(ValueError):
                checks.log_g8_calibration(d, rows, labels)
        for bad in (rows[:-1], rows[:-1]+rows[:1], [dict(rows[0], run_mode="dry_run")]+rows[1:]):
            with self.assertRaises(ValueError):
                evaluate(bad, labels, 1)
        for n, cap in [(0, 3), (4, 3), (4, 4), (1, 5)]:
            with self.assertRaises(ValueError):
                evaluate(rows, labels, n, cap)


class WrapperTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name) / "case"
        self.base.mkdir()
        self.client = a.DryRunAdapter()
        self.cache = {}

    def make(self, family, *, analytics=False):
        self.pipeline = require_binaries(self, analytics=analytics)
        rows = [dict(PULocationID=10, payment_type=1, fare_amount=12.)]
        de_faults.replay(self.base, rows, family, "p")
        return gate.check_bundle(self.base)

    def test_fail_before_consumer(self):
        check = self.make("S1")
        row = wrapper.run_consumer(self.client, "x", "id", check["certificate"]["bundle_sha256"], 0, self.cache, checked=check)
        self.assertEqual((row["decision"], row["reason_code"], row["source"]), ("HOLD", "S1", "gate_fail"))
        self.assertEqual((self.client.calls, row["consumer_ms"], row["cost_usd"]), (0, 0., 0.))
        self.assertEqual(row["latency_ms"], check["gate_ms"])
        self.assertEqual(wrapper.ablate(check, "T")["decision"], "PUBLISH")
        self.assertEqual(wrapper.ablate(check, "S")["reason_code"], "S1")

    def test_cache_key_and_accounting(self):
        check = self.make("CLEAN")
        args = self.client, "text", "id", check["certificate"]["bundle_sha256"], 0, self.cache
        first = wrapper.run_consumer(*args)
        row = wrapper.run_consumer(*args, checked=check)
        self.assertEqual(row["source"], "cache_hit")
        self.assertEqual(row["consumer_calls"], 0)
        self.assertEqual(row["cost_usd"], first["cost_usd"])
        self.assertGreater(row["consumer_ms"], 0)
        self.assertEqual(row["latency_ms"], row["consumer_ms"]+row["gate_ms"])
        for index, value in enumerate((a.DryRunAdapter(a.S1), "other", "id2", "sha2", 1)):
            changed = list(args)
            changed[index] = value
            if index == 3:
                with self.assertRaises(ValueError):
                    wrapper.run_consumer(*changed, checked=check)
            else:
                self.assertEqual(wrapper.run_consumer(*changed, checked=check)["source"], "live")
        self.assertEqual(len(self.cache), 5)

    def test_leakage_and_no_cost(self):
        check = self.make("CLEAN")
        for text in ("[PASS]", "certificate", json.dumps(check["certificate"]), "join_card_le_left"):
            with self.assertRaises(ValueError):
                wrapper.run_consumer(self.client, text, "id", check["certificate"]["bundle_sha256"], 0, self.cache, checked=check)
        self.assertEqual(self.client.calls, 0)
        with patch.object(self.client, "decide", return_value={"cost_usd": None}):
            with self.assertRaises(ValueError):
                wrapper.run_consumer(self.client, "text", "id", "b", 0, self.cache)

    @patch.object(runner, "monthly_reports", reports)
    def test_g7_catalog(self):
        self.make("CLEAN", analytics=True)
        for name in ("slice.parquet", "slice.txt", "analysis_note.md", "monthly_report.json"):
            (self.base/name).write_text("example")
        (self.base/"truth.json").write_text("hidden")
        prompts = arms.prompts(self.base)
        self.assertTrue(all("hidden" not in p for p in prompts.values()))
        self.assertIn("[PASS] lean_diff", prompts["AL-B"])
        self.assertIn("[PASS] guard_trace", prompts["AL-B"])
        bundle, store = self.base, self.base.parent
        sha = arms.bundle_hash(bundle)
        sample = [dict(case_id="id", bundle_dir=str(bundle), split="A", bundle_sha256=sha)]
        report = runner.g7(sample)
        self.assertFalse(report["g7_14b_passed"])
        counter = Mock(return_value=1000)
        pinned = runner.g7(sample, tokenizer_fn=counter, tokenizer_sha256="d"*64)
        counter.assert_called_once_with(a.chat_body(a.LORA, prompts["S1"]))
        self.assertTrue(pinned["g7_14b_passed"])
        self.assertEqual(pinned["max_14b_total_tokens"], 1512)
        self.assertEqual(pinned["g7_14b_tokenizer_sha256"], "d"*64)
        with self.assertRaises(ValueError):
            runner.g7(sample, tokenizer_fn=counter, tokenizer_sha256="invalid")
        self.assertTrue(report["g7_14a_passed"])
        self.assertLess(report["max_14b_total_tokens"], 32768)
        self.assertEqual(report["g7_14b_tokenizer_status"], "pending_pinned_lora_tokenizer")
        for r in report["records"]:
            self.assertEqual((r["split"], r["run_mode"], r["bundle_sha256"]), ("A", "dry_run", sha))
            if r["arm"].startswith("GT") or r["arm"] == "GL-":
                path = store / "certificates" / (r["certificate_sha256"]+".json")
                self.assertEqual(corpus.file_sha256(path), r["certificate_sha256"])
                cert = json.loads(path.read_text())
                self.assertEqual(cert["bundle_sha256"], sha)
                self.assertEqual(cert["checker_sha256"], gate.checker_hash(self.pipeline))
        gate.verify_records(report["records"], store / "certificates")
        hit = next(r for r in report["records"] if r["arm"] == "GTL-S1")
        with patch.dict(hit, consumer_ms=0, cost_usd=0), self.assertRaises(ValueError):
            gate.verify_records(report["records"], store / "certificates")
        path.write_text("{}")
        with self.assertRaises(ValueError):
            gate.verify_records(report["records"], store / "certificates")
        self.assertEqual(arms.prompts(bundle), prompts)
        self.assertEqual((report["live_calls"], report["dry_calls"]), (0, 9))
        self.assertEqual({r["arm"] for r in report["records"]}, set(arms.ARMS))
        self.assertEqual(report["sources"]["cache_hit"], 6)

        # Replay the metered call mix without repeating the Lean subprocesses.
        cases = [dict(split="A", source_month=f"2024-{m:02}", slice_key=dict(fleet="Yellow" if i else "Green"))
                 for m in range(1, 13) for i in range(17)]
        dev = [dict(split="G8", bundle_dir=str(self.base)) for _ in range(24)]
        forecast = runner.estimate_14a(cases, dev, report["records"] * 204)
        self.assertEqual(sum(g["calls"] for g in forecast["groups"].values()), 1908)
        self.assertEqual(forecast["groups"]["GTL-B"]["cost_usd"], 0)
        self.assertTrue(forecast["within_ceiling"])
        self.assertGreater(forecast["estimated_usd"], 0)
