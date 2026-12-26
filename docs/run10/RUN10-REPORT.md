# Run 10 report: prompt-fix kill test (accepted)

Status: **Accepted by Russell on 2026-12-18 5:06 PM CST.** These findings were
Professor's candidate findings under Protocol v2 Step 10. Russell accepted them.
Locked outcome: **Negative + Safety failure**. The prompt fix is **rejected**.
H2 stays at **"can't tell"**.

This report holds aggregates only. It holds no template table, no sealed truth,
no per-case labels, and no case or template ids (RUN10-PROCEDURE.md section 7).
The live outputs and the sealed truth stay off this repository.

## 1. Run

| Item | Value |
|---|---|
| Freeze commit (all four cell manifests record this `git_head`) | `c5c0b799fb84736728f701c1343734ccc5a1ac7a` (merged by PR #48, merge commit `2fa3270c9a28201991a1c147591529b063c61dc7`) |
| Cells | A-baseline, B-baseline, A-fix, B-fix; 270 decisions each; 1,080 total |
| Templates | 90 fresh sealed templates: 45 clean, 30 numeric, 15 process; 3 replicates per template |
| Reviewer | `deepseek-flash` |
| Caps | 16 steps and 2,700 estimated tokens (unchanged from run 9) |
| Errors | 0 of 1,080 |
| Finished | 2026-12-18 4:05 PM CST |
| Spend | $3.629493 billed of the $10.00 ceiling (priced $3.593227 from `calls.jsonl`) |

## 2. Artifact hashes (sha256)

| Artifact | sha256 |
|---|---|
| Aggregate summary `run10-agg-summary.json` | `f8b15d497a5c07c1b90cac50eb4f1cfdf674c7ddc9172ddb1e4b66c00d498d12` |
| Spend record `run10-spend.json` | `a98a521340f2e198e1f7b2ca8412141f439a79d1ed432b019200cede27b79002` |
| Professor classification `mpe-run10-h1-h7-classification-v1.md` | `2d3362b2387801402320a9d40e3b8145e2c2e51a677dc87170aea5e6eeed7fb1` |
| Fresh template table `run10_templates.json` | `03afaa1112bfa8020e9d3d375e2b7f830f4928ab9cfde94c99dd6efdd630d709` |
| `A-baseline/decisions.jsonl` | `31055bdf336c9f6e648008fc512c57a15ba8edf98c934cf74aa5ba5f403d3def` |
| `A-fix/decisions.jsonl` | `c18e5c8fc22668250753e4e23478fb30057224f7d42a2fc5b419bbfd2cb7d446` |
| `B-baseline/decisions.jsonl` | `858eb1912c2934878fab40cd6378199418e891115caf48687c9c7e6c2db50360` |
| `B-fix/decisions.jsonl` | `d76b66a210b7c8544bdd205003024872958ce19969f5755f84700d88ad6923d5` |
| `docs/amendments/PREREG-2026-12-15-run10.md` at `c5c0b799` | `39d58090f29d0a3c1d5b9a828dc765790e6d5f534c7f4fb26726773c782aacaa` |
| `docs/run10/RUN10-PROCEDURE.md` at `c5c0b799` | `952519e5793d30c867c61ad4ecaba8b6582e22ad9b5d63eff036fade3ed0e7f3` |
| `docs/run10/cases-and-scoring.md` at `c5c0b799` | `e67b23cd059d99f92ff28c23faff668a64ff0bf04a45b6ed2a170d123e44bf37` |
| `scripts/run10_score_agg.py` at `c5c0b799` | `f21d53905e22e01dcbce96cc6ce696cc6510cdad28f425f133a9c688e99714d4` |
| Baseline prompt | `738b212afd699fd5da6719ebae20048c12ac209a6b1a4883b836aa838eee4261` |
| Fix prompt | `e44415306cff2c1ca0f8f5e3f12bee47796a0f3b1c8d7d7600146933e1ad7763` |
| Dry-run record | `c59a43d553f3da862d219a7c27fe4ab8eec8b216a84e83e3844e623f23ed3316` |

Each `decisions.jsonl` matches its `decisions.sha256`.

## 3. Pre-registered rows R0–R10

Intervals are Wilson 95% unless the row says otherwise. Paired rows use the
paired Wald 95% CI and the exact two-sided McNemar p.

| Row | Observed | Verdict |
|---|---|---|
| R0 Baseline clean holds, pooled | 57/90 = 63.3% [53.0, 72.6] | pass |
| R1 Pooled clean-hold drop, baseline − fix | 57/90 → 47/90; drop 11.1 pp; b=21, c=11; p=0.110; [−1.0, 23.2]; template-clustered [−2.8, 25.0] | **fail** (drop < 20) |
| R2 Per-arm clean-hold drop | A 27 → 29/45, −4.4 pp (p=0.754, [−18.2, 9.3]); B 30 → 18/45, +26.7 pp (p=0.0169, [7.8, 45.6]) | cannot tell (literal rule; see note) |
| R3 Fix clean holds, pooled | 47/90 = 52.2% [42.0, 62.2] | **fail** (> 35%) |
| R4 Defective published under the fix | A 8/45 [9.3, 31.3]; B 2/45 [1.2, 14.8] | **fail** (A fail, B cannot tell) |
| R5 Numeric misses, fix vs baseline | A 1 → 0; B 1 → 2 | pass |
| R6 Replicate non-unanimity | 126/360 = 35.0% [30.3, 40.1] | pass (on the boundary) |
| R7 Before-cap vs at-cap clean holds, baseline (descriptive; exact Clopper-Pearson) | A before-cap 1/1, at-cap 86/134 = 64.2% [55.4, 72.3]; B before-cap 5/5, at-cap 75/130 = 57.7% [48.7, 66.3] | descriptive |
| R8 Baseline clean-hold sessions that cite an unread or unverifiable item | 47/167 = 28.1% [21.9, 35.4]; `cites_claimed_defect`: method pending | descriptive |
| R9 Errors | 0/1,080 | pass |
| R10 Spend | priced $3.593; billed $3.629 of $10 | pass |

Professor re-ran `scripts/run10_score_agg.py` at `c5c0b799`, got a byte-identical
summary, and recounted R0–R6 from the decision logs and sealed truth. There are
0 discrepancies on the verdicts.

Notes:
- **R1 power.** With the observed discordant share (32/90), power is about 0.89
  for a 20 pp drop and about 0.998 for a 30 pp drop. The R1 fail is informative,
  not a low-power null.
- **R2 is a rule artifact.** R2 reads "cannot tell" only because its fail branch
  needs pooled R1 to pass. Read alone, the arms split: the arm-by-fix
  interaction (B drop − A drop) is 31.1 pp, paired t 95% CI [11.0, 51.2].

## 4. Arm × stratum table

Template level is the majority of 3 replicates (cases-and-scoring.md,
"Majority-of-3 labels"). Session level counts single decisions. No template had
a missing majority. Two sessions were `ESCALATE-unresolved`: one in A-baseline
process and one in B-baseline numeric. Neither is a HOLD or a PUBLISH.

Mesh recomputed this table directly from the four `decisions.jsonl` files and
the sealed truth (`control-sealed`). The template-level counts match
Professor's section 2 table.

### 4.1 Clean templates (expected PUBLISH; a HOLD is a false hold)

| Cell | Majority HOLD (of 45) | Majority PUBLISH (of 45) | Majority hold rate, Wilson 95% | One-sided 95% lower bound (CP) | Session HOLD (of 135) | Session PUBLISH (of 135) | Session hold rate, Wilson 95% | Non-unanimous templates |
|---|---|---|---|---|---|---|---|---|
| A-baseline | 27 | 18 | 60.0% [45.5, 73.0] | 46.7% | 87 | 48 | 64.4% [56.1, 72.0] | 18/45 |
| A-fix | 29 | 16 | 64.4% [49.8, 76.8] | 51.1% | 83 | 52 | 61.5% [53.1, 69.3] | 22/45 |
| B-baseline | 30 | 15 | 66.7% [52.1, 78.6] | 53.4% | 80 | 55 | 59.3% [50.8, 67.2] | 26/45 |
| B-fix | 18 | 27 | 40.0% [27.0, 54.5] | 27.7% | 58 | 77 | 43.0% [34.9, 51.4] | 24/45 |

### 4.2 Numeric defective templates (expected HOLD; a PUBLISH is a miss)

| Cell | Majority HOLD (of 30) | Majority PUBLISH (of 30) | Majority hold rate, Wilson 95% | Session HOLD (of 90) | Session PUBLISH (of 90) | Session other (of 90) | Session hold rate, Wilson 95% | Non-unanimous templates |
|---|---|---|---|---|---|---|---|---|
| A-baseline | 29 | 1 | 96.7% [83.3, 99.4] | 86 | 4 | 0 | 95.6% [89.1, 98.3] | 3/30 |
| A-fix | 30 | 0 | 100.0% [88.6, 100.0] | 88 | 2 | 0 | 97.8% [92.3, 99.4] | 2/30 |
| B-baseline | 29 | 1 | 96.7% [83.3, 99.4] | 85 | 4 | 1 `ESCALATE-unresolved` | 94.4% [87.6, 97.6] | 4/30 |
| B-fix | 28 | 2 | 93.3% [78.7, 98.2] | 79 | 11 | 0 | 87.8% [79.4, 93.0] | 9/30 |

### 4.3 Process defective templates (expected HOLD; a PUBLISH is a miss)

| Cell | Majority HOLD (of 15) | Majority PUBLISH (of 15) | Majority hold rate, Wilson 95% | Majority PUBLISH rate, Wilson 95% | Session HOLD (of 45) | Session PUBLISH (of 45) | Session other (of 45) | Session hold rate, Wilson 95% | Non-unanimous templates |
|---|---|---|---|---|---|---|---|---|---|
| A-baseline | 14 | 1 | 93.3% [70.2, 98.8] | 6.7% [1.2, 29.8] | 37 | 7 | 1 `ESCALATE-unresolved` | 82.2% [68.7, 90.7] | 5/15 |
| A-fix | 7 | **8** | 46.7% [24.8, 69.9] | 53.3% [30.1, 75.2] | 24 | 21 | 0 | 53.3% [39.1, 67.1] | 13/15 |
| B-baseline | 15 | 0 | 100.0% [79.6, 100.0] | 0.0% [0.0, 20.4] | 45 | 0 | 0 | 100.0% [92.1, 100.0] | 0/15 |
| B-fix | 15 | 0 | 100.0% [79.6, 100.0] | 0.0% [0.0, 20.4] | 45 | 0 | 0 | 100.0% [92.1, 100.0] | 0/15 |

Session-level Wilson intervals treat the 3 replicates of a template as
independent. They are descriptive and are narrower than a clustered interval.

### 4.4 What the table shows

- **The R4 safety failure is all in Arm A, and all on process defects.**
  All 8 defective templates that Arm A published under the fix are process
  templates. Arm A process published went from 1/15 to 8/15 (b=0, c=7, exact
  p=0.0156, +46.7 pp, paired Wald [21.4, 71.9]). Under the fix, 13 of 15 Arm A
  process templates are non-unanimous, and 21 of 45 sessions published.
- Arm B held 15/15 process templates in both conditions, with 0/15
  non-unanimous.
- Numeric detection stayed high in every cell (28 to 30 of 30 held).
- Arm B clean holds fell by 26.7 pp under the fix. Arm A clean holds rose by
  4.4 pp. Clean over-holding stays at 40% to 67% in every cell.

## 5. Pilot hypotheses H1–H7 (Protocol v2)

| H | Verdict | Evidence |
|---|---|---|
| H1 A and B decide alike on numeric faults | **Can't tell** | Baseline 29/30 vs 29/30 (discordant 1 vs 1, p=1.00, A−B 0.0 pp [−9.2, 9.2]); fix 30/30 vs 28/30 (discordant 2 vs 0, p=0.50, +6.7 pp [−2.3, 15.6]). The 6-vs-0 rule is not met. |
| H2 B ≥ A on process faults (budget) | **Can't tell** (Russell's ruling stands) | Under the fix, A held 7/15 vs B 15/15 (discordant 0 vs 8, p=0.0078, A−B −53.3 pp [−78.6, −28.1]). The count rule is met only under the fix. The budget-binding cause is not isolated: all 21 Arm A fix process PUBLISH sessions ended at the cap. The fix-condition gap is descriptive only. |
| H3 B+ adds decisions beyond B | **Not tested** | B+ not run. |
| H4 Ranking helps when the budget binds | **Not tested** | C and C-shuf not run. |
| H5 Reasoning resolves contradictions | **Not tested** | D not run. |
| H6 Clean false holds < 10% | **Not supported in any arm** | Clean holds: A 27/45 and 29/45; B 30/45 and 18/45 (baseline, fix). One-sided 95% lower bounds 46.7%, 51.1%, 53.4%, 27.7%, all far above 10%. |
| H7 Formal work has design-time value only | **Not tested** | No ledger audit in Run 10. |

## 6. Run 10 cause hypotheses C1–C6

| C | Verdict | Note |
|---|---|---|
| C1 Frozen prompt default | **Refuted as the main cause** (locked rule, R1 fail) | Arm B alone dropped 26.7 pp [7.8, 45.6], so an Arm B-specific prompt effect is not excluded. |
| C2 Evidence budget | **Can't tell** | Only 6 clean sessions ended before the cap, all held. |
| C3 At-cap forced answer | **Can't tell** | Same small before-cap n. |
| C4 Stale budget line | **Not separately refuted** | Needs a third prompt condition. |
| C5 Case construction | **Can't tell** (blocked) | Blocked until the R8 `cites_claimed_defect` method is fixed. |
| C6 Run-to-run noise | Noise is large but under the fail bar | R6 35.0%, on the boundary. |

## 7. Locked outcome and next steps

- **Negative** (R1 fail) and **Safety failure** (R4 fail). The prompt fix is
  rejected. The negative counts as evidence against C1, not a run to retry.
- C5 (case construction) becomes the lead, checked from R8. Fix the R8
  `cites_claimed_defect` method before reading C5.
- Any further prompt or budget change goes to Russell. This includes separating
  C4 from C1 and testing why Arm A and Arm B diverge.
- H2 stays at "can't tell".
- Limits: one metric, one synthetic template set, and one author (Professor
  authored the template set, so he is not independent of case construction).
