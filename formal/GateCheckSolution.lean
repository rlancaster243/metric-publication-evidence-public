import GateWalker
import Spec.Solution

open GateWalker GateWalker.Meta Lean Meta

/-!
Solution-side sorry gate: `Spec/Solution*` must not depend on `sorryAx` at all (comparator
`check_axioms` also enforces permitted axioms on `theorem_names` from `comparator.json`).
`leanbot.yml` runs `GateVerifyTheoremSet.lean` for the amended `theorem_names` gate.
-/

#eval show MetaM Unit from
  runSorryGate #[`Spec.Solution] (allowTheoremSorry := false) "solution"
