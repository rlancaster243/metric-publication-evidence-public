# PRE-REGISTRATION 2026-12-12 (after run 6): errored sessions, ledger charges, call cost

Written and committed before any code change on this branch. Base: main
9a67663c98e76f9eee27568656b6d6cc0f2a4aad (run 6 ran on it). Sources: run-6 record
/workspace/mpe-pilot-run/out-9a67663c98e7/ (decisions.jsonl, calls.jsonl, spend.jsonl) and
live-run6.log; run-5 records out-6f555f304b02 (first attempt) and out-6f555f304b02-r2 and
live-run5.log. Traces only; the sealed truth was not opened. Authority: [REPORTED] /
agent-relayed, Orchestrator chat card t1656s16458, Russell 11:35 PM CT Dec 12: "ClaudeBot
diagnoses the 14 errored sessions and the full-cap ledger charges, review loop, no live calls,
then report". Not an owner-recorded approval in this repo. No prompt, scoring, arm, model,
price, cap or budget-file change.

## Readings

- OBSERVED: run 6 has 14 errored sessions (run 5 rerun: 6), every one error "ProviderError",
  replicate 0, spread over 7 arms (D 3, B+ 3, B 2, C 2, C-shuf 2, I 1, A 1). Fisher exact
  14/329 vs 6/329: two-sided p = 0.11, one-sided 0.055; not significant on counts alone.
- OBSERVED: errored sessions logged 0-7 successful DeepSeek calls before the failing one; 3
  failed on their first request, which carries no FINAL_ANSWER_PROMPT. All 2,207 logged
  DeepSeek calls are HTTP 200, attempts 1, latency max 9.2 s. A failed call writes no
  calls.jsonl row (agent_loop.py writes after client.complete returns).
- OBSERVED: errors are periodic in run order. Cumulative DeepSeek calls at each run-6 error:
  213, 339, 455, 561, 678, 1059, 1175, 1290, 1414, 1647, 1767, 1884, 1989, 2104; gaps
  126, 116, 106, 117, 381, 116, 115, 124, 233, 120, 117, 105, 115 (11 of 13 in 100-130; the
  other two are about 3x and 2x the period). Run 5 rerun gaps: 114, 114, 154, 109, 648. A
  Poisson process with the same rate puts about 9% of gaps in 100-130.
- OBSERVED: run 5's first attempt died during Gemini ranking (196 calls, all gemini-decision)
  with "transport error: URLError: <urlopen error timed out>" (live-run5.log:195).
- OBSERVED: the errored decision row keeps only the exception class name
  (pipeline.py _errored_row), so the run-6 failure kind (transport, HTTP status, parse) is
  not recorded anywhere.
- OBSERVED: post_with_retries (pilot/models/base.py) retries only HTTP statuses
  {429,500,502,503,504}; any transport exception becomes ProviderError on the first attempt
  with no retry. pilot/transport.py returns HTTPError as a status tuple, so a transport
  exception is a connect/send failure (urllib URLError) or a response-phase failure.

## Causes (pre-registered)

C1 (errors). INFERRED: the errored sessions are transient, periodic network failures
(most likely URLError connect/send timeouts, the class seen in run 5) that the client does
not retry, so one blip errors the whole session. Not the final-turn wording (first-request
failures, periodicity across arms, same period in run 5 before #41). The run-6 failure kind
is UNKNOWN because it was not recorded.

C2 (ledger). OBSERVED, by design: a call that raises is charged the full session reservation
(pipeline.py _SessionGuardedClient.complete; docs/G7-DRY-RUN.md "calls ... that fail, are
charged the full session reservation"; AMD-2026-12-12-session-cap-015). The 14 settles are
reservation + earlier calls = $4.2085, against $0.8635 for the other 550 session settles. The
jump from run 5 ($0.28 for 6 errors) is the reservation going 0.046 -> 0.30 (#40). spend.jsonl
"spent" is the guard's running total, starting at external_spend_usd 1.0 (spend.py _log,
docstring). Not a bug; not changed here (a change is proposed in the PR, not made).

C3 (cost_usd). OBSERVED: calls.jsonl cost_usd is null (not 0) on all rows: every caller
passes None (agent_loop.py run_session twice, system1.py rank). The per-call cost is computed
only inside the guarded clients and goes to the ledger.

## Changes (one per cause)

F1 (C1): retry a request the transport could not send (urllib URLError, not HTTPError), with
the existing backoff and MAX_RETRIES. Such a request never reached the provider, so it is not
billed and accounting is unchanged. A failure after the request was sent (read timeout, reset
while reading) keeps today's fail-closed behaviour (no retry, full reservation).
F1b (C1, diagnosability): the errored decision row also records a fixed-vocabulary error kind
(no provider text): transport_not_sent, transport, http_<status>, parse, key or other.
Scoring ignores it (score.q_value reads session_outcome only).
F3 (C3): calls.jsonl cost_usd records the same per-call cost the spend guard charges (null when
usage is estimated or the price is unknown, which the guard charges at the reservation).

## Falsifiers

- F1 is wrong if, offline, a URLError on attempt 1 followed by a 200 does not yield one
  successful Response with attempts = 2, or if a response-phase exception (TimeoutError,
  RemoteDisconnected) is retried, or if retries exceed MAX_RETRIES.
- C1 is falsified in run 7 if errored rows show kinds other than transport_not_sent (for
  example http_400 or parse) or if errors stay periodic at about the same rate with F1 in place
  (then the failures are response-phase or HTTP, and need their own cause).
- F3 is wrong if the sum of calls.jsonl cost_usd for any non-errored session differs from its
  spend.jsonl settle, or if a row with usage_estimated true has a non-null cost_usd.
- Any change to prompts, protocol hashes, scoring output on the existing fixtures, prices.json,
  arms, models or the budget file falsifies the "no protocol change" claim.

## Expected effect on run 7 (estimates)

If C1 holds: errored sessions fall from 14 toward 0-2, and the ledger loses about $0.30 per
avoided error (up to about $4.2), leaving about $0.9 of session spend plus Gemini ranking.

## Scope notes (added after code review, not a change of cause or falsifiers)

- F1 also applies to the Gemini ranker, because both adapters share post_with_retries.
- Worst-case wall time per call rises to (MAX_RETRIES+1) x timeout plus about 15 s of backoff
  (DeepSeek timeout 60 s, Gemini timeout 30 s).
- An unsent request that exhausts its retries is still charged the full session reservation
  (fail-closed, unchanged).
- Errors that cannot succeed on retry (TLS certificate failure, unknown DNS name, malformed URL)
  are also retried as RequestNotSent; this is billing-safe and costs only wall time.
