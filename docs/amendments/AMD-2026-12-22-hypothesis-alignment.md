# AMD-2026-12-22: hypothesis-aligned harness and scoring (Run 13)

Status: implemented on new isolated modules under `pilot/run13/` and `scripts/run13_score_agg.py`.
Amends: Protocol v2 Steps 3, 4, 5, 5b, 6, 9, and 10 for Run 13 onward.
Unchanged (byte-identical): all frozen Run 10, Run 11, and Run 12 modules, reports, pre-registrations, all 17 frozen prompts under `pilot/arms/prompts/`, `pilot/agent_loop.py`, `pilot/arms/definitions.py`, `pilot/tools/*`, `pilot/score.py`, `pilot/stats.py`, `pilot/system1.py`, `pilot/pipeline.py`, `pilot/budget/live-budget.json`, and all Lean/TLA+ formal files and `pilot/pins/formal-pins.json`.

## Why this amendment is needed

Runs 10–12 surfaced four structural misalignments between the earlier harness and the Protocol v2 (`H1`–`H7`) and Plan v3.3 (`H8`) hypothesis tests:

1. **Silent passing checks drove false holds (H6 / `g_sup`).**
   In the earlier harness, `run_check`, `lean_diff`, and `guard_findings` returned `()` when checks passed, causing `_format_findings` to display `"Mandatory findings: none"` on clean bundles — visually indistinguishable from Arm A. Paired with `"Do not assume that any file or item is present or absent without checking it"`, reviewers either burned their token cap re-checking files or defaulted to `HOLD` (40%–100% clean false holds across Runs 10–12).
2. **Hidden bundle file names broke Arm A access parity (H2).**
   The first user message listed only `E-nnn` distractor items, and `open_item` tool descriptions omitted the process metadata filenames (`coverage_manifest.json`, `high_water_mark_us.txt`, `approval.json`, `receipt.json`, `release_history.json`, `candidate.sha256`). Arm A opened a process diagnostic file in `0/45` process sessions across every condition in Runs 11 and 12, turning H2 into a hidden-filename artifact rather than a budget-constrained procedural contrast.
3. **Core verification files competed with optional distractors in one token pool, and System 1's cutoff drifted from `TOKEN_CAP` (H4 / H6).**
   Reading `result.json`, `candidate.sql`, raw CSVs, and SQL outputs consumed the same 2,700-token cap intended to ration `E-nnn` optional evidence (in Run 12, Arm A never opened `result.json` in 86–90 of 90 clean sessions). Meanwhile `pilot/system1.py` kept `BUDGET_TOKENS = 1350` while the reviewer cap rose to `2700`.
4. **Incomplete arm execution and scoring misalignment (H1–H8).**
   Runs 10–12 ran only Arms A and B. `pilot/score.py` and `pilot/stats.py` scored only H8 (`I` vs `A`) and awarded only `q = 1/2` (wrong-reason hold) when `B+` or `I` caught a numeric fault via the Lean differential (`result.json` + `forced_hold_reasons`) rather than an optional `E-nnn` item, silently suppressing H3 and H8.

## Changes implemented for Run 13

1. **Explicit `[PASS]` and `[FAIL]` check receipts (`pilot/run13/checks.py`).**
   Every pre-run deterministic check (`coverage`, `receipt`, `identity`, `lean_diff`, `guard_trace`) emits an explicit `[PASS]` receipt on zero findings or `[FAIL]` receipt(s) on failure. Arm A explicitly states that no pre-run checks ran. All receipt text passes the deny-list neutrality check.
2. **Static canonical bundle file catalog (`pilot/run13/tools.py`).**
   Every arm and every case receives the exact same static list of 11 openable bundle files in the first user message and in the `open_item` tool description, without pre-checking or leaking whether any file exists on a given case.
3. **Dual-pool split budget and synced System 1 cutoff (`pilot/run13/budget.py`, `pilot/run13/runner.py`).**
   - **Core verification pool** (plain bundle files + `run_query`): up to 16 steps and 8,000 estimated tokens; never consumes optional evidence tokens.
   - **Optional evidence pool** (`E-nnn` items): up to 16 steps and 1,350 estimated tokens (`OPTIONAL_TOKEN_CAP = 1350`), with deterministic UTF-8 character-boundary truncation. Because core verification no longer competes with optional distractors, setting the optional pool to `1,350` restores Protocol v2 Step 4's `~3x` full-read distractor ratio against the frozen generator (`AGENT_BUDGET_TOKENS = 1350`) and lifts Design Q's H4 `ranking_relevant_rate` to `0.888889` (`8/9 >= 0.50`).
   - **Overall session cap**: 24 total steps across both pools combined, with immediate termination to `FINAL_ANSWER_PROMPT_R13` if an assistant turn issues only exhausted-pool calls.
   - **System 1 sync**: `pilot/run13/runner.py` instantiates `System1(..., budget_tokens=OPTIONAL_TOKEN_CAP)` (`1350`), matching the reviewer's optional cutoff.
4. **Full 7-arm execution and H1–H7 + H8 classification (`pilot/run13/arms.py`, `pilot/run13/scoring.py`, `scripts/run13_score_agg.py`).**
   - Supports all seven arms (`A`, `B`, `B+`, `C`, `C-shuf`, `D`, `I`) with neutral versioned prompts in `pilot/run13/prompts/`.
   - Arm D records `d_triggered`, `d_trigger_reason`, `d_initial_label`, and `d_revised` under `contradiction_v2` (triggers on `PUBLISH` with any `[FAIL]` receipt or `HOLD` when all mandatory pre-run receipts are `[PASS]`), remaining flagged self-graded unless a verified second rater is recorded.
   - `q_value_r13` preserves `pilot/score.py` on clean and process cases and credits verified numeric catches via Lean differential (`forced_hold_reasons`) or SQL reconciliation (`sql_queries_run > 0` citing `result.json` or `candidate.sql`) as right-reason holds (`q = 1`), while blind holds without SQL or forced hold remain `q = 1/2`. H4 diagnostic reach strictly checks sealed `E-nnn` items only.
   - `score_run13` outputs aggregate-only JSON with every Protocol v2 `H1`–`H7` verdict, Plan v3.3 `H8` verdict with `g_sup`/`g_chal` qualifiers, Design Q prediction-band checks, and zero case/template IDs.

## Effect on prior results

Runs 10, 11, and 12 remain frozen historical records under their original pre-registrations and hashes. Run 13 is a new pre-registered experiment under `docs/amendments/PREREG-2026-12-22-run13.md`.
