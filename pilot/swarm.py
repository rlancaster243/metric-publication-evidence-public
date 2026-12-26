"""Async session scheduler with 429 backoff and the reservation guard (brief MPE-V32-L3 §4.5).

run_sessions() starts sessions in job-id order under asyncio.Semaphore(concurrency).
Before each session it reserves max_session_cost on the SpendGuard; after the
session it settles the session's actual cost. After the first BudgetExceeded it
starts no new sessions, lets in-flight sessions finish, and returns
(results ordered by job id, sorted incomplete job ids).

Per-session reservation is the budget's max_session_cost_usd (SpendGuard
.max_session_cost_micro). Settlement charges the priced calls' sum plus one full
reservation for EVERY call that could not be priced (usage_estimated, or cost()
raised), never 0 and never one reservation shared by several unpriced calls. A call
that was already paid for is never dropped because pricing failed.

Pricing uses the budget's price overrides: the default cost function is built with
guard.price_overrides (an override may only fill a null price or raise a price).

A session that hits RateLimited is retried with backoff
min(cap, base * 2**attempt) + rng.random() through the injected async `sleep`
(tests use a fake clock; nothing here sleeps on its own).
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Iterable, Mapping

from pilot.models.base import BudgetExceeded, ModelClient, RateLimited, Request, Response
from pilot.spend import SpendGuard, cost_micro, from_micro, load_prices

CallFn = Callable[[Request], Awaitable[Response]]
CostFn = Callable[[Request, Response], int]  # micro-dollars


@dataclass(frozen=True)
class SessionJob:
    """One session. `session(call)` runs it, issuing every model call through `call`."""

    job_id: str
    session: Callable[[CallFn], Awaitable[Any]]
    provider: str = "deepseek"


@dataclass(frozen=True)
class SessionResult:
    job_id: str
    value: Any
    cost_usd: float
    calls: int
    started: float
    finished: float


def default_cost_fn(prices: Mapping[str, Any] | None = None, overrides: Mapping[str, Any] | None = None) -> CostFn:
    table = prices if prices is not None else load_prices()

    def _cost(req: Request, resp: Response) -> int:
        return cost_micro(req.model, resp.usage, table, overrides)

    return _cost


async def run_sessions(
    jobs: Iterable[SessionJob],
    client: ModelClient,
    guard: SpendGuard,
    concurrency: int,
    clock: Callable[[], float],
    sleep: Callable[[float], Awaitable[Any]],
    rng: Any,
    *,
    cost_fn: CostFn | None = None,
    max_rate_limit_retries: int = 5,
    backoff_base: float = 1.0,
    backoff_cap: float = 60.0,
    use_threads: bool = True,
) -> tuple[list[SessionResult], list[str]]:
    if concurrency < 1:
        raise ValueError("concurrency must be >= 1")
    ordered = sorted(jobs, key=lambda j: j.job_id)
    ids = [j.job_id for j in ordered]
    if len(set(ids)) != len(ids):
        raise ValueError("job ids must be unique")
    cost = cost_fn if cost_fn is not None else default_cost_fn(overrides=guard.price_overrides)
    reservation = guard.max_session_cost_micro
    sem = asyncio.Semaphore(concurrency)
    results: dict[str, SessionResult] = {}
    incomplete: set[str] = set()
    tasks: list[asyncio.Task] = []

    async def _complete(req: Request) -> Response:
        attempt = 0
        while True:
            try:
                if use_threads:
                    return await asyncio.to_thread(client.complete, req)
                return client.complete(req)
            except RateLimited:
                if attempt >= max_rate_limit_retries:
                    raise
                delay = min(backoff_cap, backoff_base * (2 ** attempt)) + rng.random()
                attempt += 1
                await sleep(delay)

    async def _run(job: SessionJob, token: str) -> None:
        priced = 0
        unpriced_calls = 0
        calls = 0

        async def call(req: Request) -> Response:
            nonlocal priced, unpriced_calls, calls
            resp = await _complete(req)
            calls += 1
            if resp.usage_estimated:
                unpriced_calls += 1
            else:
                try:
                    priced += cost(req, resp)
                except Exception:  # noqa: BLE001 - a paid call is never dropped; charge a reservation
                    unpriced_calls += 1
            return resp

        def charged() -> int:
            return priced + unpriced_calls * reservation

        started = clock()
        try:
            value = await job.session(call)
        except Exception:  # noqa: BLE001 - the session is marked incomplete
            incomplete.add(job.job_id)
        else:
            results[job.job_id] = SessionResult(job.job_id, value, from_micro(charged()), calls, started, clock())
        finally:
            guard.settle_micro(token, charged())
            sem.release()

    for job in ordered:
        await sem.acquire()
        if guard.aborted:
            sem.release()
            incomplete.add(job.job_id)
            continue
        try:
            token = guard.reserve_micro(reservation, job.provider)
        except BudgetExceeded:
            sem.release()
            incomplete.add(job.job_id)
            continue
        tasks.append(asyncio.create_task(_run(job, token)))

    if tasks:
        await asyncio.gather(*tasks)
    return [results[k] for k in sorted(results)], sorted(incomplete)
