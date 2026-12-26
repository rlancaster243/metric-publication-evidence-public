# metric-publication-evidence

This repository holds the formal verification (`Lean 4` + `TLA+`) and the `4B` LoRA benchmark for agent-generated metric publication. The benchmark uses public NYC TLC trip data from all `6` years (`2021`–`2026`). Five sealed evaluation years (`2021` Set E, `2022` Set D, `2024` Set A, `2025` Set B, and `2026` Set C) supply `1,020` unique sealed cases across Sets `A`–`E`. The disjoint `2023` train/validation split supplies `252` cases. The repository also holds the synthetic pilot history (Runs `10`–`12`) and the synthetic unit-test fixtures.

This repository is the separately scoped home for the concept paper, protocol, Lean core, TLA+ release-guard model, and related fixtures. It is not a production analytics codebase.

## Audited Experimental Results (All-Time Real Data, NYC TLC `2021`–`2026`)

This section summarizes the audited results for all six preregistered hypotheses (`H1`–`H6`) across every frozen real-data record in this repository. The records span Runs `14b-v2`, `15`, `16`, and `17`. The numbers come from the committed results documents and JSON summaries. The synthesis is a candidate finding. Russell owns final paper acceptance.

**All-time real-data headline.** Five disjoint sealed NYC TLC years supply `1,020` unique real-data cases (`N = 204` per year). The years are `2021` Set E, `2022` Set D, `2024` Set A, `2025` Set B, and `2026` Set C. Across all five years, guarded `4B` System 1 (`GTL-S1`) scored **`1,020/1,020`** (`100.0%`), with `0` false publishes, `0` false holds, and `0` wrong-reason holds. The Lean gate made the right-reason catch on `360/360` (`100.0%`) `S+T` defect cases (`72` per year). `GTL-S1` recorded `0/240` (`0.0%`) clean false holds (`48` `CLEAN` cases per year). Each sealed year scored `204/204` (95% Wilson `[98.15%, 100.0%]`).

**Set A (`2024`) history.** Run `14b-v2` scored Set A on all `204` cases. `GTL-S1` scored `204/204` (`100.0%`). Unguarded `G0-S1` scored `141/204` (`69.12%`, `63` false publishes). Runs `15`, `16`, and `17` re-verified Set A as a dev-only parity gate on the `132` gate-PASS Set A cases (`setA_s3_plus_132.jsonl`). Run `15` Stage 1 (zero-shot Run `14b-v2` `epoch3` on `S3+`) scored `131/132` (`99.24%`, `1` wrong reason). This row is diagnostic only. Run `15` Stage 2 (pure `bf16` LoRA) passed with HF `132/132`, `vLLM` `132/132`, and HF-vs-`vLLM` parity `132/132`. Run `16` passed with HF `132/132`, `vLLM` `132/132`, and parity `132/132`. Run `17` passed with HF `132/132`, `vLLM` `132/132`, and parity `132/132`. These parity rows do not enter confirmatory scoring.

Run `14b-v2` used the `4-bit` NF4 QLoRA `epoch3` adapter (`065a05b4…1f5b`). Run `15` trained a pure `bf16` LoRA (`73a79aa6…b63f`). Runs `16` and `17` reused that frozen Run `15` `bf16` LoRA with `0` retraining runs. The System 2 baseline ran on the `deepseek-flash` API (`DeepSeek-V4.1-Flash-1214`).

Five of the six hypotheses (`H1`, `H3`, `H4`, `H5`, `H6`) are **supported**. Secondary `H2` (matched-input `S3+`) is **supported** in Run `17` (`+14.286 pp`, `9.316x` faster batch wall time, `12.312x` lower cost, `0` FP/FH/WR). Primary `H2` (vs cold `GTL-B(S0)`) remains **"cannot tell"**. Accuracy and false-publish safety passed in every run, but the `5.0x` time bar was missed (`2.954x` batch time in Run `17`, despite `+90.476 pp` accuracy and `599.915x` lower cost).

### Hypothesis testing results (H1–H6, all-time real NYC TLC data)

| Hypothesis | What it tests | Confirmatory evidence (exact metrics & CI) | All-time real-data coverage (`2021`–`2026`) | Verdict |
|---|---|---|---|---|
| `H1` | The DE gate catches DE defects that plain `B` misses. Guarded vs unguarded on pooled `S+T` (`n = 72`). | Set B confirmatory: `GTL-B` vs `G0-B`: `+73.61 pp`, 95% Newcombe method 8 `[+61.33, +82.41]`, McNemar `p = 2.22e-16`. `GTL-S1` vs `G0-S1`: `+87.50 pp`, 95% `[+76.66, +93.28]`, `p = 2.17e-19`. | Set A (`2024`) also recorded `H1` **supported** (`GTL-S1` vs `G0-S1`: `+87.50 pp`, 95% `[+76.66, +93.28]`, `p = 2.17e-19`). Gate right-reason catch `72/72` on each of the five sealed years (`360/360`). Runs `15`–`17` did not re-run the contrast. | **supported** |
| `H2` (Primary) | On stratum `C` (`n = 84`), guarded System 1 matches System 2 on accuracy and false-publish safety at `>= 5x` lower time and cost. | Accuracy and `0` false publishes pass in all `4` runs. Run `14b-v2` Set B: `+96.43 pp`, 98.33% `[+85.78, +99.01]`, `p = 8.27e-25`, latency `6.65x` slower, cost `9.71x` higher. Run `15` vs `GTL-B(S3+)`: `+22.619 pp`, 95% `[+0.1382, +0.3265]`, latency `4.724x`, cost `0.794x`. Run `16` vs cold `GTL-B(S0)`: `+90.476 pp`, 95% `[+0.8122, +0.9509]`, latency `2.578x`, cost `565.887x`. Run `17` vs cold `GTL-B(S0)`: `+90.476 pp`, 95% `[+0.8122, +0.9509]`, batch time `2.954x`, cost `599.915x`. | Set A (`2024`) also read **"can't tell"** (`+98.81 pp`, 95% `[+91.98, +99.79]`). `GTL-S1` latency (`4,376.50 ms`) and cost (`$0.002173`) missed the `1/5` limits. The `GTL-B` values were `948.87 ms` and `$0.000295`. The exploratory `vLLM` appendix on Set B stratum `C` failed `H2 <= 1/5` in all `4` modes. | **"cannot tell"** (time bar missed in all `4` runs) |
| `H2` (Secondary) | Matched-input or alternate System 2 comparator on stratum `C` (`n = 84`). | Run `15` vs `GTL-B(S0)`: `+92.857 pp`, 95% `[+0.8411, +0.9669]`, latency `5.812x`, warm cost `3.404x`, **"cannot tell"**. Run `16` vs cold `GTL-B(S3+)`: `+14.286 pp`, 95% `[+0.0693, +0.2333]`, latency `1.841x`, cost `13.326x`, **"cannot tell"**. Run `17` vs cold `GTL-B(S3+)`: `+14.286 pp`, 95% `[+0.0693, +0.2333]`, batch time `9.316x`, cost `12.312x`, `0` FP/FH/WR, **supported**. Not split in `14b-v2`. | Sets C (`2026`), D (`2022`), and E (`2021`) carry the secondary contrast. The exploratory `vLLM` appendix does not change the confirmatory `H2` verdict. Its `4` modes scored `80/84` to `82/84` with `2` false publishes each. | **supported** in Run `17` under batch-amortized `c = 16` |
| `H3` | Guarded System 1 keeps a low clean false-hold rate (`GTL-S1` on `CLEAN`, `n = 48`). | Set B: `0/48` false holds, one-sided 95% Clopper-Pearson upper bound `6.05%` (`<= 9.51%` threshold). | Set A (`2024`) also recorded `H3` **supported** (`0/48`, upper bound `6.05%`). Descriptive `0/48` on Sets C, D, and E. All-time clean false holds: `0/240` across the five sealed years. | **supported** |
| `H4` | The split beats Lean at the analytics layer on DE defects. `GTL-B` vs `AL-B` on pooled `S+T` (`n = 72`). | Set B: `GTL-B` vs `AL-B`: `+77.78 pp`, 95% `[+65.79, +85.83]`, McNemar `p = 2.78e-17`. Secondary `GTL-S1` vs `AL-B` is identical. | Set A (`2024`) also recorded `H4` **supported** (`GTL-B` vs `AL-B`: `+79.17 pp`, 95% `[+67.30, +86.95]`, `p = 1.39e-17`). Runs `15`–`17` did not include `AL-B`. | **supported** |
| `H5` | The guarded split beats unguarded System 1 and unguarded `B` end to end, on pooled `S+T+C` (`n = 156`). | Set B: `GTL-S1` vs `G0-S1`: `+40.38 pp`, 95% `[+32.62, +48.23]`, `p = 2.17e-19`. `GTL-S1` vs `G0-B`: `+85.90 pp`, 95% `[+79.13, +90.50]`, `p = 9.18e-41`. | Set A (`2024`) also recorded `H5` **supported** (`GTL-S1` vs `G0-S1`: `+40.38 pp`, 95% `[+32.62, +48.23]`. `GTL-S1` vs `G0-B`: `+89.10 pp`, 95% `[+82.77, +93.08]`, `p = 2.87e-42`). The stratum `C` `GTL-S1` vs `G0-S1` parity stays **"cannot tell"** (`0.00 pp`). Runs `15`–`17` did not re-run `G0-S1` or `G0-B`. | **supported** |
| `H6` | Formal-ledger verification check: the DE specs are sound and specific (offline TLC + Lean ledger). | Run `14b-v2`: `8/8` ledger items true, `612` guarded rows checked. Run `15`: live verifier `0` errors in `612` rows (`3 x 204`). Run `16`: pre-unseal verifier `PASS` (`3 x 204`, `0` errors). Run `17`: pre-unseal verifier `PASS` (`3 x 204` + `3` batch records). | Set A (`2024`) also recorded `H6` **supported** (`8/8` formal ledger items true). Formal check, not independent catch evidence. | **supported** |

`H1`, `H3`, `H4`, and `H5` were confirmed on Set B in Run `14b-v2`. Set A (`2024`) recorded the same four verdicts in Run `14b-v2`. Runs `15`–`17` did not re-run those contrasts. They add descriptive checks: the gate catch `72/72` on `S+T` and `0/48` clean false holds on each later set. The Set A parity gates in Runs `15`–`17` are dev-only checks, not confirmatory contrasts.

### All-time real-data run ledger (NYC TLC 2021–2026)

| Run | NYC TLC year & split | Adapter / comparator | `GTL-S1` accuracy | Key outcome | Audited spend |
|---|---|---|---|---|---|
| `2023` train/val split | `2023` train `2023-04..2023-10` (`196` cases) + validation `2023-11..2023-12` (`56` cases) = `252` cases | Source for the Run `14b-v2` `4-bit` NF4 QLoRA. Run `15` trained its `bf16` LoRA on `2023` `S3+` prompts (`84` train, `24` validation). | Not an evaluation split. Training and validation only. | Disjoint from Set A, Set B, and `G8` by source year and slice keys (`0` overlap). | Training spend is inside the Run `14b-v2` and Run `15` totals below. |
| Run `14b-v2` Set A | `2024` Set A (`N = 204`) | `4-bit` NF4 QLoRA `epoch3` (`065a05b4…1f5b`) vs unguarded `G0-S1` | `204/204` (`100.0%`, 95% Wilson `[98.15%, 100.0%]`) | `G0-S1` `141/204` (`69.12%`, `63` false publishes). `H1`, `H3`, `H4`, `H5`, `H6` **supported**. `H2` **"can't tell"** (efficiency rule fails). Earlier descriptive Set A comparators: Run `14a` `GTL-S1` `185/204` (`90.69%`), Run `14b` v1 `GTL-S1` `156/204` (`76.47%`). | v2 Stage 2 L40S inference (validation and Set A) `$1.02`, inside the Run `14b` cumulative total. |
| Run `14b-v2` Set B | `2025` Set B (`N = 204`), single confirmatory pass | `4-bit` NF4 QLoRA `epoch3` (`065a05b4…1f5b`). Five arms: `GTL-S1`, `G0-S1`, `GTL-B`, `AL-B`, `G0-B`. | `204/204` (`100.0%`, 95% Wilson `[98.15%, 100.0%]`) | `G0-S1` `141/204` (`69.12%`). `GTL-B` `75/204` (`36.76%`). `AL-B` `26/204` (`12.75%`). `G0-B` `22/204` (`10.78%`). `H1`, `H3`, `H4`, `H5`, `H6` **supported**. `H2` **"cannot tell"**. Year drift vs Set A `0.00 pp`. | `$24.641608` of `$30.00` cumulative Run `14b`. |
| Run `14b-v2` `vLLM` appendix | `2025` Set B stratum `C` (`n = 84`), exploratory serving benchmark | Same frozen `epoch3` adapter served with `vLLM` on H100 (`bf16` and `fp8`, sequential and batched) | HF eager confirmatory `84/84`. `vLLM` modes `80/84` to `82/84`. | Exploratory only. Fastest mode `fp8` batched `720.67 ms`, still about `3.9x` the `184.31 ms` limit. `2` false publishes in every `vLLM` mode. `H2 <= 1/5` fails in all `4` modes. Confirmatory `H2` stays **"can't tell"**. | `$1.2308` of the `$3.00` cap. Cumulative Run `14b` `$25.87` of `$30.00`. |
| Run `15` | `2026` Set C (`N = 204`) + Set A (`2024`) parity gate (`n = 132`) | Pure `bf16` LoRA `epoch2` (`73a79aa6…b63f`) vs `GTL-B(S3+)` `185/204` and `GTL-B(S0)` `78/204` | `204/204` (`100.0%`, 95% Wilson `[98.15%, 100.0%]`) | Primary `H2` **"cannot tell"**. Secondary `H2` **"cannot tell"**. Set A parity: Stage 1 `131/132` (diagnostic). Stage 2 HF `132/132`, `vLLM` `132/132`, parity `132/132`, **PASS**. | `$2.2145` of `$12.00` |
| Run `16` | `2022` Set D (`N = 204`) + Set A (`2024`) parity gate (`n = 132`) | Frozen Run `15` `bf16` LoRA (`73a79aa6…b63f`), `0` retraining, vs cold `GTL-B(S0)` `80/204` and cold `GTL-B(S3+)` `192/204` | `204/204` (`100.0%`, 95% Wilson `[98.15%, 100.0%]`) | Primary `H2` **"cannot tell"**. Secondary `H2` **"cannot tell"**. Set A parity: HF `132/132`, `vLLM` `132/132`, parity `132/132`, **PASS**. | `$2.081370` of `$6.00` |
| Run `17` | `2021` Set E (`N = 204`) + Set A (`2024`) parity gate (`n = 132`) | Frozen Run `15` `bf16` LoRA (`73a79aa6…b63f`), `0` retraining, vs cold `GTL-B(S0)` `80/204` and cold `GTL-B(S3+)` `192/204` | `204/204` (`100.0%`, 95% Wilson `[98.15%, 100.0%]`) | Primary `H2` **"cannot tell"**. Secondary `H2` **supported** under batch-amortized `c = 16`. Set A parity: HF `132/132`, `vLLM` `132/132`, parity `132/132`, **PASS**. | `$2.003948` of `$6.00` |

Two governance flags apply to Run `17`. `docs/RUN17-PREREGISTRATION.md` stayed `Status: DRAFT`. The architecture review rated the post-hoc `H2` time-metric shift as `3 yellow`. The non-gating `c = 1` median in Run `17` is `89.492 ms`.

### Earlier synthetic pilot & pre-flight lineage (Runs 10–14)

These rows are earlier synthetic pilots or offline dry runs. They are not scored real-data evaluation results.

| Run | Scope | Data type | Outcome | Spend | Report |
|---|---|---|---|---|---|
| Run `10` | Prompt-fix kill test. `4` cells, `270` decisions each (`1,080` total), `90` sealed templates. | Synthetic pilot templates | **Negative + Safety failure**. The prompt fix is **rejected**. Accepted by Russell on 2026-12-18. | `$3.629493` billed of `$10.00` | [docs/run10/RUN10-REPORT.md](docs/run10/RUN10-REPORT.md) |
| Run `11` | Prompt factorial (decision rule x budget line). `2,160` decisions (`1,080` new), same `90` Run `10` templates. | Synthetic pilot templates, diagnostic | Arm B: the decision rule lowers clean holds (`+27.78 pp`). The budget line does not. Arm A fails the safety gate. Candidate findings. | `$3.646631` of `$8.00` | [docs/run11/RUN11-REPORT.md](docs/run11/RUN11-REPORT.md) |
| Run `12` | Fresh-metric Step 10 replication of the Arm B decision rule. `60` templates, `720` sessions. | Synthetic pilot templates | Primary **killed**. Arm B drop `-6.67 pp`, 95% `[-25.30, +11.97]`. The Run `11` Arm B effect did not reproduce. | `$1.414484` of `$5.00` | [docs/run12/RUN12-REPORT.md](docs/run12/RUN12-REPORT.md) |
| Run `13` G7 dry run | Offline dry run, `47` templates, `329` decisions, all `7` arms, mock clients. | Synthetic dry-run templates, harness verification only | Gate `G4` **PASS**. Two-pass determinism **PASS**. `0` live calls. | `$0.00` | [docs/run13/G7-DRY-RUN-RECORD.md](docs/run13/G7-DRY-RUN-RECORD.md) |
| Run `14` G7 dry run | Offline previews of Set A (`2024`) and Set B (`2025`), `204` cases, `7` arms, `3` replicates, dry adapters. | Dry-run pre-flight on the real NYC TLC Set A and Set B inputs | Only `14a` passed G7. The `14b` check returned `g7_14b_passed=false`. G8 checker agreement `24/24`, live calibration pending. `0` live API calls. | `$0.00` | [docs/run14/G7-DRY-RUN-RECORD.md](docs/run14/G7-DRY-RUN-RECORD.md) |

Sources:

- [docs/PROFESSOR-RUN14B-TO-RUN17-SYNTHESIS.md](docs/PROFESSOR-RUN14B-TO-RUN17-SYNTHESIS.md)
- [docs/run14b/RUN14B-V2-EVIDENCE.md](docs/run14b/RUN14B-V2-EVIDENCE.md)
- [docs/run14b/PROFESSOR-RUN14B-V2-WRITEUP.md](docs/run14b/PROFESSOR-RUN14B-V2-WRITEUP.md)
- [docs/run14b/RUN14B-V2-H2-VLLM-APPENDIX.md](docs/run14b/RUN14B-V2-H2-VLLM-APPENDIX.md)
- [docs/RUN15-RESULTS.md](docs/RUN15-RESULTS.md)
- [docs/RUN16-RESULTS.md](docs/RUN16-RESULTS.md)
- [docs/RUN17-RESULTS.md](docs/RUN17-RESULTS.md)
- [docs/run10/RUN10-REPORT.md](docs/run10/RUN10-REPORT.md)
- [docs/run11/RUN11-REPORT.md](docs/run11/RUN11-REPORT.md)
- [docs/run12/RUN12-REPORT.md](docs/run12/RUN12-REPORT.md)
- [docs/run13/G7-DRY-RUN-RECORD.md](docs/run13/G7-DRY-RUN-RECORD.md)
- [docs/run14/G7-DRY-RUN-RECORD.md](docs/run14/G7-DRY-RUN-RECORD.md)

## Public data and synthetic fixtures

The audited experiments (Run `14b-v2` Set A and Set B, and Runs `15`–`17`) run on public NYC TLC trip datasets (`2021`–`2026`) with controlled corruption splits. The `2023` split supplies the training and validation cases. The checked-in unit fixtures are small synthetic CSVs with integer user ids `1`–`16` and constructed timestamps. This repository uses public NYC TLC trip data and synthetic benchmarks only; no proprietary or employer data is used, and no production system or account credential is used. Do not add production extracts, real user identifiers, emails, or secrets to this repository.

## Layout

```
.
├── README.md
├── .github/workflows/ci.yml       # lake build + TLC (see CI below)
├── .github/workflows/leanbot.yml  # Lean 4 formal checker comparator on pull requests (see CI below)
├── .github/workflows/pilot-replay.yml  # offline pilot tests + advisory pin report
├── .github/workflows/pilot-run.yml     # manual live readiness check (no secrets, no live call)
├── pilot/                         # pilot harness, tests, and formal pins (pilot/pins/)
├── .gitignore
├── docs/                          # paper, protocol, preregistrations, results, synthesis
│   ├── adr/
│   │   └── ADR-001-mathlib-dependency.md
│   ├── amendments/                # protocol amendments and early-run preregistrations
│   ├── agentic-analytics-concept-paper.md
│   ├── grokbot-experiment-protocol.md
│   ├── grokbot-experiment-protocol-v2.md   # protocol v2.10 draft (supersedes v1 at freeze)
│   ├── targeted-fixes.md
│   ├── power_check.py
│   ├── G7-DRY-RUN.md
│   ├── RUN14-PREREGISTRATION.md
│   ├── RUN15-PREREGISTRATION.md
│   ├── RUN15-RESULTS.md
│   ├── RUN16-PREREGISTRATION.md
│   ├── RUN16-RESULTS.md
│   ├── RUN17-PREREGISTRATION.md
│   ├── RUN17-RESULTS.md
│   ├── PROFESSOR-RUN14B-TO-RUN17-SYNTHESIS.md  # unified H1-H6 synthesis, Runs 14b-v2 to 17
│   ├── run10/ ... run14/          # earlier pilot run records
│   ├── run14b/                    # Run 14b-v2 evidence, writeup, vLLM appendix, SHA256SUMS
│   ├── run15/                     # Run 15 summaries and SHA256SUMS
│   ├── run16/                     # Run 16 summaries and SHA256SUMS
│   ├── run17/                     # Run 17 summaries and SHA256SUMS
│   ├── run14_ci_jobs_proposal.md
│   └── run14_leanbot_proposal.md
├── Retention.lean                 # Lean library root (Spec, Exec, Timestamp, StringBridge, Parse, Hold; FSet via Spec)
├── Retention/
│   ├── FSet.lean                  # Mathlib-free finite sets of UserId
│   ├── Spec.lean                  # 23 theorems; no sorry
│   ├── Exec.lean                  # executable checker over the spec
│   ├── Timestamp.lean             # UTC microsecond ticks: offset, unit scaling, sub-µs rejection
│   ├── StringBridge.lean          # legacy `String.splitOn` on one char = `List.splitOn` on `toList`, then `.map String.ofList`
│   ├── Parse.lean                 # strict decimal and ISO tick parsing, CSV ingest steps
│   └── Hold.lean                  # quarantine and completeness hold rules
├── Main.lean                      # CLI over the executable checker
├── Guard/
│   └── Init.lean                  # release-guard state machine (TLC trace replay)
├── GuardMain.lean                 # CLI: `guard replay file` for TLC traces
├── scripts/
│   ├── Axioms.lean                # smoke examples; #print axioms on core lemmas
│   ├── AxiomsNegative.lean        # deliberate `native_decide`; the CI gate must flag it
│   ├── SplitEvidence.lean         # `#eval` evidence and counterexamples for `String.splitOn` statements
│   └── pilot-live-local.sh        # operator-run local live pilot (keys from the operator's env only)
├── formal/                        # separate Lake project: Challenge/Solution comparator for the Lean 4 formal checker
│   ├── comparator.json            # theorem names and permitted axioms
│   ├── Spec/                      # FSet, Challenge, Solution
│   └── Gate*.lean                 # sorry-gate checks run by leanbot.yml
├── lakefile.toml
├── lake-manifest.json             # empty packages (Lean core only)
├── lean-toolchain                 # leanprover/lean4:v4.37.0-rc2
├── fixtures/                      # synthetic cases, one directory each, with expected.txt
│   ├── boundary/                  # activations.csv, events.csv, users.csv, high_water_mark_us.txt, expected.txt
│   ├── completeness/
│   ├── hwm_multiline/
│   ├── missing_hwm/
│   ├── timestamp_forms/
│   └── underscore/
├── tla/                           # ReleaseGuard model + TLC replay tooling
│   ├── ReleaseGuard.tla
│   ├── buggy.cfg                  # StrictMatch off; TLC must counterexample
│   ├── fixed.cfg                  # StrictMatch on; TLC must pass (GeneralApprovalMatch)
│   ├── matching-release.trace     # accepted guard replay fixture
│   ├── check-buggy-violation-state.awk
│   └── extract-counterexample-trace.awk
├── NOTES.md                       # theorem notes & analysis
└── REPORT.md                      # Lean build/proof report and fixture outputs
```

`main` stays Mathlib-free (Lean core only); see [docs/adr/ADR-001-mathlib-dependency.md](docs/adr/ADR-001-mathlib-dependency.md) for the policy and deferred infra path.

Runs `14b-v2`–`17` are executed. Each run used frozen input manifests and committed SHA-256 bundles (`SHA256SUMS` in `docs/run14b/`, `docs/run15/`, `docs/run16/`, and `docs/run17/`). The audited results are in the results documents listed above. The `fixtures/` directories hold small, hand-written unit fixtures. `REPORT.md` is the Lean build and proof record (toolchain pin, local check results, and fixture outputs).

## Ownership

| Owner | Scope |
|---|---|
| Russell | Final acceptance of results and papers, and merges |
| Benchmark orchestrator | Orchestration of the runs and pilot execution |
| Solutions Architecture | Review consensus before a PR moves to delivery |
| Delivery engineering | Branch push, pull request, and CI hops |
| Lean 4 formal checker | Lean 4 and TLA+ formal checks |
| Research synthesis | Experimental synthesis across runs |

Russell merges. Do not add collaborators or change other repositories from this project.

## CI

The `ci` workflow (`.github/workflows/ci.yml`) runs on `push` and `pull_request` to `main` with two jobs (`lean` and `tlc`).

### `lean`

1. **Checkout** — read-only checkout.
2. **lake build** — pinned Lean toolchain via `leanprover/lean-action` (Lean core only; no Mathlib).
3. **Check fixtures (every fixtures/*/ with expected.txt)** — for each `fixtures/*/` directory that has `expected.txt`, runs `lake exe retention` on that directory and `diff`s output against the golden file (six dirs including `fixtures/timestamp_forms/` for ISO Z, decimal, `±HH:MM`, rejecting clock/offset rows, `n > 6` fractional-second reject, and `pow10Pad` sentinels at `a_u + W ± 1µs`).
4. **Check axiom prints** — runs `lake env lean scripts/Axioms.lean`, rejects forbidden axiom names (`sorryAx`, `ofReduceBool`, `trustCompiler`, `native_decide`) and any axioms outside `{propext, Classical.choice, Quot.sound}`, and fails if `sorry` or `admit` appears under `Retention/`, `Retention.lean`, `Main.lean`, `Guard/`, `GuardMain.lean`, or `scripts/`.
5. **Axiom walk over every constant in the proven sources** — discovers every module under `Retention.lean`, `Retention/`, and `Guard/`, builds each one, generates a Lean file that imports them all and runs `collectAxioms` on every constant they define, and fails on any axiom outside `{propext, Classical.choice, Quot.sound}`. It then checks that every `theorem`/`lemma` declared in those sources was walked, comparing fully qualified names resolved through `namespace`/`section`/`end` scopes (no hand-maintained list). Before the walk it rejects the keywords `axiom`, `native_decide`, `unsafe`, `sorry`, `admit`, `implemented_by`, `extern`, `ofReduceBool`, `ofReduceNat`, `trustCompiler`, `skipKernelTC`, `run_cmd`, `run_elab`, `run_meta`, `elab`, `initialize`, `addDeclWithoutChecking`, and `#eval` in those sources plus `Main.lean` and `GuardMain.lean` (`scripts/lean_gate.py` first blanks every comment, including nested block and doc comments, and every string or char literal; string interpolation holes stay as code). The kernel re-check of the built modules is step 6.
6. **Kernel replay of every proven source module** — finds modules the same way as step 5 (every module under `Retention.lean`, `Retention/`, and `Guard/`). It replays each one through the Lean kernel with `lake env leanchecker --verbose <Module>` and then `lake env leanchecker-paranoid --verbose <Module>`. A module passes only on positive evidence: the checker must exit 0 **and** its output (also printed to the log) must contain the exact line `replaying <Module>`; otherwise the step fails at once, so a checker that exits 0 without checking anything cannot pass. It runs with no network and as the runner user. Both checkers ship in the `v4.37.0-rc2` toolchain's `bin/`, so nothing extra is pinned. The `lake build` step's `leanchecker: "false"` input stays as it is (what it runs is unverified); this step takes its place. Measured locally on `v4.37.0-rc2` (no network, after `lake build`): without `--verbose`, both checkers exited 0 with no output on every one of these modules, and `leanchecker` exited 1 on a nonexistent module. With `--verbose`, both `leanchecker` and `leanchecker-paranoid` exited 0 on `Retention.FSet`, `Guard.Init`, and `Retention`, each printing a line `replaying <that exact module name>` (for `Retention` they also print `replaying` lines for `Retention.Timestamp`, `Retention.Exec`, and `Retention.Parse` before the final `replaying Retention`). `lake env leanchecker-paranoid --verbose No.Such` exited 1 with `uncaught exception: Could not find any oleans for: No.Such`. Not yet tested: whether either checker rejects a tampered `.olean`. **Open item:** a negative fixture showing the replay fails on a tampered `.olean` (the counterpart of `AxiomsNegative.lean` for the axiom gate) has not been built. Item 5c is therefore closed for "the replay runs and passes", not for "the replay is shown to reject bad input".
7. **Axiom gate negative fixture** — runs `lake env lean scripts/AxiomsNegative.lean` and passes only if it prints at least one axiom outside `{propext, Classical.choice, Quot.sound}` (on rc2, `native_decide` yields `<decl>._native.native_decide.ax_*`), so a silent toolchain rename cannot make the gate pass by accident.
8. **Check SplitEvidence script** — runs `lake env lean scripts/SplitEvidence.lean`.
9. **Live Lean integration tests** — runs the pilot's `LiveGuardTests` and `LiveRetentionTests` against the built `retention` and `guard` binaries, with no network and as the runner user, and fails if any of them is skipped.

### `tlc`

1. **Set TLC workspace paths** — sets `JAVA_HOME`, `TLC_JAR`, and `TLC_OUT` under the runner temp dir.
2. **Checkout** — read-only checkout.
3. **Install the pinned JDK and tla2tools (hashes verified before extract or run)** — downloads and hash-checks Adoptium JDK 21.0.13.1 and `tla2tools` v1.7.4 before TLC runs.
4. **Set up Lean (guard replay)** — `lake build` so `lake exe guard` is available for trace replay.
5. **Check ReleaseGuard (buggy must counterexample; replay; fixed must pass)** — model-checks `tla/ReleaseGuard.tla`:
   - Both TLC runs use `sudo unshare -n` (no network) and then `setpriv` back to the runner user, so the JVM does not run as root.
   - **Buggy:** `tla/buggy.cfg` with TLC `-workers 1` must exit 12, report `GeneralApprovalMatch` violated, include counterexample behavior text, and pass `tla/check-buggy-violation-state.awk` (orientation-neutral violation-state check).
   - **Extracted trace:** `tla/extract-counterexample-trace.awk` (which exits non-zero if a submit or issue state never yields its version) must emit a non-empty four-step trace (`submit`/`issue` on mismatched versions, then `deliver`, then `authorize`); guard replay of that file must fail closed (non-zero exit, `replay result: reject`).
   - **Matching release:** `lake exe guard replay file tla/matching-release.trace` must exit 0 with `replay result: accept`.
   - **Fixed:** `tla/fixed.cfg` must list `GeneralApprovalMatch` and TLC must exit 0 with “Model checking completed. No error has been found.”
6. **Upload TLC logs** — uploads TLC and replay logs as a workflow artifact (retention 30 days).

JDK and `tla2tools` pins match `rlancaster243/fidelity-kernel` at `2af94632`.

### `leanbot`

A separate workflow (`.github/workflows/leanbot.yml`), not part of `ci`: on pull requests it runs a sorry gate and the Lean comparator over `formal/` (theorem names and permitted axioms in `formal/comparator.json`).

### Pilot workflows

- `.github/workflows/pilot-replay.yml` — offline: runs `pilot/tests` with no network and as the runner user (`python3 -B -E -s`, so no bytecode is written), and posts the advisory formal-pin report (`pilot/pins/report.py`) to the job summary. The report compares head against the base branch's `pilot/pins/formal-pins.json`, lists new unpinned files under the pinned formal directories, and checks a changed pin file against the head files.
- `.github/workflows/pilot-run.yml` — manual readiness check for the live pilot (builds the Lean binaries, checks the budget hash, builds the run manifest), then refuses the live call in CI. Live provider keys never go into GitHub secrets (owner ruling); the live run is operator-run locally with `scripts/pilot-live-local.sh`, keys only in the operator's environment (steps in `docs/G7-DRY-RUN.md`). `pilot/tests/test_no_key_secrets.py` fails CI if any workflow references a provider-key secret.
