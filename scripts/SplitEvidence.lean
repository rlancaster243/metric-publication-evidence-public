import Retention.Hold

/-!
Runtime evidence for the `hsplit` / `hlines` hypotheses in `Retention/Hold.lean`, and the
counterexamples that refute the bbd9df0 statements quoted in `REPORT.md` as REFUTED as written (not OPEN / MPE-1b).
`#eval` only (no theorems, no kernel `decide` on `String`). Not imported by the proof tree.
Run: `lake env lean scripts/SplitEvidence.lean`. Outputs are quoted in `REPORT.md`.
-/

open Retention

-- Satisfiability of `hsplit`, `hlines` and the bad-tick hypotheses (`uidStr := "1"`, `tsStr := "not-a-tick"`).
#eval ("1" ++ "," ++ "not-a-tick").splitOn ","
#eval csvDataLines ("header\n" ++ "1" ++ "," ++ "not-a-tick")
#eval csvDataLines (activationsCsv (["2,1767225600000000"] ++ ["1,not-a-tick"]))
#eval csvDataLines (activationsCsv ["2,1767225600000000"])
#eval (parseUserId? (trimWs "1"), parseTick? (trimWs "not-a-tick"), !(trimWs "not-a-tick").isEmpty)
#eval parseActivations ("header\n" ++ "1" ++ "," ++ "not-a-tick")
#eval parseEvents ("header\n" ++ "1" ++ "," ++ "not-a-tick")

-- Satisfiability of `hlen` (field-count quarantine).
#eval ("1,2,3".splitOn ",").length
#eval parseActivations (activationsCsv ["1,2,3"])

-- Counterexample to the bbd9df0 `*_bad_tick_absent` / `*_bad_tick_quarantine_inc` /
-- `*_foldl_append_bad` statements: `uidStr := "1"`, `tsStr := "x\n2,1767225600000000"`
-- satisfies `huid`, `hts`, `hne`, but the embedded newline adds a valid row for user 2.
#eval (parseUserId? (trimWs "1"), parseTick? (trimWs "x\n2,1767225600000000"),
  !(trimWs "x\n2,1767225600000000").isEmpty)
#eval parseActivations ("header\n" ++ "1" ++ "," ++ "x\n2,1767225600000000")
#eval parseEvents ("header\n" ++ "1" ++ "," ++ "x\n2,1767225600000000")
#eval (parseActivations (activationsCsv []),
  parseActivations (activationsCsv ([] ++ ["1" ++ "," ++ "x\n2,1767225600000000"])))
#eval (parseEvents (eventsCsv []),
  parseEvents (eventsCsv ([] ++ ["1" ++ "," ++ "x\n2,1767225600000000"])))

-- Counterexample to the bbd9df0 `csvDataLines_*_append` statements: `dataLines := []`, `bad := ""`
-- (left side `[]`, right side `[""]`).
#eval (csvDataLines (activationsCsv ([] ++ [""])), csvDataLines (activationsCsv []) ++ [""])
#eval (csvDataLines (eventsCsv ([] ++ [""])), csvDataLines (eventsCsv []) ++ [""])

-- Counterexample to the bbd9df0 `splitOn_append_prefix` statement (no hypothesis on `l1`):
-- `l1 := "a\nb"`, `l2 := "c"`. The split is `["a", "b", "c"]`, whose head is `"a"`, not `l1`.
#eval (("a\nb" ++ "\n" ++ "c").splitOn "\n")
#eval ((("a\nb" ++ "\n" ++ "c").splitOn "\n").head? == some "a\nb")
