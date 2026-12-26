# AMD-2026-12-12: per-session budget reservation $0.30 (ops re-sign)

Status: implemented on branch `claude/mpe-session-cap-030` (base `main` afed98e).
Type: ops/budget change. NOT a protocol change: protocol v2 is not edited and the
protocol hash does not change.
Follows: AMD-2026-12-12-session-cap-015 (PR #39, which set the cap to 0.15).
Amends: `pilot/budget/live-budget.json` only.
Unchanged: `abort_usd` 100, `gemini_cap_usd` 20, `deepseek_balance_usd`,
`external_spend_usd`, `deepseek_external_spend_usd`, `run_id`, `price_table_sha256` and
prices (`pilot/prices.json`), all arms, the frozen prompts under `pilot/arms/prompts/`, the
step cap (16, AMD-2026-12-12-step-cap-16), the token cap (2,700,
AMD-2026-12-12-token-cap-2700), the protocol, the sealed cases, and all code
(`pilot/manifest.py`, `pilot/spend.py`, `pilot/live.py`, `pilot/pipeline.py`).

## Change

In `pilot/budget/live-budget.json` (only these two lines change):

1. `max_session_cost_usd`: 0.15 -> 0.30.
2. `approved_card`: the existing value is kept and
   `; t112u/t113u (Russell, ClaudeBot chat, 2026-12-12 21:46 CT) owner-recorded in this chat`
   is appended.

`approved_by` stays `rlancaster243`. Every other field is byte-identical.

## Approval

- Russell, 2026-12-12 9:46 PM CT, ClaudeBot chat, cards t112u "Overspending is approved"
  and t113u "I want it to continue". Both reply to the flag that Arm D's worst case
  (about $0.29) exceeds $0.15 and that a refusal stops the whole run. Owner-recorded in
  ClaudeBot's chat.
- Decision (logged, autonomous): raise 0.15 -> 0.30 so a run continues through the
  computed worst case instead of stopping on a refusal.

SpendGuard code is NOT changed. Any further change to the budget file needs its own
approval.

## Cost

- COMPUTED (assumptions and formula as in AMD-2026-12-12-step-cap-16, "Cost effect"):
  worst case per reviewer session at 17 requests (step_cap 16 + 1) is about $0.1458,
  under $0.30. This is an approximate, not strict, upper bound (tool-call arguments,
  skipped-call and final-turn text are not counted).
- COMPUTED: an Arm D cell (two sessions under one reservation, up to 34 requests) has a
  worst case of about $0.29, at or under $0.30, with a margin of about $0.01. Because the
  bound is approximate, this margin is thin.
- SpendGuard `check_in_flight` still runs before every call (including the final turn)
  and fails closed once a session's charges reach its reservation; the call that crosses
  the reservation can overshoot it by at most one call's cost.
- A refusal still aborts the guard and stops the whole run (pilot/spend.py _refuse,
  pilot/pipeline.py FATAL_SESSION_ERRORS), not only that cell. This amendment does not
  change that behaviour; it only raises the reservation so the computed worst case fits.
- The $100 abort (`abort_usd`) is still the hard stop on total run spend, and the $20
  Gemini cap (`gemini_cap_usd`) is unchanged.

## Hashes and manifest

- Old budget sha256: `381af445b8c1679c70c246a44f98807d82c745910ed24896b0d08f87c058f4d9`.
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
max_session_cost_usd 0.046 in protocol v2 (the step-5 amended notes), and to 0.046 or
0.15 in earlier amendments, describe the cap at that time; from this amendment on the
cap is 0.30.
