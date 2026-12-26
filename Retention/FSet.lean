import Init.Data.List.Sort.Lemmas

/-!
Finite sets of `UserId` as deduplicated, sorted lists (Mathlib-free `Finset` replacement).
-/

namespace Retention

abbrev UserIdF := Nat

open List

private def nodup_eraseDupsLen : (n : Nat) → ∀ l : List UserIdF, l.length ≤ n → l.eraseDups.Nodup
  | 0, [], _ => nodup_nil
  | 0, _ :: _, hlen => nomatch Nat.not_succ_le_zero _ (Nat.succ_le_iff.mp hlen)
  | n + 1, [], _ => nodup_nil
  | n + 1, a :: l, hlen => by
    rw [eraseDups_cons]
    have ih := nodup_eraseDupsLen n (l.filter fun b => !b == a) (by
      simpa using Nat.le_trans (length_filter_le _ l) (Nat.le_of_succ_le_succ hlen))
    refine nodup_cons.mpr ⟨?_, ih⟩
    intro hmem
    rw [mem_eraseDups, mem_filter] at hmem
    obtain ⟨_, hneq⟩ := hmem
    simpa using hneq

theorem nodup_eraseDups (l : List UserIdF) : l.eraseDups.Nodup :=
  nodup_eraseDupsLen l.length l (Nat.le_refl _)

theorem nodup_filter (p : UserIdF → Bool) {l : List UserIdF} (h : l.Nodup) :
    (l.filter p).Nodup := by
  induction l with
  | nil => simp
  | cons a l ih =>
    simp only [filter_cons]
    split
    · refine nodup_cons.mpr ⟨?_, ih (nodup_cons.mp h).right⟩
      intro ha
      exact (nodup_cons.mp h).left (mem_filter.mp ha).1
    · exact ih (nodup_cons.mp h).right

private def leBool (a b : UserIdF) : Bool := decide (a ≤ b)

private def canon (l : List UserIdF) : List UserIdF :=
  l.eraseDups.mergeSort leBool

private theorem leBool_trans (a b c : UserIdF) (hab : leBool a b = true) (hbc : leBool b c = true) :
    leBool a c = true := by
  simp only [leBool, decide_eq_true_iff] at hab hbc ⊢
  exact Nat.le_trans hab hbc

private theorem leBool_total (a b : UserIdF) : leBool a b = true || leBool b a = true := by
  simp only [leBool, Bool.or_eq_true, decide_eq_true_iff]
  exact Nat.le_total a b

private theorem nodup_canon (l : List UserIdF) : (canon l).Nodup := by
  dsimp [canon]
  exact (mergeSort_perm l.eraseDups leBool).nodup_iff.mpr (nodup_eraseDups l)

private theorem mem_canon (a : UserIdF) (l : List UserIdF) : a ∈ canon l ↔ a ∈ l := by
  dsimp [canon]
  rw [mem_mergeSort, mem_eraseDups]

private theorem pairwise_canon (l : List UserIdF) : (canon l).Pairwise (· ≤ ·) := by
  dsimp [canon, leBool]
  have hsort := pairwise_mergeSort leBool_trans leBool_total l.eraseDups
  exact Pairwise.imp (fun hab => decide_eq_true_iff.mp hab) hsort

structure FSet where
  val : List UserIdF
  nodup : val.Nodup
  sorted : val.Pairwise (· ≤ ·)

namespace FSet

def mem (fs : FSet) (a : UserIdF) : Prop := a ∈ fs.val

instance : Membership UserIdF FSet := ⟨mem⟩

instance decidableMem (a : UserIdF) (fs : FSet) : Decidable (a ∈ fs) :=
  inferInstanceAs (Decidable (a ∈ fs.val))

instance decidableEqFSet : DecidableEq FSet := fun x y =>
  if h : x.val = y.val then isTrue (by cases x; cases y; cases h; rfl)
  else isFalse (fun e => h (e ▸ rfl))

theorem mem_val_iff (a : UserIdF) (fs : FSet) : a ∈ fs ↔ a ∈ fs.val := Iff.rfl

def card (fs : FSet) : Nat := fs.val.length

def ofList (l : List UserIdF) : FSet :=
  let v := canon l
  ⟨v, nodup_canon l, by simpa [v, canon] using pairwise_canon l⟩

theorem ofList_mem {a} {l} : a ∈ ofList l ↔ a ∈ l := by
  simp [ofList, mem_val_iff, mem_canon]

@[simp] theorem ofList_val (l : List UserIdF) : (ofList l).val = canon l := rfl

private theorem mem_tail_iff_of_mem_cons_head {a : UserIdF} {l1 l2 : List UserIdF}
    (h : ∀ x, x ∈ a :: l1 ↔ x ∈ a :: l2) (n1 : (a :: l1).Nodup) (n2 : (a :: l2).Nodup) (x : UserIdF) :
    x ∈ l1 ↔ x ∈ l2 := by
  constructor
  · intro hx
    rcases List.mem_cons.mp ((h x).mp (mem_cons_of_mem a hx)) with heq | ht
    · subst heq; exact absurd hx (nodup_cons.mp n1).left
    · exact ht
  · intro hx
    rcases List.mem_cons.mp ((h x).mpr (mem_cons_of_mem a hx)) with heq | ht
    · subst heq; exact absurd hx (nodup_cons.mp n2).left
    · exact ht

private theorem eq_of_mem_of_nodup_sorted {l1 l2 : List UserIdF}
    (n1 : l1.Nodup) (n2 : l2.Nodup)
    (p1 : l1.Pairwise (· ≤ ·)) (p2 : l2.Pairwise (· ≤ ·))
    (h : ∀ a, a ∈ l1 ↔ a ∈ l2) : l1 = l2 := by
  match l1, l2 with
  | [], [] => rfl
  | a :: l1', [] =>
    have : a ∈ ([] : List UserIdF) := (h a).mp (by simp)
    cases this
  | [], b :: l2' =>
    have : b ∈ ([] : List UserIdF) := (h b).mpr (by simp)
    cases this
  | a :: l1', b :: l2' =>
    have mem_a : a ∈ b :: l2' := (h a).mp (by simp)
    rcases mem_cons.mp mem_a with hab | ha''
    · subst hab
      congr 1
      exact eq_of_mem_of_nodup_sorted (nodup_cons.mp n1).right (nodup_cons.mp n2).right
        (Pairwise.of_cons p1) (Pairwise.of_cons p2)
        fun x => mem_tail_iff_of_mem_cons_head h n1 n2 x
    · have mem_b : b ∈ a :: l1' := (h b).mpr (by simp)
      rcases mem_cons.mp mem_b with hba | hb''
      · subst hba
        congr 1
        exact eq_of_mem_of_nodup_sorted (nodup_cons.mp n1).right (nodup_cons.mp n2).right
          (Pairwise.of_cons p1) (Pairwise.of_cons p2)
          fun x => mem_tail_iff_of_mem_cons_head h n1 n2 x
      · have hba' : b ≤ a := rel_of_pairwise_cons p2 ha''
        have hab' : a ≤ b := rel_of_pairwise_cons p1 hb''
        have : a = b := Nat.le_antisymm hab' hba'
        subst this
        congr 1
        exact eq_of_mem_of_nodup_sorted (nodup_cons.mp n1).right (nodup_cons.mp n2).right
          (Pairwise.of_cons p1) (Pairwise.of_cons p2)
          fun x => mem_tail_iff_of_mem_cons_head h n1 n2 x

theorem ext {fs gt : FSet} (h : ∀ x, x ∈ fs ↔ x ∈ gt) : fs = gt := by
  rcases fs with ⟨vs, ns, ps⟩
  rcases gt with ⟨vt, nt, pt⟩
  have hv : vs = vt :=
    eq_of_mem_of_nodup_sorted ns nt ps pt (fun a => by simpa [mem_val_iff] using h a)
  cases hv
  rfl

def empty : FSet := ofList []

def singleton (a : UserIdF) : FSet := ofList [a]

@[simp] theorem mem_singleton {u a : UserIdF} : u ∈ singleton a ↔ u = a := by
  simp [singleton, ofList_mem, mem_canon]

def filter (p : UserIdF → Bool) (fs : FSet) : FSet :=
  ofList (fs.val.filter p)

@[simp] theorem mem_filter {p} {a} {fs} :
    a ∈ filter p fs ↔ a ∈ fs ∧ p a = true := by
  simp [filter, mem_val_iff, ofList_val, mem_canon, List.mem_filter]

def union (fs gt : FSet) : FSet := ofList (fs.val ++ gt.val)

theorem mem_union {a} {fs gt} : a ∈ union fs gt ↔ a ∈ fs ∨ a ∈ gt := by
  simp [union, mem_val_iff, ofList_val, mem_canon, List.mem_append, mem_eraseDups]

def Disjoint (fs gt : FSet) : Prop := ∀ {a}, a ∈ fs → a ∉ gt

private theorem eraseDups_eq_self {l : List UserIdF} (h : l.Nodup) : l.eraseDups = l := by
  induction l with
  | nil => rfl
  | cons a l ih =>
    rw [eraseDups_cons]
    have ha := (nodup_cons.mp h).left
    have ihl := (nodup_cons.mp h).right
    have hf : l.filter (fun b => !b == a) = l :=
      (filter_eq_self (p := fun b => !b == a)).mpr fun b hb => by
        simp [beq_iff_eq, Bool.not_eq]
        intro heq
        exact ha (heq ▸ hb)
    rw [hf]; congr 1; exact ih ihl

private theorem contains_false_of_mem_removeAll {xs ys : List UserIdF}
    (h : ∀ {a}, a ∈ ys → a ∉ xs) {a : UserIdF} (ha : a ∈ ys) : xs.contains a = false := by
  cases hx' : xs.contains a with
  | false => rfl
  | true =>
    have haX : a ∈ xs := by simpa [contains_eq_mem] using hx'
    exact absurd haX (h ha)

private theorem mem_removeAll_of_mem {xs ys : List UserIdF} {a : UserIdF}
    (h : a ∈ ys.removeAll xs) : a ∈ ys := by
  induction ys with
  | nil => simp at h
  | cons b ys ih =>
    by_cases hc : xs.contains b = false
    · rw [cons_removeAll, ite_eq_left hc] at h
      rcases List.mem_cons.mp h with heq | ht'
      · subst heq; exact mem_cons_self
      · exact mem_cons_of_mem _ (ih ht')
    · rw [cons_removeAll, ite_eq_right (by intro hfa; exact hc hfa)] at h
      exact mem_cons_of_mem _ (ih h)

private theorem nodup_removeAll (xs ys : List UserIdF) (nd : ys.Nodup) :
    (ys.removeAll xs).Nodup := by
  induction ys with
  | nil => simp
  | cons a ys ih =>
    rw [cons_removeAll]
    split
    · refine nodup_cons.mpr ⟨?_, ih (nodup_cons.mp nd).right⟩
      intro hm
      exact (nodup_cons.mp nd).left (mem_removeAll_of_mem hm)
    · exact ih (nodup_cons.mp nd).right

private theorem length_removeAll_eq_self {xs ys : List UserIdF}
    (h : ∀ {a}, a ∈ ys → a ∉ xs) : (ys.removeAll xs).length = ys.length := by
  induction ys with
  | nil => rfl
  | cons a ys ih =>
    have haX := h (show a ∈ a :: ys from mem_cons_self)
    have hc : xs.contains a = false := by
      cases hx' : xs.contains a with
      | false => rfl
      | true => exact absurd (by simpa [contains_eq_mem] using hx') haX
    rw [cons_removeAll, ite_eq_left hc, length_cons]
    congr 1
    exact ih fun ha' => h (by simp [ha'])

private theorem length_eraseDups_append_of_disjoint {xs ys : List UserIdF}
    (hdisj : ∀ {a}, a ∈ xs → a ∉ ys) (nx : xs.Nodup) (ny : ys.Nodup) :
    ((xs ++ ys).eraseDups).length = xs.length + ys.length := by
  rw [eraseDups_append, eraseDups_eq_self nx]
  have hsymm : ∀ {a}, a ∈ ys → a ∉ xs := fun ha hx => hdisj hx ha
  have hlen := length_removeAll_eq_self hsymm
  have nrm := nodup_removeAll xs ys ny
  rw [length_append, eraseDups_eq_self nrm, hlen]

theorem card_union_of_disjoint {fs gt : FSet} (hdisj : Disjoint fs gt) :
    (union fs gt).card = fs.card + gt.card := by
  rcases fs with ⟨vs, ns, _⟩
  rcases gt with ⟨vt, nt, _⟩
  dsimp [union, ofList, card, canon]
  rw [length_mergeSort]
  exact length_eraseDups_append_of_disjoint
    (fun {a} ha hb => hdisj (by simpa [mem_val_iff] using ha) (by simpa [mem_val_iff] using hb)) ns nt

end FSet

end Retention