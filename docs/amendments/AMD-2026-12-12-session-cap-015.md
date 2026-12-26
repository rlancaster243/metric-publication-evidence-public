# AMD-2026-12-12: per-session budget reservation $0.15 (ops re-sign)

Status: implemented on branch `claude/mpe-session-cap-015` (base `main` 6f555f30).
Type: ops/budget change. NOT a protocol change: protocol v2 is not edited and the
protocol hash does not change.
Amends: `pilot/budget/live-budget.json` only.
Unchanged: `abort_usd` 100, `gemini_cap_usd` 20, `deepseek_balance_usd`,
`external_spend_usd`, `deepseek_external_spend_usd`, `run_id`, `price_table_sha256` and
prices (`pilot/prices.json`), all arms, the frozen prompts under `pilot/arms/prompts/`, the
step cap (16, AMD-2026-12-12-step-cap-16), the token cap (2,700,
AMD-2026-12-12-token-cap-2700), the sealed cases, and all code (`pilot/manifest.py`,
`pilot/spend.py`, `pilot/live.py`).

## Change

In `pilot/budget/live-budget.json` (only these two lines change):

1. `max_session_cost_usd`: 0.046 -> 0.15.
2. `approved_card`: `t1586u (Russell, Mesh chat, 2026-12-12 11:26 CT)` ->
   `t110u (Russell, ClaudeBot chat, 2026-12-12 19:27 CT); t1644s16403 (Russell, Mesh chat, about 2026-12-12 21:20 CT) [REPORTED]/agent-relayed`.

`approved_by` stays `rlancaster243`. Every other field is byte-identical.

## Approval

- [REPORTED] Russell, 2026-12-12 7:27 PM CT, ClaudeBot chat, card t110u: "(A) Let it finish as is,
  then re-sign at $0.15 per session for any later runs".
- Card t1644s16403, Mesh chat, about 2026-12-12 9:20 PM CT, answered "Re-sign MPE budget at
  $0.15". [REPORTED]/agent-relayed: not an owner-recorded approval in this repo.

The step-cap-16 and token-cap-2700 amendments left the budget file unchanged (operator
flag, scoped to those PRs); this amendment changes it under the approval above. Any further change to the budget file
needs its own approval.

## Cost

- COMPUTED (assumptions and formula as in AMD-2026-12-12-step-cap-16, "Cost effect"):
  worst case per session at 17 requests (step_cap 16 + 1) is about $0.1458. $0.15 covers
  it, with a margin of about $0.004. This is an approximate, not strict, upper bound
  (tool-call arguments, skipped-call and final-turn text are not counted).
- COMPUTED: An Arm D cell (two sessions under one reservation) has a worst case of about $0.29.
  $0.15 does NOT cover it. SpendGuard `check_in_flight` still runs before every call
  (including the final turn) and fails closed once a session's charges reach its
  reservation; the call that crosses the reservation can overshoot it by at most one
  call's cost.
  A refusal aborts the guard and stops the whole run (pilot/spend.py _refuse,
  pilot/pipeline.py FATAL_SESSION_ERRORS), so an Arm D cell above $0.15 ends the run,
  not only that cell; the same holds for a reviewer session if its cost exceeded $0.15.
- OBSERVED (run-5 records `out-6f555f304b02` and `out-6f555f304b02-r2`):
  - The first run-5 attempt (`live-run5.log`, EXIT 1) stopped after 197 reserve/settle
    pairs. Its last settle was exactly $0.046, the old reservation. The run's last error
    line is "transport error: URLError: <urlopen error timed out>" (live-run5.log:195),
    followed by the wrapper's missing-output warnings and EXIT 1; decisions.jsonl and
    summary.json were not written.
  - The completed rerun `out-6f555f304b02-r2` has 564 settles, 6 of them above $0.046;
    the max is $0.048247 (the crossing call's overshoot).
- OBSERVED: the first attempt's logged stop reason is a transport timeout, not a
  SpendGuard refusal (the ledger holds only reserve/settle events, no refuse event).
- INFERRED: the last settle equals the reservation exactly, which is what pipeline.py
  charges when a call raises (pipeline.py _SessionGuardedClient.complete: "A failed call
  may still have been billed: charge the full session reservation"), so it most likely
  records the timed-out call charged at the full reservation, not real usage. How much the
  provider actually billed for that call is UNKNOWN.

## Hashes and manifest

- Old budget sha256: `2afd7f6f1f14e1858cc07ce29c09e51cf2ccb56645b829d9028d9bc1dcecc798`.
- New budget sha256: recorded in the PR body and quoted on the go/no-go card (not written
  here, since this file is not part of the budget file).
- The budget sha256 is pinned per run via `--budget-sha256` (the `pilot-run` workflow
  input `budget_sha256`, `scripts/pilot-live-local.sh` argument 3) and recorded in that
  run's manifest; it is not stored in the repo. No manifest ruling is needed because this
  is not a protocol or cap change. The protocol hash is unchanged.
- Later runs must quote the new hash; the old hash no longer matches the file and
  `load_budget` refuses it.

## Effect on results

None on the protocol. Runs 2 to 5 stay exploratory/post-hoc. References to
max_session_cost_usd 0.046 in protocol v2 (the step-5 amended notes) and in earlier
amendments describe the cap at that time; from this amendment on the cap is 0.15.
