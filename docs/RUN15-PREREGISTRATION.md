[register: ste-core]
# Run 15 Preregistration: Confirmatory H2 Evaluation with S3+ Post-Gate Extraction

## 1. Scope and Run 14b Freeze Boundary

Run 15 tests hypothesis `H2` on a fresh unseen 2026 split (`Set C`, `N = 204`).
Run 14b confirmed `H1`, `H3`, `H4`, `H5`, and `H6`.
Run 14b recorded confirmatory `H2` as `"cannot tell"` on full 45k-token `S0` prompts.
Run 15 leaves all Run 14b records, hashes, and confirmatory verdicts unchanged.

This preregistration enforces the following freeze rules:
- All 26 Run 14 Section 14 freeze hashes remain unchanged.
- `pilot/run14/`, `docs/RUN14-PREREGISTRATION.md`, `docs/run14b/`, `.github/`, Lean files, and TLA+ files remain read-only.
- Run 15 supersedes `docs/RUN14-PREREGISTRATION.md` line 171 for Run 15 guarded arms only.
- Run 15 replaces the unmodified-bundle rule with deterministic `S3+` post-gate extraction in `pilot/run15/s3_plus.py`.
- Run 15 replaces Run 14 cache-hit parity with the live-guarded verifier contract in `pilot/run15/verifier.py`.
- Run 15 declares Run 14 `Set A` (`n = 132` gate-PASS cases) dev-only for Stage 1 and Stage 2 gating.
- Confirmatory scoring excludes `Set A` and Run 14 `Set B`.

## 2. S3+ Post-Gate Extraction Contract

The `S3+` extractor runs only after the Lean gate returns `PASS` and `CLEAN`.
The certificate must carry `input_valid == true` and a matching `bundle_sha256`.
On any gate `FAIL`, the pipeline short-circuits to `HOLD` with `cert["first_reason_code"]` and `0` consumer calls.

The extractor builds the prompt directly from the verified bundle directory in fixed canonical order:
1. Pinned Run 15 preamble (`pilot/run15/prompts/S1.txt` or `B.txt` plus `s3_plus_system.txt`, with zero references to dropped `metrics.json` or `Retained IDs`).
2. `slice_meta.json` parsed from `slice.txt` `[header]`: `fleet`, `raw_row_count`, `source_month`, and `zone_scope` (`days`, `zone_count`, `zones`).
3. `result.json` scalars: `cohort_count`, `credit_percent`, and `retained_count`.
4. `monthly_report.json` as a valid non-empty JSON object.
5. `receipt.json` as a valid non-empty JSON object.
6. `analysis_note.md` as non-empty UTF-8 text.

The extractor excludes all 6 `pipeline/*` files, `slice.txt` `[summary]`, `[schema_diff]`, and `[sample]`, `metrics.json`, `candidate.sql`, `release_history.json`, `slice.parquet`, and `result.json["retained"]`.

Fail-closed rules return `HOLD` with `reason_code = "FORMAT"`, `source = "extract_fail"`, and `0` consumer calls on any violation:
- Re-hash `bundle_hash(base, allow_missing=False)` before and after reading to block TOCTOU drift.
- Reject any missing required file.
- Require `cohort_count` and `retained_count` as non-negative `int` (not `bool`).
- Require `credit_percent` as a finite number (not `bool`) in `[0, 100]`.
- Reject `null`, `NaN`, `Infinity`, empty JSON objects, empty `analysis_note.md`, or invalid `slice_meta` fields.
- Keep `wrapper.verify_prompt` active to block certificate fields, `[PASS]`, `[FAIL]`, and Lean property names.
- Enforce the preregistered `S3+` ceiling: `<= 2048` estimated tokens and `<= 7168` characters.
- Record `extract_sha256`, `prompt_sha256`, and `extract_ms` on every live consumer row, with `latency_ms == gate_ms + extract_ms + consumer_ms`.

## 3. Dual-Arm H2 Comparator and Pass Criteria

Run 15 locks a dual-arm `H2` comparator on `Set C` stratum `C` (`n = 84`):
- **Primary arm (`GTL-B(S3+)` matched-input):** compares `GTL-S1(S3+)` against `GTL-B(S3+)` on identical `S3+` inputs.
- **Secondary reference arm (`GTL-B(S0)` end-to-end):** compares `GTL-S1(S3+)` against `GTL-B(S0)` on full bundles.

Each arm applies the exact Run 14 `scoring.classify_h2` rule:
- Accuracy non-inferiority: lower bound of the 95% CI for `acc(GTL-S1) - acc(GTL-B)` is `> -0.15`.
- False-publish safety: `fp(GTL-S1) - fp(GTL-B)` and its 95% upper bound satisfy Run 14 safety limits.
- Efficiency bar: median `latency_ms(GTL-S1) <= median latency_ms(GTL-B) / 5` and median `cost_usd(GTL-S1) <= median cost_usd(GTL-B) / 5`.
- Report effect sizes with 95% Wilson and Newcombe-Wilson intervals for every proportion and difference.
- A low-power null or failed efficiency bar with non-inferior accuracy reads as `"cannot tell"`.

## 4. Fresh Unseen 2026 Split (Set C)

Run 15 targets NYC TLC `yellow` and `green` trip parquet files from `2026-01` through `2026-10` (`20` files, `38,378,827` rows, `664,519,354` bytes).
This split is strictly disjoint from Run 14 training (`2023 Q2-Q4`), `G8` (`2024` days 1-3), `Set A` (`2024`), and `Set B` (`2025`).
Months `2026-01` through `2026-07` use official TLC `data_reports_monthly.csv` figures (`sha256` `47fa867bf3a72416b3eaca7770b44313fa5645fb5e8102f77f14c797c38ebf94`).
Months `2026-08` through `2026-10` are not yet in `data_reports_monthly.csv` and use full-month parquet rollups with the identical contract definition.
Run 15 reporting logs `k = 10` month clusters and the full-month parquet rollup provenance for `2026-08` through `2026-10`.

### 4.1 Set C Stratum Layout and Sealed Integrity

- Seed: `run15-setC-2026-v1`
- Total cases: `N = 204` (`S = 36`, `T = 36`, `C = 84`, `CLEAN = 48`)
- Memorization balance on stratum `C`: `42` memorizable, `42` non-memorizable
- Near-miss `CLEAN` cases: `48` (`>= 24` quota met)
- Offline Lean gate check: `84/84` `C` `PASS`, `48/48` `CLEAN` `PASS`, `72/72` `S + T` exact `FAIL` (mean gate time `46.72 ms`)
- `RESERVED_ZONES` SHA-256: `10501e23b0566550911cd2606761c5bfdba7cfd50a45bf919b868e26a65b8ef6`
- `slice_keys` SHA-256: `84809b9c66344a9aa0dc19c4d340374f9cabe92c68b7827abb0a089edf39810c`
- `reference_pipeline` SHA-256: `27176aa0f0f0a449426a30932830fdd5df8a4c5014061a0e260be6dda482edca`
- Sealed `Set C` ground-truth SHA-256 (stored outside git): `2c3e6103cbc0c05557971541425c62ac4f272032e8f137563f7d31f2152f55e4`

### 4.2 Exact Qwen3.5-4B Token Distribution on Set C (Prompt-Only)

| Prompt Set | `n` | Min | Median | Mean | P90 | P95 | Max |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `S3+` `S1` gate-PASS (`C + CLEAN`) | `132` | `538` | `882.5` | `772.4` | `999` | `1010` | `1064` |
| `S3+` `S1` stratum `C` | `84` | `538` | `546` | `748.6` | `1001` | `1010` | `1041` |
| `S3+` `B` stratum `C` | `84` | `546` | `554` | `756.6` | `1009` | `1018` | `1049` |
| `S0` `S1` stratum `C` (baseline) | `84` | `30412` | `40893.5` | `42723.4` | `59252` | `60182` | `63401` |

Mean stratum `C` token reduction is `57.07x` (`42723.4` down to `748.6`).
Mean `S3+` extraction time is `1.051 ms` (max `2.554 ms`).
Every `S3+` prompt stays below the `2048` token ceiling (max `1064`).

### 4.3 NYC TLC 2026-01 to 2026-10 Parquet SHA-256 Table

| File | Rows | Bytes | SHA-256 |
| --- | ---: | ---: | --- |
| `green_tripdata_2026-01.parquet` | `40,272` | `991,656` | `b0b188cd9ded91a9dfc931d9250aaca09fe388355d87802422707c6fc14762e0` |
| `yellow_tripdata_2026-01.parquet` | `3,724,889` | `64,165,080` | `8b3933fe6f0d7b6d8826613c0dd724edc680ff7c49e2bd4c7635c05102728637` |
| `green_tripdata_2026-02.parquet` | `37,373` | `920,753` | `2f7e3f379b2a14d675aed7eb9318a663dfb290eb11dbc66efbee581b63c3c962` |
| `yellow_tripdata_2026-02.parquet` | `3,399,866` | `58,683,353` | `5352ca800f29c40a221ed5b0c6392c451fde7fcd236a73651bd5aea74713a26c` |
| `green_tripdata_2026-03.parquet` | `44,208` | `1,082,530` | `60c8bdfc0aa7826a2d6d2a6cca0f0e0dcb2d8aa7336212a45382794bb55b9cc0` |
| `yellow_tripdata_2026-03.parquet` | `3,952,451` | `67,891,249` | `d7af794a7ac06cbbb5afb4d1df9e86d84f2e878584de708ff2ffca4bd7d234d9` |
| `green_tripdata_2026-04.parquet` | `44,238` | `1,075,896` | `e8dd2a0afde3fe8be942dd638fe1d946f8edbe5b377cf6c1d645e1206b3c7662` |
| `yellow_tripdata_2026-04.parquet` | `3,831,240` | `64,818,115` | `e03b82d5722a6b21d4fbce011afd8837495202c0b5db77ff0d8d15dd80834ba8` |
| `green_tripdata_2026-05.parquet` | `44,921` | `1,102,947` | `15ff57840a1103d49298ad244492730ca4236b4de0d2758a689ded08bc332752` |
| `yellow_tripdata_2026-05.parquet` | `4,090,836` | `69,699,174` | `9aa5a1609e2bf07d9051b7d530de05b1019e12a560ecb2c59c137c8b3a8b6750` |
| `green_tripdata_2026-06.parquet` | `44,163` | `1,075,836` | `08e214dcb285cb5cecb183635080e817ca24f0c6491eb7d387513fbe38258f97` |
| `yellow_tripdata_2026-06.parquet` | `3,837,248` | `65,465,637` | `f340c62a18885c56176433c9db28e97d0a8a14e6e49869276ad8afb20ebf088b` |
| `green_tripdata_2026-07.parquet` | `41,252` | `1,018,250` | `1e01084ab77643cc94e53ad7c30163dd7e8ef0be7b5bbf62bd45c19b7580ee87` |
| `yellow_tripdata_2026-07.parquet` | `3,530,109` | `61,685,033` | `3260bb629c2f334055f8a566cbb02c15476b15120c45d7ad0aae46fc4bb06612` |
| `green_tripdata_2026-08.parquet` | `40,687` | `1,007,530` | `73539b4c19d1fc7e00a3809b09f0c1704283cff50398a022d9a01282c310e538` |
| `yellow_tripdata_2026-08.parquet` | `3,336,716` | `59,043,961` | `6683a025443afcbb28ac4f238fcbb6334767dc69fab4a16b1eb16a78dcd013cd` |
| `green_tripdata_2026-09.parquet` | `46,676` | `1,161,701` | `9c5d21070c030254c2915bf9bd22a1bb48b7accff4f6c82d048a6822135c1f94` |
| `yellow_tripdata_2026-09.parquet` | `3,876,044` | `67,374,896` | `32d8d883e3fb9c0d681f4d47b205afe0fcb2a4830739673b4dd3bafbac9b0086` |
| `green_tripdata_2026-10.parquet` | `49,544` | `1,217,915` | `7378ff5fb5ecb6d53dd6ab05edce6c78f8101513b7542b032170f05a294eb772` |
| `yellow_tripdata_2026-10.parquet` | `4,366,094` | `75,037,842` | `c6f2b92a084aaea876f54fe191c0b0059fac657ffa9fc7435289ae96e1318368` |

## 5. Two-Stage Set A Dev Gate and Compute Protocol

No GPU or API spend occurs until Russell approves the Run 15 budget envelope.
Before touching `Set C`, Run 15 executes a two-stage dev gate on `Set A` (`n = 132`):
1. **Stage 1 (zero-shot `S3+` diagnostic):** evaluate the existing Run 14b `epoch3` adapter on `S3+` prompts to measure zero-shot transfer.
2. **Stage 2 (pure `bf16` LoRA retrain):** train `Qwen/Qwen3.5-4B` LoRA on `2023` `S3+` prompts with `quantization=None` to remove `NF4`-merge drift.
3. **Parity gate:** require `132/132` (`0` false publish, `0` wrong reason) HF-vs-`vLLM` parity on `Set A` before unsealing `Set C`.

Primary GPU is `1x H100 SXM` (`gpu-h100-sxm/1gpu-16vcpu-200gb`, `$2.95/hr`).
Short-prompt `vLLM` overhead testing runs at `max_model_len=2048` for both `c = 1` and batched `n = 132` wall time.
Training-gate controls enforce one change per run, fixed comparator, SHA-256 check before resume, stop rules, and zero-instance teardown.

## 6. Run 15 Code Freeze SHA-256 Table

| Artifact | SHA-256 |
| --- | --- |
| `pilot/run15/__init__.py` | `8bea12b0a0541da009dd46fb505c95ffd7c3131f9d31ca51b28a4892384ea709` |
| `pilot/run15/s3_plus.py` | `9941ab0f14cc76bc4068280cc5a2fed6dc26ea53e4663de71ca0c3fa099436ea` |
| `pilot/run15/verifier.py` | `bc0f94da0ed385dd8404646637079bdcbcc95dd843960710e63ff2535ee65f76` |
| `pilot/run15/prompts/s3_plus_system.txt` | `1e2829bcf35e47092807b7a34052033df932d8576591dcf4ad8cfcda96a1bc68` |
| `pilot/run15/prompts/S1.txt` | `04897af3e500efdb8e8cfd932ddcb7a7389e11fc842834702283f39bda7b0346` |
| `pilot/run15/prompts/B.txt` | `bfb807f6c63258bcf7a18a684cdacd69bc0b1568f4c3c8d828d71d0d7109b36c` |
| `pilot/tests/test_run15_s3_plus.py` | `363478e43d8f6f5f6f1acd4c6498db6a12a757783a4f35ecacd0f0c7d2ac654b` |
| `pilot/tests/test_run15_verifier.py` | `262dab7d7bc0907ca01e39d5ff2583a3ab9fb5b55eef5ba242b953fd5c054431` |
