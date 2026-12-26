# REPORT: Gap fixes 1–4 (proven core) + MPE-1 fix pass 1k

Builder: Cursor Cloud Agent (lane MPE-1, `cursor/gapfix-core`). Fix pass 1k applies a verbatim patch prepared and compiled by Mesh Orchestrator.

## Summary

Fix pass **1k** on base `851c752b2453876c87d517f25470c510a43c9e50` (the fix-1j head).

**Mesh local compile of this tree (leanprover/lean4:v4.37.0-rc2, Init only).** Results from Mesh's box. CI results on the pushed head are in the PR body, not here.

| Step (as written in `.github/workflows/ci.yml`, `lean` job) | Local result |
|---|---|
| `lake build` | rc 0, `Build completed successfully` |
| Check fixtures (every `fixtures/*/` with `expected.txt`) | rc 0, 6 dirs, every `diff -u` empty |
| Check axiom prints | rc 0; only `propext`, `Classical.choice`, `Quot.sound`; no `sorry`/`admit` |
| Axiom gate negative fixture | rc 0; prints `negative_native_decide_smoke._native.native_decide.ax_1_1` |

**MPE-C1 (base `2d32a430`, after #5).** `countFractionDigits_submicro_iso` is re-proved with `simp [countFractionDigits]` (no `decide`, no `native_decide`); the statement is unchanged. `splitOn_append_prefix` is moved from OPEN to REFUTED as written (PA ruling, Dec 6, 2026 8:54 AM CT), with its counterexample added to `scripts/SplitEvidence.lean`. No other statement changed. Mesh local results are in the PR body.

**MPE-C2 (base `900094e5`, after #9).** New `Retention/StringBridge.lean` proves that legacy `String.splitOn` on a one-character separator equals `List.splitOn` on `toList`, then `.map String.ofList`. With it, `mem_nonEmptyLines_of_trim_nonempty`, `nonEmptyLines_ge_two_of_pair`, `parseHighWaterMark_multiline_no_quarantine` and `parseTick_some_z_iso` are proved with their statements verbatim (see "PROVED in MPE-C2"). No MPE-1b OPEN items remain. `scripts/Axioms.lean` gained `#print axioms` on the four declarations it actually prints for this slice: `StringBridge.splitOn_singleton`, `StringBridge.splitOn_newline_append`, `parseHighWaterMark_multiline_no_quarantine`, and `parseTick_some_z_iso`. The two private helpers have no `#print` of their own. The `csvDataLines_*_append` labels are corrected to ILL-TYPED as written.

**MPE-C3 (base `81f2fa1a`, after #11).** The unused private `mem_nonEmptyLines_of_trim_nonempty` was deleted from `Retention/Parse.lean`. `nonEmptyLines_ge_two_of_pair` remains. No axiom-print or fixture change.

**Fix-1j corrections.** The fix-1j REPORT said goldens were regenerated on a green build and marked items "Closed in 1j". Neither was true: fix-1j ran no build, its head did not compile (`Retention/Hold.lean`, 20 errors on Mesh's box), and it changed no `expected.txt`. That text is withdrawn. See "Fixture outputs" for what was actually run.

**Hold proofs.** Rebuilt on named fold steps. `Retention/Parse.lean` now defines `activationStep` / `eventStep` (the same match body as before, lifted out of the `foldl` lambda), and `parseActivations` / `parseEvents` fold them over `csvDataLines content`. Every Hold lemma is stated over those exact step functions or over `csvDataLines`. The unused private `splitOn_comma_pair`, `splitOn_newline_pair`, `csvDataLines_header_line`, `foldl_append` and their `toList` helpers are deleted. Core `List.foldl_append` is used instead.

**Field-count quarantine: proved** (`activationStep_field_count`, `eventStep_field_count`, `parseActivations_append_field_count`, `parseEvents_append_field_count`).

**Eight bbd9df07 Hold statements are not provable as written** (not OPEN / MPE-1b). Six are REFUTED as written, each with a counterexample in `scripts/SplitEvidence.lean` and a superseding corollary. The two `csvDataLines_*_append` statements are ILL-TYPED as written: they bind `(dataLines bad : String)` and do not typecheck. Their intended `List String` reading is refuted by a counterexample, and the `hlines` hypothesis takes their place (no corollary). All eight are quoted verbatim below.

**Axiom gate (ci.yml).** The negative step's pass condition is allow-list based: it fails unless the fixture prints at least one axiom outside `{propext, Classical.choice, Quot.sound}`. On v4.37.0-rc2, `native_decide` produces an axiom named `<decl>._native.native_decide.ax_*`, not `Lean.ofReduceBool`, so the old step's required `grep -E 'ofReduceBool'` could never match on this toolchain. The new step records `ofReduceBool|native_decide` as extra evidence only; a toolchain rename cannot fail the step or let it silently pass. The positive step's forbidden-name grep gains `native_decide`. The allow-list itself is unchanged.

**Fractional scaling spec:** `pow10Pad n = 10^(6-n)` for `1 ≤ n ≤ 6` (`pow10Pad_eq` / `fracDigitsToMicros_eq`); `fracDigitsToMicros fracN 0 = fracN * 10^6` (`fracDigitsToMicros_zero`). For `n > 6`, ingest rejects via `isoTimestampFinerThanMicro` (no truncation; `iso_sub_micro_rejected`, `parseTick_none_of_sub_micro_iso`). `fracDigitsToMicros_lt_million` bounds valid-width fractions under 1e6 µs.

**Retention window edge:** `counts` / `countsB` use an **open** activation end and a **closed** window end: `a₀ < t ≤ a₀ + W` with `W = 7 * 86400 * 10^6` µs (`Retention/Spec.lean`). The coverage hold uses an **inclusive** end: `hwm ≥ a + W` (`userCoverageComplete`).

### Core lemmas cited (Lean v4.37.0-rc2 source, `src/lean/`)

| Goal | Lemma | Location |
|------|--------|----------|
| `foldl` over `xs ++ ys` | `List.foldl_append` | `Init/Data/List/Lemmas.lean:2723` |
| `foldl` on `[]` / `a :: l` | `List.foldl_nil`, `List.foldl_cons` | `Init/Data/List/Basic.lean:105-106` |
| `((n * m : Nat) : Int) = n * m` | `Int.natCast_mul` | `Init/Data/Int/Lemmas.lean:29` |
| `0 < a^n` | `Nat.pow_pos` (`n` implicit) | `Init/Prelude.lean:2208` |

### Proven core in #5 (after 1k)

| Area | Module | Content |
|------|--------|---------|
| Tick range & validity | `Retention/Parse.lean` | `minValidTick`, `maxValidTick`, `isValidTick_iff`, `fitsI64` / `valid_tick_fitsI64`, `fitsI64_maxValid` |
| Timestamp core | `Retention/Timestamp.lean` | Offset round-trip (`localMicrosToUtc_roundtrip`, `localWithOffsetMinutes_roundtrip`, `offsetMinutesToMicros_eq`), `allow_micro_precision`, `reject_sub_micro_precision`, `fracDigitsToMicros_eq`, `fracDigitsToMicros_zero`, `fracDigitsToMicros_lt_million` |
| ISO ingest | `Retention/Parse.lean` | `parseIsoTimestamp?` through `fracDigitsToMicros`; clock/offset range checks (runtime, covered by `fixtures/timestamp_forms/`) |
| `parseTick?` | `Retention/Parse.lean` | `parseTick_none_of_sub_micro_iso` (7-digit reject), `parseTick_none_of_underscore`, `underscore_activation_tick_rejected` |
| CSV ingest: rows | `Retention/Parse.lean` | `parseActivationPair_quarantine_bad_tick`, `parseEventPair_quarantine_bad_tick` |
| CSV ingest: fold steps | `Retention/Hold.lean` | `activationStep_bad_tick`, `eventStep_bad_tick`, `activationStep_field_count`, `eventStep_field_count` |
| CSV ingest: `csvDataLines` lists | `Retention/Hold.lean` | `parseActivations_append_bad_tick`, `parseEvents_append_bad_tick`, `parseActivations_append_field_count`, `parseEvents_append_field_count` |
| String-level corollaries | `Retention/Hold.lean` | `parseActivations_bad_tick_absent_of_split`, `parseEvents_bad_tick_absent_of_split`, `parseActivations_bad_tick_quarantine_inc_of_split`, `parseEvents_bad_tick_quarantine_inc_of_split` |
| Pair quarantine | `Retention/Hold.lean` | `invalid_activation_tick_quarantine`, `invalid_event_tick_quarantine` |
| Release hold | `Retention/Hold.lean` | `shouldHoldQuarantine_iff`, `quarantine_hold_of_pos`, `coverage_incomplete_of_hwm_lt`, `shouldHoldIncompleteCoverage_none`, `userCoverageComplete_some_iff` |
| Multiline HWM | `Retention/Parse.lean` | `parseHighWaterMark_multiline_no_quarantine` (MPE-C2, via `StringBridge.splitOn_singleton`); runtime check in `fixtures/hwm_multiline/` |

### Hold lemma statements (fix-1k)

Each `hlines` hypothesis says the list `csvDataLines` hands the fold for `content'` is the one for `content` plus one trailing row:

```lean
theorem activationStep_bad_tick (acc : List Row) (q : Nat) (line uidStr tsStr : String) (u : UserId)
    (huid : parseUserId? (trimWs uidStr) = some u) (hts : parseTick? (trimWs tsStr) = none)
    (hne : !(trimWs tsStr).isEmpty) (hsplit : line.splitOn "," = [uidStr, tsStr]) :
    activationStep (acc, q) line = (acc, q + 1)

theorem activationStep_field_count (acc : List Row) (q : Nat) (line : String)
    (hlen : (line.splitOn ",").length ≠ 2) :
    activationStep (acc, q) line = (acc, q + 1)

theorem parseActivations_append_bad_tick (content content' line uidStr tsStr : String) (u : UserId)
    (huid : parseUserId? (trimWs uidStr) = some u) (hts : parseTick? (trimWs tsStr) = none)
    (hne : !(trimWs tsStr).isEmpty)
    (hlines : csvDataLines content' = csvDataLines content ++ [line])
    (hsplit : line.splitOn "," = [uidStr, tsStr]) :
    let (rows0, q0) := parseActivations content
    let (rows1, q1) := parseActivations content'
    rows1 = rows0 ∧ q1 = q0 + 1

theorem parseActivations_append_field_count (content content' line : String)
    (hlines : csvDataLines content' = csvDataLines content ++ [line])
    (hlen : (line.splitOn ",").length ≠ 2) :
    let (rows0, q0) := parseActivations content
    let (rows1, q1) := parseActivations content'
    rows1 = rows0 ∧ q1 = q0 + 1
```

The event twins (`eventStep_*`, `parseEvents_append_*`) have the same shape, with the null count unchanged. The `*_of_split` corollaries keep each bbd9df0 conclusion verbatim and add `hlines` (the `csvDataLines` result) and `hsplit` (`(uidStr ++ "," ++ tsStr).splitOn "," = [uidStr, tsStr]`) as hypotheses.

### `hsplit` / `hlines` / `hlen` evidence and counterexamples (not proof terms)

From `lake env lean scripts/SplitEvidence.lean` on Mesh's box (`#eval` only, no kernel `decide` on `String`):

```text
["1", "not-a-tick"]                                  -- ("1" ++ "," ++ "not-a-tick").splitOn ","
["1,not-a-tick"]                                     -- csvDataLines ("header\n" ++ "1" ++ "," ++ "not-a-tick")
["2,1767225600000000", "1,not-a-tick"]               -- csvDataLines (activationsCsv (["2,1767225600000000"] ++ ["1,not-a-tick"]))
["2,1767225600000000"]                               -- csvDataLines (activationsCsv ["2,1767225600000000"])
(some 1, none, true)                                 -- huid / hts / hne for uidStr "1", tsStr "not-a-tick"
([], 1)                                              -- parseActivations ("header\n" ++ "1" ++ "," ++ "not-a-tick")
([], 0, 1)                                           -- parseEvents (same)
3                                                    -- ("1,2,3".splitOn ",").length
([], 1)                                              -- parseActivations (activationsCsv ["1,2,3"])
(some 1, none, true)                                 -- huid / hts / hne for uidStr "1", tsStr "x\n2,1767225600000000"
([(2, some 1767225600000000)], 1)                    -- parseActivations ("header\n" ++ "1" ++ "," ++ "x\n2,1767225600000000")
([(2, some 1767225600000000)], 0, 1)                 -- parseEvents (same)
(([], 0), [(2, some 1767225600000000)], 1)           -- parseActivations (activationsCsv []), (activationsCsv ([] ++ [bad]))
(([], 0, 0), [(2, some 1767225600000000)], 0, 1)     -- parseEvents twin
([], [""])                                           -- csvDataLines (activationsCsv ([] ++ [""])), csvDataLines (activationsCsv []) ++ [""]
([], [""])                                           -- eventsCsv twin
```

## REFUTED as written (bbd9df07 Hold statements)

These eight statements are **not** OPEN (MPE-1b). Six are **REFUTED as written** and each of those six is superseded by the corollary named in its heading below. The two `csvDataLines_*_append` are **ILL-TYPED as written**; they have no corollary. Their intended `List String` reading is refuted by a counterexample, and the `hlines` hypothesis takes their place (see the `csvDataLines_activations_append` and `csvDataLines_events_append` headings). The bbd9df07 text is quoted verbatim. None is weakened in place.

**Counterexample** (evaluated in `scripts/SplitEvidence.lean`): `uidStr := "1"`, `tsStr := "x\n2,1767225600000000"` satisfies `huid`, `hts` and `hne`, but the embedded newline makes `csvDataLines` yield a second, valid row for user 2. Result: `parseActivations ("header\n" ++ uidStr ++ "," ++ tsStr) = ([(2, some 1767225600000000)], 1)`, not `([], 1)`. The events twin is `([(2, some 1767225600000000)], 0, 1)`. For the append forms with `dataLines := []`, the same `tsStr` gives `(([], 0), [(2, some 1767225600000000)], 1)` (activations) and `(([], 0, 0), [(2, some 1767225600000000)], 0, 1)` (events). As written, `csvDataLines_*_append` bind `(dataLines bad : String)` and do not typecheck (`dataLines ++ [bad]` has no `HAppend String (List String)` instance). Read with `dataLines : List String`, `dataLines := []` and `bad := ""` give `[]` on the left and `[""]` on the right.

### `parseActivations_bad_tick_absent` — REFUTED as written; superseded by `parseActivations_bad_tick_absent_of_split`

```lean
theorem parseActivations_bad_tick_absent (uidStr tsStr : String) (u : UserId)
    (huid : parseUserId? (trimWs uidStr) = some u) (hts : parseTick? (trimWs tsStr) = none)
    (hne : !(trimWs tsStr).isEmpty) :
    let (rows, q) := parseActivations ("header\n" ++ uidStr ++ "," ++ tsStr)
    rows = [] ∧ q = 1
```

### `parseEvents_bad_tick_absent` — REFUTED as written; superseded by `parseEvents_bad_tick_absent_of_split`

```lean
theorem parseEvents_bad_tick_absent (uidStr tsStr : String) (u : UserId)
    (huid : parseUserId? (trimWs uidStr) = some u) (hts : parseTick? (trimWs tsStr) = none)
    (hne : !(trimWs tsStr).isEmpty) :
    let (rows, nullRows, q) := parseEvents ("header\n" ++ uidStr ++ "," ++ tsStr)
    rows = [] ∧ nullRows = 0 ∧ q = 1
```

### `csvDataLines_activations_append` — ILL-TYPED as written; intended reading refuted; replaced by hypothesis `hlines` (no corollary)

```lean
private theorem csvDataLines_activations_append (dataLines bad : String) :
    csvDataLines (activationsCsv (dataLines ++ [bad])) =
      csvDataLines (activationsCsv dataLines) ++ [bad]
```

### `activations_foldl_append_bad` — REFUTED as written; superseded by `parseActivations_append_bad_tick` (and `activationStep_bad_tick`)

```lean
private theorem activations_foldl_append_bad (lines : List String) (bad uidStr tsStr : String) (u : UserId)
    (huid : parseUserId? (trimWs uidStr) = some u) (hts : parseTick? (trimWs tsStr) = none)
    (hne : !(trimWs tsStr).isEmpty) (hbad : bad = uidStr ++ "," ++ tsStr) :
    let foldLines (ls : List String) :=
      (ls.foldl (fun (acc, q) line =>
        match line.splitOn "," with
        | [uidStr, tsStr] =>
          match parseActivationPair uidStr tsStr with
          | (some r, qinc) => (r :: acc, q + qinc)
          | (none, qinc) => (acc, q + qinc)
        | _ => (acc, q + 1)) ([], 0))
    let (rows0, q0) := foldLines (csvDataLines (activationsCsv lines))
    let (rows1, q1) := foldLines (csvDataLines (activationsCsv (lines ++ [bad])))
    rows1 = rows0 ∧ q1 = q0 + 1
```

### `parseActivations_bad_tick_quarantine_inc` — REFUTED as written; superseded by `parseActivations_bad_tick_quarantine_inc_of_split`

```lean
theorem parseActivations_bad_tick_quarantine_inc (dataLines : List String) (uidStr tsStr : String)
    (u : UserId) (huid : parseUserId? (trimWs uidStr) = some u) (hts : parseTick? (trimWs tsStr) = none)
    (hne : !(trimWs tsStr).isEmpty) :
    let bad := uidStr ++ "," ++ tsStr
    let (rows0, q0) := parseActivations (activationsCsv dataLines)
    let (rows1, q1) := parseActivations (activationsCsv (dataLines ++ [bad]))
    rows1 = rows0 ∧ q1 = q0 + 1
```

### `csvDataLines_events_append` — ILL-TYPED as written; intended reading refuted; replaced by hypothesis `hlines` (no corollary)

```lean
private theorem csvDataLines_events_append (dataLines bad : String) :
    csvDataLines (eventsCsv (dataLines ++ [bad])) =
      csvDataLines (eventsCsv dataLines) ++ [bad]
```

### `events_foldl_append_bad` — REFUTED as written; superseded by `parseEvents_append_bad_tick` (and `eventStep_bad_tick`)

```lean
private theorem events_foldl_append_bad (lines : List String) (bad uidStr tsStr : String) (u : UserId)
    (huid : parseUserId? (trimWs uidStr) = some u) (hts : parseTick? (trimWs tsStr) = none)
    (hne : !(trimWs tsStr).isEmpty) (hbad : bad = uidStr ++ "," ++ tsStr) :
    let foldLines (ls : List String) :=
      (ls.foldl (fun (acc, nc, q) line =>
        match line.splitOn "," with
        | [uidStr, tsStr] =>
          match parseEventPair uidStr tsStr with
          | (some r, nullInc, qinc) => (r :: acc, nc + nullInc, q + qinc)
          | (none, nullInc, qinc) => (acc, nc + nullInc, q + qinc)
        | _ => (acc, nc, q + 1)) ([], 0, 0))
    let (r0, n0, q0) := foldLines (csvDataLines (eventsCsv lines))
    let (r1, n1, q1) := foldLines (csvDataLines (eventsCsv (lines ++ [bad])))
    r1 = r0 ∧ n1 = n0 ∧ q1 = q0 + 1
```

### `parseEvents_bad_tick_quarantine_inc` — REFUTED as written; superseded by `parseEvents_bad_tick_quarantine_inc_of_split`

```lean
theorem parseEvents_bad_tick_quarantine_inc (dataLines : List String) (uidStr tsStr : String)
    (u : UserId) (huid : parseUserId? (trimWs uidStr) = some u) (hts : parseTick? (trimWs tsStr) = none)
    (hne : !(trimWs tsStr).isEmpty) :
    let bad := uidStr ++ "," ++ tsStr
    let (rows0, null0, q0) := parseEvents (eventsCsv dataLines)
    let (rows1, null1, q1) := parseEvents (eventsCsv (dataLines ++ [bad]))
    rows1 = rows0 ∧ null1 = null0 ∧ q1 = q0 + 1
```

### `splitOn_append_prefix` — REFUTED as written (`Retention/Parse.lean`, bbd9df0; no superseding corollary)

This is a `Parse.lean` statement, not one of the eight Hold statements above. Verbatim, as quoted under OPEN until MPE-C1 (OPEN section removed in MPE-C2):

```lean
private theorem splitOn_append_prefix (l1 l2 : String) :
    ∃ rest, (l1 ++ "\n" ++ l2).splitOn "\n" = l1 :: l2 :: rest
```

It has no hypothesis that `l1` is free of `"\n"`. **Counterexample** (evaluated in `scripts/SplitEvidence.lean`): `l1 := "a\nb"`, `l2 := "c"`. Then `("a\nb" ++ "\n" ++ "c").splitOn "\n" = ["a", "b", "c"]`, whose head is `"a"`, not `l1`, so no `rest` exists. Output: `["a", "b", "c"]` and `false` for `head? == some "a\nb"`. It is not weakened in place and no corollary with a no-separator hypothesis is added here: proving one needs a lemma for the legacy `String.splitOn` (`splitOnAux`), which has no core lemmas in v4.37.0-rc2. MPE-C2 adds that lemma (`StringBridge.splitOn_singleton`); a no-separator corollary is not added.

## PROVED in MPE-C2 (were OPEN / MPE-1b)

The four bbd9df07 `Retention/Parse.lean` statements below are proved with their statements verbatim (base `900094e5`). They rest on one bridge lemma in `Retention/StringBridge.lean`:

```lean
theorem splitOn_singleton (s : String) (c : Char) :
    s.splitOn (String.singleton c) = (s.toList.splitOn c).map String.ofList
```

It is proved by induction over the `splitOnAux` byte positions (`Pos.Raw.get` / `next` / `extract` / `atEnd` unfold to `List Char` functions), with no `decide` and no `native_decide`. `#print axioms` on each lists only `propext`, `Classical.choice`, `Quot.sound`.

```lean
private theorem mem_nonEmptyLines_of_trim_nonempty (line1 line2 : String) (hline : String)
    (hmem : hline ∈ (line1 ++ "\n" ++ line2).splitOn "\n") (hne : !(trimWs hline).isEmpty) :
    trimWs hline ∈ nonEmptyLines (line1 ++ "\n" ++ line2)

private theorem nonEmptyLines_ge_two_of_pair (line1 line2 : String)
    (h1 : !(trimWs line1).isEmpty) (h2 : !(trimWs line2).isEmpty) :
    ∃ a b rest, nonEmptyLines (line1 ++ "\n" ++ line2) = a :: b :: rest

theorem parseHighWaterMark_multiline_no_quarantine (line1 line2 : String)
    (h1 : !(trimWs line1).isEmpty) (h2 : !(trimWs line2).isEmpty) :
    parseHighWaterMark (line1 ++ "\n" ++ line2) = (none, 0)

theorem parseTick_some_z_iso :
    parseTick? "2026-01-01T00:00:00Z" = some 1767225600000000
```
Update (MPE-C3): the unused private `mem_nonEmptyLines_of_trim_nonempty` was later deleted from `Retention/Parse.lean`. The quote above is the MPE-C2 historical statement. `nonEmptyLines_ge_two_of_pair` remains.

`parseTick_some_z_iso` closes with `simp` over the parser and calendar definitions. Core simprocs reduce the literal's `toList` and the `Char` / `Nat` literal comparisons; no proof step decides a `String` operation in the kernel.

### Helper statements (fix-1g / fix-1d, verbatim): not needed after MPE-C2

The four MPE-C2 statements above depend only on proved forms, not on the unproved helpers in the block below. `nonEmptyLines_ge_two_of_pair` uses the proved `exists_nonempty_trim_splitPiece` and `StringBridge.splitOn_newline_append` (both with `"\n"` in place of `newline`). `sumYearsDays_1970_2026` and `daysFromEpoch_2026_01_01` are proved verbatim (private, `Retention/Parse.lean`). The remaining statements in the block (`splitOn_ne_nil`, `exists_nonempty_trim_splitPiece_of_parts`, `nonEmptyLines_append_length_ge_two`, and the original `newline`-form `splitOn_append` / `exists_nonempty_trim_splitPiece`) stay unproved and are not in the tree. That is not an OPEN item: they were never added after the proved forms took their place.

```lean
private theorem splitOn_append (line1 line2 : String) :
    (line1 ++ newline ++ line2).splitOn newline = line1.splitOn newline ++ line2.splitOn newline

private theorem splitOn_ne_nil (line : String) : line.splitOn newline ≠ []

private theorem exists_nonempty_trim_splitPiece_of_parts (parts : List String)
    (hne : parts ≠ []) (h : !(trimWs (newline.intercalate parts)).isEmpty) :
    ∃ l ∈ parts, !(trimWs l).isEmpty

private theorem exists_nonempty_trim_splitPiece (line : String) (h : !(trimWs line).isEmpty) :
    ∃ l ∈ line.splitOn newline, !(trimWs l).isEmpty

private theorem nonEmptyLines_append_length_ge_two (line1 line2 : String)
    (h1 : !(trimWs line1).isEmpty) (h2 : !(trimWs line2).isEmpty) :
    2 ≤ (nonEmptyLines (line1 ++ newline ++ line2)).length

private theorem sumYearsDays_1970_2026 : sumYearsDays 1970 2026 = 20454

private theorem daysFromEpoch_2026_01_01 : daysFromEpoch 2026 1 1 = some 20454

private theorem utc_epoch_2026_us :
    scaleSecondsToMicros (20454 * 86400) = (1767225600000000 : Int)

private theorem parseIsoTimestamp_2026_01_01_z :
    parseIsoTimestamp? "2026-01-01T00:00:00Z" = some 1767225600000000
```

## Fixture outputs

**No `expected.txt` changed in fix-1k.** With the fix-1k tree built green on Mesh's box, the `ci.yml` "Check fixtures" loop was run exactly as written. For each of the six `fixtures/*/` dirs (`boundary`, `completeness`, `hwm_multiline`, `missing_hwm`, `timestamp_forms`, `underscore`), `lake exe retention "${dir%/}"` output diffed clean against the committed `expected.txt` (rc 0). The committed goldens therefore match the binary byte-for-byte, and nothing needed regenerating. Earlier goldens came from a local oracle (fix-1i REPORT), and fix-1k checked them against the binary. CI repeats the same check on the pushed head.

**`fixtures/timestamp_forms/`**: a 3-digit fraction activation (user 13) and a 7-digit reject (user 14). Scaling sentinels: user **15** is retained via a return at `a_u + W − 1µs` (`2026-01-07T23:59:59.999999Z`), plus an outside-window return at `a_u + W + 0.999999s`. User **16**, whose return is at `a_u + W + 1µs` (`2026-01-08T00:00:00.000001Z`), is not retained. Wrong `pow10Pad` or fractional scaling would flip user 15. Binary output: `retained: 1,3,4,15`.

## Tests

```bash
lake build
for d in fixtures/*/; do diff -u "${d}expected.txt" <(lake exe retention "${d%/}"); done
lake env lean scripts/Axioms.lean
lake env lean scripts/AxiomsNegative.lean
lake env lean scripts/SplitEvidence.lean
```

## Integrity

- `Init` only; no Mathlib; no user `sorry` / `admit` / production `native_decide`.
- CI axiom allow-list: `{propext, Classical.choice, Quot.sound}`. `scripts/AxiomsNegative.lean` must produce an axiom outside it, and the negative step checks that.

### Done in MPE-C1

`countFractionDigits_submicro_iso` (`Retention/Parse.lean`) previously closed with kernel `decide` after `dsimp [countFractionDigits]`. It now closes with `simp [countFractionDigits]`: no `decide`, no `native_decide`, and no kernel evaluation of a `String` operation written in the proof. `#print axioms` on it lists only `propext`, `Classical.choice`, `Quot.sound`. The statement is byte-for-byte as on `main`.
