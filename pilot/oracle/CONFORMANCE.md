> **Status.** `.github/workflows/pilot-replay.yml` now runs the pilot replay and the conformance checks in CI. See [`../../README.md`](../../README.md) for the current Run `10`–`17` results.

# C1 oracle conformance log

Oracle: `pilot/oracle/c1.py`, first written from contract C1 (protocol :40-51) and
the repo fixtures only, with no formal-project source read. `pilot/tests/test_oracle_no_lean_import.py`
checks the import rule by AST.

Fix round 1 (PA review via Mesh): the row counting, the high-water-mark file rule and
the expected values of the new `dup_rows` case were derived by hand from the formal
parser source (`Retention/Parse.lean`, `Main.lean`, `Hold.lean`), read for this round
only at Mesh's direction (approved 10:06 PM CT, Dec 7, 2026). Nothing was executed. Every
value derived that way is INFERRED until Mesh's box-verify confirms it against
`lake exe retention`. The oracle code itself still imports nothing from the formal project.

Status labels: OBSERVED / INFERRED / UNKNOWN.

## Open fixture disagreements

The conformance test (`test_oracle_conformance.py`) asserts that the fixtures
listed here are exactly the fixtures where the oracle output differs from
`expected.txt`. Each entry is a line of the form `- fixture: <name>`.

None. INFERRED by hand trace of all 6 `fixtures/*/` and the 5 hand-made cases
under `pilot/tests/data/oracle/` against the rules below (UNTESTED in CI until a Python
workflow lands; Mesh box-verify runs the tests). The 6 repo fixtures give byte-identical
`format_lines` output before and after fix round 1.

## Known open items (not oracle-vs-fixture mismatches)

1. E1, protocol text vs fixture. The protocol E1 row (protocol :71) says
   `quarantined_rows` is 1 for the boundary fixture. `fixtures/boundary/expected.txt`
   says 3 and `null_activation_users` 2. With row counting (item 6) the 3 is explained:
   two activation rows (users 9 and 10) and one event row (user 8) are invalid, and each
   row counts once. INFERRED from the formal parser, which adds every file's quarantined
   rows (`quarantinedRows := qUsers + qActs + qEvents + qHwm` in `Main.lean`). The
   protocol text value 1 is stale; the text is not edited here (v3.0 freeze item).
   The oracle follows the fixture.
2. INFERRED: accepted timestamp string forms. C1.3 names the range, the
   microsecond limit and the `_` rule but not the grammar. See the
   `timestamps.py` docstring. Seconds field 60 (leap second) is treated as
   invalid. Leading zeros in an integer are accepted. A leading `-` or `+`
   in an integer is invalid.
3. UNKNOWN: the release string for an empty cohort with no hold. C1.8 says no
   rate is released but names no string. The oracle prints `OK` (the interface
   fact given for the no-hold case); `rate` is `None`.
4. F2, high-water-mark file. CLOSED in fix round 1 (INFERRED from the formal parser,
   `parseHighWaterMark`). The file is split on newlines, each line stripped of spaces,
   tabs and line ends, and empty lines dropped. No file, or two or more lines: no mark,
   0 quarantined rows (coverage hold). No line at all, or one line that is not a valid
   timestamp (including out of range, an underscore, or more than 6 fraction digits):
   no mark and 1 quarantined row (so both holds). One valid line: the mark. The line may be
   a decimal integer or an ISO form (same grammar as every other timestamp).
   Fixtures unchanged: `hwm_multiline` is the two-line case (0 rows), `missing_hwm` has no file.
5. INFERRED: an empty cohort has no coverage hold when the mark is readable
   (vacuous truth of C1.7), from `underscore`.
6. INFERRED, counting units (changed in fix round 1). `quarantined_rows` counts rows: every
   activation row and every event row whose timestamp is invalid or out of range counts once
   per occurrence, whether or not the user is in the cohort (from `timestamp_forms`, where users
   7 and 8 are outside the cohort), plus the high-water-mark file's 1 (item 4).
   `null_return_rows` counts every event row with an empty return field, once per row. Repeated
   rows are not collapsed for these two counts; they are collapsed for membership, cohort and
   retained (C1.2: set semantics). Before fix round 1 both were counted per distinct
   (file, user, text) and per user; PA's Lean cross-check showed 46 vs 84 and 10 vs 17 on two
   generated bundles. The new `dup_rows` case separates the two rules: 4 null rows over 2 users
   and 4 quarantined rows over 2 users. Expected values were derived by hand from
   `parseActivations`, `parseEvents` and `parseUsers`; INFERRED until box-verify.
7. INFERRED: `null_activation_users` counts users in `users.csv` with no valid
   non-null activation, which includes users whose only activation is
   quarantined (from `boundary`, `timestamp_forms`, `underscore`) and users with
   no activation row at all (`timestamp_forms` users 7 and 8). Activation rows
   for ids absent from `users.csv` never join the cohort.
8. OPEN, malformed input. The oracle raises `CaseFormatError` for a wrong header, a wrong field
   count or a non-decimal user_id. The formal parser instead drops the header line without checking
   it, quarantines (1 row) any row with a field count other than 2 or a bad user_id, and quarantines
   an invalid `users.csv` line. Not changed in this round (outside the PA findings); generated
   bundles are well-formed.
9. OPEN, further differences found while reading the formal parser (not changed): (a) the formal
   parser strips spaces from the user_id and timestamp fields before parsing, so ` 5` is valid there;
   the oracle quarantines it (brief section 4.2: no spaces). (b) The formal integer parser maps
   `-0` to 0, which is valid there; the oracle quarantines any leading `-`.
10. UNKNOWN: a bundle without `approval.json`. `publication.py` treats that as
    `approval ≠ current candidate`, and raises `BundleError` for a missing
    `result.json`, `release_history.json` or `candidate.sha256`, or when
    `candidate.sha256` differs from the last `submit` event.
11. Not checked by `publication.py` (not in its listed reasons): the receipt's
    `snapshot_id`, `outcome` and `executed_at_us`, and the coverage manifest.
