import asyncio
import json
import random
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

from pilot import spend
from pilot.models.base import Message, RateLimited, Request, Response, Usage
from pilot.swarm import SessionJob, run_sessions
from pilot.tests import netguard


def setUpModule():
    netguard.block()


def make_request(job_id):
    return Request(
        provider="deepseek",
        model="deepseek-flash",
        messages=(Message("user", job_id),),
        tools=(),
        temperature=0.0,
        seed=None,
        max_tokens=64,
        thinking_mode=False,
        response_format=None,
        user_id="u-" + job_id,
        role="reviewer",
        session_id="s-" + job_id,
    )


def response(text):
    return Response(text, (), "deepseek-flash", Usage(0, 100, 10), 0, 200, 1, "0" * 64)


class FakeClient:
    """Thread-safe fake. `rate_limit_first` maps job text -> number of 429s before success."""

    def __init__(self, rate_limit_first=None, respond=None):
        self.respond = respond
        self.lock = threading.Lock()
        self.calls = []
        self.pending_429 = dict(rate_limit_first or {})

    def complete(self, req):
        key = req.messages[0].content
        with self.lock:
            self.calls.append(key)
            if self.pending_429.get(key, 0) > 0:
                self.pending_429[key] -= 1
                raise RateLimited("HTTP 429", status=429)
        if self.respond is not None:
            return self.respond(req)
        return response("ok:" + key)


class FakeTime:
    def __init__(self):
        self.now = 0.0
        self.sleeps = []

    def clock(self):
        return self.now

    async def sleep(self, s):
        self.sleeps.append(s)
        self.now += s


def budget(**over):
    d = dict(
        abort_usd=100.0,
        gemini_cap_usd=20.0,
        deepseek_balance_usd=0.46,
        external_spend_usd=0.0,
        deepseek_external_spend_usd=0.0,
        max_session_cost_usd=0.046,
    )
    d.update(over)
    return SimpleNamespace(**d)


def jobs(n, tracker=None):
    out = []
    for i in range(n):
        job_id = f"job-{i:02d}"

        async def session(call, job_id=job_id):
            if tracker is not None:
                tracker["now"] += 1
                tracker["max"] = max(tracker["max"], tracker["now"])
            await asyncio.sleep(0)  # yield so sessions overlap; no real waiting
            resp = await call(make_request(job_id))
            if tracker is not None:
                tracker["now"] -= 1
            return resp.text

        out.append(SessionJob(job_id, session))
    return out


def gemini_job(job_id):
    async def session(call):
        req = Request(
            provider="gemini-decision",
            model="gemini-decision-1",
            messages=(Message("user", job_id),),
            tools=(),
            temperature=0.0,
            seed=None,
            max_tokens=0,
            thinking_mode=False,
            response_format="decisions:" + "0" * 64,
            user_id="u-" + job_id,
            role="judge",
            session_id="s-" + job_id,
        )
        await call(req)
        return job_id

    return SessionJob(job_id, session, provider="gemini-decision")


FLAT_COST = lambda req, resp: 46_000  # each session costs exactly its reservation


class SwarmTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ledger = Path(self.tmp.name) / "ledger.jsonl"

    def run_swarm(self, job_list, client, guard, **kw):
        t = FakeTime()
        kw.setdefault("cost_fn", FLAT_COST)
        kw.setdefault("use_threads", False)
        result = asyncio.run(
            run_sessions(job_list, client, guard, kw.pop("concurrency", 4), t.clock, t.sleep, random.Random(0), **kw)
        )
        return result, t

    def test_budget_for_ten_of_twenty(self):
        guard = spend.SpendGuard(budget(), ledger_path=self.ledger)
        tracker = {"now": 0, "max": 0}
        (results, incomplete), _ = self.run_swarm(list(reversed(jobs(20, tracker))), FakeClient(), guard)
        self.assertEqual([r.job_id for r in results], [f"job-{i:02d}" for i in range(10)])
        self.assertEqual(incomplete, [f"job-{i:02d}" for i in range(10, 20)])
        self.assertTrue(guard.aborted)
        self.assertLessEqual(tracker["max"], 4)
        self.assertGreater(tracker["max"], 1)
        lines = [json.loads(x) for x in self.ledger.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(sum(1 for l in lines if l["event"] == "reserve"), 10)
        limit = min(guard.threshold_micro, guard.balance_micro)
        for l in lines:
            self.assertLessEqual(spend.to_micro(l["spent"]) + spend.to_micro(l["reserved"]), limit)
        self.assertEqual(guard.spent_micro, 460_000)

    def test_results_ordered_by_job_id_regardless_of_completion(self):
        guard = spend.SpendGuard(budget(deepseek_balance_usd=10.0))
        out = []
        for i, delay_steps in enumerate([5, 0, 3, 1]):
            job_id = f"job-{i}"

            async def session(call, job_id=job_id, steps=delay_steps):
                for _ in range(steps):
                    await asyncio.sleep(0)
                await call(make_request(job_id))
                return job_id

            out.append(SessionJob(job_id, session))
        (results, incomplete), _ = self.run_swarm(out, FakeClient(), guard)
        self.assertEqual([r.job_id for r in results], ["job-0", "job-1", "job-2", "job-3"])
        self.assertEqual(incomplete, [])

    def test_429_backoff_uses_fake_sleep_only(self):
        guard = spend.SpendGuard(budget(deepseek_balance_usd=10.0))
        client = FakeClient(rate_limit_first={"job-00": 2})
        (results, incomplete), t = self.run_swarm(jobs(1), client, guard, backoff_base=1.0, backoff_cap=60.0)
        self.assertEqual(incomplete, [])
        self.assertEqual(client.calls, ["job-00"] * 3)
        rng = random.Random(0)
        self.assertEqual(t.sleeps, [1.0 + rng.random(), 2.0 + rng.random()])

    def test_backoff_is_capped(self):
        guard = spend.SpendGuard(budget(deepseek_balance_usd=10.0))
        client = FakeClient(rate_limit_first={"job-00": 4})
        (_, incomplete), t = self.run_swarm(jobs(1), client, guard, backoff_base=1.0, backoff_cap=3.0)
        self.assertEqual(incomplete, [])
        self.assertTrue(all(s < 4.0 for s in t.sleeps))
        self.assertEqual([int(s) for s in t.sleeps], [1, 2, 3, 3])

    def test_persistent_429_marks_job_incomplete_and_settles(self):
        guard = spend.SpendGuard(budget(deepseek_balance_usd=10.0))
        client = FakeClient(rate_limit_first={"job-00": 100})
        (results, incomplete), t = self.run_swarm(jobs(2), client, guard, max_rate_limit_retries=3)
        self.assertEqual(incomplete, ["job-00"])
        self.assertEqual([r.job_id for r in results], ["job-01"])
        self.assertEqual(len(t.sleeps), 3)
        self.assertEqual(guard.reserved_micro, 0)

    def test_threaded_default_path(self):
        guard = spend.SpendGuard(budget(deepseek_balance_usd=10.0))
        (results, incomplete), _ = self.run_swarm(jobs(6), FakeClient(), guard, use_threads=True, concurrency=3)
        self.assertEqual(len(results), 6)
        self.assertEqual(incomplete, [])

    def test_reservation_comes_from_budget_max_session_cost(self):
        guard = spend.SpendGuard(budget(max_session_cost_usd=0.1), ledger_path=self.ledger)
        (results, incomplete), _ = self.run_swarm(jobs(12), FakeClient(), guard, concurrency=1)
        lines = [json.loads(x) for x in self.ledger.read_text(encoding="utf-8").splitlines()]
        reserves = [l for l in lines if l["event"] == "reserve"]
        self.assertTrue(reserves)
        self.assertTrue(all(l["usd"] == 0.1 for l in reserves))
        # 0.046 settles each; reserve passes while 0.046*n + 0.1 <= 0.46, so n = 0..7 -> 8 sessions.
        self.assertEqual(len(results), 8)
        self.assertEqual(len(incomplete), 4)

    def test_paid_call_with_zero_output_tokens_is_priced_not_dropped(self):
        def respond(req):
            return Response("{}", (), "gemini-decision-1", Usage(0, 1000, 0), 0, 200, 1, "0" * 64)

        guard = spend.SpendGuard(budget())
        (results, incomplete), _ = self.run_swarm(
            [gemini_job("job-00")], FakeClient(respond=respond), guard, cost_fn=None
        )
        self.assertEqual(incomplete, [])
        self.assertEqual(results[0].cost_usd, 0.0001)
        self.assertEqual(guard.spent_micro, 100)

    def test_unpriceable_call_charges_the_reservation(self):
        def respond(req):  # output tokens > 0 on a null output price: cost() raises
            return Response("{}", (), "gemini-decision-1", Usage(0, 1000, 7), 0, 200, 1, "0" * 64)

        guard = spend.SpendGuard(budget())
        (results, incomplete), _ = self.run_swarm(
            [gemini_job("job-00")], FakeClient(respond=respond), guard, cost_fn=None
        )
        self.assertEqual(incomplete, [])
        self.assertEqual(results[0].cost_usd, 0.046)
        self.assertEqual(guard.spent_micro, 46_000)
        self.assertEqual(guard.reserved_micro, 0)

    def test_usage_estimated_response_charges_the_reservation(self):
        def respond(req):
            return Response("ok", (), "deepseek-flash", Usage(0, 0, 0), 0, 200, 1, "0" * 64, usage_estimated=True)

        guard = spend.SpendGuard(budget())
        (results, incomplete), _ = self.run_swarm(jobs(1), FakeClient(respond=respond), guard, cost_fn=None)
        self.assertEqual(incomplete, [])
        self.assertEqual(results[0].cost_usd, 0.046)
        self.assertEqual(guard.spent_micro, 46_000)

    def test_each_estimated_call_reserves_its_own_full_amount(self):
        # PA's repro: 5 DeepSeek calls of 50k input and 16k output tokens.
        def real(req):
            return Response("ok", (), "deepseek-flash", Usage(0, 50_000, 16_000), 0, 200, 1, "0" * 64)

        def estimated(req):
            return Response("ok", (), "deepseek-flash", Usage(0, 50_000, 16_000), 0, 200, 1, "0" * 64, usage_estimated=True)

        async def five_calls(call):
            for i in range(5):
                await call(make_request(f"call-{i}"))
            return "done"

        costs = {}
        for name, respond in (("real", real), ("estimated", estimated)):
            guard = spend.SpendGuard(budget(deepseek_balance_usd=10.0))
            (results, incomplete), _ = self.run_swarm(
                [SessionJob("job-00", five_calls)], FakeClient(respond=respond), guard, cost_fn=None
            )
            self.assertEqual(incomplete, [])
            costs[name] = (results[0].cost_usd, guard.spent_micro)
        # per call: 50,000 * 0.30/1e6 + 16,000 * 1.20/1e6 = 0.0342 USD; five calls = 0.171
        self.assertEqual(costs["real"], (0.171, 171_000))
        # five estimated calls charge five full reservations (5 * 0.046), not one
        self.assertEqual(costs["estimated"], (0.23, 230_000))
        self.assertGreaterEqual(costs["estimated"][1], costs["real"][1])

    def test_mixed_priced_and_unpriced_calls_charge_priced_plus_one_reservation_each(self):
        def respond(req):
            return Response("ok", (), "deepseek-flash", Usage(0, 0, 0), 0, 200, 1, "0" * 64)

        costs = iter([30_000, None, None])

        def cost_fn(req, resp):
            value = next(costs)
            if value is None:
                raise ValueError("unpriceable")
            return value

        async def three_calls(call):
            for i in range(3):
                await call(make_request(f"call-{i}"))
            return "done"

        guard = spend.SpendGuard(budget(max_session_cost_usd=0.01, deepseek_balance_usd=10.0))
        (results, _), _ = self.run_swarm(
            [SessionJob("job-00", three_calls)], FakeClient(respond=respond), guard, cost_fn=cost_fn
        )
        # 30,000 priced + 2 unpriced calls * 10,000 reservation
        self.assertEqual(guard.spent_micro, 50_000)
        self.assertEqual(results[0].cost_usd, 0.05)

    def test_deepseek_output_override_changes_the_settled_cost(self):
        def respond(req):
            return Response("ok", (), "deepseek-flash", Usage(0, 0, 20_000), 0, 200, 1, "0" * 64)

        base = spend.SpendGuard(budget(deepseek_balance_usd=10.0))
        (results, _), _ = self.run_swarm(jobs(1), FakeClient(respond=respond), base, cost_fn=None)
        self.assertEqual(results[0].cost_usd, 0.024)  # 20,000 * 1.20 / 1e6
        self.assertEqual(base.spent_micro, 24_000)

        over = {"deepseek-flash": {"output_per_m": 10.0}}
        guard = spend.SpendGuard(budget(deepseek_balance_usd=10.0, price_overrides=over))
        self.assertEqual(guard.price_overrides, over)
        (results, _), _ = self.run_swarm(jobs(1), FakeClient(respond=respond), guard, cost_fn=None)
        self.assertEqual(results[0].cost_usd, 0.2)  # 20,000 * 10.0 / 1e6
        self.assertEqual(guard.spent_micro, 200_000)

    def test_gemini_null_output_price_override_prices_the_call(self):
        def respond(req):
            return Response("{}", (), "gemini-decision-1", Usage(0, 0, 100_000), 0, 200, 1, "0" * 64)

        base = spend.SpendGuard(budget())
        (results, _), _ = self.run_swarm([gemini_job("job-00")], FakeClient(respond=respond), base, cost_fn=None)
        self.assertEqual(results[0].cost_usd, 0.046)  # null price: cost() raises, the reservation is charged

        over = {"gemini-decision-1": {"output_per_m": 1.0}}
        guard = spend.SpendGuard(budget(price_overrides=over))
        (results, _), _ = self.run_swarm([gemini_job("job-00")], FakeClient(respond=respond), guard, cost_fn=None)
        self.assertEqual(results[0].cost_usd, 0.1)  # 100,000 * 1.0 / 1e6
        self.assertEqual(guard.spent_micro, 100_000)

    def test_lowering_override_is_refused_by_the_guard(self):
        with self.assertRaises(ValueError):
            spend.SpendGuard(budget(price_overrides={"deepseek-flash": {"output_per_m": 0.5}}))

    def test_priced_sum_and_one_unpriced_call(self):
        def respond(req):
            return Response("ok", (), "deepseek-flash", Usage(0, 0, 0), 0, 200, 1, "0" * 64)

        costs = iter([30_000, 0])

        def cost_fn(req, resp):
            value = next(costs)
            if value == 0:
                raise ValueError("unpriceable")
            return value

        async def two_calls(call):
            await call(make_request("a"))
            await call(make_request("b"))
            return "done"

        guard = spend.SpendGuard(budget(max_session_cost_usd=0.01))
        (results, _), _ = self.run_swarm(
            [SessionJob("job-00", two_calls)], FakeClient(respond=respond), guard, cost_fn=cost_fn
        )
        # priced 30,000 micro-dollars plus one full 10,000 reservation for the unpriced call.
        self.assertEqual(guard.spent_micro, 40_000)
        self.assertEqual(results[0].cost_usd, 0.04)

    def test_failed_session_still_settles_priced_calls(self):
        async def fails_after_one_call(call):
            await call(make_request("job-00"))
            raise RuntimeError("session bug")

        guard = spend.SpendGuard(budget())
        (results, incomplete), _ = self.run_swarm(
            [SessionJob("job-00", fails_after_one_call)], FakeClient(), guard
        )
        self.assertEqual((results, incomplete), ([], ["job-00"]))
        self.assertEqual(guard.spent_micro, 46_000)
        self.assertEqual(guard.reserved_micro, 0)

    def test_duplicate_ids_and_bad_concurrency_refused(self):
        guard = spend.SpendGuard(budget())
        j = jobs(1)
        with self.assertRaises(ValueError):
            self.run_swarm(j + j, FakeClient(), guard)
        with self.assertRaises(ValueError):
            self.run_swarm(jobs(1), FakeClient(), guard, concurrency=0)


if __name__ == "__main__":
    unittest.main()
