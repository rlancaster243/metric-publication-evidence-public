import GateWalker
import Spec.Challenge

open GateWalker GateWalker.Meta Lean Meta

/-!
Lean sorry gate for CI (`leanbot.yml`).

Walks every constant in `Spec.Challenge` and trusted context `Spec.FSet` via the environment
module index; rejects `sorryAx` on any constant whose own `ConstantInfo` is not a theorem.
-/

#eval show MetaM Unit from
  runSorryGate #[`Spec.Challenge, `Spec.FSet] (allowTheoremSorry := true) "challenge+fset"
