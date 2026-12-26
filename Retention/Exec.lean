import Retention.Spec

open Retention

def retExec (a : UserId → Tick) (C : List UserId) (L : List Row) : List UserId :=
  let hits : List UserId := L.foldl (fun acc r =>
    match r.2 with
    | some t => if countsB (a r.1) t then r.1 :: acc else acc
    | none   => acc) []
  (C.eraseDups).filter (fun u => hits.contains u)

theorem mem_foldl_hits (a : UserId → Tick) (L : List Row) (acc : List UserId) (u : UserId) :
    u ∈ L.foldl (fun acc r =>
      match r.2 with
      | some t => if countsB (a r.1) t then r.1 :: acc else acc
      | none   => acc) acc ↔
    u ∈ acc ∨ ∃ t, (u, some t) ∈ L ∧ counts (a u) t := by
  induction L generalizing acc with
  | nil => simp
  | cons r rest ih =>
    rcases r with ⟨v, ot⟩
    simp only [List.foldl_cons, List.mem_cons]
    rw [ih]
    cases ot with
    | none => simp
    | some t =>
      by_cases hc : countsB (a v) t = true
      · simp only [hc, ↓reduceIte, List.mem_cons]
        have hct : counts (a v) t := (countsB_iff (a v) t).mp hc
        constructor
        · rintro ((rfl | hacc) | ⟨t', ht', hc'⟩)
          · exact Or.inr ⟨t, Or.inl rfl, hct⟩
          · exact Or.inl hacc
          · exact Or.inr ⟨t', Or.inr ht', hc'⟩
        · rintro (hacc | ⟨t', hmem | ht', hc'⟩)
          · exact Or.inl (Or.inr hacc)
          · simp only [Prod.mk.injEq, Option.some.injEq] at hmem
            rcases hmem with ⟨rfl, rfl⟩
            exact Or.inl (Or.inl rfl)
          · exact Or.inr ⟨t', ht', hc'⟩
      · simp only [hc, ↓reduceIte]
        constructor
        · rintro (hacc | ⟨t', ht', hc'⟩)
          · exact Or.inl hacc
          · exact Or.inr ⟨t', Or.inr ht', hc'⟩
        · rintro (hacc | ⟨t', hmem | ht', hc'⟩)
          · exact Or.inl hacc
          · simp only [Prod.mk.injEq, Option.some.injEq] at hmem
            rcases hmem with ⟨rfl, rfl⟩
            exact absurd ((countsB_iff _ _).mpr hc') hc
          · exact Or.inr ⟨t', ht', hc'⟩

theorem mem_retExec_iff (a : UserId → Tick) (C : List UserId) (L : List Row) (u : UserId) :
    u ∈ retExec a C L ↔ u ∈ C.eraseDups ∧ hasRetWitness a u L = true := by
  dsimp [retExec]
  simp only [List.mem_filter, List.mem_eraseDups, decide_eq_true_iff, List.contains_eq_mem,
    mem_foldl_hits, List.mem_nil_iff, or_false, hasRetWitness_iff, false_or]

theorem retExec_eq_ret (a : UserId → Tick) (C : List UserId) (L : List Row) :
    FSet.ofList (retExec a C L) = ret a (FSet.ofList C) L := by
  apply FSet.ext
  intro u
  simp only [FSet.ofList_mem, mem_ret_iff, mem_retExec_iff, List.mem_eraseDups, and_congr_right,
    hasRetWitness_iff]

theorem nodup_eraseDups_retExec (a : UserId → Tick) (C : List UserId) (L : List Row) :
    (retExec a C L).Nodup :=
  Retention.nodup_filter _ (Retention.nodup_eraseDups C)

theorem retExec_nodup (a : UserId → Tick) (C : List UserId) (L : List Row) :
    (retExec a C L).Nodup := by
  simpa [retExec] using nodup_eraseDups_retExec a C L