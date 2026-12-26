[register: ste-core]
# Run 17 Preregistration: Consumer-Stage Batch-Amortized H2 Evaluation on Sealed 2021 Set E

Status: DRAFT. This preregistration is not locked. Section 4.2 lists the items that stay OPEN before the lock.

## 1. Scope and Freeze Boundary

Run 17 tests hypothesis `H2` again on a fresh unseen 2021 split (`Set E`, `N = 204`).
Russell chose Option B on 2026-12-25: run Run 17 on sealed 2021 `Set E`.
Run 15 recorded both `H2` arms as `"cannot tell"` on `Set C` (`main` `c99c2104c98d121b650f6dc682426c515fdcf2d7`).
Run 16 recorded both `H2` arms as `"cannot tell"` on `Set D` (`main` `7ff1876163c571172c835fab3b717c786c163073`).
Run 17 does not change any Run 14, Run 14b, Run 15, or Run 16 record, hash, or verdict.

This preregistration enforces these freeze rules:
- All 26 Run 14 Section 14 freeze hashes stay unchanged.
- All 8 Run 15 Section 6 freeze hashes stay unchanged.
- All 3 Run 16 Section 6 freeze hashes stay unchanged.
- `pilot/run14/`, `pilot/run15/`, `pilot/run16/`, `docs/RUN14-PREREGISTRATION.md`, `docs/run14b/`, `docs/RUN15-PREREGISTRATION.md`, `docs/RUN15-RESULTS.md`, `docs/run15/`, `docs/RUN16-PREREGISTRATION.md`, `docs/RUN16-RESULTS.md`, `docs/run16/`, and `.github/` stay read-only.
- Run 17 adds files only in `docs/RUN17-PREREGISTRATION.md`, `pilot/run17/`, and `pilot/tests/test_run17_verifier.py`.
- Run 17 keeps the Run 15 `S3+` extraction contract in `pilot/run15/s3_plus.py` unchanged.
- No GPU run and no paid API call occurs until Russell approves the Run 17 live budget.

## 2. Why Run 15 and Run 16 Read "cannot tell"

### 2.1 Stored outcomes

| Run | Commit | Split | Arm | Accuracy difference | Median cost ratio | Median latency ratio | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Run 15 | `c99c2104c98d121b650f6dc682426c515fdcf2d7` | `Set C` (2026) | Primary `GTL-B(S3+)` | `+22.619 pp` | `0.794x` | `4.724x` | `"cannot tell"` |
| Run 15 | `c99c2104c98d121b650f6dc682426c515fdcf2d7` | `Set C` (2026) | Secondary `GTL-B(S0)` | `+92.857 pp` | `3.404x` | `5.812x` | `"cannot tell"` |
| Run 16 | `7ff1876163c571172c835fab3b717c786c163073` | `Set D` (2022) | Primary cold `GTL-B(S0)` | `+90.476 pp` | `565.887x` | `2.578x` | `"cannot tell"` |
| Run 16 | `7ff1876163c571172c835fab3b717c786c163073` | `Set D` (2022) | Secondary cold `GTL-B(S3+)` | `+14.286 pp` | `13.326x` | `1.841x` | `"cannot tell"` |

Run 16 scored `GTL-S1(S3+)` at `204/204` (`100.0%`, 95% Wilson [`98.15%`, `100.0%`]) with `0` false publishes, `0` false holds, and `0` wrong reason.
Run 17 cites these outcomes as stored. It does not relabel them.

### 2.2 Design Review Engineer diagnosis (C1 to C4)

Design Review Engineer found 4 structural conflicts in the Run 16 `H2` rule:
- `C1` operating point: Run 16 served at `c = 16` for batch efficiency, but it scored per-request latency. At `c = 16`, the `GTL-S1(S3+)` consumer median rose from `90.183 ms` (`c = 1`) to `270.177 ms`.
- `C2` metric boundary: Run 16 scored cost as amortized batch GPU cost, but it forbade amortized wall time for latency. The two clauses pull concurrency in opposite directions.
- `C3` physical floor: Run 16 put the shared sequential Lean gate (about `42 ms`) inside `latency_ms` for both arms. The `1/5` rule then taxes `GTL-S1` by `0.8 * gate_ms` (about `34 ms`).
- `C4` glossary gap: the mesh glossary had no entry for latency, per-request response time, or amortized batch throughput.

Section 5.1 resolves `C1`. Section 5.2 and Section 5.3 resolve `C2`. Section 5.2 resolves `C3`. Section 5.4 resolves `C4`.

### 2.3 Post-hoc metric risk

Run 17 changes the `H2` time metric after two pre-registered `"cannot tell"` outcomes.
Principal Architect rated this post-hoc metric-shopping risk as `3 yellow`.
Run 17 limits this risk in three ways:
- Run 17 locks this preregistration before any Set E case is scored.
- Run 17 uses a fresh unseen split that no earlier run used.
- The Run 17 report cites the Run 15 and Run 16 `"cannot tell"` outcomes beside the Run 17 result.

## 3. Frozen Adapter (Zero Retraining)

Run 17 reuses the Run 15 winning pure `bf16` LoRA adapter. Run 17 does no training.
- Base model: `Qwen/Qwen3.5-4B` revision `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a`
- Tokenizer SHA-256: `5f9e4d4901a92b997e463c1f46055088b6cca5ca61a6522d1b9f64c4bb81cb42`
- `adapter_model.safetensors` SHA-256: `73a79aa6820775e5503b58c5d00843c7a5bbef906ba7b84af4c0497424b1b63f`
- `adapter_config.json` SHA-256: `a081b46d47281762ea114839f9047541532d749331eac5d45c751e534c69c7f7`
- `README.md` SHA-256: `bad2f0a09b2155ccd2fecc0471e4bcdf19d630291e3f98327fcad485e3299e20`

Before the live run, the runner checks these hashes and stops on any mismatch.
The runner merges the adapter into the `bf16` base, as Run 15 Stage 2 did.
Before `Set E`, the runner repeats the `Set A` parity gate: `132/132` HF-vs-`vLLM` agreement.

## 4. Fresh Unseen 2021 Split (Set E)

Run 17 uses NYC TLC `yellow` and `green` trip parquet files from `2021-01` through `2021-12`.
The year 2021 is disjoint from `Set D` (`2022`), training (`2023`), `Set A` (`2024`), `Set B` (`2025`), and `Set C` (`2026`).
Run 17 reports `k = 12` month clusters.

### 4.1 Verified 2021 TLC coverage (read-only, 2026-12-25)

The official monthly CSV URL is `https://www.nyc.gov/assets/tlc/downloads/csv/data_reports_monthly.csv`. This is the URL that Run 15 used.
The live CSV returned HTTP `200` with `79,774` bytes and `908` data rows.
The live CSV SHA-256 is `47fa867bf3a72416b3eaca7770b44313fa5645fb5e8102f77f14c797c38ebf94`. This matches the Run 15 and Run 16 CSV hash.
The CSV has `12` Yellow rows and `12` Green rows for `2021-01` through `2021-12`, with `0` duplicate month and fleet pairs.
Each of these `24` rows has a `Trips Per Day` value and a `Percent of Trips Paid with Credit Card` value.
The column `Trips Per Day Shared` is `-` on all `24` rows. The Run 14 contract in `pilot/run14/corpus.py` does not use this column.
No 2021 month is missing for Yellow or Green taxis.

The parquet URL pattern is `https://d37ci6vzurychx.cloudfront.net/trip-data/{yellow|green}_tripdata_YYYY-MM.parquet`. Run 15 and Run 16 used this pattern.
All `24` parquet files returned HTTP `200` to a HEAD request with a non-zero `Content-Length`.
The row counts come from the parquet footer metadata, read with HTTP range requests.

| Month | Yellow trips per day (CSV) | Yellow credit share (CSV) | Green trips per day (CSV) | Green credit share (CSV) |
| --- | ---: | ---: | ---: | ---: |
| `2021-01` | `44,052` | `75%` | `2,467` | `79%` |
| `2021-02` | `48,499` | `76%` | `2,305` | `79%` |
| `2021-03` | `61,643` | `76%` | `2,703` | `79%` |
| `2021-04` | `71,986` | `77%` | `2,897` | `78%` |
| `2021-05` | `80,862` | `77%` | `2,843` | `77%` |
| `2021-06` | `94,462` | `77%` | `2,891` | `74%` |
| `2021-07` | `91,012` | `76%` | `2,698` | `74%` |
| `2021-08` | `89,924` | `76%` | `2,693` | `75%` |
| `2021-09` | `98,723` | `78%` | `3,190` | `73%` |
| `2021-10` | `111,643` | `79%` | `3,574` | `73%` |
| `2021-11` | `115,660` | `78%` | `3,607` | `72%` |
| `2021-12` | `103,586` | `76%` | `3,223` | `69%` |

| File | HEAD status | Rows | Bytes |
| --- | --- | ---: | ---: |
| `green_tripdata_2021-01.parquet` | `200` | `76,518` | `1,333,519` |
| `yellow_tripdata_2021-01.parquet` | `200` | `1,369,769` | `21,686,067` |
| `green_tripdata_2021-02.parquet` | `200` | `64,572` | `1,145,679` |
| `yellow_tripdata_2021-02.parquet` | `200` | `1,371,709` | `21,777,258` |
| `green_tripdata_2021-03.parquet` | `200` | `83,827` | `1,474,538` |
| `yellow_tripdata_2021-03.parquet` | `200` | `1,925,152` | `30,007,852` |
| `green_tripdata_2021-04.parquet` | `200` | `86,941` | `1,534,964` |
| `yellow_tripdata_2021-04.parquet` | `200` | `2,171,187` | `34,018,560` |
| `green_tripdata_2021-05.parquet` | `200` | `88,180` | `1,660,008` |
| `yellow_tripdata_2021-05.parquet` | `200` | `2,507,109` | `38,743,682` |
| `green_tripdata_2021-06.parquet` | `200` | `86,737` | `1,676,692` |
| `yellow_tripdata_2021-06.parquet` | `200` | `2,834,264` | `44,071,592` |
| `green_tripdata_2021-07.parquet` | `200` | `83,691` | `1,618,130` |
| `yellow_tripdata_2021-07.parquet` | `200` | `2,821,746` | `43,697,690` |
| `green_tripdata_2021-08.parquet` | `200` | `83,499` | `1,614,286` |
| `yellow_tripdata_2021-08.parquet` | `200` | `2,788,757` | `43,425,907` |
| `green_tripdata_2021-09.parquet` | `200` | `95,709` | `1,883,216` |
| `yellow_tripdata_2021-09.parquet` | `200` | `2,963,793` | `46,125,883` |
| `green_tripdata_2021-10.parquet` | `200` | `110,891` | `2,167,393` |
| `yellow_tripdata_2021-10.parquet` | `200` | `3,463,504` | `53,286,464` |
| `green_tripdata_2021-11.parquet` | `200` | `108,229` | `2,129,145` |
| `yellow_tripdata_2021-11.parquet` | `200` | `3,472,949` | `53,100,722` |
| `green_tripdata_2021-12.parquet` | `200` | `99,961` | `2,008,137` |
| `yellow_tripdata_2021-12.parquet` | `200` | `3,214,369` | `49,639,052` |

The `24` files hold `31,973,063` rows and `499,826,436` bytes in total.

### 4.2 Set E layout and items OPEN before the lock

Run 17 keeps the Run 15 and Run 16 totals: `N = 204` (`S = 36`, `T = 36`, `C = 84`, `CLEAN = 48`).
Run 17 puts `17` cases in each of the `12` months (`3`, `3`, `7`, `4`).
The planned seed is `run17-setE-2021-v1`.
The gate-PASS workload is `C + CLEAN`, `n_pass = 132`.

This draft does not build `Set E`. These items stay OPEN until a separate `$0` build step completes them:
- The `Set E` build, with `24` parquet SHA-256 values recorded after download.
- The offline Lean gate check on `Set E` (`C` and `CLEAN` `PASS`, `S + T` exact `FAIL`).
- The `slice_keys`, `reference_pipeline`, and corpus manifest SHA-256 values.
- The sealed `Set E` ground-truth SHA-256. The ground truth stays outside git, mode `0600`.
- The `Set E` prompt token distribution.

The lock needs all of these values in this section. The sealed ground truth stays closed until all scored rows are written and checked.

## 5. Consumer-Stage Batch Protocol and H2 Criteria

### 5.1 Aligned concurrency (resolves C1)

All three arms process the `Set E` gate-PASS workload (`C + CLEAN`, `n_pass = 132`) at one operating point, `c = 16`.
- `GTL-S1(S3+)`: `vLLM` on `1x H100 SXM` (`gpu-h100-sxm/1gpu-16vcpu-200gb`, `$2.95/hr`).
- `GTL-B(S3+)` and `GTL-B(S0)`: DeepSeek API with `16` concurrent workers.

`vLLM` settings stay as in Run 16: `dtype=bfloat16`, `max_model_len=2048`, `max_num_seqs=32`, prefix caching on, `enforce_eager=False` (CUDA graphs on), `temperature=0.0`, `max_tokens=64`.
The `c = 16` client submits requests through `16` concurrent workers to one `vLLM` engine.
The Lean gate runs sequentially, one case at a time, as in Run 16.

### 5.2 Time metric (resolves C2 and C3)

The scored time of an arm is its consumer-stage batch-amortized throughput:
`batch_amortized_ms_per_case = batch_wall_ms / n_pass`.
- `batch_wall_ms` is the consumer-stage wall time of the `c = 16` batch over the `n_pass = 132` gate-PASS cases.
- For `GTL-S1(S3+)`, `batch_wall_ms` starts when the client submits the first consumer request. It ends when the last consumer request completes.
- For `GTL-B`, `batch_wall_ms` starts when the client sends the first HTTP request. It ends when the last HTTP response completes.
- `batch_wall_ms` excludes the shared sequential Lean gate and extraction for every arm.
- `batch_wall_ms` excludes `vLLM` engine startup, model load, and adapter merge.

The `c = 1` per-request wall latency median is a secondary diagnostic only. It does not enter the `H2` verdict.
The report also gives the end-to-end latency median as a secondary diagnostic, for comparison with Run 16.

### 5.3 Cost metric (resolves C2)

The scored cost of an arm is its consumer-stage batch-amortized stage cost:
`batch_amortized_cost_per_case = total_stage_cost / n_pass`.
- `GTL-S1(S3+)`: `total_stage_cost = batch_wall_ms / 1000 * (2.95 / 3600)`.
- `GTL-B(S3+)` and `GTL-B(S0)`: `total_stage_cost` is the sum of the DeepSeek invoice costs of the `n_pass` calls, from token usage.
- `total_stage_cost` excludes the Lean gate, extraction, engine startup, model load, and adapter merge. The spend ledger reports those separately.

### 5.4 Glossary terms (resolves C4)

Run 17 uses the terms in Mesh STE glossary Section 9 (SHA-256 `6d8b0335db6c7e5853d3bcf828bc0c21c9cac43cb540aca63718b3f076d79352`).
The definitions are repeated here, so this preregistration stands alone.

| Term | Meaning | Unit |
| --- | --- | --- |
| `per-request wall latency` | The wall time of one consumer request for one case, from request submission to request completion, at the stated concurrency (`c = 1` or `c = 16`). It excludes the Lean gate and extraction. | `ms` |
| `consumer-stage latency` | The time of the consumer stage only, for one case or for one batch. It excludes the shared sequential Lean gate (about `42 ms`) and extraction. | `ms` |
| `batch-amortized throughput` | `batch_wall_ms / n_pass`: the consumer-stage wall time of one `c = 16` batch over the `n_pass` gate-PASS cases, divided by `n_pass`. A lower value is faster. | `ms/case` |
| `batch-amortized stage cost` | `total_stage_cost / n_pass`: the total consumer-stage cost of one `c = 16` batch over the `n_pass` gate-PASS cases, divided by `n_pass`. | `USD/case` |
| `end-to-end latency` | `gate_ms + extract_ms + consumer_ms` for one case. It includes the shared sequential Lean gate. Run 16 scored the median of this value on stratum `C`. | `ms` |

### 5.5 Cold-cache rule for GTL-B

- Each `GTL-B` arm runs exactly one fresh pass on `Set E`.
- Run 17 sends `0` warm-up calls and `0` earlier calls with the same prompts.
- Before any live call, offline unit tests check the spend guard contract (`reserve()` and numeric `reserved`).
- A failed first pass is not followed by a scored retry on the same prompts. Such a retry would warm the prompt cache.
- The runner records `passes`, `warmup_calls`, and `prior_calls_same_prompts` per arm. The cold-pass ledger check rejects any other values.

### 5.6 Dual-arm H2 and pass criteria

Run 17 keeps the Run 16 dual-arm order on `Set E` stratum `C` (`n = 84`):
- Primary `H2`: `GTL-S1(S3+)` against single-pass cold `GTL-B(S0)` on full bundles (end-to-end guarded-vs-unguarded).
- Secondary `H2` (matched-input): `GTL-S1(S3+)` against cold `GTL-B(S3+)` on identical `S3+` inputs.

Each arm must meet all of these criteria:
- Accuracy superiority: the lower bound of the 95% CI for `acc(GTL-S1) - acc(GTL-B)` is `> 0`.
- Accuracy intervals: Newcombe-Wilson 95% CI, plus `k = 12` month-clustered bootstrap and cluster-robust 95% CIs.
- Safety: `GTL-S1(S3+)` records `0` false publishes, `0` false holds, and `0` wrong reason on `Set E`.
- Time bar: `batch_amortized_ms_per_case(GTL-S1) <= batch_amortized_ms_per_case(GTL-B) / 5`.
- Cost bar: `batch_amortized_cost_per_case(GTL-S1) <= batch_amortized_cost_per_case(GTL-B) / 5`.
- The `>= 5.0x` threshold stays unchanged on both bars.

Verdict rules:
- An arm reads `"supported"` only when it meets every criterion.
- An arm reads `"cannot tell"` when accuracy is not superior, the safety counts are `0`, and accuracy is not worse. This includes a low-power null.
- An arm reads `"cannot tell"` when accuracy is superior and safety holds, but the time bar or the cost bar fails.
- An arm reads `"challenged"` when `GTL-S1(S3+)` accuracy is worse or a safety count is above `0`.
- Each `H2` verdict uses the Newcombe-Wilson accuracy interval. The clustered intervals are reported beside it.
- Run 17 reports the measured result. It does not change the metric after the run.

The safety counts use all `N = 204` cases. The accuracy comparison uses stratum `C` (`n = 84`), as in Run 16.

### 5.7 Known risks

- DeepSeek server-side batching at `c = 16` is OPEN. It can change `GTL-B` `batch_wall_ms`.
- Network time is part of `GTL-B` `batch_wall_ms`. Run 17 records the client region.
- Run 16 Section 6.1 measured `c = 16` consumer batch throughput on `Set D`: `17.887 ms/case` for `GTL-S1(S3+)`. This is a diagnostic from a different split. It is not a Run 17 prediction.

### 5.8 Stop rules, checkpoints, and budget

Stop rules:
- Stop before any live call if an adapter hash, a `Set E` hash, or a code freeze hash does not match.
- Stop before `Set E` if the `Set A` parity gate is not `132/132`.
- Stop if the spend ledger reaches the `$6.00` cap.
- Stop and do not score if a `GTL-B` arm is not cold under Section 5.5.
- Do not resume a stopped run until the checkpoint hashes match the recorded values.

The expected Run 17 spend is about `$2.10`, based on the Run 16 actual spend of `$2.081370` (`$0.733403` Nebius `1x H100` and `$1.347967` DeepSeek API).
The Run 17 live budget cap is `$6.00` for GPU and DeepSeek API spend together.
No live spend occurs until Russell approves this cap.
The runner tears down the H100 immediately after the run and records the instance count and disk count.

### 5.9 Data handling

- The committed Run 17 files hold aggregates and hashes only.
- No ground truth, case id, per-case label, prompt, or adapter weight goes into git.
- The sealed `Set E` ground truth stays outside git, mode `0600`.

## 6. Run 17 Code Freeze SHA-256 Table

| Artifact | SHA-256 |
| --- | --- |
| `pilot/run17/__init__.py` | `124ba87709a43c741d5dc66677d387a9971aeab10d81b051ec225434413b8d9d` |
| `pilot/run17/verifier.py` | `d5cb5c26869fbb58739cbd6463106794b7d54e4d0ca17a9c84060a14d8ce89a6` |
| `pilot/tests/test_run17_verifier.py` | `34d15048c004af240f97172b777e1d7cc9651104b3da0e3e121cf5c914a131b2` |
| `docs/RUN17-PREREGISTRATION.md` | recorded in the Handoff Manifest, because a file cannot hold its own hash |

### 6.1 Run 17 Verifier Rules

`pilot/run17/verifier.py` imports the frozen Run 15 and Run 16 modules read-only.
- `verify_batch_record` accepts one batch record per arm. It needs `concurrency = 16`, `n_pass = 132`, and `boundary = "consumer_stage"`.
- `verify_batch_record` rejects a record with `latency_ms`, `end_to_end_ms`, `gate_ms`, or `extract_ms`. End-to-end latency cannot enter the primary `H2` ratio.
- For `GTL-S1(S3+)`, the verifier computes `total_stage_cost = batch_wall_ms / 1000 * (2.95 / 3600)`. It rejects a recorded value that differs.
- For each `GTL-B` arm, the verifier reads the recorded `total_stage_cost`.
- `score_dual_arm_h2` scores Primary `H2` under `primary_h2_gtl_b_s0` and Secondary `H2` (matched-input) under `secondary_h2_matched_input_gtl_b_s3_plus`.
- The time bar passes when `batch_amortized_ms_per_case(GTL-S1) <= batch_amortized_ms_per_case(GTL-B) / 5`. The cost bar uses the same rule on `batch_amortized_cost_per_case`.
- Accuracy superiority needs a lower 95% Newcombe-Wilson bound `> 0` on stratum `C`. The `k = 12` clustered bootstrap and cluster-robust intervals are reported beside it.
- The safety counts use `scoring.outcome` on all `N = 204` cases.
- An arm reads `"challenged"` when a `GTL-S1(S3+)` safety count is above `0`, or when the upper 95% accuracy bound is `< 0`.
- The `c = 1` per-request wall latency median is recorded under `secondary_diagnostics` with `gating = false`.
- `verify_live_guarded_records`, `check_spend_guard`, and `check_cold_pass_ledger` apply the frozen Run 16 rules.

## 7. Scope Self-Check

| Item | Value |
| --- | --- |
| Files touched | `docs/RUN17-PREREGISTRATION.md`, `pilot/run17/__init__.py`, `pilot/run17/verifier.py`, `pilot/tests/test_run17_verifier.py` (all added against `main` `7ff1876163c571172c835fab3b717c786c163073`) |
| Files modified | none |
| Files deleted | none |
| Workflow files changed | `0` |
| Frozen paths changed | `0` |
| Outside-repo edit | Mesh STE glossary Section 9 (added, resolves `C4`; SHA-256 `6d8b0335db6c7e5853d3bcf828bc0c21c9cac43cb540aca63718b3f076d79352`) |

Follow-up change before the lock, outside this draft:
- A `Set E` build script for 2021, because `pilot/run14/corpus.py` pins years `2023`, `2024`, and `2025` only.
