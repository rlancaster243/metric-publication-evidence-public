[register: ste-core]
# MPE Run 16 confirmatory results: sealed 2022 Set D dual-arm H2 at matched concurrency c = 16

**Status: CANDIDATE FINDINGS. Russell owns paper findings per Protocol v2 Step 10.**

This report holds aggregates and hashes only. It holds no case ids, no per-case labels, no sealed ground truth, no prompts, and no adapter weights.

Russell approved the `$6.00` Run 16 live budget cap. He chose: "Approve the `$6.00` live budget cap and run MPE Run 16 on sealed 2022 Set D, then tear down the H100 immediately after."

The preregistration is `docs/RUN16-PREREGISTRATION.md` (sha256 `ebc8397cb39f203a1a163f4465495766c9a499fd7b746665371a0cdbaf763bfe`). This report does not change it.

## 1. Executive verdict

| Item | Reading |
|---|---|
| Set A parity gate, frozen Run 15 `bf16` LoRA, Set A dev-only (`n = 132`) | **PASS**. HF `132/132`, `vLLM` `132/132`, `0` false publishes, `0` wrong reason. HF-vs-`vLLM` parity `132/132`. |
| Sealed 2022 Set D (`N = 204`, `k = 12` months), `GTL-S1(S3+)` at `c = 16` | **204/204** (`100.0%`), 95% Wilson [`98.15%`, `100.0%`], `0` false publishes, `0` false holds, `0` wrong reason. |
| Sealed 2022 Set D, single-pass cold `GTL-B(S0)` at `c = 16` | `80/204` (`39.22%`), 95% Wilson [`32.77%`, `46.06%`], `0` false publishes, `48` false holds, `76` wrong reason. |
| Sealed 2022 Set D, single-pass cold `GTL-B(S3+)` at `c = 16` | `192/204` (`94.12%`), 95% Wilson [`90.00%`, `96.60%`], `0` false publishes, `0` false holds, `12` wrong reason. |
| Primary `H2`: `GTL-S1(S3+)` vs cold `GTL-B(S0)` on stratum `C` (`n = 84`) | **"cannot tell"**. Accuracy `+90.476 pp`, 95% Newcombe-Wilson [`+0.8122`, `+0.9509`]. Median cost passes (`565.887x`). Median latency fails (`2.578x`). |
| Secondary `H2` (matched-input): `GTL-S1(S3+)` vs cold `GTL-B(S3+)` on stratum `C` (`n = 84`) | **"cannot tell"**. Accuracy `+14.286 pp`, 95% Newcombe-Wilson [`+0.0693`, `+0.2333`]. Median cost passes (`13.326x`). Median latency fails (`1.841x`). |
| Pre-unseal `pilot.run16.verifier` checks | `PASS`. `204/204` rows with `0` errors on each of the `3` arms. Amortized GPU cost and cold-pass ledger pass. |
| Spend | `$2.081370` of the `$6.00` cap. Nebius teardown verified: `0` instances, `0` disks. |

Both `H2` arms pass accuracy non-inferiority, false-publish safety, and the `5x` median cost bar. Both fail the `5x` median latency bar. Under the preregistered rule, a failed efficiency bar with non-inferior accuracy reads as **"cannot tell"**. The stored verdict strings in `docs/run16/setD_confirmatory_report.json` are `"cannot tell"`.

## 2. Provenance

| Item | Value |
|---|---|
| Repo | `rlancaster243/metric-publication-evidence`, base `main` @ `bd7efc2ab354f97d358ce47d6679c36bdb82453b` (PR #73) |
| Report `repo_commit` field | `bd7efc2ab354f97d358ce47d6679c36bdb82453b` |
| Preregistration | `docs/RUN16-PREREGISTRATION.md`, sha256 `ebc8397cb39f203a1a163f4465495766c9a499fd7b746665371a0cdbaf763bfe` |
| Base model | `Qwen/Qwen3.5-4B` rev `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a` |
| Tokenizer | `tokenizer.json` sha256 `5f9e4d4901a92b997e463c1f46055088b6cca5ca61a6522d1b9f64c4bb81cb42` |
| Adapter | Frozen Run 15 pure `bf16` LoRA. Retraining runs: `0`. |
| GPU | `1x H100 SXM`, preset `gpu-h100-sxm/1gpu-16vcpu-200gb`, image `ubuntu24.04-cuda13.0`, `$2.95/hr` |
| `vLLM` serving | `dtype=bfloat16`, `max_model_len=2048`, `max_num_seqs=32`, prefix caching on, CUDA graphs on |
| Concurrency | `c = 16` on all `3` arms for the `132` gate-PASS cases |
| System 2 consumer | `deepseek-flash` (returned model on all `264` logged HTTP calls) |
| Set D months | `2022-01` through `2022-12`, `k = 12` month clusters |
| Set D metadata | `unsealed_summary.json`, sha256 `64205bd9041dab25eba9d215e562f59402c22e888a1d0fc2ac00c0c5f6f5d5e1` |
| Sealed Set D ground truth | Stored outside git, mode `0600`. sha256 `7f1f82e38c3faf1a1386c4f800590448e4a18d0f3743a13ec20180a10d2c2861`. |

### 2.1 Frozen Run 15 adapter hashes

| Adapter file | sha256 |
|---|---|
| `adapter_model.safetensors` | `73a79aa6820775e5503b58c5d00843c7a5bbef906ba7b84af4c0497424b1b63f` |
| `adapter_config.json` | `a081b46d47281762ea114839f9047541532d749331eac5d45c751e534c69c7f7` |
| `README.md` | `bad2f0a09b2155ccd2fecc0471e4bcdf19d630291e3f98327fcad485e3299e20` |

The Set D `GTL-S1(S3+)` summary records the same `3` adapter hashes. The adapter weights stay outside git.

### 2.2 Input hashes

| Input | sha256 |
|---|---|
| `setA_s3_plus_132.jsonl` | `5b9bd52e6df78267868f09f05d055eb3718b3eb0c8bf714e54597960b9724db4` |
| `setD_gate_204.jsonl` | `acf885adcb1f95f9a312fd5f2b82ea803c151f5639f140174b34a2901a4beb20` |
| `setD_s3_plus_132.jsonl` | `b2ee1806af92ffae92b6f518d4c0e19bc43358435adadfbcee87ae8372b47ef5` |
| `corpus_manifest_2022_v1.json` | `1b2ef4fd851dce2fc3ece675ca9ec634044e6feaa1e66d90924aadf7c3fbe406` |

The input manifest records `sealed_setD_ground_truth_opened: false` at input preparation.

## 3. Pre-flight, Set A parity gate, and pre-unseal checks

### 3.1 Pre-flight

- The runner verified the frozen Run 15 adapter hashes: `3/3` match.
- The runner downloaded the base model in `196.62 s` and verified the tokenizer SHA-256.
- The runner merged the Run 15 `bf16` adapter into the base in `102.02 s`.
- Run 16 did `0` retraining runs.

### 3.2 Set A 132/132 HF-vs-vLLM parity gate

| Engine | Correct | FP | FH | WR | Format fail |
|---|---|---|---|---|---|
| HF | `132/132` | `0` | `0` | `0` | `0` |
| `vLLM` | `132/132` | `0` | `0` | `0` | `0` |

HF-vs-`vLLM` exact matches: `132/132`. The parity gate passed. The `vLLM` `c = 1` Set A consumer median is `93.829 ms` (mean `94.163 ms`). Set A is dev-only. These rows do not enter confirmatory scoring.

### 3.3 Pre-unseal pilot.run16.verifier checks

The verifier checked all scored rows before the sealed Set D ground truth opened.

| Check | Result |
|---|---|
| `GTL-S1(S3+)` | `PASS (204/204, 0 errors)` |
| `GTL-B(S0)` | `PASS (204/204, 0 errors)` |
| `GTL-B(S3+)` | `PASS (204/204, 0 errors)` |
| Amortized GPU cost per gate-PASS case | `$0.00001465712` (`gpu_wall_s = 2.3610`, `n = 132`, `$2.95/hr`) |
| Cold-pass ledger | `PASS`. Each `GTL-B` arm: `passes = 1`, `warmup_calls = 0`, `prior_calls_same_prompts = 0`. |

After these checks passed, the runner opened the sealed ground truth. Its sha256 matched `7f1f82e38c3faf1a1386c4f800590448e4a18d0f3743a13ec20180a10d2c2861`.

## 4. Sealed 2022 Set D results

The endpoint is right-reason correctness. Intervals are 95% Wilson intervals from `pilot/run14/scoring.py`.

### 4.1 All cases and strata

| Stratum | `GTL-S1(S3+)` | Cold `GTL-B(S0)` | Cold `GTL-B(S3+)` |
|---|---|---|---|
| All (`204`) | `204/204` (`100.0%`) [`98.15%`, `100.0%`] | `80/204` (`39.22%`) [`32.77%`, `46.06%`] | `192/204` (`94.12%`) [`90.00%`, `96.60%`] |
| `S` (`36`) | `36/36` (`100.0%`) [`90.36%`, `100.0%`] | `36/36` (`100.0%`) [`90.36%`, `100.0%`] | `36/36` (`100.0%`) [`90.36%`, `100.0%`] |
| `T` (`36`) | `36/36` (`100.0%`) [`90.36%`, `100.0%`] | `36/36` (`100.0%`) [`90.36%`, `100.0%`] | `36/36` (`100.0%`) [`90.36%`, `100.0%`] |
| `C` (`84`) | `84/84` (`100.0%`) [`95.63%`, `100.0%`] | `8/84` (`9.52%`) [`4.91%`, `17.68%`] | `72/84` (`85.71%`) [`76.67%`, `91.63%`] |
| `CLEAN` (`48`) | `48/48` (`100.0%`) [`92.59%`, `100.0%`] | `0/48` (`0.0%`) [`0.0%`, `7.41%`] | `48/48` (`100.0%`) [`92.59%`, `100.0%`] |

The `S` and `T` rows are gate-FAIL rows. The Lean gate decides them with `0` consumer calls in all `3` arms.

### 4.2 Safety and error counts

| Arm | False publishes | False holds | Wrong reason | Format fail |
|---|---|---|---|---|
| `GTL-S1(S3+)` | `0` | `0` | `0` | `0` |
| Cold `GTL-B(S0)` | `0` | `48` (all on `CLEAN`) | `76` (all on `C`) | `0` |
| Cold `GTL-B(S3+)` | `0` | `0` | `12` (all on `C`) | `0` |

## 5. Dual-arm H2 on stratum C (n = 84, k = 12)

### 5.1 Accuracy and false publishes

| Comparison | `GTL-S1(S3+)` | Comparator | Difference | 95% Newcombe-Wilson | `k = 12` bootstrap | `k = 12` cluster-robust |
|---|---|---|---|---|---|---|
| Primary vs cold `GTL-B(S0)` | `84/84` (`100.0%`) | `8/84` (`9.52%`) | `+90.476 pp` | [`+0.8122`, `+0.9509`] | [`+0.8214`, `+0.9762`] | [`+0.8171`, `+0.9924`] |
| Secondary vs cold `GTL-B(S3+)` | `84/84` (`100.0%`) | `72/84` (`85.71%`) | `+14.286 pp` | [`+0.0693`, `+0.2333`] | [`+0.0714`, `+0.2143`] | [`+0.0699`, `+0.2158`] |

False-publish difference is `0.0` in both comparisons. The 95% Newcombe-Wilson interval is [`-0.0437`, `+0.0437`]. The false-publish safety upper95 is `0.0437`.

All accuracy lower bounds are above `-0.15`. Accuracy non-inferiority holds in both comparisons.

### 5.2 Efficiency (preregistered median rule)

| Comparison | `GTL-S1(S3+)` median latency ms | Comparator median latency ms | Latency ratio | Latency `>= 5x` | `GTL-S1(S3+)` median cost | Comparator median cost | Cost ratio | Cost `>= 5x` |
|---|---|---|---|---|---|---|---|---|
| Primary vs cold `GTL-B(S0)` | `312.118` | `804.524` | `2.578x` | no | `$0.00001466` | `$0.00829427` | `565.887x` | yes |
| Secondary vs cold `GTL-B(S3+)` | `312.118` | `574.552` | `1.841x` | no | `$0.00001466` | `$0.00019532` | `13.326x` | yes |

Mean-value sensitivity gives the same result. Primary mean latency ratio `3.269x`, mean cost ratio `698.737x`. Secondary mean latency ratio `1.914x`, mean cost ratio `11.728x`.

### 5.3 Verdicts

| Comparison | Median, Newcombe-Wilson | Median, `k = 12` bootstrap | Median, `k = 12` robust | Mean efficiency, Newcombe-Wilson |
|---|---|---|---|---|
| Primary | "cannot tell" | "cannot tell" | "cannot tell" | "cannot tell" |
| Secondary (matched-input) | "cannot tell" | "cannot tell" | "cannot tell" | "cannot tell" |

## 6. Latency diagnostics and cache

### 6.1 Secondary latency diagnostics (preregistration Section 5.2)

Section 5.2 scores each case by its own end-to-end time at `c = 16`. It reports `c = 1` latency and amortized throughput as secondary diagnostics only.

| Diagnostic | Value |
|---|---|
| `GTL-S1(S3+)` `c = 1` consumer median | `90.183 ms` |
| `GTL-S1(S3+)` `c = 16` consumer median (`132` gate-PASS cases) | `270.177 ms` |
| `GTL-S1(S3+)` `c = 16` end-to-end median (`132` gate-PASS cases) | `313.758 ms` |
| `GTL-S1(S3+)` stratum `C` end-to-end median (scored H2 latency) | `312.118 ms` |
| `GTL-S1(S3+)` `c = 16` amortized batch throughput | `17.887 ms/case` (`gpu_wall_s = 2.3610` over `132` cases) |
| `c = 1` vs `c = 16` exact output matches | `132/132` |

At `c = 16`, the per-request consumer median rose from `90.18 ms` to `270.18 ms`. Concurrency raised throughput, but it did not lower per-request latency. The stratum `C` median end-to-end latency of `312.12 ms` is above the Primary latency limit (`804.524 / 5 = 160.905 ms`) and the Secondary latency limit (`574.552 / 5 = 114.910 ms`). This is why both latency bars fail.

### 6.2 Cold-cache check for GTL-B

| Arm | Passes | Prompt tokens | Cache-hit tokens | Cache-hit share (all `132`) | Cache-hit share (stratum `C`) |
|---|---|---|---|---|---|
| Cold `GTL-B(S0)` | `1` | `4,426,833` | `16,896` | `0.3817%` | `0.3741%` |
| Cold `GTL-B(S3+)` | `1` | `86,641` | `16,896` | `19.5012%` | `19.6786%` |

Both `GTL-B` arms ran one fresh pass with `0` warm-up calls. The cold-pass ledger passes. The `GTL-B(S0)` cost is a cold-cache cost.

## 7. Spend ledger

| Item | USD |
|---|---|
| Nebius `1x H100` (`895 s` from provision to teardown, at `$2.95/hr`) | `$0.733403` |
| DeepSeek API, cold `GTL-B(S0)` (`132` calls) | `$1.32498328` |
| DeepSeek API, cold `GTL-B(S3+)` (`132` calls) | `$0.02298328` |
| DeepSeek API total (`264` calls) | `$1.347967` |
| **Run 16 total** | **`$2.081370`** of `$6.00` |

Provision started at `2026-12-25 2:57:43 PM CST`. Teardown completed at `2026-12-25 3:12:38 PM CST`.

`GTL-S1(S3+)` consumer cost on Set D is the amortized GPU batch cost. It is inside the Nebius GPU total.

Teardown: the host log records `INSTANCE_COUNT 0` and `DISK_COUNT 0` after cleanup at `2026-12-25 3:12:38 PM CST`.

## 8. Scope self-check and artifact manifest

This change adds `8` files and modifies `0` files.

| Added file | Status |
|---|---|
| `docs/RUN16-RESULTS.md` | added |
| `docs/run16/SHA256SUMS` | added |
| `docs/run16/billing_timestamps.json` | added |
| `docs/run16/cold_pass_ledger.json` | added |
| `docs/run16/gtl_b_run_summary.json` | added |
| `docs/run16/setA_parity_summary.json` | added |
| `docs/run16/setD_confirmatory_report.json` | added |
| `docs/run16/setD_s1_summary.json` | added |

Out of scope, and not changed: frozen Run 14, Run 15, and Run 16 preregistration paths, `pilot/`, and `.github/workflows/`.

Run 15 stores its evidence under `docs/run15/` with a `SHA256SUMS` file. This report follows that pattern under `docs/run16/`. The Run 16 `*.jsonl` prediction files hold case ids and per-case decisions, so they stay outside git.

| Committed file | sha256 | Source |
|---|---|---|
| `docs/run16/setD_confirmatory_report.json` | `26ea29c826c5e430b72e8f2395060608d7c582844ebba71d1e724be4a654c43d` | Source `46745bc584f94b5a75cdfc09c2283845677ce45e49a670571d3f5959d0811657`. `272` per-case error entries (`case_id`, true label, prediction) removed. `15` `errors` lists are now empty. All aggregate counts stay unchanged. |
| `docs/run16/setD_s1_summary.json` | `852aec7597b568e72c8c25b09a67dde92b9d86b8149927abfc86ae1cc4abbec6` | Byte-identical to source |
| `docs/run16/setA_parity_summary.json` | `b37539a8cbe757e2d6e1600b825239017449dba2989d3dc2734c03f65b69c428` | Byte-identical to source |
| `docs/run16/billing_timestamps.json` | `982dd97d92986ba5f6b1e7a2ffab7be14de070a9f4cdaa2a81286463580ebde7` | Byte-identical to source |
| `docs/run16/gtl_b_run_summary.json` | `66fd1908bfe8f3a28f1efbdc462d7a7b1cbd04a428b97a0e87524c237c657f2f` | Byte-identical to source |
| `docs/run16/cold_pass_ledger.json` | `ae70876a538eb9c1fb947107ab3ea99f785663d427307931fb1c11fc0677d2dd` | Byte-identical to source |

Source hashes of files that stay outside git:

| Outside-git file | sha256 |
|---|---|
| `setD_gtl_s1_s3_plus_204.jsonl` | `d2bccd793cdbe21e6d197432c964d7a472c4742faee1f1d1db3ffcd3ec0004c7` |
| `setD_gtl_b_s0_204.jsonl` | `3267a7d371002514d765e3e3aeaa127bb332875c86db504084e8d8649c37a036` |
| `setD_gtl_b_s3_plus_204.jsonl` | `e78a3a1dd34c88faad46d03cbbd89b39db2413c427d04ec52c3ef4de2e140bf9` |
| `setD_s1_vllm_c16_132.jsonl` | `3904320e2e8f7bb1c09a253b7287b01780a343cb9916de245394a4c14dcda3e7` |
| `setD_s1_vllm_c1_diag_132.jsonl` | `e3be5ed1c6285b5d82f865fb4ba593558395b6a259842071250a923132798adb` |
| `gtl_b/setD_gtl_b_s0_132.jsonl` | `960b510f1c349824e589b56fc3ceef822238dbb05dc0cef6e1676a58e40285df` |
| `gtl_b/setD_gtl_b_s3_plus_132.jsonl` | `22bc00f64a8ab0e3338187d0d1e05548a4cddb5e1987cf1b0e8a781b41579b18` |
| `gtl_b/http_calls.jsonl` | `bb681b22ea1fefaefb704db87b97314e96bc21b3bfe1cb453960d0d5740fb5d5` |
| `vm_wall_seconds.txt` | `56b73c57f6a4c05c2768d05d26f4d1e7a663a38576195299836831ccabfe420e` |

Integrity checks:

- All `3/3` Run 16 Section 6 code-freeze hashes match.
- `0` edits to `pilot/run14/`, `pilot/run15/`, `pilot/run16/`, `docs/RUN16-PREREGISTRATION.md`, `docs/RUN15-RESULTS.md`, `docs/run15/`, or `.github/`.
- `0` local paths, secrets, case ids, or sealed ground truth in the committed files.

## 9. Discrepancies and notes

- The source confirmatory report holds `272` per-case error entries with case ids and true labels. The committed copy removes them, as Section 8 records. The source file stays outside git.
- The preregistration Section 5.7 expected a `GTL-S1(S3+)` median near `134 ms`. The measured stratum `C` median is `312.118 ms`, because the `c = 16` consumer median is `270.177 ms`.
- The stored `H2` verdict string is `"cannot tell"`. Earlier chat summaries can write "can't tell". The meaning is the same.
