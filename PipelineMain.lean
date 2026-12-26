import Pipeline

/-- A certificate (PASS or FAIL) exits 0. Only CLI misuse exits 1. -/
def main (args : List String) : IO UInt32 := do
  match args with
  | ["check", path] =>
    IO.println (← Pipeline.checkBundle path).compress
    return 0
  | _ =>
    IO.eprintln "usage: pipeline check <bundle_dir>"
    return 1
