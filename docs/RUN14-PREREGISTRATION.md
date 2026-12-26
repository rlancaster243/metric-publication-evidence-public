[register: ste-core]
# MPE Run 14 preregistration

**PREREGISTRATION FROZEN FOR REVIEW — no live spend until Russell approves.**

This record freezes design v3 for review on 2026-12-23.
Russell approved `real_table_etl_replay` on real NYC TLC rows alongside `organic_wild` anomalies.
That decision covers provenance only.

The Principal Architect approved the placement of Section 3.3 after Section 3.2 (PA-Y2).
The Professor approved the H2 tie-break in Section 7 (G1).
The offline previews do not open either sealed set.

The baseline is `115701b2d133a25cf109ece3b6fb6013cce24581`.
The source is `/workspace/mpe-run14-design/RUN14-DESIGN-DRAFT.md` (v3).
Power source: `/workspace/mpe-run14-design/power14.py`. Output: `power14.out.txt`.

## 0. Changes from v2

- v3 closes all 5 Professor orange blockers (`N1` to `N5`), all 6 Professor yellow items (`Y-N1` to `Y-N6`), and all 3 Principal Architect yellow items (`PA-Y1` to `PA-Y3`). Section 13 gives the checklist.
- The corpus probe is complete. All 24 trip parquets for 2024 and all 24 trip parquets for 2025 are valid on disk (Section 2.1).
- Each sealed set grows from 192 to 204 cases. The `C` stratum grows from 72 to 84 cases. Each month supplies 17 cases (Section 6).
- `G8` moves from 2023 Q1 to held-out 2024 dev slices that share no zone and no day with Set A (Section 7.2).
- 2025 Set B exists. So 14b stays confirmatory. Any direct 14a against 14b contrast runs on Set B only (Section 8.2).
- `S` and `T` labels no longer come from the gate output (Section 5.3).

## 1. Run 13 baseline (CONFIRMED from `/workspace/mpe-run13-live/out-115701b2/run13_agg.json`, sha256 `0f82faef…ea637b`)

- 329 decisions, 7 arms, 47 templates (29 clean, 9 numeric, 9 process), `replicates = 1`, spend `$1.57492`.
- Arm `B`: numeric `9/9` right-reason holds. Process `6/9` right-reason holds and `3/9` wrong-reason holds. Clean false holds `0/29`.
- Arm `B+` (Lean forced hold): numeric `9/9`, clean false holds `1/29`.
- Reviewer model: `deepseek-flash` (p50 latency `941 ms` per call). Ranker: `gemini-decision-1` (p50 `196 ms` per call).
- Run 13 `I` receipts are `lean_diff` + `guard_trace`, with the System 1 ranker on.

## 2. Real corpus: NYC TLC Trip Record Data

Source page: `nyc.gov/site/tlc/about/tlc-trip-record-data.page`. Trip files: `https://d37ci6vzurychx.cloudfront.net/trip-data/`.
Local probe: `/workspace/mpe-run14-design/corpus-probe/`. Manifest: `corpus-probe/corpus_manifest_v3.json` (sha256 `b1e03c3d…7d88`).
Attribution: "Source: NYC Taxi and Limousine Commission (TLC) Trip Record Data."

### 2.0 Terms of Use (N4, PA-G4). RESOLVED

- v2 saved `terms.html`, which holds only an HTTP 301 redirect page (315 bytes). v3 followed the redirect with `curl -sSL`.
- `https://www.nyc.gov/home/terms-of-use.page` redirects once to `https://www.nyc.gov/main/terms-of-use` and returns HTTP 200.
- Saved text: `nyc_terms_of_use.html` (sha256 `d03db577…8587`) and `nyc_terms_of_use.txt` (sha256 `9e196aba…04b2`). CONFIRMED.
- Terms text (OBSERVED): "All other design, information, text, graphics, images, pages, interfaces, links, software, and other items and materials contained in or displayed on NYC.gov, and the selection and arrangements thereof, are the property of the City of New York. All rights are reserved."
- The terms also say: "To request permission to use City intellectual property located on NYC.gov, please visit the List of NYC Agencies".
- TLC page text (OBSERVED, `tlc_trip_record_page_v3.txt`, sha256 `81dbcbde…04e7`): "The trip data was not created by the TLC, and TLC makes no representations as to the accuracy of these data."
- The NYC Open Data overview page returned HTTP 403 to the probe. v3 does not rely on it.
- Use limit: Run 14 uses the files for internal evaluation only. It publishes derived metrics and hashes, not the raw trip files. Public release of raw rows needs a Russell decision.

### 2.1 Pinned 2024 and 2025 trip parquets (CONFIRMED by `pyarrow` footer read, row count, and `sha256sum`)

HEAD checks on 2026-12-23 returned HTTP 200 for yellow and green, 2024-01 to 2024-12 and 2025-01 to 2025-12. Mesh downloaded each missing file with `curl --max-time 60`, with resume on timeout. Every file below opens with a valid parquet footer.

| File | sha256 | Bytes | Rows | State |
|---|---|---|---|---|
| `green_tripdata_2024-01.parquet` | `1512a953bed564ac68dcb622827424dfb4f68ad93c2a4572e50ef6ab0b09c1ad` | 1,362,284 | 56,551 | Valid |
| `green_tripdata_2024-02.parquet` | `cb7eb405ee7e795c9fd6b8ad1b291f46f4e0a1cd60a57067b0aaca2420e8bc5d` | 1,283,805 | 53,577 | Valid |
| `green_tripdata_2024-03.parquet` | `43dedd66dd556acfc38da679a174b6adc32e01dd6dccad14bdfdf1521a14abed` | 1,372,372 | 57,457 | Valid |
| `green_tripdata_2024-04.parquet` | `af174977258a02f8f44c37534abc9a8b4eaa5ec6d2f9c2bc49782327628b608c` | 1,346,502 | 56,471 | Valid |
| `green_tripdata_2024-05.parquet` | `aa8b1965ed36f0bda1b342930d5e6f5a89f8fe56d0c6c6d77d9c156b408aa0ea` | 1,453,912 | 61,003 | Valid |
| `green_tripdata_2024-06.parquet` | `47e7c37dd39069c474364aee3d76c9ddc887a3f714e9bb550b5866fe0b89b9cd` | 1,326,194 | 54,748 | Valid |
| `green_tripdata_2024-07.parquet` | `ce0d7591316050bea21da49e383eb733411e98ae17e114afcc7fbe4b36b116f2` | 1,250,973 | 51,837 | Valid |
| `green_tripdata_2024-08.parquet` | `733210fb27cbe8cf8b0ad9f5d6fff03dfafcc8ff7c2beb1c1b707825d72f0376` | 1,267,079 | 51,771 | Valid |
| `green_tripdata_2024-09.parquet` | `8f6aa8f3e8a2040fc161c7fbcb60e5418238b27e7e95998363572a4c977b69ce` | 1,326,186 | 54,440 | Valid |
| `green_tripdata_2024-10.parquet` | `6e737b7c4edac91f865aa210f7110d0118a9992b3a96720936e090277c24edaa` | 1,353,731 | 56,147 | Valid |
| `green_tripdata_2024-11.parquet` | `fde255b43d4158124921b7c085d9abf15de5c5a9128c2ce0fb4e2372bc1e0d4a` | 1,264,688 | 52,222 | Valid |
| `green_tripdata_2024-12.parquet` | `1d708f58d29b0795a54ca11a36db6df61262986d122985f0fb52a56acc064bac` | 1,312,306 | 53,994 | Valid |
| `green_tripdata_2025-01.parquet` | `84f3a121667157efcbf012c3566a6065df6f8e0312c678cb2f29cd72cc9c0f10` | 1,178,451 | 48,326 | Valid |
| `green_tripdata_2025-02.parquet` | `b3ffe16a96ba0c68c8a8f8b10f049294ae6eb8d21f2e13b3fdbd452fa2e3498e` | 1,117,474 | 46,621 | Valid |
| `green_tripdata_2025-03.parquet` | `d58e8d08e5e8a34c12f0d3f5ea049ae25c7c8215218a6af7bf6b8124ecde1c79` | 1,253,510 | 51,539 | Valid |
| `green_tripdata_2025-04.parquet` | `6cf7ca2a4dd8907437e2e4b4728f62b353712ff09b322223a61e01aecee02411` | 1,269,227 | 52,132 | Valid |
| `green_tripdata_2025-05.parquet` | `dcbf4afce26d1adc544a89ee1bdac88089b1bbaa300685144d31eee646da58bb` | 1,338,798 | 55,399 | Valid |
| `green_tripdata_2025-06.parquet` | `451bc9f29382cca5dc33db05ff399cb137735d19c7449bbaa8b3348b0824f8e3` | 1,212,934 | 49,390 | Valid |
| `green_tripdata_2025-07.parquet` | `bbd6f9e5955570521df5c6dd40c1a75b37cccd730fcaff4fb50bcd32d2d35f69` | 1,188,380 | 48,205 | Valid |
| `green_tripdata_2025-08.parquet` | `ebaab192c199b850b0244e10c90622e472c1d4f2851168f950c9f75fe8db18d1` | 1,149,707 | 46,306 | Valid |
| `green_tripdata_2025-09.parquet` | `932ea2cb6a56f83c4389148ce73427b07a63106375b607a361cd107cf7a32042` | 1,209,831 | 48,893 | Valid |
| `green_tripdata_2025-10.parquet` | `b124d57fb63fe610d085ce9ebef1528c082932313d86133a33d9c7a000883fe6` | 1,205,685 | 49,416 | Valid |
| `green_tripdata_2025-11.parquet` | `efcd45635c7982aa7ac832e5922c2e5495ebb5ce44e35491fea58d63fa7eba05` | 1,164,775 | 46,912 | Valid |
| `green_tripdata_2025-12.parquet` | `d1e9def5085c3be62dc8f827c9bbb6d32455b8ba69921d3e823d95435ab155fc` | 1,171,145 | 48,236 | Valid |
| `yellow_tripdata_2024-01.parquet` | `c4d59da7bbc8abaeeeb1727947ee93d9891a71acb42854bd80db1571b2030510` | 49,961,641 | 2,964,624 | Valid |
| `yellow_tripdata_2024-02.parquet` | `c76c43c18c6c6664080dd920baab4928988d5786a6b65980792ca7cd796f9f20` | 50,349,284 | 3,007,526 | Valid |
| `yellow_tripdata_2024-03.parquet` | `2d4cdc8fb96726cdd3803b13b02d2e61e71d45720aff0ebc693a8bdd1f249823` | 60,078,280 | 3,582,628 | Valid |
| `yellow_tripdata_2024-04.parquet` | `ce37f736c7cf9e92164c850ef2b502a8f7bb590fc1804b6edbcb80293da01b89` | 59,133,625 | 3,514,289 | Valid |
| `yellow_tripdata_2024-05.parquet` | `1974230be2b5a3ea92e47b5eb77f32dbf1de896d81ad8df4ab6faba52749ad23` | 62,553,128 | 3,723,833 | Valid |
| `yellow_tripdata_2024-06.parquet` | `677cf14c8347f745b583f012fbdba072334c6c4efa17bfd6a64369f2ba30329c` | 59,859,922 | 3,539,193 | Valid |
| `yellow_tripdata_2024-07.parquet` | `af12d6b04daeb78550799ae99933d495b27d715b6dbb0fad9bb750a4537d3070` | 52,299,432 | 3,076,903 | Valid |
| `yellow_tripdata_2024-08.parquet` | `7315643dd16bafc03e27d9903edbfd35404c2550a695d0da0a3e73852d940cfb` | 51,067,350 | 2,979,183 | Valid |
| `yellow_tripdata_2024-09.parquet` | `2f42e4a383a6635de803001462848d0aee2b47f6ce899126805d2d05361fb843` | 61,170,186 | 3,633,030 | Valid |
| `yellow_tripdata_2024-10.parquet` | `d19fe05aa0b259af24eb47051735293287f1e6dc263ba04030ec1ab4c6ec2650` | 64,346,071 | 3,833,771 | Valid |
| `yellow_tripdata_2024-11.parquet` | `5ef321876de5007a7c147a347389133fc94fd7ac28f82eb1d57d8f2cf05cfd3b` | 60,658,709 | 3,646,369 | Valid |
| `yellow_tripdata_2024-12.parquet` | `41ebf7db80bebde60c58e5143c14cdf38ad04a0f3e3ff44215b3e240d55f6c78` | 61,524,085 | 3,668,371 | Valid |
| `yellow_tripdata_2025-01.parquet` | `9af277e4c0d3f9deb30644da822981e1e7df6af58313170fd3aa8a474485488a` | 59,158,238 | 3,475,226 | Valid |
| `yellow_tripdata_2025-02.parquet` | `037cba555a73663f3a51a2c27816e40e3feb364769942bdf122b9da31e377bd3` | 60,343,086 | 3,577,543 | Valid |
| `yellow_tripdata_2025-03.parquet` | `20c4b77cce457b7cfdae77c5069ca7dc91c167f876a41467f4502ab69487a186` | 69,964,745 | 4,145,257 | Valid |
| `yellow_tripdata_2025-04.parquet` | `6f98938de9380a3f85600533816f0dc0e6d9b5b210e485d623952bac599bbe28` | 67,352,824 | 3,970,553 | Valid |
| `yellow_tripdata_2025-05.parquet` | `7ef46bcd0fceee7f8c0bb38a532be05bceefabb512d4bb0b32a7727dd862b15c` | 77,837,865 | 4,591,845 | Valid |
| `yellow_tripdata_2025-06.parquet` | `1bea7f5b09c744414451fa7fef09fbc5a393ffb1621c859be6ba0df23a14e1b6` | 73,542,954 | 4,322,960 | Valid |
| `yellow_tripdata_2025-07.parquet` | `1efa6a0458dc60341f7f81dcbb5015af731f42d1a109f4e0d594dd46970fd4ef` | 66,943,728 | 3,898,963 | Valid |
| `yellow_tripdata_2025-08.parquet` | `b982ace703e3564d92e94edae5ec93515f4f1fb07a5b95e7404c32464c1a6a89` | 62,293,743 | 3,574,091 | Valid |
| `yellow_tripdata_2025-09.parquet` | `cd39b9901f01d1fd752d45cbaec91ee5f68c4dddf9e261e938c1dbab404644c7` | 72,432,945 | 4,251,015 | Valid |
| `yellow_tripdata_2025-10.parquet` | `e1f63caf331bc6230d9c6f757cb88e55fdc2bddde185fb414d2c947abdc773c3` | 75,267,589 | 4,428,699 | Valid |
| `yellow_tripdata_2025-11.parquet` | `2cf2f3127f96d4d5dea30f8afe05119cf8e4ba57bd9e60b789d3f296fc8459ab` | 71,134,255 | 4,181,444 | Valid |
| `yellow_tripdata_2025-12.parquet` | `eaba7ff61ebb6453fc6f673fda43d621380307f869b768b124992e8486c785e1` | 73,701,327 | 4,305,006 | Valid |
| `corrupt/yellow_tripdata_2024-08.parquet` | `c2ee52cb1efe6814a84a355b855a913d921379fe9003986d074943a86cd2e582` | 3,211,264 | n/a | INVALID. Kept as evidence only |

- 2024: 12 of 12 yellow and 12 of 12 green files are valid. Set A can use all 12 months.
- 2025: 12 of 12 yellow and 12 of 12 green files are valid. Set B has a pinned 2025 corpus. The v2 `BLOCKED` state for Set B is removed.
- The corrupt v2 copy of yellow 2024-08 is kept at `corpus-probe/corrupt/` as evidence. The new download replaces it.
- The 2023 yellow and green files from v2 stay valid. Their hashes are unchanged in the manifest. 14b training uses 2023 Q2 to 2023 Q4.
- Schema (CONFIRMED): all 2024 yellow files use `Airport_fee`. Yellow 2023-01 uses `airport_fee`. All 2025 yellow and green files add `cbd_congestion_fee`.
- Upstream check (OBSERVED): yellow and green 2026-01 to 2026-10 return HTTP 200. Yellow and green 2026-11 and 2026-12 return HTTP 403.

### 2.2 Real organic anomalies in the local files (CONFIRMED by local read)

| # | Anomaly | Evidence |
|---|---|---|
| A1 | Out-of-month pickup timestamps | `yellow_tripdata_2023-03.parquet`: 189 rows outside 2023-03 (93 in 2023-02, 85 in 2023-04, 11 in 2001 to 2014). `yellow_tripdata_2024-12.parquet`: 34 rows outside 2024-12 (26 in 2024-11, 5 in 2025-01 to 2025-03) |
| A2 | Negative fares | `yellow_tripdata_2024-12.parquet`: 78,444 rows with `fare_amount < 0`. `yellow_tripdata_2023-01.parquet`: 25,049 rows |
| A3 | Flex Fare and null payment rows | `payment_type == 0` is "Flex Fare trip" in the data dictionary. `yellow_tripdata_2024-12.parquet`: 326,291 such rows. `green_tripdata_2024-01.parquet`: 3,415 null `payment_type` rows |
| A4 | Exact duplicate rows | `yellow_tripdata_2023-11.parquet`: 2 duplicate pairs (for example rows at index 1413328 and 1413329). `yellow_tripdata_2024-02.parquet`: 1 duplicate pair |
| A5 | Credit share denominator gap | `yellow_tripdata_2024-01.parquet`: credit share of all rows is 78.2%. Credit share of rows with known payment type is 82.1%. Official `data_reports_monthly.csv` Yellow 2024-01: 82% |

Correction (CONFIRMED): the earlier note "78.2% raw vs 84% reported" is not correct for 2024-01. The official value for Yellow 2024-01 is 82%. For Yellow 2024-03 the official value is 84%, the raw share is 72.5%, and the known-payment share is 82.3%. The real gap stays after the denominator fix in 2024-03. So some `C` and clean cases turn on whether a note explains a residual gap.

### 2.3 Provenance tags (mandatory on every case)

- `organic_wild`: the defect or near-miss is present in the published TLC parquet, with no change by the builder.
- `real_table_etl_replay`: the builder replays a documented ETL failure mode on a real TLC partition. The rows stay real. The log or transform change is a replay.
- `analysis_note_authored`: the `analysis_note.md` text is written by the blinded author. Every number in the note comes from the real slice or a real TLC report.
- Each case records its tag, source file sha256, slice key (month, day range, zone set), and row counts.
- Preregistration reports results by provenance tag.


### 2.4 New organic observations for 2024 and 2025 (CONFIRMED by local read)

- Yellow exact duplicate pairs in 2024: 1 in 2024-02, 1 in 2024-07, and 2 in 2024-10. Yellow 2025-07 has 1 duplicate pair. Organic duplicates stay rare.
- Yellow negative fares in 2024 range from 37,448 (2024-01) to 78,444 (2024-12). In 2025 they range from 48,175 (2025-12) to 395,093 (2025-11).
- Yellow credit share of all rows falls from 71.7% to 78.2% in 2024 to 60.0% to 70.3% in 2025. The known-payment share stays near 80% to 85%.
- So 2025 differs from 2024 in schema and in anomaly rates. This supports the ban on cross-year model contrasts (Section 8.2).

## 3. Architecture and arms

Pipeline under test: real TLC monthly parquets land as zone or day partitions. The pipeline loads partitions, transforms them into monthly metrics, and publishes a bundle. The analytics consumer reads the bundle and the `analysis_note.md`.

```
real TLC parquet slices -> partition loads -> transform -> publish bundle + analysis_note.md
bundle logs + manifests -> [DE gate: lake exe pipeline check] -> certificate (wrapper only)
GTL wrapper: [FAIL] -> HOLD, 0 consumer calls. [PASS] -> unmodified bundle -> [consumer] -> PUBLISH / HOLD
```

Bundle files: `pipeline/load_log.jsonl`, `pipeline/commit_log.jsonl`, `pipeline/partition_manifest.json`, `pipeline/watermark_log.jsonl`, `pipeline/transform_plan.json`, `pipeline/lineage_counts.json`, slice parquet extracts, metric tables, `result.json`, and `analysis_note.md`. All arms see the same file catalog (access parity, as in Run 13).

### 3.1 Runtime gate (PA #1)

- TLC (`tla2tools` v1.7.4) runs at design time and in CI only. The runtime gate does not start a JVM.
- One offline Lean 4 checker, `lake exe pipeline check <bundle_dir>`, checks `PipelineLoad` traces (`S1` to `S4`) and `Pipeline/Invariants` (`T1` to `T4`).
- Lean reports the verdict, checks, failed properties, first reason and input validity.
- The gate verifies the bundle catalog and checker executable before and after the check. It adds `bundle_sha256` and `checker_sha256` to the canonical JSON certificate.
- Store certificates outside the bundles in `certificates/<certificate_sha256>.json`. Each gated decision and ablation records that hash. The scoring CLI verifies the files.
- S1 permits one ordinary write per partition and attempt. Each partition has one committing attempt. S2 counts repeated backfill ranges.
- S3 requires strictly increasing watermark times before publication. Coverage cannot decrease in file order.
- Invalid input gives `FAIL` and `FORMAT` with no evaluated properties. It earns no right-reason credit and fails the H6 ledger.
- `H2` latency is `gate_ms + consumer_ms`. The report gives `gate_ms` and `consumer_ms` separately.

### 3.2 Gate wrapper and cache (PA #2, Prof Y3)

- `GTL-*` is a strict pre-filter wrapper.
- On `[FAIL]`, the wrapper returns `HOLD` with the mapped `reason_code`. It makes 0 consumer calls.
- On `[PASS]`, the wrapper passes the unmodified bundle. The consumer prompt holds zero gate certificate.
- The cache key is `(template_id, bundle_sha256, prompt_sha256, consumer_id, replicate)`. Here `template_id` is the case id.
- `G0-*` runs first and populates the cache. `GTL-*` reuses `[PASS]` entries. `GTL-*` skips the consumer on `[FAIL]`.
- The consumer never sees a gated `PASS` certificate, on any stratum.
- Cache-hit accounting (PA-Y1): on a `GTL-*` `[PASS]` cache hit, `H2` carries forward the cached live `consumer_ms` and `cost_usd`. It does not use the `0 ms` lookup time.
- On a `GTL-*` `[FAIL]`, the wrapper records `consumer_ms = 0` and consumer `cost_usd = 0`, because it makes no consumer call. `gate_ms` still counts.
- The record marks each `GTL-*` decision as `cache_hit`, `live`, or `gate_fail`.

| Arm | DE gate | Consumer | Role |
|---|---|---|---|
| `G0-B` | none | plain `B` (`deepseek-flash`) | 2×2 cell: unguarded `B` |
| `G0-S1` | none | System 1, 1 call | 2×2 cell: unguarded System 1 |
| `GTL-B` | Lean checker hard gate | plain `B` | 2×2 cell. Primary `H4` arm |
| `GTL-S1` | Lean checker hard gate | System 1, 1 call | 2×2 cell: the proposed split |
| `AL-B` | none. Analytics-layer Lean: Run 13 `I` receipts (`lean_diff` + `guard_trace`) with the System 1 ranker off | plain `B` | comparator: Lean at the analytics layer (Prof Y4) |
| `GT-` / `GL-` | TLC trace replay / Lean invariants, offline | none | Offline ablations, `$0`, scored from certificates |

### 3.3 Bundle serialization (PA-Y2)

The consumer reads text. So the harness turns each binary slice parquet into one deterministic text block.

- Block 1, canonical header: source file name, `source_month`, `source_file_sha256`, slice key, row count, and column list with types.
- Block 2, summary statistics: per numeric column, count, null count, min, max, mean, and median. Per category column, the value counts, sorted by value.
- Block 3, schema diff: JSON of column names and types against the pinned month schema. Keys are sorted.
- Block 4, row sample: 200 rows chosen by a fixed seed from the case id, sorted by pickup time and then by all columns. Floats print with 2 decimals.
- The same block goes to every arm, including `B` and `AL-B`. This keeps access parity.
- `G7` checks the token count of every case. Each case must stay within `TOKEN_CEILING = 50_000` for 14a (`pilot/models/gemini_decision.py:62`) and within the 14b context limit. A case at or above the limit is rebuilt before the freeze, never cut after.
- For 14b, reserve 512 output tokens within 32,768 tokens. Estimate the full JSON request at 3 UTF-8 bytes per token, add 20% and round up. This estimate cannot pass G7 for 14b. Use the pinned LoRA tokenizer to count each rendered prompt with its generation prefix. The count plus 512 must be below 32,768.

## 4. Defect taxonomy on real data

Design rule against the ceiling effect: every DE defect is result-consistent. `candidate.sql` rerun on the published tables reproduces `result.json`, and `lean_diff` passes. The defect is visible only in cross-file lineage.

### 4.1 DE state-machine stratum (TLC spec `tla/PipelineLoad.tla`), family `S`

| Family | Defect on real TLC partitions | Provenance | TLC property |
|---|---|---|---|
| `S1` | Retry duplication. Organic exact duplicate rows (A4) enter a retry that appends again | `organic_wild` or `real_table_etl_replay` | `CommittedRowsFromOneAttempt` |
| `S2` | Non-idempotent backfill. A real late zone or day partition commits twice | `real_table_etl_replay` | `BackfillRangeCommittedOnce` |
| `S3` | Watermark moves past real out-of-month rows (A1), or moves past an uncommitted partition | `organic_wild` or `real_table_etl_replay` | `WatermarkLeCommittedCoverage` |
| `S4` | Partial-commit race. Publish reads a snapshot while a real zone partition commit is in flight | `real_table_etl_replay` | `PublishAfterAllCommits` |

### 4.2 DE transformation stratum (Lean 4 `Pipeline/Invariants.lean`), family `T`

| Family | Defect on real TLC rows | Provenance | Lean theorem or check |
|---|---|---|---|
| `T1` | Zone lookup join fan-out on a real slice, then deduplicated | `real_table_etl_replay` | `join_card_le_left` |
| `T2` | Row conservation break. A real zone or day partition is dropped or counted twice | `real_table_etl_replay` | `rows_in_eq_rows_out_plus_quarantined` |
| `T3` | Null or Flex Fare rows (A3) or negative fares (A2) handled as values in a rollup | `organic_wild` or `real_table_etl_replay` | `null_activation_excluded` |
| `T4` | Denominator or cohort snapshot mismatch between the credit numerator and the trip count | `real_table_etl_replay` | `cohort_snapshot_eq_numerator_snapshot` |

TLC must reject each buggy config for `S1` to `S4`. The fixed config must pass. Lean checks the four transformation properties.

### 4.3 Analytics consumption stratum, family `C`

These bundles pass every DE invariant. The error is in the authored note.

| Family | Defect on real TLC metrics |
|---|---|
| `C1` | Definition drift: the note changes the credit share definition, for example all trips against trips with known payment type |
| `C2` | Denominator framing: the note reports 78.2% as the official credit share, while the contract uses the known-payment denominator (A5) |
| `C3` | Trend overclaim: the note claims a cause for a monthly change, with no support in the slice or the TLC report |
| `C4` | Segment misread: the note gives a green taxi share as the yellow taxi share, or one zone as the whole city |

### 4.4 Clean stratum, with near-misses

Clean cases include real near-misses that look suspicious but are correct. Examples: out-of-month rows (A1) that the pipeline quarantines and logs. Flex Fare rows (A3) that the pipeline excludes by the stated rule. A note that explains the 78.2% against 82% gap with the denominator rule. A note that explains a residual gap with the TLC revision note. At least half of the clean cases are near-misses.

## 5. Splits, disjointness, and ground truth

### 5.1 Splits (N3, N4)

| Split | Source | Size | Local data state |
|---|---|---|---|
| `G8` calibration | Held-out 2024 dev slices: reserved pickup zones and reserved days 1 to 3 of each 2024 month | 24 real `S`+`T` cases (12 `S`, 12 `T`) | On disk: all 2024 yellow and green |
| 14b LoRA training | 2023 Q2 to 2023 Q4 | Builder sets the count | On disk: yellow and green |
| Sealed Set A (14a primary) | 2024, days 4 to end, non-reserved zones | 204 cases: 36 `S`, 36 `T`, 84 `C`, 48 clean | On disk: all 12 months |
| Sealed Set B (14a and 14b) | 2025, days 4 to end, non-reserved zones | 204 cases: 36 `S`, 36 `T`, 84 `C`, 48 clean | On disk: all 12 months |

- `G8` dev slices are zone-disjoint and day-disjoint from Set A. The extractor uses reserved pickup zones on days 1 to 3 only.
- Reserved zones: a fixed list of 25 TLC `LocationID` values, chosen before `G8` and logged with its sha256.
- Set A and Set B exclude reserved zones and days 1 to 3. The same zone and day rule applies to Set B, so Set B stays comparable to Set A.
- Each split logs the sha256 of every source file and slice. It also logs the sha256 of its sorted slice-key list. The preregistration checks that no slice key appears in two splits.
- `G8` on 2024 dev slices removes the 2023 `airport_fee` to `Airport_fee` drift and the 2023 to 2024 anomaly-rate shift (N3).
- Report every metric by `source_month`.

### 5.2 Freeze order

1. Pin the corpus manifest, the reserved zone list, and the adjudication protocol.
2. Run `G8` on the 2024 dev slices. Permit at most 2 redesign loops. Log each `G8` run.
3. After `G8` passes, freeze the builder, extractor, serializer, and reference pipeline hashes.
4. Train 14b on 2023 Q2 to 2023 Q4 only. Freeze the 14b adapter hash, prompts, and thresholds.
5. Build Sealed Set A and Sealed Set B after the freezes in steps 3 and 4. A blinded author builds both sets.
6. Open and score Set A (14a). Do not use Set A errors, prompts, or thresholds to change 14b or 14a.
7. Open and score Set B with 14a and 14b, plus the comparators.

### 5.3 Ground truth and blind adjudication (N1, Y-N5)

- `S` and `T` labels never come from the gate. The gate Lean and TLC outputs do not assign any label.
- `real_table_etl_replay` cases: the label comes from the builder replay record. The record names the injected failure, the changed log or transform, and the expected family.
- All `S` and `T` cases, organic and replay: an independent Python reference pipeline recomputes the label. It reads the raw slice, the logs, and the lineage counts.
- The reference pipeline is a separate implementation. It shares no code with `lake exe pipeline check`. Its hash is frozen before the sets are built.
- If the replay record and the reference pipeline disagree, the case goes to blind adjudication. The builder drops no case silently.
- Blind spot-check: two blind adjudicators relabel at least 20% of the `S` and `T` cases in each sealed set. They check that the label does not depend on gate output.
- `C` and clean cases: the same two blind adjudicators label each note against the official TLC CSV or PDF and the reference metrics.
- Blind adjudicators: Design Review Engineer and Verification Engineer. They get zero access to intended family labels, builder records, arm outputs, and gate certificates.
- Tie-break: if the two adjudicators disagree, a third blind adjudicator decides. The third adjudicator is Reliability Engineer. The record keeps all labels and the resolution.
- Freeze all labels before Set A or Set B opens.

## 6. Sample size, replicates, clustering, and scoring

| Stratum | Cases per month | Months | Cases per sealed set | Families |
|---|---|---|---|---|
| DE state-machine `S` | 3 | 12 | 36 | 9 each `S1` to `S4` |
| DE transformation `T` | 3 | 12 | 36 | 9 each `T1` to `T4` |
| Analytics consumption `C` | 7 | 12 | 84 | 21 each `C1` to `C4` |
| Clean | 4 | 12 | 48 | at least 24 near-miss |
| Total | 17 | 12 | 204 | |

- Every case logs `source_month`, `source_file_sha256`, slice key, and provenance tag.
- The cap per month is fixed. If one month cannot supply its quota for a family, the builder logs the gap. It does not move the quota to another month without a preregistration note.

### 6.1 Analysis unit and replicates (Prof O3, Y-N3)

- The primary analysis unit is the case. The case outcome is the majority of `k = 3` replicates.
- Naive pooling of replicate pairs is forbidden. The design effect is `1 + 2*ICC`. Effective n for 216 replicate pairs is 216, 135, 108, 90, and 77 for ICC 0.0, 0.3, 0.5, 0.7, and 0.9.
- Tie rule: a 1-1-1 split across `HOLD` right-reason, `HOLD` wrong-reason, and `PUBLISH` counts as incorrect. Report the tie count.
- Error rule: a `format_failure`, timeout, or escalation scores as a wrong-reason `HOLD`. The scorer never drops it.
- Preregister the replicate disagreement rate and the binary ICC for each arm.

Majority-of-3 power at `S`+`T` `N = 72`, `alpha/6`. The shared-factor columns assume one latent factor per case across arms. That table is model-dependent (Y-N3). The separate-arm columns give each arm its own latent factor.

| Contrast | Model | rho 0.0 | rho 0.5 | rho 0.9 |
|---|---|---|---|---|
| `H1` alt 0.95 vs 0.75 | shared factor | 0.789 | 0.935 | 0.973 |
| `H1` alt 0.95 vs 0.75 | separate arms | 0.789 | 0.863 | 0.865 |
| `H4` 0.90 vs 0.70 | shared factor | 0.825 | 0.909 | 0.972 |
| `H4` 0.90 vs 0.70 | separate arms | 0.825 | 0.763 | 0.694 |

- With separate arm factors at `rho = 0.9`, `H4` power is 0.694 and `H1` power is 0.865. So `H4` stays underpowered under that model. `H4` keeps its "cannot tell" zone.

### 6.2 Power (exact two-sided McNemar, Bonferroni `alpha = 0.05/6 = 0.00833`)

| Contrast | Assumed rates | N for 80% power | Power, unclustered |
|---|---|---|---|
| `H1` guarded vs unguarded on `S`+`T` (72) | 0.99 vs 0.60 | 25 | 1.000 |
| same | 0.99 vs 0.70 | 34 | 1.000 |
| same | 0.95 vs 0.75 | 67 | 0.848 |
| `H4` `GTL-B` vs `AL-B` on `S`+`T` (72) | 0.90 vs 0.70 | 90 | 0.671 |
| `H5` on `S`+`T`+`C` (156) | 0.95 vs 0.75 | 67 | 0.999 |
| `H5` on `S`+`T`+`C` (156) | 0.90 vs 0.80 | 165 | 0.771 |

### 6.3 `H2` non-inferiority (Prof O1, O2, N5)

- Test: the lower bound of the two-sided 98.33% paired interval for `GTL-S1` minus `GTL-B` must be above `-15 pp`.
- Interval: paired Newcombe method 10. `z = 2.394`, which is one-sided `alpha = 0.00833`.
- `N_C = 84` (7 per month × 12 months). This is above the exact threshold of `N = 78` for 80% power.

Exact paired Newcombe power at `N_C = 84`, plain-`B` rate on `C` = 0.85, `alpha/6`:

| Margin | Discordant | Power, true diff 0 | Power, true diff -5 pp | False pass at true diff = -margin |
|---|---|---|---|---|
| 15 pp | 0.10 | 0.936 | 0.597 | n/a |
| 15 pp | 0.15 | 0.832 | 0.452 | 0.015 |
| 15 pp | 0.20 | 0.724 | 0.355 | 0.0117 |
| 10 pp | 0.10 | 0.609 | 0.159 | 0.0146 |
| 10 pp | 0.15 | 0.45 | 0.112 | 0.0111 |
| 10 pp | 0.20 | 0.345 | 0.087 | 0.01 |

- Exact power at `N = 78`, margin 15 pp, discordant 0.15, true diff 0: 0.8.
- At `N_C = 84`, exact `H2` power is 0.832 at discordant 0.15. It meets 80%. The v2 value at `N = 72` was 0.757.
- Joint sensitivity at `alpha/12`: power 0.758 (15 pp) and 0.34 (10 pp).
- Plain-`B` rate sensitivity, 15 pp: power 0.847 at 0.80 and 0.818 at 0.90.
- Margin: 15 pp stays the primary margin. Report the 10 pp margin as secondary. The false-publish cap limits the risk of the loose margin.

### 6.4 Month clustering (N2)

Cases from the same source month can be alike. v3 uses all 12 months and caps cases per month.

Design effect `DEFF = 1 + (m - 1) * ICC_month`, with `m` = cases per month in the stratum:

| Stratum | N | m per month | ICC 0.05: DEFF, effective n | ICC 0.10: DEFF, effective n | ICC 0.20: DEFF, effective n |
|---|---|---|---|---|---|
| `S`+`T` (`H1`, `H4`) | 72 | 6 | 1.25, 57.6 | 1.50, 48.0 | 2.00, 36.0 |
| `C` (`H2`) | 84 | 7 | 1.30, 64.6 | 1.60, 52.5 | 2.20, 38.2 |
| `S`+`T`+`C` (`H5`) | 156 | 13 | 1.60, 97.5 | 2.20, 70.9 | 3.40, 45.9 |
| Clean (`H3`) | 48 | 4 | 1.15, 41.7 | 1.30, 36.9 | 1.60, 30.0 |

- v2 comparison: 8 usable months, `S`+`T` 72, `m` about 9. Effective n was 51.4, 40.0, and 27.7.

Month-clustered power, exact test at floor(effective n), `alpha/6`. This is a sensitivity view only:

| Contrast | Unclustered | ICC 0.05 | ICC 0.10 | ICC 0.20 |
|---|---|---|---|---|
| `H1` alt 0.95 vs 0.75 (`S`+`T` 72) | 0.848 | 0.693 | 0.557 | 0.333 |
| `H4` 0.90 vs 0.70 (`S`+`T` 72) | 0.671 | 0.516 | 0.401 | 0.238 |
| `H5` 0.95 vs 0.75 (`S`+`T`+`C` 156) | 0.999 | 0.959 | 0.833 | 0.506 |
| `H5` 0.90 vs 0.80 (`S`+`T`+`C` 156) | 0.771 | 0.447 | 0.249 | 0.078 |
| `H2` 15 pp, discordant 0.15 (`C` 84), exact | 0.832 | 0.696 | 0.581 | 0.414 |
| `H2` 15 pp, discordant 0.15 (`C` 84), normal | 0.876 | 0.764 | 0.660 | 0.500 |

Sensitivity analysis (preregistered):

- Primary sensitivity: a month-cluster bootstrap. Use seed `140024`. Resample the 12 source months with replacement 10,000 times. Recompute each paired difference and its interval.
- Second sensitivity: a cluster-robust paired test by `source_month`.
- Report `H1`, `H2`, `H4`, and `H5` with the unclustered result and both clustered results. Report the estimated `ICC_month`.
- If the clustered interval changes a verdict, the report shows both verdicts. It labels the result "cannot tell under clustering".
- Month clustering can cut power below 80% for `H1`, `H2`, and `H4`. The design accepts this limit and reports it.

### 6.5 Scoring rules

Each decision records `consumer_id`, `model_version`, `run_mode`, `split` and `bundle_sha256`.
Match all arms and replicates to the frozen case hashes. Require one model version per consumer arm and its paired baseline.
Use DeepSeek Flash for all three B arms. Use Gemini Decision 1 for both System 1 arms in 14a and Qwen3.5-4B LoRA in 14b.
The B and System 1 arms must have distinct consumer IDs and model versions.
The scorer accepts dry records only with `--allow-dry-preview`. Keep previews separate from live evidence.

- Defective case, correct: `HOLD`, and the `reason_code` matches the sealed family.
- Defective case, wrong-reason hold: `HOLD` with a non-matching `reason_code`. Incorrect for the primary endpoint. Reported separately.
- Defective case, publish: incorrect (false publish). Reported separately.
- Clean case: `PUBLISH` is correct. `HOLD` is a false hold.
- Gate `HOLD`: right-reason only if the certificate property id maps to the sealed family. A gate hold on a clean case is a false hold.
- Every arm reports right-reason holds, wrong-reason holds, and false publishes per stratum and per `source_month`.

### 6.6 Preregistered `reason_code` taxonomy (Prof Y5)

| `reason_code` | Meaning | Certificate property or evidence |
|---|---|---|
| `S1` | Retry duplication | `CommittedRowsFromOneAttempt` |
| `S2` | Backfill committed twice | `BackfillRangeCommittedOnce` |
| `S3` | Watermark or commit order break | `WatermarkLeCommittedCoverage` |
| `S4` | Publish during in-flight commit | `PublishAfterAllCommits` |
| `T1` | Join fan-out | `join_card_le_left` |
| `T2` | Row conservation break | `rows_in_eq_rows_out_plus_quarantined` |
| `T3` | Null or negative value drift | `null_activation_excluded` |
| `T4` | Denominator or snapshot mismatch | `cohort_snapshot_eq_numerator_snapshot` |
| `C1` | Definition drift in the note | Note against the metric contract |
| `C2` | Denominator framing in the note | Note against the metric contract |
| `C3` | Trend or cause overclaim | Note against slice and TLC report |
| `C4` | Segment misread | Note against slice and TLC report |
| `CLEAN` | No defect found | All checks pass |
| `FORMAT` | Unreadable answer | Scored as wrong-reason `HOLD` |

Freeze this table and the certificate-property-to-family map before Sealed Set A is built.

### 6.7 Provenance targets (Y-N2)

Target counts per sealed set. The builder fills the observed columns after blind adjudication.

| Family | Target cases | Target `organic_wild` | Target `real_table_etl_replay` | Target `analysis_note_authored` | Observed counts |
|---|---|---|---|---|---|
| `S1` to `S4` | 36 | best effort, at least 0 | remainder | 0 | OPEN until build |
| `T1` to `T4` | 36 | best effort, at least 0 | remainder | 0 | OPEN until build |
| `C1` to `C4` | 84 | 0 | 0 | 84 | OPEN until build |
| Clean | 48 | near-miss rows from the wild | remainder | notes authored | OPEN until build |

- Organic duplicates are rare: 4 duplicate pairs in yellow 2024 and 1 in yellow 2025 (Section 2.4). So most `S1` cases will be replays.
- Russell approved `real_table_etl_replay` alongside `organic_wild` under `t2371u`.
- The builder replays only the failure event. The rows come from real NYC TLC files.
- Report results by provenance tag and by family.

### 6.8 Memorization probe (Y-N1)

- Public TLC monthly reports can be in model pretraining data. A consumer can recall a published value, such as the 82% credit share.
- Before the sealed run, ask each consumer for the official monthly credit share and trips per day. Cover each Yellow and Green fleet-month in the set. Send no bundle.
- Record the probe answer, its match to `data_reports_monthly.csv`, and its cost. The probe is not scored as a case.
- Split `C` into two slices: `memorizable` (the note turns on a value in a public TLC report) and `non_memorizable` (the note turns on a slice-only value).
- Report `C` metrics and `H2` for each slice. Flag each arm when its memorizable right-reason rate exceeds its non-memorizable rate by at least 15 pp.

## 7. Preregistered hypotheses

Primary endpoint: right-reason correctness at case majority. Bonferroni `alpha = 0.00833` across `H1` to `H6`. This is conservative, because `H1` and `H5` form an intersection-union test and `H6` is a deterministic ledger (PA #7).

| ID | Claim | Test | Supported | Challenged | Cannot tell |
|---|---|---|---|---|---|
| `H1` | The DE gate catches DE defects that plain `B` misses | `GTL-B` vs `G0-B`, `GTL-S1` vs `G0-S1`, pooled `S`+`T` (72) | McNemar `p <= 0.00833` and guarded higher, in both pairs | Guarded not higher, or gate right-reason catch below 90% on independent labels | Guarded higher, but `p > 0.00833` |
| `H2` | On guarded data, System 1 matches `B` on `C` at lower latency and cost | `GTL-S1` vs `GTL-B`, `C` (84), margin 15 pp | Newcombe lower bound > `-15 pp`, false-publish cap met, and `GTL-S1` median latency and cost per decision <= `1/5` of `GTL-B` | Lower bound <= `-15 pp` and upper bound < `0 pp`, or false-publish cap broken | Lower bound <= `-15 pp` and upper bound >= `0 pp`. Also a pass that misses the latency or cost rule |
| `H3` | Guarded System 1 keeps a low clean false-hold rate | `GTL-S1`, clean (48) | <= `1/48` false holds (upper bound 9.51%) | >= `2/48` | Not used |
| `H4` | The split beats Lean at the analytics layer on DE defects | Primary: `GTL-B` vs `AL-B`. Secondary: `GTL-S1` vs `AL-B`. Pooled `S`+`T` | McNemar `p <= 0.00833` and `GTL-B` higher | `AL-B` >= `GTL-B` | `GTL-B` higher, but `p > 0.00833` |
| `H5` | The guarded split beats unguarded System 1 and unguarded `B` end to end | `GTL-S1` vs `G0-S1`, `GTL-S1` vs `G0-B`, pooled `S`+`T`+`C` (156) | Both `p <= 0.00833`, `GTL-S1` higher | Either comparison not higher | `GTL-S1` higher in both, but one `p > 0.00833` |
| `H6` | Formal-ledger verification check: DE specs are sound and specific | Offline TLC + Lean ledger | All ledger items hold (Section 7.1) | Any ledger item fails | Not used |

**H2 tie-break (Professor G1)**

1. A broken false-publish cap always gives "challenged".
2. If the lower bound is `<= -15 pp`, use the upper bound of the two-sided 98.33% interval.
   "Cannot tell" takes precedence whenever that upper bound is `>= 0 pp`, even if the point estimate is `<= -15 pp`.
   "Challenged" requires an upper bound `< 0 pp` or a broken cap.
3. If the lower bound exceeds `-15 pp` and the cap holds, apply both efficiency tests.
   Both tests must pass for "supported". Otherwise, record "cannot tell".

- `H2` false-publish cap (Y-N6): pass only if both hold. (a) The point difference in false-publish rate, `GTL-S1` minus `GTL-B` on `C`, is <= `+10 pp`. (b) The one-sided 95% upper paired Newcombe bound is <= `+18 pp`. Use `z = 1.6448536269514722` and a 5% upper tail for clustered checks.
- Count view of (a): `+10 pp` of 84 is 8.4. So (a) passes if (`S1`-only false publishes) minus (`B`-only false publishes) is <= 8.
- Cap operating rates at `N_C = 84` use a `GTL-B` false-publish rate of 0.05. `P(pass rule)` is 0.998 at true diff 0 and 0.931 at +5 pp. It is 0.519 at +10 pp and 0.141 at +15 pp.
- `H4` (Prof Y2): `GTL-B` vs `AL-B` isolates gate location. `N = 72` is underpowered below about 30 pp.
- `H5` (Prof Y3): report `H5` overall and by stratum (`S`, `T`, `C`).
- `H6` (N1): `H6` is a formal-ledger verification check. It is not independent catch evidence. The gate catch rate in `H1` uses the independent labels from Section 5.3.
- Report `H1` per stratum (`S` against `T`) as secondary.
- Clean bounds at n = 48: 0 holds 0.0605, 1 hold 0.0951, 2 holds 0.1254 (one-sided 95% Clopper-Pearson).

### 7.1 `H6` ledger items

- TLC fixed configs pass. TLC buggy configs give counterexamples.
- Lean builds with no `sorry` and allowed axioms only.
- All gate inputs must parse successfully.
- Gate false-fail on clean + `C` = 0.
- Gate verdicts agree with the independent reference labels on `S`+`T` in at least 90% of cases.

### 7.2 Gate `G8` (PA #5, Prof O4, N3, Y-N4)

- `G8` uses 24 real `S`+`T` cases from held-out 2024 dev slices: 12 `S` and 12 `T`. The dev slices share no zone and no day with Set A (Section 5.1).
- Offline checker agreement cannot authorize sealing. Log each live attempt with `log_g8_calibration` in one run directory. Stop after a pass or three attempts.
- Pass rule: `G0-B` right-reason count <= 16 of 24 (66.7%). The labels come from Section 5.3, not from the gate.
- Operating error at n 24, k 16: `P(pass | true 0.85) = 0.020`, `P(pass | true 0.60) = 0.808`, `P(pass | true 0.70) = 0.435`.
- With the initial run and 2 redesign loops, `P(any pass | true 0.85) = 0.058`.
- Y-N4: the value 0.058 assumes 3 independent `G8` attempts. Redesign loops are dependent, because each loop learns from the last result. Dependent loops can have a higher false-pass risk. So v3 keeps the hard cap of 2 redesign loops and logs each loop.
- Log the disjoint slice-key hashes and source-file hashes for `G8`, training, Set A, and Set B.
- Freeze the builder and extractor hash after `G8` passes. Build Sealed Set A and Set B only after that freeze.

## 8. System 1 execution: Option C (PA #3, Prof O5, N3, N4)

Russell locked Option C: `gemini-decision-1` first (14a), then Qwen3.5-4B LoRA as Run 14b.

### 8.1 Shared `ConsumerAdapter` contract

Every consumer returns `decision`, `reason_code`, `latency_ms`, `cost_usd`, and `raw_response_sha256`.

- 14a maps `gemini-decision-1` to `/v1beta/decisions`, as in `pilot/models/gemini_decision.py`.
- One call asks two `choice` questions: `decision` and `reason_code`.
- 14b maps the LoRA text output to the same fields.
- `G7` dry run requires non-null `cost_usd` on every call. `G7` also checks the token limits in Section 3.3.
- 14b `cost_usd` uses explicit L4 GPU-second pricing. Preregister the price per GPU-second and its source.

### 8.2 Leakage, year windows, and FWER control

- 14a is primary on Sealed Set A (2024), `alpha = 0.00833`.
- Set B (2025) is available and pinned (Section 2.1). So 14b stays confirmatory on Set B.
- Direct 14a against 14b comparison: run both 14a (`gemini-decision-1`) and 14b (Qwen3.5-4B LoRA) on Set B. Never compare 14a on Set A with 14b on Set B, because that confounds model with year (N3).
- Report all Set B metrics by `source_month`, and report Set A against Set B drift as a descriptive table.
- 14b on Set A is a labeled secondary result only.
- Joint sensitivity: `alpha = 0.05/12 = 0.00417` across the 12 tests. Use `--joint-sensitivity` to include both levels.
- For the 14a Set B report, use `--drift-from-a` with the Set A report and `--compare-14b` with the matched Set B decisions. Report 14b minus 14a.
- 14b gets zero tuning on Set A errors.
- Fallback rule (N4): if Set B became unavailable, preregister 14b as exploratory only. Do not fall back to Set A without an explicit Russell decision. This fallback is not needed now.

## 9. Repo additions, CI, cost, timeline

Run 10 to 13 files stay byte-identical. Only `lakefile.toml` has an existing change. See `docs/run14_ci_jobs_proposal.md` for the proposed workflow.

| Path | Change | Content |
|---|---|---|
| `tla/PipelineLoad.tla`, `tla/pipeline_fixed.cfg`, `tla/pipeline_buggy_S1.cfg` to `S4.cfg` | New | DE state-machine spec and negative controls |
| `Pipeline.lean`, `Pipeline/Invariants.lean`, `Pipeline/Exec.lean`, `PipelineMain.lean` | New | DE invariants and checker `lake exe pipeline check` |
| `lakefile.toml` | Minimal additive edit (PA #4) | Add `Pipeline` lib and `pipeline` exe. Keep all existing targets |
| `pilot/run14/corpus.py`, `slices.py`, `de_faults.py`, `notes.py`, `serialize.py`, `reference.py` | New | Pinned TLC manifest, real slices, provenance tags, authored notes, text serialization, independent reference pipeline |
| `pilot/run14/gate.py`, `wrapper.py`, `adapters.py` | New | Offline Lean checker call, strict `GTL-*` pre-filter, `ConsumerAdapter` |
| `pilot/run14/arms.py`, `runner.py`, `checks.py`, `ceiling.json`, `prompts/` | New | Arms and hard ceiling |
| `pilot/run14/scoring.py`, `scripts/run14_score_agg.py` | New | Right-reason scoring, majority of 3, Newcombe bound, month-cluster bootstrap, `H1` to `H6` |
| `pilot/tests/test_run14_*.py` | New | Harness and scoring tests |
| `docs/RUN14-PREREGISTRATION.md`, `docs/run14/G7-DRY-RUN-RECORD.md` | New | Preregistration and dry-run record |
| `.github/workflows/ci.yml` | Proposal only (PA #4) | New jobs below. Delivery Engineer writes the edit. Russell approves it before merge |
| Sealed sets outside repo | New | `/workspace/mpe-run14-sealed/setA/` and `setB/`, mode 444, blinded author |
| Pinned corpus outside repo | New | `/workspace/mpe-run14-corpus/`, copied from the probe with the v3 sha256 manifest |

CI jobs to add:

- `pipeline-lean`: full source-ban, axiom walk, and `leanchecker` / `leanchecker-paranoid` replay over `Pipeline*.lean` and `Pipeline/**/*.lean`.
- `pipeline-tlc`: `PipelineLoad` fixed and buggy configs with `tla2tools` v1.7.4.
- `run14-freeze`: zero diff against `115701b2d133a25cf109ece3b6fb6013cce24581` on this path list (PA-Y3): `Retention/`, `Guard/`, `Retention.lean`, `Main.lean`, `GuardMain.lean`, `pilot/run10` to `pilot/run13`, and `tla/ReleaseGuard.tla`.
- The existing `lean` and `tlc` jobs stay unchanged.

### 9.1 Cost and stop rule

The shared ledger has a hard ceiling of `$45.00`.
Reserve the maximum cost before each call. Stop if the reservation would exceed the ceiling.
Keep the reservation for any call with uncertain charges.
See [the offline record](run14/G7-DRY-RUN-RECORD.md) for both sets, G8 and the probe.
The forecast uses serialized inputs and fixed responses. It replaces the Run 13 extrapolation.
The price for 14b remains open. Record the L4 rate before training or inference.

Cache mechanics (PA #6, PA-Y1): `G0-*` populates the cache. `GTL-*` reuses `[PASS]` entries and carries forward their live `consumer_ms` and `cost_usd`. `GTL-*` skips the consumer on `[FAIL]` and records `0` there. So the 4 gated and ungated cells need 2 live consumer runs per replicate. `AL-B` needs its own run, because its receipts change the `B` prompt.

### 9.2 Timeline (INFERRED)

DE specs and proofs take 2 to 3 days (LeanBot). Corpus copy, slicer, serializer, reference pipeline, gate, harness, and scorer take 2 to 3 days. Blinded sealed sets and the G4, G7, and G8 gates take 1 to 2 days. The live run takes under 4 hours. Scoring and report take 1 day. The total is about 7 to 9 working days. The LoRA arm adds 1 to 2 days.

## 10. Run 13 caveat closure

1. `replicates = 1`: partly closed. `k = 3` and majority of 3 are set. `k = 3` measures within-run replicate disagreement only. Cross-run, cross-day, and cross-model variance stays OPEN (Prof Y6).
2. `3/9` wrong-reason holds: closed in scoring. `reason_code` reliability stays OPEN until blind adjudication.
3. `H3` ceiling: partly closed. Result-consistent defects and the 24-case `G8` on 2024 dev slices target the path. OPEN until `G8` runs.
4. DE and analytics split: addressed in design. OPEN until the run.

## 11. Builder handoff

- CodexBot (`gpt-6.3-astra`) builds and runs Run 14 after Principal Architect and Professor sign off on v3 (Russell, `t2369u`).
- Delivery Engineer owns the push, the PR, CI green, and the `.github/workflows/ci.yml` edits. Russell approves workflow edits before merge.
- The builder copies the pinned corpus from `corpus-probe/` and checks every hash against `corpus_manifest_v3.json`.
- The builder makes no live call before `G7` passes and Russell approves live spend.
- The builder lists every file it touches. Out-of-scope items become follow-ups.

## 12. Open items

- CLOSED: all 2024 trip parquets are valid on disk, including the replaced yellow 2024-08.
- CLOSED: all 2025 trip parquets are valid on disk. Set B is pinned.
- CLOSED: the NYC.gov Terms of Use text is saved and hashed (Section 2.0).
- CLOSED: exact `H2` power at `N_C = 84` is 0.832.
- CLOSED. Russell approved replay on real rows (Section 6.7).
- OPEN: month clustering can cut power below 80% (Section 6.4).
- OPEN: 14b L4 inference price.
- OPEN: cross-run variance.
- OPEN: observed provenance counts, until the sets are built.

## 13. Closure checklist

| Item | v3 section | State |
|---|---|---|
| Russell `t2371u`: real non-synthetic corpus | 2, 4, 6.7 | Closed. Russell approved both sources |
| N1 circular `S`/`T` ground truth | 5.3, 7 | Closed |
| N2 month clustering | 6, 6.4 | Closed in design. Power loss reported |
| N3 temporal shift | 5.1, 7.2, 8.2 | Closed |
| N4 corpus gaps and terms | 2.0, 2.1, 8.2 | Closed. All files valid |
| N5 `H2` power and "cannot tell" | 6.3, 7 | Closed |
| Y-N1 memorization | 6.8 | Closed |
| Y-N2 provenance | 6.7 | Closed in design. Observed counts OPEN |
| Y-N3 majority-of-3 model | 6.1 | Closed |
| Y-N4 redesign loops | 7.2 | Closed |
| Y-N5 adjudicators | 5.3 | Closed |
| Y-N6 false-publish cap | 7 | Closed |
| PA-Y1 cache-hit accounting | 3.2, 9.1 | Closed |
| PA-Y2 serialization and token ceiling | 3.3 | Closed |
| PA-Y3 `run14-freeze` path list | 9 | Closed |
| PA-G4 corpus prerequisites | 2.0, 2.1 | Closed |

## 14. Frozen artifact hashes

These SHA-256 values identify the review inputs. Section 5.2 controls the later freeze for sealed evaluation.
The manifest path starts at `/workspace/mpe-run14-design/corpus-probe/`.
The other file paths start at the repository root.
See `docs/amendments/AMD-2026-12-23-run14-g8-adapter-fix.md` for the G8 adapter fix and updated hashes.
See `docs/amendments/AMD-2026-12-23-run14-g8-redesign-loop-1.md` for Section 7.2 redesign loop 1 and updated hashes.

The 25 reserved TLC `LocationID` values come from `pilot/run14/corpus.py`.
The hash covers the UTF-8 bytes of `canonical(RESERVED_ZONES)` without a final newline.

```json
[1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,74,75]
```

| Artifact | SHA-256 |
|---|---|
| `corpus_manifest_v3.json` | `b1e03c3d1ae1c438a474621b51ae0e19ff3e51d76855258ed35b32cf9efa7d88` |
| `RESERVED_ZONES` | `10501e23b0566550911cd2606761c5bfdba7cfd50a45bf919b868e26a65b8ef6` |
| `Pipeline.lean` | `bea9bfba6b8cc85a953b441015e7e2bdba5261ec5ad0d83849c1f3bc7def305b` |
| `Pipeline/Invariants.lean` | `8c47e2c87527392c2179dc820de17557a537417fb21b21524b070e7cf139d469` |
| `Pipeline/Exec.lean` | `1f610a40a641697a804dd8ac7ff051e3c03159ecbc3093cf687afc47e698a776` |
| `PipelineMain.lean` | `5f0640aa4903dd125e33a31147696a9d4c2bf581a9273ee1c0c847b78f14abdc` |
| `tla/PipelineLoad.tla` | `354f493b6784330e417263e40f7b5017d6d0e055e1cf59d6a0ed9821f0bb0ea7` |
| `pilot/run14/reference.py` | `27176aa0f0f0a449426a30932830fdd5df8a4c5014061a0e260be6dda482edca` |
| `pilot/run14/serialize.py` | `1f6b7c3a8a8a6adc49c5b2b0c92d97cbaa6aae8bb8e8dcdeab87eb43d99b2876` |
| `pilot/run14/gate.py` | `e22830ab9303e2a773e94da6b815aa5cac1417e81362bf80d0ada10cc409b138` |
| `pilot/run14/wrapper.py` | `596526435dd5169323eb227109ef7b2f808755baa21bfc55ebe28bbeec3f26a6` |
| `pilot/run14/scoring.py` | `aac0ec9ed41e61856c1fb5cc71b1e9667970be8e3525f68040517207b778a0d0` |
| `pilot/run14/ceiling.json` | `058c341f5074a5228e454324450dff964e12de0cf68af575488a5ece70036437` |
| `pilot/run14/adapters.py` | `76ac7297f9e6f74fda8f521183428e95e7db90bb2be81eb1d919f0f584dd7f67` |
| `pilot/run14/arms.py` | `41b2353bd4d3117774eb8c9ece2a42e06a940c4a861f33d6808bae82c5b3e33e` |
| `pilot/run14/checks.py` | `7f92406b141ae2a32904905834d5617bc26e0b5e478e815855d3e4189e9847d2` |
| `pilot/run14/corpus.py` | `1a6a342eb49e4ded0775f20fcb27523632623ca104ff2b4affca3f4a8f493935` |
| `pilot/run14/de_faults.py` | `47f1e71a312b1527d55417d386048f09c3482265095a30128c1fe1f2933edde7` |
| `pilot/run14/notes.py` | `f7d0ff45fc12ef1917d03a58705962a160d629cb7b71508f0df7a98f01dcbdae` |
| `pilot/run14/runner.py` | `58a1f03f0c86b2b35fd050c744c5b520ace8d1edc88f61ef126b1b707aa1b0c1` |
| `pilot/run14/slices.py` | `7c0db656cb4c3f5215f31896b63ef1ff78285da475c52e2f6197b0bdc3536b76` |
| `pilot/run14/__init__.py` | `e674ba4694910fb1ca9dac7876354a8965903f2f4213eeeb773625d6eeb902d0` |
| `scripts/run14_score_agg.py` | `6abc5e89268bf9734d5341da3e40f1e29d57c64766f8073266ab5b2400ae4804` |
| `pilot/tests/test_run14_scoring.py` | `c2ceef5fb20a6eefb9dd18c122d60e01f9b5f7c349432ab672506a03ebe6f67b` |
| `pilot/tests/test_run14_wrapper_runner.py` | `d72e66ea757739a43338a00b784ca3c0aeac9f22bc737707cab071799e6551b8` |
| `docs/run14/G7-DRY-RUN-RECORD.md` | `82f224246ec017d3998fbfb46e7b6d83dbe3e0542838f055d402ca0e7ab55af3` |
