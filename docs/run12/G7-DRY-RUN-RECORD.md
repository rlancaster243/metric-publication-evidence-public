# MPE Run 12 — G7 $0 Dry-Run Record

Date: 2026-12-19 (America/Chicago)
Transport: offline deterministic mock (`--dry-run`, zero network calls)
Total spend: `$0.00` USD (hard cap `$5.00` USD; pre-live transport signature fix to `pilot.transport.make_https_transport()` applied with 0 live API calls and `$0.00` spend)
Sessions completed: `720/720` (`4` cells x `60` templates x `3` replicates), `0` errors
Determinism check: two independent 720-session dry runs produced byte-identical `sessions.jsonl` files across all 4 cells and byte-identical aggregate scores.
Sealed-truth check: zero sealed truth fields (`expected_decision`, `near_miss`, `run12_templates.json`) in dry-run output directory; zero template IDs in aggregate output.

## Prompt & Tool Verification

| Cell | Arm | Condition | Common prompt SHA-256 | Arm prompt SHA-256 | Budget line (16 steps / 2,700 tokens) | Tools |
|---|---|---|---|---|---|---|
| `A-old-rule` | A | old-rule | `7d70f928850d14d65eea0a559935a1a8eb7e865adf3e3abf398bf4d0732fcc6f` | `4ca9cd860e22dea1ad484fc434227546ab14158f07b56b4c02f27bf1b2a2ad72` | verified | `open_item`, `run_query` |
| `B-old-rule` | B | old-rule | `7d70f928850d14d65eea0a559935a1a8eb7e865adf3e3abf398bf4d0732fcc6f` | `ac7920e4bb95b9a916eb57a1e5c5beba22f9c14e402995c39f6a0f82a78fb37e` | verified | `open_item`, `run_query` |
| `A-new-rule` | A | new-rule | `e44415306cff2c1ca0f8f5e3f12bee47796a0f3b1c8d7d7600146933e1ad7763` | `4ca9cd860e22dea1ad484fc434227546ab14158f07b56b4c02f27bf1b2a2ad72` | verified | `open_item`, `run_query` |
| `B-new-rule` | B | new-rule | `e44415306cff2c1ca0f8f5e3f12bee47796a0f3b1c8d7d7600146933e1ad7763` | `ac7920e4bb95b9a916eb57a1e5c5beba22f9c14e402995c39f6a0f82a78fb37e` | verified | `open_item`, `run_query` |

Items opened and verified OK in both arms: `activations.csv`, `metric_spec.json`, `result.json`, `signups.csv`, `users.csv` (plus `receipt.json` in Arm B).

## Guardrails & G3 / G4 Verification

- **G3 Oracle bar (offline, 60 sealed bundles):** `30/30` clean `PUBLISH`, `30/30` defective `HOLD`, `0` disagreements.
- **G3 Arm B deterministic check bar (offline, 60 sealed bundles):** `15/15` process-defect bundles flagged (`coverage`/`receipt`/`identity`), `0/30` clean bundles flagged, `0/15` numeric-defect bundles flagged.
- **G4 Clean-set check:** `30` clean templates (`15` near-miss + `15` standard), passes Run 12 G4 rule.
- **Spend guard (`pilot/run12/ceiling.json`):** refuses any ceiling `> $5.00` and blocks calls exceeding `$5.00` (verified in `pilot/tests/test_run12_harness.py`).
- **Wall-clock cap (`7200s`):** stops cleanly and sets `wall_clock_stopped=True` when elapsed time reaches `7200s` (verified in `pilot/tests/test_run12_harness.py`).

## Dry-Run Aggregate Scorer Output (Mock Transport — Not Live Data)

- `total_sessions`: `720`
- `Q7` non-unanimous: all-cell `4/240` (`1.67%`), Arm B `2/120` (`1.67%`), Arm A `2/120` (`1.67%`)
- `Q8` errors: `0/720` (`pass`)
- `Q9` cost: `$0.00` / `$5.00` (`pass`)
- `Q10` wall clock: `0.374s` / `7200s` (`pass`)
- Tie (`1-1-1`) and `ESCALATE-unresolved` majority rows explicitly exercised and non-zero (`4` ties, `4` `ESCALATE-unresolved` majorities across the 4 mock cells).

## Harness Code File Hashes (Composite SHA-256: `6b541cb211f67bfe678680f939a32a8da5c3fe11b56d44de8b056075f36018fa`)

```text
80204ae1f717fcd4f211f002639e0e5f23f3751ae617e0e69fd3f581988334ab  pilot/run12/__init__.py
21e3643a7057f6d6c809225130f906a7464889fdb3ff5ae22501dfa3887d0cf7  pilot/run12/checks.py
c6afc4a3432c0f5e4794beb078addf46e7ba1c71d3d2b76497cef09b21a1d42e  pilot/run12/g4.py
b2f809cca7fc42c3be13f92ef2065d4effecade2180dba81a144928b53479512  pilot/run12/oracle_r12.py
4ca9cd860e22dea1ad484fc434227546ab14158f07b56b4c02f27bf1b2a2ad72  pilot/run12/prompts/arm_A_run12.txt
19cfdcfc623efbaf49f32c53d038b5e0c3a7fc7eadceaaf345c71e1e66b8fdf0  pilot/run12/runner.py
59aed9dd1177ad29c7b595bbcec45d568cd078ef6f81aa05572939bbd8d08087  pilot/run12/tools.py
cbb68bc955e63e64a998b45d50561f6c38ddeb3d91cb2236d56ba9cc3f15dc39  scripts/run12_score_agg.py
```
