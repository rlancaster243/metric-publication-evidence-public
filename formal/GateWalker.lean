import Lean
import Lean.Data.Json
import Lean.Meta
import Lean.Util.CollectAxioms

/-!
Shared sorry-gate logic: walk every constant in selected modules and reject `sorryAx` on
non-theorems. Each constant is judged on its own `ConstantInfo` (no parent/prefix resolution).
Compiler auxiliaries that legitimately carry `sorryAx` must appear on `sorryAxAllowlist`.
-/

namespace GateWalker

open Lean

/-- Explicit allowlist for compiler-generated constants that may depend on `sorryAx`. -/
def sorryAxAllowlist : Array Name := #[]

def isAllowlisted (n : Name) : Bool :=
  sorryAxAllowlist.contains n

def constantIsTheorem (info : ConstantInfo) : Bool :=
  match info with
  | .thmInfo _ => true
  | _ => false

def sorryBearerAllowed (n : Name) (info : ConstantInfo) (allowTheoremSorry : Bool) : Bool :=
  if isAllowlisted n then
    true
  else if !allowTheoremSorry then
    false
  else
    constantIsTheorem info

def constantInModules (env : Environment) (c : Name) (modules : Array Name) : Bool :=
  match env.getModuleIdxFor? c with
  | none => false
  | some cIdx =>
    modules.any fun modName =>
      match env.getModuleIdx? modName with
      | some mIdx => cIdx == mIdx
      | none => false

def foldModuleConstants (env : Environment) (modules : Array Name) :
    Array (Name × ConstantInfo) :=
  env.constants.fold (init := #[]) fun acc name info =>
    if constantInModules env name modules then acc.push (name, info) else acc

def moduleConstantCount (env : Environment) (modName : Name) : Nat :=
  env.constants.fold (init := 0) fun count name _ =>
    match env.getModuleIdxFor? name, env.getModuleIdx? modName with
    | some cIdx, some mIdx =>
      if cIdx == mIdx then count + 1 else count
    | _, _ => count

def moduleTheoremNames (env : Environment) (modName : Name) : Array Name :=
  let consts := foldModuleConstants env #[modName]
  consts.filterMap fun (n, info) =>
    if constantIsTheorem info then some n else none

partial def nameLastComponent (n : Name) : String :=
  match n with
  | .str _ s => s
  | .num p _ => nameLastComponent p
  | .anonymous => ""

def sortNames (names : Array Name) : Array Name :=
  names.qsort fun a b => a.toString < b.toString

def readTheoremNamesJson (path : System.FilePath := "comparator.json") : IO (Array String) := do
  let contents ← IO.FS.readFile path
  match Json.parse contents with
  | .error e => throw <| IO.userError s!"failed to parse {path}: {e}"
  | .ok json =>
    match json.getObjVal? "theorem_names" with
    | .error e => throw <| IO.userError s!"comparator.json missing theorem_names: {e}"
    | .ok arr =>
      match arr.getArr? with
      | .error _ => throw <| IO.userError "theorem_names is not a JSON array"
      | .ok elems =>
        elems.mapM fun elem =>
          match elem.getStr? with
          | .ok s => pure s
          | .error _ => throw <| IO.userError "theorem_names entries must be strings"

namespace Meta

open Lean.Meta

def checkConstant (allowTheoremSorry : Bool) (n : Name) (info : ConstantInfo) : MetaM Unit := do
  let axioms ← collectAxioms n
  if axioms.contains `sorryAx then
    unless sorryBearerAllowed n info allowTheoremSorry do
      throwError s!"Sorry gate failed: {n}"

def runSorryGate (modules : Array Name) (allowTheoremSorry : Bool) (label : String) :
    MetaM Unit := do
  let env ← getEnv
  for modName in modules do
    if moduleConstantCount env modName == 0 then
      throwError "Sorry gate failed: module `{modName}` contributed zero constants (label: {label})"
  let consts := foldModuleConstants env modules
  if consts.isEmpty then
    throwError "Sorry gate failed: no constants found in modules {modules} (label: {label})"
  for (name, info) in consts do
    checkConstant allowTheoremSorry name info
  IO.println s!"Sorry gate passed ({label}): scanned {consts.size} constants in {modules}"

/-- Comparator resolves `theorem_names` with `String.toName` (see `leanprover/comparator` `Main.lean`). -/
def entryTheoremName (entry : String) : Name :=
  entry.toName

def readTheoremNamesJsonM : MetaM (Array String) :=
  readTheoremNamesJson

def lastComponentIsEqGenerated (s : String) : Bool :=
  if s == "eq_def" then
    true
  else if s.startsWith "congr_eq_" then
    true
  else if s.startsWith "eq_" then
    let rest := (s.drop 3).toString
    !rest.isEmpty && rest.toList.all Char.isDigit
  else
    false

def isUserFacingHelperTheorem (n : Name) : MetaM Bool := do
  if n.isInternalDetail then
    return false
  if ← Lean.Meta.isEqnThm n then
    return false
  if lastComponentIsEqGenerated (nameLastComponent n) then
    return false
  return true

/-- Each `theorem_names` entry resolves exactly to a `thmInfo` in `Spec.Solution`; extras are allowed. -/
def verifySolutionTheoremSet (expectedEntries : Array String) : MetaM Unit := do
  let env ← getEnv
  if expectedEntries.size != expectedEntries.toList.eraseDups.length then
    throwError "Sorry gate failed: comparator.json theorem_names contains duplicates"
  let expectedNames := expectedEntries.map entryTheoremName
  let namesList := expectedNames.toList
  if namesList.length != namesList.eraseDups.length then
    throwError "Sorry gate failed: comparator.json theorem_names contains duplicate resolved names"
  for entry in expectedEntries do
    let n := entryTheoremName entry
    match env.find? n with
    | none =>
      throwError s!"Sorry gate failed: comparator.json theorem_names entry `{entry}` missing ({n})"
    | some info =>
      unless constantIsTheorem info do
        throwError s!"Sorry gate failed: comparator.json theorem_names entry `{entry}` is not a theorem"
      unless constantInModules env n #[`Spec.Solution] do
        throwError
          s!"Sorry gate failed: comparator.json theorem_names entry `{entry}` is not defined in Spec.Solution ({n})"
      checkConstant (allowTheoremSorry := false) n info
  for (n, info) in foldModuleConstants env #[`Spec.Solution] do
    unless constantIsTheorem info do
      continue
    for entry in expectedEntries do
      let expectedN := entryTheoremName entry
      if nameLastComponent n == nameLastComponent expectedN && n != expectedN then
        throwError
          s!"Sorry gate failed: misnamed solution theorem `{n}` (aliases comparator.json entry `{entry}` / `{expectedN}`)"
  let helperCandidates :=
    (moduleTheoremNames env `Spec.Solution).filter (fun n => !expectedNames.contains n)
  let mut helpers := #[]
  for n in helperCandidates do
    if ← isUserFacingHelperTheorem n then
      helpers := helpers.push n
  let sortedHelpers := sortNames helpers
  let helperStr :=
    if sortedHelpers.isEmpty then "(none)"
    else String.intercalate ", " (sortedHelpers.map (·.toString)).toList
  IO.println
    s!"Solution theorem_names gate passed ({expectedNames.size} entries; helpers: {helperStr})"

end Meta

end GateWalker
