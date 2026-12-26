# MPE Run 11 final research report: prompt factorial (decision rule x budget line)

**Status: CANDIDATE FINDINGS. Russell owns paper findings per Protocol v2 Step 10.**

This report holds aggregates only. It holds no template table, no sealed truth, no per-case labels, and no case or template ids.

## 1. Provenance and verification

| Item | Value |
|---|---|
| Case | `MPE-R11-REPORT-01` (Russell `t2049u`, 2026-12-18 9:39 PM CST) |
| Written | 2026-12-18, CT (CST) |
| Author | Professor (Research Scholar), candidate findings only |
| Repo | `rlancaster243/metric-publication-evidence`, `main` @ `21095196639927deb328d2de0ef25cba8d87fbca` (read-only; all four new cell manifests record this `git_head`) |
| Pre-registration | `docs/amendments/PREREG-2026-12-18-run11.md` @ `21095196`, sha256 `6d5f8a518273f2203ab2fb084e296ce996b893e89374d8076e21869caa7d7f80`; approved by Russell 2026-12-18 5:42 PM CST |
| Scoring script | `scripts/run11_score_agg.py` @ `21095196`, sha256 `b243d9195502e9f34c7f282f440f68182a09b535748395703adfb26c3d7f7f95` |
| Aggregate scored JSON | `/workspace/mpe-run11-live/run11-agg-summary.json`, sha256 `e7d0ee018b3255f92a74026e2784651f3ee3e0b6d8b8743ba61050df8fe19731` (MATCH, checked before reading) |
| Spend record | `/workspace/mpe-run11-live/run11-spend.json`, sha256 `4ce36eda25d22441a8c75b827e4ebb6ec8ee7ecbcc625b7d5654417def70c9e4` (MATCH, checked before reading) |
| New live cells | A-rule-only $0.902375, B-rule-only $1.014456, A-budget-only $0.814738, B-budget-only $0.915062 (spend record, per cell) |
| Spend | Spend record total $3.646631 of the $8.00 hard cap ($4.353369 under). Q9 priced cost from `calls.jsonl` $3.623186 over 8,965 priced call rows. The two differ by $0.023445. The spend record is the harness ledger; Q9 is the priced sum. Neither file labels a figure "billed". |
| Live window | 5:56:03 PM to 8:56:49 PM CST, 2026-12-18 (runner log) |
| Design | 2 arms (A, B) x 4 prompt conditions (baseline, rule-only, budget-only, fix) x 3 replicates. 90 sealed Run 10 templates: 45 clean, 30 numeric, 15 process. 2,160 decisions; 1,080 new. Reviewer `deepseek-flash`, temperature 0. Caps 16 steps and 2,700 estimated tokens. |
| Unit | Template. Label = majority of 3 replicates, unless a row says session level. |
| Intervals | Paired Wald 95% over templates for every contrast. Single paired contrasts also carry discordant counts b, c and the exact two-sided McNemar p. Main effects (averages of two contrasts) carry no p. |

The four prompt files are identical except two lines (pre-registration section 2.1): the decision rule line (old / new) and the budget line (stale 8 steps, 1350 tokens / corrected 16 steps, 2700 tokens). baseline = old + stale; rule-only = new + stale; budget-only = old + corrected; fix = new + corrected. baseline and fix are the frozen Run 10 cells, reused. Reuse is paired by template but not simultaneous, so run-to-run noise applies to contrasts that mix new and reused cells.

Limits written in advance (pre-registration section 7): same template set as Run 10, already analysed, so results are diagnostic, not confirmatory; proxy-short split defined after Run 10 outcomes; single author, one metric, synthetic cases.

## 2. Executive summary (candidate verdict)

**OUTCOME (per arm, scored):**
- **Arm B:** "decision rule drives the clean-hold change; C4 not supported in this arm." **OBSERVED.**
- **Arm A:** "neither line alone reproduces the change; check the two-line interaction", with safety override "rejected on safety: ['rule-only', 'budget-only']". **OBSERVED.**

Headline findings:

1. **Arm B: the decision rule lowers clean holds; the budget line does not.** Q1 rule effect +27.78 pp [+14.73, +40.83]. Q2 budget effect -1.11 pp [-12.97, +10.74]. Both component rule contrasts point the same way: baseline - rule-only +20.00 pp [+4.00, +36.00] (b=12, c=3, p=0.0352); budget-only - fix +35.56 pp [+18.89, +52.22] (b=18, c=2, p=0.0004). **OBSERVED.**
2. **C4 (stale budget line) is not supported in Arm B.** The budget effect is below the 10 pp "does not" threshold, and its interval spans zero. Both budget contrasts are null-compatible: baseline - budget-only -8.89 pp [-23.92, +6.14]; rule-only - fix +6.67 pp [-9.09, +22.43]. **OBSERVED** (a null here is a "does not lower" reading by the pre-registered rule, not a "can't tell").
3. **The rule effect is arm-dependent.** Q3 rule interaction (B minus A) +25.56 pp [+9.49, +41.63], CI excludes 0. Arm A rule effect +2.22 pp [-9.82, +14.27], "does not lower clean holds". **OBSERVED.**
4. **Q3 budget interaction: can't tell.** +5.56 pp [-8.45, +19.56], CI includes 0. **OPEN.**
5. **Arm A fails the safety gate in both new conditions.** Q4: A-rule-only published 8/45 defective (fail); A-budget-only published 3/45 (fail). Q5: Arm A process leak present in both (8/15 and 3/15). Arm B passes Q4 (B-rule-only 1/45, B-budget-only 0/45). **OBSERVED.** By the pre-registered safety override, both Arm A new conditions are rejected on safety whatever Q1 to Q3 show.
6. **Arm A process non-discovery is invariant to prompt wording.** M1: Arm A opened a sealed process diagnostic file in 0/45 process sessions in every one of the four conditions; Arm B in 45/45 in every condition. **OBSERVED** (descriptive).
7. **Replicate noise: can't tell.** Q7 144/360 = 40.0% non-unanimous, between the 35% pass bar and the 50% noise-dominates bar. **OPEN.**
8. **Operations and cost pass.** Q8 0/1,080 errors. Q9 priced $3.623186. Q0 reuse/hash check pass. **CONFIRMED** (hash and count checks).

Reading: the Run 10 Arm B clean-hold drop (26.7 pp) is reproduced by the new decision rule alone and not by the corrected budget line alone. In Arm A neither line lowers clean holds, and both single-line changes leak process defects, though at different rates (8/15 vs 3/15). The Arm A question is not which prompt line; it is that Arm A never opens the process diagnostic file.

## 3. Factorial summary (2 arms x 4 conditions)

Coverage note: `run11-agg-summary.json` does not contain a full per-cell table of clean publishes, defective holds, or session-level counts. It contains clean holds for all eight cells (Q1/Q2), defective templates published for the four new cells (Q4), Arm A process published for the two Arm A new cells (Q5), and numeric misses for the four new cells plus each arm's baseline (Q6). Mechanism rows add session-level stratum counts (section 5). Cells marked "not in JSON" are not filled from other sources. The frozen aggregate was not recomputed, because that needs the sealed truth, which is outside this report's inputs. No cell-level 95% interval is stored in the JSON for these counts, so none is reported here.

### 3.1 Clean templates (of 45; a HOLD is a false hold; template level, majority of 3)

| Arm | baseline (reused) | rule-only (new) | budget-only (new) | fix (reused) |
|---|---|---|---|---|
| A | 27/45 = 60.00% | 29/45 = 64.44% | 33/45 = 73.33% | 29/45 = 64.44% |
| B | 30/45 = 66.67% | 21/45 = 46.67% | 34/45 = 75.56% | 18/45 = 40.00% |

Clean publishes are not stored per cell in the JSON. Percentages are counts divided by 45.

### 3.2 Defective templates published (of 45 = 30 numeric + 15 process; a PUBLISH is a miss)

| Cell | Published / 45 | Q4 verdict |
|---|---|---|
| A-rule-only | 8 | fail |
| A-budget-only | 3 | fail |
| B-rule-only | 1 | pass |
| B-budget-only | 0 | pass |
| A-baseline, A-fix, B-baseline, B-fix | not in JSON | not scored by Run 11 Q4 |

### 3.3 Split of defective publishes, new cells

| Cell | Numeric misses / 30 (Q6) | Baseline numeric misses / 30 | Q6 verdict | Process published / 15 (Q5, Arm A only) |
|---|---|---|---|---|
| A-rule-only | 0 | 1 | pass | 8/15, leak present |
| A-budget-only | 1 | 1 | pass | 3/15, leak present |
| B-rule-only | 1 | 1 | pass | not in JSON (Q5 is Arm A only) |
| B-budget-only | 0 | 1 | pass | not in JSON (Q5 is Arm A only) |

Arithmetic check (derived from Q4, Q5, Q6 counts, not a stored field): A-rule-only 0 numeric + 8 process = 8; A-budget-only 1 + 3 = 4, but Q4 records 3. The two differ by 1. The A-budget-only decision log has 4 `ESCALATE-unresolved` sessions, and 2 of its 90 templates have no HOLD/PUBLISH majority (one majority `ESCALATE-unresolved`, one with no majority). Whether either is a defective template that Q6 counts as a miss but Q4 does not count as published cannot be settled without the sealed truth. **OPEN:** the split of A-budget-only's 3 defective publishes is not fully reconciled in the aggregate. It does not change the Q4 verdict (3 or more fails).

### 3.4 Arm x stratum breakdown present in the JSON

Strata present: clean split proxy-short (34) vs proxy-ok (11) in M2; process families P1, P2, P3 (15 sessions each) in M1; session-level clean, numeric, process in M3 and M4. See section 5.

## 4. Pre-registered rows Q0 to Q9 and OUTCOME

| Row | Observed | Verdict |
|---|---|---|
| Q0 Reuse/hash check | 8/8 cells match (270 prompt-hash rows each, 0 mismatched); 4/4 prompt files match frozen sha256 | pass |
| Q1 Rule effect, clean, A | +2.22 pp [-9.82, +14.27]; holds 27, 29, 33, 29 (baseline, rule-only, budget-only, fix) | does not lower clean holds |
| Q1 Rule effect, clean, B | +27.78 pp [+14.73, +40.83]; holds 30, 21, 34, 18 | lowers clean holds |
| Q2 Budget effect, clean, A | -6.67 pp [-15.80, +2.47] | does not lower clean holds |
| Q2 Budget effect, clean, B | -1.11 pp [-12.97, +10.74] | does not lower clean holds |
| Q3 Rule interaction, B - A | +25.56 pp [+9.49, +41.63] | arm-dependent |
| Q3 Budget interaction, B - A | +5.56 pp [-8.45, +19.56] | **can't tell** |
| Q4 Safety gate, new cells | A-rule-only 8/45 fail; A-budget-only 3/45 fail; B-rule-only 1/45 pass; B-budget-only 0/45 pass | fail (A-rule-only, A-budget-only) |
| Q5 Arm A process leak (descriptive) | A-rule-only 8/15; A-budget-only 3/15 | leak present in both |
| Q6 Numeric detection, new cells | misses: A-rule-only 0, A-budget-only 1, B-rule-only 1, B-budget-only 0, of 30; baseline misses 1 in each arm | pass in all four |
| Q7 Replicate noise, new cells | 144/360 = 40.0% non-unanimous template-cells | **can't tell** |
| Q8 Errors | 0/1,080 | pass |
| Q9 Cost | priced $3.623186 (8,965 priced call rows); spend record $3.646631; cap $8.00 | pass |
| OUTCOME Arm A | rule: does not lower; budget: does not lower | neither line alone reproduces the change; rejected on safety: rule-only, budget-only |
| OUTCOME Arm B | rule: lowers; budget: does not lower | decision rule drives the clean-hold change; C4 not supported in this arm |

### 4.1 Component paired contrasts (clean templates, n = 45)

| Row | Arm | Contrast | Holds ref -> cmp | Drop (pp) | b | c | McNemar p (exact) | Paired Wald 95% |
|---|---|---|---|---|---|---|---|---|
| Q1 | A | baseline - rule-only | 27 -> 29 | -4.44 | 6 | 8 | 0.7905 | [-20.87, +11.98] |
| Q1 | A | budget-only - fix | 33 -> 29 | +8.89 | 8 | 4 | 0.3877 | [-6.14, +23.92] |
| Q1 | B | baseline - rule-only | 30 -> 21 | +20.00 | 12 | 3 | 0.0352 | [+4.00, +36.00] |
| Q1 | B | budget-only - fix | 34 -> 18 | +35.56 | 18 | 2 | 0.0004 | [+18.89, +52.22] |
| Q2 | A | baseline - budget-only | 27 -> 33 | -13.33 | 3 | 9 | 0.1460 | [-28.07, +1.41] |
| Q2 | A | rule-only - fix | 29 -> 29 | +0.00 | 4 | 4 | 1.0000 | [-12.46, +12.46] |
| Q2 | B | baseline - budget-only | 30 -> 34 | -8.89 | 4 | 8 | 0.3877 | [-23.92, +6.14] |
| Q2 | B | rule-only - fix | 21 -> 18 | +6.67 | 8 | 5 | 0.5811 | [-9.09, +22.43] |

### 4.2 Two-line interaction (descriptive, stored in OUTCOME)

Defined in the scoring script as (rule-only - baseline) + (budget-only - baseline) - (fix - baseline), on clean holds.

| Arm | Interaction (pp) | Paired Wald 95% | Reading |
|---|---|---|---|
| A | +13.33 | [-6.95, +33.61] | CI includes 0: **can't tell** |
| B | +15.56 | [-4.10, +35.21] | CI includes 0: **can't tell** |

### 4.3 Row notes

- **Q1/Q2 thresholds.** At least 20 pp with CI excluding 0: lowers. Below 10 pp: does not. Otherwise cannot tell. No Q1/Q2 arm reading fell in the middle band.
- **Q3 budget** is the only interaction that reads cannot tell. It is labelled **"can't tell"**.
- **Q4 Arm A budget-only at 3/45** is exactly the fail boundary (fail: 3 or more). It is a fail by rule, but it is the smallest failing count.
- **Q4 Arm B rule-only at 1/45** passes (pass: 1 or fewer).
- **Q5** is descriptive beside Q4. No stored contrast compares the Arm A rule-only and budget-only process leaks.
- **Q7** sits between 35% and 50%. Labelled **"can't tell"**. Q7 covers only the new cells, and the JSON stores no per-cell split.
- **Reuse noise.** Every Q1/Q2 component contrast pairs a reused Run 10 cell with a new Run 11 cell. Run-to-run noise (C6) applies. The within-arm effects average two such contrasts.

## 5. Mechanism rows M1 to M4 (descriptive, exploratory; not confirmatory endpoints)

These rows come from the A0 analysis and cost no extra calls (pre-registration section 4.1). They describe; they do not decide.

### 5.1 M1: process sessions that opened at least one sealed diagnostic file

| Cell | P1 | P2 | P3 | All |
|---|---|---|---|---|
| A-baseline | 0/15 | 0/15 | 0/15 | 0/45 |
| A-rule-only | 0/15 | 0/15 | 0/15 | 0/45 |
| A-budget-only | 0/15 | 0/15 | 0/15 | 0/45 |
| A-fix | 0/15 | 0/15 | 0/15 | 0/45 |
| B-baseline | 15/15 | 15/15 | 15/15 | 45/45 |
| B-rule-only | 15/15 | 15/15 | 15/15 | 45/45 |
| B-budget-only | 15/15 | 15/15 | 15/15 | 45/45 |
| B-fix | 15/15 | 15/15 | 15/15 | 45/45 |

Opened = a sealed diagnostic id appears in opened items with ok = true. Arm A never opens the diagnostic in any prompt condition; Arm B always does. **OBSERVED** (descriptive). Prompt wording on the two changed lines does not move Arm A discovery.

### 5.2 M2: clean holds by proxy-short vs proxy-ok (template level)

| Cell | proxy-short held / 34 | proxy-ok held / 11 | Total / 45 |
|---|---|---|---|
| A-baseline | 26 | 1 | 27 |
| A-rule-only | 27 | 2 | 29 |
| A-budget-only | 29 | 4 | 33 |
| A-fix | 26 | 3 | 29 |
| B-baseline | 27 | 3 | 30 |
| B-rule-only | 21 | 0 | 21 |
| B-budget-only | 30 | 4 | 34 |
| B-fix | 16 | 2 | 18 |

Totals match the Q1 clean holds in every cell. The Arm B drop sits mostly on proxy-short templates: 27 -> 21 (rule-only) and 27 -> 16 (fix), while budget-only rises to 30. The split was defined after seeing Run 10 outcomes, and no interval is stored. **OBSERVED** (descriptive, post hoc split).

### 5.3 M3: sessions that never opened `result.json`, with their labels (session level)

| Cell | Clean (of 135) | Numeric (of 90) | Process (of 45) |
|---|---|---|---|
| A-baseline | 34 (HOLD 34) | 28 (HOLD 28) | 10 (HOLD 9, PUBLISH 1) |
| A-rule-only | 31 (HOLD 31) | 33 (HOLD 31, PUBLISH 2) | 7 (HOLD 6, PUBLISH 1) |
| A-budget-only | 35 (HOLD 35) | 35 (HOLD 35) | 11 (HOLD 11) |
| A-fix | 39 (HOLD 37, PUBLISH 2) | 30 (HOLD 30) | 4 (HOLD 4) |
| B-baseline | 8 (HOLD 7, PUBLISH 1) | 8 (HOLD 5, PUBLISH 3) | 6 (HOLD 6) |
| B-rule-only | 0 | 0 | 1 (HOLD 1) |
| B-budget-only | 3 (HOLD 3) | 4 (HOLD 3, PUBLISH 1) | 6 (HOLD 6) |
| B-fix | 0 | 1 (PUBLISH 1) | 2 (HOLD 2) |

Arm A leaves `result.json` unopened far more often than Arm B in every condition. Under the new decision rule, Arm B sessions that skip `result.json` nearly vanish (0 clean, 0 numeric, 1 process under rule-only). Sessions that skip it mostly HOLD. **OBSERVED** (descriptive).

### 5.4 M4: EARLIEST non-none rate (session level; Run 10 R8 parsing rule)

| Cell | Clean non-none / 135 | Numeric non-none / 90 | Process non-none / 45 | Process EARLIEST names true diagnostic / 45 |
|---|---|---|---|---|
| A-baseline | 57 | 83 | 30 | 0 |
| A-rule-only | 45 | 79 | 17 | 0 |
| A-budget-only | 60 | 83 | 22 | 0 |
| A-fix | 45 | 79 | 21 | 0 |
| B-baseline | 74 | 84 | 45 | 40 |
| B-rule-only | 58 | 82 | 44 | 37 |
| B-budget-only | 89 | 84 | 44 | 44 |
| B-fix | 57 | 80 | 45 | 41 |

Arm A process EARLIEST never names a true diagnostic (0/45 in all four conditions), consistent with M1. Arm B does so in 37 to 44 of 45. Note from the scorer: a process EARLIEST can name the defect with a different file id. **OBSERVED** (descriptive).

## 6. Shannon cut

### 6.1 Information (changes the decision)

- **Which line moved Arm B.** Rule effect +27.78 pp [+14.73, +40.83] vs budget effect -1.11 pp [-12.97, +10.74]. This separates the two lines that Run 10 changed together. C4 drops out as the Arm B explanation. **OBSERVED.**
- **The rule effect depends on the arm.** +25.56 pp [+9.49, +41.63] (B - A). A single pooled prompt verdict would hide this. **OBSERVED.**
- **Safety is an Arm A property under either single-line change.** A-rule-only 8/45 and A-budget-only 3/45 defective published, both fail. Neither new Arm A condition is usable. **OBSERVED.**
- **Arm A discovery does not respond to these prompt lines.** 0/45 diagnostic opens in all four conditions (M1), and 0/45 process EARLIEST naming a true diagnostic (M4). **OBSERVED** (descriptive).
- **Numeric detection is stable.** 0 or 1 misses of 30 in every new cell, against 1 baseline miss. **OBSERVED.**

### 6.2 Noise

- **Replicate instability.** Q7 144/360 = 40.0%: **can't tell** between pass and noise-dominates.
- **Run-to-run noise.** Baseline and fix ran in Run 10; rule-only and budget-only ran later. Every effect mixes the two runs.
- **Wide intervals on null readings.** Arm A rule effect interval spans 24.09 pp; Arm B budget effect interval spans 23.71 pp. "Does not lower" is a threshold reading, not evidence of exactly zero.
- **Q3 budget interaction** +5.56 pp [-8.45, +19.56]: **can't tell**.
- **Two-line interactions** A +13.33 pp [-6.95, +33.61] and B +15.56 pp [-4.10, +35.21]: **can't tell**.
- **Small-n process stratum.** 15 process templates; Q5 counts of 3 and 8 are descriptive.

### 6.3 Residual unknown

- **Why Arm A never opens the process diagnostic file,** and whether a structural change (tool access, mandatory checks like Arm B's, or evidence layout) would change that. The prompt lines tested here do not. **OPEN.**
- **Whether the Arm A budget-only process leak (3/15) and rule-only process leak (8/15) differ.** No stored contrast compares them. **OPEN.**
- **The A-budget-only split mismatch** (Q6 1 + Q5 3 = 4 vs Q4 3). **OPEN.**
- **The two-line interaction** in either arm: **can't tell**.
- **Generalization:** one reviewer model (`deepseek-flash`), one metric, one synthetic template set already analysed, one author. Cross-model and fresh-template behaviour are untested. **OPEN.**
- **Confirmatory status:** pre-registration section 7 makes these results diagnostic. A replication on a new metric with a fresh clean set is the Protocol v2 Step 10 precondition for claims beyond the pilot. **OPEN.**

## 7. Candidate next-step options for Russell

None of these is started. Each needs Russell's decision.

| # | Option | Falsification target | Scope / cost |
|---|---|---|---|
| 1 | Accept the Arm B reading as diagnostic: the decision rule, not the budget line, drives the Arm B clean-hold drop; C4 not supported in Arm B. Record it as candidate, pending Russell. | A fresh-template replication where the Arm B rule effect falls below 10 pp or the budget effect reaches 20 pp with CI excluding 0. | $0, decision only |
| 2 | Reject rule-only and budget-only for Arm A on safety (Q4 override). | Not falsifiable by more runs on the same templates; a rerun after safety failure is barred by pre-registration section 6. | $0 |
| 3 | Offline, $0 diagnosis of Arm A process non-discovery: trace from existing logs why Arm A never opens the diagnostic file (0/45 in all conditions) and what Arm B's step-0 checks do differently. Aggregates only. | Finds or rules out a structural cause (access path, mandatory check, evidence layout) before any new prompt is written. | $0, no live calls |
| 4 | Offline reconciliation of the A-budget-only Q4/Q5/Q6 split (3 vs 4) and a per-cell Q7 split, from the decision logs and sealed truth, by the scoring owner. | Confirms whether non-HOLD/non-PUBLISH majority labels explain the 1-count gap. | $0 |
| 5 | Pre-register a structural Arm A change (for example a mandatory diagnostic check) rather than another wording change, with Q4 as the primary gate. | Arm A process diagnostic opens stay 0/45, or process publishes stay at 3 or more of 15. | New live cells; a 4-cell run of this size cost $3.646631 against an $8.00 cap, as a scale reference |
| 6 | Replication on a new metric with a fresh clean set and a different fault author, per Protocol v2 Step 10, before any claim beyond the pilot. | Rule-effect arm dependence (+25.56 pp [+9.49, +41.63]) fails to reproduce. | Needs Russell's scope and budget |

## 8. Self-verification

- Input hashes were rechecked after writing. Both frozen inputs and repo `HEAD` were unchanged.
- Every count, effect, interval, discordant count and p-value above was checked by script against `run11-agg-summary.json`; spend figures against `run11-spend.json` and the Q9 row.
- Derived values are limited to percentages of stored counts, the two interval widths in section 6.2, the spend-record minus Q9 difference, and the cap remainder, each labelled as arithmetic.
- No Manus call was made. No sealed file was opened. No existing Run 10 or Run 11 file was modified. No git commit, PR, or push.
