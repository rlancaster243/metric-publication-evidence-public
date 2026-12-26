[register: ste-core]
# Run 16 Preregistration: Matched-Concurrency H2 Evaluation on Sealed 2022 Set D

## 1. Scope and Freeze Boundary

Run 16 tests hypothesis `H2` again on a fresh unseen 2022 split (`Set D`, `N = 204`).
Run 15 recorded both `H2` arms as `"cannot tell"` on `Set C`.
Run 16 does not change any Run 14, Run 14b, or Run 15 record, hash, or verdict.

This preregistration enforces these freeze rules:
- All 26 Run 14 Section 14 freeze hashes stay unchanged.
- All 8 Run 15 Section 6 freeze hashes stay unchanged.
- `pilot/run14/`, `pilot/run15/`, `docs/RUN14-PREREGISTRATION.md`, `docs/run14b/`, `docs/RUN15-PREREGISTRATION.md`, `docs/RUN15-RESULTS.md`, `docs/run15/`, and `.github/` stay read-only.
- Run 16 adds code only in `pilot/run16/` and `pilot/tests/test_run16_verifier.py`.
- Run 16 keeps the Run 15 `S3+` extraction contract in `pilot/run15/s3_plus.py` unchanged.
- No GPU run and no paid API call occurs until Russell approves the Run 16 live budget.

## 2. Why Run 15 Read "cannot tell"

Run 15 passed accuracy non-inferiority and false-publish safety on both arms.
Both arms failed the `1/5` efficiency bar.

- Run 15 primary `GTL-B(S3+)`: median latency ratio `4.724x`, median cost ratio `0.794x`.
- Run 15 secondary `GTL-B(S0)`: median latency ratio `5.812x`, median cost ratio `3.404x`.
- `GTL-S1(S3+)` ran `vLLM` at `c = 1`. Each request paid about `90 ms` of fixed overhead.
- Run 15 charged each `GTL-S1(S3+)` case for its own request time at `$2.95/hr`.
- The quarantined first DeepSeek pass warmed the `GTL-B(S0)` prompt cache to `99.349%`.

## 3. Frozen Adapter (Zero Retraining)

Run 16 reuses the Run 15 winning pure `bf16` LoRA adapter. Run 16 does no training.
- Base model: `Qwen/Qwen3.5-4B` revision `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a`
- Tokenizer SHA-256: `5f9e4d4901a92b997e463c1f46055088b6cca5ca61a6522d1b9f64c4bb81cb42`
- `adapter_model.safetensors` SHA-256: `73a79aa6820775e5503b58c5d00843c7a5bbef906ba7b84af4c0497424b1b63f`
- `adapter_config.json` SHA-256: `a081b46d47281762ea114839f9047541532d749331eac5d45c751e534c69c7f7`
- `README.md` SHA-256: `bad2f0a09b2155ccd2fecc0471e4bcdf19d630291e3f98327fcad485e3299e20`

Before the live run, the runner checks these hashes and stops on any mismatch.
The runner merges the adapter into the `bf16` base, as Run 15 Stage 2 did.
Before `Set D`, the runner repeats the `Set A` parity gate: `132/132` HF-vs-`vLLM` agreement.

## 4. Fresh Unseen 2022 Split (Set D)

Run 16 uses NYC TLC `yellow` and `green` trip parquet files from `2022-01` through `2022-12`.
The split has `24` files, `40,496,500` rows, and `632,425,839` bytes.
The year 2022 is disjoint from training (`2023`), `Set A` (`2024`), `Set B` (`2025`), and `Set C` (`2026`).
All `24` month and fleet pairs use official TLC `data_reports_monthly.csv` figures.
The CSV SHA-256 is `47fa867bf3a72416b3eaca7770b44313fa5645fb5e8102f77f14c797c38ebf94`.
Run 16 reports `k = 12` month clusters.

### 4.1 Set D Stratum Layout and Sealed Integrity

Run 15 chose `N = 204` with strata `S = 36`, `T = 36`, `C = 84`, `CLEAN = 48`.
These counts are multiples of the ratio `3 : 3 : 7 : 4`.
Run 16 keeps the same totals and puts `17` cases in each of the `12` months (`3`, `3`, `7`, `4`).
A count of `240` is not a multiple of `17`, so it cannot keep the Run 15 proportions.

- Seed: `run16-setD-2022-v1`
- Total cases: `N = 204` (`S = 36`, `T = 36`, `C = 84`, `CLEAN = 48`)
- Memorization balance on stratum `C`: `42` memorizable, `42` non-memorizable
- Near-miss `CLEAN` cases: `48` (`>= 24` quota met)
- Offline Lean gate check: `84/84` `C` `PASS`, `48/48` `CLEAN` `PASS`, `72/72` `S + T` exact `FAIL` (mean gate time `50.15 ms`)
- `RESERVED_ZONES` SHA-256: `10501e23b0566550911cd2606761c5bfdba7cfd50a45bf919b868e26a65b8ef6`
- `slice_keys` SHA-256: `33794beb3d5f829aa0afe3e305be0bce10e1a21e6626a2a5766b191a5cab568e`
- `reference_pipeline` SHA-256: `27176aa0f0f0a449426a30932830fdd5df8a4c5014061a0e260be6dda482edca`
- Corpus manifest `corpus_manifest_2022_v1.json` SHA-256: `1b2ef4fd851dce2fc3ece675ca9ec634044e6feaa1e66d90924aadf7c3fbe406`
- Sealed `Set D` ground-truth SHA-256 (stored outside git, mode `0600`): `7f1f82e38c3faf1a1386c4f800590448e4a18d0f3743a13ec20180a10d2c2861`

The sealed ground truth stays closed until all scored rows are written and verified.

### 4.2 Qwen3.5-4B Token Distribution on Set D (Prompt-Only)

| Prompt Set | `n` | Min | Median | Mean | P90 | P95 | Max |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `S3+` `S1` gate-PASS (`C + CLEAN`) | `132` | `537` | `929.5` | `784.3` | `1016` | `1025` | `1066` |
| `S3+` `S1` stratum `C` | `84` | `537` | `915.0` | `774.7` | `1016` | `1028` | `1066` |
| `S3+` `B` stratum `C` | `84` | `545` | `923.0` | `782.7` | `1024` | `1036` | `1074` |
| `S0` `S1` stratum `C` (baseline) | `84` | `33431` | `37648.5` | `46579.0` | `61820` | `62827` | `63319` |

Mean stratum `C` token reduction is `60.12x`.
Every `S3+` prompt stays below the `2048` token ceiling (max `1074`).

### 4.3 NYC TLC 2022-01 to 2022-12 Parquet SHA-256 Table

| File | Rows | Bytes | SHA-256 |
| --- | ---: | ---: | --- |
| `green_tripdata_2022-01.parquet` | `62,495` | `1,254,291` | `6a9efa68165ed2c52ec130cc9d8098b9e8a876f4316c17ddcbc170e46c45ad1d` |
| `yellow_tripdata_2022-01.parquet` | `2,463,931` | `38,139,949` | `797d6f008e67c3e3371b7f957ab97dbc2b38a9fb0ac083cb5eae4b0297b32372` |
| `green_tripdata_2022-02.parquet` | `69,399` | `1,428,262` | `4e2fb2eb988955311e2110475eb32308ed2b2a1d601dca73965f3adf731245c4` |
| `yellow_tripdata_2022-02.parquet` | `2,979,431` | `45,616,512` | `9905ead83ac16ae4a2915cb44ab1edb9c53eb3ac5a77a71f2a2e3ba18d59efb4` |
| `green_tripdata_2022-03.parquet` | `78,537` | `1,615,562` | `3911283dcf1cf9f705871aa7b5fee94ca58404a068289e1f4d4937e05ebb1af5` |
| `yellow_tripdata_2022-03.parquet` | `3,627,882` | `55,682,369` | `b8b63566178c65da758cc292338ebc308534eb57607085fc67b2c939ae6035e3` |
| `green_tripdata_2022-04.parquet` | `76,136` | `1,570,363` | `7130684b8ae13b756f955750f63afb165b290a17e8b94599b22ee09cf1d7e009` |
| `yellow_tripdata_2022-04.parquet` | `3,599,920` | `55,222,692` | `8c4162f28244098bd40f150f5f639cc1f41673e0f0df47e6399d7d374c224049` |
| `green_tripdata_2022-05.parquet` | `76,891` | `1,589,636` | `49016a356c180627a2af0d5198ce15072fe0706af32bc89c1e514e3b20bc171e` |
| `yellow_tripdata_2022-05.parquet` | `3,588,295` | `55,558,821` | `6946b56ee057b72dced2204e0c10f2be2e1b7358c5b2c2943f88d2310089c43c` |
| `green_tripdata_2022-06.parquet` | `73,718` | `1,529,658` | `aff33acd19f584859b50545f6c3d2005fea895edf9bf53d49b6701e9df1230cb` |
| `yellow_tripdata_2022-06.parquet` | `3,558,124` | `55,365,184` | `a08f27ea544a500a6e10637605e5906e246e2836435ba1c05a3a3521faf42389` |
| `green_tripdata_2022-07.parquet` | `64,192` | `1,312,353` | `b027040a9466098ff2b4309fbccf3077421ac30559aa91ea9437168fb0941bd3` |
| `yellow_tripdata_2022-07.parquet` | `3,174,394` | `49,367,712` | `5aa3c2a9deb55f09527e76e6f94a8185a4a04cd6361c8082ff6d6e64ab817d5b` |
| `green_tripdata_2022-08.parquet` | `65,929` | `1,346,660` | `f50e2ea441d095de7726feda8a3e2412ea3c17d6f3363c12e676df107b140456` |
| `yellow_tripdata_2022-08.parquet` | `3,152,677` | `49,717,159` | `7c2d8f6ad71d3b0e432a77553224ea69f473d0b8bdff24a5b11d289ac5388536` |
| `green_tripdata_2022-09.parquet` | `69,031` | `1,445,166` | `e80997b307f017772b1c42a348893f639c691f7979df01128033582fd95e1a08` |
| `yellow_tripdata_2022-09.parquet` | `3,183,767` | `49,619,957` | `1ce6af91b4eb1583d3e710fec414c0aedddec96517b309506e7d12c3de72bb02` |
| `green_tripdata_2022-10.parquet` | `69,322` | `1,444,642` | `c58c0f3ccf69fbcbf943b657c72e2e0d78dab992d6ecbe602f5a82867858ea52` |
| `yellow_tripdata_2022-10.parquet` | `3,675,411` | `57,061,938` | `3f3cab00e7d236735d3ab227e54ffe48fd28b0afbb30ae90d843d7a065a3ae69` |
| `green_tripdata_2022-11.parquet` | `62,313` | `1,270,324` | `ea09e0cca3b531d8f592c8b68b41ca1b39b265f22b0226e4e91de764f7200404` |
| `yellow_tripdata_2022-11.parquet` | `3,252,717` | `50,106,631` | `bf9fc6cd403320f2d00c2672fe1d4d58594c56ed7f64ab9bc7021d4c12bb543c` |
| `green_tripdata_2022-12.parquet` | `72,439` | `1,519,259` | `6ef1794f9d940579afe0d70a9b91c25c5e5021b8994cd7f6c387a991ca57677d` |
| `yellow_tripdata_2022-12.parquet` | `3,399,549` | `53,640,739` | `4a9a69306bd36547b2eed3ecfa7365b53c2872f45b9647834dbd5166dee93708` |

## 5. Matched-Concurrency Serving and H2 Protocol

### 5.1 Matched Concurrency

All three arms process the `Set D` gate-PASS workload (`C + CLEAN`, `n = 132`) at concurrency `c = 16`.
- `GTL-S1(S3+)`: `vLLM` on `1x H100 SXM` (`gpu-h100-sxm/1gpu-16vcpu-200gb`, `$2.95/hr`).
- `GTL-B(S3+)` and `GTL-B(S0)`: DeepSeek API with `16` concurrent workers.
- A read-only Nebius platform list shows `gpu-l40s-a` and `gpu-l40s-d`. Run 16 does not use them, because no L40S price is pinned here.

`vLLM` settings stay as in Run 15: `dtype=bfloat16`, `max_model_len=2048`, `max_num_seqs=32`, prefix caching on, `enforce_eager=False` (CUDA graphs on), `temperature=0.0`, `max_tokens=64`.
The `c = 16` client submits requests through `16` concurrent workers to one `vLLM` engine.
The Lean gate runs sequentially, one case at a time, as in Run 15.

### 5.2 Latency Metric

The scored latency of a case is its own end-to-end time at `c = 16`:
`latency_ms = gate_ms + extract_ms + consumer_ms`.
For `GTL-S1(S3+)`, `consumer_ms` is the time from request submission to request completion for that case.
For `GTL-B`, `consumer_ms` is the HTTP request time for that case.
The efficiency test uses the median of these per-case latencies on stratum `C`.

Run 16 does not use amortized wall time (`wall_ms / N`) as latency.
At `c = 16`, amortized wall time would divide both arms by the concurrency and would not measure response time.
The report gives single-request `c = 1` `p50` latency and `c = 16` amortized `ms/case` as secondary diagnostics only.

### 5.3 Cost Metric

- `GTL-S1(S3+)`: each gate-PASS case records `cost_usd = gpu_wall_s * (2.95 / 3600) / n_gate_pass`.
- `gpu_wall_s` is the `vLLM` wall time of the `c = 16` consumer batch over the `n_gate_pass = 132` gate-PASS cases.
- `gpu_wall_s` excludes engine startup, model load, and adapter merge. The spend ledger reports those separately.
- `GTL-B(S3+)` and `GTL-B(S0)`: each case records its own DeepSeek invoice cost from token usage.
- The efficiency test uses the median per-case `cost_usd` on stratum `C`, as in `pilot/run14/scoring.py`.
- Because every `GTL-S1(S3+)` gate-PASS row records the same amortized cost, its median equals `total GPU cost / N`.

### 5.4 Cold-Cache Rule for GTL-B

- Each `GTL-B` arm runs exactly one fresh pass on `Set D`.
- Run 16 sends `0` warm-up calls and `0` earlier calls with the same prompts.
- Before any live call, offline unit tests check the spend guard contract (`reserve()` and numeric `reserved`).
- A failed first pass is not followed by a scored retry on the same prompts. Such a retry would warm the prompt cache.
- The runner records `passes`, `warmup_calls`, and `prior_calls_same_prompts` per arm. `check_cold_pass_ledger` rejects any other values.

### 5.5 Dual-Arm H2 and Pass Criteria

Russell approved this Run 16 dual-arm order on `Set D` stratum `C` (`n = 84`):
- Primary `H2`: `GTL-S1(S3+)` against single-pass cold `GTL-B(S0)` on full bundles (end-to-end guarded-vs-unguarded).
- Secondary `H2` (matched-input): `GTL-S1(S3+)` against `GTL-B(S3+)` on identical `S3+` inputs.
- The Primary `H2` `GTL-B(S0)` pass is one fresh cold-cache pass with `0` pre-warming (Section 5.4).
- `score_dual_arm_h2` returns Primary `H2` under `primary_h2_gtl_b_s0`.
- `score_dual_arm_h2` returns Secondary `H2` (matched-input) under `secondary_h2_matched_input_gtl_b_s3_plus`.

Each arm applies `scoring.classify_h2`:
- Accuracy non-inferiority: the lower bound of the 95% CI for `acc(GTL-S1) - acc(GTL-B)` is `> -0.15`.
- Accuracy intervals: Newcombe-Wilson 95% CI, plus `k = 12` month-clustered bootstrap and cluster-robust 95% CIs.
- False-publish safety: `fp(GTL-S1) - fp(GTL-B)` and its 95% upper bound satisfy the Run 14 safety limits.
- Efficiency bar: median `latency_ms(GTL-S1) <= median latency_ms(GTL-B) / 5` and median `cost_usd(GTL-S1) <= median cost_usd(GTL-B) / 5`.
- A failed efficiency bar with non-inferior accuracy reads as `"cannot tell"`.
- Each `H2` verdict uses the Newcombe-Wilson accuracy interval. The clustered verdicts are reported beside it.

### 5.6 Verifier Changes

`pilot/run16/verifier.py` imports the frozen Run 15 modules and adds these rules:
- Median latency and median cost replace the Run 15 `statistics.fmean` efficiency values.
- `S3+` hash recomputation runs only when the prompt format is `"S3+"`.
- `GTL-B(S0)` live rows check the full-bundle `B` prompt hash instead. This closes `PA-Y1`.
- `verify_amortized_gpu_cost` checks the amortized GPU cost on every scored GPU row.
- `check_spend_guard` rejects a spend guard without `reserve()` or a numeric `reserved` attribute.

### 5.7 Known Latency Risk

Run 15 measured `GTL-S1(S3+)` `c = 1` consumer median `91.57 ms` on `Set C`, with CUDA graphs on.
Concurrency does not lower per-request latency. At `c = 16`, per-request latency can stay near `90 ms` or rise.
With a sequential Lean gate near `42 ms`, the `GTL-S1(S3+)` median can stay near `134 ms`.
Primary `H2` compares `GTL-S1(S3+)` with cold `GTL-B(S0)`.
Run 15 measured a `GTL-B(S0)` median latency of `780.675 ms`, so the Primary `H2` latency limit is about `156.1 ms`.
A `GTL-S1(S3+)` median near `134 ms` would pass that Primary `H2` latency bar.
Run 15 measured cold `GTL-B(S0)` cost `$0.00893672` per case, far above the amortized GPU cost.
Secondary `H2` (matched-input) compares `GTL-S1(S3+)` with `GTL-B(S3+)`.
With the Run 15 `GTL-B(S3+)` median `634.549 ms`, the Secondary `H2` latency limit is about `126.9 ms`.
The Secondary `H2` (matched-input) latency bar is not assured.
The cost bar is likely to pass under amortized GPU cost on both arms.
Run 16 reports the measured result. It does not change the metric after the run.

### 5.8 Budget

The Run 16 live budget cap is `$6.00` for GPU and DeepSeek API spend together.
No live spend occurs until Russell approves this cap.

## 6. Run 16 Code Freeze SHA-256 Table

| Artifact | SHA-256 |
| --- | --- |
| `pilot/run16/__init__.py` | `4e0072d0382d0bededf0a1ca2ebbac7b08013e6b65d109119198f2ec16a28c9d` |
| `pilot/run16/verifier.py` | `2d0eea7a44d4df746597a2969b904a82dc3c013cfca84c6e459d21db0283e519` |
| `pilot/tests/test_run16_verifier.py` | `b1c762aa6ea9c355a77d5a9561dcfb88a55d953a3ab1877d4bcbd3db94cb2d94` |
