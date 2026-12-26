# AMD-2026-12-12: final answer at the cap

Status: implemented on branch `claude/mpe-step-cap-fix` (base `main` 90297a37).
Amends: plan v3.4 / brief 4.5 agent-loop semantics (`pilot/agent_loop.py`).
Unchanged: the caps (8 inspection steps, 1,350 estimated evidence tokens; protocol
v2 step 4/5), how steps and tokens are counted, the truncation rule, max_tokens 2048,
the answer format, frozen prompts under `pilot/arms/prompts/`, `TOOL_USAGE_LINE`,
prices and budget caps. `TOOL_USAGE_LINE` and the frozen reviewer prompt keep the
words "the session ends" verbatim, for comparability with the frozen v3.0 prompts,
even though a final answer turn now follows.

## Change

Before: the moment the budget bound (step cap reached before the next request, a tool
return truncated at the token cap, or tool calls left over once the step cap was
reached) `run_session` returned ESCALATE-unresolved (`outcome "cap"`) without asking
the model again.

After: when the budget binds, no further tool runs and the budget does not change.

1. Every tool call of the last assistant message that was not run gets a tool message
   `error: inspection budget exhausted; this call was not run` (not a step, no tokens),
   so the transcript stays valid for the OpenAI-compatible API.
2. The harness appends one user message, `FINAL_ANSWER_PROMPT`: the budget is spent, no
   further tools will run, give the final answer from what has been read, ending with
   the three `DECISION` / `EARLIEST` / `CITED` lines. It names no decision preference
   and no arm.
3. Exactly one more request is sent, with the same tools list (`tools_sha256` and the
   request shape stay comparable; `Request` has no tool-choice field) and logged in the
   call log like every other call.
4. A parseable answer there gives the decision with `binding = true` and the new
   `session_outcome "answer_at_cap"`. Tool calls in that response (never run) or no
   parseable answer give ESCALATE-unresolved, `session_outcome "cap"`, with the
   response text as `raw_answer`.

A session whose budget already binds at loop start still runs no tool; it gets the
same single final turn. Answers before the cap keep `session_outcome "answer"`.

"At the cap an unresolved case is no publication, reported separately from deliberate
holds" still holds for the `"cap"` outcome. `"answer_at_cap"` rows are scored on their
label like any answer and count as binding for the binding rate (protocol v2 section
on binding rate: the reviewer hit a cap before reading all evidence).

## Reason

Protocol v2 designs evidence at about 3x the budget and requires a binding rate of at
least 50%, so binding is intended. The old loop turned nearly every binding session
into an unresolved escalation, so the experiment measured the loop, not the reviewer.

## Trace evidence (live run 2, 329 reviewer sessions)

- 320 sessions ended with `session_outcome "cap"` (ESCALATE-unresolved); 9 answered.
- Token cap (`evidence_tokens == 1350`) ended 219; step cap (8) ended 101.
- 125 sessions ended after only the 2nd model response: the model issued several
  parallel `open_item` calls whose returns crossed 1,350 tokens.
- In every capped session every model response carried tool calls; the model was never
  given a turn to decide.
- Output tokens max 839 (< max_tokens 2048): no truncation. 0 format failures.

## Arm neutrality

The rule is in `run_session` and applies identically to every arm and role, including
Arm D's second (reasoner) session. The final prompt is a module constant with no arm
or decision wording.

Known interaction (not a change of rule): before, a capped reviewer always escalated, so
Arm D's reasoner never ran after a cap. Now a reviewer that answers PUBLISH at the cap
with a mandatory finding triggers the reasoner as any PUBLISH does; that cell's
`session_outcome` follows the reasoner and `binding` stays true.

`binding`, not `session_outcome`, is therefore the cross-arm marker of a capped
session. Each decisions row also carries `reviewer_session_outcome`, always set: the
reviewer's own session outcome, which records the reviewer's `"answer_at_cap"` (or
`"cap"`) even when Arm D's reasoner decides. For arms without a reasoner it equals
`session_outcome`; errored rows carry `"error"` in both.

## Cost effect

At most one extra model call per bound session: a session makes at most step_cap + 1 = 9
requests. Arm D's reasoner is its own `run_session` with a fresh `Budget`, so it can
bind too and take its own final turn: an Arm D cell makes at most
2 x (step_cap + 1) = 18 requests, all under the one shared `max_session_cost_usd`
reservation of that cell. The per-session spend reservation is `max_session_cost_usd`
in the signed budget file, not code.

Operator decision: `max_session_cost_usd` stays 0.046 in `pilot/budget/live-budget.json`
and is NOT changed.

- OBSERVED (live run 2 spend ledger, `out-90297a372c36/spend.jsonl`, 564 reserve/settle
  pairs): max settled per-session cost $0.002646, median $0.000787, about 17x headroom
  below 0.046. The final call adds roughly one more request of similar size.
- A theoretical worst case (every output at `max_tokens` 2048, all input uncached) for
  9 calls exceeds 0.046, but the same worst case for 8 calls already sat at about the
  reservation (an Arm D cell's 18 calls even more so). SpendGuard `check_in_flight` runs
  before every further call, including each final turn: once the charges the session
  has made reach its reservation, the guard refuses the next call and aborts the run
  (fail-closed). The call that crosses the reservation still goes out, so a cell can go
  over its reservation by at most one call's cost.

Decision: the budget field is not tied to this fix; no re-sign needed.

## Effect on results

Live run 2 results are superseded for every analysis that depends on session outcomes
or labels. The next run under this amendment is exploratory/post-hoc: the loop change
was made after seeing live outcomes, so it is not a pre-registered confirmatory run.
