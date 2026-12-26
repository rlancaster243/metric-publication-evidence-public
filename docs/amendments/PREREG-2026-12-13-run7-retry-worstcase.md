# PREREG 2026-12-13: run 7 errors, one retry with worst-case charge for failed attempts

Authority: [REPORTED] Russell, Orchestrator · Mastermind card, about 06:42 CT 2026-12-13, option A:
"A: retry once at any step, charge the failed attempt its per-call worst case (~$0.01) instead of $0.30
(the deferred charging change), review loop, and I approve ClaudeBot merging it pinned with
--match-head-commit once green and review-clean, then run 8". This supersedes the earlier deferral of the
charging change and the "do not amend docs/G7-DRY-RUN.md" rule for this change only.

Committed before any code change.

## Cause (OBSERVED from run 7 aggregates, main 3f39d1f7, out-3f39d1f766aa)

- 11 of 329 sessions errored. All 11: error ProviderError, error_kind "transport", which is a response-phase
  failure. The request was sent, then the response failed (timeout, RemoteDisconnected, IncompleteRead,
  connection reset). None were transport_not_sent, so the PR #42 RequestNotSent retry never fired.
- The drops happen mid-session, not on the first call. Each errored cell logged 1 to 10 successful reviewer
  calls in one session before the failure (1,1,2,3,4,4,4,6,6,7,10). "steps 0" in errored rows is written as
  a constant by _errored_row and is not evidence.
- Each errored session settled at the $0.30 reservation plus its earlier priced calls ($0.300155 to
  $0.303115, sum $3.3123). That is $3.31 of the $4.14 ledger. Real priced cost (calls.jsonl cost_usd) was $0.8434.
- INFERRED: the drops are transient network or provider failures that one retry usually clears.

## Change (one cause, arm-neutral)

1. In the session guarded client (pipeline level, above post_with_retries, so the spend guard sees
   every attempt), a call that fails with a transport ProviderError (kind "transport") is retried exactly
   once, at any step of the session. Other errors are not retried. RequestNotSent keeps its own
   transport-level retry, unchanged.
2. Charging rule change: a failed transport attempt is charged its per-call worst case, not the full $0.30
   session reservation. The worst case is computed fail-closed: an upper bound on input tokens from the
   request size, priced at the highest input rate, plus the request's max output tokens at the output
   rate, from pilot/prices.json and the budget's price overrides. The charging rule for an unpriceable call
   stays the full reservation. Other failure kinds keep the full-reservation charge.
3. Before the retry, the guard's in-flight check sees all charges so far, including the failed attempt.
   If the retry's worst case could take the session past its reservation, the session errors fail-closed
   and is not retried. The run is not aborted unless the existing global spend rules (threshold, DeepSeek
   balance, Gemini cap, guard already aborted) say so.
4. A retry marker and the raw exception class name go into calls.jsonl and into the errored or retried
   session records.

Unchanged: budget file (sha256 b61211447d9791af4e5ffa293306a8b2dc4a24048950b1effb380632d437e976), $100
abort, $20 Gemini cap, $0.30 session cap, prices.json, prompts, scoring, arms, models and sealed cases.

## Run 8 expectation

- Errored sessions fall to about those whose retry also fails. If drops are independent at the run-7 rate
  (about 11 per 2,214 reviewer calls), that is about 0 to 1.
- Ledger lands near real priced cost plus a small worst-case charge per failed attempt (each a few cents
  at most), far below run 7's $4.14.

## Falsifiers

- Errored sessions persist at a rate similar to run 7 (for example 6 or more of about 329).
- Retries rarely succeed (fewer than half of retried calls succeed).
- Errored rows show an error_kind other than "transport", or the raw class shows a cause that is not a
  transport drop.
- The ledger stays far above real priced cost (for example more than real cost + $1.00).
