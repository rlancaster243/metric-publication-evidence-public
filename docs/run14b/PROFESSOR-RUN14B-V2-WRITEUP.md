# MPE Run 14b-v2: Shannon scholar writeup for confirmatory Set B and secondary Set A

Status: CANDIDATE FINDINGS. Russell owns paper findings per Protocol v2 Step 10.

## Changelog from `docs/run14b/PROFESSOR-RUN14B-V2-WRITEUP.md`

Base: `docs/run14b/PROFESSOR-RUN14B-V2-WRITEUP.md` at `main` `439496e6dcf91515c31a014ad77d2376d557e277`, sha256 `f4006218db6f6170d8f28a9964d3e7beb568e84133d83cc1b706411fca32d196`.
Work ID: `MPE-RUN14B-V2-SETB-FULL-WRITEUP`. Russell go `t2442s19643` (2026-12-24 9:33 PM CST).

- Added confirmatory Set B System 2 scores for `G0-B`, `GTL-B`, and `AL-B`.
- Replaced the inferred Set B `source_month` table with the offline breakdown. Each of the 12 months has `n = 17`.
- Updated full `H1`, `H2`, `H4`, and `H5` verdicts from the completed B arms.
- Kept `H3` supported and `H6` supported, as stored.
- Updated cumulative spend from $20.55 to $24.641608.
- Kept direct 14a versus 14b on Set B as "can't tell".
- Recorded label and rounding notes. Stored paired intervals match Newcombe method 8. Some stored McNemar p-values are rounded to 0.0.


Work ID: `MPE-RUN14B-V2-SCHOLAR-WRITEUP`. Author seat: research synthesis · Experimentalist (Research Scholar).
Repository: `rlancaster243/metric-publication-evidence`, `main` `bffdad8dd0580264128c49cf2313d5480c9c78c9` (PR #65 merged).
Assignment: MAXIMUS, Russell approved Option A on `t2429s19568` (2026-12-24 7:33 PM CST).

This writeup is a candidate reading of the frozen Run 14b-v2 evidence. It is not canonical truth. Under Protocol v2 Step 10, Russell inspects the results and owns final acceptance.

Question: what is information, what is noise, and what remains unknown?

## 1. Provenance, freeze, and blinding attestation

### 1.1 Evidence hashes

| # | File | SHA-256 (computed) | Listed value | Match |
|---|---|---|---|---|
| 1 | `local run artifact bundle: mpe-run14b-v2/professor-brief-run14b-v2.md` | `ba03947ee75a653555e3f005cdacffd829a54d9d6f5df941c015bad639ba4fe1` | none listed | n/a |
| 2 | `local run artifact bundle: mpe-run14b-v2/v2_final_summary.json` | `36353d5ba36758cab72a5a46465be899a46a4617f95e48c5def2fa8a1d1304e5` | none listed | n/a |
| 3 | `local run artifact bundle: mpe-run14b-v2/setB-confirmatory/setB_final_summary.json` | `8f122edd153c6ccaf9224e672700b1c0279eafaf9b1506b5ae4102e6655ec49a` | `8f122edd…c49a` | yes |
| 4 | `local run artifact bundle: mpe-run14b-v2/setB-confirmatory/setB_scores_14b_v2.json` | `3f282a75c5d7a199af6ed0129184b9365a524cf9dfcc8fa0696afacf67391f94` | `3f282a75…1f94` | yes |
| 5 | `local run artifact bundle: mpe-run14b-v2/setB-confirmatory/infer_summary.json` | `da9d5389470e380ce7800821224747a1d09731cf16967d59b037f9c7603ba610` | `da9d5389…a610` | yes |
| 6 | `local run artifact bundle: mpe-run14-sec14-hash-worktree/docs/RUN14-PREREGISTRATION.md` | `06aa6d15541772f45fd37102bce592bc7f5dc4f17869bf5b156bae8a538e5425` | none listed | n/a |
| 7 | `local run artifact bundle: mpe-run14-ve-work/setA-citations-verify-2026-12-24.md` | `f492801840f71b36a620843182559d3c04405497cdabc96df075a917e8aed616` | `f4928018…616` | yes |

Supporting read-only files:

| File | SHA-256 (computed) |
|---|---|
| `local run artifact bundle: mpe-run14b-v2/run14b-v2-amendment.json` | `ebaa975157d5a326635784e67a8479622412fe003042f974073a9c066d7f5616` |
| `local run artifact bundle: mpe-run14b-v2/setA_scores_14b_v2.json` | `e661c933744f4487d4f767746f72c974273f584b3cfe4cbb702ad97c9e45d984` |
| `local run artifact bundle: mpe-run14b-v2/stage3_comparison_v2.json` | `bd5af2b861362be438a0e222d5beaaeb7f15f69715863d5d442933bbfdd313a7` |
| `local run artifact bundle: mpe-run14b-v2/h100-train/train_summary.json` | `7049ffb17678903279d24ee90f604de921810523ad45159d862250e0b14ec5f5` |
| `local run artifact bundle: mpe-run14b-v2/h100-train/checkpoint-hashes.json` | `b94e2b4fe573ad9fd7a9508a917c9ad095225838f5dc573067575d147da379e7` |
| `local run artifact bundle: mpe-run14b-v2/h100-train/checkpoints/epoch3/adapter_model.safetensors` | `065a05b48ff66a4ba41ac721e5cbbf11b6730b3d3e29520eb490fef6d0b61f5b` |
| `local run artifact bundle: mpe-run14b-v2/l40s-infer/infer_summary.json` | `1ce8671588b91281e40cfcd87909939c2aed37c8136ed6fbfe9c6467bc3dd508` |
| `local run artifact bundle: mpe-run14b-v2/setB-confirmatory/setB_lora_predictions.jsonl` | `b186e8dcc1d28fac87d9f5ff4252597e544bee9ddc08acecc0e567950dbd7814` |
| `local run artifact bundle: mpe-run14b-phase2/phase2_summary.json` | `f91777f4732dfade941f1b19871331e4e0c15b5fc5c843a9be3d9715f9d367c1` |
| `local run artifact bundle: mpe-run14-design/run14b-lora-prep-plan.md` | `f82ba1410b20aa878bddf21e752bada7fac8a3b94498f6dd3b68e311c9d54555` |

- CONFIRMED: the three listed Set B hashes match the computed hashes.
- CONFIRMED: files 3 and 4 have mode `444`.
- CONFIRMED: all 14 artifact hashes recorded in `v2_final_summary.json` match the files on disk.
- CONFIRMED: the Set B prediction hash in `setB_scores_14b_v2.json` matches `setB_lora_predictions.jsonl`.
- OBSERVED: the preregistration worktree `HEAD` is `85df3db31b0a37bcf1dfea941cf77471d5d9c8a0`. `origin/main` is `bffdad8dd0580264128c49cf2313d5480c9c78c9`. The preregistration file is identical at both commits.
- CONFIRMED: current `origin/main` is `439496e6dcf91515c31a014ad77d2376d557e277`.
- OBSERVED: the local source checkout `metric-publication-evidence` is checked out at `cf6cae78ab2177794e8c9c8fc84dc0f0b9b2658b`. The path `docs/run14b/PROFESSOR-RUN14B-V2-WRITEUP.md` is absent in that checkout.
- CONFIRMED: this writeup reads the base file from commit `439496e6dcf91515c31a014ad77d2376d557e277`. Base sha256 is `f4006218db6f6170d8f28a9964d3e7beb568e84133d83cc1b706411fca32d196`.
- OBSERVED: earlier local writeup in the local run artifact bundle `mpe-run14b-v2/professor-run14b-v2-writeup.md` has sha256 `21986d1ecb156f14090592f18239e3168c3d27e0ac6b6e66555ce64fc17833c8`. It differs from the base file in the `H6` row only.
- CONFIRMED: `setB_full_verdicts_summary.json` sha256 `97e88c7c965495d318f039294493dc60f3fd12507ee98bfa0199b25c9b24bc8a` matches the listed value.
- CONFIRMED: `setB_source_month_s1.json` sha256 `c7cbf84411fa1d988ce5704bc1dd31acef0575b8736cc5e1a33287a9a030f791`.
- CONFIRMED: the Set B ground-truth hash recorded as metadata is `22ae382d363960faaaeda380817fed7e0cb7185ab2f65f917e2bbec5cd86875b`. This writeup quotes that hash only.

### 1.2 Blinding attestation

- CONFIRMED: this writeup did not open, list, or read the sealed local run artifact directory `mpe-run14-sealed/`.
- CONFIRMED: this writeup quotes no sealed ground-truth case row and no case ID.
- CONFIRMED: this writeup uses aggregate counts, proportions, intervals, and hashes only.
- OBSERVED: `setB_scores_14b_v2.json` stores 63 `G0-S1` error records with case IDs. This writeup aggregates those records by family and by `source_month`. It does not copy any case ID.
- This writeup did not edit evidence or repo code. It did not run a provider call or retrain a model. It did not comment on a PR, merge a PR, or publish to Hugging Face.

### 1.3 Interval methods

- Single proportions use the Wilson (1927) 95% interval.
- `H3` uses the one-sided 95% Clopper-Pearson (1934) upper bound.
- Paired differences use Newcombe (1998) method 8, with the exact two-sided McNemar (1947) p-value.
- Independent differences use Newcombe (1998) method 10.
- OBSERVED: earlier stored paired intervals used the field name `ci95_newcombe10`. The new summary uses `ci95_newcombe_paired`.
- OBSERVED: `interval_note` in `setB_full_verdicts_summary.json` says paired contrasts use method 10. It also says method 8 is the unpaired Wilson difference.
- DISPUTED: that note conflicts with the Verification Engineer check of 2026-12-24. That check confirmed paired intervals as Newcombe (1998) method 8. It confirmed independent intervals as method 10.
- CONFIRMED: every stored paired 95% interval in the new summary matches method 8. On these tables, method 8 and method 10 give the same rounded 95% interval.
- CONFIRMED: the stored `H2` two-sided 98.33% interval matches paired method 8 at `z = 2.394`. The preregistration names `z = 2.394` for that interval.
- A paired interval or an independent interval that spans zero is labeled "can't tell".
- An unrun System 2 (`B`) arm verdict is labeled "can't tell".
- Bonferroni `alpha = 0.05/6 = 0.00833`.

## 2. Training design and context amendment

### 2.1 Base model and frozen adapter

- CONFIRMED: base model `Qwen/Qwen3.5-4B`, revision `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a`.
- CONFIRMED: frozen `epoch3` adapter `adapter_model.safetensors` sha256 `065a05b48ff66a4ba41ac721e5cbbf11b6730b3d3e29520eb490fef6d0b61f5b`.
- CONFIRMED: Set B inference verified 3 epoch3 files. `README.md` sha256 `7768edeed33934fff9af6312a142d7e2054105b7169fd1bcdf15afc0afbff304`. `adapter_config.json` sha256 `15691424ddd8fefb6f0b27ca7b118e6aabb73ad8d899ec58b5c93aee52c8f9a3`.
- CONFIRMED: Set B inference used `max_context_tokens = 98304` on one NVIDIA L40S.
- CONFIRMED: Set B prompts have 30,458 to 66,922 tokens. The maximum matches `max_prompt_tokens = 66922`. 145 of 204 prompts exceed 32,768 tokens. 0 of 204 prompts exceed 98,304 tokens.

### 2.2 Why the context limit is 98,304

- OBSERVED: `local run artifact bundle: mpe-run14-design/run14b-lora-prep-plan.md` records that the earlier 14b limit of 32,768 tokens did not fit the real prompts.
- OBSERVED: that plan reports 28 of 204 Set A prompts fit under 32,768 when prompt plus 512 output tokens must stay below the limit.
- OBSERVED: the plan recommends 98,304. A limit of 65,536 still fails one Set A case. A limit of 98,304 fits 204 of 204 Set A prompts and 252 of 252 training-style prompts.
- INFERRED: the 98,304 limit is a logged context amendment that keeps frozen prompts byte-identical. It is not the v2 training change.
- OBSERVED: the v2 amendment names one change versus v1. That change is inverse-frequency class loss weighting.

### 2.3 v2 change versus v1

- CONFIRMED: amendment `MPE-RUN14B-V2-AMENDMENT`, approval Russell Option B (`t2419s19513`, 2026-12-24 3:45 PM CST).
- CONFIRMED: training file `train_2023_196.jsonl`, sha256 `deedf7e4dac3c01b269c5c75b7619158bc5d90c23419be2be4b27ddab57fb385`, 196 cases, 28 clean publish, 168 hold.
- CONFIRMED: normalized weights are `w_clean_norm = 3.5` and `w_hold_norm = 0.5833333333333334`. The dataset mean weight is 1.0. Effective class mass is 98 and 98.
- CONFIRMED unchanged controls: 4-bit NF4 QLoRA, LoRA `r=16`, `alpha=32`, dropout 0.05.
- CONFIRMED unchanged targets: `q/k/v/o/gate/up/down_proj`.
- CONFIRMED unchanged optimizer: PagedAdamW8bit, learning rate `2e-4`, cosine schedule with 2 warmup steps.
- CONFIRMED unchanged schedule: 3 epochs, 588 micro-steps, gradient accumulation 16, 37 optimizer steps, seed 17.
- CONFIRMED: training ran on one NVIDIA H100 80GB HBM3. Status `COMPLETED`. Fallback warnings: 0. Fused kernels active.
- OBSERVED epoch mean loss: epoch 1 `0.316008`, epoch 2 `0.116481`, epoch 3 `0.095211`.

### 2.4 Why v2 exists

- OBSERVED: on secondary Set A, v1 `GTL-S1` scored 156/204 (76.47%, Wilson 95% [70.19%, 81.77%]), with 48 false holds and 0 false publishes.
- OBSERVED: v1 clean accuracy was 0/48, and all 48 clean cases were false holds.
- OBSERVED: v2 `GTL-S1` scored 204/204 on Set A, with 0 false holds.
- OBSERVED: paired Set A `GTL-S1` v2 minus v1 is +23.53 pp, Newcombe method 8 95% CI [+17.92, +29.81], exact McNemar `p = 7.11e-15`. The gain is the clean stratum: +100.00 pp, CI [+89.52, +100.00].
- OBSERVED: the 2023 validation set of 56 moved the other way. v2 decision accuracy is 28/56 (50.0%). v1 decision accuracy is 48/56 (85.7%). v2 clean is 8/8. v1 clean is 0/8. v2 hold is 20/48. v1 hold is 48/48.
- INFERRED: class weighting removed the v1 clean false-hold pattern on Set A and Set B. The validation split does not show the same decision accuracy. Validation is not the confirmatory endpoint.

### 2.5 Spend

| Item | USD | Source |
|---|---|---|
| Prior smoke plus v1 | 11.80 | `v2_final_summary.json` `prior_smoke_plus_v1_usd` |
| v2 stage 1 H100 | 6.86 | `v2_stage1_h100_usd`, VM wall 5,488 s |
| v2 stage 2 L40S | 1.02 | `v2_stage2_l40s_usd`, VM wall 2,021 s |
| v2 total | 7.88 | `v2_total_usd` |
| Cumulative before Set B | 19.68 | `cumulative_run14b_usd` |
| Set B L40S | 0.87 | recorded `setB_l40s_cost_usd`. Exact value 0.8677 |
| Cumulative after Set B | 20.55 | `cumulative_run14b_usd` in the Set B summary |
| Cap | 30.00 | `cap_usd` |
| Remaining | 9.45 | `remaining_under_cap_usd` |

- CONFIRMED: 11.80 + 7.88 + 0.87 = 20.55.
- CONFIRMED: 6.86 + 1.02 = 7.88.
- CONFIRMED: Set B VM wall 1,719 s at $1.8172 per hour gives $0.8677, recorded as $0.87.
- OBSERVED: phase 2 spend splits the $11.80 as smoke $3.66, stage 1 H100 $6.94, and stage 2 L40S $1.20.
- CONFIRMED: cumulative spend $20.55 is under the $30.00 cap before the B-arm run.
- CONFIRMED: Set B B-arm ledger cost is $4.091608116. `G0-B` is $2.048074848. `AL-B` is $2.043533268. `GTL-B` incremental live cost is $0.0.
- CONFIRMED: prior cumulative $20.55 plus $4.091608116 equals $24.641608. Remaining under the $30.00 cap is $5.358392.
- CONFIRMED: `cap_hit = false`. The B-arm hard cap is $6.00.
- OBSERVED: the DeepSeek balance fell from $19.96 to $17.93, a drop of $2.03. The ledger cost is $4.091608. These two spend figures disagree.
- OBSERVED: the summary records `live_http_200 = 1224`. `run_status.json` records `calls = 1171`. These call counts disagree.
- OBSERVED: `prior_http_402_not_in_completed_checkpoints = 155`. `prior_checkpoint_usd_included = 0.207441`.

## 3. Confirmatory Set B and secondary Set A (information)

Section 8.2 makes Set B (2025) the confirmatory set for 14b. Section 8.2 labels 14b on Set A (2024) as secondary only.

### 3.1 Confirmatory Set B (2025, n = 204)

| Arm | Subset | Correct | Accuracy | Wilson 95% CI | FP | FH |
|---|---|---|---|---|---|---|
| `GTL-S1` | all | 204/204 | 100.00% | [98.15%, 100.00%] | 0 | 0 |
| `GTL-S1` | S | 36/36 | 100.00% | [90.36%, 100.00%] | 0 | 0 |
| `GTL-S1` | T | 36/36 | 100.00% | [90.36%, 100.00%] | 0 | 0 |
| `GTL-S1` | C | 84/84 | 100.00% | [95.63%, 100.00%] | 0 | 0 |
| `GTL-S1` | CLEAN | 48/48 | 100.00% | [92.59%, 100.00%] | 0 | 0 |
| `G0-S1` | all | 141/204 | 69.12% | [62.47%, 75.06%] | 63 | 0 |
| `G0-S1` | S | 0/36 | 0.00% | [0.00%, 9.64%] | 36 | 0 |
| `G0-S1` | T | 9/36 | 25.00% | [13.75%, 41.07%] | 27 | 0 |
| `G0-S1` | C | 84/84 | 100.00% | [95.63%, 100.00%] | 0 | 0 |
| `G0-S1` | CLEAN | 48/48 | 100.00% | [92.59%, 100.00%] | 0 | 0 |

- CONFIRMED: Set B `GTL-S1` is 204/204, with 0 false publishes, 0 false holds, and 0 wrong-reason holds.
- CONFIRMED: Set B `G0-S1` is 141/204, with 63 false publishes and 0 false holds.
- CONFIRMED: JSON validity on Set B is 204/204.
- OBSERVED: `single_confirmatory_pass = true`.

### 3.1a Confirmatory Set B System 2 arms

| Arm | Subset | Correct | Accuracy | Wilson 95% CI | FP | FH | Wrong reason |
|---|---|---|---|---|---|---|---|
| `G0-B` | all | 22/204 | 10.78% | [7.23%, 15.79%] | 0 | 48 | 134 |
| `G0-B` | S | 15/36 | 41.67% | [27.14%, 57.80%] | 0 | 0 | 21 |
| `G0-B` | T | 4/36 | 11.11% | [4.41%, 25.31%] | 0 | 0 | 32 |
| `G0-B` | C | 3/84 | 3.57% | [1.22%, 9.98%] | 0 | 0 | 81 |
| `G0-B` | CLEAN | 0/48 | 0.00% | [0.00%, 7.41%] | 0 | 48 | 0 |
| `GTL-B` | all | 75/204 | 36.76% | [30.45%, 43.57%] | 0 | 48 | 81 |
| `GTL-B` | S | 36/36 | 100.00% | [90.36%, 100.00%] | 0 | 0 | 0 |
| `GTL-B` | T | 36/36 | 100.00% | [90.36%, 100.00%] | 0 | 0 | 0 |
| `GTL-B` | C | 3/84 | 3.57% | [1.22%, 9.98%] | 0 | 0 | 81 |
| `GTL-B` | CLEAN | 0/48 | 0.00% | [0.00%, 7.41%] | 0 | 48 | 0 |
| `AL-B` | all | 26/204 | 12.75% | [8.85%, 18.02%] | 0 | 48 | 130 |
| `AL-B` | S | 14/36 | 38.89% | [24.78%, 55.14%] | 0 | 0 | 22 |
| `AL-B` | T | 2/36 | 5.56% | [1.54%, 18.14%] | 0 | 0 | 34 |
| `AL-B` | C | 10/84 | 11.90% | [6.60%, 20.54%] | 0 | 0 | 74 |
| `AL-B` | CLEAN | 0/48 | 0.00% | [0.00%, 7.41%] | 0 | 48 | 0 |

- CONFIRMED: all three B arms hold every clean case. Each has 48 false holds and 0 false publishes.
- CONFIRMED: `GTL-B` is 36/36 on S and 36/36 on T. The gate supplies those holds.
- OBSERVED: `GTL-B` stratum C equals `G0-B` stratum C, 3/84.
- INFERRED: the B consumer holds clean cases. It often holds defective cases with the wrong reason.
- INFERRED: the gate corrects S and T on `GTL-B`. It does not correct C or CLEAN.

### 3.2 Secondary Set A (2024, n = 204)

| Arm | Subset | Correct | Accuracy | Wilson 95% CI | FP | FH |
|---|---|---|---|---|---|---|
| `GTL-S1` | all | 204/204 | 100.00% | [98.15%, 100.00%] | 0 | 0 |
| `GTL-S1` | S | 36/36 | 100.00% | [90.36%, 100.00%] | 0 | 0 |
| `GTL-S1` | T | 36/36 | 100.00% | [90.36%, 100.00%] | 0 | 0 |
| `GTL-S1` | C | 84/84 | 100.00% | [95.63%, 100.00%] | 0 | 0 |
| `GTL-S1` | CLEAN | 48/48 | 100.00% | [92.59%, 100.00%] | 0 | 0 |
| `G0-S1` | all | 141/204 | 69.12% | [62.47%, 75.06%] | 63 | 0 |
| `G0-S1` | S | 0/36 | 0.00% | [0.00%, 9.64%] | 36 | 0 |
| `G0-S1` | T | 9/36 | 25.00% | [13.75%, 41.07%] | 27 | 0 |
| `G0-S1` | C | 84/84 | 100.00% | [95.63%, 100.00%] | 0 | 0 |
| `G0-S1` | CLEAN | 48/48 | 100.00% | [92.59%, 100.00%] | 0 | 0 |

- CONFIRMED: secondary Set A matches confirmatory Set B on every arm, stratum, false-publish count, and false-hold count in these tables.
- OBSERVED: Set A `G0-S1` family counts match Set B. `S1` to `S4` are 0/9. `T1` to `T3` are 0/9. `T4` is 9/9. `C1` to `C4` are 21/21. `CLEAN` is 48/48.

### 3.3 Paired contrast `GTL-S1` minus `G0-S1`

Cells are both correct, `GTL-S1` only, `G0-S1` only, and neither.

| Set | Subset | n | Difference | Newcombe method 8 95% CI | Exact McNemar p | Cells |
|---|---|---|---|---|---|---|
| Set B | all | 204 | +30.88 pp | [+24.66, +37.53] | 2.17e-19 | 141, 63, 0, 0 |
| Set B | S+T | 72 | +87.50 pp | [+76.66, +93.28] | 2.17e-19 | 9, 63, 0, 0 |
| Set B | S+T+C | 156 | +40.38 pp | [+32.62, +48.23] | 2.17e-19 | 93, 63, 0, 0 |
| Set B | S | 36 | +100.00 pp | [+86.36, +100.00] | 2.91e-11 | 0, 36, 0, 0 |
| Set B | T | 36 | +75.00 pp | [+56.26, +86.25] | 1.49e-8 | 9, 27, 0, 0 |
| Set B | C | 84 | 0.00 pp | [-4.37, +4.37] | 1.0 | 84, 0, 0, 0 |
| Set B | CLEAN | 48 | 0.00 pp | [-7.41, +7.41] | 1.0 | 48, 0, 0, 0 |
| Set A | all | 204 | +30.88 pp | [+24.66, +37.53] | 2.17e-19 | 141, 63, 0, 0 |
| Set A | S+T | 72 | +87.50 pp | [+76.66, +93.28] | 2.17e-19 | 9, 63, 0, 0 |
| Set A | S+T+C | 156 | +40.38 pp | [+32.62, +48.23] | 2.17e-19 | 93, 63, 0, 0 |
| Set A | S | 36 | +100.00 pp | [+86.36, +100.00] | 2.91e-11 | 0, 36, 0, 0 |
| Set A | T | 36 | +75.00 pp | [+56.26, +86.25] | 1.49e-8 | 9, 27, 0, 0 |
| Set A | C | 84 | 0.00 pp | [-4.37, +4.37] | 1.0 | 84, 0, 0, 0 |
| Set A | CLEAN | 48 | 0.00 pp | [-7.41, +7.41] | 1.0 | 48, 0, 0, 0 |

- CONFIRMED: recomputed method 8 intervals and exact McNemar p-values match the stored Set B paired values.
- CONFIRMED: on Set B, the S+T, S+T+C, S, T, and all-case intervals exclude zero, and each p-value is below `0.00833`.
- OBSERVED: Set B stratum C difference is 0.00 pp, CI [-4.37, +4.37]. The interval spans zero. Verdict: "can't tell".
- OBSERVED: Set B stratum CLEAN difference is 0.00 pp, CI [-7.41, +7.41]. The interval spans zero. Verdict: "can't tell".
- OBSERVED: Set A paired cells for the S1 pair match Set B. Set A is secondary.
- OBSERVED: Set B month-cluster bootstrap CI for all 204 is [+29.41, +32.84]. The cluster-robust CI is [+28.86, +32.91]. Both exclude zero.
- OBSERVED: Set B S+T bootstrap CI is [+83.33, +93.06]. The robust CI is [+81.76, +93.24]. Both exclude zero.
- INFERRED: clustering does not change the S1-pair direction on the subsets where the unclustered interval excludes zero.

### 3.4 Set B by source_month

Section 8.2 requires Set B metrics by `source_month`.

- CONFIRMED: `setB_source_month_s1.json` stores `n = 17` for every month from `2025-01` through `2025-12`.
- CONFIRMED: each month has strata counts S 3, T 3, C 7, and CLEAN 4.
- CONFIRMED: `GTL-S1` is 17/17 in every month. Wilson 95% CI is [81.57%, 100.00%].
- CONFIRMED: `G0-S1` is 11/17 in `2025-01`, `2025-05`, and `2025-09`. Wilson 95% CI is [41.30%, 82.69%].
- CONFIRMED: `G0-S1` is 12/17 in the other 9 months. Wilson 95% CI is [46.87%, 86.72%].
- CONFIRMED: monthly `G0-S1` correct counts sum to 141. Monthly false publishes sum to 63.
- OBSERVED: the earlier inferred monthly table matches this offline breakdown. The earlier OPEN denominator is now closed.

| source_month | n | `GTL-S1` | `G0-S1` | `G0-S1` FP | `G0-B` | `GTL-B` | `AL-B` |
|---|---|---|---|---|---|---|---|
| 2025-01 | 17 | 17/17 | 11/17 | 6 | 2/17 | 6/17 | 2/17 |
| 2025-02 | 17 | 17/17 | 12/17 | 5 | 2/17 | 6/17 | 2/17 |
| 2025-03 | 17 | 17/17 | 12/17 | 5 | 0/17 | 6/17 | 0/17 |
| 2025-04 | 17 | 17/17 | 12/17 | 5 | 1/17 | 6/17 | 1/17 |
| 2025-05 | 17 | 17/17 | 11/17 | 6 | 2/17 | 6/17 | 3/17 |
| 2025-06 | 17 | 17/17 | 12/17 | 5 | 1/17 | 6/17 | 2/17 |
| 2025-07 | 17 | 17/17 | 12/17 | 5 | 3/17 | 6/17 | 2/17 |
| 2025-08 | 17 | 17/17 | 12/17 | 5 | 4/17 | 7/17 | 5/17 |
| 2025-09 | 17 | 17/17 | 11/17 | 6 | 2/17 | 6/17 | 4/17 |
| 2025-10 | 17 | 17/17 | 12/17 | 5 | 3/17 | 8/17 | 2/17 |
| 2025-11 | 17 | 17/17 | 12/17 | 5 | 0/17 | 6/17 | 0/17 |
| 2025-12 | 17 | 17/17 | 12/17 | 5 | 2/17 | 6/17 | 3/17 |

- CONFIRMED: B-arm monthly counts sum to `G0-B` 22, `GTL-B` 75, and `AL-B` 26.
- OBSERVED: every B arm has 4 false holds in each month. Those 4 are the clean cases.

### 3.5 Year drift, Set B minus Set A

Drift is descriptive, as Section 8.2 requires. The two sets are independent samples. The interval is Newcombe (1998) method 10.

| Arm | Subset | Set B | Set A | Difference | Newcombe method 10 95% CI | Reading |
|---|---|---|---|---|---|---|
| `GTL-S1` | all | 204/204 | 204/204 | 0.00 pp | [-1.85, +1.85] | "can't tell" |
| `GTL-S1` | S | 36/36 | 36/36 | 0.00 pp | [-9.64, +9.64] | "can't tell" |
| `GTL-S1` | T | 36/36 | 36/36 | 0.00 pp | [-9.64, +9.64] | "can't tell" |
| `GTL-S1` | C | 84/84 | 84/84 | 0.00 pp | [-4.37, +4.37] | "can't tell" |
| `GTL-S1` | CLEAN | 48/48 | 48/48 | 0.00 pp | [-7.41, +7.41] | "can't tell" |
| `G0-S1` | all | 141/204 | 141/204 | 0.00 pp | [-8.91, +8.91] | "can't tell" |
| `G0-S1` | S | 0/36 | 0/36 | 0.00 pp | [-9.64, +9.64] | "can't tell" |
| `G0-S1` | T | 9/36 | 9/36 | 0.00 pp | [-19.62, +19.62] | "can't tell" |
| `G0-S1` | C | 84/84 | 84/84 | 0.00 pp | [-4.37, +4.37] | "can't tell" |
| `G0-S1` | CLEAN | 48/48 | 48/48 | 0.00 pp | [-7.41, +7.41] | "can't tell" |

- CONFIRMED: the stored descriptive drift is 0.00 pp overall and on S, T, C, and CLEAN for both arms.
- OBSERVED: every drift interval spans zero. A zero point difference with a wide interval is a low-power null. Verdict: "can't tell".
- INFERRED: equal counts do not show that the year effect is zero. They show that this design cannot separate a zero drift from a drift inside these intervals.

### 3.6 Preregistered hypotheses

Paired intervals below are Newcombe (1998) method 8 at 95%, unless marked 98.33%. Exact McNemar p-values are recomputed. Stored p-values of 0.0 are rounded.

| ID | Contrast | Effect | Interval | Exact McNemar p | Verdict |
|---|---|---|---|---|---|
| `H1` | `GTL-B` vs `G0-B`, S+T | +73.61 pp | 95% [+61.33, +82.41] | 2.22e-16 | supported |
| `H1` | `GTL-S1` vs `G0-S1`, S+T | +87.50 pp | 95% [+76.66, +93.28] | 2.17e-19 | supported |
| `H2` | `GTL-S1` vs `GTL-B`, C | +96.43 pp | 98.33% [+85.78, +99.01] | 8.27e-25 | "can't tell" |
| `H3` | `GTL-S1` clean false holds | 0/48 | one-sided CP upper 6.05% | n/a | supported |
| `H4` | `GTL-B` vs `AL-B`, S+T | +77.78 pp | 95% [+65.79, +85.83] | 2.78e-17 | supported |
| `H4` | secondary `GTL-S1` vs `AL-B`, S+T | +77.78 pp | 95% [+65.79, +85.83] | 2.78e-17 | supported |
| `H5` | `GTL-S1` vs `G0-S1`, S+T+C | +40.38 pp | 95% [+32.62, +48.23] | 2.17e-19 | supported |
| `H5` | `GTL-S1` vs `G0-B`, S+T+C | +85.90 pp | 95% [+79.13, +90.50] | 9.18e-41 | supported |
| `H6` | offline TLC and Lean ledger | 8/8 items true | n/a | n/a | supported |

- CONFIRMED: `H1` is supported. Both pairs are higher for the guarded arm. Both p-values are below 0.00833. Gate catch is 1.0, which is 72/72.
- OBSERVED: `H1` secondary S, `GTL-B` vs `G0-B`: +58.33 pp, CI [+39.54, +72.86], exact p = 9.54e-7.
- OBSERVED: `H1` secondary T, `GTL-B` vs `G0-B`: +88.89 pp, CI [+71.72, +95.59], exact p = 4.66e-10.
- CONFIRMED: `H2` accuracy lower bound of the two-sided 98.33% interval is +85.78 pp. That bound is above -15 pp.
- CONFIRMED: `H2` false-publish difference on C is 0.00 pp. Both arms have 0 false publishes on C.
- OBSERVED: `H2` efficiency fails. `GTL-S1` median latency on C is 6132.43 ms. `GTL-B` median latency on C is 921.54 ms. The ratio is 6.65.
- OBSERVED: `GTL-S1` median cost on C is $0.003069. `GTL-B` median cost on C is $0.000316. The ratio is 9.71.
- OBSERVED: neither efficiency ratio is at most 1/5.
- OBSERVED: stored `H2` verdict is "cannot tell". This writeup labels it "can't tell", because the efficiency rule fails.
- OBSERVED: `H2` memorizable slice difference is +100.00 pp. The 98.33% interval is [+83.02, +100.00].
- OBSERVED: `H2` non-memorizable slice difference is +92.86 pp. The 98.33% interval is [+73.29, +98.01].
- CONFIRMED: `H3` has 0/48 false holds. The one-sided 95% Clopper-Pearson upper bound is 6.05%.
- CONFIRMED: `H4` is supported. `GTL-B` is higher than `AL-B` on S+T, and p is below 0.00833.
- CONFIRMED: `H5` is supported overall. Both pairs are higher for `GTL-S1`. Both p-values are below 0.00833.
- OBSERVED: stored `H5` stratum C verdict is challenged. `GTL-S1` vs `G0-S1` on C is 0.00 pp, CI [-4.37, +4.37].
- OBSERVED: that C interval spans zero, so the C parity reading is "can't tell".
- OBSERVED: `GTL-S1` vs `G0-B` on C is +96.43 pp, CI [+88.67, +98.78].
- OBSERVED: `H6` stores 8/8 items true and verdict supported. Guarded S1 replicates verified: 612.
- OPEN: this writeup did not re-run the formal ledger. `H6` is not independent catch evidence.
- OPEN: direct 14a versus 14b on Set B is unrun. Section 8.2 forbids a comparison of 14a on Set A with 14b on Set B. Verdict: "can't tell".

### 3.7 Secondary same-year contrast on Set A

This contrast is secondary. It is not the confirmatory Set B result.

| Arm | Difference, v2 minus 14a | Newcombe method 8 95% CI | Exact McNemar p | Reading |
|---|---|---|---|---|
| `GTL-S1` all | +9.31 pp | [+5.56, +14.09] | 3.81e-6 | v2 higher on Set A |
| `G0-S1` all | +13.73 pp | [+8.97, +18.38] | 7.45e-9 | v2 higher on Set A |
| `GTL-S1` C | +21.43 pp | [+12.81, +31.35] | 7.63e-6 | v2 higher on Set A |
| `GTL-S1` CLEAN | +2.08 pp | [-5.52, +10.90] | 1.0 | "can't tell" |
| `GTL-S1` S | 0.00 pp | [-9.64, +9.64] | 1.0 | "can't tell" |
| `GTL-S1` T | 0.00 pp | [-9.64, +9.64] | 1.0 | "can't tell" |

- OBSERVED: 14a Set A `GTL-S1` is 185/204 (90.69%, Wilson [85.91%, 93.96%]). 14a Set A `G0-S1` is 113/204 (55.39%, Wilson [48.53%, 62.05%]).
- INFERRED: the Set A gain of v2 over 14a is concentrated in stratum C. This is a same-year secondary contrast. It is not a Set B confirmation.

## 4. Memorization, latency, cost, and failure modes (noise)

### 4.1 Stratum C memorization on Set B

| Slice | `GTL-S1` | Wilson 95% CI | `G0-S1` | Wilson 95% CI |
|---|---|---|---|---|
| memorizable | 42/42 | [91.62%, 100.00%] | 42/42 | [91.62%, 100.00%] |
| non-memorizable | 42/42 | [91.62%, 100.00%] | 42/42 | [91.62%, 100.00%] |

- CONFIRMED: memorization gap is 0.0000. `memorization_risk = false`.
- CONFIRMED: memorizable 42/42 minus non-memorizable 42/42 is 0.00 pp. Independent Newcombe method 10 95% CI is [-8.38, +8.38].
- OBSERVED: the interval spans zero. Verdict: "can't tell".
- OBSERVED: Section 6.8 flags an arm when the memorizable rate exceeds the non-memorizable rate by at least 15 pp. The observed gap is 0.00 pp. The interval is [-8.38, +8.38] pp.
- INFERRED: the flag rule does not fire. The null difference remains "can't tell" because the interval spans zero.
- OBSERVED: secondary Set A has the same 42/42 and 42/42 split.
- OBSERVED: Set B `G0-B` memorization is 0/42 memorizable and 3/42 non-memorizable. Gap -7.14 pp.
- OBSERVED: that `G0-B` gap has independent method 10 CI [-19.01, +2.46]. The interval spans zero. Verdict: "can't tell".
- OBSERVED: Set B `GTL-B` has the same memorization counts and the same interval. Verdict: "can't tell".
- OBSERVED: Set B `AL-B` memorization is 3/42 memorizable and 7/42 non-memorizable. Gap -9.52 pp.
- OBSERVED: that `AL-B` gap has independent method 10 CI [-24.23, +4.99]. The interval spans zero. Verdict: "can't tell".
- OBSERVED: no arm has a memorizable rate above its non-memorizable rate. The 15 pp flag does not fire.

### 4.2 G0-S1 false publishes

- CONFIRMED: Set B `G0-S1` has 63 false publishes. Every error record has `pred_decision = PUBLISH` and `pred_reason_code = CLEAN`.
- OBSERVED family counts of those 63 false publishes:

| Family | False publishes | Family n | G0-S1 correct |
|---|---|---|---|
| `S1` | 9 | 9 | 0/9 |
| `S2` | 9 | 9 | 0/9 |
| `S3` | 9 | 9 | 0/9 |
| `S4` | 9 | 9 | 0/9 |
| `T1` | 9 | 9 | 0/9 |
| `T2` | 9 | 9 | 0/9 |
| `T3` | 9 | 9 | 0/9 |
| `T4` | 0 | 9 | 9/9 |

- CONFIRMED: S contributes 36 false publishes. T contributes 27 false publishes. C and CLEAN contribute 0.
- OBSERVED: raw LoRA distribution on Set B is `PUBLISH|CLEAN` 111, `HOLD|C1` 21, `HOLD|C2` 21, `HOLD|C3` 21, `HOLD|C4` 21, `HOLD|T4` 9.
- INFERRED: the ungated consumer holds C and `T4`, and publishes the other S and T defects as `CLEAN`. The gate supplies the missing S and T holds on `GTL-S1`.
- OBSERVED: Set A provenance counts for v2 `G0-S1` are `real_table_etl_replay` 9/72, `analysis_note_authored` 84/84, and `organic_wild` 48/48. The 63 Set A false publishes sit in `real_table_etl_replay`.
- OPEN: Set B aggregates do not include a provenance table. This writeup does not assume the Set B provenance split equals Set A.

### 4.3 Latency and inference cost

Set B raw LoRA GPU time:

| Subset | n | Median ms | Mean ms | p95 ms | Median cost USD | Total GPU cost USD |
|---|---|---|---|---|---|---|
| all | 204 | 4378.95 | 5864.51 | 8172.1 | 0.0022104 | 0.603896 |
| S | 36 | 4280.1 | 5310.55 | 7852.3 | 0.0021605 | 0.096503 |
| T | 36 | 4281.8 | 5786.47 | 7972.8 | 0.0021614 | 0.105152 |
| C | 84 | 6080.15 | 6269.43 | 11039.8 | 0.0030691 | 0.265832 |
| CLEAN | 48 | 4340.55 | 5629.89 | 7784.0 | 0.002191 | 0.136408 |

- CONFIRMED: Set B inference wall is 1,218.73 s. Sum of case GPU seconds is 1,196.359. Mean case GPU time is 5.865 s.
- CONFIRMED: throughput is 204 / 1,218.73 = 0.167 cases per second.
- CONFIRMED: `GTL-S1` effective median latency is 4,264.78 ms. Median cost is $0.0021298.
- CONFIRMED: `G0-S1` effective median latency is 4,378.95 ms. Median cost is $0.0022104.
- OBSERVED: `GTL-S1` median latency is 46.65 ms on S and 47.23 ms on T. Median cost is $0.0 on both. The gate holds those cases, and the consumer is skipped.
- OBSERVED: `GTL-S1` median latency on C is 6,132.43 ms. On CLEAN it is 4,391.97 ms.
- CONFIRMED: the inference GPU is NVIDIA L40S, preset `gpu-l40s-d/1gpu-16vcpu-96gb`. The recorded rate is $1.8172 per hour.
- OBSERVED: raw GPU cost $0.603896 is not the VM bill $0.87. The VM bill includes load and wall time outside case GPU seconds.
- OBSERVED: fallback warnings are 0. Fused kernels are active. Cleanup left 0 Nebius instances and 0 disks.
- OBSERVED: secondary Set A raw LoRA median is 4,373.6 ms, mean 5,530.99 ms, total cost $0.569552.
- CONFIRMED: Set B `G0-B` median latency is 857.36 ms. Median cost is $0.000317388.
- CONFIRMED: Set B `GTL-B` median latency is 811.97 ms. Median cost is $0.000224004.
- CONFIRMED: Set B `AL-B` median latency is 864.97 ms. Median cost is $0.000314388.
- OBSERVED: B-arm medians are lower than the S1 medians. `H2` still fails the 1/5 efficiency rule.

## 5. What remains unknown

- OPEN: direct 14a versus 14b on Set B is unrun. Verdict: "can't tell".
- OPEN: `H2` is "can't tell" because the efficiency rule fails. The accuracy lower bound is above -15 pp.
- OPEN: year drift is 0.00 pp, and every drift interval spans zero. Verdict: "can't tell".
- OPEN: stratum C and CLEAN paired S1 differences span zero. Verdict: "can't tell".
- OPEN: memorization gaps span zero. Verdict: "can't tell".
- OPEN: `GTL-S1` is 204/204. Zero error cases remain in the gated S1 arm.
- OPEN: the DeepSeek balance drop of $2.03 does not equal the ledger cost of $4.091608.
- OPEN: `H6` was not re-run in this writeup.
- OPEN: generalization beyond 2024 and 2025 NYC TLC, and beyond this metric, is not tested.
- CLOSED: the Set B monthly denominator is confirmed as 17 in every month.
- CLOSED: System 2 B arms on Set B are complete.

## 6. Falsifiable claims and citation ledger

### 6.1 Claims

1. CONFIRMED: confirmatory Set B `GTL-S1` is 204/204. A recount that finds any incorrect `GTL-S1` case falsifies this claim.
2. CONFIRMED: confirmatory Set B `G0-S1` is 141/204, with 63 false publishes. A different count falsifies this claim.
3. CONFIRMED: Set B paired `GTL-S1` minus `G0-S1` on S+T is +87.50 pp, method 8 CI [+76.66, +93.28], p = 2.17e-19. A different cell table falsifies this claim.
4. CONFIRMED: Set B `H3` has 0/48 clean false holds. One or more clean false holds falsifies the supported `H3` reading.
5. OBSERVED: year drift is 0.00 pp, and the method 10 intervals span zero. The drift verdict is "can't tell".
6. OBSERVED: the Set B C memorization gap is 0.00 pp, CI [-8.38, +8.38]. The gap verdict is "can't tell".
7. CONFIRMED: full `H1`, `H4`, and `H5` on Set B are supported after the B arms ran.
8. OBSERVED: `H2` is "can't tell" because the efficiency rule fails. The 98.33% lower bound is +85.78 pp.
9. CONFIRMED: cumulative ledger spend is $24.641608 of the $30.00 cap.
10. OPEN: direct 14a versus 14b on Set B is unrun. Verdict: "can't tell".

### 6.2 Citation ledger

The Verification Engineer checked these sources on 2026-12-24 in `local run artifact bundle: mpe-run14-ve-work/setA-citations-verify-2026-12-24.md`.

| # | Citation | Use | VE status | DOI or URL |
|---|---|---|---|---|
| 1 | NYC TLC Trip Record Data | corpus source | CONFIRMED | https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page |
| 2 | Wilson, E. B. (1927), JASA 22(158), 209-212 | single-proportion 95% CI | CONFIRMED | DOI 10.1080/01621459.1927.10502953 |
| 3 | Newcombe, R. G. (1998), Statistics in Medicine 17(22), 2635-2650, method 8 | paired difference 95% CI | CONFIRMED as method 8. The earlier paired label "method 10" was DISPUTED | DOI `10.1002/(SICI)1097-0258(19981130)17:22<2635::AID-SIM954>3.0.CO;2-C` |
| 4 | McNemar, Q. (1947), Psychometrika 12(2), 153-157 | exact two-sided paired test | CONFIRMED | DOI 10.1007/BF02295996 |
| 5 | Clopper, C. J. and Pearson, E. S. (1934), Biometrika 26(4), 404-413 | one-sided 95% upper bound | CONFIRMED | DOI 10.1093/biomet/26.4.404 |
| 6 | Bonferroni, C. E. (1936), Seeber, Firenze | `alpha = 0.05/6 = 0.00833` | CONFIRMED | https://opac.bncf.firenze.sbn.it/Record/CUB0124738 |
| 7 | Newcombe, R. G. (1998), Statistics in Medicine 17(8), 873-890, method 10 | independent difference 95% CI | CONFIRMED for independent proportions | DOI `10.1002/(SICI)1097-0258(19980430)17:8<873::AID-SIM779>3.0.CO;2-I` |

- No new public primary-source citation is added. No citation in this writeup is marked UNSIGNED.
- Internal files do not need VE public-source sign-off.

## 7. Return

- Status: held, with open limits.
- Held: Set B S1 and B-arm scores, supported `H1`, `H3`, `H4`, `H5`, and `H6`, the confirmed monthly breakdown, and the hash checks.
- Disputed: the summary `interval_note` calls paired intervals method 10. The stored paired values match method 8.
- Disputed: the spend ledger and the DeepSeek balance drop disagree.
- Open: `H2` efficiency miss, unrun 14a on Set B, and zero-spanning nulls. Each of those readings is "can't tell".
- Next step: the benchmark orchestrator routes this candidate writeup. Russell owns acceptance.
