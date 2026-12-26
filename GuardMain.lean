import Guard.Init

open Guard

def parseStepToken (s : String) : Except String Step :=
  match s.splitOn ":" with
  | [tok, arg] => Step.parse tok (some arg)
  | [tok] => Step.parse tok none
  | _ => throw s!"invalid step token {s}"

def parseStepTokens (xs : List String) : Except String (List Step) :=
  xs.mapM parseStepToken

def trimLine (s : String) : String :=
  let cs := s.toList.dropWhile Char.isWhitespace
  String.ofList (cs.reverse.dropWhile Char.isWhitespace).reverse

partial def readStepsFromFile (path : System.FilePath) : IO (Except String (List Step)) := do
  let content ← IO.FS.readFile path
  let lines := (content.splitOn "\n").map trimLine |>.filter (fun l => !l.isEmpty ∧ !l.startsWith "#")
  return parseStepTokens lines

def formatState (s : State) : String :=
  let optStr {α} [ToString α] (o : Option α) : String :=
    match o with | none => "None" | some v => toString v
  s!"proposal={optStr s.proposal} approval={optStr s.approval} " ++
    s!"approvalPending={optStr s.approvalPending} authorized={s.authorized} executed={optStr s.executed}"

def runAndReport (label : String) (steps : List Step) (expectOk : Bool) : IO UInt32 := do
  match runSteps steps with
  | .error e =>
    if expectOk then
      IO.eprintln s!"{label}: unexpected reject: {e}"
      return 1
    else
      IO.println s!"{label}: rejected as expected: {e}"
      return 0
  | .ok st =>
    if expectOk then
      IO.println s!"{label}: accepted: {formatState st}"
      return 0
    else
      IO.eprintln s!"{label}: unexpected accept: {formatState st}"
      return 1

def main (args : List String) : IO UInt32 := do
  match args with
  | ["replay", "ok"] =>
    runAndReport "matching-release" matchingRelease true
  | ["replay", "file", path] =>
    match ← readStepsFromFile (System.FilePath.mk path) with
    | .error e =>
      IO.eprintln s!"parse error: {e}"
      return 1
    | .ok steps =>
      IO.println s!"loaded {steps.length} steps from {path}"
      match runSteps steps with
      | .error e =>
        IO.println s!"replay result: reject ({e})"
        return 1
      | .ok st =>
        IO.println s!"replay result: accept ({formatState st})"
        return 0
  | _ =>
    IO.eprintln "usage: guard replay ok|file <path>"
    return 1
