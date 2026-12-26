import Pipeline.Invariants
import Lean.Data.Json

/-!
Stage 1 wire format under bundle/pipeline. All fields below are required.
IDs are nonblank strings. Counts and event times are natural numbers.
Times share one clock across files. Completion must strictly precede a read.

* partition_manifest.json has publish_at and an ordered nonempty partitions array.
  Each entry has partition_id, out_of_month_rows and out_of_month_quarantined.
  The latter counts rows removed at commit, before coverage becomes visible.
* load_log.jsonl has partition_id, attempt_id, started_at and aborted_at (null
  unless aborted). A load starts a commit interval. The last write ends the interval. No end means still pending.
* commit_log.jsonl has partition_id, attempt_id, committed_at and backfill_range
  (null for regular loads, otherwise a canonical zone/day range ID). Each line
  records a durable write. S1 forbids duplicate ordinary writes and S2 counts ranges.
* watermark_log.jsonl has at and coverage (number of leading manifest entries).
  In file order, times strictly increase before publication and coverage never decreases.
* transform_plan.json has cohort_snapshot_id and numerator_snapshot_id.
* lineage_counts.json has join_left_rows, join_rows_before_dedup, rows_in,
  rows_out, rows_quarantined, rollup_null_rows, rollup_flex_rows (payment_type
  zero) and rollup_negative_fare_rows. These are observed counts, not flags.

All logs are nonempty. Extra metadata is ignored. Unreadable or invalid input
returns FORMAT without evaluating properties. The gate binds the result to the input and binary.
-/

namespace Pipeline
open Lean (Json toJson)

private def natField (j : Json) (k : String) : Except String Nat := do
  (← j.getObjVal? k).getNat?

private def identifier (j : Json) : Except String String := do
  let s ← j.getStr?
  if s.trimAscii.isEmpty then throw "empty identifier"
  return s

private def idField (j : Json) (k : String) : Except String String := do
  identifier (← j.getObjVal? k)

private def nullable {α : Type} (parse : Json → Except String α) (j : Json) :
    Except String (Option α) :=
  match j with
  | .null => pure none
  | v => some <$> parse v

private def parsePartition (j : Json) : Except String Partition := do
  let n ← natField j "out_of_month_rows"
  let q ← natField j "out_of_month_quarantined"
  if q > n then throw "invalid quarantine count"
  return ⟨← idField j "partition_id", n, q⟩

private def parseLoad (j : Json) : Except String Load := do
  let start ← natField j "started_at"
  let abort ← nullable Json.getNat? (← j.getObjVal? "aborted_at")
  if abort.any (· ≤ start) then throw "invalid abort time"
  return ⟨← idField j "partition_id", ← idField j "attempt_id", start, abort⟩

private def parseCommit (j : Json) : Except String Commit := do
  return ⟨← idField j "partition_id", ← idField j "attempt_id", ← natField j "committed_at",
    ← nullable identifier (← j.getObjVal? "backfill_range")⟩

private def parseMark (j : Json) : Except String Watermark := do
  return ⟨← natField j "at", ← natField j "coverage"⟩

private def parseTransform (plan counts : Json) : Except String Transform := do
  return ⟨← natField counts "join_left_rows", ← natField counts "join_rows_before_dedup",
    ← natField counts "rows_in", ← natField counts "rows_out", ← natField counts "rows_quarantined",
    ← natField counts "rollup_null_rows", ← natField counts "rollup_flex_rows",
    ← natField counts "rollup_negative_fare_rows", ← idField plan "cohort_snapshot_id",
    ← idField plan "numerator_snapshot_id"⟩

private def jsonLines {α : Type} (parse : Json → Except String α) (s : String) :
    Except String (List α) := do
  let lines := (s.dropSuffix "\n").toString.splitOn "\n"
  lines.mapM fun line => do parse (← Json.parse line)

def parseBundle (loads commits manifest marks plan counts : String) :
    Except String (Trace × Transform) := do
  let m ← Json.parse manifest
  let parts ← (← (← m.getObjVal? "partitions").getArr?).toList.mapM parsePartition
  let ids := parts.map Partition.id
  if ids.isEmpty || !decide ids.Nodup then throw "invalid manifest"
  let ls ← jsonLines parseLoad loads
  let cs ← jsonLines parseCommit commits
  if !decide (ls.map fun l => (l.partition, l.attempt)).Nodup then throw "duplicate load"
  for l in ls do
    unless ids.contains l.partition do throw "unknown partition"
  for c in cs do
    unless ls.any (fun l => l.partition == c.partition && l.attempt == c.attempt &&
        l.aborted.isNone && l.started < c.time) do throw "unmatched commit"
  let t : Trace := ⟨ls, cs, parts, ← jsonLines parseMark marks, ← natField m "publish_at"⟩
  return (t, ← parseTransform (← Json.parse plan) (← Json.parse counts))

def certificate (bundle : Option (Trace × Transform)) : Json :=
  if bundle.isNone then
    Json.mkObj [("schema_version", .str "mpe-run14-cert-v2"), ("input_valid", .bool false),
      ("status", .str "FAIL"), ("first_reason_code", .str "FORMAT"),
      ("failed_properties", .arr #[]), ("checks", Json.mkObj [])]
  else
  let checks : List (String × String × Bool) := [
    ("S1", "CommittedRowsFromOneAttempt", bundle.any fun b => checkS1 b.1),
    ("S2", "BackfillRangeCommittedOnce", bundle.any fun b => checkS2 b.1),
    ("S3", "WatermarkLeCommittedCoverage", bundle.any fun b => checkS3 b.1),
    ("S4", "PublishAfterAllCommits", bundle.any fun b => checkS4 b.1),
    ("T1", "join_card_le_left", bundle.any fun b => checkT1 b.2),
    ("T2", "rows_in_eq_rows_out_plus_quarantined", bundle.any fun b => checkT2 b.2),
    ("T3", "null_activation_excluded", bundle.any fun b => checkT3 b.2),
    ("T4", "cohort_snapshot_eq_numerator_snapshot", bundle.any fun b => checkT4 b.2)]
  let failed := checks.filter fun c => !c.2.2
  Json.mkObj [
    ("schema_version", .str "mpe-run14-cert-v2"), ("input_valid", .bool true),
    ("status", .str (if failed.isEmpty then "PASS" else "FAIL")),
    ("failed_properties", toJson (failed.map fun c => c.2.1)),
    ("first_reason_code", .str ((failed.head?.map Prod.fst).getD "CLEAN")),
    ("checks", Json.mkObj (checks.map fun c => (c.2.1, .bool c.2.2)))]

def checkBundle (root : System.FilePath) : IO Json := do
  let read := fun name : String => IO.FS.readFile (root / "pipeline" / name)
  try
    let result := parseBundle (← read "load_log.jsonl") (← read "commit_log.jsonl")
      (← read "partition_manifest.json") (← read "watermark_log.jsonl")
      (← read "transform_plan.json") (← read "lineage_counts.json")
    return certificate result.toOption
  catch _ =>
    return certificate none

end Pipeline
