# Run 10 operator procedure

Operator steps for the run 10 kill test. Companion to
`docs/amendments/PREREG-2026-12-15-run10.md`. Docs only. Exact CLI flags come
from run S2 (harness); exact scoring commands come from run S3. Do not invent
flags here.

Live provider keys and the live scored run are out of builder scope. Builders
never handle live keys. Builder code never runs on the shared Mesh box.

## 1. Confirm the pre-registration is committed and pushed

Confirm `docs/amendments/PREREG-2026-12-15-run10.md` is committed and pushed on
the integration head that will run.

A merge is **not** required for this check. Merge is Russell's decision alone.
Do not merge anything in this procedure.

If the pre-registration is not committed and pushed, stop. Do not author the
fresh set. Do not dry-run as a prelude to a scored run. Do not make a paid call.

## 2. Author the fresh set (separate sealed step)

After integration, in a **separate sealed step** that is not runs S1–S4:

- Generate 90 fresh sealed synthetic templates with the repo generator
  (`pilot/generator`) from a new template table with new seeds.
- Same author as the earlier set ("Professor"), labelled single-author.
- Same metric (seven-day retention).
- 45 clean, 30 numeric, 15 process. Numeric families spread evenly over N1, N2,
  N3 (10 each). Process families spread evenly over P1, P2, P3 (5 each).
- Do not reuse the old sealed set.
- Do not commit the template table, sealed truth (`*.truth.json`), or generated
  bundles.
- Freeze the set. Record its sha256. Fill that sha256 into the pre-registration
  freeze cell "Fresh template table sha256" **before any scored run**.

The table and truth stay local to the machine that scores. Only aggregates leave
it.

## 3. Run the controls (plan section 7.5)

Run these before any paid scored run. If any control fails, results do not count.

1. **Known-bad.** The generator's defective templates must be scored HOLD by the
   sealed oracle.
2. **Known-good.** The clean templates must be scored PUBLISH by the sealed
   oracle, and B's mandatory checks must raise no finding on them.
3. **Harness.** A scripted dry run (no live calls) on both prompt conditions
   confirms by hash that the intended prompt text reaches the reviewer (step 4).
4. **Scoring.** The run 10 aggregate script must reproduce run 9's summary from
   run 9 outputs before it is used on the new run.

TO FILL AT INTEGRATION (exact control commands):

```
# known-bad / known-good oracle checks (writes outside the repo; fail-closed if not):
python3 scripts/run10_controls.py \
  --table /abs/path/outside-repo/run10_templates.json \
  --bundles-out /abs/path/outside-repo/control-bundles \
  --sealed-out /abs/path/outside-repo/control-sealed

# scoring-script reproduction of run 9 summary (Mesh; run 9 outputs stay off this repo):
python3 scripts/run10_score_agg.py --run9 \
  --out /abs/path/run9-output \
  --sealed-dir /abs/path/run9-sealed
```

## 4. Dry run on both prompt conditions (no live calls, $0)

Run a scripted dry run, no live provider calls, on **both** prompt conditions
(baseline and fix). Confirm by hash:

- baseline prompt text that reaches the reviewer matches the freeze cell
  "Baseline prompt sha256";
- fix prompt text that reaches the reviewer matches the freeze cell
  "Fix prompt sha256".

Record the dry-run record sha256 and fill the pre-registration freeze cell
"Dry-run record sha256".

Caps stay 16 steps and 2,700 estimated tokens. Final-turn text stays v2.
Reviewer stays deepseek-flash, temperature 0. The default harness path (no run
10 options given) must still behave as on `a0a392b1`.

TO FILL AT INTEGRATION (exact dry-run commands for baseline and for fix):

Use the frozen run 10 table (not the repo test table) after the sealed step.
Confirm `summary.reviewer_common_sha256` and every `prompt_hashes.jsonl`
`reviewer_common_sha256` against the freeze cells. No live keys. `$0`.

```
# dry run, prompt condition = baseline:
python3 -m pilot.cli dry-run \
  --table /abs/path/outside-repo/run10_templates.json \
  --out /abs/path/outside-repo/dry-baseline \
  --sealed-dir /abs/path/outside-repo/dry-baseline-sealed \
  --prompt-condition baseline \
  --arms A,B \
  --skip-unused-ranker \
  --replicates 3 \
  --record-cell-seed \
  --log-rationale \
  --record-prompt-hashes

# dry run, prompt condition = fix:
python3 -m pilot.cli dry-run \
  --table /abs/path/outside-repo/run10_templates.json \
  --out /abs/path/outside-repo/dry-fix \
  --sealed-dir /abs/path/outside-repo/dry-fix-sealed \
  --prompt-condition fix \
  --arms A,B \
  --skip-unused-ranker \
  --replicates 3 \
  --record-cell-seed \
  --log-rationale \
  --record-prompt-hashes
```

## 5. Stop for the spend go

Stop. Report the integration head SHA, the dry-run record sha256, the prompt
hashes, and the CI runs on that head to Mesh.

Do not make a paid call.

Mesh checks the dry run and then releases the spend go that Russell approved
(2026-12-15 7:00 PM CT). Until Mesh releases that go, there is no scored run.

## 6. After the go: four cells live, one run against the $10 ceiling

The live run and its key handling are **out of builder scope**. Live provider
keys (`DEEPSEEK_API_KEY`, `GEMINI_API_KEY`) stay only in the GitHub environment
`pilot-live`. Never in GitHub repo secrets. Never printed. Never copied into
files, logs, commits, test fixtures or output.

The live run is outside CI. `pilot-run.yml` is a readiness check only and never
makes a live call.

After Mesh releases the spend go, run the four cells as **one** run against the
$10 ceiling:

| Cell | Arm | Prompt condition | Replicates |
|---|---|---|---|
| 1 | A | baseline | 3 |
| 2 | B | baseline | 3 |
| 3 | A | fix | 3 |
| 4 | B | fix | 3 |

Purpose of the run 10 options (exact flags come from run S2; do not invent them):

- select arms A and B only (do not run B+, C, C-shuf, D, or I);
- set replicates to 3;
- select prompt condition baseline or fix;
- enforce the run-level $10 ceiling from `pilot/run10/ceiling.json`.

The operator watches the **cumulative** run 10 spend across all four cells and
stops at $10. The signed budget file and `abort_usd` 100 stay untouched. The $100
pilot abort stays. Caps stay as in run 9. No uncapped Arm A rerun.

**Spend record, init marker and unfinished cells (S8).** Keep the spend record
and its init marker together. They live in the same directory:
`/abs/path/outside-repo/run10-spend.json` and
`/abs/path/outside-repo/run10-spend.json.init`.

- Any live run that selects only arms A and/or B is a run 10 run, whatever
  `MPE_REPLICATES` is. It refuses without `MPE_RUN10_SPEND_RECORD`, before any
  client is built (`pilot.cli run` and `scripts/pilot-live-local.sh`).
- The first cell (`MPE_RUN10_INIT_SPEND_RECORD=1`) writes the marker, atomically,
  and then the record. Init refuses if the marker exists, even when the record
  file is gone (it never writes a new zero record), and refuses if the record
  exists without the marker. Later cells refuse if the record or the marker is
  missing. Never delete either file to "fix" a refusal; stop and tell Mesh.
- **Residual limit:** if the operator deletes both the record and the marker,
  the code cannot tell and a re-init starts at zero. The operator watch of the
  cumulative `spent_usd` stays part of this procedure for that reason.
- While a cell runs, the record carries an `in_progress` entry and its
  `spent_usd` already includes the worst case of the call in flight ($0.30 per
  reviewer session or ranker call, `guard.max_session_cost_micro`). A killed
  process (SIGKILL, power loss) therefore cannot lose spend.
- **Unfinished-cell rule:** if a record still has an `in_progress` entry when a
  cell starts, that cell did not finish. The next cell counts it at the
  persisted worst-case value and records it as incomplete with stop reason
  `unfinished_cell`. A retry of the same unfinished cell is **refused** (fail
  closed); it is not continued. Its outputs are not scored. Tell Mesh before
  any further spend; the $10 stop already counts the persisted value.
- A Python exception still writes the cell as incomplete with stop reason
  `cell_crash`.

If spend reaches $10, stop. If the $100 pilot abort fires, stop.

TO FILL AT INTEGRATION (exact live commands for the four cells):

Operator-run on the scoring machine after Mesh releases the spend go. Never
in CI. Never by a builder. Keys stay in the shell environment only
(`DEEPSEEK_API_KEY`, `GEMINI_API_KEY`); this procedure does not print them.
`EXPECTED_HEAD`, `BUDGET_FILE`, `BUDGET_SHA256`, `TEMPLATE_TABLE`, and
`TEMPLATE_TABLE_SHA256` are freeze-time values. Shared spend record:
`/abs/path/outside-repo/run10-spend.json`. First cell creates it.

```
# A-baseline (first cell; creates the cumulative spend record):
MPE_LIVE=1 \
MPE_PROMPT_CONDITION=baseline \
MPE_ARMS=A \
MPE_REPLICATES=3 \
MPE_SKIP_UNUSED_RANKER=1 \
MPE_LOG_RATIONALE=1 \
MPE_RECORD_CELL_SEED=1 \
MPE_RECORD_PROMPT_HASHES=1 \
MPE_RUN10_SPEND_RECORD=/abs/path/outside-repo/run10-spend.json \
MPE_RUN10_CELL=A-baseline \
MPE_RUN10_INIT_SPEND_RECORD=1 \
scripts/pilot-live-local.sh EXPECTED_HEAD BUDGET_FILE BUDGET_SHA256 TEMPLATE_TABLE TEMPLATE_TABLE_SHA256 /abs/path/outside-repo/A-baseline

# B-baseline:
MPE_LIVE=1 \
MPE_PROMPT_CONDITION=baseline \
MPE_ARMS=B \
MPE_REPLICATES=3 \
MPE_SKIP_UNUSED_RANKER=1 \
MPE_LOG_RATIONALE=1 \
MPE_RECORD_CELL_SEED=1 \
MPE_RECORD_PROMPT_HASHES=1 \
MPE_RUN10_SPEND_RECORD=/abs/path/outside-repo/run10-spend.json \
MPE_RUN10_CELL=B-baseline \
scripts/pilot-live-local.sh EXPECTED_HEAD BUDGET_FILE BUDGET_SHA256 TEMPLATE_TABLE TEMPLATE_TABLE_SHA256 /abs/path/outside-repo/B-baseline

# A-fix:
MPE_LIVE=1 \
MPE_PROMPT_CONDITION=fix \
MPE_ARMS=A \
MPE_REPLICATES=3 \
MPE_SKIP_UNUSED_RANKER=1 \
MPE_LOG_RATIONALE=1 \
MPE_RECORD_CELL_SEED=1 \
MPE_RECORD_PROMPT_HASHES=1 \
MPE_RUN10_SPEND_RECORD=/abs/path/outside-repo/run10-spend.json \
MPE_RUN10_CELL=A-fix \
scripts/pilot-live-local.sh EXPECTED_HEAD BUDGET_FILE BUDGET_SHA256 TEMPLATE_TABLE TEMPLATE_TABLE_SHA256 /abs/path/outside-repo/A-fix

# B-fix:
MPE_LIVE=1 \
MPE_PROMPT_CONDITION=fix \
MPE_ARMS=B \
MPE_REPLICATES=3 \
MPE_SKIP_UNUSED_RANKER=1 \
MPE_LOG_RATIONALE=1 \
MPE_RECORD_CELL_SEED=1 \
MPE_RECORD_PROMPT_HASHES=1 \
MPE_RUN10_SPEND_RECORD=/abs/path/outside-repo/run10-spend.json \
MPE_RUN10_CELL=B-fix \
scripts/pilot-live-local.sh EXPECTED_HEAD BUDGET_FILE BUDGET_SHA256 TEMPLATE_TABLE TEMPLATE_TABLE_SHA256 /abs/path/outside-repo/B-fix
```

## 7. Score and report aggregates only

Score with the run 10 aggregate script. Report aggregates only. Do not copy
template tables, sealed truth, or per-case labels off the scoring machine.

Apply the pre-registered rows R0–R10, the kill criteria, and the outcome
meanings in `docs/amendments/PREREG-2026-12-15-run10.md`. Read rows on majority
labels unless the row says otherwise.

**Outcome meanings and next decisions (MVT v3 G6), locked now:**
- **Positive** (R1 pass, R4 pass, R5 pass): the frozen prompt is a main cause. Next: a replication on a second fresh set with a different defect mix (MVT v3 §6), then reopen mechanism comparisons on the fixed prompt.
- **Negative** (R1 fail): C1 refuted as the main cause; the negative counts as evidence against C1, not a run to retry. Next: C5 (case construction) becomes the lead, checked from R8; any further prompt or budget change goes to Russell.
- **Inconclusive** (cannot tell on R1, or R6 fail): no fix adopted. Next: report; more replicates or more templates only if Russell decides the question is still worth it.
- **Safety failure** (R4 fail): fix rejected even if R1 passes.

Rationale / opened-items logging was added without changing reviewer behaviour
(`--log-rationale` → `rationale.jsonl`: redacted rationale plus
`opened_item_ids`). R8 is reinstated (descriptive only). It is computed from
`rationale.jsonl` by the rule in `docs/run10/cases-and-scoring.md`.
`cites_claimed_defect` is reported as `method pending`.

TO FILL AT INTEGRATION (exact aggregate-script command):

```
# run 10 aggregate script (cell directory names match S2 --run10-cell):
python3 scripts/run10_score_agg.py \
  --a-baseline /abs/path/outside-repo/A-baseline \
  --b-baseline /abs/path/outside-repo/B-baseline \
  --a-fix /abs/path/outside-repo/A-fix \
  --b-fix /abs/path/outside-repo/B-fix \
  --sealed-dir /abs/path/outside-repo/sealed
```

## Order (locked)

1. Pre-registration committed and pushed (merge not required).
2. Fresh set authored, frozen, sha256 filled into the pre-registration.
3. Controls.
4. Dry run on both prompt conditions; prompt hashes checked.
5. Stop for Mesh spend go.
6. Only then the four cells live, as one run against $10, operator watching.
7. Score; report aggregates only.

Do not start any scored run until Mesh has released the spend go. Filling the
pre-registration freeze placeholders is the freeze action, not an amendment.
Any change after that freeze is a new amendment, never an edit.
