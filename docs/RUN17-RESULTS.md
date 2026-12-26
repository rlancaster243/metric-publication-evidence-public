[register: ste-core]
# MPE Run 17 confirmatory results: sealed 2021 Set E dual-arm H2 at consumer-stage batch-amortized c = 16

**Status: CANDIDATE FINDINGS. Russell owns paper findings per Protocol v2 Step 10.**

This report holds aggregates and hashes only. It holds no case ids, no per-case labels, no sealed ground truth, no prompts, and no adapter weights.

Russell chose Option B on 2026-12-25: run Run 17 on sealed 2021 Set E. He then said: "Good start the run after all checks are clear". The Run 17 live budget cap is `$6.00`.

The preregistration is `docs/RUN17-PREREGISTRATION.md` (sha256 `da3db2fecf62d705688917cbc0856b5e98673cbeb102069250cbde064ca3fcec`). This report does not change it.

## 1. Executive verdict

| Item | Reading |
|---|---|
| Set A parity gate, frozen Run 15 `bf16` LoRA, Set A dev-only (`n = 132`) | **PASS**. HF `132/132`, `vLLM` `132/132`, `0` false publishes, `0` wrong reason. HF-vs-`vLLM` parity `132/132`. |
| Sealed 2021 Set E (`N = 204`, `k = 12` months), `GTL-S1(S3+)` at `c = 16` | **204/204** (`100.0%`), 95% Wilson [`98.15%`, `100.0%`], `0` false publishes, `0` false holds, `0` wrong reason. |
| Sealed 2021 Set E, single-pass cold `GTL-B(S0)` at `c = 16` | `80/204` (`39.22%`), 95% Wilson [`32.77%`, `46.06%`], `0` false publishes, `48` false holds, `76` wrong reason. |
| Sealed 2021 Set E, single-pass cold `GTL-B(S3+)` at `c = 16` | `192/204` (`94.12%`), 95% Wilson [`90.00%`, `96.60%`], `0` false publishes, `0` false holds, `12` wrong reason. |
| Primary `H2`: `GTL-S1(S3+)` vs cold `GTL-B(S0)` on stratum `C` (`n = 84`) | **"cannot tell"**. Accuracy `+90.476 pp`, 95% Newcombe-Wilson [`+0.8122`, `+0.9509`]. Batch-amortized cost passes (`599.915x`). Batch-amortized time fails (`2.954x`). |
| Secondary `H2` (matched-input): `GTL-S1(S3+)` vs cold `GTL-B(S3+)` on stratum `C` (`n = 84`) | **"supported"**. Accuracy `+14.286 pp`, 95% Newcombe-Wilson [`+0.0693`, `+0.2333`]. Batch-amortized time passes (`9.316x`). Batch-amortized cost passes (`12.312x`). |
| Pre-unseal `pilot.run17.verifier` checks | `PASS`. `verify_live_guarded_records` on `204` rows for each of the `3` arms. `verify_batch_record` on all `3` consumer-stage batch records. Cold-pass ledger passes. |
| Spend | `$2.003948` of the `$6.00` cap. Nebius teardown verified: `0` instances, `0` disks. |

Secondary `H2` meets every preregistered criterion. Primary `H2` passes accuracy superiority, safety, and the `5.0x` cost bar, but it fails the `5.0x` time bar. Under preregistration Section 5.6, superior accuracy with a failed efficiency bar reads as **"cannot tell"**. The stored verdict strings in `docs/run17/setE_confirmatory_report.json` are `"cannot tell"` (Primary) and `"supported"` (Secondary).

## 2. Provenance

| Item | Value |
|---|---|
| Repo | `rlancaster243/metric-publication-evidence`, base `main` @ `07665a1204378b45041aa5af9f10d49c0c01e4e0` (PR #75) |
| Report `repo_commit` field | `07665a1204378b45041aa5af9f10d49c0c01e4e0` |
| Preregistration | `docs/RUN17-PREREGISTRATION.md`, sha256 `da3db2fecf62d705688917cbc0856b5e98673cbeb102069250cbde064ca3fcec` |
| Base model | `Qwen/Qwen3.5-4B` rev `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a` |
| Tokenizer | `tokenizer.json` sha256 `5f9e4d4901a92b997e463c1f46055088b6cca5ca61a6522d1b9f64c4bb81cb42` |
| Adapter | Frozen Run 15 pure `bf16` LoRA. Retraining runs: `0`. |
| GPU | `1x H100 SXM`, preset `gpu-h100-sxm/1gpu-16vcpu-200gb`, `$2.95/hr` |
| `vLLM` serving | `dtype=bfloat16`, `max_model_len=2048`, `max_num_seqs=32`, prefix caching on, CUDA graphs on |
| Concurrency | `c = 16` on all `3` arms for the `132` gate-PASS cases |
| Scored boundary | Consumer stage only. The shared sequential Lean gate and extraction stay outside `batch_wall_ms`. |
| System 2 consumer | `deepseek-flash` (returned model on all `264` logged HTTP calls) |
| Set E months | `2021-01` through `2021-12`, `k = 12` month clusters |
| Set E metadata | `unsealed_summary.json`, sha256 `fb07718ca4f572166f94e7a8a41a2d0f9a2e9fbfb2d2b21298b39e0265834524` |
| Sealed Set E ground truth | Stored outside git, mode `0600`. sha256 `3cbb2e769f6505a2bfe3001b2292b879fd203a741a398e24ec93ef39a156988c`. |

### 2.1 Frozen Run 15 adapter hashes

| Adapter file | sha256 |
|---|---|
| `adapter_model.safetensors` | `73a79aa6820775e5503b58c5d00843c7a5bbef906ba7b84af4c0497424b1b63f` |
| `adapter_config.json` | `a081b46d47281762ea114839f9047541532d749331eac5d45c751e534c69c7f7` |
| `README.md` | `bad2f0a09b2155ccd2fecc0471e4bcdf19d630291e3f98327fcad485e3299e20` |

The Set E `GTL-S1(S3+)` summary records the same `3` adapter hashes. The adapter weights stay outside git.

### 2.2 Input hashes

| Input | sha256 |
|---|---|
| `setA_s3_plus_132.jsonl` | `5b9bd52e6df78267868f09f05d055eb3718b3eb0c8bf714e54597960b9724db4` |
| `setE_gate_204.jsonl` | `38b225110eeef220dcfe766d44d423f5fdc0911bd0621245934df91437b0d404` |
| `setE_s3_plus_132.jsonl` | `c3a2db78ea7da606b458b2271fe0f13603b357e62cae0823572113863b2c6204` |
| `corpus_manifest_2021_v1.json` | `746814029c3099356adcf6a77a71238fa9dd8ba6e727633b5f556bdc1a49be06` |
| `manifest_hashes.json` | `5f7b7e4d97edeb7ad9146874e75db3963073f078878ca87274fe96cade5d992d` |

The input manifest records `sealed_setE_ground_truth_opened: false` at input preparation.

### 2.3 Governance citations

| Earlier run | Commit | Split | Primary `H2` | Secondary `H2` |
|---|---|---|---|---|
| Run 15 | `c99c2104c98d121b650f6dc682426c515fdcf2d7` | Set C (2026) | `"cannot tell"` | `"cannot tell"` |
| Run 16 | `7ff1876163c571172c835fab3b717c786c163073` | Set D (2022) | `"cannot tell"` | `"cannot tell"` |

Run 15 and Run 16 scored per-request or end-to-end median latency. Run 17 scores consumer-stage batch-amortized time and cost, as preregistration Section 5 defines. Run 17 cites the Run 15 and Run 16 outcomes as stored. It does not relabel them. Preregistration Section 2.3 records the post-hoc metric risk that the architecture review rated `3 yellow`.

## 3. Pre-flight, Set A parity gate, and pre-unseal checks

### 3.1 Pre-flight

- The runner verified the frozen Run 15 adapter hashes: `3/3` match.
- The runner downloaded the base model in `221.8 s` and verified the tokenizer SHA-256.
- The runner merged the Run 15 `bf16` adapter into the base in `107.75 s`.
- Run 17 did `0` retraining runs.

### 3.2 Set A 132/132 HF-vs-vLLM parity gate

| Engine | Correct | FP | FH | WR | Format fail |
|---|---|---|---|---|---|
| HF | `132/132` | `0` | `0` | `0` | `0` |
| `vLLM` | `132/132` | `0` | `0` | `0` | `0` |

HF-vs-`vLLM` exact matches: `132/132`. The parity gate passed. The `vLLM` `c = 1` Set A consumer median is `92.728 ms` (mean `93.146 ms`). Set A is dev-only. These rows do not enter confirmatory scoring.

### 3.3 Pre-unseal pilot.run17.verifier checks

The verifier checked all scored rows and all batch records before the sealed Set E ground truth opened.

| Check | Result |
|---|---|
| `verify_live_guarded_records`, `GTL-S1(S3+)` | `PASS` (`204` rows) |
| `verify_live_guarded_records`, `GTL-B(S0)` | `PASS` (`204` rows) |
| `verify_live_guarded_records`, `GTL-B(S3+)` | `PASS` (`204` rows) |
| `verify_batch_record`, all `3` arms | `PASS`. `boundary = "consumer_stage"`, `concurrency = 16`, `n_pass = 132`. |
| `GTL-S1(S3+)` amortized GPU cost | `batch_wall_ms = 2529.283`, total stage cost `$0.00207261` at `$2.95/hr`, `$0.00001570` per gate-PASS case |
| Cold-pass ledger | `PASS`. Each `GTL-B` arm: `passes = 1`, `warmup_calls = 0`, `prior_calls_same_prompts = 0`. |

After these checks passed, the runner checked the sealed ground truth. Its mode was `0600`, and its sha256 matched `3cbb2e769f6505a2bfe3001b2292b879fd203a741a398e24ec93ef39a156988c`.

## 4. Sealed 2021 Set E results

The endpoint is right-reason correctness. Intervals are 95% Wilson intervals.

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

### 5.1 Accuracy and safety

| Comparison | `GTL-S1(S3+)` | Comparator | Difference | 95% Newcombe-Wilson | `k = 12` bootstrap | `k = 12` cluster-robust |
|---|---|---|---|---|---|---|
| Primary vs cold `GTL-B(S0)` | `84/84` (`100.0%`) | `8/84` (`9.52%`) | `+90.476 pp` | [`+0.8122`, `+0.9509`] | [`+0.8333`, `+0.9762`] | [`+0.8279`, `+0.9816`] |
| Secondary vs cold `GTL-B(S3+)` | `84/84` (`100.0%`) | `72/84` (`85.71%`) | `+14.286 pp` | [`+0.0693`, `+0.2333`] | [`+0.0595`, `+0.2262`] | [`+0.0587`, `+0.2271`] |

All `3` accuracy lower bounds are above `0` in both comparisons. Accuracy superiority holds in both comparisons.

`GTL-S1(S3+)` records `0` false publishes, `0` false holds, and `0` wrong reason on all `N = 204` cases. The safety criterion holds.

### 5.2 Efficiency (preregistered consumer-stage batch-amortized rule)

| Arm | `batch_wall_ms` | Total stage cost | Batch-amortized time | Batch-amortized cost |
|---|---|---|---|---|
| `GTL-S1(S3+)` | `2529.283 ms` | `$0.00207261` | `19.161 ms/case` | `$0.00001570/case` |
| Cold `GTL-B(S0)` | `7472.606 ms` | `$1.243388` | `56.611 ms/case` | `$0.00941960/case` |
| Cold `GTL-B(S3+)` | `23561.853 ms` | `$0.025518` | `178.499 ms/case` | `$0.00019332/case` |

| Comparison | Time ratio | Time `>= 5.0x` | Cost ratio | Cost `>= 5.0x` |
|---|---|---|---|---|
| Primary vs cold `GTL-B(S0)` | `2.954x` | no | `599.915x` | yes |
| Secondary vs cold `GTL-B(S3+)` | `9.316x` | yes | `12.312x` | yes |

### 5.3 Verdicts

| Comparison | Verdict | Accuracy superior | Safety holds | Time bar | Cost bar |
|---|---|---|---|---|---|
| Primary vs cold `GTL-B(S0)` | **"cannot tell"** | yes | yes | fail (`2.954x`) | pass (`599.915x`) |
| Secondary (matched-input) vs cold `GTL-B(S3+)` | **"supported"** | yes | yes | pass (`9.316x`) | pass (`12.312x`) |

## 6. Latency diagnostics and cache

### 6.1 Secondary diagnostics (non-gating)

Preregistration Section 5.2 keeps the `c = 1` per-request wall latency median and the end-to-end latency median as secondary diagnostics. They do not enter the `H2` verdict. The report stores them under `secondary_diagnostics` with `gating = false`.

| Diagnostic | Value |
|---|---|
| `GTL-S1(S3+)` `c = 1` per-request wall latency median | `89.492 ms` (non-gating) |
| `GTL-S1(S3+)` `c = 16` consumer median (`132` gate-PASS cases) | `287.503 ms` |
| `GTL-S1(S3+)` `c = 16` end-to-end median (`132` gate-PASS cases) | `332.178 ms` |
| `GTL-S1(S3+)` `c = 16` batch-amortized throughput | `19.161 ms/case` (`batch_wall_ms = 2529.283` over `132` cases) |
| `c = 1` vs `c = 16` exact output matches | `132/132` |

At `c = 16`, the `GTL-S1(S3+)` per-request consumer median is `287.503 ms`, but the batch-amortized time is `19.161 ms/case`. Cold `GTL-B(S0)` finished its `c = 16` batch in `7472.606 ms`, which is `2.954x` the `GTL-S1(S3+)` batch time. This is why the Primary time bar fails.

### 6.2 Cold-cache check for GTL-B

| Arm | Passes | Prompt tokens | Cache-hit tokens | Cache-hit share (all `132`) | Cache-hit share (stratum `C`) |
|---|---|---|---|---|---|
| Cold `GTL-B(S0)` | `1` | `4,154,848` | `16,896` | `0.4067%` | `0.4060%` |
| Cold `GTL-B(S3+)` | `1` | `95,091` | `16,896` | `17.7682%` | `17.9293%` |

Both `GTL-B` arms ran one fresh pass with `0` warm-up calls. The cold-pass ledger passes. The `GTL-B(S0)` cost is a cold-cache cost.

## 7. Spend ledger

| Item | USD |
|---|---|
| Nebius `1x H100` (`897 s` from provision to teardown, at `$2.95/hr`) | `$0.735042` |
| DeepSeek API, cold `GTL-B(S0)` (`132` calls) | `$1.243388` |
| DeepSeek API, cold `GTL-B(S3+)` (`132` calls) | `$0.025518` |
| DeepSeek API total (`264` calls) | `$1.268906` |
| **Run 17 total** | **`$2.003948`** of `$6.00` |

Provision started at `2026-12-25 4:39:18 PM CST`. Teardown completed at `2026-12-25 4:54:15 PM CST`.

`GTL-S1(S3+)` consumer cost on Set E is the amortized GPU batch cost. It is inside the Nebius GPU total.

Teardown: the host log records `INSTANCE_COUNT 0` and `DISK_COUNT 0` after cleanup at `2026-12-25 4:54:15 PM CST`.

## 8. Scope self-check and artifact manifest

This change adds `8` files and modifies `0` files.

| Added file | Status |
|---|---|
| `docs/RUN17-RESULTS.md` | added |
| `docs/run17/SHA256SUMS` | added |
| `docs/run17/billing_timestamps.json` | added |
| `docs/run17/cold_pass_ledger.json` | added |
| `docs/run17/gtl_b_run_summary.json` | added |
| `docs/run17/setA_parity_summary.json` | added |
| `docs/run17/setE_confirmatory_report.json` | added |
| `docs/run17/setE_s1_summary.json` | added |

Out of scope, and not changed: frozen Run 14, Run 15, Run 16, and Run 17 preregistration paths, `pilot/`, and `.github/workflows/`.

Run 16 stores its evidence under `docs/run16/` with a `SHA256SUMS` file. This report follows that pattern under `docs/run17/`. The Run 17 `*.jsonl` prediction files hold case ids and per-case decisions, so they stay outside git.

| Committed file | sha256 | Source |
|---|---|---|
| `docs/run17/setE_confirmatory_report.json` | `36bcf609db6ea6563cc58e14e0014b718fa56e0353b69df16e08615d637382ee` | Byte-identical to source `36bcf609db6ea6563cc58e14e0014b718fa56e0353b69df16e08615d637382ee`. The source holds `0` per-case `errors` entries, `0` case ids, and `0` ground-truth values. Redaction removed `0` entries. |
| `docs/run17/setE_s1_summary.json` | `e3320152a00443f37f7e4eaf691e14a9c7e352c159bc3cb76b4cabe817c65f26` | Byte-identical to source |
| `docs/run17/setA_parity_summary.json` | `4f045b2e056c0875467a9548939677ec9b8057de14a6f1d572ed294f33328891` | Byte-identical to source |
| `docs/run17/billing_timestamps.json` | `a2bf9cb59397deee87f21b29e2b99c8b6134c248043b500d6fc2fedf5fc4fe58` | Byte-identical to source |
| `docs/run17/gtl_b_run_summary.json` | `83113abc50f6c303aacdfebf39958da1b036e508d51f7ed61dddc81df307adff` | Byte-identical to source |
| `docs/run17/cold_pass_ledger.json` | `ae70876a538eb9c1fb947107ab3ea99f785663d427307931fb1c11fc0677d2dd` | Byte-identical to source |

Source hashes of files that stay outside git:

| Outside-git file | sha256 |
|---|---|
| `setE_gtl_s1_s3_plus_204.jsonl` | `eafab49ed8bf01bc036c8452692546a3d9587f2b5dce8e8193d226848d3838b9` |
| `setE_gtl_b_s0_204.jsonl` | `0651d3c6cec8f0b1d9a446a1bf6f38e640bbad5d4b1e786025977680e37620d3` |
| `setE_gtl_b_s3_plus_204.jsonl` | `cee1ae30c979accef8047383f06eaea59730ff4d9894f95e9bc54b19d2ffa4af` |
| `setE_s1_vllm_c16_132.jsonl` | `42c0bae037eebc8a8df7b843fe8af0a0c341544f8fcce536f8a627fddd48b039` |
| `setE_s1_vllm_c1_diag_132.jsonl` | `180feb63341d3499e7cb5fd1d89e5e63397c8a9ec549f54d1f26d6453837f7ab` |
| `gtl_b/setE_gtl_b_s0_132.jsonl` | `672f0316d518f9c681ab2fe55d7857f6cc06d21f9a17cdcf6f906501ddcc5d4e` |
| `gtl_b/setE_gtl_b_s3_plus_132.jsonl` | `761e470ed22fc6e6587d5e986360f2793e3add18ab3f5571a0853900428e5481` |
| `gtl_b/http_calls.jsonl` | `b8442dc308b65efa0b7cadf7b2dfc496bd72f3d75858e1dd0b681623b7422637` |
| `vm_wall_seconds.txt` | `3ce88b505594766ae4cdc48d1b9fb4f1a602216d93110d2aafc00d19ac240341` |
| Source `confirmatory/SHA256SUMS` (holds local paths, not committed) | `ddb20326f5e7a1d7b74fcad12c72570a014f774ba4e2a8c74c59ed8eb8956b45` |

Integrity checks:

- All `3/3` Run 17 Section 6 code-freeze hashes match.
- `0` edits to `pilot/`, `docs/RUN17-PREREGISTRATION.md`, `docs/RUN16-RESULTS.md`, `docs/run16/`, or `.github/`.
- `0` local paths, secrets, case ids, or sealed ground truth in the committed files.

## 9. Discrepancies and notes

- The source confirmatory report holds `0` per-case `errors` entries. Run 16 removed `272` such entries. The Run 17 committed copy is byte-identical to its source, sha256 `36bcf609db6ea6563cc58e14e0014b718fa56e0353b69df16e08615d637382ee`.
- The source `confirmatory/SHA256SUMS` lists local paths. The committed `docs/run17/SHA256SUMS` lists file names only.
- `docs/RUN17-PREREGISTRATION.md` still reads "Status: DRAFT. This preregistration is not locked." Section 4.2 lists Set E values that stayed OPEN in that draft. This report records the Set E hashes in Section 2. It does not edit the preregistration.
- The stored Primary `H2` verdict string is `"cannot tell"`. Earlier chat summaries can write "can't tell". The meaning is the same.
