# MPE Run 11 addendum: acceptance and $0 offline reconciliation

This addendum holds aggregates only. It holds no template table, no sealed truth, no per-case labels, and no case or template ids. It uses only code and committed aggregates (`docs/run11/run11-agg-summary.json`). It does not use raw session logs or sealed truth.

## 1. Status

**ACCEPTED (Diagnostic).**

- Russell approved accepting the Run 11 findings on 2026-12-19 (Solutions Architecture room go + `t2061u`), per Protocol v2 Step 10.
- The frozen `docs/run11/RUN11-REPORT.md` (sha256 `b05a7f3d5484f6c73790e6bddf024f30937e8431355132890233567dccae54a4`) stays byte-identical. The report keeps its own header text "CANDIDATE FINDINGS"; this addendum records the acceptance.
- Accepted status is diagnostic. It is not confirmatory replication.

## 2. Accepted diagnostic readings

| Reading | Evidence | Status |
|---|---|---|
| In Arm B, the decision rule drives the clean-hold drop. | Q1 Arm B `+27.78 pp [+14.73, +40.83]` | ACCEPTED (diagnostic) |
| In Arm B, the budget line does not drive the clean-hold drop. | Q2 Arm B `-1.11 pp [-12.97, +10.74]` | ACCEPTED (diagnostic) |
| C4 is not supported in Arm B. | Q2 Arm B above | ACCEPTED (diagnostic) |
| Arm B passes the Q4 safety gate. | Q4 `B-rule-only 1/45`, `B-budget-only 0/45` | ACCEPTED (diagnostic) |
| The rule effect depends on the arm. | Q3 rule effect `B - A = +25.56 pp [+9.49, +41.63]` | ACCEPTED (diagnostic) |
| The Arm A single-line conditions are rejected on safety (Q4 override). | Q4 `A-rule-only 8/45`, `A-budget-only 3/45`, both `fail` | REJECTED (safety) |

- No further wording reruns on the reused Run 10 templates for Arm A.
- Scope limit retained: Run 11 reuses the Run 10 templates. A fresh-metric replication (Protocol v2 Step 10) is required for claims beyond the pilot.

## 3. $0 offline reconciliation (code and committed aggregates only)

Debug Examiner independently corroborated these checks from code and committed aggregates in `MPE-R12-SCOPE-01` Cycle 1.

### 3.1 `A-budget-only` 3-vs-4 split (`RUN11-REPORT.md` section 3.3; also listed in section 6.3)

**Closed. Gap `0`. The difference is a definition difference, not a scorer bug.**

- `scripts/run11_score_agg.py` defines Q4 as `majority == PUBLISH` (L282-283, L386) and Q6 as not held, that is `majority != HOLD` (L279-280, L407).
- Committed `docs/run11/run11-agg-summary.json` records, for `A-budget-only`: `Q4 = 3/45`, `Q5 = 3/15` (process published), `Q6 = 1/30` (numeric not held).
- Algebraically, the numeric stratum contributes `0/30` numeric `PUBLISH` majorities and `1/30` non-HOLD, non-PUBLISH numeric majority. So `Q6 1 + Q5 3 = 4` counts one numeric majority that Q4 does not count.
- The Q4 fail verdict for `A-budget-only` is unchanged.

### 3.2 Q7 replicate jitter

- Q7 = `144/360` (`40.0%`), verdict `cannot tell` ("can't tell"). Confirmed in committed `run11-agg-summary.json`.

### 3.3 Arm A `0/45` process diagnostic non-discovery (M1)

**Structural exposure gap, not tool refusal or prompt wording.**

- `pilot/generator/build.py` (L48-57) maps the `P1`-`P3` diagnostics to bundle metadata files (`coverage_manifest.json`, `high_water_mark_us.txt`, `approval.json`, `release_history.json`). In Arm B these surface as mandatory findings (protocol v2, current line 110; the code comment cites `protocol :109`, the line number before later amendments).
- Both arms get the same tools, `open_item` and `run_query` (`pilot/arms/definitions.py` L100-103; dispatched in `pilot/agent_loop.py` L232-246). `pilot/tools/open_item.py` (L19-30) permits all 4 metadata filenames.
- Committed M1: Arm A opened a diagnostic in `0/45` sessions in each of its 4 conditions (`0/180`). Arm B opened a diagnostic in `45/45` sessions in each of its 4 conditions (`180/180`).
- Therefore, Run 11 Arm A process leaks are not cited as a budget-binding H2 effect.

## 4. Next step

- Scope **MPE Run 12** as a fresh-metric Protocol v2 Step 10 replication (T1).
- Defer Arm A step-0 patches on reused templates (T2) and shadow-mode analytics QA (T3) until T1 passes.
- No live spend is authorized by this addendum.
