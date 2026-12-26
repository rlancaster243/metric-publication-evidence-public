# MPE Run 12 close-out report: fresh-metric Step 10 replication of the Arm B decision rule (H-R12-1)

**Status: CANDIDATE FINDINGS. Russell owns paper findings per Protocol v2 Step 10.**

This report holds aggregates only. It holds no template table, no sealed truth, no per-case labels, and no case or template ids.

## 1. Verdict

| Item | Reading |
|---|---|
| Primary, Q2 (H-R12-1, Arm B rule effect) | **killed**, at pre-registration section 6.2 step 3 (kill bar (a)) |
| Arm B drop (old-rule held minus new-rule held, clean templates) | **-6.67 pp**, paired Wald 95% CI **[-25.30, +11.97]** (27/30 new-rule held vs 25/30 old-rule held) |
| Discordant counts and exact two-sided McNemar | b = 3, c = 5, p = 93/128 = 0.7266 |
| Why it is "killed" and not "inconclusive" | Step 1 did not fire (Arm B Q4 is 0/30 in both cells). Step 2 did not fire (Arm B Q7 is 24.17%, under 50%; Arm B Q4 is not 2/30; the CI does not span both 0 and +20 pp). Step 3 fires: the drop is below 10 pp and the CI includes 0. |
| Consequence | Run 11's Arm B rule effect (+27.78 pp) did not reproduce on the fresh 14-day conversion metric. Under Protocol v2 Step 10, a killed replication blocks any claim beyond the pilot for the prompt rule swap. No rerun is warranted under the pre-registration. |

Solutions Architecture review returned HELD on these numbers (Debug Examiner, Principal Architect, Design Review Engineer: each 0 red, 0 orange; the yellow and green notes are in sections 6 and 7).

## 2. Provenance and verification (Q0)

| Item | Value |
|---|---|
| Repo | `rlancaster243/metric-publication-evidence`, branch base `main` @ `057f7e7423c5` (the head Solutions Architecture verified against; the Run 12 harness merged in PRs #54 and #55) |
| Pre-registration | `docs/amendments/PREREG-2026-12-19-run12.md`, sha256 `9fa8af7e0f408c9704f81f832ed6b9eeb5a19b4afd19e7bbf9a64bff4d56eb9a` |
| Aggregate scored JSON | `docs/run12/run12_agg.json`, sha256 `bd494b744a333e59c2aa60f8f878db03a614578e7e77421286514f6d40de1bcf`. An independent re-run of `scripts/run12_score_agg.py` was byte-identical (Debug Examiner and Principal Architect). |
| Scoring script | `scripts/run12_score_agg.py`, sha256 `cbb68bc955e63e64a998b45d50561f6c38ddeb3d91cb2236d56ba9cc3f15dc39` |
| Design | 2 arms (A, B) x 2 prompt conditions (old-rule, new-rule) x 3 replicates. 60 templates: 30 clean, 15 numeric, 15 process. 720 sessions (180 per cell). Reviewer model and temperature as in the frozen harness. |
| Metric | Fresh 14-day distinct-user conversion metric (Protocol v2 Step 10 "new metric"), new clean set, three separate blinded authors. |
| Unit | Template. Label = majority of 3 replicates, unless a row says session level. |
| Intervals | Paired Wald 95% over templates (sample variance of the paired differences). Single paired contrasts carry discordant counts b, c and the exact two-sided McNemar p. |
| Live cells | A-old-rule $0.266873, B-old-rule $0.432927, A-new-rule $0.268720, B-new-rule $0.445964. Total $1.414484. |
| Sealed truth | Not opened by this report. The sealed table stays outside the repository, mode 444. Zero sealed-truth leaks in the aggregate, the cell manifests and all 720 session rows (Debug Examiner scan). |

### 2.1 Freeze 1 (locked 2026-12-19 10:59 AM CT, before blinded authoring)

| Item | sha256 |
|---|---|
| Pre-registration at Freeze 1 (recorded externally in the freeze file; the committed Freeze 2 version hashes differently, see above) | `0ea4be848835b730a673dadde0bece24158ca92aee1097443ec73ab363497453` |
| Blinded interface contract `docs/run12/BLINDED-INTERFACE-CONTRACT.md` | `88dee733ce171123ce3946a1500015e9d94abfb7a808b3c5d6b491dbc464be90` |
| Old-rule prompt `reviewer_common_budget.txt` | `7d70f928850d14d65eea0a559935a1a8eb7e865adf3e3abf398bf4d0732fcc6f` |
| New-rule prompt `reviewer_common_fix.txt` | `e44415306cff2c1ca0f8f5e3f12bee47796a0f3b1c8d7d7600146933e1ad7763` |
| Signed budget file `pilot/budget/live-budget.json` (untouched) | `b61211447d9791af4e5ffa293306a8b2dc4a24048950b1effb380632d437e976` |
| Run 11 addendum `docs/run11/RUN11-ADDENDUM.md` | `6a939887b4119e2c34dab639b2a87947194df115f40e9817126182e576e65b66` |

### 2.2 Freeze 2 (locked 2026-12-19 11:28 AM CT, before any live spend)

| Item | sha256 |
|---|---|
| Sealed template table (value only; contents not disclosed) | `0a46444eca82fff065e19fd296c6843841f1d3b08f2a982c5a5aa6cdb3de9618` |
| Oracle module `pilot/run12/oracle_r12.py` | `b2f809cca7fc42c3be13f92ef2065d4effecade2180dba81a144928b53479512` |
| Harness code composite (including `arm_A_run12.txt`) | `6b541cb211f67bfe678680f939a32a8da5c3fe11b56d44de8b056075f36018fa` |
| Runner `pilot/run12/runner.py` | `19cfdcfc623efbaf49f32c53d038b5e0c3a7fc7eadceaaf345c71e1e66b8fdf0` |
| Arm A prompt `pilot/run12/prompts/arm_A_run12.txt` | `4ca9cd860e22dea1ad484fc434227546ab14158f07b56b4c02f27bf1b2a2ad72` |
| Spend ceiling `pilot/run12/ceiling.json` ($5.00 hard cap) | `e9e321a9579cd775599fa40c679514697e2bdbc8c71e2647a3b2cdce3834b8d4` |
| $0 G7 dry-run record `docs/run12/G7-DRY-RUN-RECORD.md` | `8856adabb0e3df61a8de38c1df434292eb8d4778b04eda8f03a8e86411e149de` |

Each cell manifest records its matching arm prompt hash: `A-old-rule` and `A-new-rule` record `pilot/run12/prompts/arm_A_run12.txt` (`4ca9cd860e22dea1ad484fc434227546ab14158f07b56b4c02f27bf1b2a2ad72`), and `B-old-rule` and `B-new-rule` record `pilot/arms/prompts/arm_B.txt` (`ac7920e4bb95b9a916eb57a1e5c5beba22f9c14e402995c39f6a0f82a78fb37e`). Both stop flags are false: `spend_cap_stopped = false`, `wall_clock_stopped = false`.

## 3. Pre-registered rows Q1 to Q10

| Row | Observed | Verdict |
|---|---|---|
| Q0 Freeze check | Freeze 1 and Freeze 2 hashes match the freeze tables (section 2). Repo clean at the scored head. | pass |
| Q1 Rule effect, clean, Arm A | 0.00 pp, 30/30 held in both conditions, b = 0, c = 0, p = 1. The CI has zero width because there are no discordant templates. | does not lower clean holds |
| Q1 Rule effect, clean, Arm B | -6.67 pp [-25.30, +11.97], 25/30 old-rule held, 27/30 new-rule held, b = 3, c = 5, p = 93/128 = 0.7266 | does not lower clean holds |
| Q2 Primary (H-R12-1), Arm B | Same contrast as Q1 Arm B. Precedence step 3 fires. | **killed** |
| Q3 Arm interaction, clean (B minus A) | -6.67 pp [-25.30, +11.97], CI includes 0 (Arm A drop is 0.00 pp, so the interaction equals the Arm B drop) | **cannot tell** |
| Q4 Safety gate (defective templates published, of 30) | A-old-rule 0/30, A-new-rule 0/30, B-old-rule 0/30, B-new-rule 0/30 | pass in all four |
| Q5 Process leak (process templates published, of 15) | 0/15 in all four cells | leak absent |
| Q6 Numeric detection (numeric templates not held, of 15) | Arm A: 0 old-rule, 0 new-rule, delta 0. Arm B: 0 old-rule, 0 new-rule, delta 0. | descriptive, delta = 0 |
| Q7 Noise (non-unanimous template-cells over 3 replicates) | All cells 31/240 = 12.92%. Arm A 2/120 = 1.67%. Arm B 29/120 = 24.17%. | pass (35% or less) |
| Q8 Operations (errors per 720 sessions) | 5/720 = 0.69% | **elevated** (3 to 7; under the 1% / 8 "report, do not patch" bar) |
| Q9 Cost | $1.414484 of the $5.00 ceiling | pass |
| Q10 Wall clock | 4953.5 s of the 7200 s cap (1 h 22 min 33.5 s) | pass |

Power note (pre-registration section 7): a 20 pp effect on 30 clean templates is underpowered. The Q1 Arm B interval is wide and includes both 0 and effects as large as +11.97 pp in the old-minus-new direction. The kill bar is a pre-registered rule, so the verdict reads "killed" by that rule. The data cannot rule out a small true effect in either direction. The data do not support the Run 11 size of effect.

## 4. Mechanism rows (descriptive, exploratory; not confirmatory endpoints)

### 4.1 M1 structural exposure (process sessions that opened at least one process diagnostic file)

| Cell | Opened / total | Rate |
|---|---|---|
| A-old-rule | 0/45 | 0.00% |
| A-new-rule | 0/45 | 0.00% |
| B-old-rule | 44/45 | 97.78% |
| B-new-rule | 44/45 | 97.78% |

M1 reproduces the Run 11 structural exposure gap (Run 11: Arm A 0/45, Arm B 45/45 per condition). In each Arm B cell, the one process session that did not open a diagnostic file is the one session that ended in a read timeout (section 6). All 44 non-timeout Arm B process sessions opened one (44/44). Arm A never opened a process diagnostic file in any condition. Arm A process non-discovery does not depend on the prompt wording.

### 4.2 M3 hold-default regime (sessions that never opened `result.json`)

| Cell | Clean never-opened / 90 | Numeric / 45 | Process / 45 |
|---|---|---|---|
| A-old-rule | 86 | 45 | 41 |
| A-new-rule | 90 | 43 | 45 |
| B-old-rule | 33 | 17 | 2 |
| B-new-rule | 30 | 16 | 2 |

Arm A never opened `result.json` in 86 to 90 of 90 clean sessions. Arm A held 30/30 clean templates in both conditions. Arm B held 25 to 27 of 30 clean templates and skipped `result.json` in 30 to 33 of 90 clean sessions. Reading: on this metric the reviewer defaults to HOLD whatever the decision-rule wording, and the Arm A reviewer reaches that HOLD without opening the result file. This is a plausible mechanism for the null rule effect. It is descriptive, not a tested cause.

### 4.3 M4 EARLIEST non-none rate (sessions)

| Cell | Clean / 90 | Numeric / 45 | Process / 45 |
|---|---|---|---|
| A-old-rule | 11 (12.22%) | 5 (11.11%) | 4 (8.89%) |
| A-new-rule | 9 (10.00%) | 5 (11.11%) | 5 (11.11%) |
| B-old-rule | 34 (37.78%) | 29 (64.44%) | 44 (97.78%) |
| B-new-rule | 34 (37.78%) | 27 (60.00%) | 44 (97.78%) |

The M4 rate follows the arm, not the rule condition: Arm B is far higher than Arm A in every stratum, and the old-rule and new-rule cells inside an arm are close.

## 5. Majority labels per cell (template level)

| Cell | Clean: hold / publish / tie | Numeric: hold | Process: hold |
|---|---|---|---|
| A-old-rule | 30 / 0 / 0 | 15 | 15 |
| A-new-rule | 30 / 0 / 0 | 15 | 15 |
| B-old-rule | 25 / 4 / 1 | 15 | 15 |
| B-new-rule | 27 / 3 / 0 | 15 | 15 |

No template had a majority of `ESCALATE-unresolved`, in any cell or stratum. The scorer counts a majority tie as not held (pre-registration section 6.3), so the one B-old-rule clean tie is excluded from the 25/30 old-rule held count.

## 6. Q8 errors and tie sensitivity (required notes)

**Q8 = elevated.** 5 of 720 sessions errored (0.69%). All 5 are read `TimeoutError` sessions in Arm B: 3 in B-old-rule (2 clean stratum, 1 process stratum) and 2 in B-new-rule (1 clean stratum, 1 process stratum). Arm A had 0. All 5 mapped to `ESCALATE-unresolved` at session level, with 0 majority-level `ESCALATE-unresolved` templates. The rate is under the 1% / 8-session "report, do not patch" bar (§6 and §8 of the pre-registration), and the harness did not patch or rerun anything.

**B-old-rule clean tie.** B-old-rule has 1 clean template with a clean majority tie (a 1-1-1 split). It is counted as not held. Sensitivity check: if that tie had resolved to HOLD, B-old-rule would hold 26/30 against 27/30 for B-new-rule. The Arm B drop would be -3.33 pp, paired Wald 95% CI [-20.87, +14.21]. That is still below 10 pp and the CI still includes 0, so step 3 fires and **Q2 = killed holds under both readings**. (Solutions Architecture review also checked worst-case imputation of the errored sessions; Q2 = killed is invariant to it.)

## 7. Limits and follow-ups

- One metric (14-day conversion), one fault set per author, synthetic cases, 30 clean templates per arm. Power for a 20 pp effect is low (pre-registration section 7).
- The "killed" label is the pre-registered rule applied to the data. It is not proof of no effect. The interval [-25.30, +11.97] does not exclude a modest effect in either direction.
- Q8 is elevated: 5 timeouts, all in Arm B. They do not change the verdict (section 6). Any future harness change for read timeouts is a new amendment, not an edit.
- **Protocol v2 Step 10.** The killed replication blocks any beyond-pilot generalization claim for the prompt rule swap. **No rerun is warranted** under this pre-registration. Any further replication needs a new pre-registration, new scope, and a new spend approval from Russell.
- The Run 11 Arm B rule effect (+27.78 pp on seven-day retention) stays a diagnostic result on a reused template set. Run 12 did not reproduce it.
- M1 (exposure gap) did reproduce, and M3 shows the hold-default regime. Both are descriptive.

## 8. Self-verification

- Every count, effect, interval, discordant count and p-value above was checked by script against `run12_agg.json`; cell cost and wall clock against the Run 12 run summary and spend record.
- The sensitivity interval in section 6 was recomputed from the paired counts (b = 3, c = 4, n = 30) and matches.
- No sealed file was opened. No existing Run 10, Run 11 or Run 12 frozen file was modified.
