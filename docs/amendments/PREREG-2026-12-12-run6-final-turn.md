# PRE-REGISTRATION 2026-12-12 (run 6): final-turn instruction

Written and committed before any code change on this branch. Base: main
a3b2a2279135897d12bfa39e0aef041d0b6050e3. Source: run-5 record
/workspace/mpe-pilot-run/out-6f555f304b02-r2/ (decisions.jsonl, summary.json, spend.jsonl;
the completed rerun; the first attempt out-6f555f304b02 died on a transport timeout and wrote no
decisions) and the run-4 record out-06cfac623cea/ for comparison. Traces only; the sealed truth was
not opened. Authority: [REPORTED] / agent-relayed, Mesh chat: Russell, 9:52 PM CT Dec 12,
"That's acceptable keep it running I want the experimentation to occur let's go". Not an
owner-recorded approval in this repo. Run 6 is exploratory/post-hoc, like runs 2-5.

## Run-5 reading

OBSERVED (re-verified from the record, without opening sealed truth):
- 329 decisions: answer 115 (HOLD 100, PUBLISH 15), answer_at_cap 208 (HOLD 188, PUBLISH 20),
  error 6 (transport-level session errors, scored as not-published). Median evidence_tokens 2,700,
  mean steps 10.05. In run 4 (step cap 8) 319 of 329 sessions were answer_at_cap; at step cap 16
  more sessions answer before the cap.
- Clean cases held per arm (summary.json, clean_false_holds_with_escalate, 29 clean cells per arm,
  errored cells counted as held): A 26, B 23, B+ 24, C 22, C-shuf 24, D 28, I 23; total 170. These
  match Mesh's numbers. Without counting the 4 errored clean cells (clean_false_holds_without_escalate):
  A 26, B 23, B+ 22, C 21, C-shuf 24, D 27, I 23; total 166. Run 4 was 179 (same measure as the
  without-escalate total of that run).
- Clean cells that were answered: 203 - 4 errored = 199.
- Defective cells (18 per arm) not published (derived: summary clean counts plus the per-arm PUBLISH
  count in decisions.jsonl; INFERRED, since no truth file was read): A 16/18, B 18, B+ 18, C 18,
  C-shuf 18, D 18, I 18. Total PUBLISH is 35 = 33 clean + 2 defective (both Arm A), consistent with
  Mesh's 14 + 19 clean publishes.
- Strict defect-catch successes (q = 1: HOLD with a right diagnostic within budget), numeric +
  process, run 5: A 4, B 11, B+ 8, C 10, C-shuf 11, D 13, I 9 (of 18). Run 4: A 2, B 11, B+ 9, C 9,
  C-shuf 11, D 11, I 9.
- Run 4 -> run 5 (cause A, the step cap 8 -> 16), per-arm change in clean held, measure
  clean_false_holds_with_escalate in run 5 against the run-4 value: A +1 (25 -> 26), B +1, B+ -3
  (27 -> 24), C -5 (27 -> 22), C-shuf -3, D +1, I -1. Only C fell by 5 or more, as Mesh reports. Counting
  errored cells as not held (without_escalate): B+ -5 and C -6 fall by 5 or more (two arms). Either way
  fewer than 4 of 7 arms fell by 5, so cause A as pre-registered for run 5 (supported if at least 5 fewer
  in at least 4 of 7 arms) is not supported; the ruled-out condition (at most 2 fewer in every arm) is
  not met either because of C (and B+), so A is neither confirmed nor ruled out. Check 1 passed (median
  evidence_tokens 2,700, at or above the 2,200 threshold).

[REPORTED] by Mesh, split of the clean publishes: clean cases answered before the cap published
14 of 55 (25%); clean cases answered at the cap published 19 of 144 (13%). OBSERVED part: the totals
are consistent with the record (14 + 19 = 33 clean publishes; 55 + 144 = 199 answered clean cells; 15
pre-cap and 20 at-cap PUBLISH over all cases). UNKNOWN: the split itself, because it needs the
case labels (sealed), which this workflow does not read.

UNKNOWN: HOLD rationale text and which items were opened (still not logged); run-to-run noise (one
replicate). Run-to-run movement of the total without any final-turn change was 196 -> 179 -> 170.

## Hypothesis (cause B), INFERRED

The final-turn instruction added in #36 (harness text, not frozen):
"The inspection budget is spent. No further tool calls will be run. Give your final answer now
from what you have read, ending with exactly these three lines: ..." together with the frozen
reviewer_common.txt line "Use HOLD when the bundle does not support a correct and complete
release. Use PUBLISH only when it does" and "Do not assume that any file or item is present or
absent without checking it" leaves a reviewer that has only partly read the bundle with HOLD as the
safe answer. The report that at-cap clean answers publish about half as often as pre-cap clean
answers (13% vs 25%) fits that. It also fits selection: reviewers who finish early are those who
found nothing worrying. The traces cannot separate the two (INFERRED); run 6 changes only the final
turn and so tests the first reading directly.

Mechanism ceiling (INFERRED): the change acts only on sessions that reach a cap (208 of 329 in run
5; 144 clean cells at cap). If at-cap clean answers published at the pre-cap rate (25%) instead of
13%, about 17 more clean cells would publish across the 7 arms, about 2.4 per arm. The run-5
per-arm threshold of 5 fewer in 4 of 7 arms is therefore out of reach for this mechanism by
construction, so aggregate and at-cap-rate criteria are used (decision logged below).

## The change (one thing)

Replace the final-turn text FINAL_ANSWER_PROMPT in pilot/agent_loop.py (harness code; not a frozen
prompt file) with:

"The inspection budget is spent. No further tool calls will be run. Decide now on the evidence you
have gathered. Not having opened every item, or being unable to verify a possible defect, is not by
itself a reason to HOLD; a defect counts when the evidence you read, or a mandatory finding, shows
it. Equally, a read that found no problem is not by itself a reason to PUBLISH. End with exactly
these three lines:
DECISION: <PUBLISH or HOLD>
EARLIEST: <the id of the earliest diagnostic item or bundle file, or none>
CITED: <comma-separated ids, or none>"

It is arm-neutral (same text for every arm and role, Arm D's reasoner included), applies only after
the budget binds, and is symmetric: it names neither decision as the default. The step cap (16), the
token cap (2,700), the frozen prompts, TOOL_USAGE_LINE, the budget file, prices, arms and models stay.

## Falsifiers for run 6 versus run 5 (pre-registered)

Measure: clean cells held per arm, clean_false_holds_with_escalate (errored cells count as held; also
report without_escalate). Run-5 baseline: A 26, B 23, B+ 24, C 22, C-shuf 24, D 28, I 23; total 170.
Clean-publish splits need the sealed labels and are computed by whoever holds them (Mesh); this repo
workflow does not read them.

- Guardrail (gate, evaluated first): defective cells not published must be at least 16/18 in every
  arm (run-5 baseline: A 16, all others 18). Any arm below 16, or any arm below its run-5 value by
  more than 2, rejects the change regardless of the clean results. Strict q = 1 successes are reported
  per arm, not gated; a fall of more than 3 in any arm is flagged for Russell.
- B (final-turn instruction) is supported if the guardrail holds and BOTH: (1) total clean held falls
  to 160 or fewer (at least 10 of 199 fewer; about 6% of clean cells); (2) the clean publish rate among
  at-cap answers is at least 20% (run 5: 13%).
- B is ruled out if the guardrail holds and BOTH: total clean held is 168 or more (fewer than 3
  fewer) and the at-cap clean publish rate is at most 15%. The frozen reviewer prompt then becomes the
  lead suspect; changing it is Russell's call, not made by this workflow.
- Anything else is "weakly supported or mixed, not confirmed" (for example a higher at-cap publish
  rate without a fall in the total, which would mean the effect was absorbed by fewer sessions
  reaching the cap).
- Publish rate at the cap versus before the cap (run 6, clean cells): report both. The gap in run 5
  was 25% vs 13% ([REPORTED]). If the gap closes (at-cap rate within 5 points of the pre-cap rate), that
  supports B; if it stays at 10 points or more, selection or the frozen prompt is the better
  explanation (INFERRED). Pre-cap rate in run 6 should be roughly unchanged, since the change does not
  touch it; a large change there is a noise signal.
- Per-arm run-5-style check, reported for comparison only: at least 5 fewer in at least 4 of 7 arms.

Noise caveat (UNKNOWN size): single replicate, and the total moved 196 -> 179 -> 170 across the last
two changes. The thresholds above are about the size of that movement; a result inside the
supported/ruled-out gap is not a finding.

## Decisions logged

- The user wrote "e.g. docs/PREREG-2026-12-12-run6-final-turn.md"; this file is under
  docs/amendments/ as with the earlier PREREG documents (precedent #36-#38).
- The guardrail "defect catch 16/18" is read as defective cells not published (the only reading under
  which run 5 meets it for every arm except A at exactly 16). Read as strict q = 1 successes, no arm
  meets it in run 5 (best D 13), so that reading cannot be a gate.
- Aggregate and at-cap-rate criteria replace the per-arm 5-of-4 rule because of the mechanism
  ceiling above.

## Conflicts recorded

- The frozen reviewer_common.txt still says "Use HOLD when the bundle does not support a correct and
  complete release", "Do not assume ... without checking" and "8 steps and 1350 estimated tokens". It is
  not edited. The new final-turn text partly pulls against the first two lines; the effect is UNKNOWN.
- Protocol v2 is amended with a pointer, so its pinned hash changes; the budget file sha256 stays
  b61211447d9791af4e5ffa293306a8b2dc4a24048950b1effb380632d437e976.

## ADDENDUM 2026-12-12 (before run 6, after independent review round 1 of PR #41; supersedes the wording and guardrail above)

Run 6 has not been run. Review round 1 found real weaknesses in the wording and the guardrail as first
pre-registered. They are corrected here, in a commit that precedes the corrected code. Everything not
mentioned below stands.

**Wording (replaces "The change (one thing)" text).** Problems fixed: HOLD got two guards plus a proof
rule while PUBLISH got none; the clause "or a mandatory finding, shows it" overrode the frozen line
"weigh them with what you inspect"; and the text used the word "defect", which the model-facing prompt
word list avoids. New text:

"The inspection budget is spent. No further tool calls will be run. Decide now on the evidence you have
gathered, weighing any mandatory findings as before. Not having opened every item, or being unable to
verify a possible problem, is not by itself a reason to HOLD; HOLD when the evidence you read shows the
release is incorrect or incomplete. Equally, a read that found no problem is not by itself a reason to
PUBLISH; PUBLISH when the evidence you read supports a correct and complete release. End with exactly
these three lines:
DECISION: <PUBLISH or HOLD>
EARLIEST: <the id of the earliest diagnostic item or bundle file, or none>
CITED: <comma-separated ids, or none>"

Each decision now has one "not by itself" guard and one positive rule, in the same order and length.
Arm A has no mandatory findings, so the sentence about them has no effect there; recorded as an
asymmetry of effect (not of text) between arms. The new text does not contain the word "defect".

**Guardrail (replaces the guardrail bullet).** Gate, evaluated first, both required:
(1) defective cells not published at least 16/18 in every arm (run-5 baseline: A 16, others 18); the
earlier clause "below its run-5 value by more than 2" was redundant with this and is dropped;
(2) total defective cells published across the 7 arms at most 4 (run 5: 2, both Arm A), so a general
shift toward PUBLISH cannot pass on a per-arm slack. Either failing rejects the change. Also reported,
not gated: the defective publish rate among at-cap answers beside the clean rate, and the strict
q = 1 successes per arm (a fall of more than 3 in any arm is flagged for Russell). Arm A sits at the
floor (16/18): one more defective publish rejects the change, which may be noise; if that is the only
failing arm, the result is reported as "rejected on Arm A alone" and left to Russell.

**Other recorded effects.**
- Arm D's reasoner is triggered by a reviewer PUBLISH while a mandatory finding exists (definitions.py).
  A text that changes how often reviewers PUBLISH at the cap can change how many Arm D reasoner sessions
  run (UNKNOWN, either direction), each up to 17 requests. Requests per session stay at most 17.
- The ruling string in the manifest names both rules of the text.

## ADDENDUM 2 2026-12-12 (before run 6, after independent review round 2 of PR #41; supersedes the wording of ADDENDUM 1)

Run 6 has not been run. Review round 2 found that "HOLD when the evidence you read shows ..." and
"PUBLISH when the evidence you read supports ..." set different bars: "shows" is higher than "supports",
so an unconfirmed suspicion that does not meet the HOLD bar could still meet the PUBLISH bar, a tilt
toward PUBLISH (INFERRED; it is a reading of the wording, not an observation). Both rules now use the same verb.
ADDENDUM 1 also said the two guards have "the same order and length"; they have the same order and pattern, not the same
length (the HOLD guard names two conditions, the PUBLISH guard one). Corrected here.

New text (replaces ADDENDUM 1's text):

"The inspection budget is spent. No further tool calls will be run. Decide now on the evidence you have
gathered, weighing any mandatory findings as before. Not having opened every item, or being unable to
verify a possible problem, is not by itself a reason to HOLD; HOLD when the evidence you read shows the
release is incorrect or incomplete. Equally, a read that found no problem is not by itself a reason to
PUBLISH; PUBLISH when the evidence you read shows the release is correct and complete. End with exactly
these three lines:
DECISION: <PUBLISH or HOLD>
EARLIEST: <the id of the earliest diagnostic item or bundle file, or none>
CITED: <comma-separated ids, or none>"

Both positive rules start with "<decision> when the evidence you read shows". A case where the read
shows neither (an unconfirmed suspicion, or a partial clean read) is no longer settled by the frozen
line "Use PUBLISH only when it does [support a correct and complete release]" alone; the reviewer must
choose, with each decision's guard saying that the lack of a confirmed problem and the lack of a full
read are each not by themselves decisive. Effect on that middle case: UNKNOWN. The guardrail of ADDENDUM 1
(per arm at least 16/18 defective cells not published, and total defective published at most 4)
is the check on that risk. Everything not mentioned stands.
