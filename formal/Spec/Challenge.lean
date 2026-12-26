import Spec.FSet

open Spec

abbrev UserId := Nat
abbrev Tick := Int
def W : Int := 7 * 86400 * 1000000

abbrev Row := UserId × Option Tick

def counts (a0 t : Tick) : Prop := a0 < t ∧ t ≤ a0 + W

def countsB (a0 t : Tick) : Bool := decide (a0 < t) && decide (t ≤ a0 + W)

theorem countsB_iff (a0 t : Tick) : countsB a0 t = true ↔ counts a0 t := by
  simp [countsB, counts]

def rowRetWitness (a0 : Tick) (u : UserId) (r : Row) : Bool :=
  match r with
  | (v, some t) => v == u && countsB a0 t
  | _ => false

def hasRetWitness (a : UserId → Tick) (u : UserId) (L : List Row) : Bool :=
  L.any (rowRetWitness (a u) u)

def ret (a : UserId → Tick) (C : FSet) (L : List Row) : FSet :=
  FSet.filter (hasRetWitness a · L) C

theorem rowRetWitness_iff (a0 : Tick) (u : UserId) (r : Row) :
    rowRetWitness a0 u r = true ↔ ∃ t, r = (u, some t) ∧ counts a0 t := by
  rcases r with ⟨v, ot⟩
  cases ot with
  | none => simp [rowRetWitness]
  | some t =>
    constructor
    · intro h
      unfold rowRetWitness at h
      simp only [beq_iff_eq, countsB_iff, Bool.and_eq_true, decide_eq_true_iff] at h
      obtain ⟨rfl, hc⟩ := h
      exact ⟨t, rfl, hc⟩
    · rintro ⟨_, heq, hc⟩
      cases heq
      unfold rowRetWitness
      simp [beq_iff_eq, countsB_iff, hc]

theorem hasRetWitness_iff (a : UserId → Tick) (u : UserId) (L : List Row) :
    hasRetWitness a u L = true ↔ ∃ t, (u, some t) ∈ L ∧ counts (a u) t := by
  induction L with
  | nil => simp [hasRetWitness]
  | cons r rest ih =>
    simp only [hasRetWitness, List.any_cons, List.mem_cons, Bool.or_eq_true]
    constructor
    · intro h
      rcases h with hr | hrest
      · rcases (rowRetWitness_iff (a u) u r).mp hr with ⟨t, heq, hc⟩
        exact ⟨t, Or.inl heq.symm, hc⟩
      · rcases ih.mp hrest with ⟨t, hmem, hc⟩
        exact ⟨t, Or.inr hmem, hc⟩
    · rintro ⟨t, hmem, hc⟩
      rcases hmem with heq | hmem
      · left
        exact (rowRetWitness_iff (a u) u r).mpr ⟨t, heq.symm, hc⟩
      · right
        exact ih.mpr ⟨t, hmem, hc⟩

theorem mem_ret_iff (a : UserId → Tick) (u : UserId) (C : FSet) (L : List Row) :
    u ∈ ret a C L ↔ u ∈ C ∧ ∃ t, (u, some t) ∈ L ∧ counts (a u) t := by
  simp [ret, FSet.mem_filter, hasRetWitness_iff]

theorem ret_dedup_invariant (a : UserId → Tick) (C : FSet) (L L' : List Row)
    (h : ∀ x, x ∈ L ↔ x ∈ L') : ret a C L = ret a C L' := by
  apply FSet.ext
  intro u
  simp [mem_ret_iff, h]

theorem ret_partition (a : UserId → Tick) (C : FSet) (L : List Row) (τ : Tick) :
    let C1 := FSet.filter (fun u => decide (a u < τ)) C
    let C2 := FSet.filter (fun u => !(decide (a u < τ))) C
    ret a C L = FSet.union (ret a C1 L) (ret a C2 L)
      ∧ FSet.Disjoint (ret a C1 L) (ret a C2 L)
      ∧ (ret a C L).card = (ret a C1 L).card + (ret a C2 L).card := by
  intro C1 C2
  have hunion : ret a C L = FSet.union (ret a C1 L) (ret a C2 L) := by
    apply FSet.ext
    intro u
    simp only [mem_ret_iff, FSet.mem_union, FSet.mem_filter, decide_eq_true_eq]
    constructor
    · rintro ⟨huC, t, ht, hc⟩
      by_cases hτ : a u < τ
      · left
        refine And.intro (FSet.mem_filter.mpr ⟨huC, (decide_eq_true_iff : decide (a u < τ) = true ↔ a u < τ).mpr hτ⟩) ?_
        exact Exists.intro t (And.intro ht hc)
      · right
        have hdec : !(decide (a u < τ)) = true := by simp [hτ]
        refine And.intro (FSet.mem_filter.mpr ⟨huC, hdec⟩) ?_
        exact Exists.intro t (And.intro ht hc)
    · intro h
      rcases h with hleft | hright
      · obtain ⟨hC1, hex⟩ := hleft
        obtain ⟨huC, _⟩ := FSet.mem_filter.mp hC1
        rcases hex with ⟨t, ht, hc⟩
        exact ⟨huC, t, ht, hc⟩
      · obtain ⟨hC2, hex⟩ := hright
        obtain ⟨huC, _⟩ := FSet.mem_filter.mp hC2
        rcases hex with ⟨t, ht, hc⟩
        exact ⟨huC, t, ht, hc⟩
  have hdisj : FSet.Disjoint (ret a C1 L) (ret a C2 L) := by
    intro u hu1 hu2
    simp only [mem_ret_iff, FSet.mem_filter] at hu1 hu2
    obtain ⟨hC1, _⟩ := hu1
    obtain ⟨_, hτdec⟩ := FSet.mem_filter.mp hC1
    obtain ⟨hC2, _⟩ := hu2
    obtain ⟨_, hdec2⟩ := FSet.mem_filter.mp hC2
    have hτ1 : a u < τ := (decide_eq_true_iff : decide (a u < τ) = true ↔ a u < τ).mp hτdec
    have hτ2 : ¬ a u < τ := by
      simpa [Bool.not_eq_true, decide_eq_false_iff_not] using hdec2
    exact hτ2 hτ1
  refine ⟨hunion, hdisj, ?_⟩
  rw [hunion, FSet.card_union_of_disjoint hdisj]

theorem counts_shift (a0 t δ : Tick) : counts (a0 + δ) (t + δ) ↔ counts a0 t := by
  unfold counts
  simp only [Tick] at *
  constructor <;> intro ⟨h1, h2⟩ <;> exact ⟨by omega, by omega⟩

theorem counts_at_end (a0 : Tick) : counts a0 (a0 + W) := by
  unfold counts W
  simp only [Tick] at *
  exact ⟨by omega, by omega⟩

theorem not_counts_past (a0 : Tick) : ¬ counts a0 (a0 + W + 1) := by
  unfold counts W
  simp only [Tick] at *
  intro ⟨_, h2⟩
  omega

theorem not_counts_tie (a0 : Tick) : ¬ counts a0 a0 := by
  unfold counts
  simp only [Tick] at *
  intro ⟨h1, _⟩
  omega

theorem counts_down_closed (a0 t t' : Tick) (h : counts a0 t) (h1 : a0 < t') (h2 : t' ≤ t) :
    counts a0 t' := by
  unfold counts at h ⊢
  exact ⟨h1, Int.le_trans h2 h.2⟩

theorem ret_boundary (a : UserId → Tick) (u : UserId) :
    u ∈ ret a (FSet.singleton u) [(u, some (a u + W))]
      ∧ u ∉ ret a (FSet.singleton u) [(u, some (a u + W + 1))] := by
  constructor
  · simp [mem_ret_iff, FSet.mem_singleton, counts_at_end]
  · intro h
    rcases (mem_ret_iff _ u _ _).mp h with ⟨_, t, hmem, hc⟩
    simp at hmem
    rcases hmem with ⟨_, rfl⟩
    exact absurd hc (not_counts_past (a u))

theorem ret_cons_null (a : UserId → Tick) (C : FSet) (L : List Row) (u : UserId) :
    ret a C ((u, none) :: L) = ret a C L := by
  apply FSet.ext
  intro v
  simp [mem_ret_iff, hasRetWitness_iff, List.mem_cons]

def minOpt : Option Tick → Option Tick → Option Tick
  | none, y => y
  | x, none => x
  | some x, some y => some (min x y)

def firstAct : List Row → UserId → Option Tick
  | [], _ => none
  | (u', t) :: rest, u =>
    if u' = u then minOpt t (firstAct rest u) else firstAct rest u

theorem firstAct_eq_none_iff (A : List Row) (u : UserId) :
    firstAct A u = none ↔ ∀ t, (u, some t) ∉ A := by
  induction A with
  | nil => simp [firstAct]
  | cons r rest ih =>
    rcases r with ⟨u', ot⟩
    by_cases hu : u' = u
    · subst hu
      cases ot with
      | none => simp [firstAct, minOpt, ih]
      | some t =>
        simp only [firstAct, ↓reduceIte]
        constructor
        · intro h
          cases hrest : firstAct rest u' <;> simp [hrest, minOpt] at h
        · intro h
          exact absurd (List.mem_cons.mpr (Or.inl rfl)) (h t)
    · simp only [firstAct, hu, ↓reduceIte]
      rw [ih]
      constructor
      · intro h t hmem
        rcases List.mem_cons.mp hmem with hhead | htail
        · simp only [Prod.mk.injEq] at hhead
          exact hu hhead.1.symm
        · exact h t htail
      · intro h t htail
        exact h t (List.mem_cons.mpr (Or.inr htail))

theorem firstAct_le (A : List Row) (u : UserId) (t : Tick) (h : (u, some t) ∈ A) :
    ∃ a0, firstAct A u = some a0 ∧ a0 ≤ t := by
  induction A with
  | nil => cases h
  | cons r rest ih =>
    rcases r with ⟨u', ot⟩
    simp only [List.mem_cons] at h
    by_cases hu : u' = u
    · subst hu
      rcases h with hhead | htail
      · simp only [Prod.mk.injEq] at hhead
        rcases hhead with ⟨_, rfl⟩
        simp only [firstAct, ↓reduceIte]
        cases hrest : firstAct rest u' with
        | none => exact ⟨t, rfl, Int.le_refl t⟩
        | some b => exact ⟨min t b, rfl, Int.min_le_left t b⟩
      · obtain ⟨a0, ha0, hle⟩ := ih htail
        simp only [firstAct, ↓reduceIte, ha0]
        cases ot with
        | none => exact ⟨a0, rfl, hle⟩
        | some s => exact ⟨min s a0, rfl, Int.le_trans (Int.min_le_right s a0) hle⟩
    · rcases h with hhead | htail
      · simp only [Prod.mk.injEq] at hhead
        exact absurd hhead.1.symm hu
      · simp only [firstAct, hu, ↓reduceIte]
        exact ih htail

theorem firstAct_mem (A : List Row) (u : UserId) (a0 : Tick) (h : firstAct A u = some a0) :
    (u, some a0) ∈ A := by
  induction A with
  | nil => simp [firstAct] at h
  | cons r rest ih =>
    rcases r with ⟨u', ot⟩
    by_cases hu : u' = u
    · subst hu
      simp only [firstAct, ↓reduceIte] at h
      cases ot with
      | none =>
        simp only [minOpt] at h
        exact List.mem_cons.mpr (Or.inr (ih h))
      | some s =>
        cases hrest : firstAct rest u' with
        | none =>
          rw [hrest] at h
          simp only [minOpt, Option.some.injEq] at h
          subst h
          exact List.mem_cons.mpr (Or.inl rfl)
        | some b =>
          rw [hrest] at h
          simp only [minOpt, Option.some.injEq] at h
          by_cases hsb : s ≤ b
          · rw [Int.min_eq_left hsb] at h
            subst h
            exact List.mem_cons.mpr (Or.inl rfl)
          · rw [Int.min_eq_right (by simp only [Tick] at *; omega)] at h
            subst h
            exact List.mem_cons.mpr (Or.inr (ih hrest))
    · simp only [firstAct, hu, ↓reduceIte] at h
      exact List.mem_cons.mpr (Or.inr (ih h))

theorem firstAct_dedup_invariant (A A' : List Row) (u : UserId)
    (h : ∀ x, x ∈ A ↔ x ∈ A') : firstAct A u = firstAct A' u := by
  cases h1 : firstAct A u with
  | none =>
    cases h2 : firstAct A' u with
    | none => rfl
    | some b =>
      have hb : (u, some b) ∈ A := (h (u, some b)).mpr (firstAct_mem A' u b h2)
      exact absurd hb ((firstAct_eq_none_iff A u).mp h1 b)
  | some a =>
    cases h2 : firstAct A' u with
    | none =>
      have ha : (u, some a) ∈ A' := (h (u, some a)).mp (firstAct_mem A u a h1)
      exact absurd ha ((firstAct_eq_none_iff A' u).mp h2 a)
    | some b =>
      have ha' : (u, some a) ∈ A' := (h (u, some a)).mp (firstAct_mem A u a h1)
      have hb' : (u, some b) ∈ A := (h (u, some b)).mpr (firstAct_mem A' u b h2)
      obtain ⟨b', hb'eq, hba⟩ := firstAct_le A' u a ha'
      obtain ⟨a', ha'eq, hab⟩ := firstAct_le A u b hb'
      rw [h2] at hb'eq
      simp only [Option.some.injEq] at hb'eq
      rw [h1] at ha'eq
      simp only [Option.some.injEq] at ha'eq
      have : a = b := by
        rw [← hb'eq] at hba
        rw [← ha'eq] at hab
        exact Int.le_antisymm hab hba
      rw [this]

def activeCohort (U : FSet) (A : List Row) : FSet :=
  FSet.filter (fun u => (firstAct A u).isSome) U

def actMap (A : List Row) (u : UserId) : Tick :=
  (firstAct A u).getD 0

def hasRetOptWitness (act : UserId → Option Tick) (u : UserId) (L : List Row) : Bool :=
  match act u with
  | none => false
  | some a0 => L.any (rowRetWitness a0 u)

theorem hasRetOptWitness_some_iff (a0 : Tick) (u : UserId) (L : List Row) :
    hasRetOptWitness (fun _ => some a0) u L = true ↔ ∃ t, (u, some t) ∈ L ∧ counts a0 t := by
  unfold hasRetOptWitness
  simp only [Function.const_apply]
  exact hasRetWitness_iff (fun _ => a0) u L

def retOpt (act : UserId → Option Tick) (U : FSet) (L : List Row) : FSet :=
  FSet.filter (hasRetOptWitness act · L) U

theorem mem_retOpt_iff (act : UserId → Option Tick) (u : UserId) (U : FSet) (L : List Row) :
    u ∈ retOpt act U L ↔
      u ∈ U ∧ ∃ a0 t, act u = some a0 ∧ (u, some t) ∈ L ∧ counts a0 t := by
  simp only [retOpt, FSet.mem_filter]
  constructor
  · rintro ⟨huU, hw⟩
    unfold hasRetOptWitness at hw
    cases hact : act u with
    | none => simp [hact] at hw
    | some a0 =>
      simp only [hact] at hw
      rcases (hasRetWitness_iff (fun _ => a0) u L).mp hw with ⟨t, ht, hc⟩
      refine ⟨huU, ?_⟩
      refine Exists.intro a0 ?_
      refine Exists.intro t ?_
      refine And.intro rfl (And.intro ht hc)
  · rintro ⟨huU, ⟨a0, t, ha0, ht, hc⟩⟩
    refine ⟨huU, ?_⟩
    dsimp [hasRetOptWitness]
    rw [ha0]
    exact (hasRetWitness_iff (fun _ => a0) u L).mpr ⟨t, ht, hc⟩

theorem retOpt_eq_ret (A : List Row) (U : FSet) (L : List Row) :
    retOpt (firstAct A) U L = ret (actMap A) (activeCohort U A) L := by
  apply FSet.ext
  intro u
  rw [mem_retOpt_iff, mem_ret_iff]
  cases h : firstAct A u with
  | none =>
    simp [activeCohort, FSet.mem_filter, h, actMap, hasRetOptWitness, hasRetWitness_iff,
      Option.isSome_none]
  | some a0 =>
    simp [h, activeCohort, FSet.mem_filter, actMap, Option.isSome_some, hasRetOptWitness,
      hasRetWitness_iff]

theorem ret_partition_firstAct (A : List Row) (U : FSet) (L : List Row) (τ : Tick) :
    let C := activeCohort U A
    let a := actMap A
    let C1 := FSet.filter (fun u => decide (a u < τ)) C
    let C2 := FSet.filter (fun u => !(decide (a u < τ))) C
    retOpt (firstAct A) U L = FSet.union (ret a C1 L) (ret a C2 L)
      ∧ FSet.Disjoint (ret a C1 L) (ret a C2 L)
      ∧ (retOpt (firstAct A) U L).card = (ret a C1 L).card + (ret a C2 L).card := by
  intro C a C1 C2
  rw [retOpt_eq_ret]
  exact ret_partition a C L τ

theorem retOpt_firstAct_dedup_invariant (A A' : List Row) (U : FSet) (L : List Row)
    (h : ∀ x, x ∈ A ↔ x ∈ A') :
    retOpt (firstAct A) U L = retOpt (firstAct A') U L := by
  apply FSet.ext
  intro u
  simp [mem_retOpt_iff, firstAct_dedup_invariant A A' u h]

theorem not_mem_retOpt_of_null_act (A : List Row) (U : FSet) (L : List Row)
    (u : UserId) (h : firstAct A u = none) : u ∉ retOpt (firstAct A) U L := by
  simp [mem_retOpt_iff, h]

open Spec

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
  Spec.nodup_filter _ (Spec.nodup_eraseDups C)

theorem retExec_nodup (a : UserId → Tick) (C : List UserId) (L : List Row) :
    (retExec a C L).Nodup := by
  simpa [retExec] using nodup_eraseDups_retExec a C L