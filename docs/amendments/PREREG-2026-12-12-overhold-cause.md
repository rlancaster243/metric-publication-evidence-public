# PRE-REGISTRATION 2026-12-12: cause of over-holding in live run 3

Written and committed before any code change on this branch. Base: main
fdc83a8338a6210c8996cb96b9754252a1f7dea3. Source: run-3 record
`/workspace/mpe-pilot-run/out-fdc83a8338a6/` (decisions.jsonl, calls.jsonl,
spend.jsonl, summary.json, bundles/) only. Sealed truth was not opened, so per-case
clean/defective labels are unavailable; per-arm clean counts come from summary.json.

## What run 3 showed (OBSERVED)

- 329 decisions: HOLD 322, PUBLISH 7, ESCALATE 0. Outcomes: answer_at_cap 321, answer 8.
- Clean false holds per arm (summary.json): A 26/29, B 27/29, B+ 27/29, C 29/29,
  C-shuf 29/29, D 29/29, I 29/29. Numeric defects caught 0-2 of 9 per arm.
- Binding cap: token cap (evidence_tokens = 1350) 239 sessions, step cap (8) 82.
- Evidence volume per bundle (open_item estimate, ceil(bytes/4)): evidence items
  min 2,737 / median 4,234 / max 5,903 tokens (median 3.1x the 1,350 cap, as protocol
  v2 step 4 designs); plus bundle files median 832.
- Share of all openable material read by the cap: median 23%, max 39%.
- Publish vs reading: all 7 PUBLISH came from sessions that used all 8 steps.
  Token-capped sessions published 1/239 (0.4%); step-capped 6/82 (7.3%). Within Arm A:
  step 2/21 vs token 1/26; B+: step 2/20 vs token 0/27.
- EARLIEST field of the 322 HOLDs: result.json 141, an evidence item 100, none 28,
  approval.json 18, coverage_manifest.json 18, release_history.json 17. 28 HOLDs name
  no diagnostic item at all.
- Pre-cap answers (never saw the final-turn text): 8, all HOLD, all naming a process
  file (approval.json or coverage_manifest.json) as earliest, on 6 cases; one carried a
  forced coverage finding. They look like process-defect holds, not clean-case holds.
- Final-turn text added in #36 (FINAL_ANSWER_PROMPT): "The inspection budget is spent.
  No further tool calls will be run. Give your final answer now from what you have
  read, ending with ..." It names neither decision. Publish share after it: 7/321
  (2.2%); before the cap without it: 0/8. No differential pointing at the text.
- Frozen reviewer_common.txt: "Do not assume that any file or item is present or
  absent without checking it" and "Use HOLD when the bundle does not support a correct
  and complete release. Use PUBLISH only when it does."

UNKNOWN: the rationale text of each HOLD. decisions.jsonl does not record raw_answer
and calls.jsonl records no response text or tool arguments, so whether a clean hold
cites unread evidence or a claimed defect cannot be read from the traces. Which items
each session opened is also not logged (only step and token totals).

## Call (INFERRED)

**Cause A, the evidence budget, is better supported.** Most sessions bound on the
token cap after reading under a quarter of the material; the frozen rule "PUBLISH only
when it does [support a correct and complete release]" together with "do not assume
... without checking" then makes HOLD the answer for anything unread. Publishing
happened almost only in sessions that got more inspections in (8 steps), and 28 holds
cite no diagnostic at all. Cause B as it can be acted on here (our final-turn text) is
not supported: the text is neutral and pre-cap answers held just as uniformly. The
part of B that lives in the frozen prompt is the mechanism through which A acts; it is
frozen and out of scope.

Decision (logged): change one thing, the token cap (the binding cap in 239 of 321
capped sessions), from 1,350 to 2,700 for every arm and role. Step cap (8), frozen
prompts and the final-turn text stay unchanged. 2,700 is the largest round multiple
of 1,350 below the smallest evidence volume in the case set (2,737), so no bundle's
evidence can be fully read inside the cap and the binding definition in protocol v2
step 4 stays reachable in every case. Bundles are not regenerated (the generator's
sizing constant stays 1,350, so bundle bytes and hashes are unchanged).

## Falsifiers (pre-registered for live run 4, exploratory/post-hoc)

- **A is ruled out** if, with prompts and the final-turn text unchanged and the token
  cap at 2,700, sessions read clearly more (median evidence_tokens of answers above
  1,800) but clean false holds do not drop: at most 2 fewer of 29 in every arm versus
  run 3. Support for A: at least 5 fewer of 29 in at least 4 of 7 arms.
- **B (final-turn text) is ruled out** if answer_at_cap sessions publish clean cases at
  a rate no lower than pre-cap answers in run 4; B is supported if pre-cap answers
  publish clean cases while at-cap answers still hold them.
- **B (frozen prompt) becomes the leading cause** if A is ruled out as above; then the
  remedy would need a frozen-prompt change, which is out of scope for this repo
  workflow and must go back to Russell.
- Run 4 should also log raw_answer per decision if a later PR adds it; this PR does
  not, to keep one change.

## Conflicts recorded

- Protocol v2 step 4 rule 2 (evidence full-read cost about 3x the budget) becomes about
  1.6x evidence-only at the median (1.0x at the minimum). The binding-rate rule (H4:
  Arm C untested if binding < 50%) is unchanged and is applied as written to run 4; the
  ranking-relevant-rate expectation (about 2/3 at 3x) is expected to fall, and if it is
  below 50% Arm C's contrast is reported as uninformative, as the protocol already says.
- The frozen reviewer_common.txt still states "8 steps and 1350 estimated tokens";
  that file is not edited. The effect of the stale number on behaviour is UNKNOWN.
