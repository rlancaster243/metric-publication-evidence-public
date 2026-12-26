# Run 10 integration record (S5)

Integration of the four run 10 builder branches into `run10/integration`.
This file is the S5 record. Freeze hashes stay in the pre-registration as
`TO FILL AT FREEZE`; they are not filled here.

## Base and head

- Base SHA (`main` at brief time, still this SHA at S5 start):
  `a0a392b143baa23a9ede456b3bb49f41f5e26aaa`
- Branch: `run10/integration`
- Head SHA after the four merges (before S5 glue commits):
  `ff14df0f532a4822cd63e83e50e34f4c50e2006c`
- Glue head whose `ci` / `pilot-replay` runs are recorded below:
  `d0cf2596144c141c1341d5b6414d524125db5512`
  (PR #44). A later commit that only fills this file is not given a third
  edit cycle; its Actions run ids belong in the S5 report.

## Merged branch heads

| Run | Branch | Head SHA |
|---|---|---|
| S1 | `run10/s1-prompt-fix` | `4cca02221dbab2e13b0a3b16d8861ece642ff590` |
| S2 | `run10/s2-harness` | `a454a9b994877bc8dd79bd896d4825ba4e38aab9` |
| S3 | `run10/s3-cases-scoring` | `23441816b4efc610bed8a498c68a20e66a91783f` |
| S4 | `run10/s4-prereg` | `b0817c24aa9e3656d3fe0953077bdf1458056a92` |

Each head matched its run report, descended from `a0a392b1`, and changed only
its allowed paths. Merges were `git merge --no-ff` in order S1, S2, S3, S4.
No conflicts. No force-push.

## Merge commits on `run10/integration`

| Merge | Commit SHA |
|---|---|
| S1 | `973e121e16ad8be6dafc57416692f319bd864c54` |
| S2 | `eb803e5cd8591eb5c956de3323de16d7a7dd4d91` |
| S3 | `d7cc90d55e227ff7a96661ed8e3b867526fcba09` |
| S4 | `ff14df0f532a4822cd63e83e50e34f4c50e2006c` |

## CI run ids

For glue head `d0cf2596144c141c1341d5b6414d524125db5512` (PR #44):

| Workflow | Run id | Head SHA | Conclusion |
|---|---|---|---|
| ci | [49695909876](https://github.com/rlancaster243/metric-publication-evidence/actions/runs/49695909876) | `d0cf259` | success (jobs `lean`, `tlc`) |
| pilot-replay | [49695910257](https://github.com/rlancaster243/metric-publication-evidence/actions/runs/49695910257) | `d0cf259` | success (job `offline`) |
| leanbot | [49695909827](https://github.com/rlancaster243/metric-publication-evidence/actions/runs/49695909827) | `d0cf259` | success (job `comparator`; not required for S5) |

`pilot-run` was not dispatched.

## Dry-run result

S5 does not treat a local workspace dry run as the dry-run result. Source:
`pilot-replay` run 49695910257 on `d0cf259`.

- **G7 dry run** (workflow step, no run 10 options): **pass**. Ran twice;
  stdout, `decisions.jsonl`, and `summary.json` compared equal; no
  `*.truth.json` in the output; artifact `g7-dry-run` uploaded (id
  16952933682). This is the default harness path, byte-checked in unittest
  `test_dry_run_without_run10_options_matches_a0a392b1_bytes` (**ok**).
- **Offline tests**: **pass**. `Ran 594 tests in 14.137s`, `OK (skipped=3)`.

Run 10 checks inside that offline job (all **ok** unless noted):

| Check | Test | Result |
|---|---|---|
| Default-path byte-identity | `DefaultPathIdentityTests.test_dry_run_without_run10_options_matches_a0a392b1_bytes` | pass |
| Prompt-condition baseline + hash | `test_cli_prompt_condition_baseline_is_recorded_and_uses_frozen_file`; S5 `test_cli_baseline_dry_run_records_frozen_sha256` | pass |
| Prompt-condition fix + hash | `test_fix_condition_loads_reviewer_common_fix_identically_for_a_and_b`; `test_dry_run_records_hashes_not_bodies_for_both_conditions`; S5 `test_cli_fix_dry_run_records_s1_sha256` | pass |
| Ranker-skip byte-identity | `test_a_and_b_decisions_are_byte_identical_with_skip_on_and_off` | pass |
| Logging byte-identity | `test_calls_and_reviewer_requests_are_byte_identical_with_logging_on_and_off` | pass |
| S1 two-line fix | `test_run10_prompt_fix` (5 tests) | pass |
| S3 cases/scoring | `test_run10_cases_scoring` (20 tests) | pass |
| S5 cross-run | `test_run10_integration` (6 tests) | pass |

Skipped in that job (not failures):

- `LiveGuardTests.test_every_recorded_trace_against_the_binary` (`MPE_GUARD_BIN` unset; those bins run in the `ci` lean job)
- `LiveRetentionTests.test_runner_on_the_six_fixtures` (same)
- `test_cli_fix_skips_with_message_when_file_missing` (fix file present after S1 merge)

The G7 workflow step itself does not pass `--prompt-condition`. Those dry
runs ran only as unittests. No workflow file was added or changed.

## Review passes

### Pass 1 (against `a0a392b1` after S5 glue)

Checked: S2 loads the S1 fix file; S3/S4 cell and option names match S2;
`reviewer_common.txt` sha256 `738b212afd699fd5da6719ebae20048c12ac209a6b1a4883b836aa838eee4261`;
default-path dry-run bytes match `a0a392b1`; fix prompt differs in exactly the
two approved lines; `$10` stop reads `pilot/run10/ceiling.json` for all four
cells; signed budget `abort_usd` 100 hash
`b61211447d9791af4e5ffa293306a8b2dc4a24048950b1effb380632d437e976`; no key,
template table, `*.truth.json`, or bundle set committed; pre-registration
holds predictions, R0–R10, kill criteria, controls, second scorer PENDING;
freeze cells unfilled.

Found: S2 `rationale.jsonl` schema does not include the S3 R8 booleans, so R8
is `not computed`. Procedure still read as if R8 might be reported once
logging exists.

Fixed: `docs/run10/RUN10-PROCEDURE.md` now states R8 is dropped under J7
because those booleans are absent. No classifier added.

### Pass 2 (after `ci` / `pilot-replay` green on `d0cf259`)

Re-checked the S5 list against `a0a392b1`. No new findings. CI conclusions
above. Did not skip, xfail, or mask a failing test.

## Open items

- S3 R8 expected `rationale.jsonl` booleans. S2 writes redacted `rationale`
  plus `opened_item_ids`. S6 reinstated R8 on that S2 schema (plan section
  7.6; logging was added cleanly). `cites_claimed_defect` stays
  `method pending` until Mesh fixes a method before scoring.
- Run 9 reproduction (`scripts/run10_score_agg.py --run9`) must still be run
  by Mesh on the scoring machine; run 9 outputs are not in this repo.
- Pre-registration freeze cells remain `TO FILL AT FREEZE`.
- Duplicate S4 agents: remote head is `bc-656e92bb` (`b0817c2`); the other S4
  did not overwrite it.
- G7 workflow step is default-path only (no `--prompt-condition`). Prompt-
  condition dry runs with hash check ran in offline unittests, not as a
  separate workflow step. Workflow files were not changed.
- S2 `test_cli_fix_skips_with_message_when_file_missing` skips after S1 is
  merged. The positive CLI-fix path is covered by S5
  `test_cli_fix_dry_run_records_s1_sha256`.

## S6

S5 dropped R8 under J7 because S2 `rationale.jsonl` does not write the
boolean fields S3's scorer expected. That was wrong. Plan section 7.6 drops
R8 only if rationale logging cannot be added cleanly. S2 did add it cleanly:
`rationale.jsonl` holds the redacted rationale plus `opened_item_ids`. S6
reinstates R8 only.

- Start head: `bdfbfd5ba6460b71b5d78c6cf7c1c30ecf8030a6`
- Branch: `run10/integration` (this PR #44; no new branch, no new PR)
- S6 change head: `2a87510cb0537b6e28e6146f08458da85b749a7c`
  (`fix: reinstate run 10 R8 from S2 rationale.jsonl`)
- What changed: pre-registration R8 row restored (descriptive only); C5/J7
  text records that logging was added; procedure no longer drops R8; scorer
  computes `cites_unread_or_unverifiable` from the S2 schema (unread =
  cited openable id not in `opened_item_ids`); `cites_claimed_defect` is
  `method pending`; missing file is `not logged`; cases-and-scoring states
  the id-matching rule; tests cover unread / opened-only / no citations /
  missing file / method pending.
- S2 logging (`pilot/cli.py`, `pilot/pipeline.py`, harness files) was not
  changed. Freeze cells stay `TO FILL AT FREEZE`. Second scorer stays
  PENDING.
- `open_item` id list checked complete: `EVIDENCE_ID` `^E-\d{3}$` and
  `FILE_NAMES` (11 names). `contract.md` and `bundle.sha256` are not
  openable. No other formats added.

For S6 change head `2a87510cb0537b6e28e6146f08458da85b749a7c` (PR #44):

| Workflow | Run id | Head SHA | Conclusion |
|---|---|---|---|
| ci | [49699822195](https://github.com/rlancaster243/metric-publication-evidence/actions/runs/49699822195) | `2a87510` | success (jobs `lean`, `tlc`) |
| leanbot | [49699822434](https://github.com/rlancaster243/metric-publication-evidence/actions/runs/49699822434) | `2a87510` | success (job `comparator`) |
| pilot-replay | [49699822169](https://github.com/rlancaster243/metric-publication-evidence/actions/runs/49699822169) | `2a87510` | success (job `offline`) |

`pilot-run` was not dispatched. Offline tests: `Ran 599 tests in 14.380s`, `OK (skipped=3)`. A later commit that only fills this file is not given a third edit cycle; its Actions run ids belong in the S6 report.

### S6 review passes

Pass 1 (diff against `bdfbfd5`): R8 shares should use `baseline_clean_holds` as the denominator, not matched-only. Fixed before the first push. No classifier. Run 9 mode untouched. Allowed paths only.

Pass 2 (after `ci` / leanbot comparator / `pilot-replay` green on `2a87510`): no new findings. Did not skip, xfail, or mask a failing test.

## S7

S7 closes yellow review findings Y1–Y5 on PR #44. Start head:
`b07437a39db55ef880f129faf1012685947337b1`. Branch `run10/integration`
(this PR #44; no new branch, no new PR).

### Y1–Y5

- **Y1.** Pre-registration C1–C6 now quote plan v1 rows 49–54 verbatim
  (claim / evidence so far / refuting observation). S4 had inverted C5
  (unread/unverifiable is a C1-support branch, not C5) and paraphrased
  C1–C4 and C6, dropping the refuting-observation column. R1 tests C1;
  R7 reads C2/C3; R8 reads C5. Pass/fail thresholds and rows R0–R10 are
  unchanged. Recorded as a before-freeze amendment to an unfrozen draft:
  the S4 reconstruction was not verbatim. See
  `docs/amendments/PREREG-2026-12-15-run10.md` section "Commitment and
  amendments".
- **Y2.** Outcome meanings in the pre-registration and in
  `docs/run10/RUN10-PROCEDURE.md` now quote plan section 6 verbatim,
  including "Next: C5 (case construction) becomes the lead, checked from
  R8".
- **Y3.** Live run 10 refuses to start without `--run10-spend-record`.
  `--run10-init-spend-record` refuses if the record file exists. No
  environment variable overrides the ceiling path or value;
  `MPE_RUN10_CEILING` is removed from `scripts/pilot-live-local.sh`.
  Live `--run10-ceiling` must name `pilot/run10/ceiling.json`, and the
  ceiling is always read from that file (10.00 USD). Before each
  session, remaining budget below `guard.max_session_cost_micro` ($0.30
  from the signed budget) stops the run so spend cannot overshoot $10.
  A cell crash writes incurred spend to the record (try/finally),
  marked incomplete with stop reason `cell_crash`. Default path and
  `abort_usd` 100 / `pilot/budget/live-budget.json` are unchanged.
- **Y5.** Cited-id normalization strips parentheses and braces.
  `opened_item_ids` use the same normalization. Unmatched holds are a
  separate count and are not in the R8 share denominator. R8 stays
  descriptive; `cites_claimed_defect` stays `method pending`. S2
  `rationale.jsonl` records no `open_item` success flag, so every listed
  id is treated as opened (follow-up for Mesh; logging unchanged).
- **Y4.** PR #44 description: R8 is reinstated (S6), descriptive only,
  `cites_claimed_defect` method pending. Not dropped.

### CI run ids

For S7 change head `38a7a71227d5a10f43bfa4c1f14c772c953d3bbc` (PR #44):

| Workflow | Run id | Head SHA | Conclusion |
|---|---|---|---|
| ci | [49703031391](https://github.com/rlancaster243/metric-publication-evidence/actions/runs/49703031391) | `38a7a71` | success (jobs `lean`, `tlc`) |
| leanbot | [49703031473](https://github.com/rlancaster243/metric-publication-evidence/actions/runs/49703031473) | `38a7a71` | success (job `comparator`) |
| pilot-replay | [49703031470](https://github.com/rlancaster243/metric-publication-evidence/actions/runs/49703031470) | `38a7a71` | success (job `offline`) |

`pilot-run` was not dispatched. Offline tests locally: `Ran 610 tests in 40.416s`, `OK (skipped=3)`. A later commit that only fills this file is not given a third edit cycle; its Actions run ids belong in the S7 report.

### S7 review passes

Pass 1 (diff against `b07437a`): Y3 live-run tests asserted the substring `spend record`, which the refusal message does not contain (`--run10-spend-record`). Fixed the assertions. Pipeline wrap for crash persist is try/finally; default path still byte-identical. No classifier. Allowed paths only.

Pass 2 (after `ci` / leanbot comparator / `pilot-replay` green on `38a7a71`): no new findings. Did not skip, xfail, or mask a failing test.

## S8

Pre-spend cleanup of the PA r2 findings N1, N2, N3, Y5 and the failed-open
flag. Branch `run10/s8-prespend`, start base
`3f4117cb286475ed7bc077cab1fe360cbfdfed9a` (main, merge of PR #44). Built
locally with the Claude Code CLI (model Claude Sonnet 5.5) on Russell's
instruction (2026-12-17 10:19 PM CT). Local commits only so far.

**CI status: CI is pending the push; no CI run ids yet.** Nothing here claims
`ci`, `leanbot comparator` or `pilot-replay` green. Offline tests locally:
610 tests before the change; 650 after (`OK (skipped=3)`); 654 after the
direct `run_pipeline` backstop follow-up (`OK (skipped=3)`).

- **N1.** `pilot/live.py` `run10_live_selected`: an arm selection that is a
  non-empty subset of {A, B} is run 10 whatever the replicate count and with or
  without `--prompt-condition`; an arm list that cannot be read is treated as run
  10 (fail closed). `pilot.cli run` refuses without `--run10-spend-record`
  before any client is built. `scripts/pilot-live-local.sh` sets `run10_live`
  for `MPE_ARMS` naming only A and/or B, whatever `MPE_REPLICATES` is. The
  default path (no run 10 options, all seven arms) is unchanged. The
  direct `run_pipeline(live=True, ...)` backstop now passes the arm list
  unconditionally, so arms A, B or A,B refuse at any replicate count (including
  1) before any client call when there is no run 10 spend record. Four old
  offline tests that drove `run_pipeline(live=True, arms=("A",))` with mock
  clients and no record now select arm C instead (not a subset of {A, B}); their
  assertions are unchanged and the refusal is not exempted for them.
- **N2.** `begin_run10_cell` writes `<record>.init` (atomic temp file plus
  exclusive link) at init. Init refuses if the marker exists, even when the
  record is gone (no zero record is written), and refuses if the record exists
  without the marker. Later cells refuse if the marker is missing. Operator
  steps are in `docs/run10/RUN10-PROCEDURE.md`.
- **N3.** Before each reviewer session and each ranker call in a run 10 cell,
  the record is atomically rewritten with spend so far plus the worst case
  (`guard.max_session_cost_micro`, $0.30) and an `in_progress` entry; after the
  call settles it holds the actual spend. A cell found with an `in_progress`
  entry at the start of the next cell is counted at its persisted value and
  recorded as incomplete (`unfinished_cell`). **Choice: a retry of the same
  unfinished cell is refused (fail closed); it is not continued.** Python
  exceptions keep the existing `try/finally` path (incomplete, `cell_crash`).
  The pre-session $10 stop uses the persisted base plus this invocation's
  settled spend.
- **Y5.** `scripts/run10_score_agg.py` also strips a trailing `;` and `:` and
  the curly quotes U+201C, U+201D, U+2018, U+2019, for cited ids and
  `opened_item_ids` alike. `R8_RULE` and `docs/run10/cases-and-scoring.md`
  list them.
- **Failed-open flag.** `pilot/agent_loop.py` records `(item_id, ok)` per
  executed `open_item` call (`ok` false if it raised or the result starts with
  `error: `) and tells an optional `note_open_item` hook on the client; tool
  results, messages, requests and decisions are unchanged.
  `pilot/pipeline.py` adds `opened_items` (`{"id", "ok"}`) to
  `rationale.jsonl`, written only with `--log-rationale`; `opened_item_ids`
  stays. The scorer counts an id as opened only if a success is logged when
  `opened_items` is present, and keeps the old rule on old logs; `R8_RULE` says
  so. Reviewer requests are byte-identical with logging on and off.

### S8 open items (not decided here)

- `cites_claimed_defect`: method pending. No classifier.
- Second scorer: PENDING.
- Live-run location and key handling: Mesh decides before the spend go.
- `--run9` scorer reproduction (expect A 18, B 19, 124/126 held, 0 errors): not
  yet run off the shared box; run 9 outputs are not in this workspace.
- Freeze cells: TO FILL AT FREEZE. Sealed fresh set: Professor, separate sealed
  step.
- N2 residual: if the operator deletes both the record and the marker, code
  cannot detect the reset; the operator watch stays part of the procedure.
- Closed (follow-up): the programmatic `run_pipeline()` backstop in
  `pilot/pipeline.py` now detects arm-only run 10 for all replicate counts, the
  same as `pilot.cli run` and `scripts/pilot-live-local.sh`. A live call with
  arms A, B or A,B and no spend record raises `Run10CeilingError` before any
  client call; an unreadable arm list fails closed. The default path is
  unchanged.
