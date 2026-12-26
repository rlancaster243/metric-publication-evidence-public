import Init

/-- Deliberately uses `native_decide`; CI must see an axiom outside the allow-list. On the pinned
toolchain (`lean-toolchain`: `leanprover/lean4:v4.37.0-rc2`), the axiom as printed is
`negative_native_decide_smoke._native.native_decide.ax_1_1`, not `Lean.ofReduceBool`. -/
theorem negative_native_decide_smoke : (2 + 2 = 4) := by native_decide

#print axioms negative_native_decide_smoke
