# AMD-2026-12-18: Run 10 R8 `cites_claimed_defect` method (post-freeze)

Status: post-freeze amendment. Adopted by Russell on 2026-12-18 at 5:33 PM CST.
Type: scoring-method amendment for the descriptive row R8 only.
Base: `main` at `e3bbb28b` (Run 10 report merged).
Amends: the R8 method in `docs/run10/cases-and-scoring.md` and
`scripts/run10_score_agg.py`.
Unchanged: the frozen pre-registration
`docs/amendments/PREREG-2026-12-15-run10.md` (not edited), the Run 10 logs, the
sealed truth, the prompts, and every R0-R7, R9 and R10 result and verdict.
This file holds aggregates only. It holds no case ids, no template ids, and no
sealed truth.

## Disclosure: this rule is not blind

Professor designed the `EARLIEST` rule after computing the Run 10 R8
aggregates on disk. The choice of rule was made with the outcome visible.
Russell adopted it on 2026-12-18 at 5:33 PM CST knowing that. The rule itself
comes from the required answer format (`DECISION` / `EARLIEST` / `CITED`). It
uses no keywords and no model or LLM classifier. It is a proxy: it does not
read whether the prose blames the named item.

## Rule

Population: the existing R8 population (baseline clean HOLD sessions, not
errors, matched to `rationale.jsonl` by `(case_id, arm, replicate)`).

On a matched baseline clean HOLD, `cites_claimed_defect` is true if and only if
its `EARLIEST:` line or lines name at least one openable item id. Parse every
`EARLIEST:` line, split on commas, normalize each token with the existing
`normalize_cited_token`, drop `none` (any case) and empty tokens, and keep a
token only if `is_openable_item_id` accepts it. Several `EARLIEST:` lines are
unioned. Prose is ignored. `CITED:` lines and body text are not read for this
flag.

## Re-scored Run 10 R8 (local, offline, aggregates only)

Command: `python3 scripts/run10_score_agg.py --cells-root <live> --sealed-dir <sealed>`.

| R8 quantity | Value |
|---|---|
| Baseline clean HOLD sessions (matched / unmatched) | 167 (167 / 0) |
| `cites_claimed_defect` true | 131/167 = 78.4% [71.6, 84.0] |
| `cites_claimed_defect` false | 36/167 = 21.6% |
| `cites_unread_or_unverifiable` true (unchanged) | 47/167 = 28.1% [21.9, 35.4] |
| Arm A `cites_claimed_defect` true | 57/87 = 65.5% [55.1, 74.7] |
| Arm B `cites_claimed_defect` true | 74/80 = 92.5% [84.6, 96.5] |
| Near-miss clean templates, `cites_claimed_defect` true | 78/93 = 83.9% |
| Plain clean templates, `cites_claimed_defect` true | 53/74 = 71.6% |

Joint table, baseline clean holds (n = 167):

| | unread = false | unread = true | total |
|---|---|---|---|
| claimed defect = true | 104 | 27 | 131 |
| claimed defect = false | 16 | 20 | 36 |
| total | 120 | 47 | 167 |

Near-miss minus plain difference: 12.3 pp, session-level Wald 95% interval
[-0.3, 24.8], which includes 0. Intervals are Professor's, from the scoping
brief (sha256 `f5531782...78e`).

All R0-R7, R9 and R10 rows are byte-for-byte equal to the recorded
`run10-agg-summary.json` (sha256 `f8b15d49...8d12`).

## C5 reading (inferred, descriptive)

R8 is descriptive only (no pass, no fail). 78.4% of baseline clean holds name a
diagnostic item on cases that have none, against 28.1% that cite unread or
unverifiable items. This fits the C5 branch ("cite a specific defect") better
than the C1 branch. Both can hold in one session (27 do), so read the joint
table, not one share. But plain clean holds name a defect (71.6%) nearly as
often as near-miss holds (83.9%). So the over-holding rests on claimed defects
in general, not specifically on the planted near-miss roles. C5 as "near-miss
distractors" is not separated from "the reviewer misreads clean data as
defective".
