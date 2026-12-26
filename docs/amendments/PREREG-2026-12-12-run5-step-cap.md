# PRE-REGISTRATION 2026-12-12 (run 5): reviewer step cap

Written and committed before any code change on this branch. Base: main
06cfac623cecabc356cb1a22ba7b977e53fc6e3c. Source: run-4 record
/workspace/mpe-pilot-run/out-06cfac623cea/ (decisions.jsonl, calls.jsonl, spend.jsonl,
summary.json) and, for comparison, the run-3 record out-fdc83a8338a6/. Traces only; the
sealed truth was not opened. Authority: [REPORTED] Russell, "Make next steps", 4:40 PM CT
Dec 12 (Mesh's chat), a reply to Mesh's run-4 report that offered a higher step cap as run 5;
not an owner-recorded approval in this repo. Run 5 is exploratory/post-hoc.

## Run-4 reading (OBSERVED, re-verified from the record)

- 329 decisions: HOLD 304, PUBLISH 25. Outcomes: answer_at_cap 319, answer 10.
- Clean false holds (summary.json, clean_false_holds_without_escalate), run 3 -> run 4:
  A 26->25, B 27->22, B+ 27->27, C 29->27, C-shuf 29->27, D 29->27, I 29->24. Total 196 -> 179.
- Median evidence_tokens 1,350 (run 3) -> 1,741 (run 4); mean steps 5.43 -> 7.65. Per-arm
  run-4 medians: A 1,371, B 1,752, B+ 1,495, C 1,716, C-shuf 1,589, D 2,461, I 1,791.
- Binding cap flipped. Sessions at the cap: step cap 8 reached in 263, token cap 2,700 in 67,
  both in 11 (so step-only 252, token-only 56). Step-capped sessions read a median of 1,554
  tokens (about 196 per step), minimum 294.
- 10 sessions answered before any cap, all HOLD, on 6 cases (C684d9ada51, C75ccf3d0a5,
  Ce32cf8192b, C1aa0cc1889, C276f414c17, Cb78c5e4871). Whether any of those cases is clean is
  UNKNOWN from the traces (labels are sealed). Mesh reports that no clean case was answered
  before the cap, which I did not verify; if so, B cannot be tested by pre-cap answers.
- PUBLISH rose 7 -> 25. By cap kind: step-only 24, token-only 1, none at both. PUBLISH
  sessions read 670-2,700 tokens (median 1,482).
- Defects caught per arm (run 3 -> 4, of 9 each). Numeric: A 1->2, B 1->2, B+ 0->0, C 2->1,
  C-shuf 1->2, D 1->2, I 0->0. Process: A 0->0, B 9->9, B+ 8->9, C 9->8, C-shuf 9->9, D 9->9, I 9->9.
- Calls 2,032 (reviewer 1,797, ranker 235). Settled spend $0.7389 (summary.json spend_usd
  1.7389 includes the $1.00 external spend in the budget file). Max settled session cost
  $0.003047. No SpendGuard abort rows in the ledger. First-request input max 1,464.

UNKNOWN: HOLD rationale text and which items were opened (still not logged), per-case
clean/defective labels (sealed), and run-to-run sampling noise (one replicate; per-arm
changes of 1-2 cases are within what I cannot separate from noise).

## Call (INFERRED)

Cause A (the evidence budget) is supported but not confirmed. Median evidence_tokens (1,741)
is under the 1,800 bar set before run 4, so A is neither confirmed nor ruled out by run 4.
The token cap is no longer the main limit (67 of 329 reach it); the step cap now binds in 263,
and 252 sessions end under 2,700 tokens. The remaining lever consistent with A is the 8-step
cap. A change to the frozen prompt is not made here and is Russell's call.

What supports A (OBSERVED): when the read volume rose (median 1,350 -> 1,741), clean false
holds fell 196 -> 179 and PUBLISH rose 7 -> 25; 24 of 25 PUBLISHes came from step-capped
sessions that had not reached 2,700 tokens, i.e. verdicts changed with more reading while
the prompt stayed the same. What does not yet support it: B+ did not move, the fall is 17 of
203 clean cells (8%), and per-arm changes are small.

## New step cap and why

Decision: STEP_CAP 8 -> 16 for every arm and role (token cap stays 2,700).

- At each session's own observed rate (tokens per step, step-capped sessions extrapolated
  linearly), the share of sessions that would reach 2,700 tokens is 20% at 8 steps (the
  observed 67 of 329), 31% at 10, 46% at 12, 60% at 14, 68% at 16, 84%
  at 20, 88% at 24. The projected median evidence_tokens reaches 2,700 at 14 steps and is
  2,606 at 12. Projected steps to reach 2,700 for step-capped sessions: p25 12, p50 14, p75 19,
  p90 25.
- 16 is the smallest round number (a doubling) at or above the projected median (14) that
  leaves a majority (68%) of sessions able to reach the token cap, so the step cap stops being
  the dominant limit while the token cap still binds a clear majority of sessions. 20 would
  also pass that test, but worst-case cost grows with the square of the step count (history is
  resent each request), and no trace evidence says more than 16 is needed. 16 is a judgement
  inside that range, not a derived optimum.
- All of this is INFERRED: it extrapolates a linear read rate and assumes that a model that is
  allowed more steps keeps reading rather than answering earlier.
- Protocol v2 step 5 derived 8 steps as "one step per tool call" for a five-minute human
  review. 16 is a modelling choice, not a measurement; the five-minute equivalence no longer
  holds (already broken for tokens by the 2,700 amendment).

## Falsifiers for run 5 (pre-registered)

Prompts, final-turn text, token cap, prices and budget file unchanged; step cap 16.

- Check 1 (the change did what it was meant to): median evidence_tokens must clearly pass
  1,800. Pre-registered threshold: median >= 2,200 (projection 2,700). If the median stays
  at or below 2,200, the change did not alter reading and run 5 says nothing about A either way
  (inconclusive, not a ruling).
- A is ruled out if check 1 holds and clean false holds fall by at most 2 of 29 versus run 4 in
  every one of the 7 arms. The frozen prompt then becomes the lead suspect; changing it is
  Russell's call, not made by this repo workflow.
- A is supported if check 1 holds and clean false holds fall by at least 5 of 29 versus run 4 in at
  least 4 of 7 arms. Anything between is "weakly supported, not confirmed".
- B (final-turn text) stays untestable unless some clean case is answered before the cap; the
  run-4 record has none of that kind identified.
- Binding-rate rule for H4 is unchanged: if binding (either cap) is below 50%, Arm C is reported
  as untested. Expected binding stays near or above 90% because the token cap still binds the
  majority and the step cap the rest (INFERRED).

## Conflicts recorded

- The frozen reviewer_common.txt says "8 steps and 1350 estimated tokens"; it is not edited. The
  harness TOOL_USAGE_LINE (not frozen) already states the real caps and will state 16 steps and
  2,700 tokens. The reviewer sees both lines, so the frozen text is now wrong on both numbers;
  the effect is UNKNOWN. If run 5 behaves as if 8 steps were still the limit (for example median
  steps stay near 8), that stale frozen line is the first suspect and needs Russell's decision.
- The System 1 ranker cutoff (pilot/system1.py BUDGET_TOKENS 1350) is unchanged and not
  coupled to the reviewer step cap (checked in the amendment).
- Worst-case cost grows with the step cap; see the amendment. The budget file is not re-signed.
