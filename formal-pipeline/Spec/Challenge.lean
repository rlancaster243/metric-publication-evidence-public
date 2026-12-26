namespace Pipeline

structure Load where
  partition : String
  attempt : String
  started : Nat
  aborted : Option Nat

structure Commit where
  partition : String
  attempt : String
  time : Nat
  backfill : Option String

structure Partition where
  id : String
  outOfMonth : Nat
  quarantined : Nat

structure Watermark where
  time : Nat
  coverage : Nat

structure Trace where
  loads : List Load
  commits : List Commit
  partitions : List Partition
  marks : List Watermark
  publish : Nat

def ordinaryWrites (t : Trace) :=
  (t.commits.filter fun c => c.backfill.isNone).map fun c => (c.partition, c.attempt)

def CommittedRowsFromOneAttempt (t : Trace) : Prop :=
  (ordinaryWrites t).Nodup ∧
  ∀ a ∈ t.commits, ∀ b ∈ t.commits, a.partition = b.partition → a.attempt = b.attempt

def checkS1 (t : Trace) : Bool :=
  decide (ordinaryWrites t).Nodup &&
  t.commits.all fun a => t.commits.all fun b =>
    a.partition != b.partition || a.attempt == b.attempt

theorem checkS1_iff (t : Trace) : checkS1 t = true ↔ CommittedRowsFromOneAttempt t := by
  simp [checkS1, CommittedRowsFromOneAttempt, Decidable.imp_iff_not_or]

/-- Count occurrences, including two identical log entries. -/
def BackfillRangeCommittedOnce (t : Trace) : Prop :=
  (t.commits.filterMap Commit.backfill).Nodup

def checkS2 (t : Trace) : Bool :=
  decide (t.commits.filterMap Commit.backfill).Nodup

theorem checkS2_iff (t : Trace) : checkS2 t = true ↔ BackfillRangeCommittedOnce t := by
  simp [checkS2, BackfillRangeCommittedOnce]

/-- A mark claims a prefix of the manifest. A later commit cannot repair an early mark. -/
def WatermarkLeCommittedCoverage (t : Trace) : Prop :=
  t.marks.Pairwise (fun a b => a.time < b.time ∧ a.coverage ≤ b.coverage) ∧
  ∀ w ∈ t.marks, w.time < t.publish ∧ w.coverage ≤ t.partitions.length ∧
    ∀ p ∈ t.partitions.take w.coverage, p.outOfMonth = p.quarantined ∧
      ∃ c ∈ t.commits, c.partition = p.id ∧ c.time < w.time

def checkS3 (t : Trace) : Bool :=
  decide (t.marks.Pairwise (fun a b => a.time < b.time ∧ a.coverage ≤ b.coverage)) &&
  t.marks.all fun w => decide (w.time < t.publish ∧ w.coverage ≤ t.partitions.length) &&
    (t.partitions.take w.coverage).all fun p =>
      p.outOfMonth == p.quarantined &&
      t.commits.any fun c => c.partition == p.id && decide (c.time < w.time)

theorem checkS3_iff (t : Trace) : checkS3 t = true ↔ WatermarkLeCommittedCoverage t := by
  simp [checkS3, WatermarkLeCommittedCoverage, and_assoc]

def writes (t : Trace) (l : Load) : List Commit :=
  t.commits.filter fun c => c.partition == l.partition && c.attempt == l.attempt

/-- Even a retry on an already covered partition must finish or abort before the read. -/
def PublishAfterAllCommits (t : Trace) : Prop :=
  (∀ p ∈ t.partitions, ∃ c ∈ t.commits, c.partition = p.id ∧ c.time < t.publish) ∧
  (∀ l ∈ t.loads, l.started ≤ t.publish →
    (∃ a ∈ l.aborted, a < t.publish) ∨
    (writes t l ≠ [] ∧ ∀ c ∈ writes t l, c.time < t.publish))

def checkS4 (t : Trace) : Bool :=
  (t.partitions.all fun p =>
    t.commits.any fun c => c.partition == p.id && decide (c.time < t.publish)) &&
  (t.loads.all fun l => decide (t.publish < l.started) ||
    l.aborted.any (fun a => decide (a < t.publish)) ||
    (!(writes t l).isEmpty && (writes t l).all fun c => decide (c.time < t.publish)))

theorem checkS4_iff (t : Trace) : checkS4 t = true ↔ PublishAfterAllCommits t := by
  simp [checkS4, PublishAfterAllCommits, Decidable.imp_iff_not_or, Nat.not_le, or_assoc, Option.any_eq_true]

structure Transform where
  leftRows : Nat
  joinedBeforeDedup : Nat
  rowsIn : Nat
  rowsOut : Nat
  quarantined : Nat
  nullInRollup : Nat
  flexInRollup : Nat
  negativeInRollup : Nat
  cohort : String
  numerator : String

def join_card_le_left (x : Transform) : Prop := x.joinedBeforeDedup ≤ x.leftRows

def checkT1 (x : Transform) : Bool := decide (x.joinedBeforeDedup ≤ x.leftRows)

theorem checkT1_iff (x : Transform) : checkT1 x = true ↔ join_card_le_left x := by
  simp [checkT1, join_card_le_left]

def rows_in_eq_rows_out_plus_quarantined (x : Transform) : Prop :=
  x.rowsIn = x.rowsOut + x.quarantined

def checkT2 (x : Transform) : Bool := x.rowsIn == x.rowsOut + x.quarantined

theorem checkT2_iff (x : Transform) :
    checkT2 x = true ↔ rows_in_eq_rows_out_plus_quarantined x := by
  simp [checkT2, rows_in_eq_rows_out_plus_quarantined]

def null_activation_excluded (x : Transform) : Prop :=
  x.nullInRollup = 0 ∧ x.flexInRollup = 0 ∧ x.negativeInRollup = 0

def checkT3 (x : Transform) : Bool :=
  x.nullInRollup + x.flexInRollup + x.negativeInRollup == 0

theorem checkT3_iff (x : Transform) : checkT3 x = true ↔ null_activation_excluded x := by
  simp [checkT3, null_activation_excluded, Nat.add_eq_zero_iff, and_assoc]

def cohort_snapshot_eq_numerator_snapshot (x : Transform) : Prop := x.cohort = x.numerator

def checkT4 (x : Transform) : Bool := x.cohort == x.numerator

theorem checkT4_iff (x : Transform) :
    checkT4 x = true ↔ cohort_snapshot_eq_numerator_snapshot x := by
  simp [checkT4, cohort_snapshot_eq_numerator_snapshot]

end Pipeline
