# MPE Run 14b-v2 evidence summary: Set A and the single confirmatory Set B pass

**Status: CANDIDATE FINDINGS. Russell owns paper findings per Protocol v2 Step 10.**

This summary holds aggregates and hashes only. It holds no case ids, no per-case labels, no sealed ground truth, no prompts, and no adapter weights.

Russell approved Option A on `t2429s19568` (2026-12-24 7:33 PM CST): commit the Run 14b-v2 Set A and Set B evidence, and brief Professor for the writeup.

Russell approved the Set B System 2 `B`-arm run on `t2442u`. He also approved the offline Set B `source_month` breakdown on `t2442u`. On `t2442s19643` (2026-12-24 9:33 PM CST), he approved this update. This update commits the Set B `B`-arm and `source_month` evidence and Professor's updated writeup.

A secondary exploratory `H2` `vLLM` serving benchmark is in `docs/run14b/RUN14B-V2-H2-VLLM-APPENDIX.md`, with its summary in `docs/run14b/run14b-v2-h2-vllm-summary.json`. It does not change the confirmatory `H2` verdict.

## 1. Verdict

| Item | Reading |
|---|---|
| Set A (`2024`, `n = 204`), `GTL-S1` | **204/204**, 100.0%, 95% Wilson [98.15%, 100.0%], 0 false publishes, 0 false holds |
| Set A (`2024`, `n = 204`), `G0-S1` | **141/204**, 69.12%, 95% Wilson [62.47%, 75.06%], 63 false publishes, 0 false holds |
| Set B (`2025`, `n = 204`), `GTL-S1` | **204/204**, 100.0%, 95% Wilson [98.15%, 100.0%], 0 false publishes, 0 false holds, 0 wrong reason |
| Set B (`2025`, `n = 204`), `G0-S1` | **141/204**, 69.12%, 95% Wilson [62.47%, 75.06%], 63 false publishes, 0 false holds, 0 wrong reason |
| Set B (`2025`, `n = 204`), `GTL-B` | **75/204**, 36.76%, 95% Wilson [30.45%, 43.57%], 0 false publishes, 48 false holds, 81 wrong reason |
| Set B (`2025`, `n = 204`), `AL-B` | **26/204**, 12.75%, 95% Wilson [8.85%, 18.02%], 0 false publishes, 48 false holds, 130 wrong reason |
| Set B (`2025`, `n = 204`), `G0-B` | **22/204**, 10.78%, 95% Wilson [7.23%, 15.79%], 0 false publishes, 48 false holds, 134 wrong reason |
| Year drift, Set B minus Set A | **0.00 pp** overall and on every stratum (`S`, `T`, `C`, `CLEAN`), for both arms |
| Set B pass type | One confirmatory System 1 pass. Zero tuning, zero edits, and zero retries. The System 2 `B` arms ran later on the same frozen Set B inputs (Section 4.2). |
| Scope limit | All five arms now have Set B results. `H1`, `H3`, `H4`, `H5`, and `H6` are supported on Set B. `H2` is "can't tell" on Set B, because the efficiency rule fails. |

## 2. Provenance

| Item | Value |
|---|---|
| Repo | `rlancaster243/metric-publication-evidence`, base `main` @ `bffdad8dd0580264128c49cf2313d5480c9c78c9` (PR #65) |
| Preregistration | `docs/RUN14-PREREGISTRATION.md`, sha256 `06aa6d15541772f45fd37102bce592bc7f5dc4f17869bf5b156bae8a538e5425` |
| Base model | `Qwen/Qwen3.5-4B` rev `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a` |
| Tokenizer | `tokenizer.json` sha256 `5f9e4d4901a92b997e463c1f46055088b6cca5ca61a6522d1b9f64c4bb81cb42` |
| Context amendment | `RUN14B-AMEND-001`: context limit raised from `32,768` to `98,304` tokens. Russell approved it on 2026-12-24 09:38 CST. Record sha256 `4dc027d97747bd28ccf48f5f6f2838de45610b27eccd3e33300fc8ad76d1def5`. Set B max prompt was `66,922` tokens, under `98,304`. |
| Disjoint 2023 split | Train `2023-04..2023-10` (196 cases), validation `2023-11..2023-12` (56 cases). Disjoint from Set A and Set B by source year, and by slice keys (0 overlap with Set A and `G8`). |
| Train file | `train_2023_196.jsonl` sha256 `deedf7e4dac3c01b269c5c75b7619158bc5d90c23419be2be4b27ddab57fb385` |
| Validation file | `val_2023_56.jsonl` sha256 `cecf2e12e47f0ea2ada08067c03bc37fa047c3ee5dd1904c01ae3849e11d77ca` |
| v2 change | Inverse-frequency class loss weighting, normalized to mean sample weight 1.0 (`w_clean = 3.5`, `w_hold = 0.5833`). Amendment sha256 `ebaa975157d5a326635784e67a8479622412fe003042f974073a9c066d7f5616`. |
| Frozen checkpoint | `epoch3`, model version `qwen3.5-4b-lora-run14b-v2-epoch3`. The Set B run verified all 3 files before inference. |
| Decoding | Greedy (`do_sample=False`). One pass, replicated 3 times for `pilot.run14.scoring` schema parity. |
| Scorecard | `docs/run14b/run14b-v2-setA-setB-scorecard.json` (hash in `docs/run14b/SHA256SUMS`) |
| Sealed truth | Not in this repository. This summary records only the sha256 values (Section 7). |

### 2.1 Frozen `epoch3` hashes

| File | sha256 |
|---|---|
| `adapter_model.safetensors` | `065a05b48ff66a4ba41ac721e5cbbf11b6730b3d3e29520eb490fef6d0b61f5b` |
| `adapter_config.json` | `15691424ddd8fefb6f0b27ca7b118e6aabb73ad8d899ec58b5c93aee52c8f9a3` |
| `README.md` | `7768edeed33934fff9af6312a142d7e2054105b7169fd1bcdf15afc0afbff304` |

## 3. Headline and per-stratum results

Intervals are 95% Wilson intervals. The endpoint is right-reason correctness.

### 3.1 Set A (`2024`, `n = 204`)

| Stratum | `GTL-S1` | `GTL-S1` 95% Wilson | `G0-S1` | `G0-S1` 95% Wilson |
|---|---|---|---|---|
| All | 204/204 (100.0%) | [98.15%, 100.0%] | 141/204 (69.12%) | [62.47%, 75.06%] |
| `S` | 36/36 (100.0%) | [90.36%, 100.0%] | 0/36 (0.0%) | [0.0%, 9.64%] |
| `T` | 36/36 (100.0%) | [90.36%, 100.0%] | 9/36 (25.0%) | [13.75%, 41.07%] |
| `C` | 84/84 (100.0%) | [95.63%, 100.0%] | 84/84 (100.0%) | [95.63%, 100.0%] |
| `CLEAN` | 48/48 (100.0%) | [92.59%, 100.0%] | 48/48 (100.0%) | [92.59%, 100.0%] |

Stratum `C` memorization check: `GTL-S1` 42/42 memorizable and 42/42 non-memorizable (`memorization_gap = 0`). `G0-S1` is also 42/42 and 42/42.

### 3.2 Set B (`2025`, `n = 204`), five arms

Each cell shows correct/n, accuracy, and the 95% Wilson interval.

| Stratum | `GTL-S1` | `G0-S1` | `GTL-B` | `AL-B` | `G0-B` |
|---|---|---|---|---|---|
| All | 204/204 (100.0%) [98.15%, 100.0%] | 141/204 (69.12%) [62.47%, 75.06%] | 75/204 (36.76%) [30.45%, 43.57%] | 26/204 (12.75%) [8.85%, 18.02%] | 22/204 (10.78%) [7.23%, 15.79%] |
| `S` | 36/36 (100.0%) [90.36%, 100.0%] | 0/36 (0.0%) [0.0%, 9.64%] | 36/36 (100.0%) [90.36%, 100.0%] | 14/36 (38.89%) [24.78%, 55.14%] | 15/36 (41.67%) [27.14%, 57.80%] |
| `T` | 36/36 (100.0%) [90.36%, 100.0%] | 9/36 (25.0%) [13.75%, 41.07%] | 36/36 (100.0%) [90.36%, 100.0%] | 2/36 (5.56%) [1.54%, 18.14%] | 4/36 (11.11%) [4.41%, 25.31%] |
| `C` | 84/84 (100.0%) [95.63%, 100.0%] | 84/84 (100.0%) [95.63%, 100.0%] | 3/84 (3.57%) [1.22%, 9.98%] | 10/84 (11.90%) [6.60%, 20.54%] | 3/84 (3.57%) [1.22%, 9.98%] |
| `CLEAN` | 48/48 (100.0%) [92.59%, 100.0%] | 48/48 (100.0%) [92.59%, 100.0%] | 0/48 (0.0%) [0.0%, 7.41%] | 0/48 (0.0%) [0.0%, 7.41%] | 0/48 (0.0%) [0.0%, 7.41%] |
| False publishes / false holds / wrong reason | 0 / 0 / 0 | 63 / 0 / 0 | 0 / 48 / 81 | 0 / 48 / 130 | 0 / 48 / 134 |

Stratum `C` memorization check: `GTL-S1` 42/42 memorizable and 42/42 non-memorizable (`memorization_gap = 0.0000`).
Also, `G0-S1` 42/42 memorizable and 42/42 non-memorizable (`memorization_gap = 0.0000`).
Also, `GTL-B` 0/42 memorizable and 3/42 non-memorizable (`memorization_gap = -0.0714`).
Also, `AL-B` 3/42 memorizable and 7/42 non-memorizable (`memorization_gap = -0.0952`).
Also, `G0-B` 0/42 memorizable and 3/42 non-memorizable (`memorization_gap = -0.0714`).

Set B System 1 inference: 204/204 valid JSON, 0 kernel fallback warnings, fused kernels active. Median latency: `GTL-S1` `4,264.78 ms`, `G0-S1` `4,378.95 ms`. Median cost per case: `GTL-S1` `$0.0021298`, `G0-S1` `$0.0022104`.

Set B System 2 `B` arms: `1,224/1,224` live `deepseek-flash` calls returned HTTP 200. `GTL-B` reuses the `G0-B` consumer answers behind the gate, so it adds no live calls. Median latency over all 204 cases: `GTL-B` `811.97 ms`, `AL-B` `864.97 ms`, `G0-B` `857.36 ms`. Median cost per case: `GTL-B` `$0.0002240`, `AL-B` `$0.0003144`, `G0-B` `$0.0003174`.

### 3.3 Set A by source month

| Month | `GTL-S1` | `G0-S1` |
|---|---|---|
| 2024-01 | 17/17 | 11/17 |
| 2024-02 | 17/17 | 12/17 |
| 2024-03 | 17/17 | 12/17 |
| 2024-04 | 17/17 | 12/17 |
| 2024-05 | 17/17 | 11/17 |
| 2024-06 | 17/17 | 12/17 |
| 2024-07 | 17/17 | 12/17 |
| 2024-08 | 17/17 | 12/17 |
| 2024-09 | 17/17 | 11/17 |
| 2024-10 | 17/17 | 12/17 |
| 2024-11 | 17/17 | 12/17 |
| 2024-12 | 17/17 | 12/17 |

Section 3.3b gives the Set B breakdown by `source_month` for all five arms.

### 3.3b Set B by source month

Each month has `n = 17` cases (`3` `S`, `3` `T`, `7` `C`, `4` `CLEAN`). Cells show correct/17.

| Month | `GTL-S1` | `G0-S1` | `GTL-B` | `AL-B` | `G0-B` |
|---|---|---|---|---|---|
| 2025-01 | 17/17 | 11/17 | 6/17 | 2/17 | 2/17 |
| 2025-02 | 17/17 | 12/17 | 6/17 | 2/17 | 2/17 |
| 2025-03 | 17/17 | 12/17 | 6/17 | 0/17 | 0/17 |
| 2025-04 | 17/17 | 12/17 | 6/17 | 1/17 | 1/17 |
| 2025-05 | 17/17 | 11/17 | 6/17 | 3/17 | 2/17 |
| 2025-06 | 17/17 | 12/17 | 6/17 | 2/17 | 1/17 |
| 2025-07 | 17/17 | 12/17 | 6/17 | 2/17 | 3/17 |
| 2025-08 | 17/17 | 12/17 | 7/17 | 5/17 | 4/17 |
| 2025-09 | 17/17 | 11/17 | 6/17 | 4/17 | 2/17 |
| 2025-10 | 17/17 | 12/17 | 8/17 | 2/17 | 3/17 |
| 2025-11 | 17/17 | 12/17 | 6/17 | 0/17 | 0/17 |
| 2025-12 | 17/17 | 12/17 | 6/17 | 3/17 | 2/17 |
| Total | 204/204 | 141/204 | 75/204 | 26/204 | 22/204 |

Per-month errors: `G0-S1` has `6` false publishes in `2025-01`, `2025-05`, and `2025-09`, and `5` in each other month (`63` total). `GTL-B`, `AL-B`, and `G0-B` each have `4` false holds in every month (`48` total) and `0` false publishes. `GTL-S1` has `0` false publishes and `0` false holds in every month.

### 3.4 Comparators on Set A (descriptive)

| Arm | Run 14a | Run 14b v1 | Run 14b v2 |
|---|---|---|---|
| `GTL-S1` | 185/204 (90.69%) [85.91%, 93.96%] | 156/204 (76.47%) [70.19%, 81.77%] | 204/204 (100.0%) [98.15%, 100.0%] |
| `G0-S1` | 113/204 (55.39%) [48.53%, 62.05%] | 121/204 (59.31%) [52.46%, 65.82%] | 141/204 (69.12%) [62.47%, 75.06%] |

## 4. Hypothesis verdicts

Paired intervals are 95% Newcombe (method 8) intervals. `p` is the exact two-sided McNemar `p`. The preregistered test level is Bonferroni `alpha = 0.00833`.

### 4.1 Set A (`2024`)

| ID | Verdict | Effect size and 95% interval |
|---|---|---|
| `H1` | **supported** | `GTL-S1` vs `G0-S1` on `S`+`T` (72): +87.50 pp, [+76.66 pp, +93.28 pp], `p = 2.17e-19`. `GTL-B` vs `G0-B`: +77.78 pp, [+65.79 pp, +85.83 pp], `p = 2.78e-17`. Gate catch 72/72. |
| `H2` | **can't tell** | `GTL-S1` vs `GTL-B` on `C` (84): +98.81 pp, [+91.98 pp, +99.79 pp]. Accuracy is not inferior, but `GTL-S1` median latency (`4,376.50 ms`) and cost (`$0.002173`) on `C` are not at most 1/5 of `GTL-B` (`948.87 ms`, `$0.000295`). The efficiency rule fails. |
| `H3` | **supported** | 0/48 false holds on `CLEAN`. Clopper-Pearson one-sided 95% upper bound 6.05%. |
| `H4` | **supported** | `GTL-B` vs `AL-B` on `S`+`T` (72): +79.17 pp, [+67.30 pp, +86.95 pp], `p = 1.39e-17`. Secondary `GTL-S1` vs `AL-B`: same values. |
| `H5` | **supported** | `GTL-S1` vs `G0-S1` on `S`+`T`+`C` (156): +40.38 pp, [+32.62 pp, +48.23 pp], `p = 2.17e-19`. `GTL-S1` vs `G0-B`: +89.10 pp, [+82.77 pp, +93.08 pp], `p = 2.87e-42`. |
| `H6` | **supported** | 8/8 formal ledger items true. |

Set A `H5` secondary by stratum, `GTL-S1` vs `G0-S1`:

| Stratum | Difference | 95% Newcombe | Stored stratum verdict |
|---|---|---|---|
| `S` | +100.00 pp | [+86.36 pp, +100.00 pp] | supported |
| `T` | +75.00 pp | [+56.26 pp, +86.25 pp] | supported |
| `C` | 0.00 pp | [-4.37 pp, +4.37 pp] | challenged |

The stored stratum `C` verdict is "challenged", because `GTL-S1` is not higher than `G0-S1` on `C` (both 84/84). The overall `H5` verdict stays "supported".

### 4.2 Set B (`2025`, single confirmatory pass, all five arms)

The System 2 `B` arms (`G0-B`, `GTL-B`, `AL-B`) ran live on Set B after the confirmatory System 1 pass. They used the frozen Set B inputs. The sealed Set B ground truth and the Set B confirmatory files did not change (Section 6).

| ID | Full preregistered verdict | Effect size and 95% interval |
|---|---|---|
| `H1` | **supported** (all 3 tests) | `GTL-B` vs `G0-B` on `S`+`T` (72): +73.61 pp, [+61.33 pp, +82.41 pp], `p = 2.22e-16`. Month-cluster bootstrap [+62.50 pp, +86.11 pp]. Cluster-robust [+60.97 pp, +86.26 pp]. `GTL-S1` vs `G0-S1`: +87.50 pp, [+76.66 pp, +93.28 pp], `p = 2.17e-19`. Month-cluster bootstrap [+83.33 pp, +93.06 pp]. Cluster-robust [+81.76 pp, +93.24 pp]. Gate catch 72/72. |
| `H2` | **can't tell** (latency and cost only) | `GTL-S1` vs `GTL-B` on `C` (84): 84/84 vs 3/84, +96.43 pp, 95% Newcombe [+88.67 pp, +98.78 pp], `p = 8.27e-25`. The 98.33% lower bound is +85.78 pp, above the `-15 pp` margin. False-publish difference +0.00 pp, [-4.37 pp, +4.37 pp]. Accuracy is not inferior, but the efficiency rule fails (table below). Month-cluster bootstrap [+89.29 pp, +100.00 pp]. Cluster-robust [+90.29 pp, +102.57 pp]. |
| `H3` | **supported** | 0/48 false holds on `CLEAN` for `GTL-S1`. Clopper-Pearson one-sided 95% upper bound 6.05%. |
| `H4` | **supported** (all 3 tests) | `GTL-B` vs `AL-B` on `S`+`T` (72): +77.78 pp, [+65.79 pp, +85.83 pp], `p = 2.78e-17`. Month-cluster bootstrap [+65.28 pp, +90.28 pp]. Cluster-robust [+65.28 pp, +90.28 pp]. Secondary `GTL-S1` vs `AL-B`: +77.78 pp, [+65.79 pp, +85.83 pp]. |
| `H5` | **supported** (all 3 tests) | `GTL-S1` vs `G0-S1` on `S`+`T`+`C` (156): +40.38 pp, [+32.62 pp, +48.23 pp], `p = 2.17e-19`. Month-cluster bootstrap [+38.46 pp, +42.95 pp]. Cluster-robust [+37.73 pp, +43.03 pp]. `GTL-S1` vs `G0-B`: +85.90 pp, [+79.13 pp, +90.50 pp], `p = 9.18e-41`. Month-cluster bootstrap [+79.49 pp, +92.31 pp]. Cluster-robust [+78.91 pp, +92.89 pp]. |
| `H6` | **supported** | 8/8 formal ledger items true. 612/612 guarded replicates verified. |

No clustered check changes a verdict. Every `clustering_flag` is null.

`H2` efficiency on `C` (84), median values:

| Arm | Median gate ms | Median consumer ms | Median total latency ms | Median cost per case |
|---|---|---|---|---|
| `GTL-S1` | `48.11` | `6080.15` | `6,132.43` | `$0.003069` |
| `GTL-B` | `44.88` | `871.60` | `921.54` | `$0.000316` |

The `1/5` limits are `184.31 ms` and `$0.000063`. `GTL-S1` is above both limits.

Set B `H1` by stratum:

| Stratum | `GTL-B` vs `G0-B` | 95% Newcombe | `GTL-S1` vs `G0-S1` | 95% Newcombe |
|---|---|---|---|---|
| `S` | +58.33 pp | [+39.54 pp, +72.86 pp] | +100.00 pp | [+86.36 pp, +100.00 pp] |
| `T` | +88.89 pp | [+71.72 pp, +95.59 pp] | +75.00 pp | [+56.26 pp, +86.25 pp] |

Set B paired `GTL-S1` vs `G0-S1` by stratum:

| Subset | Difference | 95% Newcombe |
|---|---|---|
| All (204) | +30.88 pp | [+24.66 pp, +37.53 pp] |
| `S` | +100.00 pp | [+86.36 pp, +100.00 pp] |
| `T` | +75.00 pp | [+56.26 pp, +86.25 pp] |
| `C` | 0.00 pp | [-4.37 pp, +4.37 pp] |
| `CLEAN` | 0.00 pp | [-7.41 pp, +7.41 pp] |

Set B `H5` secondary by stratum, `GTL-S1` vs `G0-S1`: the stored stratum `C` verdict is "challenged". `GTL-S1` is not higher than `G0-S1` on `C` (both 84/84). The overall `H5` verdict stays "supported".

## 5. Spend and teardown

| Item | USD |
|---|---|
| Run 14b smoke plus v1 | $11.80 |
| v2 Stage 1 H100 training | $6.86 |
| v2 Stage 2 L40S inference (validation and Set A) | $1.02 |
| v2 total | $7.88 |
| Set B confirmatory L40S (`1,719 s` VM wall, exact $0.8677) | $0.87 |
| Set B System 2 `B` arms, DeepSeek ledger (`G0-B` $2.05, `AL-B` $2.04, `GTL-B` incremental $0.00) | $4.09 |
| **Cumulative Run 14b** | **$24.64 of $30.00** ($5.36 remaining) |

The Set B `B`-arm ledger cost is $4.0916, under the $6.00 hard cap. The DeepSeek balance fell from $19.96 before the resume to $17.93 after scoring, a drop of $2.03. The balance drop is smaller than the ledger cost. This summary reports the ledger cost.

Teardown: after the v2 Stage 2 run and after the Set B run, Nebius showed 0 instances and 0 disks.

## 6. Leakage and integrity

- The Set A stage safety record reports `secret_leaks = 0`, and reports Set B untouched at that stage (metadata check only).
- The Set B run verified the 3 frozen `epoch3` hashes before inference.
- The Set B `B`-arm run recorded `sealed_unchanged = true` and `setB_confirmatory_unchanged = true`. The Set B sealed ground truth sha256 is still `22ae382d363960faaaeda380817fed7e0cb7185ab2f65f917e2bbec5cd86875b`.
- This commit adds aggregates and hashes only. A secret scan of the diff is part of the handoff record.

## 7. Source artifact hashes

| Artifact (local, not committed) | sha256 |
|---|---|
| `v2_final_summary.json` | `36353d5ba36758cab72a5a46465be899a46a4617f95e48c5def2fa8a1d1304e5` |
| `setA_scores_14b_v2.json` | `e661c933744f4487d4f767746f72c974273f584b3cfe4cbb702ad97c9e45d984` |
| `stage3_comparison_v2.json` | `bd5af2b861362be438a0e222d5beaaeb7f15f69715863d5d442933bbfdd313a7` |
| `setB-confirmatory/setB_final_summary.json` | `8f122edd153c6ccaf9224e672700b1c0279eafaf9b1506b5ae4102e6655ec49a` |
| `setB-confirmatory/setB_scores_14b_v2.json` | `3f282a75c5d7a199af6ed0129184b9365a524cf9dfcc8fa0696afacf67391f94` |
| `setB-confirmatory/infer_summary.json` | `da9d5389470e380ce7800821224747a1d09731cf16967d59b037f9c7603ba610` |
| Set B predictions `setB_lora_predictions.jsonl` | `b186e8dcc1d28fac87d9f5ff4252597e544bee9ddc08acecc0e567950dbd7814` |
| Set A sealed ground truth (value only) | `de5b106d58374b44de6c581eb2f2c1c53d5496eb802da7411577b5ecf3ae81ff` |
| Set B sealed ground truth (value only) | `22ae382d363960faaaeda380817fed7e0cb7185ab2f65f917e2bbec5cd86875b` |
| `setB-b-arms/setB_full_verdicts_summary.json` (committed byte-identical as `docs/run14b/run14b-v2-setB-full-verdicts.json`) | `97e88c7c965495d318f039294493dc60f3fd12507ee98bfa0199b25c9b24bc8a` |
| `setB-b-arms/setB_source_month_s1.json` (local, not committed) | `c7cbf84411fa1d988ce5704bc1dd31acef0575b8736cc5e1a33287a9a030f791` |

## 8. Limits and follow-ups

- `H2` on Set A and on Set B is "can't tell" because the efficiency rule fails, not because of accuracy.
- Year drift (Set B minus Set A, 0.00 pp) and the `C` and `CLEAN` parity contrasts are zero differences at the ceiling. Their intervals span zero, so a low-power null reads as "can't tell".
- The committed verdicts file keeps its stored `interval_note`, which names the paired interval "method 10". This summary uses the aligned label "method 8" from PR #68. The interval values are the same stored values.
- The root `README.md` does not index `docs/run11/` or `docs/run12/`, so this commit does not change it.
