import Retention

open Retention

def main (args : List String) : IO UInt32 := do
  match args with
  | [dir] =>
    let base := System.FilePath.mk dir
    let usersContent ← IO.FS.readFile (base / "users.csv")
    let actsContent ← IO.FS.readFile (base / "activations.csv")
    let eventsContent ← IO.FS.readFile (base / "events.csv")
    let hwmPath := base / "high_water_mark_us.txt"
    let (hwm, qHwm) : Option Tick × Nat ← do
      if (← hwmPath.pathExists) then
        let content ← IO.FS.readFile hwmPath
        pure (parseHighWaterMark content)
      else
        pure (none, 0)
    let (users, qUsers) := parseUsers usersContent
    let (actRows, qActs) := parseActivations actsContent
    let (eventRows, nullReturnRows, qEvents) := parseEvents eventsContent
    let quarantinedRows := qUsers + qActs + qEvents + qHwm
    let cohort := users.filter (fun u => (firstAct actRows u).isSome)
    let nullActUsers := users.filter (fun u => (firstAct actRows u).isNone)
    let a := actMap actRows
    let retained := (retExec a cohort eventRows).mergeSort (· ≤ ·)
    let retainedStr := String.intercalate "," (retained.map toString)
    let releaseStr := releaseStatus quarantinedRows hwm users actRows
    IO.println s!"retained: {retainedStr}"
    IO.println s!"retained_count: {retained.length}"
    IO.println s!"cohort_count: {cohort.length}"
    IO.println s!"null_return_rows: {nullReturnRows}"
    IO.println s!"null_activation_users: {nullActUsers.length}"
    IO.println s!"quarantined_rows: {quarantinedRows}"
    IO.println s!"release: {releaseStr}"
    return 0
  | _ =>
    IO.eprintln "usage: retention <fixture_dir>"
    return 1