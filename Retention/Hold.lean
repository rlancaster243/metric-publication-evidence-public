import Retention.Parse

/-!
Quarantine / hold rules and follow-up snapshot completeness (A1 items 7–8).
-/

namespace Retention

private theorem all_true_of_mem {α} {l : List α} {p : α → Bool} {x : α}
    (h : l.all p = true) (hx : x ∈ l) : p x = true := by
  induction l with
  | nil => cases hx
  | cons a l ih =>
    simp only [List.all, Bool.and_eq_true] at h
    rcases List.mem_cons.mp hx with rfl | ht
    · exact h.left
    · exact ih h.right ht

def shouldHoldQuarantine (quarantinedRows : Nat) : Bool :=
  decide (quarantinedRows > 0)

theorem shouldHoldQuarantine_iff (q : Nat) :
    shouldHoldQuarantine q = true ↔ q > 0 := by
  simp [shouldHoldQuarantine, decide_eq_true_iff]

theorem quarantine_hold_of_pos (q : Nat) (h : q > 0) :
    shouldHoldQuarantine q = true := by
  simpa [shouldHoldQuarantine_iff] using h

/-- High-water mark covers the activation window end for user `u` when `u` has a first activation. -/
def userCoverageComplete (hwm : Tick) (A : List Row) (u : UserId) : Bool :=
  match firstAct A u with
  | none => true
  | some a => decide (hwm ≥ a + W)

theorem userCoverageComplete_some_iff (hwm : Tick) (A : List Row) (u : UserId) (a : Tick)
    (h : firstAct A u = some a) :
    userCoverageComplete hwm A u = true ↔ hwm ≥ a + W := by
  simp [userCoverageComplete, h, decide_eq_true_iff]

/-- Every cohort member's window end is at or below the snapshot high-water mark. -/
def cohortCoverageComplete (hwm : Tick) (users : List UserId) (A : List Row) : Bool :=
  users.all fun u =>
    if (firstAct A u).isSome then userCoverageComplete hwm A u else true

def shouldHoldIncompleteCoverage (hwm : Option Tick) (users : List UserId) (A : List Row) : Bool :=
  match hwm with
  | none => true
  | some t => !cohortCoverageComplete t users A

theorem shouldHoldIncompleteCoverage_none (users : List UserId) (A : List Row) :
    shouldHoldIncompleteCoverage none users A = true := by
  simp [shouldHoldIncompleteCoverage]

theorem coverage_incomplete_of_hwm_lt (hwm : Tick) (users : List UserId) (A : List Row)
    (u : UserId) (a : Tick) (hu : u ∈ users) (hact : firstAct A u = some a)
    (hlt : hwm < a + W) :
    shouldHoldIncompleteCoverage (some hwm) users A = true := by
  dsimp [shouldHoldIncompleteCoverage, cohortCoverageComplete]
  by_cases hall : users.all (fun u' =>
      if (firstAct A u').isSome then userCoverageComplete hwm A u' else true) = true
  · exfalso
    have hf := all_true_of_mem hall hu
    simp [hact, userCoverageComplete, decide_eq_true_iff] at hf
    exact absurd hf (Int.not_le.mpr hlt)
  · cases hfalse : users.all (fun u' =>
      if (firstAct A u').isSome then userCoverageComplete hwm A u' else true) with
    | false => rfl
    | true => exact absurd hfalse hall

def releaseStatus (quarantinedRows : Nat) (hwm : Option Tick) (users : List UserId)
    (A : List Row) : String :=
  let qHold := shouldHoldQuarantine quarantinedRows
  let cHold := shouldHoldIncompleteCoverage hwm users A
  if qHold && cHold then "HOLD (quarantine non-empty; incomplete coverage)"
  else if qHold then "HOLD (quarantine non-empty)"
  else if cHold then "HOLD (incomplete coverage)"
  else "OK"

/-- Invalid activation tick: row dropped, not coerced to `(u, none)`, quarantine +1. -/
theorem invalid_activation_tick_quarantine (uidStr tsStr : String) (u : UserId)
    (huid : parseUserId? (trimWs uidStr) = some u) (hts : parseTick? (trimWs tsStr) = none)
    (hne : !(trimWs tsStr).isEmpty) :
    let (row, q) := parseActivationPair uidStr tsStr
    row = none ∧ q = 1 := by
  rw [parseActivationPair_quarantine_bad_tick uidStr tsStr u huid hts hne]
  exact ⟨rfl, rfl⟩

/-- Invalid event tick: row dropped, not coerced to null return, quarantine +1, null count unchanged. -/
theorem invalid_event_tick_quarantine (uidStr tsStr : String) (u : UserId)
    (huid : parseUserId? (trimWs uidStr) = some u) (hts : parseTick? (trimWs tsStr) = none)
    (hne : !(trimWs tsStr).isEmpty) :
    let (row, nullInc, q) := parseEventPair uidStr tsStr
    row = none ∧ nullInc = 0 ∧ q = 1 := by
  rw [parseEventPair_quarantine_bad_tick uidStr tsStr u huid hts hne]
  exact ⟨rfl, rfl, rfl⟩

/-! ### Fold-step lemmas (`activationStep` / `eventStep` are the exact step functions that
`parseActivations` / `parseEvents` fold over `csvDataLines content`). -/

/-- A two-field row with a valid user id and a non-empty bad tick: rows unchanged, quarantine +1. -/
theorem activationStep_bad_tick (acc : List Row) (q : Nat) (line uidStr tsStr : String) (u : UserId)
    (huid : parseUserId? (trimWs uidStr) = some u) (hts : parseTick? (trimWs tsStr) = none)
    (hne : !(trimWs tsStr).isEmpty) (hsplit : line.splitOn "," = [uidStr, tsStr]) :
    activationStep (acc, q) line = (acc, q + 1) := by
  simp only [activationStep, hsplit, parseActivationPair_quarantine_bad_tick uidStr tsStr u huid hts hne]

/-- Field-count quarantine: a row whose comma field count is not 2 is dropped, quarantine +1. -/
theorem activationStep_field_count (acc : List Row) (q : Nat) (line : String)
    (hlen : (line.splitOn ",").length ≠ 2) :
    activationStep (acc, q) line = (acc, q + 1) := by
  unfold activationStep
  match hs : line.splitOn "," with
  | [] => rfl
  | [_] => rfl
  | [_, _] => rw [hs] at hlen; exact absurd rfl hlen
  | _ :: _ :: _ :: _ => rfl

/-- Event twin of `activationStep_bad_tick`: rows and null count unchanged, quarantine +1. -/
theorem eventStep_bad_tick (acc : List Row) (nc q : Nat) (line uidStr tsStr : String) (u : UserId)
    (huid : parseUserId? (trimWs uidStr) = some u) (hts : parseTick? (trimWs tsStr) = none)
    (hne : !(trimWs tsStr).isEmpty) (hsplit : line.splitOn "," = [uidStr, tsStr]) :
    eventStep (acc, nc, q) line = (acc, nc, q + 1) := by
  simp only [eventStep, hsplit, parseEventPair_quarantine_bad_tick uidStr tsStr u huid hts hne,
    Nat.add_zero]

/-- Event twin of `activationStep_field_count`. -/
theorem eventStep_field_count (acc : List Row) (nc q : Nat) (line : String)
    (hlen : (line.splitOn ",").length ≠ 2) :
    eventStep (acc, nc, q) line = (acc, nc, q + 1) := by
  unfold eventStep
  match hs : line.splitOn "," with
  | [] => rfl
  | [_] => rfl
  | [_, _] => rw [hs] at hlen; exact absurd rfl hlen
  | _ :: _ :: _ :: _ => rfl

/-! ### Ingest-level lemmas over `csvDataLines`.

Each takes `hlines : csvDataLines content' = csvDataLines content ++ [line]`, i.e. the list
`csvDataLines` hands the fold for `content'` is the one for `content` plus one trailing row. -/

/-- One extra two-field bad-tick row in the `csvDataLines` list: rows unchanged, quarantine +1. -/
theorem parseActivations_append_bad_tick (content content' line uidStr tsStr : String) (u : UserId)
    (huid : parseUserId? (trimWs uidStr) = some u) (hts : parseTick? (trimWs tsStr) = none)
    (hne : !(trimWs tsStr).isEmpty)
    (hlines : csvDataLines content' = csvDataLines content ++ [line])
    (hsplit : line.splitOn "," = [uidStr, tsStr]) :
    let (rows0, q0) := parseActivations content
    let (rows1, q1) := parseActivations content'
    rows1 = rows0 ∧ q1 = q0 + 1 := by
  simp only [parseActivations, hlines, List.foldl_append, List.foldl_cons, List.foldl_nil]
  obtain ⟨acc, q⟩ := (csvDataLines content).foldl activationStep ([], 0)
  rw [activationStep_bad_tick acc q line uidStr tsStr u huid hts hne hsplit]
  exact ⟨rfl, rfl⟩

/-- One extra row with a comma field count other than 2: rows unchanged, quarantine +1. -/
theorem parseActivations_append_field_count (content content' line : String)
    (hlines : csvDataLines content' = csvDataLines content ++ [line])
    (hlen : (line.splitOn ",").length ≠ 2) :
    let (rows0, q0) := parseActivations content
    let (rows1, q1) := parseActivations content'
    rows1 = rows0 ∧ q1 = q0 + 1 := by
  simp only [parseActivations, hlines, List.foldl_append, List.foldl_cons, List.foldl_nil]
  obtain ⟨acc, q⟩ := (csvDataLines content).foldl activationStep ([], 0)
  rw [activationStep_field_count acc q line hlen]
  exact ⟨rfl, rfl⟩

/-- Event twin of `parseActivations_append_bad_tick`: null count also unchanged. -/
theorem parseEvents_append_bad_tick (content content' line uidStr tsStr : String) (u : UserId)
    (huid : parseUserId? (trimWs uidStr) = some u) (hts : parseTick? (trimWs tsStr) = none)
    (hne : !(trimWs tsStr).isEmpty)
    (hlines : csvDataLines content' = csvDataLines content ++ [line])
    (hsplit : line.splitOn "," = [uidStr, tsStr]) :
    let (rows0, null0, q0) := parseEvents content
    let (rows1, null1, q1) := parseEvents content'
    rows1 = rows0 ∧ null1 = null0 ∧ q1 = q0 + 1 := by
  simp only [parseEvents, hlines, List.foldl_append, List.foldl_cons, List.foldl_nil]
  obtain ⟨acc, nc, q⟩ := (csvDataLines content).foldl eventStep ([], 0, 0)
  rw [eventStep_bad_tick acc nc q line uidStr tsStr u huid hts hne hsplit]
  exact ⟨rfl, rfl, rfl⟩

/-- Event twin of `parseActivations_append_field_count`. -/
theorem parseEvents_append_field_count (content content' line : String)
    (hlines : csvDataLines content' = csvDataLines content ++ [line])
    (hlen : (line.splitOn ",").length ≠ 2) :
    let (rows0, null0, q0) := parseEvents content
    let (rows1, null1, q1) := parseEvents content'
    rows1 = rows0 ∧ null1 = null0 ∧ q1 = q0 + 1 := by
  simp only [parseEvents, hlines, List.foldl_append, List.foldl_cons, List.foldl_nil]
  obtain ⟨acc, nc, q⟩ := (csvDataLines content).foldl eventStep ([], 0, 0)
  rw [eventStep_field_count acc nc q line hlen]
  exact ⟨rfl, rfl, rfl⟩

/-! ### String-level corollaries of the bbd9df0 single-row and append statements.

The bbd9df0 statements `parseActivations_bad_tick_absent`, `parseEvents_bad_tick_absent`,
`parseActivations_bad_tick_quarantine_inc` and `parseEvents_bad_tick_quarantine_inc` are false as
written (a `tsStr` containing `"\n"` smuggles in a second, valid row; see `scripts/SplitEvidence.lean`).
They are quoted in `REPORT.md` as REFUTED as written (not OPEN / MPE-1b), and each is superseded
by a corollary below. The `csvDataLines_*_append` pair is ILL-TYPED as written (`dataLines : String`);
the `hlines` hypothesis takes its place. The corollaries keep each conclusion and add the two split facts as hypotheses:
what `csvDataLines` returns, and how the row splits on `","`. -/

def activationsCsv (dataLines : List String) : String :=
  "user_id,timestamp\n" ++ String.intercalate "\n" dataLines

def eventsCsv (dataLines : List String) : String :=
  "user_id,return_us\n" ++ String.intercalate "\n" dataLines

theorem parseActivations_bad_tick_absent_of_split (uidStr tsStr : String) (u : UserId)
    (huid : parseUserId? (trimWs uidStr) = some u) (hts : parseTick? (trimWs tsStr) = none)
    (hne : !(trimWs tsStr).isEmpty)
    (hlines : csvDataLines ("header\n" ++ uidStr ++ "," ++ tsStr) = [uidStr ++ "," ++ tsStr])
    (hsplit : (uidStr ++ "," ++ tsStr).splitOn "," = [uidStr, tsStr]) :
    let (rows, q) := parseActivations ("header\n" ++ uidStr ++ "," ++ tsStr)
    rows = [] ∧ q = 1 := by
  simp only [parseActivations, hlines, List.foldl_cons, List.foldl_nil]
  rw [activationStep_bad_tick [] 0 _ uidStr tsStr u huid hts hne hsplit]
  exact ⟨rfl, rfl⟩

theorem parseEvents_bad_tick_absent_of_split (uidStr tsStr : String) (u : UserId)
    (huid : parseUserId? (trimWs uidStr) = some u) (hts : parseTick? (trimWs tsStr) = none)
    (hne : !(trimWs tsStr).isEmpty)
    (hlines : csvDataLines ("header\n" ++ uidStr ++ "," ++ tsStr) = [uidStr ++ "," ++ tsStr])
    (hsplit : (uidStr ++ "," ++ tsStr).splitOn "," = [uidStr, tsStr]) :
    let (rows, nullRows, q) := parseEvents ("header\n" ++ uidStr ++ "," ++ tsStr)
    rows = [] ∧ nullRows = 0 ∧ q = 1 := by
  simp only [parseEvents, hlines, List.foldl_cons, List.foldl_nil]
  rw [eventStep_bad_tick [] 0 0 _ uidStr tsStr u huid hts hne hsplit]
  exact ⟨rfl, rfl, rfl⟩

theorem parseActivations_bad_tick_quarantine_inc_of_split (dataLines : List String)
    (uidStr tsStr : String) (u : UserId) (huid : parseUserId? (trimWs uidStr) = some u)
    (hts : parseTick? (trimWs tsStr) = none) (hne : !(trimWs tsStr).isEmpty)
    (hlines : csvDataLines (activationsCsv (dataLines ++ [uidStr ++ "," ++ tsStr])) =
      csvDataLines (activationsCsv dataLines) ++ [uidStr ++ "," ++ tsStr])
    (hsplit : (uidStr ++ "," ++ tsStr).splitOn "," = [uidStr, tsStr]) :
    let bad := uidStr ++ "," ++ tsStr
    let (rows0, q0) := parseActivations (activationsCsv dataLines)
    let (rows1, q1) := parseActivations (activationsCsv (dataLines ++ [bad]))
    rows1 = rows0 ∧ q1 = q0 + 1 :=
  parseActivations_append_bad_tick _ _ _ uidStr tsStr u huid hts hne hlines hsplit

theorem parseEvents_bad_tick_quarantine_inc_of_split (dataLines : List String)
    (uidStr tsStr : String) (u : UserId) (huid : parseUserId? (trimWs uidStr) = some u)
    (hts : parseTick? (trimWs tsStr) = none) (hne : !(trimWs tsStr).isEmpty)
    (hlines : csvDataLines (eventsCsv (dataLines ++ [uidStr ++ "," ++ tsStr])) =
      csvDataLines (eventsCsv dataLines) ++ [uidStr ++ "," ++ tsStr])
    (hsplit : (uidStr ++ "," ++ tsStr).splitOn "," = [uidStr, tsStr]) :
    let bad := uidStr ++ "," ++ tsStr
    let (rows0, null0, q0) := parseEvents (eventsCsv dataLines)
    let (rows1, null1, q1) := parseEvents (eventsCsv (dataLines ++ [bad]))
    rows1 = rows0 ∧ null1 = null0 ∧ q1 = q0 + 1 :=
  parseEvents_append_bad_tick _ _ _ uidStr tsStr u huid hts hne hlines hsplit

end Retention
