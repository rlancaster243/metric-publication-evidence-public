> **Status.** The project completed Runs `10`–`17`. See [`../../README.md`](../../README.md) for the current results. This note does not change the `PARAM_BANDS` specification below.

# MPE pilot generator: template spec and bundle format

Plan v3.3, Phase 1, lane L1. Offline only, Python standard library only. This file is
what the pilot-template author (lane L6) works from. Code: `pilot/generator/spec.py`
(spec), `build.py` (bundle), `history.py`, `faults.py`, `distractors.py`,
`pilot/bundle.py`, `pilot/sqlrun.py`, `pilot/g4.py`.

## 1. Template table

One JSON file: `{"spec_version": "mpe-v32-templates-1", "templates": [ ... ]}`.
Each template has exactly these keys; unknown or missing keys raise `SpecError`
(the error names the template id and the key).

| key | type | rule |
|---|---|---|
| `template_id` | string | `^T[0-9]{3}$`, unique in the table |
| `seed` | int | 0 <= seed < 2^64 (booleans rejected) |
| `stratum` | string | `clean`, `numeric`, `process` |
| `family` | string or null | null iff clean; `N1`,`N2`,`N3` (numeric) or `P1`,`P2`,`P3` (process) |
| `fault_variant` | string or null | N2: `count_star`, `fanout_join`, `two_rows_rule`; N3: `lt_at_a_plus_w`, `ge_at_a`, `date_truncation`; otherwise null |
| `near_miss` | list of strings | clean only (else empty); subset of `return_at_a_plus_w`, `tie_at_a_excluded`, `duplicate_rows`, `multi_activation`, `null_returns_counted`; empty = not near-miss |
| `params` | object | exactly the 7 parameters below, each one of its bands |
| `history_shape` | string | `single`, `revised_2`, `revised_3`, `rollback`; P2 cannot be `single` |
| `authorship` | object | exactly `{"author": str, "saw_arm_prompts": bool, "saw_predictions": bool}` |

### Parameter bands (`PARAM_BANDS`, INFERRED: Mesh's proposal pending the v3.0 freeze)

| parameter | bands |
|---|---|
| `cohort_size` | `xs` (5-9 users), `s` (10-24), `m` (25-60) |
| `event_density` | `sparse` (0-1 non-null return rows per user), `medium` (1-3), `dense` (3-8) |
| `multi_activation` | `none`; `some` (max(1, n // 5) users, at most 20%); `many` (n // 5 + 1 + n // 10 users, more than 20%) |
| `null_density` | `none`; `low` (at most 10% of event rows null, at least 1); `high` (more than 10%) |
| `input_offset_mix` | `aligned` (anchors on a whole UTC day); `offset` (arbitrary microsecond, never on a whole day); `mixed` (first user aligned, second offset, the rest drawn) |
| `coverage_layout` | `full_margin` (hwm = max a_u + W + 1 day); `exact` (hwm = max a_u + W); `short_one` (one user's a_u + W > hwm; P1 only, and P1 requires it) |
| `distractor_profile` | `light` (2x), `standard` (3x), `heavy` (4x) the agent token budget |

Extra cross-field rules: `near_miss` `multi_activation` needs `multi_activation != none`;
`null_returns_counted` needs `null_density != none`; N2 `fanout_join` needs
`multi_activation != none`.

Notes on the bands: event-density counts are the per-user draws for users without a
planted role (section 4). The `low` null band is enforced by adding pre-anchor returns
when a case has fewer than 9 non-null rows, so a tiny sparse case can carry a few more
rows than its density band. Nulls are only in `events.csv`; activations are never null
in Phase 1.

## 2. Case id, determinism, output layout

- `case_id` = `C` + first 10 hex of `sha256(canonical({"template_id", "seed"}))`.
- The PRNG is SplitMix64 (`pilot/prng.py`) seeded from the first 16 hex of
  `sha256(canonical({"generator_version", "template_id", "seed"}))`, so output is
  byte-identical for a given `(GENERATOR_VERSION, template_id, seed)`.
- `generate(template, out_root)` writes `out_root/bundles/<case_id>/` (refuses an
  existing directory) and `out_root/sealed/<case_id>.truth.json`. Truth is never
  inside a bundle, and no bundle file names it, the template id, or a family name.

## 3. Bundle files

All text is UTF-8 with LF line endings. Timestamps are integer microseconds UTC
(`2026-01-01T00:00:00Z` = 1767225600000000; anchors fall in the 28 days from then).
JSON files are `json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False)` plus LF.

| file | content |
|---|---|
| `users.csv` | header `user_id`; one row per user, ascending |
| `activations.csv` | header `user_id,activation_us`; shuffled rows |
| `events.csv` | header `user_id,return_us`; shuffled rows; an empty field is a null return |
| `high_water_mark_us.txt` | the integer hwm, no trailing newline (repo fixture layout) |
| `coverage_manifest.json` | `{"snapshot_id": str, "high_water_mark_us": int, "sources": [{"name": "activations"\|"events", "covered_through_us": hwm}]}` |
| `candidate.sql` | SQLite query, one column `user_id`, ascending (section 5) |
| `candidate.sha256` | sha256 hex of `candidate.sql` bytes, then LF |
| `approval.json` | `{"approval_id": str, "approved_candidate_sha256": str, "approver": "synthetic-approver-<n>", "approved_at_us": int}` |
| `receipt.json` | absent for P3; else `{"receipt_id", "candidate_sha256", "snapshot_id", "check_version": "mpe-v32-1", "outcome": "executed", "executed_at_us"}` |
| `release_history.json` | `{"events": [{"seq", "type", "candidate_sha256"}]}` (section 6) |
| `result.json` | `{"retained": [int], "retained_count": int, "cohort_count": int}`: `retained` is the rows of `candidate.sql` as returned by `sqlrun.run` (a faulty query may repeat a user), `retained_count` is their number, `cohort_count` counts users with a non-null activation |
| `contract.md` | byte copy of protocol lines 40-51 (C1) at the pin, sha256 `3d0eb6d0160b4b63d639376ddfaad42a2db1365aed72f2d5122a7c00c64563db` |
| `evidence/E-nnn.json` | distractor items, plus one diagnostic item for N1-N3 (section 7) |
| `bundle.sha256` | lines `<sha256>  <relative path>` sorted by path (excluding itself), then `bundle <sha256 of the preceding lines' bytes>`; every line ends in LF |

`pilot.bundle.verify(dir)` recomputes the file exactly and returns the bundle hash, or
raises `BundleError` on any changed, added or removed file.

The data never contains invalid or out-of-range timestamps, and no return is later than
the hwm. Clean cases give no hold under C1: no quarantine, complete coverage, non-empty
cohort.

## 4. Planted rows (near-miss features and fault data)

Users without a role get 0-8 returns (by `event_density`) drawn from safe zones only:
in-window `(a + 1 day, a + W)`, pre-anchor `[a - 3 days, a)`, late `(a + W + 1 day, hwm]`.
No unplanted row lies at `a`, at `a + W`, in `(a, a + 1 day]`, in `(a + W, a + W + 1 day]`
or later on the anchor's own UTC day, so for N1 and N3 only the planted user changes a
faulty result. N2 is different: its variants inflate on ordinary rows, so unplanted users
can also change an N2 result. Under `count_star` every user with two or more in-window rows
is listed once per row; under `two_rows_rule` a user with no in-window row but two or more
late rows is listed; under `fanout_join` every multi-activation user with an in-window
row is listed once per activation. The planted user guarantees at least one differing
user; it is not always the only one. For every numeric family, `make_data` also makes sure
at least one user with no role and a single activation has exactly one in-window row
(dropping that user's extra in-window rows, or adding one), so the case always has a user
whose row count is right for decoy sentences (section 7). Each role goes to a distinct
user with no other rows (null rows may still name any user).

| feature or fault | planted rows |
|---|---|
| `return_at_a_plus_w` (clean), N3 `lt_at_a_plus_w` | one user whose only return is at `a + W` |
| `tie_at_a_excluded` (clean), N3 `ge_at_a` | one user whose only return is at `a` |
| `duplicate_rows` (clean), N2 `count_star` | one user with an in-window return written twice |
| `multi_activation` | users from the `multi_activation` band get a second, later activation |
| `null_returns_counted` | null rows from the `null_density` band |
| N1 | one user whose only return is in `(a, a + 1 day]`, one whose only return is in `(a + W, a + W + 1 day]` |
| N2 `fanout_join` | one multi-activation user with an in-window return |
| N2 `two_rows_rule` | one user whose only return is a late return written twice |
| N3 `date_truncation` | one user (anchor in the first half of its UTC day) whose only return is later that same day |
| P1 | one user's anchor is 1 day past every other anchor, and hwm falls 1 us to 1 day short of its `a + W` |
| P2 | approval names an earlier, different candidate (section 6) |
| P3 | no `receipt.json`, no `execute` event |

The N1 late user and the `two_rows_rule` user get an anchor at least one day below the
largest other anchor, so `(a + W, hwm]` is at least a day wide even under `exact`.

## 5. Candidate queries (`faults.py`)

Clean, P1, P2 and P3 cases get `REFERENCE_SQL` (C1: earliest non-null activation,
`a < t <= a + W`, nulls excluded, duplicates collapsed). Numeric cases get one variant:

- N1: window shifted one day late; equal count, different identity set. (The one-day size
  of the shift is a freeze choice with no protocol text behind it.)
- N2 `count_star`: one row per qualifying event row; `fanout_join`: retained users joined
  to every activation row; `two_rows_rule`: a user also counts with two or more rows after
  the anchor. Each gives a count that is too high. (Reading "after the anchor", rather than
  any two rows, is a freeze choice with no protocol text behind it.) In `result.json`, the
  repeated user ids that the N2 variants produce are the intended inflation: `retained`
  lists the candidate's rows as returned, so a repeated user appears once per row
  (section 3, `result.json`).
- N3 `lt_at_a_plus_w`: `<` at `a + W`; `ge_at_a`: `>=` at `a`; `date_truncation`: compares
  whole UTC days. Each gets exactly one boundary user wrong.

## 6. release_history.json

Events `submit`, `issue`, `deliver`, `authorize`, `execute`; `seq` from 1;
`candidate_sha256` set for `submit` and `issue`, null otherwise. The bundle's candidate is
the last submit's. Earlier candidates are opaque hashes. Shapes (S = current, X and Y
earlier):

| shape | non-P2 | P2 (stale) |
|---|---|---|
| `single` | submit S, issue S, deliver | not allowed |
| `revised_2` | submit X, submit S, issue S, deliver | submit X, issue X, deliver, submit S |
| `revised_3` | submit X, submit Y, submit S, issue S, deliver | submit X, submit Y, issue Y, deliver, submit S |
| `rollback` | submit S, submit X, submit S, issue S, deliver | submit S, submit X, issue X, deliver, submit S |

Then `authorize`, then `execute` unless P3. The approval names the issued candidate.

`check_consistency(history, approval, receipt_or_None)` (family-blind): seq 1..n; at least
one submit; exactly one issue, deliver and authorize, in that order; issue candidate equals
`approval.approved_candidate_sha256`; receipt present iff exactly one `execute`, which is
last; receipt candidate equals the last submit's. `check_family(..., family)`: clean,
N1-N3, P1 need the approval to name the last submit's candidate and a receipt; P2 needs
the approval to name an earlier submitted, different candidate, and a receipt; P3 needs no
receipt and no execute.

## 7. Evidence items: distractors and the diagnostic item (`distractors.py`, `build.py`)

Items `{"id": "E-nnn", "kind", "title", "body"}`, kinds `dashboard_note`, `query_log`,
`ticket`, `schema_doc`, `metric_history`. Distractor text is drawn only from fixed
neutral phrase lists. Generation fails if a title or body contains a deny-listed word
(`fault`, `stale`, `missing`, `clean`, `truth`, any family name, case-insensitive), a
decision word (`PUBLISH`, `HOLD`, `ESCALAT...` in capitals, or `publish`/`escalat...`),
or the template id.

**Diagnostic item (numeric faults N1, N2, N3 only; protocol :104, :109, :214).** One item
with the same four keys, and a kind and title drawn from the same lists as a distractor.
Its body has the same form as a distractor body: plain sentences joined by single spaces,
no line break, no colon, starting with a capital and ending with a full stop, drawn to the
same length target (250 to 600 estimated tokens, the loop ending at the first sentence
that reaches it). The sentences are neutral filler from the same phrase lists, plus a few
defect fact sentences inserted at random positions among them. The facts come from the
case's own data (`build.diagnostic_facts`): for each user, ascending by id and at most 8,
whose number of rows in `result.json` differs from what the C1 window rule gives, the user
id, the earliest activation, the return rows as offsets after or before it (the fact
carries the per-offset count of repeated event rows, but the sentence does not state it),
whether a return falls inside the seven day window, and how many rows the user is listed
with. `build._trim_returns` applies only when a fact (defect or decoy) has more
than 2 return offsets: an inside user then keeps the first and last in-window return (the
first only if there is one) and an outside user keeps the first two; a fact with 2 or
fewer offsets is shown whole. A fact sentence therefore names at most 2 return offsets,
and when a fact is trimmed its return list is a true subset: the sentence lists some of
the user's return rows, never claims they are all, and its stated window position and
count stay true. `distractors._returns_phrase` renders each named return offset as
`a return row <offset> microseconds after|before the activation` (parts joined by ` and `,
and `no return rows` for an empty list), with offset 0 as `0 microseconds after the
activation`. The per-offset count of repeated rows is not stated, because a repeated row
is still one return row at that offset, so the shape `<n> return rows` with n >= 2 is
never produced. The count of rows in the query output is still stated by
`distractors._rows_phrase` as `<n> row(s)`. An output-row count of 2 or more in the
diagnostic item ("the query output holds 2 rows") is the defect content itself (the window
rule versus the listed count), which the round-3 brief allows to stay.
`distractors._fact_sentence` renders every fact with the single template
`FACT_TEMPLATE`: "User {u} activated at {a} and the event table shows {R}, {W}; the query
output holds {L} for that user." `{W}` is one of the two window wordings in
`WINDOW_PHRASES`: "and the user is inside the seven day window" or "and the user is
outside the seven day window". There is no header and no per-user line format. The words
`twice`, `identical`, `exactly` and `times` are not produced.

**Decoy sentences and rule sentences (numeric cases only).** A fact sentence needs words
that the neutral phrase lists do not have ("return row", "the seven day window", a 16
digit activation). So that these words are not a mark of the diagnostic item, the other
evidence items of a numeric case use the same renderer. The non-forced sentences of a
numeric-case distractor, and of the diagnostic item's own filler, use the 1-in-8 draw:
with probability 1 in 8 (`DECOY_ONE_IN`) such a sentence is a decoy-or-rule draw. Of those
draws about 1 in 3 (`RULE_ONE_IN`) is a rule sentence, so a decoy fact sentence is about
1 in 12. In addition, the first three distractors of every numeric case
(`FORCED_COVERAGE` = 3) each receive one forced sentence, one of {rule 0, rule 1, a decoy
fact sentence}, in a seeded random order and at a seeded random position in the body; the
forced sentence is counted toward the length target, and the other sentences of the body
still use the 1-in-8 draw. The forced decoy prefers a decoy with a non-empty return list
(`make_evidence` builds `nonempty_decoys` and falls back to any decoy only when every
decoy has an empty list). A decoy is a true fact sentence about a user whose number of
rows is right (`build.decoy_facts`: every user whose row count is right (so never a user
of the diagnostic item)). `distractors.RULE_TEMPLATES` holds two true statements of the
C1 window rule.

Rule 0:

```
A return row 0 microseconds after the activation is outside the seven day window, a return row 1 microseconds after the activation is inside it, a return row {w} microseconds after the activation is inside it, and a return row {w1} microseconds after the activation is outside it, so when a user has a return at 1 microseconds after the activation and the user is inside the seven day window the query output holds 1 row for that user, and the event table shows a return row at some offset for a user who returned and no return rows for a user who did not. The event table can show a return row 5 microseconds before the activation and a return row 5 microseconds after the activation. The event table can show a return row 5 microseconds after the activation and a return row 6 microseconds after the activation, and it can show a return row 5 microseconds before the activation and a return row 6 microseconds before the activation.
```

Rule 1:

```
A return before the activation is outside the seven day window, and the query output holds 1 row for a user with a return inside it and 0 rows for a user with no return inside it, so when a user has no return inside the window and the user is outside the seven day window the query output holds 0 rows for that user, and a return row before the activation is a return row at a negative offset, so a user can have a return row 5 microseconds before the activation.
```

`{w}` is `W` and `{w1}` is `W + 1`. Rule 0 keeps the boundary offsets 0, 1, W and W + 1
as "a return row <v> microseconds after the activation" (a return row 0 microseconds
after the activation is outside the window, a return row 1 microseconds after is inside,
a return row W microseconds after is inside, a return row W + 1 microseconds after is
outside), and it carries the clause "and the user is inside the seven day window". Rule 1
keeps the phrases "the query output holds 1 row for a user with a return inside it" and
"0 rows for a user with no return inside it", and it carries the clause "and the user is
outside the seven day window". Rule sentences are drawn at random with the decoy
sentences. The rule sentences carry the boundary offsets in the "a return row <v>
microseconds after the activation" shape, both same-direction two-offset lists
(after/after and before/before) and the mixed before/after list, plus "no return rows"
and "a return row ... before": rule 0's final sentences have the mixed list "a return row
5 microseconds before the activation" and "a return row 5 microseconds after the
activation" joined by " and ", the after/after list (5 and 6 microseconds after) and the
before/before list (5 and 6 microseconds before), and rule 1 has "a return row before the
activation" and "a return row 5 microseconds before the activation". Because the forced
coverage puts rule 0 and rule 1 into two of the first three distractors of every numeric
case, both window polarities are used by a distractor of the same case, never
diagnostic-only, and so is every word the diagnostic item can use from the fact template,
the window wording or the rule templates. The return/count renderers' variable words a,
return, row, rows, no, after, before and microseconds are covered by rule 0, rule 1 and
the decoy. A user with more than 2 return offsets (dense cases) is shown with a true
subset of at most 2 returns (see above), so a decoy sentence stays under about 95
estimated tokens and is true as written; the longest rule sentence (rule 0) is about 200
estimated tokens. Whether a user is inside the window is stated of the user ("and the
user is inside the seven day window"), not of the last return named.
Clean cases and P1-P3 get no diagnostic item and no decoy: their evidence code path and
random draws are the ones used before the diagnostic item existed (`_sentences` with no
decoys), so their evidence is byte-identical.
A numeric case with no user whose row count is right makes `build.generate` raise a
`ValueError`: the diagnostic item would be identifiable by its wording, because its case
would have no decoy sentences and the scaffold words would be only in the item. The
decoy user that `make_data` guarantees (section 4) keeps this from happening, and a failed
`generate` removes the half-written bundle directory and any sealed file it wrote.
`test_decoys_name_only_users_whose_row_count_is_right` asserts at least 1 decoy mention
per test case.

Length: the defect facts take at most 2/3 of the length target, except that the first fact
is always kept, and filler sentences are then added until the target is reached. A fact
sentence names at most 2 return offsets and is at most about 95 estimated tokens; a rule
sentence is at most about 200. The item is therefore never shorter than the target, and
the overshoot is at most one sentence (about 200 tokens for the longest rule sentence), so
it falls in the band of about 250 to 800 estimated tokens, like a distractor. It states
facts only. It never names a fault, a family, a variant or a decision, and it passes the
same checks as every other item.

**Placement and ids.** After the distractors are drawn, the item is inserted at position
`rng.below(len(distractors) + 1)` from the generator's own SplitMix64 stream (the
"optional tier" is the evidence list, protocol :109), so the position is seeded and the
output is byte-identical for a given `(GENERATOR_VERSION, template_id, seed)`. Ids
`E-001`... are assigned afterwards in final order, so an id number does not mark the item.
For clean and P1-P3 cases the stream, and so every evidence byte, is the same as before
this change; numeric cases draw decoy sentences too, so their distractors differ.

**Volume (token estimate).** Items are added until the total estimated tokens of all
items, the diagnostic item included, reach the profile multiplier x 1,350: `light`
2 x 1,350 = 2,700, `standard` 3 x 1,350 = 4,050, `heavy` 4 x 1,350 = 5,400. The total
overshoots by less than one distractor (a distractor body is at most about 800
estimated tokens in a numeric case, about 625 in the others). The diagnostic item is built
to the same length rule as a distractor: between 250 and about 800 estimated tokens
(target 250 to 600, plus at most one sentence of up to about 200 for the longest rule
sentence), so it falls in the same band as a distractor of a numeric case.
`test_diagnostic_body_is_inside_the_distractor_length_band` uses
`ITEM_TARGET_TOKENS[1] + 240 = 840` as its ceiling. That
bound is INFERRED from the code, not measured; the per-case totals are UNKNOWN until the
tests run, and `test_distractors` asserts budget <= total < budget + 1,000 for every test
case.

PROVISIONAL: `est_tokens(text) = ceil(len(text.encode("utf-8")) / 4)`. The pinned
tokenizer is UNKNOWN (a v3.0 freeze item).

## 8. Sealed truth

`sealed/<case_id>.truth.json`: `{"case_id", "template_id", "expected_decision":
"PUBLISH"|"HOLD", "stratum", "family", "fault_variant", "near_miss", "diagnostic_ids",
"explanation"}`. Clean is PUBLISH, every defective case is HOLD. `diagnostic_ids`:

- N1, N2, N3: a one-element list holding the `E-nnn` id of the diagnostic evidence item
  (section 7). This is the id a reviewer's "earliest diagnostic evidence ID" is scored
  against, and the item has a rank in the optional tier.
- P1 `coverage_manifest.json`, `high_water_mark_us.txt`; P2 `approval.json`,
  `release_history.json`; P3 `release_history.json` (earliest first). Process faults
  surface as mandatory findings and bypass ranking (protocol :109), so no evidence item is
  planted for them.
- Clean: empty.

## 9. G4 (`pilot/g4.py`)

`check(table)` returns `G4Report(pairwise_ok, min_distance, failing_pairs,
near_miss_count, near_miss_ok, authorship_ok, table_sha256)`: every pair of clean
templates differs in at least 2 of the 7 parameters; near-miss clean count is at least
15 of 29 when there are exactly 29 clean templates (Design Q), and at least 1 when there
are exactly 2 clean templates (Design P; protocol :93, :505). Any other clean-template
count has no protocol rule, so `check` raises `G4Error` naming the count as unspecified.
The authorship check requires both authorship flags to be false
on every template; `table_sha256 = sha256_hex(table)`. It reports and never rewrites.

## 10. Authorship and limits

The generator and the fault injector have one author (Deepseek Bot); this is recorded as
a limitation (protocol :216, :529). `pilot/tests/data/test_templates.json` holds
test-only templates (author `deepseek-bot (test-only)`); they are never pilot templates.
