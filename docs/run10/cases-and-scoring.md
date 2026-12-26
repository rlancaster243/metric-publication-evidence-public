# Run 10 cases and scoring

Scripts for the run 10 template table, known-bad / known-good controls, and
pre-registered aggregate scoring (R0–R10). Standard library only. No live
provider calls.

The template table and sealed truth stay on the scoring machine. Only
aggregates leave it. Do not commit a template table, `*.truth.json`, or a
generated bundle set.

The fresh set is authored in a separate sealed step after integration, never
by builder runs S1–S4. These scripts build tables and score; they do not
author the set.

## Outputs go outside the repo

`scripts/run10_fresh_set.py` and `scripts/run10_controls.py` refuse to write
inside the repository. Pass absolute directories on the scoring machine (for
example under `/workspace/mpe-run10/`, never under the git checkout).

## 1. Template table: `scripts/run10_fresh_set.py`

Builds 90 templates from a **recorded run 10 seed** (`spec_version`
`mpe-v32-templates-1`):

| stratum | n | families |
|---|---|---|
| clean | 45 | — |
| numeric | 30 | N1, N2, N3: 10 each; N2/N3 variants spread evenly (4, 3, 3) |
| process | 15 | P1, P2, P3: 5 each |

Template ids are `T200`–`T289` so they do not overlap the repo test table
(`T901`–`T912`) or the earlier Design Q range `T000`–`T099`. Seeds are
`int(sha256(canonical({domain, run10_seed, template_id}))[:16], 16)`. The
same seed rebuilds the same table (canonical `table_sha256`).

Authorship on every template is
`{"author": "Professor", "saw_arm_prompts": ..., "saw_predictions": ...}`.
J4 default: same author as the earlier set, labelled single-author. The flags
must be set **truthfully for whoever runs the sealed step**. The script does
not author the set; it only writes what it is told.

G4's near-miss rule is defined only for 29 and 2 clean templates. This table
has 45, so `pilot.g4.check` is not called. Clean templates are still built
with pairwise Hamming distance ≥ 2 on the seven parameters. 24 of 45 clean
templates are near-miss (a construction choice, not a G4 pass).

### Build the table (no generation)

```
python3 scripts/run10_fresh_set.py \
  --seed <recorded-run10-seed> \
  --saw-arm-prompts false \
  --saw-predictions false \
  --table-out /abs/path/outside-repo/run10_templates.json
```

Prints `table_sha256` (canonical, G4-style), `file_sha256`, stratum and
family counts. `--saw-arm-prompts` / `--saw-predictions` are required when
building.

### Generate bundles and sealed truth (still not authoring)

```
python3 scripts/run10_fresh_set.py \
  --seed <recorded-run10-seed> \
  --saw-arm-prompts false \
  --saw-predictions false \
  --table-out /abs/path/run10_templates.json \
  --bundles-out /abs/path/bundles \
  --sealed-out /abs/path/sealed
```

Or, from an already written table (tests use the repo test table this way):

```
python3 scripts/run10_fresh_set.py \
  --from-table /abs/path/run10_templates.json \
  --bundles-out /abs/path/bundles \
  --sealed-out /abs/path/sealed
```

`generate_to_dirs` writes `bundles-out/bundles/<case_id>/` and
`sealed-out/<case_id>.truth.json`. Do not run this against the old sealed set.

## 2. Controls: `scripts/run10_controls.py`

Plan section 7.5. Generates from a table into local directories, then checks:

- known-bad: every defective template is `HOLD` under
  `pilot.oracle.publication.expected_decision`;
- known-good: every clean template is `PUBLISH` under that oracle;
- Arm B mandatory checks (`coverage`, `receipt`, `identity`) raise no finding
  on the clean templates.

Prints aggregate counts only (no case ids, no per-case truth). Exit 0 if every
control passes; non-zero otherwise. Any control failure: run 10 results do not
count.

```
python3 scripts/run10_controls.py \
  --table /abs/path/run10_templates.json \
  --bundles-out /abs/path/control-bundles \
  --sealed-out /abs/path/control-sealed
```

## 3. Aggregate scoring: `scripts/run10_score_agg.py`

Inputs: the four cell output directories and the sealed truth directory. Reads
truth locally; prints aggregates only.

```
python3 scripts/run10_score_agg.py \
  --a-baseline /abs/path/A-baseline \
  --b-baseline /abs/path/B-baseline \
  --a-fix /abs/path/A-fix \
  --b-fix /abs/path/B-fix \
  --sealed-dir /abs/path/sealed
```

Equivalent: `--cells-root DIR` with subdirectories named `A-baseline`,
`B-baseline`, `A-fix`, `B-fix`.

Each cell directory must contain `decisions.jsonl` (harness fields: `case_id`,
`arm`, `replicate`, `label`, `session_outcome`, …). `calls.jsonl` is required
for R10. Optional `rationale.jsonl` for R8.

If a row cannot be computed, the script prints `"verdict": "not computed"` and
`why`. It never guesses.

### Majority-of-3 labels

Unit of analysis is the template; the label is the majority of 3 replicates
unless a row says otherwise (R7, R9, R10 are session/call level).

Votes: `PUBLISH`, `HOLD`, `ESCALATE-unresolved`, and `ERROR` when
`session_outcome` is `"error"`. `ERROR` is its own vote; it is not HOLD.

- Strict majority: at least 2 of 3 identical votes.
- A 2–1 split of two labels always has a majority. A two-label tie cannot
  occur with 3 replicates.
- A 1–1–1 three-way split has **no majority** (`null`). Design P's protocol
  rule (score a PUBLISH/HOLD/ESCALATE three-way as ESCALATE-unresolved) is
  **not** applied here: run 10 rows that need HOLD vs PUBLISH treat a missing
  majority as neither HOLD nor PUBLISH. If ESCALATE or ERROR labels occur in
  number, this definition is the one that was used; it is flagged because it
  is a choice.

Clean-hold = majority HOLD. Defective published (R4) = majority PUBLISH.
Numeric held (R5) = majority HOLD (a miss is anything else).

Pooled = A and B combined (45 templates × 2 arms = 90 paired units for R0/R1
on clean).

### Pre-registered rows (thresholds as in RUN 10 DESIGN)

| row | what | pass / fail / cannot tell |
|---|---|---|
| R0 | baseline clean-hold rate, pooled | pass ≥ 50%; fail < 30%; cannot tell 30–50% |
| R1 | clean-hold drop, baseline − fix, pooled; exact two-sided McNemar | pass: drop ≥ 30 points and p < 0.05; fail: drop < 20; cannot tell: 20–30, or ≥ 30 with p ≥ 0.05 |
| R2 | same drop, A and B separately | pass: both ≥ 20 points; fail: either < 10 while pooled (R1) passes; else cannot tell |
| R3 | fix clean-hold rate, pooled | pass ≤ 10% (descriptive); fail > 35%; cannot tell 10–35% |
| R4 | defective published under the fix, per arm, of 45 | pass ≤ 1; fail ≥ 3 in either arm; cannot tell 2 |
| R5 | numeric held, fix vs baseline, per arm (30) | pass: fix misses ≤ baseline + 1; fail: fix misses ≥ 3 more; else cannot tell |
| R6 | share of template-cell combinations with non-unanimous 3-replicate labels | pass ≤ 35%; fail > 50%; cannot tell 35–50% |
| R7 | baseline clean-hold, before cap vs at cap, per arm | descriptive; exact 95% Clopper–Pearson intervals; self-selection noted. At cap = `session_outcome == answer_at_cap`. Before cap = `answer`. |
| R8 | share of baseline clean HOLDs whose rationale cites unread/unverifiable items vs a claimed defect | descriptive; **not logged** if `rationale.jsonl` is absent from the baseline cell directories |
| R9 | errors (`session_outcome == error`) | pass 0–2 per 1,080; fail if ≥ 1% (result reported, not patched); else cannot tell |
| R10 | real priced cost | pass ≤ $5; fail > $10; cannot tell between $5 and $10 |

R10 sums `calls.jsonl` `cost_usd`, excluding rows whose `failure` is
`transport` or `error` (those charges are not priced usage). Null `cost_usd`
is skipped. This is not the spend-ledger total.

R8 reads S2 `rationale.jsonl` in the baseline cell directories. Each line has
`arm`, `case_id`, `cell_seed_sha256`, `opened_item_ids` (list of strings),
`prompt_condition`, `rationale` (redacted final answer text), `replicate`,
`temperature_0_may_ignore_seed`. Records are matched to decisions by
`(case_id, arm, replicate)`. The file does not contain boolean citation
fields; the scorer derives `cites_unread_or_unverifiable` and
`cites_claimed_defect`.

**Population.** Baseline clean HOLD decisions (session-level HOLDs on clean
templates in the baseline cells, excluding `session_outcome == error`). Same
selection as the scorer; majority labels are not used for R8.

**`cites_unread_or_unverifiable`.** Deterministic. True if the rationale cites
at least one item id that is not in that decision's `opened_item_ids`;
otherwise false.

**Cited ids.** Take the ids on the answer's `EARLIEST:` and `CITED:` lines.
Ignore `none` (any case) and empty entries. Also take any token in the
rationale text that exactly matches an openable id: evidence item id `E-`
followed by exactly three digits (for example `E-001`), or one of
`pilot/tools/open_item.py` `FILE_NAMES` (`users.csv`, `activations.csv`,
`events.csv`, `high_water_mark_us.txt`, `coverage_manifest.json`,
`candidate.sql`, `candidate.sha256`, `approval.json`, `receipt.json`,
`release_history.json`, `result.json`). `contract.md` and `bundle.sha256` are
not openable ids.

**Id matching.** Exact string match after trimming surrounding whitespace and
surrounding punctuation: backticks, quotes, brackets, parentheses, braces,
curly quotes (U+201C, U+201D, U+2018, U+2019), and a trailing period, comma,
semicolon or colon. `opened_item_ids` and the ids in `opened_items` are
normalized with the same rule before comparison. Case-sensitive. No partial or
fuzzy match.

**Opened vs failed open.** Newer `rationale.jsonl` rows carry `opened_items`, a
list of `{"id": ..., "ok": true|false}`, one entry per executed `open_item`
call (`ok` is false when the call raised or its result starts with `error: `).
`opened_item_ids` is unchanged. When `opened_items` is present on a row, an id
counts as opened only if at least one open of it succeeded, and
`opened_item_ids` is ignored for that row. A cited id whose only open failed
counts as unread. When `opened_items` is absent (older logs), there is no
success flag, so every id in `opened_item_ids` is treated as opened, including
ids from calls that returned `error: ...`. The scorer states this in the R8
`rule` text. A row where `opened_items` is present but is not a list is skipped
and counted as an unmatched hold.

**`cites_claimed_defect`.** Deterministic, adopted after the freeze by Russell
on 2026-12-18 at 5:33 PM CST (not blind). See the post-freeze amendment
`docs/amendments/AMD-2026-12-18-run10-r8-claimed-defect.md`. The frozen
pre-registration `docs/amendments/PREREG-2026-12-15-run10.md` is not edited.

On a matched baseline clean HOLD, `cites_claimed_defect` is true if and only if
its `EARLIEST:` line or lines name at least one openable item id:

- Parse every `EARLIEST:` line. Split its value on commas.
- Normalize each token with the same id-matching rule above
  (`normalize_cited_token`).
- Drop `none` (any case) and empty tokens.
- Keep a token only if it is an openable item id (`is_openable_item_id`:
  `E-` plus exactly three digits, or a `FILE_NAMES` entry).
- Union several `EARLIEST:` lines. Ignore prose on the line.
- Do not read `CITED:` lines or the body text for this flag.

Why this is a defect claim: the reviewer prompt asks `EARLIEST` for the id of
the earliest diagnostic item, or `none`. A clean case has no diagnostic item,
so naming one on `EARLIEST` says that a defect was found and points at it.
The rule uses the required answer format, not keywords and not a model. It is
a proxy: it does not read whether the prose blames the named item. An
`EARLIEST` id that is not in the case bundle still counts as a claimed defect.
Unmatched holds stay a separate count, as for the unread flag.

**Missing file.** If `rationale.jsonl` is absent from the baseline cell
directories, R8 reports `"verdict": "not logged"`.

**R8 output fields** (when the file is present): `verdict` `descriptive`;
`baseline_clean_holds`; `matched_holds`; `unmatched_holds` (holds with no
matching rationale record); counts and shares of baseline clean holds with
`cites_unread_or_unverifiable` true and false; `cites_claimed_defect`
(`scored`); `cites_claimed_defect_true`; `cites_claimed_defect_false`;
`cites_claimed_defect_true_share`; `cites_claimed_defect_false_share`;
`joint_claimed_by_unread` (the 2x2 counts `claimed_true_unread_false`,
`claimed_true_unread_true`, `claimed_false_unread_false`,
`claimed_false_unread_true`); `cites_claimed_defect_splits` (claimed-defect
counts and shares by arm, `arm_A` and `arm_B`, and by clean template type,
`near_miss` when the sealed truth `near_miss` list is non-empty and `plain`
otherwise); `rule` (the text of this rule, or a reference to this
file). Shares use matched baseline clean holds as the denominator.
Unmatched holds are a separate count and are not in that denominator.

### Run 9 reproduction

```
python3 scripts/run10_score_agg.py --run9 \
  --out /abs/path/run9-output \
  --sealed-dir /abs/path/run9-sealed
```

Expects 7 arms, 1 replicate. Known values: clean held by A 18, B 19;
defective decisions held 124 of 126; errors 0. "Held" here is not-PUBLISH at
one replicate. Real priced cost is computed from that record's `calls.jsonl`
and must be confirmed against the run 9 summary (the dollar figure is not
stored in this repo).

If run 9 outputs are not on this machine, the mode prints `not computed` and
that **Mesh must run the check on the scoring machine before run 10 is
scored**. Never copy run 9 outputs or truth into the repo.

## Tests

`python3 -m unittest pilot.tests.test_run10_cases_scoring -v`

Uses only `pilot/tests/data/test_templates.json` and synthetic decision sets
(including the hand McNemar value 8 vs 1 = 5/128 = 0.0390625, cited as 0.0391
to four places). Does not generate the run 10 fresh set.
