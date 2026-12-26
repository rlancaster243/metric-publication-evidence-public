import Retention.Spec

/-!
UTC microsecond timestamp core: offset conversion, coarser-unit scaling, sub-microsecond rejection.
-/

namespace Retention

def usPerMillisecond : Int := 1000
def usPerSecond : Int := 1000000
def usPerMinute : Int := 60 * 1000000

/-- Local wall-clock microseconds to UTC: subtract east-positive offset in microseconds. -/
def localMicrosToUtc (localUs offsetMicros : Int) : Tick :=
  localUs - offsetMicros

theorem localMicrosToUtc_roundtrip (utcUs offsetMicros : Int) :
    localMicrosToUtc (utcUs + offsetMicros) offsetMicros = utcUs := by
  simp [localMicrosToUtc]

def offsetMinutesToMicros (offsetMinutes : Int) : Int :=
  offsetMinutes * usPerMinute

theorem offsetMinutesToMicros_eq (offsetMinutes : Int) :
    offsetMinutesToMicros offsetMinutes = offsetMinutes * usPerMinute := by
  simp [offsetMinutesToMicros, usPerMinute]

def localWithOffsetMinutesToUtc (localUs offsetMinutes : Int) : Tick :=
  localMicrosToUtc localUs (offsetMinutesToMicros offsetMinutes)

theorem localWithOffsetMinutes_roundtrip (utcUs offsetMinutes : Int) :
    localWithOffsetMinutesToUtc (utcUs + offsetMinutesToMicros offsetMinutes) offsetMinutes = utcUs := by
  simp [localWithOffsetMinutesToUtc, offsetMinutesToMicros, localMicrosToUtc]

def scaleMillisecondsToMicros (ms : Int) : Tick :=
  ms * usPerMillisecond

def scaleSecondsToMicros (sec : Int) : Tick :=
  sec * usPerSecond

theorem scaleMillisecondsToMicros_eq (ms : Int) :
    scaleMillisecondsToMicros ms = ms * usPerMillisecond := rfl

theorem scaleSecondsToMicros_eq (sec : Int) :
    scaleSecondsToMicros sec = sec * usPerSecond := rfl

/-- Pad fractional digits (≤ 6) to microsecond units before scaling. -/
def pow10Pad (digits : Nat) : Nat :=
  match 6 - digits with
  | 0 => 1
  | 1 => 10
  | 2 => 100
  | 3 => 1000
  | 4 => 10000
  | 5 => 100000
  | 6 => 1000000
  | _ => 1

private theorem pow10Pad_one : pow10Pad 1 = 10 ^ 5 := rfl
private theorem pow10Pad_two : pow10Pad 2 = 10 ^ 4 := rfl
private theorem pow10Pad_three : pow10Pad 3 = 10 ^ 3 := rfl
private theorem pow10Pad_four : pow10Pad 4 = 10 ^ 2 := rfl
private theorem pow10Pad_five : pow10Pad 5 = 10 ^ 1 := rfl
private theorem pow10Pad_six : pow10Pad 6 = 10 ^ 0 := rfl

private theorem pow10Pad_eq (n : Nat) (h₁ : 1 ≤ n) (h₂ : n ≤ 6) : pow10Pad n = 10 ^ (6 - n) := by
  rcases (by omega : n = 1 ∨ n = 2 ∨ n = 3 ∨ n = 4 ∨ n = 5 ∨ n = 6) with
    rfl | rfl | rfl | rfl | rfl | rfl
  · exact pow10Pad_one
  · exact pow10Pad_two
  · exact pow10Pad_three
  · exact pow10Pad_four
  · exact pow10Pad_five
  · exact pow10Pad_six

theorem pow10Pad_zero : pow10Pad 0 = 10 ^ 6 := rfl

/-- For fraction digits `0 ≤ n ≤ 6` with value `f`, microseconds are `f * 10^(6-n)` (`pow10Pad`).
Rows with `n > 6` are rejected before this runs (`isoTimestampFinerThanMicro`). -/
def fracDigitsToMicros (fracN fracLen : Nat) : Int :=
  (fracN * pow10Pad fracLen : Int)

theorem fracDigitsToMicros_eq (fracN fracLen : Nat) (h₁ : 1 ≤ fracLen) (h₂ : fracLen ≤ 6) :
    fracDigitsToMicros fracN fracLen = (fracN * (10 ^ (6 - fracLen)) : Int) := by
  dsimp [fracDigitsToMicros]
  rw [pow10Pad_eq fracLen h₁ h₂]
  exact Int.natCast_mul fracN (10 ^ (6 - fracLen))

theorem fracDigitsToMicros_zero (fracN : Nat) :
    fracDigitsToMicros fracN 0 = (fracN * (10 ^ 6) : Int) := by
  simp [fracDigitsToMicros, pow10Pad_zero]

/-- Fractional contribution stays below one second of microseconds when digits are valid width. -/
theorem fracDigitsToMicros_lt_million (fracN fracLen : Nat) (h₁ : 1 ≤ fracLen) (h₂ : fracLen ≤ 6)
    (hN : fracN < 10 ^ fracLen) :
    fracDigitsToMicros fracN fracLen < (1000000 : Int) := by
  rw [fracDigitsToMicros_eq fracN fracLen h₁ h₂]
  have hn : fracN * 10 ^ (6 - fracLen) < 10 ^ 6 := by
    calc fracN * 10 ^ (6 - fracLen)
        < 10 ^ fracLen * 10 ^ (6 - fracLen) :=
          Nat.mul_lt_mul_of_pos_right hN (Nat.pow_pos (by decide : 0 < 10))
        _ = 10 ^ 6 := by rw [← Nat.pow_add, Nat.add_sub_of_le h₂]
  exact Int.ofNat_lt.mpr hn

/-- More than six fractional-second digits is finer than 1 µs. -/
def finerThanMicrosecond (fractionDigits : Nat) : Bool :=
  decide (fractionDigits > 6)

theorem finerThanMicrosecond_iff (n : Nat) :
    finerThanMicrosecond n = true ↔ n > 6 := by
  simp [finerThanMicrosecond]

theorem reject_sub_micro_precision (n : Nat) (h : n > 6) :
    finerThanMicrosecond n = true :=
  (finerThanMicrosecond_iff n).mpr h

theorem allow_micro_precision (n : Nat) (h : n ≤ 6) :
    finerThanMicrosecond n = false := by
  cases hfin : finerThanMicrosecond n with
  | false => rfl
  | true =>
    have hgt : n > 6 := (finerThanMicrosecond_iff n).mp hfin
    exact absurd hgt (Nat.not_lt.mpr h)

/-- Count digits immediately after the first `.` in a string (ISO fractional seconds). -/
def countFractionDigits (s : String) : Nat :=
  let cs := s.toList
  match cs.dropWhile (fun c => c ≠ '.') with
  | '.' :: rest =>
    (rest.takeWhile (fun c => decide ('0' ≤ c ∧ c ≤ '9'))).length
  | _ => 0

def isoTimestampFinerThanMicro (s : String) : Bool :=
  finerThanMicrosecond (countFractionDigits s)

theorem iso_sub_micro_rejected (s : String) (h : countFractionDigits s > 6) :
    isoTimestampFinerThanMicro s = true := by
  dsimp [isoTimestampFinerThanMicro]
  exact reject_sub_micro_precision _ h

def looksLikeIsoTimestamp (s : String) : Bool :=
  s.any fun c => decide (c = 'T')

end Retention
