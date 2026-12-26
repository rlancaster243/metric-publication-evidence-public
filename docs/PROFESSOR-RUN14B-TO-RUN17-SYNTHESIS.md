[register: ste-core]
# MPE Runs 14b-v2 to 17: Unified Scholarly Synthesis Across Hypotheses H1 to H6

**Status: CANDIDATE FINDINGS. Russell owns final paper acceptance per Protocol v2 Step 10.**

| Metadata | Value |
|---|---|
| Assignment | `MPE-RUN14B-17-SYNTHESIS` (Russell `t2481u`) |
| Repository | `rlancaster243/metric-publication-evidence` |
| Inspected `main` head SHA | `da16df0326aee5a0a36c65849215b184e41be151` (`CONFIRMED`, read-only) |
| Date | `2026-12-25` |
| Author seat | `Research synthesis · Experimentalist` (Research Scholar) |
| Synthesis spend | `$0.00` (read-only inspection of committed repo artifacts) |
| Evidence labels | `CONFIRMED`, `OBSERVED`, `HELD`, `INFERRED`, `OPEN`, `BLOCKED` |

This synthesis reads committed aggregates and hashes only. It holds no sealed case IDs, no per-case labels, no sealed ground truth, and no secrets.

Truth-question: what is information, what is noise, and what remains unknown across the four sealed out-of-time runs?

---

## 1. Executive Abstract and Unified H1 to H6 Verdict Table

`CONFIRMED`: Four disjoint sealed NYC TLC years (`2025` Set B, `2026` Set C, `2022` Set D, `2021` Set E) supply `816` cases (`N = 204` each). The guarded System 1 arm scored `204/204` (`100.0%`, 95% Wilson `[98.15%, 100.0%]`) in every run. It recorded `0` false publishes, `0` false holds, and `0` wrong-reason holds.

`CONFIRMED`: Runs `16` and `17` reused the frozen Run `15` pure `bf16` LoRA adapter (`adapter_model.safetensors` SHA-256 `73a79aa6820775e5503b58c5d00843c7a5bbef906ba7b84af4c0497424b1b63f`) with `0` retraining runs.

`CONFIRMED`: Hypotheses `H1`, `H3`, `H4`, `H5`, and `H6` are `supported` on confirmatory sealed `2025` Set B (`docs/run14b/PROFESSOR-RUN14B-V2-WRITEUP.md`).

`CONFIRMED`: Hypothesis `H2` read `"cannot tell"` in Runs `14b-v2`, `15`, and `16` on efficiency bars despite passing accuracy and safety in every run. In Run `17`, **Secondary `H2`** (matched-input vs cold `GTL-B(S3+)` on `deepseek-flash` API, `DeepSeek-V4.1-Flash-1214`) reached **`supported`** under batch-amortized `c = 16` (`+14.286 pp`, `9.316x` time, `12.312x` cost, `0` FP/FH/WR). **Primary `H2`** (vs cold `GTL-B(S0)`) stayed **`"cannot tell"`** (`+90.476 pp`, `599.915x` cost, `2.954x` time `< 5.0x`).

`OBSERVED`: Two governance flags accompany Run `17` (Section 9): `docs/RUN17-PREREGISTRATION.md` stayed `Status: DRAFT`, and the architecture review rated the post-hoc `H2` time-metric shift as `3 yellow`.

### 1.1 Unified H1 to H6 Cross-Run Matrix

| Hypothesis | Preregistered Test (`docs/RUN14-PREREGISTRATION.md`) | Run `14b-v2` (2025 Set B) | Run `15` (2026 Set C) | Run `16` (2022 Set D) | Run `17` (2021 Set E) | Unified Status |
|---|---|---|---|---|---|---|
| `H1` | Guarded vs unguarded on `S+T` (`n = 72`), McNemar `p <= 0.00833` in both pairs | **supported** (`GTL-B` vs `G0-B`: `+73.61 pp`, 95% `[+61.33, +82.41]`, `p = 2.22e-16`; `GTL-S1` vs `G0-S1`: `+87.50 pp`, 95% `[+76.66, +93.28]`, `p = 2.17e-19`) | not run (carried forward; gate `72/72` on `S+T`) | not run (carried forward; gate `72/72` on `S+T`) | not run (carried forward; gate `72/72` on `S+T`) | **supported** (`CONFIRMED` on Set B) |
| `H2` (Primary) | `GTL-S1` vs `GTL-B` on `C` (`n = 84`): accuracy, FP safety, `>= 5x` time and cost | **"cannot tell"** (`+96.43 pp`, 98.33% `[+85.78, +99.01]`, `p = 8.27e-25`; latency `6.65x` slower, cost `9.71x` higher) | **"cannot tell"** vs `GTL-B(S3+)` (`+22.619 pp`, 95% `[+0.1382, +0.3265]`; latency `4.724x`, cost `0.794x`) | **"cannot tell"** vs cold `GTL-B(S0)` (`+90.476 pp`, 95% `[+0.8122, +0.9509]`; cost `565.887x`, latency `2.578x`) | **"cannot tell"** vs cold `GTL-B(S0)` (`+90.476 pp`, 95% `[+0.8122, +0.9509]`; cost `599.915x`, batch time `2.954x`) | **"cannot tell"** (`CONFIRMED` across 4 runs; time bar missed) |
| `H2` (Secondary) | Matched-input or alternate comparator on `C` (`n = 84`) | not split in `14b-v2` | **"cannot tell"** vs `GTL-B(S0)` (`+92.857 pp`, 95% `[+0.8411, +0.9669]`; latency `5.812x`, warm cost `3.404x`) | **"cannot tell"** vs cold `GTL-B(S3+)` (`+14.286 pp`, 95% `[+0.0693, +0.2333]`; cost `13.326x`, latency `1.841x`) | **supported** vs cold `GTL-B(S3+)` (`+14.286 pp`, 95% `[+0.0693, +0.2333]`; batch time `9.316x`, cost `12.312x`, `0` FP/FH/WR) | **supported** in Run `17` under batch-amortized `c = 16` (see Section 9 flags) |
| `H3` | `GTL-S1` clean false holds `<= 1/48` (one-sided 95% CP upper bound `<= 9.51%`) | **supported** (`0/48`, one-sided 95% CP upper bound `6.05%`) | not formally re-scored (`0/48` observed on `CLEAN`) | not formally re-scored (`0/48` observed on `CLEAN`) | not formally re-scored (`0/48` observed on `CLEAN`) | **supported** (`CONFIRMED` on Set B; `0/192` cumulative clean FH) |
| `H4` | `GTL-B` vs `AL-B` on `S+T` (`n = 72`), McNemar `p <= 0.00833` | **supported** (`+77.78 pp`, 95% `[+65.79, +85.83]`, `p = 2.78e-17`; secondary `GTL-S1` vs `AL-B` identical) | not run (carried forward) | not run (carried forward) | not run (carried forward) | **supported** (`CONFIRMED` on Set B) |
| `H5` | `GTL-S1` vs `G0-S1` and `G0-B` on `S+T+C` (`n = 156`), both `p <= 0.00833` | **supported** (vs `G0-S1`: `+40.38 pp`, 95% `[+32.62, +48.23]`, `p = 2.17e-19`; vs `G0-B`: `+85.90 pp`, 95% `[+79.13, +90.50]`, `p = 9.18e-41`) | not run (carried forward) | not run (carried forward) | not run (carried forward) | **supported** (`CONFIRMED` on Set B) |
| `H6` | Offline TLC + Lean formal ledger (`8/8` items true) | **supported** (`8/8` items true; `612` guarded rows checked) | live verifier `0` errors in `612` rows (`3 x 204`) | pre-unseal verifier `PASS` (`3 x 204`, `0` errors) | pre-unseal verifier `PASS` (`3 x 204` + `3` batch records) | **supported** (`CONFIRMED`; formal check, not independent catch evidence) |

---

## 2. Cross-Run Progression (Runs 14b-v2 to 17)

The four sealed confirmatory runs form a single controlled progression on disjoint NYC TLC years. Training used `2023` data only. Dev parity used `2024` Set A (`n = 132` gate-PASS cases) only.

| Run | Sealed Split | Months (`k`) | System 1 Adapter | Retraining | Serving & Concurrency | `H2` Time Metric | `GTL-S1` Score | Live Spend | Source Doc |
|---|---|---|---|---|---|---|---|---|---|
| `14b-v2` | `2025` Set B (`N = 204`) | `12` (`2025-01`..`12`) | `4-bit` NF4 QLoRA `epoch3` (`065a05b4…1f5b`) | `1` (v2 class weights) | HF eager on L40S (`c = 1`) | End-to-end median (`gate + consumer`) | `204/204` (`100.0%`) | `$24.641608` of `$30.00` (`$25.87` with vLLM appendix) | `docs/run14b/PROFESSOR-RUN14B-V2-WRITEUP.md` |
| `15` | `2026` Set C (`N = 204`) | `10` (`2026-01`..`10`) | Pure `bf16` LoRA `epoch2` (`73a79aa6…1b63f`) | `1` (`S3+` prompts) | `vLLM` `bf16` on H100 (`c = 1`) | End-to-end median (`gate + extract + consumer`) | `204/204` (`100.0%`) | `$2.2145` of `$12.00` | `docs/RUN15-RESULTS.md` |
| `16` | `2022` Set D (`N = 204`) | `12` (`2022-01`..`12`) | Frozen Run `15` `bf16` LoRA (`73a79aa6…1b63f`) | `0` | `vLLM` `bf16` on H100 (`c = 16`) | Per-request end-to-end median at `c = 16` | `204/204` (`100.0%`) | `$2.081370` of `$6.00` | `docs/RUN16-RESULTS.md` |
| `17` | `2021` Set E (`N = 204`) | `12` (`2021-01`..`12`) | Frozen Run `15` `bf16` LoRA (`73a79aa6…1b63f`) | `0` | `vLLM` `bf16` on H100 (`c = 16`) | Consumer-stage batch-amortized `batch_wall_ms / 132` | `204/204` (`100.0%`) | `$2.003948` of `$6.00` | `docs/RUN17-RESULTS.md` |

### 2.1 Zero-Retraining Generalization Across Four Sealed Years

- `CONFIRMED`: Base model `Qwen/Qwen3.5-4B` rev `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a` with tokenizer SHA-256 `5f9e4d4901a92b997e463c1f46055088b6cca5ca61a6522d1b9f64c4bb81cb42` stayed fixed across Runs `15`, `16`, and `17`.
- `CONFIRMED`: The frozen Run `15` pure `bf16` LoRA (`adapter_model.safetensors` SHA-256 `73a79aa6820775e5503b58c5d00843c7a5bbef906ba7b84af4c0497424b1b63f`, `adapter_config.json` `a081b46d47281762ea114839f9047541532d749331eac5d45c751e534c69c7f7`) passed the `132/132` Set A HF-vs-`vLLM` parity gate in Runs `15`, `16`, and `17`.
- `CONFIRMED`: Without retraining, `GTL-S1(S3+)` scored `204/204` (`100.0%`, 95% Wilson `[98.15%, 100.0%]`) on `2026` Set C, `2022` Set D, and `2021` Set E (`612/612` across the three `S3+` sealed sets, `0` FP, `0` FH, `0` WR).
- `CONFIRMED`: On every sealed year (`2025`, `2026`, `2022`, `2021`), the Lean gate resolved all `72/72` `S+T` defect cases (`36` `S` and `36` `T`) with `0` consumer calls.

### 2.2 Evolution of the H2 Efficiency Bottleneck

Each successive run isolated one efficiency confounder without altering earlier stored verdicts:

- **Run `14b-v2` (Set B, HF eager on L40S):** `GTL-S1` beat `GTL-B` by `+96.43 pp` on stratum `C`. HF eager took `6132.43 ms` median vs `921.54 ms` (`6.65x` slower) and `$0.003069` vs `$0.000316` (`9.71x` costlier). Verdict: `"cannot tell"`. The exploratory `vLLM` appendix (`docs/run14b/RUN14B-V2-H2-VLLM-APPENDIX.md`) stayed secondary.
- **Run `15` (Set C, `vLLM` `c = 1` + `S3+` extraction):** `S3+` prompts and `vLLM` cut `GTL-S1(S3+)` stratum `C` median latency to `134.325 ms` (`90.177 ms` consumer + `42.34 ms` Lean gate + `1.084 ms` extract). Against `GTL-B(S3+)`, latency reached `4.724x` (`< 5x`) and cost was `0.794x`. Against `GTL-B(S0)`, latency passed (`5.812x`), but a quarantined first pass warmed DeepSeek's cache (`99.349%` hit share). That cut `GTL-B(S0)` median cost from `$0.00893672` (cold, `120.946x`) to `$0.00025151` (warm, `3.404x`). Both arms read `"cannot tell"`.
- **Run `16` (Set D, cold single-pass `GTL-B` + `c = 16`):** Cold single-pass `GTL-B` (`0.3741%` cache-hit share on stratum `C` for `GTL-B(S0)`) and amortized GPU cost (`$0.00001466/case`) gave `565.887x` (Primary) and `13.326x` (Secondary) cost ratios. At `c = 16`, per-request consumer median rose from `90.183 ms` (`c = 1`) to `270.177 ms` (`312.118 ms` end-to-end on `C`). Section 6.1 diagnostic batch throughput was `17.887 ms/case` (`gpu_wall_s = 2.3610` over `132` cases). Both latency ratios missed `5x` (`2.578x` and `1.841x`), so both arms read `"cannot tell"`.
- **Run `17` (Set E, consumer-stage batch-amortized `c = 16`):** Run `17` addressed Design Review Engineer's `C1`–`C4` diagnosis (`docs/RUN17-PREREGISTRATION.md` Section 2.2). It aligned time and cost on the consumer-stage batch boundary (`batch_wall_ms / 132`, outside the shared Lean gate). `GTL-S1(S3+)` ran in `2529.283 ms` (`19.161 ms/case`, `$0.00001570/case`). Cold `GTL-B(S3+)` took `23561.853 ms` (`178.499 ms/case`, `$0.00019332/case`), so **Secondary `H2`** is **`supported`** (`9.316x` time, `12.312x` cost, `+14.286 pp`). Cold `GTL-B(S0)` took `7472.606 ms` (`56.611 ms/case`, `$0.00941960/case`). It passed cost (`599.915x`) but failed time (`2.954x < 5.0x`), so **Primary `H2`** stays **`"cannot tell"`**.

---

## 3. Detailed Hypothesis-by-Hypothesis Evidence (H1 to H6)

All six hypotheses follow `docs/RUN14-PREREGISTRATION.md` Section 7 (Bonferroni `alpha = 0.05 / 6 = 0.00833`, right-reason correctness endpoint). Paired 95% intervals in Run `14b-v2` match Newcombe (1998) method 8 (`CONFIRMED` by Verification Engineer; see `docs/run14b/PROFESSOR-RUN14B-V2-WRITEUP.md` Section 1.3). Single-proportion intervals use Wilson (1927) 95% bounds.

### 3.1 Hypothesis H1: DE Gate Catches DE Defects Missed by Unguarded Consumers

- **Source:** `docs/run14b/PROFESSOR-RUN14B-V2-WRITEUP.md` Section 3.6 and `docs/run14b/run14b-v2-setB-full-verdicts.json` (SHA-256 `97e88c7c965495d318f039294493dc60f3fd12507ee98bfa0199b25c9b24bc8a`).
- **Confirmatory Set B (`2025`, pooled `S+T`, `n = 72`):**
  - `GTL-B` vs `G0-B`: `+73.61 pp`, 95% Newcombe method 8 `[+61.33, +82.41]`, exact two-sided McNemar `p = 2.22e-16` (`CONFIRMED`).
  - `GTL-S1` vs `G0-S1`: `+87.50 pp`, 95% Newcombe method 8 `[+76.66, +93.28]`, exact two-sided McNemar `p = 2.17e-19`, cells `(9, 63, 0, 0)` (`CONFIRMED`).
  - Secondary per-stratum (`GTL-B` vs `G0-B`): stratum `S` `+58.33 pp` (`[+39.54, +72.86]`, `p = 9.54e-7`), stratum `T` `+88.89 pp` (`[+71.72, +95.59]`, `p = 4.66e-10`).
  - Secondary per-stratum (`GTL-S1` vs `G0-S1`): stratum `S` `+100.00 pp` (`[+86.36, +100.00]`, `p = 2.91e-11`, cells `0, 36, 0, 0`), stratum `T` `+75.00 pp` (`[+56.26, +86.25]`, `p = 1.49e-8`, cells `9, 27, 0, 0`).
  - Month-cluster sensitivity on Set B `S+T` (`GTL-S1` vs `G0-S1`): bootstrap 95% CI `[+83.33, +93.06]`, cluster-robust 95% CI `[+81.76, +93.24]`. Both exclude zero.
  - Independent gate right-reason catch: `72/72` (`100.0%`) on Set B, Set C, Set D, and Set E (`288/288` cumulative across four sealed years).
- **Verdict:** **`supported`** (`CONFIRMED`). Both primary pairs exceed `0` with `p << 0.00833`.

### 3.2 Hypothesis H2: Guarded System 1 vs System 2 on Stratum C (Accuracy, Safety, and 5x Efficiency)

Runs `14b-v2` through `17` tested `H2` on stratum `C` (`n = 84`) across four disjoint years. Every run passed accuracy and false-publish safety (`0` false publishes in every arm on every set, Newcombe-Wilson FP difference `0.0`, 95% `[-0.0437, +0.0437]`). Efficiency separated the runs.

| Run (Split, `k`) | Arm Contrast | `GTL-S1` vs Comp (`C`, `n=84`) | Accuracy Diff & 95% CI (`98.33%` in `14b-v2`) | Clustered CIs (bootstrap / robust) | Time Ratio (`>= 5x`?) | Cost Ratio (`>= 5x`?) | Stored Verdict |
|---|---|---|---|---|---|---|---|
| `14b-v2` (Set B, `k=12`) | `GTL-S1` vs `GTL-B` | `84/84` vs `3/84` | `+96.43 pp`, 98.33% `[+85.78, +99.01]`, `p = 8.27e-25` | n/a | `0.15x` (`6132.43` vs `921.54 ms`, no) | `0.10x` (`$0.003069` vs `$0.000316`, no) | **"cannot tell"** |
| `15` Primary (Set C, `k=10`) | `GTL-S1(S3+)` vs `GTL-B(S3+)` | `84/84` vs `65/84` (`77.38%`) | `+22.619 pp`, 95% `[+0.1382, +0.3265]` | `[+0.1807, +0.2706]` / `[+0.1798, +0.2726]` | `4.724x` (`134.325` vs `634.549 ms`, no) | `0.794x` (`$0.00007389` vs `$0.0000587`, no) | **"cannot tell"** |
| `15` Secondary (Set C, `k=10`) | `GTL-S1(S3+)` vs `GTL-B(S0)` | `84/84` vs `6/84` (`7.14%`) | `+92.857 pp`, 95% `[+0.8411, +0.9669]` | `[+0.8889, +0.9762]` / `[+0.8814, +0.9758]` | `5.812x` (`134.325` vs `780.675 ms`, yes) | `3.404x` warm (`$0.00007389` vs `$0.00025151`, no) | **"cannot tell"** |
| `16` Primary (Set D, `k=12`) | `GTL-S1(S3+)` vs cold `GTL-B(S0)` | `84/84` vs `8/84` (`9.52%`) | `+90.476 pp`, 95% `[+0.8122, +0.9509]` | `[+0.8214, +0.9762]` / `[+0.8171, +0.9924]` | `2.578x` (`312.118` vs `804.524 ms`, no) | `565.887x` (`$0.00001466` vs `$0.00829427`, yes) | **"cannot tell"** |
| `16` Secondary (Set D, `k=12`) | `GTL-S1(S3+)` vs cold `GTL-B(S3+)` | `84/84` vs `72/84` (`85.71%`) | `+14.286 pp`, 95% `[+0.0693, +0.2333]` | `[+0.0714, +0.2143]` / `[+0.0699, +0.2158]` | `1.841x` (`312.118` vs `574.552 ms`, no) | `13.326x` (`$0.00001466` vs `$0.00019532`, yes) | **"cannot tell"** |
| `17` Primary (Set E, `k=12`) | `GTL-S1(S3+)` vs cold `GTL-B(S0)` | `84/84` vs `8/84` (`9.52%`) | `+90.476 pp`, 95% `[+0.8122, +0.9509]` | `[+0.8333, +0.9762]` / `[+0.8279, +0.9816]` | `2.954x` (`19.161` vs `56.611 ms/case`, no) | `599.915x` (`$0.00001570` vs `$0.00941960`, yes) | **"cannot tell"** |
| `17` Secondary (Set E, `k=12`) | `GTL-S1(S3+)` vs cold `GTL-B(S3+)` | `84/84` vs `72/84` (`85.71%`) | `+14.286 pp`, 95% `[+0.0693, +0.2333]` | `[+0.0595, +0.2262]` / `[+0.0587, +0.2271]` | `9.316x` (`19.161` vs `178.499 ms/case`, yes) | `12.312x` (`$0.00001570` vs `$0.00019332`, yes) | **supported** |

- `CONFIRMED` (Run `17` non-gating diagnostics, `docs/RUN17-RESULTS.md` Section 6.1): `GTL-S1(S3+)` `c = 1` per-request wall latency median is `89.492 ms`. At `c = 16`, consumer median is `287.503 ms` and end-to-end median is `332.178 ms`. Batch-amortized throughput is `19.161 ms/case` (`batch_wall_ms = 2529.283` over `132` cases), and `c = 1` vs `c = 16` agreement is `132/132`.
- `CONFIRMED` (Run `16` Section 6.1 diagnostics, `docs/RUN16-RESULTS.md`): `c = 1` consumer median `90.183 ms`, `c = 16` consumer median `270.177 ms`, `c = 16` amortized throughput `17.887 ms/case` (`gpu_wall_s = 2.3610` over `132` cases), `c = 1` vs `c = 16` agreement `132/132`.
- `OBSERVED` (memorization check): `GTL-S1` shows zero memorization gap on Set B (`42/42` vs `42/42`, `0.00 pp`, method 10 CI `[-8.38, +8.38]`) and Set C (`42/42` vs `42/42`, gap `0`). On Set C, `GTL-B(S3+)` drops to `23/42` (`54.76%`) on memorizable `C` vs `42/42` (`100.0%`) on non-memorizable `C`. Because the `GTL-S1` interval spans zero, the null difference reads `"cannot tell"`.
- **Verdict:** **Secondary `H2` (matched-input `GTL-S1(S3+)` vs cold `GTL-B(S3+)` under Run `17` consumer-stage batch-amortized `c = 16`) is `supported` (`CONFIRMED`, subject to Section 9 governance flags). Primary `H2` (vs cold `GTL-B(S0)`) remains `"cannot tell"` (`CONFIRMED`).**

### 3.3 Hypothesis H3: Low Clean False-Hold Rate for Guarded System 1

- **Source:** `docs/run14b/PROFESSOR-RUN14B-V2-WRITEUP.md` Section 3.6, `docs/RUN15-RESULTS.md` Section 5.1, `docs/RUN16-RESULTS.md` Section 4.1, and `docs/RUN17-RESULTS.md` Section 4.1.
- **Confirmatory Set B (`2025`, `CLEAN`, `n = 48`):** `0/48` false holds (`0.00%`), one-sided 95% Clopper-Pearson upper bound `6.05%` (`<= 9.51%` preregistered threshold) (`CONFIRMED`).
- **Cross-run replication (descriptive, un-preregistered re-checks):** `0/48` on Set C (`2026`), `0/48` on Set D (`2022`), and `0/48` on Set E (`2021`). Across all four sealed sets, `GTL-S1` recorded `0/192` clean false holds. By contrast, `GTL-B(S0)` recorded `48/48` clean false holds on every sealed set (`192/192`). `GTL-B(S3+)` recorded `0/48` clean false holds on Sets C, D, and E.
- **Verdict:** **`supported`** (`CONFIRMED`).

### 3.4 Hypothesis H4: Pre-Analytics Gate Location Beats Analytics-Layer Lean

- **Source:** `docs/run14b/PROFESSOR-RUN14B-V2-WRITEUP.md` Section 3.1a and Section 3.6.
- **Confirmatory Set B (`2025`, pooled `S+T`, `n = 72`):**
  - Primary (`GTL-B` vs `AL-B`): `72/72` (`100.0%`) vs `16/72` (`22.22%`, `14/36` on `S` and `2/36` on `T`). Difference `+77.78 pp`, 95% Newcombe method 8 `[+65.79, +85.83]`, exact two-sided McNemar `p = 2.78e-17` (`CONFIRMED`).
  - Secondary (`GTL-S1` vs `AL-B`): `+77.78 pp`, 95% Newcombe method 8 `[+65.79, +85.83]`, exact two-sided McNemar `p = 2.78e-17` (`CONFIRMED`).
- **Not re-run in Runs `15`–`17`:** `AL-B` was not included in Runs `15`, `16`, or `17`. The Set B verdict carries forward.
- **Verdict:** **`supported`** (`CONFIRMED` on Set B).

### 3.5 Hypothesis H5: Guarded Split Beats Unguarded System 1 and Unguarded System 2 End to End

- **Source:** `docs/run14b/PROFESSOR-RUN14B-V2-WRITEUP.md` Section 3.3 and Section 3.6.
- **Confirmatory Set B (`2025`, pooled `S+T+C`, `n = 156`):**
  - `GTL-S1` vs `G0-S1`: `156/156` vs `93/156`. Difference `+40.38 pp`, 95% Newcombe method 8 `[+32.62, +48.23]`, exact two-sided McNemar `p = 2.17e-19`, cells `(93, 63, 0, 0)` (`CONFIRMED`).
  - `GTL-S1` vs `G0-B`: `156/156` vs `22/156`. Difference `+85.90 pp`, 95% Newcombe method 8 `[+79.13, +90.50]`, exact two-sided McNemar `p = 9.18e-41` (`CONFIRMED`).
  - Stratum `C` sub-check (`n = 84`): `GTL-S1` vs `G0-B` is `+96.43 pp` (95% `[+88.67, +98.78]`), while `GTL-S1` vs `G0-S1` is `0.00 pp` (95% `[-4.37, +4.37]`, `p = 1.0`, `"cannot tell"` parity on `C` because `G0-S1` already catches `84/84` on `C` while failing `63/72` on `S+T`).
- **Not re-run in Runs `15`–`17`:** `G0-S1` and `G0-B` were not re-run in Runs `15`–`17`. The Set B verdict carries forward.
- **Verdict:** **`supported`** (`CONFIRMED` on Set B; stratum `C` `GTL-S1` vs `G0-S1` parity stays `"cannot tell"`).

### 3.6 Hypothesis H6: Formal-Ledger Verification Check (TLC and Lean Invariants)

- **Source:** `docs/run14b/PROFESSOR-RUN14B-V2-WRITEUP.md` Section 3.6, `docs/RUN15-RESULTS.md` Section 5.2, `docs/RUN16-RESULTS.md` Section 3.3, and `docs/RUN17-RESULTS.md` Section 3.3.
- **Run `14b-v2`:** `8/8` offline TLC and Lean formal-ledger items `true`, `612` guarded S1 replicates checked (`CONFIRMED`).
- **Runs `15`–`17` live/pre-unseal verifiers:** Run `15` recorded `0` errors in `612` rows (`pilot.run15.verifier.verify_live_guarded_row` on `GTL-S1(S3+)` and `GTL-B(S3+)`, Run 14 guarded invariants on `GTL-B(S0)`). Run `16` passed `pilot.run16.verifier` pre-unseal on `3 x 204` rows plus amortized GPU cost and cold-pass ledger. Run `17` passed `pilot.run17.verifier` pre-unseal on `3 x 204` rows, `3` consumer-stage batch records, and cold-pass ledger.
- **Methodological boundary:** Per `docs/RUN14-PREREGISTRATION.md` Section 7 (`N1`), `H6` is a formal-ledger verification check, not independent defect-catch evidence.
- **Verdict:** **`supported`** (`CONFIRMED`).

---

## 4. Artifact Integrity and Spend Summary

`CONFIRMED`: Every committed run directory carries a `SHA256SUMS` file and zero sealed ground-truth rows.

| Run | Key Committed Artifact | SHA-256 | Live Spend (Cap) |
|---|---|---|---|
| `14b-v2` | `docs/run14b/PROFESSOR-RUN14B-V2-WRITEUP.md` | `759df9846d8fe1b237f55fba6f10b1ab4a651abf13691bafa797c02eb8efc59c` | `$24.641608` (`$30.00`; `$25.87` with vLLM appendix) |
| `14b-v2` | `docs/run14b/run14b-v2-setB-full-verdicts.json` | `97e88c7c965495d318f039294493dc60f3fd12507ee98bfa0199b25c9b24bc8a` | included above |
| `15` | `docs/run15/run15-setC_confirmatory_report.json` | `a6b970314cdd1d59b34dabed32ee34d04ef8f129d3d85a8d8fb8e1f30bc43ceb` | `$2.2145` (`$12.00`) |
| `16` | `docs/run16/setD_confirmatory_report.json` | `26ea29c826c5e430b72e8f2395060608d7c582844ebba71d1e724be4a654c43d` | `$2.081370` (`$6.00`) |
| `17` | `docs/run17/setE_confirmatory_report.json` | `36bcf609db6ea6563cc58e14e0014b718fa56e0353b69df16e08615d637382ee` | `$2.003948` (`$6.00`) |

Preregistration hashes: Run `15` `docs/RUN15-PREREGISTRATION.md` (`66dbc663fcb6d8f4eca1c3c13f6f61d9942bf7fdc30f8753e3bbe7e09a1793e4`), Run `16` `docs/RUN16-PREREGISTRATION.md` (`ebc8397cb39f203a1a163f4465495766c9a499fd7b746665371a0cdbaf763bfe`), Run `17` `docs/RUN17-PREREGISTRATION.md` (`da3db2fecf62d705688917cbc0856b5e98673cbeb102069250cbde064ca3fcec`).

`CONFIRMED`: Nebius teardown left `0` instances and `0` disks after every run. Total live spend across Runs `14b-v2` (with vLLM appendix) through `17` is `$32.17` (`$25.87 + $2.2145 + $2.081370 + $2.003948 = $32.169818`).

---

## 9. Governance, Methodological Limitations, and Shannon Cut

### 9.1 Run 17 Preregistration Draft Status and Post-Hoc Metric Risk

Two governance facts from `docs/RUN17-RESULTS.md` (Section 2.3 and Section 9) and `docs/RUN17-PREREGISTRATION.md` (Header and Section 2.3) must be stated plainly beside the Run `17` Secondary `H2` `supported` verdict:

- **Unfrozen preregistration header (`OBSERVED`):** `docs/RUN17-PREREGISTRATION.md` still reads `"Status: DRAFT. This preregistration is not locked."` Section 4.2 of that draft left Set E metadata hashes `OPEN`. `docs/RUN17-RESULTS.md` Section 2 records the observed Set E hashes after execution without editing the preregistration.
- **Post-hoc metric-shopping risk (`OBSERVED`):** Run `17` changed the `H2` time metric to consumer-stage batch-amortized time (`batch_wall_ms / 132`) after two `"cannot tell"` outcomes. The architecture review rated this post-hoc metric-shopping risk as **`3 yellow`**. Run `17` limited this risk in three ways (`docs/RUN17-PREREGISTRATION.md` Section 2.3). It used a fresh unseen `2021` split (Set E) and cited Run `15` and Run `16` verbatim. It also targeted a pre-run lock, though the header stayed `DRAFT`.
- **Why Primary `H2` stayed `"cannot tell"` while Secondary `H2` passed (`CONFIRMED`):** Under batch-amortized `c = 16`, `GTL-S1(S3+)` ran in `2529.283 ms` (`19.161 ms/case`). Cold `GTL-B(S3+)` (matched `S3+` input) took `23561.853 ms` (`178.499 ms/case`, ratio `9.316x >= 5.0x`). Cold `GTL-B(S0)` (raw-CSV input) returned faster in wall time (`7472.606 ms`, `56.611 ms/case`, ratio `2.954x < 5.0x`) despite costing `599.915x` more (`$0.00941960` vs `$0.00001570`), likely because `GTL-B(S0)` defaulted to short wrong-reason holds (`48` false holds on `CLEAN` and `76` wrong-reason holds on `C`).
- **Single-request latency floor (`CONFIRMED`):** At `c = 1`, `GTL-S1(S3+)` per-request consumer median latency stays near `89.492 ms` (Run `17`), `90.183 ms` (Run `16`), and `90.177 ms` (Run `15`). Adding the shared sequential Lean gate (~`42.34 ms` median on Set C) gives ~`134 ms` end-to-end per request. So the `>= 5x` speed gain holds for **batch-amortized consumer throughput** against matched-input `GTL-B(S3+)`, not for single-request end-to-end latency.

### 9.2 Additional Recorded Discrepancies

- `DISPUTED` (Run `14b-v2`): The Set B JSON `interval_note` labels paired intervals as Newcombe method 10, whereas Verification Engineer confirmed paired intervals are Newcombe (1998) method 8. Stored rounded values agree.
- `DISPUTED` (Run `14b-v2`): The Set B B-arm ledger cost (`$4.091608`) disagrees with the DeepSeek balance drop (`$2.03`), and call counts differ (`1224` vs `1171`).
- `OBSERVED` (Run `15`): The quarantined first DeepSeek pass warmed the prompt cache for `GTL-B(S0)` (`99.349%` cache-hit share). Runs `16` and `17` resolved this with cold single-pass ledgers (`< 0.5%` cache-hit share on `GTL-B(S0)`).
- `OBSERVED` (Run `15`): `PA-Y1` remains an open non-blocking note on gate `S3+` hash recomputation inside `verify_live_guarded_row`.

### 9.3 The Shannon Cut: Information, Noise, and Residual Unknowns

- **Information (changes the decision):**
  - The pre-analytics Lean gate (`H1`, `H4`, `H5`, `H6`) eliminates `100%` of `S` and `T` defects (`288/288` across four sealed years) with `0` consumer calls and beats analytics-layer Lean by `+77.78 pp` (`95% [+65.79, +85.83]`).
  - The frozen Run `15` `4B` `bf16` LoRA generalizes zero-shot across three unseen years (`2026`, `2022`, `2021`) at `100.0%` accuracy (`612/612`, `0` FP/FH/WR). It beats matched-input cold `deepseek-flash` by `+14.286 pp` to `+22.619 pp` and raw-CSV cold `deepseek-flash` by `+90.476 pp` to `+92.857 pp`.
  - Cost separation is large and stable under cold-cache accounting: `12.312x`–`13.326x` cheaper than matched-input `GTL-B(S3+)` and `565.887x`–`599.915x` cheaper than raw-CSV `GTL-B(S0)`.
- **Noise and measurement boundary:**
  - Per-request latency at `c = 16` (`270`–`288 ms` consumer median) vs batch-amortized throughput (`17.887`–`19.161 ms/case`) measures queueing vs capacity, not model quality.
  - Year-drift contrasts (`0.00 pp` between Sets A and B, CIs spanning zero) and `GTL-S1` memorization gaps (`0.00 pp`, CI `[-8.38, +8.38]`) are low-power nulls and read `"cannot tell"`.
- **What remains unknown (`OPEN`):**
  - A fresh out-of-time replication of Secondary `H2` under a **locked** (non-`DRAFT`) preregistration before execution.
  - Whether Primary `H2` against cold `GTL-B(S0)` can reach `>= 5.0x` on time (`2.954x` in Run `17`). Single-request latency also faces the ~`42 ms` Lean gate floor and ~`89 ms` `c = 1` `vLLM` floor.
  - Generalization outside NYC TLC taxi data and outside the seven-day/monthly metric schema.
  - Direct Run `14a` vs `14b` comparison on Set B (`OPEN`, unrun).

---

## 10. Judgment Loop Return

- **Intake:** In scope (`MPE-RUN14B-17-SYNTHESIS`, Russell `t2481u`, read-only scholarly synthesis).
- **Verdict:** **`held`** (with transparent Section 9 governance flags).
- **Held:** All six hypotheses (`H1`–`H6`) verified verbatim against committed repo artifacts at `da16df0326aee5a0a36c65849215b184e41be151`. `H1`, `H3`, `H4`, `H5`, `H6` are `supported` (Set B). Secondary `H2` is `supported` in Run `17` under batch-amortized `c = 16`. Primary `H2` is `"cannot tell"` across Runs `14b-v2`–`17`.
- **Follow-ups for the benchmark orchestrator and Russell:**
  - Package this synthesis with the `README.md` `H1`–`H6` summary into a clean PR for Solutions Architecture review and Delivery hop.
  - To close the `DRAFT` header and `3 yellow` post-hoc risk on Secondary `H2`, lock a preregistration before any fresh replication (for example `2020` TLC).
  - Keep `Primary H2` reported as `"cannot tell"` unless a future run clears the `5.0x` time bar against cold `GTL-B(S0)`.
