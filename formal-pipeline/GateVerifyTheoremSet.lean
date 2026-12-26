import GateWalker
import Spec.Solution

open GateWalker GateWalker.Meta Lean Meta

/-!
CI: `verifySolutionTheoremSet` reads `comparator.json` via `Lean.Json.parse` and checks each
`theorem_names` entry with `String.toName` (same as comparator `Main.lean`), requiring `thmInfo`
defined in `Spec.Solution`, with extra Solution theorems reported as helpers.
-/

def runTheoremSetGate : MetaM Unit := do
  let expectedEntries ← readTheoremNamesJsonM
  verifySolutionTheoremSet expectedEntries

#eval runTheoremSetGate
