import Retention.Spec
import Retention.Timestamp
import Retention.StringBridge

/-!
Strict decimal parsing, UTC microsecond tick range, and signed-64-bit tick model.
No `String.toNat?` / `String.toInt?` on ingest paths; no `_` digit separators.
-/

namespace Retention

/-- Microseconds from 1970-01-01T00:00:00Z through (exclusive) 2100-01-01T00:00:00Z. -/
def minValidTick : Tick := 0
def maxValidTick : Tick := 4102444800000000

def isValidTick (t : Tick) : Bool :=
  decide (minValidTick ≤ t) && decide (t < maxValidTick)

theorem isValidTick_iff (t : Tick) :
    isValidTick t = true ↔ minValidTick ≤ t ∧ t < maxValidTick := by
  simp [isValidTick, decide_eq_true_iff]

theorem not_isValidTick_of_lt_min (t : Tick) (h : t < minValidTick) :
    isValidTick t = false := by
  cases hvalid : isValidTick t with
  | false => rfl
  | true =>
    have ⟨hlo, _⟩ := (isValidTick_iff t).mp hvalid
    have hm : t < 0 := by simpa [minValidTick] using h
    have h0 : (0 : Int) ≤ t := by simpa [minValidTick] using hlo
    exact absurd h0 (Int.not_le.mpr hm)

theorem not_isValidTick_of_ge_max (t : Tick) (h : maxValidTick ≤ t) :
    isValidTick t = false := by
  cases hvalid : isValidTick t with
  | false => rfl
  | true =>
    have ⟨_, hhi⟩ := (isValidTick_iff t).mp hvalid
    have hge : (4102444800000000 : Int) ≤ t := by simpa [maxValidTick] using h
    have hlt : t < (4102444800000000 : Int) := by simpa [maxValidTick] using hhi
    exact absurd hge (Int.not_le.mpr hlt)

/-- Signed 64-bit inclusive bounds for microsecond ticks (POSIX UTC, no leap-second modelling). -/
def i64Min : Int := -9223372036854775808
def i64Max : Int := 9223372036854775807

def fitsI64 (t : Tick) : Bool := decide (i64Min ≤ t ∧ t ≤ i64Max)

theorem fitsI64_maxValid : fitsI64 maxValidTick = true := rfl

theorem i64Min_le_zero : (i64Min : Int) ≤ 0 := by decide

theorem maxValid_lt_i64Max : (maxValidTick : Int) < i64Max := by decide

theorem valid_tick_fitsI64 (t : Tick) (h : isValidTick t = true) : fitsI64 t = true := by
  rcases (isValidTick_iff t).mp h with ⟨hlo, hhi⟩
  dsimp [fitsI64]
  rw [decide_eq_true_iff]
  exact ⟨(Int.le_trans i64Min_le_zero (by simpa [minValidTick] using hlo)),
    Int.le_of_lt (Int.lt_trans (by simpa [maxValidTick] using hhi) maxValid_lt_i64Max)⟩

def allDecimalDigits (cs : List Char) : Bool :=
  cs.all fun c => decide ('0' ≤ c ∧ c ≤ '9')

def containsUnderscore (s : String) : Bool :=
  s.any fun c => decide (c = '_')

theorem containsUnderscore_eq_true_iff (s : String) :
    containsUnderscore s = true ↔ '_' ∈ s.toList := by
  dsimp [containsUnderscore]
  simp [String.any, List.any_eq_true, decide_eq_true_iff, beq_iff_eq]

theorem underscore_activation_tick_contains_underscore :
    containsUnderscore "1_767_225_600_000_001" = true :=
  (containsUnderscore_eq_true_iff _).mpr (by simp)

def parseStrictNat? (s : String) : Option Nat :=
  if containsUnderscore s then none
  else
    let cs := s.toList
    if cs.isEmpty then none
    else if allDecimalDigits cs then
      some (cs.foldl (fun acc c => acc * 10 + (c.toNat - '0'.toNat)) 0)
    else none

def parseStrictInt? (s : String) : Option Int :=
  if containsUnderscore s then none
  else
    match s.toList with
    | [] => none
    | '+' :: _ => none
    | '-' :: rest =>
      if allDecimalDigits rest then
        parseStrictNat? (String.ofList rest) |>.map (fun n =>
          if n = 0 then 0 else -(n : Int))
      else none
    | cs =>
      if allDecimalDigits cs then parseStrictNat? s |>.map Int.ofNat else none

theorem parseStrictNat_none_of_underscore (s : String) (h : containsUnderscore s = true) :
    parseStrictNat? s = none := by
  simp [parseStrictNat?, h]

theorem parseStrictInt_none_of_underscore (s : String) (h : containsUnderscore s = true) :
    parseStrictInt? s = none := by
  simp [parseStrictInt?, h]

private def isLeapYear (y : Nat) : Bool :=
  decide (y % 4 = 0 && (y % 100 ≠ 0 || y % 400 = 0))

private def daysInMonth (y m : Nat) : Nat :=
  match m with
  | 1 | 3 | 5 | 7 | 8 | 10 | 12 => 31
  | 4 | 6 | 9 | 11 => 30
  | 2 => if isLeapYear y then 29 else 28
  | _ => 0

private def daysInYear (y : Nat) : Nat :=
  if isLeapYear y then 366 else 365

private def validYmd (y m d : Nat) : Bool :=
  decide (1970 ≤ y ∧ y < 2100 ∧ 1 ≤ m ∧ m ≤ 12 ∧ 1 ≤ d ∧ d ≤ daysInMonth y m)

private def sumYearsDays (yStart yEnd : Nat) : Nat :=
  (List.range (yEnd - yStart)).foldl (fun acc i => acc + daysInYear (yStart + i)) 0

private def sumMonthDays (y mStart mEnd : Nat) : Nat :=
  (List.range (mEnd - mStart)).foldl (fun acc i => acc + daysInMonth y (mStart + i)) 0

/-- Day number of a local calendar date. Besides `validYmd` dates, the two local dates one day
outside `[1970, 2100)` are accepted (1969-12-31 → -1, 2100-01-01 → days to 2100): an offset of at
most 23:59 can move them into the valid UTC range, and `parseIsoTimestamp?` range-checks the UTC
tick after applying the offset (matches `pilot/oracle/timestamps.py`). -/
private def daysFromEpoch (y m d : Nat) : Option Int :=
  if validYmd y m d = false then
    if y = 1969 ∧ m = 12 ∧ d = 31 then some (-1)
    else if y = 2100 ∧ m = 1 ∧ d = 1 then some (sumYearsDays 1970 2100 : Int)
    else none
  else
    let yearDays := sumYearsDays 1970 y
    let monthDays := sumMonthDays y 1 m
    some ((yearDays + monthDays + (d - 1)) : Int)

private def charToNat (c : Char) : Option Nat :=
  if '0' ≤ c ∧ c ≤ '9' then some (c.toNat - '0'.toNat) else none

private def parseTwoDigits (c1 c2 : Char) : Option Nat :=
  match charToNat c1, charToNat c2 with
  | some a, some b => some (a * 10 + b)
  | _, _ => none

private def parseFourDigits (c1 c2 c3 c4 : Char) : Option Nat :=
  match parseTwoDigits c1 c2, parseTwoDigits c3 c4 with
  | some a, some b => some (a * 100 + b)
  | _, _ => none

private def parseDateYmd? (s : String) : Option (Nat × Nat × Nat) :=
  match s.toList with
  | c1 :: c2 :: c3 :: c4 :: '-' :: c5 :: c6 :: '-' :: c7 :: c8 :: [] =>
    match parseFourDigits c1 c2 c3 c4, parseTwoDigits c5 c6, parseTwoDigits c7 c8 with
    | some y, some m, some d => some (y, m, d)
    | _, _, _ => none
  | _ => none

/-- Digits after `.`; an empty fraction (`"00:00:00."`) is rejected. -/
private def parseFractionDigits (cs : List Char) : Option Nat :=
  if cs.isEmpty then none
  else if cs.all (fun c => decide ('0' ≤ c ∧ c ≤ '9')) then
    some (cs.foldl (fun acc c => acc * 10 + (c.toNat - '0'.toNat)) 0)
  else none

private def validClockHms (hour min sec : Nat) : Bool :=
  decide (hour < 24 && min < 60 && sec < 60)

private def validOffsetHhMm (hh mm : Nat) : Bool :=
  decide (hh < 24 && mm < 60)

private def parseTimeHms? (s : String) : Option (Nat × Nat × Nat × Nat × Nat) :=
  match s.toList with
  | h1 :: h2 :: ':' :: m1 :: m2 :: ':' :: s1 :: s2 :: rest =>
    match parseTwoDigits h1 h2, parseTwoDigits m1 m2, parseTwoDigits s1 s2 with
    | some hour, some min, some sec =>
      if validClockHms hour min sec = false then none
      else
        match rest with
        | [] => some (hour, min, sec, 0, 0)
        | '.' :: frac =>
          match parseFractionDigits frac with
          | some fracN => some (hour, min, sec, fracN, frac.length)
          | none => none
        | _ => none
    | _, _, _ => none
  | _ => none

private def findOffsetSep (cs : List Char) (idx : Nat) : Option Nat :=
  if idx = 0 then none
  else
    let i := idx - 1
    let c := cs[i]!
    if (c = '+' || c = '-') && i ≥ 8 then some i
    else findOffsetSep cs i
termination_by idx

private def parseSignedOffsetMinutes (cs : List Char) : Option Int :=
  match cs with
  | '+' :: h1 :: h2 :: ':' :: m1 :: m2 :: [] =>
    match parseTwoDigits h1 h2, parseTwoDigits m1 m2 with
    | some hh, some mm =>
      if validOffsetHhMm hh mm = false then none
      else some (hh * 60 + mm : Int)
    | _, _ => none
  | '-' :: h1 :: h2 :: ':' :: m1 :: m2 :: [] =>
    match parseTwoDigits h1 h2, parseTwoDigits m1 m2 with
    | some hh, some mm =>
      if validOffsetHhMm hh mm = false then none
      else some (-(hh * 60 + mm : Int))
    | _, _ => none
  | _ => none

private def splitTimeAndZone (timeZone : String) : Option (String × Int) :=
  if timeZone.endsWith "Z" then
    let cs := timeZone.toList
    if cs.isEmpty then none else some (String.ofList cs.dropLast, 0)
  else
    let cs := timeZone.toList
    match findOffsetSep cs cs.length with
    | none => none
    | some i =>
      let timePart := String.ofList (cs.take i)
      let offsetPart := cs.drop i
      match parseSignedOffsetMinutes offsetPart with
      | some off => some (timePart, off)
      | none => none

/-- Parse ISO-8601 timestamps (fraction ≤ 6 digits, `Z` or `±HH:MM` offset) to UTC microseconds. -/
def parseIsoTimestamp? (s : String) : Option Tick :=
  if isoTimestampFinerThanMicro s then none
  else
    match s.splitOn "T" with
    | [dateStr, timeZone] =>
      match parseDateYmd? dateStr with
      | none => none
      | some (y, m, d) =>
        match daysFromEpoch y m d with
        | none => none
        | some dayNum =>
          match splitTimeAndZone timeZone with
          | none => none
          | some (timeBody, offsetMin) =>
            match parseTimeHms? timeBody with
            | none => none
            | some (hour, min, sec, fracN, fracLen) =>
              let fracUs := fracDigitsToMicros fracN fracLen
              let dayUs := scaleSecondsToMicros (dayNum * 86400)
              let hmsSec := (hour : Int) * 3600 + (min : Int) * 60 + (sec : Int)
              let timeUs := scaleSecondsToMicros hmsSec
              let localUs := dayUs + timeUs + (fracUs : Int)
              let utc := localWithOffsetMinutesToUtc localUs offsetMin
              if fitsI64 utc && isValidTick utc then some utc else none
    | _ => none

theorem scaleMillisecondsToMicros_fitsI64 (ms : Int) (h : fitsI64 (scaleMillisecondsToMicros ms) = true) :
    fitsI64 (ms * usPerMillisecond) = true := by
  rw [← scaleMillisecondsToMicros_eq ms]
  exact h

theorem scaleSecondsToMicros_fitsI64 (sec : Int) (h : fitsI64 (scaleSecondsToMicros sec) = true) :
    fitsI64 (sec * usPerSecond) = true := by
  rw [← scaleSecondsToMicros_eq sec]
  exact h

/-- Parse a UTC microsecond tick: strict decimal or ISO through the timestamp core. -/
def parseTick? (s : String) : Option Tick :=
  if containsUnderscore s then none
  else if isoTimestampFinerThanMicro s then none
  else if looksLikeIsoTimestamp s then parseIsoTimestamp? s
  else
    match parseStrictInt? s with
    | some t => if isValidTick t then some t else none
    | none => none

theorem parseTick_none_of_underscore (s : String) (h : containsUnderscore s = true) :
    parseTick? s = none := by
  simp [parseTick?, h]

theorem parseTick_none_of_out_of_range (s : String) (t : Tick)
    (hp : parseStrictInt? s = some t) (hinv : isValidTick t = false)
    (hiso : looksLikeIsoTimestamp s = false) :
    parseTick? s = none := by
  simp [parseTick?, hiso, hp, hinv]

/-- Parse a user id: strict decimal digits only (no `_`). -/
def parseUserId? (s : String) : Option UserId :=
  parseStrictNat? s

theorem parseUserId_none_of_underscore (s : String) (h : containsUnderscore s = true) :
    parseUserId? s = none := parseStrictNat_none_of_underscore s h

theorem underscore_activation_tick_rejected :
    parseTick? "1_767_225_600_000_001" = none :=
  parseTick_none_of_underscore _ underscore_activation_tick_contains_underscore

def trimWs (s : String) : String :=
  let cs := s.toList.dropWhile Char.isWhitespace
  String.ofList (cs.reverse.dropWhile Char.isWhitespace).reverse

def csvDataLines (content : String) : List String :=
  let nonEmpty := (content.splitOn "\n").map trimWs |>.filter (fun l => !l.isEmpty)
  match nonEmpty with
  | [] => []
  | _ :: rest => rest

def parseUsers (content : String) : List UserId × Nat :=
  let (usersRev, q) := (csvDataLines content).foldl (fun (acc, q) line =>
    match parseUserId? line with
    | some u => (u :: acc, q)
    | none => (acc, q + 1)) ([], 0)
  (usersRev.reverse.eraseDups, q)

/-- Parse one `user_id,timestamp` activation row: optional kept row and quarantine increment. -/
def parseActivationPair (uidStr tsStr : String) : Option Row × Nat :=
  let uidStr := trimWs uidStr
  let tsStr := trimWs tsStr
  match parseUserId? uidStr with
  | none => (none, 1)
  | some u =>
    if tsStr.isEmpty then
      (some (u, none), 0)
    else
      match parseTick? tsStr with
      | some t => (some (u, some t), 0)
      | none => (none, 1)

theorem parseActivationPair_quarantine_bad_tick (uidStr tsStr : String) (u : UserId)
    (huid : parseUserId? (trimWs uidStr) = some u) (hts : parseTick? (trimWs tsStr) = none)
    (hne : !(trimWs tsStr).isEmpty) :
    parseActivationPair uidStr tsStr = (none, 1) := by
  simp only [parseActivationPair, huid, hts]
  simpa [Bool.not_eq_true] using hne

/-- Parse one `user_id,timestamp` event row. -/
def parseEventPair (uidStr tsStr : String) : Option Row × Nat × Nat :=
  let uidStr := trimWs uidStr
  let tsStr := trimWs tsStr
  match parseUserId? uidStr with
  | none => (none, 0, 1)
  | some u =>
    if tsStr.isEmpty then
      (some (u, none), 1, 0)
    else
      match parseTick? tsStr with
      | some t => (some (u, some t), 0, 0)
      | none => (none, 0, 1)

theorem parseEventPair_quarantine_bad_tick (uidStr tsStr : String) (u : UserId)
    (huid : parseUserId? (trimWs uidStr) = some u) (hts : parseTick? (trimWs tsStr) = none)
    (hne : !(trimWs tsStr).isEmpty) :
    parseEventPair uidStr tsStr = (none, 0, 1) := by
  simp only [parseEventPair, huid, hts]
  simpa [Bool.not_eq_true] using hne

/-- One fold step of `parseActivations` over a row of `csvDataLines content`: a two-field row goes
through `parseActivationPair`; any other field count is quarantined (`q + 1`). -/
def activationStep (st : List Row × Nat) (line : String) : List Row × Nat :=
  match st with
  | (acc, q) =>
    match line.splitOn "," with
    | [uidStr, tsStr] =>
      match parseActivationPair uidStr tsStr with
      | (some r, qinc) => (r :: acc, q + qinc)
      | (none, qinc) => (acc, q + qinc)
    | _ => (acc, q + 1)

def parseActivations (content : String) : List Row × Nat :=
  let (rowsRev, q) := (csvDataLines content).foldl activationStep ([], 0)
  (rowsRev.reverse, q)

/-- One fold step of `parseEvents` over a row of `csvDataLines content`: a two-field row goes
through `parseEventPair`; any other field count is quarantined (`q + 1`). -/
def eventStep (st : List Row × Nat × Nat) (line : String) : List Row × Nat × Nat :=
  match st with
  | (acc, nc, q) =>
    match line.splitOn "," with
    | [uidStr, tsStr] =>
      match parseEventPair uidStr tsStr with
      | (some r, nullInc, qinc) => (r :: acc, nc + nullInc, q + qinc)
      | (none, nullInc, qinc) => (acc, nc + nullInc, q + qinc)
    | _ => (acc, nc, q + 1)

def parseEvents (content : String) : List Row × Nat × Nat :=
  let (rowsRev, nullCount, q) := (csvDataLines content).foldl eventStep ([], 0, 0)
  (rowsRev.reverse, nullCount, q)

private def nonEmptyLines (content : String) : List String :=
  (content.splitOn "\n").map trimWs |>.filter (fun l => !l.isEmpty)

/-- High-water mark file: exactly one non-empty line with a valid tick; no CSV header skip. -/
def parseHighWaterMark (content : String) : Option Tick × Nat :=
  match nonEmptyLines content with
  | [] => (none, 1)
  | [line] =>
    match parseTick? line with
    | some hwm => (some hwm, 0)
    | none => (none, 1)
  | _ => (none, 0)

def subMicroIsoTickRejected (s : String) : Bool :=
  isoTimestampFinerThanMicro s

theorem countFractionDigits_submicro_iso : countFractionDigits "2026-01-08T00:00:00.0000001Z" = 7 := by
  simp [countFractionDigits]

theorem subMicroIsoTickRejected_of_seven_digit_fraction :
    subMicroIsoTickRejected "2026-01-08T00:00:00.0000001Z" = true :=
  iso_sub_micro_rejected _ (by simp [countFractionDigits_submicro_iso])

theorem parseTick_none_of_sub_micro_iso :
    parseTick? "2026-01-08T00:00:00.0000001Z" = none := by
  have hfin : isoTimestampFinerThanMicro "2026-01-08T00:00:00.0000001Z" = true :=
    subMicroIsoTickRejected_of_seven_digit_fraction
  simp [parseTick?, hfin]


private theorem trimWs_isEmpty_iff (s : String) :
    (trimWs s).isEmpty = true ↔ ∀ ch ∈ s.toList, ch.isWhitespace = true := by
  simp only [trimWs, String.isEmpty_iff, String.ofList_eq_empty_iff, List.reverse_eq_nil_iff,
    StringBridge.dropWhile_eq_nil_iff, List.mem_reverse, StringBridge.forall_mem_dropWhile_iff]

private theorem exists_nonempty_trim_splitPiece (line : String) (h : !(trimWs line).isEmpty) :
    ∃ l ∈ line.splitOn "\n", !(trimWs l).isEmpty := by
  have hne : ¬ ∀ ch ∈ line.toList, ch.isWhitespace = true := by
    intro hall
    have := (trimWs_isEmpty_iff line).mpr hall
    simp [this] at h
  obtain ⟨ch, hmem, hws⟩ : ∃ ch ∈ line.toList, ch.isWhitespace = false := by
    simpa using hne
  have hch : ch ≠ '\n' := by
    intro e; subst e; simp [Char.isWhitespace] at hws
  obtain ⟨l, hl, hcl⟩ := StringBridge.exists_mem_splitOn '\n' ch hch line.toList hmem
  refine ⟨String.ofList l, by rw [StringBridge.splitOn_newline]; exact List.mem_map_of_mem hl, ?_⟩
  cases he : (trimWs (String.ofList l)).isEmpty
  · rfl
  · have := (trimWs_isEmpty_iff _).mp he ch (by simpa using hcl)
    simp [this] at hws

private theorem nonEmptyLines_ne_nil (line : String) (h : !(trimWs line).isEmpty) :
    nonEmptyLines line ≠ [] := by
  obtain ⟨l, hl, hne⟩ := exists_nonempty_trim_splitPiece line h
  intro hnil
  have : trimWs l ∈ nonEmptyLines line := by
    unfold nonEmptyLines
    simp only [List.mem_filter, List.mem_map]
    exact ⟨⟨l, hl, rfl⟩, hne⟩
  simp [hnil] at this

private theorem nonEmptyLines_ge_two_of_pair (line1 line2 : String)
    (h1 : !(trimWs line1).isEmpty) (h2 : !(trimWs line2).isEmpty) :
    ∃ a b rest, nonEmptyLines (line1 ++ "\n" ++ line2) = a :: b :: rest := by
  have happ : nonEmptyLines (line1 ++ "\n" ++ line2) =
      nonEmptyLines line1 ++ nonEmptyLines line2 := by
    simp only [nonEmptyLines, StringBridge.splitOn_newline_append, List.map_append,
      List.filter_append]
  obtain ⟨a, r1, ha⟩ := List.exists_cons_of_ne_nil (nonEmptyLines_ne_nil line1 h1)
  obtain ⟨b, r2, hb⟩ := List.exists_cons_of_ne_nil (nonEmptyLines_ne_nil line2 h2)
  cases r1 with
  | nil => exact ⟨a, b, r2, by rw [happ, ha, hb]; rfl⟩
  | cons a' r1' => exact ⟨a, a', r1' ++ b :: r2, by rw [happ, ha, hb]; rfl⟩

theorem parseHighWaterMark_multiline_no_quarantine (line1 line2 : String)
    (h1 : !(trimWs line1).isEmpty) (h2 : !(trimWs line2).isEmpty) :
    parseHighWaterMark (line1 ++ "\n" ++ line2) = (none, 0) := by
  obtain ⟨a, b, rest, h⟩ := nonEmptyLines_ge_two_of_pair line1 line2 h1 h2
  simp only [parseHighWaterMark, h]

private theorem z_iso_containsUnderscore : containsUnderscore "2026-01-01T00:00:00Z" = false := by
  simp [containsUnderscore, String.any]

private theorem z_iso_finer : isoTimestampFinerThanMicro "2026-01-01T00:00:00Z" = false := by
  simp [isoTimestampFinerThanMicro, countFractionDigits, finerThanMicrosecond]

private theorem z_iso_looks : looksLikeIsoTimestamp "2026-01-01T00:00:00Z" = true := by
  simp [looksLikeIsoTimestamp, String.any]

private theorem z_iso_splitT : "2026-01-01T00:00:00Z".splitOn "T" = ["2026-01-01", "00:00:00Z"] := by
  have h := StringBridge.splitOn_singleton "2026-01-01T00:00:00Z" 'T'
  simp at h
  rw [h]
  simp [List.splitOn_cons_eq_ite_modifyHead]

private theorem z_iso_date : parseDateYmd? "2026-01-01" = some (2026, 1, 1) := by
  simp [parseDateYmd?, parseFourDigits, parseTwoDigits, charToNat]

private theorem sumYearsDays_1970_2026 : sumYearsDays 1970 2026 = 20454 := by
  simp [sumYearsDays, List.range, List.range.loop, daysInYear, isLeapYear]

private theorem daysFromEpoch_2026_01_01 : daysFromEpoch 2026 1 1 = some 20454 := by
  simp [daysFromEpoch, validYmd, daysInMonth, isLeapYear, sumYearsDays_1970_2026, sumMonthDays]

private theorem z_iso_zone : splitTimeAndZone "00:00:00Z" = some ("00:00:00", 0) := by
  have hz : "00:00:00Z".endsWith "Z" = true := by
    rw [String.endsWith_eq_endsWith_toSlice]
    simp only [String.Slice.endsWith_string_iff, String.copy_toSlice]
    simp only [List.IsSuffix]
    exact ⟨['0', '0', ':', '0', '0', ':', '0', '0'], by simp⟩
  simp [splitTimeAndZone, hz]

private theorem z_iso_hms : parseTimeHms? "00:00:00" = some (0, 0, 0, 0, 0) := by
  simp [parseTimeHms?, parseTwoDigits, charToNat, validClockHms]

/-- F7: a `.` with no fraction digits is rejected (e.g. `"2026-01-01T00:00:00.Z"`). -/
private theorem empty_fraction_hms_none : parseTimeHms? "00:00:00." = none := by
  simp [parseTimeHms?, parseTwoDigits, charToNat, validClockHms, parseFractionDigits]

theorem parseTick_some_z_iso :
    parseTick? "2026-01-01T00:00:00Z" = some 1767225600000000 := by
  simp [parseTick?, parseIsoTimestamp?, z_iso_containsUnderscore, z_iso_finer, z_iso_looks,
    z_iso_splitT, z_iso_date, daysFromEpoch_2026_01_01, z_iso_zone, z_iso_hms,
    fracDigitsToMicros, scaleSecondsToMicros, localWithOffsetMinutesToUtc, fitsI64, isValidTick,
    minValidTick, maxValidTick, i64Min, i64Max, localMicrosToUtc, offsetMinutesToMicros,
    usPerSecond, usPerMinute]

end Retention
