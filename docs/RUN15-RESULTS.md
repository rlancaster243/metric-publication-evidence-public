[register: ste-core]
# MPE Run 15 confirmatory results: sealed 2026 Set C dual-arm H2 with S3+ post-gate extraction

**Status: CANDIDATE FINDINGS. Russell owns paper findings per Protocol v2 Step 10.**

This report holds aggregates and hashes only. It holds no case ids, no per-case labels, no sealed ground truth, no prompts, and no adapter weights.

Russell approved the `$12.00` Run 15 budget cap. He then chose "Build, review in Solutions Architecture, and merge the `$0` Run 15 confirmatory results PR on main."

The preregistration is `docs/RUN15-PREREGISTRATION.md` (sha256 `66dbc663fcb6d8f4eca1c3c13f6f61d9942bf7fdc30f8753e3bbe7e09a1793e4`). This report does not change it.

## 1. Executive verdict

| Item | Reading |
|---|---|
| Stage 1, zero-shot Run 14b `epoch3` on `S3+`, Set A dev-only (`n = 132`) | `131/132` (`99.24%`), `0` false publishes, `0` false holds, `1` wrong reason. Diagnostic only. |
| Stage 2, pure `bf16` LoRA (`quantization=None`), Set A gate (`n = 132`) | **PASS**. HF `132/132`, `vLLM` `132/132`, `0` false publishes, `0` wrong reason. HF-vs-`vLLM` parity `132/132`. |
| Sealed 2026 Set C (`N = 204`, `k = 10` months), `GTL-S1(S3+)` | **204/204** (`100.0%`), 95% Wilson [`98.15%`, `100.0%`], `0` false publishes, `0` false holds, `0` wrong reason. |
| Sealed 2026 Set C, `GTL-B(S3+)` | `185/204` (`90.69%`), 95% Wilson [`85.91%`, `93.96%`], `0` false publishes, `0` false holds, `19` wrong reason. |
| Sealed 2026 Set C, `GTL-B(S0)` | `78/204` (`38.24%`), 95% Wilson [`31.84%`, `45.06%`], `0` false publishes, `48` false holds, `78` wrong reason. |
| Primary `H2`: `GTL-S1(S3+)` vs `GTL-B(S3+)` on stratum `C` (`n = 84`) | **"cannot tell"**. Accuracy `+22.619 pp`, 95% Newcombe-Wilson [`+0.1382`, `+0.3265`]. The efficiency bar fails on median latency (`4.724x`) and median cost (`0.794x`). |
| Secondary `H2`: `GTL-S1(S3+)` vs `GTL-B(S0)` on stratum `C` (`n = 84`) | **"cannot tell"**. Accuracy `+92.857 pp`, 95% Newcombe-Wilson [`+0.8411`, `+0.9669`]. Median latency passes (`5.812x`). Median cost fails (`3.404x`, warm cache). |
| Live-guarded verifier | `0` errors in `612` rows (`3` arms x `204`). |
| Spend | `$2.2145` of the `$12.00` cap. Nebius teardown verified: `0` instances, `0` disks. |

Both `H2` arms pass accuracy non-inferiority and false-publish safety. Both fail the `1/5` efficiency bar. Under the preregistered rule, a failed efficiency bar with non-inferior accuracy reads as **"cannot tell"**. The stored verdict string in `docs/run15/run15-setC_confirmatory_report.json` is `"cannot tell"`.

## 2. Provenance

| Item | Value |
|---|---|
| Repo | `rlancaster243/metric-publication-evidence`, base `main` @ `9f055b1847b897150c40bd6db54c7bdd4ac3c921` (PR #71) |
| Report `repo_commit` field | `9f055b1847b897150c40bd6db54c7bdd4ac3c921` |
| Base model | `Qwen/Qwen3.5-4B` rev `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a` |
| Tokenizer | `tokenizer.json` sha256 `5f9e4d4901a92b997e463c1f46055088b6cca5ca61a6522d1b9f64c4bb81cb42` |
| GPU | `1x H100 SXM`, preset `gpu-h100-sxm/1gpu-16vcpu-200gb`, image `ubuntu24.04-cuda13.0`, `$2.95/hr` |
| `vLLM` serving | `dtype=bfloat16`, `max_model_len=2048`, prefix caching on |
| System 2 consumer | `deepseek-flash` (returned model on all `528` logged HTTP calls) |
| Set C months | `2026-01` through `2026-10`, `k = 10` month clusters |
| Month provenance | `2026-01` through `2026-07` use TLC `data_reports_monthly.csv`. `2026-08` through `2026-10` use full-month parquet rollups. |
| Sealed Set C ground truth | Stored outside git. sha256 `2c3e6103cbc0c05557971541425c62ac4f272032e8f137563f7d31f2152f55e4`. |

### 2.1 Input hashes

| Input | sha256 |
|---|---|
| `train_2023_s3_plus_84.jsonl` | `0911a7f14771c0bd50e9a4d32c2afb477b5e9518c25dffee8259850e0633ee5d` |
| `val_2023_s3_plus_24.jsonl` | `41e23666d42858b8fe09c32a0770de0052f6582140ff1803e4d73b46a6d188ec` |
| `setA_s3_plus_132.jsonl` | `5b9bd52e6df78267868f09f05d055eb3718b3eb0c8bf714e54597960b9724db4` |
| `setC_gate_204.jsonl` | `dfe3af4fdf7a24b6f263b6c4244a130ee14230dcb1d1eb61c9fd4835884312f5` |
| `setC_s3_plus_132.jsonl` | `519803ea8ae9ef458b5c3e4cd48573ca545ea5b97048d8b33809231ed136dd6f` |

`docs/run15/run15-input_manifest_hashes.json` records `sealed_setC_ground_truth_opened: false` at input preparation.

## 3. Training-gate and checkpoint record

The training gate allows one change per run. The one change is pure `bf16` LoRA (`quantization=None`) on `S3+` prompts. The fixed comparator is Set A dev-only (`n = 132` gate-PASS), with required `132/132` (`0` FP, `0` WR) HF-vs-`vLLM` parity. The stop rule is early stop on `24/24` validation and `132/132` Set A, and abort Set C if Stage 2 fails parity.

| Item | Value |
|---|---|
| Run | `run1_bf16_lr2e4_ga8` (the only Stage 2 run) |
| Hyperparameters | `quantization=null`, `dtype=bfloat16`, `lora_r=16`, `lora_alpha=32`, `lora_dropout=0.05`, `lr=0.0002`, `grad_accum=8`, `seed=17`, `n_train=84`, `w_clean=1.5`, `w_hold=0.75` |
| Epochs | `6` planned, `2` run (early stop) |
| Epoch 1 | mean loss `0.37316`, `132.33 s` |
| Epoch 2 | mean loss `0.003264`, `27.38 s`, validation `24/24`, Set A HF `132/132` |
| Winning checkpoint | Epoch `2` |
| Total Stage 2 training time | `307.65 s` |

| Winning adapter file | sha256 | Bytes |
|---|---|---|
| `adapter_model.safetensors` | `73a79aa6820775e5503b58c5d00843c7a5bbef906ba7b84af4c0497424b1b63f` | `84972248` |
| `adapter_config.json` | `a081b46d47281762ea114839f9047541532d749331eac5d45c751e534c69c7f7` | `1210` |
| `README.md` | `bad2f0a09b2155ccd2fecc0471e4bcdf19d630291e3f98327fcad485e3299e20` | `5214` |

The Set C `GTL-S1(S3+)` summary records the same three adapter hashes. The adapter weights stay outside git.

HF-vs-`vLLM` parity on Set A: `132/132` matches, `0` diffs. Sequential-vs-batched `vLLM` exact matches: `132`.

## 4. Stage 1 and Stage 2 on Set A (dev-only)

| Stage | Adapter | Correct | FP | FH | WR | `vLLM` `c = 1` median ms | Batched ms/case |
|---|---|---|---|---|---|---|---|
| Stage 1 | Run 14b `epoch3` | `131/132` | `0` | `0` | `1` | `92.284` | `9.805` |
| Stage 2 | Run 15 `bf16` epoch 2, HF | `132/132` | `0` | `0` | `0` | n/a | n/a |
| Stage 2 | Run 15 `bf16` epoch 2, `vLLM` | `132/132` | `0` | `0` | `0` | `91.523` | `9.843` |

Set A is dev-only. These rows do not enter confirmatory scoring.

## 5. Sealed 2026 Set C results

The endpoint is right-reason correctness. Intervals are 95% Wilson intervals.

### 5.1 All cases and strata

| Stratum | `GTL-S1(S3+)` | `GTL-B(S3+)` | `GTL-B(S0)` |
|---|---|---|---|
| All (`204`) | `204/204` (`100.0%`) [`98.15%`, `100.0%`] | `185/204` (`90.69%`) [`85.91%`, `93.96%`] | `78/204` (`38.24%`) [`31.84%`, `45.06%`] |
| `S` (`36`) | `36/36` (`100.0%`) [`90.36%`, `100.0%`] | `36/36` (`100.0%`) [`90.36%`, `100.0%`] | `36/36` (`100.0%`) [`90.36%`, `100.0%`] |
| `T` (`36`) | `36/36` (`100.0%`) [`90.36%`, `100.0%`] | `36/36` (`100.0%`) [`90.36%`, `100.0%`] | `36/36` (`100.0%`) [`90.36%`, `100.0%`] |
| `C` (`84`) | `84/84` (`100.0%`) [`95.63%`, `100.0%`] | `65/84` (`77.38%`) [`67.35%`, `85.01%`] | `6/84` (`7.14%`) [`3.31%`, `14.72%`] |
| `CLEAN` (`48`) | `48/48` (`100.0%`) [`92.59%`, `100.0%`] | `48/48` (`100.0%`) [`92.59%`, `100.0%`] | `0/48` (`0.0%`) [`0.0%`, `7.41%`] |
| `C` memorizable (`42`) | `42/42` (`100.0%`) [`91.62%`, `100.0%`] | `23/42` (`54.76%`) [`39.95%`, `68.78%`] | `2/42` (`4.76%`) [`1.32%`, `15.79%`] |
| `C` non-memorizable (`42`) | `42/42` (`100.0%`) [`91.62%`, `100.0%`] | `42/42` (`100.0%`) [`91.62%`, `100.0%`] | `4/42` (`9.52%`) [`3.77%`, `22.07%`] |

`GTL-S1(S3+)` memorization gap on stratum `C`: `0` (`42/42` and `42/42`).

Error counts:

| Arm | False publishes | False holds | Wrong reason |
|---|---|---|---|
| `GTL-S1(S3+)` | `0` | `0` | `0` |
| `GTL-B(S3+)` | `0` | `0` | `19` (all on `C` memorizable) |
| `GTL-B(S0)` | `0` | `48` (all on `CLEAN`) | `78` (all on `C`) |

### 5.2 Verifier status

| Arm | Status |
|---|---|
| `GTL-S1(S3+)` | `PASS (204/204, 0 errors, pilot.run15.verifier.verify_live_guarded_row)` |
| `GTL-B(S3+)` | `PASS (204/204, 0 errors, pilot.run15.verifier.verify_live_guarded_row)` |
| `GTL-B(S0)` | `PASS (204/204, 0 errors, Run 14 guarded invariants per PA-Y1)` |

## 6. Dual-arm H2 on stratum C (`n = 84`, `k = 10`)

### 6.1 Accuracy and false publishes

| Comparison | `GTL-S1(S3+)` | Comparator | Difference | 95% Newcombe-Wilson | `k = 10` bootstrap | `k = 10` cluster-robust |
|---|---|---|---|---|---|---|
| Primary vs `GTL-B(S3+)` | `84/84` (`100.0%`) | `65/84` (`77.38%`) | `+22.619 pp` | [`+0.1382`, `+0.3265`] | [`+0.1807`, `+0.2706`] | [`+0.1798`, `+0.2726`] |
| Secondary vs `GTL-B(S0)` | `84/84` (`100.0%`) | `6/84` (`7.14%`) | `+92.857 pp` | [`+0.8411`, `+0.9669`] | [`+0.8889`, `+0.9762`] | [`+0.8814`, `+0.9758`] |

False-publish difference is `0.0` in both comparisons, with 95% Newcombe-Wilson [`-0.0437`, `+0.0437`].

All accuracy lower bounds are above `-0.15`. Accuracy non-inferiority holds in both comparisons.

### 6.2 Efficiency (preregistered median rule)

| Comparison | `GTL-S1(S3+)` median latency ms | Comparator median latency ms | Latency ratio | Latency `>= 5x` | `GTL-S1(S3+)` median cost | Comparator median cost | Cost ratio | Cost `>= 5x` |
|---|---|---|---|---|---|---|---|---|
| Primary vs `GTL-B(S3+)` | `134.325` | `634.549` | `4.724x` | no | `$0.00007389` | `$0.0000587` | `0.794x` | no |
| Secondary vs `GTL-B(S0)` | `134.325` | `780.675` | `5.812x` | yes | `$0.00007389` | `$0.00025151` | `3.404x` | no |

Mean-value sensitivity gives the same result. Primary mean latency ratio `4.795x`, mean cost ratio `0.905x`. Secondary mean latency ratio `5.941x`, mean cost ratio `3.493x`.

### 6.3 Verdicts

| Comparison | Median, Newcombe-Wilson | Median, `k = 10` bootstrap | Median, `k = 10` robust | Mean efficiency, Newcombe-Wilson |
|---|---|---|---|---|
| Primary | "cannot tell" | "cannot tell" | "cannot tell" | "cannot tell" |
| Secondary | "cannot tell" | "cannot tell" | "cannot tell" | "cannot tell" |

## 7. Efficiency findings

### 7.1 vLLM c = 1 fixed overhead

On Set A Stage 2, `vLLM` sequential `c = 1` median latency is `91.523 ms`. The batched `n = 132` run takes `1.2992 s`, or `9.843 ms` per case. The gap is fixed per-request overhead at `c = 1`.

On Set C stratum `C`, `GTL-S1(S3+)` median consumer time is `90.177 ms`. The median Lean gate time on stratum `C` is `42.34 ms` (mean `44.264 ms`). The median extract time is `1.084 ms`. Each row satisfies `latency_ms == gate_ms + extract_ms + consumer_ms`. The stratum `C` median total latency is `134.325 ms`.

Note: the preregistration Section 4.1 records a mean gate time of `46.72 ms` from the offline Lean gate check. The scored Set C rows give a stratum `C` median gate time of `42.34 ms`. This report uses the scored rows.

At `c = 1`, this overhead keeps `GTL-S1(S3+)` at `4.724x` against `GTL-B(S3+)`, below the `5x` bar. Against `GTL-B(S0)`, the latency ratio is `5.812x`, which passes.

### 7.2 DeepSeek prompt-cache effect on cost

| Pass | Arm | Prompt tokens | Cache-hit tokens | Cache-hit share |
|---|---|---|---|---|
| Scored | `GTL-B(S3+)` | `85,681` | `62,707` | `73.187%` |
| Scored | `GTL-B(S0)` | `3,969,890` | `3,944,059` | `99.349%` |
| Quarantined first pass | `GTL-B(S3+)` | `85,681` | `16,128` | `18.823%` |
| Quarantined first pass | `GTL-B(S0)` | `3,969,890` | `16,896` | `0.426%` |

The first DeepSeek pass is quarantined. All `264` of its rows are `format_failure` (`HOLD`/`FORMAT`), so it does not enter scoring. Its files end at 1:48:46 PM CST. The scored pass files are written from 1:50:39 PM CST to 1:51:21 PM CST. The scored `GTL-B(S0)` pass hit a warm prompt cache from the quarantined pass.

| `GTL-B(S0)` stratum `C` median cost | Value | `GTL-S1(S3+)` cost ratio |
|---|---|---|
| Scored, warm cache | `$0.00025151` | `3.404x` |
| Quarantined, cold cache | `$0.00893672` | `120.946x` |

The warm-cache cost fails the `5x` bar. The cold-cache figure is a sensitivity reading only. It does not change the preregistered verdict, which uses the scored rows.

## 8. Spend ledger

| Item | USD |
|---|---|
| Nebius GPU, successful H100 run (`1030 s` host wall) | `$0.8440` |
| Nebius GPU, two earlier stopped boots (`45 s` and `98 s`) | `$0.1172` |
| Nebius GPU total (`1,173 s` at `$2.95/hr`) | `$0.9612` |
| DeepSeek API, quarantined first pass (`264` calls: `$0.02292107` `S3+` + `$1.18790038` `S0`) | `$1.2108` |
| DeepSeek API, scored pass (`264` calls: `$0.00922684` `S3+` + `$0.03331445` `S0`) | `$0.0425` |
| DeepSeek API total | `$1.2533` |
| **Run 15 total** | **`$2.2145`** of `$12.00` |

The `45 s` and `98 s` boot durations are the values reported when those boots stopped. The Nebius operation history shows `3` Run 15 H100 instances. Each was deleted.

`GTL-S1(S3+)` consumer cost on Set C is `$0.009866`. This is local GPU time cost. It is inside the Nebius GPU total.

Teardown: the host log records `INSTANCE_COUNT 0` and `DISK_COUNT 0` after cleanup. A read-only Nebius list at report time also shows `0` instances and `0` disks.

## 9. Artifact manifest and integrity

Run 14b stores its evidence under `docs/run14b/` with a `SHA256SUMS` file. This report follows that pattern under `docs/run15/`. The repository has no `results/` directory. Run 14b committed no `records_*.jsonl` files. The Run 15 `records_*.jsonl` files hold case ids and per-case decisions, so they stay outside git.

| Committed file | sha256 | Source |
|---|---|---|
| `docs/run15/run15-setC_confirmatory_report.json` | `a6b970314cdd1d59b34dabed32ee34d04ef8f129d3d85a8d8fb8e1f30bc43ceb` | Byte-identical to source |
| `docs/run15/run15-stage2_summary.json` | `544273b4725d82bdea629b4bf55a8f5b5ca35776e861b09fee1129f43247f77b` | Byte-identical to source |
| `docs/run15/run15-setC_s1_summary.json` | `01662fe4bf4713897979686718c4c799aa25f9786cc243dec88ebc031d4a0ed8` | Byte-identical to source |
| `docs/run15/run15-gtl_b_run_summary.json` | `d54b170830752c8982a93152bffa93321e235e6eb8ccffe5be8a85bdbbe61599` | Byte-identical to source |
| `docs/run15/run15-gtl_b_quarantine_run_summary.json` | `c14938ba2977944d5670b9c558d54511ed097c8158817f3a802e358425a2d68b` | Byte-identical to source |
| `docs/run15/run15-input_manifest_hashes.json` | `a5e6c8c16ecd9933ea5daac27d38fe98fa293e4948b607ad268ea8c9bc7bf56d` | Byte-identical to source |
| `docs/run15/run15-stage1_summary.json` | `9c3e9a064dcb263cc78ae006cdd3ec953daf1662b3d77deea79f37896c229151` | Source `278aa33b4dd48b284ef42d7c58d25638a54d69740e16af8052ec63659ccf9982`. One `case_id` redacted. |
| `docs/run15/run15-training_gate_record.json` | `1ae86e134275dbbd7273966d2f72ffef6b4bc78c0c582726fd4cc4df14a52083` | Source `f87e5005f0b9d5ba889b2e965c6a8fbe67cddea75f4d654f2d99951f896ac723`. Two local checkpoint paths redacted. |

Source hashes of files that stay outside git:

| Outside-git file | sha256 |
|---|---|
| `records_gtl_s1_s3_plus_204.jsonl` | `5f468977a5b424de4a2246351387cfd514574ebfb9193472ce253e1a7f94ba7d` |
| `records_gtl_b_s3_plus_204.jsonl` | `45227508b73df798012b8f01d7b9003dbc3906999feb03cd1bd93554b6417988` |
| `records_gtl_b_s0_204.jsonl` | `fb853320d5dbff12daac77847c1ed1e7a306010f2167793ac64a18881c5cb8d3` |
| Scored `gtl_b/http_calls.jsonl` | `6cdd23affea24353182dd89eba339f0769027f5b342470eb7ddeb6bb3f890371` |
| Quarantined `http_calls.jsonl` | `e2ac100ca426723e9986c335562b66e03817d112380f8e8c0c34189b48f887ea` |
| `vm_wall_seconds.txt` | `0b2014c8d906613a2989879886ade8a81df90202beffa3ca18afea6c2953f5bb` |

Integrity checks:

- All `26/26` Run 14 Section 14 freeze hashes match.
- All `8/8` Run 15 Section 6 code-freeze hashes match.
- `0` edits to `pilot/run14/`, `docs/RUN14-PREREGISTRATION.md`, `docs/run14b/`, `docs/RUN15-PREREGISTRATION.md`, `pilot/run15/`, or `.github/`.
- `0` local paths, secrets, or sealed ground truth in the committed files.

## 10. Discrepancies and notes

- The quarantined run summary records `total_api_calls: 132` and `total_api_spend_usd: 1.1879`. Its `http_calls.jsonl` holds `264` calls. The row costs sum to `$1.210821444` across both arms. The spend ledger uses the row sums.
- The stored `H2` verdict string is `"cannot tell"`. Earlier chat summaries wrote "can't tell". The meaning is the same.
- `PA-Y1` stays open as a non-blocking note. The `GTL-B(S0)` rows passed the Run 14 guarded invariants. Gate `S3+` hash recomputation in `verify_live_guarded_row` is future live-runner wiring.
