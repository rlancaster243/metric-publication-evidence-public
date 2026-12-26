/-!
Bridge from legacy `String.splitOn` (byte-position `splitOnAux`) on a one-character separator
to `List.splitOn` on `String.toList`. Init only; no `decide` or `native_decide` tactic.
-/

namespace Retention.StringBridge

open String

/-- Total UTF-8 byte size of a character list. -/
def bsz : List Char → Nat
  | [] => 0
  | c :: cs => c.utf8Size + bsz cs

theorem bsz_append (l₁ l₂ : List Char) : bsz (l₁ ++ l₂) = bsz l₁ + bsz l₂ := by
  induction l₁ with
  | nil => simp [bsz]
  | cons c cs ih => simp [bsz, ih]; omega

theorem utf8ByteSize_ofList (l : List Char) : (String.ofList l).utf8ByteSize = bsz l := by
  induction l with
  | nil => simp [bsz]
  | cons c cs ih =>
    have h : String.ofList (c :: cs) = String.singleton c ++ String.ofList cs := by simp
    rw [h, String.utf8ByteSize_append, String.utf8ByteSize_singleton, ih]
    rfl

theorem utf8ByteSize_eq_bsz (s : String) : s.utf8ByteSize = bsz s.toList := by
  conv => lhs; rw [← String.ofList_toList (s := s)]
  exact utf8ByteSize_ofList _

theorem getAux_eq (pre rest : List Char) (c : Char) (i : Nat) :
    Pos.Raw.utf8GetAux (pre ++ c :: rest) ⟨i⟩ ⟨i + bsz pre⟩ = c := by
  induction pre generalizing i with
  | nil => simp [Pos.Raw.utf8GetAux, bsz]
  | cons d ds ih =>
    have hpos := Char.utf8Size_pos d
    have hne : (⟨i⟩ : Pos.Raw) ≠ ⟨i + bsz (d :: ds)⟩ := by
      intro h
      have := congrArg Pos.Raw.byteIdx h
      simp [bsz] at this
      omega
    simp only [List.cons_append, Pos.Raw.utf8GetAux, hne, ite_false]
    have := ih (i + d.utf8Size)
    simp only [bsz] at this ⊢
    rw [show i + (d.utf8Size + bsz ds) = i + d.utf8Size + bsz ds by omega]
    exact this

theorem get_eq (s : String) (pre rest : List Char) (c : Char)
    (h : s.toList = pre ++ c :: rest) :
    Pos.Raw.get s ⟨bsz pre⟩ = c := by
  have := getAux_eq pre rest c 0
  simp only [Nat.zero_add] at this
  simp only [Pos.Raw.get, h]
  exact this

theorem next_eq (s : String) (pre rest : List Char) (c : Char)
    (h : s.toList = pre ++ c :: rest) :
    Pos.Raw.next s ⟨bsz pre⟩ = ⟨bsz pre + c.utf8Size⟩ := by
  simp only [Pos.Raw.next, get_eq s pre rest c h]
  rfl

theorem atEnd_iff (s : String) (n : Nat) :
    Pos.Raw.atEnd s ⟨n⟩ = true ↔ bsz s.toList ≤ n := by
  simp [Pos.Raw.atEnd, utf8ByteSize_eq_bsz]

theorem go₂_eq (cur rest : List Char) (i : Nat) :
    Pos.Raw.extract.go₂ (cur ++ rest) ⟨i⟩ ⟨i + bsz cur⟩ = cur := by
  induction cur generalizing i with
  | nil =>
    cases rest with
    | nil => simp [Pos.Raw.extract.go₂]
    | cons d ds => simp [Pos.Raw.extract.go₂, bsz]
  | cons d ds ih =>
    have hpos := Char.utf8Size_pos d
    have hne : (⟨i⟩ : Pos.Raw) ≠ ⟨i + bsz (d :: ds)⟩ := by
      intro h
      have := congrArg Pos.Raw.byteIdx h
      simp [bsz] at this
      omega
    simp only [List.cons_append, Pos.Raw.extract.go₂, hne, ite_false]
    have := ih (i + d.utf8Size)
    simp only [bsz]
    rw [show i + (d.utf8Size + bsz ds) = i + d.utf8Size + bsz ds by omega]
    exact congrArg (d :: ·) this

theorem go₁_eq (done cur rest : List Char) (i e : Nat) (hne : cur ++ rest ≠ []) :
    Pos.Raw.extract.go₁ (done ++ cur ++ rest) ⟨i⟩ ⟨i + bsz done⟩ ⟨e⟩ =
      Pos.Raw.extract.go₂ (cur ++ rest) ⟨i + bsz done⟩ ⟨e⟩ := by
  induction done generalizing i with
  | nil =>
    obtain ⟨d, ds, hds⟩ : ∃ d ds, cur ++ rest = d :: ds := by
      cases h : cur ++ rest with
      | nil => exact absurd h hne
      | cons d ds => exact ⟨d, ds, rfl⟩
    simp only [List.nil_append, hds, Pos.Raw.extract.go₁, bsz, Nat.add_zero, ite_true]
  | cons d ds ih =>
    have hpos := Char.utf8Size_pos d
    have hne' : (⟨i⟩ : Pos.Raw) ≠ ⟨i + bsz (d :: ds)⟩ := by
      intro h
      have := congrArg Pos.Raw.byteIdx h
      simp [bsz] at this
      omega
    simp only [List.cons_append, List.append_assoc] at ih ⊢
    simp only [Pos.Raw.extract.go₁, hne', ite_false]
    have := ih (i + d.utf8Size)
    simp only [bsz]
    rw [show i + (d.utf8Size + bsz ds) = i + d.utf8Size + bsz ds by omega]
    exact this

theorem extract_eq (s : String) (done cur rest : List Char)
    (h : s.toList = done ++ cur ++ rest) :
    Pos.Raw.extract s ⟨bsz done⟩ ⟨bsz done + bsz cur⟩ = String.ofList cur := by
  cases cur with
  | nil => simp [Pos.Raw.extract, bsz]
  | cons d ds =>
    have hpos := Char.utf8Size_pos d
    have hlt : ¬ bsz done ≥ bsz done + bsz (d :: ds) := by simp [bsz]; omega
    simp only [Pos.Raw.extract, hlt, ite_false, h]
    have h1 := go₁_eq done (d :: ds) rest 0 (bsz done + bsz (d :: ds)) (by simp)
    simp only [Nat.zero_add] at h1
    have h2 := go₂_eq (d :: ds) rest (bsz done)
    exact congrArg String.ofList (h1.trans h2)

theorem splitOnAux_single (s : String) (c : Char) :
    ∀ (rest done cur : List Char) (r : List String), s.toList = done ++ cur ++ rest →
      String.splitOnAux s (String.singleton c) ⟨bsz done⟩ ⟨bsz done + bsz cur⟩ 0 r =
        r.reverse ++ (List.splitOnPPrepend (· == c) rest cur.reverse).map String.ofList := by
  intro rest
  induction rest with
  | nil =>
    intro done cur r h
    have hend : Pos.Raw.atEnd s ⟨bsz done + bsz cur⟩ = true := by
      rw [atEnd_iff, h]; simp [bsz_append]
    rw [String.splitOnAux]
    simp only [hend, ↓reduceIte]
    rw [extract_eq s done cur [] h]
    simp
  | cons x rest ih =>
    intro done cur r h
    have hpos := Char.utf8Size_pos x
    have hsep : (String.singleton c).toList = [] ++ c :: [] := by simp
    have hend : Pos.Raw.atEnd s ⟨bsz done + bsz cur⟩ = false := by
      rw [Bool.eq_false_iff]
      intro he
      rw [atEnd_iff, h] at he
      simp [bsz_append, bsz] at he
      omega
    have h' : s.toList = (done ++ cur) ++ x :: rest := by simp [h]
    have hget : Pos.Raw.get s ⟨bsz done + bsz cur⟩ = x := by
      have := get_eq s (done ++ cur) rest x h'
      rwa [bsz_append] at this
    have hnext : Pos.Raw.next s ⟨bsz done + bsz cur⟩ = ⟨bsz done + bsz cur + x.utf8Size⟩ := by
      have := next_eq s (done ++ cur) rest x h'
      rwa [bsz_append] at this
    have hgetsep : Pos.Raw.get (String.singleton c) 0 = c := get_eq _ [] [] c hsep
    have hnextsep : Pos.Raw.next (String.singleton c) 0 = ⟨c.utf8Size⟩ := by
      have := next_eq _ [] [] c hsep
      simpa [bsz] using this
    have hendsep : Pos.Raw.atEnd (String.singleton c) ⟨c.utf8Size⟩ = true := by
      rw [atEnd_iff]; simp [bsz]
    rw [String.splitOnAux]
    simp only [hend, Bool.false_eq_true, ↓reduceIte]
    rw [hget, hgetsep]
    by_cases hx : x = c
    · subst hx
      simp only [beq_self_eq_true, ↓reduceIte, hnext, hnextsep, hendsep]
      have hun : (⟨bsz done + bsz cur + x.utf8Size⟩ : Pos.Raw).unoffsetBy ⟨x.utf8Size⟩ =
          ⟨bsz done + bsz cur⟩ := by simp [Pos.Raw.unoffsetBy]
      rw [hun, extract_eq s done cur (x :: rest) h]
      have hih := ih (done ++ cur ++ [x]) [] (String.ofList cur :: r) (by simp [h])
      have hb : bsz (done ++ cur ++ [x]) = bsz done + bsz cur + x.utf8Size := by
        simp [bsz_append, bsz]; omega
      simp only [hb, bsz, Nat.add_zero] at hih
      rw [hih, List.splitOnPPrepend_cons_pos (by simp)]
      simp
    · have hxc : (x == c) = false := by simpa using hx
      simp only [hxc, Bool.false_eq_true, ↓reduceIte]
      have hun : (⟨bsz done + bsz cur⟩ : Pos.Raw).unoffsetBy 0 = ⟨bsz done + bsz cur⟩ := by
        simp [Pos.Raw.unoffsetBy]
      rw [hun, hnext]
      have hih := ih done (cur ++ [x]) r (by simp [h])
      have hb : bsz (cur ++ [x]) = bsz cur + x.utf8Size := by simp [bsz_append, bsz]
      rw [hb, ← Nat.add_assoc] at hih
      rw [hih, List.splitOnPPrepend_cons_neg (p := fun y => y == c) hxc]
      simp

/-- Legacy `String.splitOn` on a one-character separator agrees with `List.splitOn` on chars. -/
theorem splitOn_singleton (s : String) (c : Char) :
    s.splitOn (String.singleton c) = (s.toList.splitOn c).map String.ofList := by
  have hne : (String.singleton c == "") = false := by
    cases h : (String.singleton c == "")
    · rfl
    · have := congrArg String.toList (beq_iff_eq.mp h); simp at this
  have := splitOnAux_single s c s.toList [] [] [] (by simp)
  simp only [bsz, Nat.add_zero] at this
  simp only [String.splitOn, hne]
  rw [List.splitOn_eq_splitOnP, List.splitOnP_eq_splitOnPPrepend]
  exact this

theorem dropWhile_eq_nil_iff (p : Char → Bool) (l : List Char) :
    l.dropWhile p = [] ↔ ∀ x ∈ l, p x = true := by
  induction l with
  | nil => simp
  | cons a t ih => cases h : p a <;> simp [List.dropWhile, h, ih]

theorem forall_mem_dropWhile_iff (p : Char → Bool) (l : List Char) :
    (∀ x ∈ l.dropWhile p, p x = true) ↔ ∀ x ∈ l, p x = true := by
  induction l with
  | nil => simp
  | cons a t ih => cases h : p a <;> simp [List.dropWhile, h, ih]

/-- A character other than the separator lies in some piece of `List.splitOn`. -/
theorem exists_mem_splitOn (c ch : Char) (hch : ch ≠ c) :
    ∀ xs : List Char, ch ∈ xs → ∃ l ∈ xs.splitOn c, ch ∈ l := by
  intro xs
  induction xs with
  | nil => simp
  | cons x xs ih =>
    intro hmem
    rw [List.splitOn_cons_eq_ite_modifyHead]
    obtain ⟨h, t, ht⟩ := List.exists_cons_of_ne_nil (List.splitOn_ne_nil c xs)
    by_cases hx : x = c
    · subst hx
      have hmem' : ch ∈ xs := by
        rcases List.mem_cons.mp hmem with h' | h'
        · exact absurd h' hch
        · exact h'
      obtain ⟨l, hl, hcl⟩ := ih hmem'
      exact ⟨l, by simp [hl], hcl⟩
    · have hxc : (x == c) = false := by simpa using hx
      simp only [hxc, Bool.false_eq_true, ↓reduceIte, ht, List.modifyHead_cons]
      rcases List.mem_cons.mp hmem with h' | h'
      · exact ⟨x :: h, by simp, by simp [h']⟩
      · obtain ⟨l, hl, hcl⟩ := ih h'
        rw [ht] at hl
        rcases List.mem_cons.mp hl with h'' | h''
        · exact ⟨x :: h, by simp, by simp [← h'', hcl]⟩
        · exact ⟨l, by simp [h''], hcl⟩

theorem splitOn_newline (s : String) :
    s.splitOn "\n" = (s.toList.splitOn '\n').map String.ofList := by
  simpa using splitOn_singleton s '\n'

theorem splitOn_newline_append (l1 l2 : String) :
    (l1 ++ "\n" ++ l2).splitOn "\n" = l1.splitOn "\n" ++ l2.splitOn "\n" := by
  rw [splitOn_newline, splitOn_newline l1, splitOn_newline l2, ← List.map_append,
    ← List.splitOn_append_cons_self]
  simp [String.toList_append]

end Retention.StringBridge
