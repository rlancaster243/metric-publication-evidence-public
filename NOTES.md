# Theorem Notes & Analysis

The retention core was restated Mathlib-free in `Retention/FSet.lean` (sorted dedup lists in place of `Finset`). Gap fixes 1–4 (lane MPE-1) added `Retention/Parse.lean` (strict decimal ingest, tick range, i64 µs UTC) and `Retention/Hold.lean` (quarantine hold, snapshot completeness hold, `releaseStatus`). See `REPORT.md` for fixture outputs and `#print axioms` output.

## Theorem Status

- `ret_dedup_invariant` (`Retention/Spec.lean`): Written as sketched in A2; no statement change.
- `ret_partition` (`Retention/Spec.lean`): Written as sketched in A2; valid as stated when `a : UserId → Tick` is a total function assigning one activation per user (see non-total analysis below).
- `counts_shift` (`Retention/Spec.lean`): Written as sketched in A2; no statement change.
- `counts_at_end` (`Retention/Spec.lean`): Written as sketched in A2; no statement change (relies on `W = 604800000000 > 0`).
- `not_counts_past` (`Retention/Spec.lean`): Written as sketched in A2; no statement change.
- `not_counts_tie` (`Retention/Spec.lean`): Written as sketched in A2; no statement change.
- `counts_down_closed` (`Retention/Spec.lean`): Written as sketched in A2; no statement change.
- `ret_boundary` (`Retention/Spec.lean`): Written as sketched in A2; no statement change.
- `ret_cons_null` (`Retention/Spec.lean`): Added helper showing prepending a null return row `(u, none)` does not change `ret a C L`.
- `firstAct_eq_none_iff` (`Retention/Spec.lean`): Added for A1 item 9; `firstAct A u = none` iff `u` has no non-null activation row in `A`.
- `firstAct_le` (`Retention/Spec.lean`): Added for A1 item 9; `firstAct A u` is `≤` every non-null activation of `u` in `A`.
- `firstAct_mem` (`Retention/Spec.lean`): Added for A1 item 9; if `firstAct A u = some a0`, then `(u, some a0) ∈ A`.
- `firstAct_dedup_invariant` (`Retention/Spec.lean`): Added for A1 item 9; duplicating or reordering rows in `A` leaves `firstAct A u` unchanged.
- `retOpt_eq_ret` (`Retention/Spec.lean`): Added; equates partial-activation retention `retOpt (firstAct A) U L` with total-map retention `ret (actMap A) (activeCohort U A) L`.
- `ret_partition_firstAct` (`Retention/Spec.lean`): Added; states and proves cohort-merge additivity over `activeCohort U A` with the induced `actMap A` from `firstAct A`.
- `retOpt_firstAct_dedup_invariant` (`Retention/Spec.lean`): Added; duplicating or reordering activation rows in `A` does not change `retOpt (firstAct A) U L`.
- `not_mem_retOpt_of_null_act` (`Retention/Spec.lean`): Added; a user with `firstAct A u = none` is never in `retOpt (firstAct A) U L`.
- `countsB_iff` (`Retention/Spec.lean`): Written as required in A3; `countsB a0 t = true ↔ counts a0 t`.
- `mem_foldl_hits` (`Retention/Exec.lean`): Added generalized `List.foldl` accumulator invariant for `retExec`.
- `retExec_eq_ret` (`Retention/Exec.lean`): Written as sketched in A3; `FSet.ofList (retExec a C L) = ret a (FSet.ofList C) L`.
- `retExec_nodup` (`Retention/Exec.lean`): Added; `(retExec a C L).Nodup`.
- `isValidTick_iff`, `valid_tick_fitsI64` (`Retention/Parse.lean`): Tick range and i64 UTC model for valid timestamps.
- `parseTick_none_of_underscore`, `underscore_activation_tick_rejected` (`Retention/Parse.lean`): Underscore digit separators are invalid ticks.
- `shouldHoldQuarantine_iff`, `coverage_incomplete_of_hwm_lt` (`Retention/Hold.lean`): Quarantine and completeness hold rules.
- `localMicrosToUtc_roundtrip`, `scaleMillisecondsToMicros_eq`, `scaleSecondsToMicros_eq`, `reject_sub_micro_precision` (`Retention/Timestamp.lean`): UTC offset conversion, coarser-unit scaling, sub-µs rejection.
- `parseHighWaterMark_multiline_no_quarantine`, `parseTick_some_z_iso` (`Retention/Parse.lean`, MPE-C2): two non-blank lines give `(none, 0)`; the ISO constant parses to `1767225600000000`. Both rest on `StringBridge.splitOn_singleton` (`Retention/StringBridge.lean`).
- `invalid_activation_tick_quarantine`, `invalid_event_tick_quarantine`, `activationStep_bad_tick`, `eventStep_bad_tick`, `activationStep_field_count`, `eventStep_field_count`, `parseActivations_append_bad_tick`, `parseEvents_append_bad_tick` and the `*_of_split` corollaries (`Retention/Hold.lean`): Invalid ticks and rows whose field count is not 2 are quarantined without null coercion. The bbd9df0 `parse*_bad_tick_absent` / `*_quarantine_inc` / `*_foldl_append_bad` statements are REFUTED as written (not OPEN / MPE-1b) and are quoted in `REPORT.md` with their counterexample and the corollary that supersedes each one. The two `csvDataLines_*_append` statements do not typecheck as written (they bind `dataLines : String`); their intended `List String` reading is refuted, and they have no corollary: the `hlines` hypothesis of the append lemmas takes their place.

## Analysis: `ret_partition` with Non-Total Activation

`ret_partition` as written in A2 assumes a total function `a : UserId → Tick` that maps every user in `C` to a single timestamp. Two failure modes arise if raw activation logs are used directly without normalization:

1. **Multiple activation rows per user (counterexample to naive row-level partitioning).** Suppose activation log `A = [(1, some 100), (1, some 500)]`, cut `τ = 200`, and event log `L = [(1, some 600)]`. If one partitions *activation rows* by `< τ` vs `≥ τ` instead of first collapsing per user via `firstAct`, user `1` appears in both `C1` (with `a = 100`) and `C2` (with `a = 500`). Both slices retain user `1` (since `600 ∈ (100, 100 + W]` and `600 ∈ (500, 500 + W]`), so `Disjoint (ret C1) (ret C2)` fails (`1 ∈ ret C1 ∩ ret C2`) and `|R(C)| = 1 ≠ 2 = |R(C1)| + |R(C2)|`. Collapsing `A` via `firstAct A u` (minimum non-null activation, A1 item 9) assigns user `1` a unique timestamp `100`, placing them strictly in `C1` and restoring disjointness and additivity (`ret_partition_firstAct`).
2. **Users with no non-null activation (partial activation).** Suppose user `2 ∈ U` has only `(2, none)` (or no row) in `A`, and `L = [(2, some 1000)]`. If a total wrapper assigns a default sentinel `a 2 = 0` without excluding `2` from `C`, then for `τ = 100`, user `2` is placed in `C1` and falsely retained (`0 < 1000 ≤ W`). Filtering `U` to `activeCohort U A = {u ∈ U | (firstAct A u).isSome}` before applying `actMap A u = (firstAct A u).getD 0` guarantees `retOpt (firstAct A) U L = ret (actMap A) (activeCohort U A) L` (`retOpt_eq_ret`), excludes null-activation users (`not_mem_retOpt_of_null_act`), and makes `ret_partition_firstAct` hold unconditionally.
3. **Key-space mismatch (out of scope of the theorem).** As noted in A2, if activation user IDs and event user IDs come from incompatible key spaces, neither `ret_dedup_invariant` nor `ret_partition_firstAct` detects the join defect.

## Analysis: Null and Invalid Rows

- **Null return rows (`(u, none)` in `events.csv`):** In the specification `ret`, membership requires `∃ t, (u, some t) ∈ L ∧ counts (a u) t`, so `(u, none)` can never witness membership (`ret_cons_null`). In `retExec`, the `none` branch leaves the `foldl` accumulator unchanged. In `Main.lean`, empty `return_us` fields are counted in `null_return_rows` and passed as `(u, none)` to `retExec` (A1 item 5).
- **Null activation rows (`(u, none)` in `activations.csv`):** In `firstAct`, `minOpt none y = y` and `minOpt x none = x`, so null activation rows do not override non-null activations. Users in `users.csv` with `firstAct A u = none` are excluded from `cohort` (`activeCohort`), counted in `null_activation_users`, and never retained (`not_mem_retOpt_of_null_act`, A1 item 6).
- **Invalid / out-of-range timestamps:** Unparseable strings (e.g., sub-µs ISO string `2026-01-08T00:00:00.0000001Z`), underscore-separated decimals (`1_767_225_600_000_001`, rejected by `parseTick?`), malformed CSV lines, or integer timestamps outside `[0, 4102444800000000)` µs are never coerced to `none`; ingest increments `quarantined_rows` and `releaseStatus` forces `HOLD` when quarantine is non-empty (A1 item 7). Range and hold predicates live in `Retention/Parse.lean` and `Retention/Hold.lean`; `Main.lean` calls them.
- **Snapshot completeness:** For each user in the active cohort, frozen snapshot high-water mark must satisfy `hwm ≥ a_u + W` (inclusive). Otherwise `releaseStatus` reports `HOLD (incomplete coverage)` (A1 item 8). Input file `high_water_mark_us.txt` per fixture directory; a **missing** file is a coverage hold only (no quarantine). A **multiline** HWM file is a coverage hold (first line not taken silently). A single-line invalid tick still quarantines.
- **Signed 64-bit UTC ticks:** Valid ticks satisfy `isValidTick` and `valid_tick_fitsI64` (`fitsI64`); ingest assumes µs since Unix epoch UTC with no silent sub-µs rounding (invalid strings quarantine) (A1 item 1, executable subset).
