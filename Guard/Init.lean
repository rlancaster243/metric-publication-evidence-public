/-!
Executable release guard: proposal revision, delayed approval delivery,
authorization, and execution. Matches the `ReleaseGuard` TLA+ model actions.
-/

namespace Guard

inductive Version
  | v1
  | v2
  deriving Repr, BEq, DecidableEq

def Version.parse (s : String) : Option Version :=
  if s == "v1" then some Version.v1
  else if s == "v2" then some Version.v2 else none

instance : ToString Version where
  toString
    | Version.v1 => "v1"
    | Version.v2 => "v2"

structure State where
  proposal : Option Version := none
  approval : Option Version := none
  approvalPending : Option Version := none
  authorized : Bool := false
  executed : Option Version := none
  deriving Repr

def State.finished (s : State) : Bool := s.executed.isSome

inductive Step
  | submit (v : Version)
  | issue (v : Version)
  | deliver
  | authorize
  | execute
  deriving Repr

def parseVersionArg (a : String) : Except String Version :=
  match Version.parse a with
  | none => throw s!"unknown version {a}"
  | some v => pure v

/-- Nullary steps take no `:arg` suffix; `deliver:v1` and `deliver:` are parse errors. -/
def Step.parse (tok : String) (arg : Option String) : Except String Step := do
  let noArg (name : String) (step : Step) : Except String Step :=
    match arg with
    | none => pure step
    | some a => throw s!"{name} takes no argument (got {name}:{a})"
  match tok with
  | "submit" =>
    let a ← match arg with | some x => pure x | none => throw "submit requires a version"
    let v ← parseVersionArg a
    return Step.submit v
  | "issue" =>
    let a ← match arg with | some x => pure x | none => throw "issue requires a version"
    let v ← parseVersionArg a
    return Step.issue v
  | "deliver" => noArg "deliver" Step.deliver
  | "authorize" => noArg "authorize" Step.authorize
  | "execute" => noArg "execute" Step.execute
  | other => throw s!"unknown step {other}"

def applyStep (s : State) (step : Step) : Except String State :=
  match step with
  | Step.submit v =>
    if s.finished then throw "submit after execution"
    else if s.authorized then throw "submit while authorized"
    else pure { s with proposal := some v }
  | Step.issue v =>
    if s.finished then throw "issue after execution"
    else if s.authorized then throw "issue while authorized"
    else pure { s with approvalPending := some v }
  | Step.deliver =>
    if s.finished then throw "deliver after execution"
    else if s.authorized then throw "deliver while authorized"
    else
      match s.approvalPending with
      | none => throw "deliver with no pending approval"
      | some v => pure { s with approval := some v, approvalPending := none }
  | Step.authorize =>
    if s.finished then throw "authorize after execution"
    else if s.authorized then throw "already authorized"
    else
      match s.proposal, s.approval with
      | none, _ => throw "authorize without proposal"
      | _, none => throw "authorize without delivered approval"
      | some p, some a =>
        if p != a then throw s!"authorize rejected: approval {a} ≠ proposal {p}"
        else pure { s with authorized := true }
  | Step.execute =>
    if s.finished then throw "already executed"
    else if !s.authorized then throw "execute without authorization"
    else
      match s.proposal with
      | none => throw "execute without proposal"
      | some v => pure { s with executed := some v }

def runSteps (steps : List Step) : Except String State :=
  steps.foldlM applyStep {}

/-- Matching approval and proposal through revision (positive control). -/
def matchingRelease : List Step :=
  [Step.submit Version.v1, Step.issue Version.v1, Step.deliver,
   Step.submit Version.v2, Step.issue Version.v2, Step.deliver,
   Step.authorize, Step.execute]

end Guard
