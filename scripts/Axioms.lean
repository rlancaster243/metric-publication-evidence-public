import Retention.Spec
import Retention.Exec
import Retention.Timestamp
import Retention.Parse
import Retention.Hold

open Retention

example (fs : FSet) (a : UserId) : Decidable (a ∈ fs) := inferInstance

example : DecidableEq FSet := inferInstance

example : decide (FSet.ofList [] = FSet.ofList []) = true :=
  decide_eq_true rfl

def decidableMemSmoke : Decidable (0 ∈ FSet.ofList []) := inferInstance

#print axioms FSet.decidableEqFSet
#print axioms decidableMemSmoke
#print axioms ret
#print axioms ret_dedup_invariant
#print axioms ret_partition
#print axioms ret_boundary
#print axioms ret_cons_null
#print axioms activeCohort
#print axioms retOpt
#print axioms retOpt_eq_ret
#print axioms ret_partition_firstAct
#print axioms retOpt_firstAct_dedup_invariant
#print axioms not_mem_retOpt_of_null_act
#print axioms counts_shift
#print axioms counts_at_end
#print axioms not_counts_past
#print axioms not_counts_tie
#print axioms counts_down_closed
#print axioms firstAct_eq_none_iff
#print axioms firstAct_le
#print axioms firstAct_mem
#print axioms firstAct_dedup_invariant
#print axioms mem_foldl_hits
#print axioms retExec_eq_ret
#print axioms retExec_nodup
#print axioms isValidTick_iff
#print axioms not_isValidTick_of_lt_min
#print axioms not_isValidTick_of_ge_max
#print axioms valid_tick_fitsI64
#print axioms fitsI64_maxValid
#print axioms i64Min_le_zero
#print axioms maxValid_lt_i64Max
#print axioms parseTick_none_of_underscore
#print axioms underscore_activation_tick_rejected
#print axioms shouldHoldQuarantine_iff
#print axioms coverage_incomplete_of_hwm_lt
#print axioms localMicrosToUtc_roundtrip
#print axioms localWithOffsetMinutes_roundtrip
#print axioms offsetMinutesToMicros_eq
#print axioms scaleMillisecondsToMicros_fitsI64
#print axioms scaleSecondsToMicros_fitsI64
#print axioms fracDigitsToMicros_eq
#print axioms allow_micro_precision
#print axioms reject_sub_micro_precision
#print axioms subMicroIsoTickRejected_of_seven_digit_fraction
#print axioms invalid_activation_tick_quarantine
#print axioms invalid_event_tick_quarantine
#print axioms activationStep_bad_tick
#print axioms activationStep_field_count
#print axioms eventStep_bad_tick
#print axioms eventStep_field_count
#print axioms parseActivations_append_bad_tick
#print axioms parseActivations_append_field_count
#print axioms parseEvents_append_bad_tick
#print axioms parseEvents_append_field_count
#print axioms parseActivations_bad_tick_absent_of_split
#print axioms parseEvents_bad_tick_absent_of_split
#print axioms parseActivations_bad_tick_quarantine_inc_of_split
#print axioms parseEvents_bad_tick_quarantine_inc_of_split
#print axioms parseTick_none_of_sub_micro_iso
#print axioms fracDigitsToMicros_zero
#print axioms fracDigitsToMicros_lt_million
#print axioms StringBridge.splitOn_singleton
#print axioms StringBridge.splitOn_newline_append
#print axioms parseHighWaterMark_multiline_no_quarantine
#print axioms parseTick_some_z_iso

example : fitsI64 maxValidTick = true := fitsI64_maxValid
example : containsUnderscore "1_767_225_600_000_001" = true :=
  underscore_activation_tick_contains_underscore
example : subMicroIsoTickRejected "2026-01-08T00:00:00.0000001Z" = true :=
  subMicroIsoTickRejected_of_seven_digit_fraction
