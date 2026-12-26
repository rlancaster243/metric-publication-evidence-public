# AMD-2026-12-12: final-turn instruction text v2

Status: implemented on branch `claude/mpe-final-turn-run6` (base `main` a3b2a227).
Pre-registered in `docs/amendments/PREREG-2026-12-12-run6-final-turn.md` (committed
before any code change on this branch, commit e87a812). The wording and the guardrail were
replaced by the ADDENDUM of that file (commit 25e9fde, before run 6 and before the
corrected code); the wording was replaced again by ADDENDUM 2 at the end of that file
(commit 49a0525, before run 6 and before this code). This amendment implements the
guardrail of ADDENDUM 1 and the wording of ADDENDUM 2.
Amends: the text of the one final answer turn at the cap
(`pilot/agent_loop.py FINAL_ANSWER_PROMPT`, harness text, not a frozen prompt), introduced
by AMD-2026-12-12-final-answer-at-cap; protocol v2 step 5 (pointer under the
final-answer-at-cap note).
Unchanged: the step cap (16, AMD-2026-12-12-step-cap-16), the token cap (2,700,
AMD-2026-12-12-token-cap-2700), max_tokens 2048, how steps and tokens are counted, the
truncation rule, when the final turn is given and how its answer is scored (loop logic,
`SKIPPED_TOOL_TEXT`, outcomes `"answer_at_cap"` / `"cap"`), `TOOL_USAGE_LINE`, the answer
format and `parse_final_answer`, frozen prompts under `pilot/arms/prompts/`, prices
(`pilot/prices.json`), the budget file (`pilot/budget/live-budget.json`, sha256
`b61211447d9791af4e5ffa293306a8b2dc4a24048950b1effb380632d437e976`, not re-signed) and the
$100 abort / $20 Gemini caps, arms, models, the bundles, and System 1 (`pilot/system1.py`).

## Change

One thing: the text of `FINAL_ANSWER_PROMPT`. Line breaks below are the Python string's
`\n`; the first line is one line in the string.

OLD (AMD-2026-12-12-final-answer-at-cap, #36):

```
The inspection budget is spent. No further tool calls will be run. Give your final answer now from what you have read, ending with exactly these three lines:
DECISION: <PUBLISH or HOLD>
EARLIEST: <the id of the earliest diagnostic item or bundle file, or none>
CITED: <comma-separated ids, or none>
```

NEW (verbatim from ADDENDUM 2 of the pre-registration):

```
The inspection budget is spent. No further tool calls will be run. Decide now on the evidence you have gathered, weighing any mandatory findings as before. Not having opened every item, or being unable to verify a possible problem, is not by itself a reason to HOLD; HOLD when the evidence you read shows the release is incorrect or incomplete. Equally, a read that found no problem is not by itself a reason to PUBLISH; PUBLISH when the evidence you read shows the release is correct and complete. End with exactly these three lines:
DECISION: <PUBLISH or HOLD>
EARLIEST: <the id of the earliest diagnostic item or bundle file, or none>
CITED: <comma-separated ids, or none>
```

The first pre-registered wording (PREREG body, commit e87a812) was superseded by ADDENDUM 1,
and ADDENDUM 1's wording ("PUBLISH when the evidence you read supports a correct and
complete release") was superseded by ADDENDUM 2; neither was ever run. Only the first is
not restated here.

The three answer lines and the "No further tool calls will be run." sentence are
unchanged, so `parse_final_answer` and the transcript shape are unchanged. The text is
still appended as one user message, only in the one final request after the budget binds;
a session that answers before any cap never sees it.

Code: `pilot/agent_loop.py` (constant, its comment, module docstring pointer). Tests:
`pilot/tests/test_agent_loop.py` (exact text pinned; wording symmetry and neutrality: HOLD
and PUBLISH each appear with one "not by itself" guard and one positive rule in the same
order and pattern, both positive rules start with "<decision> when the evidence you read
shows" (same verb), and the text contains no word from `DENIED_WORDS`; ends with the three lines and a
reply ending with them parses; the at-cap final user message equals it on
both the step-cap and token-cap paths; pre-cap sessions never receive it),
`pilot/tests/test_arms.py` (every arm's reviewer and Arm D's reasoner get the same text at
the cap). Manifest: ruling `final_turn_text_v2` with its source (this file;
`pilot/agent_loop.py FINAL_ANSWER_PROMPT`); `pilot/tests/test_manifest.py` updated.

Not changed (checked): `pilot/dryrun.py` and `pilot/models/mock.py` do not read or react to
the final-turn text (the mock client returns its script in order; the dry-run reviewer
factory scripts answers by cell parity). The G7 dry run stays deterministic; in bound
(odd) cells the final request's last message is the new text, so request hashes of those
final requests change, but no test or cassette pins them.

## Reason

See the pre-registration and its two ADDENDA. ADDENDUM 1 fixes three weaknesses of the first
pre-registered wording found in review round 1 of PR #41: HOLD had two guards and a proof
rule while PUBLISH had none; the clause "or a mandatory finding, shows it" overrode the
frozen line "weigh them with what you inspect"; and the text used a word on the denied-word
list. ADDENDUM 2 (review round 2) fixes one more: ADDENDUM 1's rules used different verbs
("HOLD when ... shows", "PUBLISH when ... supports"), and "supports" is a lower bar than
"shows", a tilt toward PUBLISH (INFERRED, a reading of the wording). It also corrects
ADDENDUM 1's "same order and length": the guards have the same order and pattern, not the
same length (the HOLD guard names two conditions, the PUBLISH guard one). The new text gives
each decision one "not by itself" guard and one positive rule, in the same order and
pattern, both rules with the same verb, and says mandatory findings are weighed as before.
Source: live run 5 (`out-6f555f304b02-r2`, 329 decisions), traces
only; the sealed truth was not opened.

- OBSERVED: answer 115 (HOLD 100, PUBLISH 15), answer_at_cap 208 (HOLD 188, PUBLISH 20),
  error 6. Clean cells held per arm (clean_false_holds_with_escalate): A 26, B 23, B+ 24,
  C 22, C-shuf 24, D 28, I 23; total 170 (run 4: 179; run 3: 196).
- [REPORTED] by Mesh: clean cases answered before the cap published 14 of 55 (25%); clean
  cases answered at the cap published 19 of 144 (13%). OBSERVED part: the totals agree
  with the record (33 clean publishes; 199 answered clean cells). UNKNOWN: the split itself
  (needs the sealed case labels, not read here).
- INFERRED (cause B): the #36 text ("Give your final answer now from what you have read"),
  read together with the frozen lines "Use HOLD when the bundle does not support a correct
  and complete release. Use PUBLISH only when it does" and "Do not assume that any file or
  item is present or absent without checking it", leaves a reviewer that has read only part
  of the bundle with HOLD as the safe answer. Selection (reviewers who finish early found
  nothing worrying) fits the same split; the traces cannot separate the two.
- UNKNOWN: HOLD rationale text and which items were opened (not logged); run-to-run noise
  (one replicate).

## Arm neutrality

Same text for every arm and role: every arm's reviewer session and Arm D's reasoner
session use `run_session`, which appends the one constant. It names no arm and no role. Its
wording is symmetric: HOLD and PUBLISH each appear twice in the guidance, once in an "is not
by itself a reason to" guard and once in a positive rule ("HOLD when the evidence you read
shows the release is incorrect or incomplete"; "PUBLISH when the evidence you read shows the
release is correct and complete"), in the same order and pattern, both rules with the same
verb, and no decision is given as the default.
The answer template still reads `DECISION: <PUBLISH or HOLD>`.

Asymmetry of effect, not of text: Arm A has no mandatory findings, so the clause "weighing
any mandatory findings as before" has no effect there; in the other arms it restates the
frozen rule. The text keeps the frozen "weigh them with what you inspect" semantics of
`reviewer_common.txt` line 5 and does not override it (a mandatory finding is not made
decisive by the final-turn text).

## Protocol conflicts

- **Frozen `reviewer_common.txt`** is not edited. It still says "Use HOLD when the bundle
  does not support a correct and complete release. Use PUBLISH only when it does", "Do not
  assume that any file or item is present or absent without checking it" and "8 steps and
  1350 estimated tokens". The new final-turn text partly pulls against frozen lines 6 and 11
  (an unverified item is "not by itself a reason to HOLD"), though its positive rules use
  the same "correct and complete release" terms as line 11. The reviewer sees both in the
  final request; which one it follows is UNKNOWN. Line 5 ("weigh them with what you
  inspect") is kept, not overridden. If run 6 shows no change, the frozen prompt is the
  lead suspect (pre-registration); changing it is Russell's call.
- **Middle case (ADDENDUM 2).** With both positive rules using "shows", a read that shows
  neither (an unconfirmed suspicion, or a partial clean read) is not settled by frozen
  line 11 ("Use PUBLISH only when it does") alone: the reviewer must choose, with each
  decision's guard saying that the lack of a confirmed problem and the lack of a full read
  are each not by themselves decisive. Effect on that middle case: UNKNOWN. The guardrail of
  ADDENDUM 1 (per arm at least 16/18 defective cells not published, and total defective
  cells published across the 7 arms at most 4) is the check on that risk.
- **Denied-word list.** The new text avoids every word on the `DENIED_WORDS` list of
  `pilot/tests/test_prompts_clean.py` (which that file applies to frozen prompt files and
  tool specs); a test in `pilot/tests/test_agent_loop.py` checks the final-turn text against
  the same list, with no exception.
- **Historical text** (AMD-2026-12-12-final-answer-at-cap's description of the old prompt;
  the manifest ruling `step_cap_16` "final-turn text ... unchanged"; AMD-2026-12-12-step-cap-16
  and AMD-2026-12-12-token-cap-2700 "Unchanged" lists) records the state at the time and is
  not edited.
- **Protocol v2** gets an [AMENDED 2026-12-12] pointer under the step-5 final-answer-at-cap
  note, so its pinned hash in run manifests changes. The new hash is not written here.

## Mechanism ceiling and falsifiers

The change acts only on sessions that reach a cap (run 5: 208 of 329; 144 answered clean
cells at the cap). INFERRED ceiling: if at-cap clean answers published at the pre-cap rate
(25%) instead of 13%, about 17 more clean cells would publish across the 7 arms (about 2.4
per arm), so the run-5 per-arm rule (5 fewer in 4 of 7 arms) is out of reach by
construction. The falsifiers for run 6 versus run 5 (guardrail gate first, as replaced by
ADDENDUM 1 and kept by ADDENDUM 2: defective cells not published at least 16/18 in every arm AND total defective
cells published across the 7 arms at most 4, either failing rejects the change; total clean held at or below 160 and at-cap clean publish rate at least 20% for
"supported"; total at or above 168 and at-cap rate at most 15% for "ruled out"; anything
else mixed) are in the pre-registration and its ADDENDUM and are not otherwise restated or
changed here.

## Cost effect

Requests per session unchanged: the final turn is still the same one extra request per
bound session (at most step_cap + 1 = 17 per session). The number of Arm D reasoner
sessions may change: the reasoner is triggered by a reviewer PUBLISH while a mandatory
finding exists (`pilot/arms/definitions.py`), so a text that changes how often reviewers
PUBLISH at the cap can change how many reasoner sessions run, in either direction
(UNKNOWN), each up to 17 requests (an Arm D cell with a reasoner session is up to 34). The
final-turn user message is longer: COMPUTED (approximate), 377 more bytes in the guidance
line (467 vs 90 bytes for the changed part; 534 vs 157 for the whole line; ADDENDUM 2's
wording is 2 bytes longer than ADDENDUM 1's), about 95 tokens at the harness estimate
ceil(bytes/4), so on the order of 100 tokens of extra input on the final request only.
That is order of magnitude only (billed
tokens are counted by the provider tokenizer) and negligible against the 2,700-token
evidence cap and against the worst-case bound in AMD-2026-12-12-step-cap-16 (which does not
count final-turn text). Output may differ in length; no effect is predicted (UNKNOWN).

`pilot/budget/live-budget.json` is NOT changed or re-signed; its sha256 stays
`b61211447d9791af4e5ffa293306a8b2dc4a24048950b1effb380632d437e976`. SpendGuard behaviour is
unchanged.

## Authority

[REPORTED] / agent-relayed: Mesh chat, Russell, 9:52 PM CT Dec 12, 2026, "That's acceptable
keep it running I want the experimentation to occur let's go". This is not an owner-recorded
approval in this repo.

## Effect on results

Run-5 labels are superseded for at-cap sessions (`session_outcome "answer_at_cap"`) for any
analysis of run 6; pre-cap answers are not affected by this change. Run 6 under this
amendment is exploratory/post-hoc, like runs 2-5: the change was chosen after seeing live
outcomes. The falsifiers in the pre-registration apply to run 6.
