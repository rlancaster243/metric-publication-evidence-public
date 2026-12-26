> **Historical status.** This file is a pre-execution proposal. The verified Lean 4 proofs in [`../Retention/Spec.lean`](../Retention/Spec.lean) and [`../Retention/Exec.lean`](../Retention/Exec.lean) supersede it. The `ci` workflow checks those proofs in CI. See [`../README.md`](../README.md).

# Targeted fixes: concept paper and experiment protocol

Status: proposal, December 3, 2026. Nothing here has been run. Applies to `agentic-analytics-concept-paper.md` (the paper) and `grokbot-experiment-protocol.md` (the protocol). Numbers in B3 were computed with `power_check.py` (stdlib Python, same folder). Lean sketches in Part A have not been compiled; no Lean toolchain is installed on this box.

Format of each fix: **Defect**, **Change**, **Information added** (the failure it can now reveal), **Check**.

---

## Part A. Theorem fixes

### Baseline

The paper's theorem is R = C ∩ E, hence R ⊆ C and 0 ≤ |R|/|C| ≤ 1 for finite nonempty C. It holds for every C and E, so no implementation can falsify it. It passes on the Ana/Bo/Cy swap (retained {Ana, Cy} against the correct {Ana, Bo}: counts equal, both sets inside C). It changes no publish decision. Score: about 7/10 as a teaching example, about 2/10 as evidence.

### A1. Pin the endpoint

**Defect.** "After activation and at or before its seventh-day anniversary" fixes neither the timestamp precision, nor the meaning of "seventh-day anniversary" (24-hour elapsed time or calendar date), nor the handling of a tie at activation, nor null or invalid timestamps. The day-7 fault cannot be scored without a ruling on each.

**Change.** Adopt this contract, to be signed off by the metric owner:

1. Type: every timestamp is a signed 64-bit integer count of microseconds since 1970-01-01T00:00:00 UTC. Source values with an offset are converted to UTC before ingest. Source values finer than 1 µs are rejected as invalid (no silent rounding). Source values coarser than 1 µs are scaled exactly.
2. Window length: W = 7 × 86,400 × 1,000,000 = 604,800,000,000 µs. Fixed elapsed time; no calendar or DST arithmetic. Leap seconds are not modelled (POSIX time).
3. Membership: a return at time t counts for a user with activation a iff `a < t ∧ t ≤ a + W`. Strictly after activation; inclusive at a + W.
4. Tie: a return with t = a does not count. A return with t < a does not count. a + 1 µs counts. a + W counts. a + W + 1 µs does not.
5. Null return timestamp: the row is excluded from E and counted in a reported `null_return_rows` figure. Nulls never create membership.
6. Null activation timestamp: the user is not in C and is counted in `null_activation_users`.
7. Invalid timestamp (unparseable, sub-µs precision, outside [1970-01-01, 2100-01-01) UTC): the row goes to quarantine. A non-empty quarantine is a mandatory finding that forces hold or escalate, because silently dropping a row can change membership.
8. Follow-up completeness: for every u in C, the frozen snapshot's high-water mark ≥ a_u + W (inclusive). Otherwise hold.
9. First activation: a_u is the minimum activation timestamp per user. Duplicate activation rows do not change a_u.

**Information added.** It turns the endpoint fault into a decidable fixture. It also exposes three SQL defects the current wording cannot: `<` versus `<=` at +W, `>=` versus `>` at activation, and `DATE`-granularity truncation, which moves boundary events by up to a day.

**Check.** Fixture set `boundary`, one user per row, with a = 2026-01-01T00:00:00Z:

| return t | expected |
|---|---|
| a − 1 µs | not counted |
| a | not counted |
| a + 1 µs | counted |
| a + W − 1 µs | counted |
| a + W | counted |
| a + W + 1 µs | not counted |
| null | not counted, `null_return_rows` = 1 |
| malformed string | quarantine, release holds |

Run on the candidate SQL, the oracle and (after A3) the Lean executable. All three must agree row for row.

### A2. Replace the trivial theorem with informative candidates

**Defect.** R ⊆ C is true of any set intersection.

**Change.** Replace it with three theorems about the retention function itself, each of which a plausible implementation could violate. Shared definitions (mathematical notation first, then Lean 4):

- U is a set of user ids. T = ℤ (microseconds, UTC). W = 604,800,000,000.
- Activation map `a : U → T`, defined on the cohort.
- An event row is a pair (u, τ) with u ∈ U and τ ∈ T ∪ {⊥} (⊥ = null). An event log L is a finite list of rows and may repeat rows.
- count(a₀, t) ⇔ a₀ < t ∧ t ≤ a₀ + W.
- ret(a, C, L) = { u ∈ C | ∃ t. (u, some t) ∈ L ∧ count(a(u), t) }. This is the specification R.

```lean
-- Sketch, not yet compiled. Lean 4 + Mathlib (Finset).
import Mathlib.Data.Finset.Basic
import Mathlib.Data.Finset.Card

abbrev UserId := Nat
abbrev Tick   := Int                       -- microseconds since Unix epoch, UTC
def W : Int := 7 * 86400 * 1000000         -- 604_800_000_000

abbrev Row := UserId × Option Tick         -- none = null timestamp

def counts (a0 t : Tick) : Prop := a0 < t ∧ t ≤ a0 + W

open Classical in
noncomputable def ret (a : UserId → Tick) (C : Finset UserId) (L : List Row) : Finset UserId :=
  C.filter (fun u => ∃ t, (u, some t) ∈ L ∧ counts (a u) t)
```

**(a) Dedup invariance.**

Statement. For every a, C and event logs L, L′: if L and L′ contain the same rows (∀ x, x ∈ L ↔ x ∈ L′), then ret(a, C, L) = ret(a, C, L′). In particular, duplicating, deleting duplicates of, or reordering rows changes neither R nor |R|.

```lean
theorem ret_dedup_invariant (a : UserId → Tick) (C : Finset UserId) (L L' : List Row)
    (h : ∀ x, x ∈ L ↔ x ∈ L') : ret a C L = ret a C L' := by
  sorry -- TODO(Abacus): unfold ret, Finset.filter_congr, rewrite membership with h
```

Information added. It targets the duplicate-inflation fault. An implementation that counts rows (`COUNT(*)`, `SUM(1)`, a join that fans out) instead of distinct users breaks it, and so does one that keeps a user only when they have ≥ 2 rows. The theorem is a property of the specification; its force on the SQL comes from the metamorphic test below.

Check. Metamorphic test on every fixture: build L′ by duplicating each row k ∈ {1, 2, 5} times and by shuffling; run the SQL on L and L′; the retained id sets and counts must be identical. Negative control: a SQL variant using `COUNT(*)` must fail it.

**(b) Cohort-merge stability (additivity over a disjoint partition).**

Statement. Let τ be an activation-time cut and C₁ = {u ∈ C | a(u) < τ}, C₂ = {u ∈ C | τ ≤ a(u)}. Then C = C₁ ⊔ C₂, R(C) = R(C₁) ⊔ R(C₂), and |R(C)| = |R(C₁)| + |R(C₂)|. The window of each user stays anchored to a(u), never to τ or to the enrollment period start. The rate is not additive; it is the weighted mean rate(C) = (|R₁| + |R₂|) / (|C₁| + |C₂|), and the paper should say so.

```lean
theorem ret_partition (a : UserId → Tick) (C : Finset UserId) (L : List Row) (τ : Tick) :
    let C1 := C.filter (fun u => a u < τ)
    let C2 := C.filter (fun u => ¬ a u < τ)
    ret a C L = ret a C1 L ∪ ret a C2 L
      ∧ Disjoint (ret a C1 L) (ret a C2 L)
      ∧ (ret a C L).card = (ret a C1 L).card + (ret a C2 L).card := by
  sorry -- TODO(Abacus): Finset.filter_union_filter_neg_eq, filter_filter, card_union_of_disjoint

-- Anchoring corollary: shifting one user's activation and returns by the same δ keeps their membership.
theorem counts_shift (a0 t δ : Tick) : counts (a0 + δ) (t + δ) ↔ counts a0 t := by
  sorry -- TODO(Abacus): unfold counts; omega
```

Information added. It targets double counting (a user appearing in two period slices), dropped users at the cut, and window-anchoring bugs (window measured from τ or from the period start instead of from a(u)). A query that anchors to the period start passes `ret_dedup_invariant` but fails `ret_partition`, which separates (b) from (a).

Check. Metamorphic test: choose τ at three points per fixture (including exactly at one user's activation, which exercises the `<` / `≥` split). Run the SQL on C, C₁ and C₂. Require R(C₁) ∩ R(C₂) = ∅, R(C₁) ∪ R(C₂) = R(C) and the count identity. Negative control: a SQL variant that anchors the window to the cut time must fail. Also run the shift check by translating one user's rows by δ = 3 days.

Scope note, stated plainly. At the specification level (a) and (b) are short proofs, because `ret` is a per-user filter. Their evidential value comes from forcing the implementation to satisfy them as executable properties (A3), not from proof difficulty. The paper should not present them as deep.

**(c) Boundary exactness and monotonicity.**

Statement. For all a₀: count(a₀, a₀ + W) holds; count(a₀, a₀ + W + 1) fails; count(a₀, a₀) fails; and count is downward-closed on (a₀, a₀ + W]: if count(a₀, t) and a₀ < t′ ≤ t then count(a₀, t′). At the user level: a user whose only return is at a₀ + W is in R; at a₀ + W + 1 they are not.

```lean
theorem counts_at_end   (a0 : Tick) : counts a0 (a0 + W)     := by sorry -- TODO: unfold; omega (W > 0)
theorem not_counts_past (a0 : Tick) : ¬ counts a0 (a0 + W + 1) := by sorry -- TODO: omega
theorem not_counts_tie  (a0 : Tick) : ¬ counts a0 a0           := by sorry -- TODO: omega
theorem counts_down_closed (a0 t t' : Tick) (h : counts a0 t) (h1 : a0 < t') (h2 : t' ≤ t) :
    counts a0 t' := by sorry -- TODO: omega

theorem ret_boundary (a : UserId → Tick) (u : UserId) :
    u ∈ ret a {u} [(u, some (a u + W))] ∧ u ∉ ret a {u} [(u, some (a u + W + 1))] := by
  sorry -- TODO: simp [ret]; use counts_at_end / not_counts_past
```

Information added. It targets the endpoint fault, including off-by-one and unit errors (days versus microseconds, `DATE` truncation). `W > 0` and the constants are explicit, so a wrong constant such as 6 days or 7 × 86,400 × 1,000 (ms) is caught.

Check. The `boundary` fixture table in A1, run on SQL, oracle and Lean executable.

**Proof-integrity requirement for A2.** The final proofs must contain no `sorry` and no axiom that asserts the conclusion. Every `sorry` above is a placeholder for the sketch only. Section A4 states the checks.

**Candidate theorem that may be false as written.** `ret_partition` as stated assumes a is a total function with one value per user. If activation rows can repeat with different times, "first activation" must be defined as a minimum (A1 item 9) and the theorem restated over `a u = min`. If the user ids in the activation table and the event table use different key spaces, (a) and (b) say nothing about the join. Both limits should be recorded in the paper.

### A3. Executable Lean implementation, spec-match proof, differential test

**Defect.** Even (a) through (c) constrain only the specification. Nothing ties them to the SQL.

**Change.**

1. Write `retExec` in Lean as a program, structured differently from the specification so the match proof is not a renaming. Suggested form: one pass over L that inserts into a set every user whose row satisfies `counts`, then filter C by membership.

```lean
def countsB (a0 t : Tick) : Bool := decide (a0 < t) && decide (t ≤ a0 + W)

def retExec (a : UserId → Tick) (C : List UserId) (L : List Row) : List UserId :=
  let hits : List UserId := L.foldl (fun acc r =>
    match r.2 with
    | some t => if countsB (a r.1) t then r.1 :: acc else acc
    | none   => acc) []
  (C.eraseDups).filter (fun u => hits.contains u)

theorem retExec_eq_ret (a : UserId → Tick) (C : List UserId) (L : List Row) :
    (retExec a C L).toFinset = ret a C.toFinset L := by
  sorry -- TODO(Abacus): foldl invariant: u ∈ hits ↔ ∃ t, (u, some t) ∈ L ∧ counts (a u) t
```

   A `List` accumulator is used so the proof avoids hash-set lemmas; a `Std.HashSet` version may be added later for speed.

2. Compile `retExec` into a command-line program that reads a fixture (users, activations, events as CSV with integer µs timestamps) and prints the sorted retained user ids.
3. Differential test. For every fixture in the pilot, run the candidate SQL and the Lean program on identical input. Compare **identity sets**, not counts. Any difference blocks the release. The report names the fixture, the symmetric difference and the two receipts.

**Why a proven reference localizes the fault to the SQL side.** `retExec_eq_ret` establishes that the executable computes the specification for all inputs, so a disagreement cannot be an error in the Lean program's logic. What remains is the SQL, the harness (CSV parsing, timestamp conversion) or the specification itself. The harness is small and can be checked by the `boundary` fixtures, which both programs also pass through. A specification error is the metric owner's question and is outside any proof (A4). With an unproven second implementation, a mismatch is symmetric and says only that one of two programs is wrong.

**Information added.** It reaches the Ana/Bo/Cy swap, which no theorem about R ⊆ C can: the SQL returns {Ana, Cy}, the Lean program returns {Ana, Bo}, and the release holds. It also exercises duplicates and endpoints on every fixture, not just the hand-picked ones.

**Check.** (i) `retExec_eq_ret` compiles per A4. (ii) The three negative controls, `COUNT(*)` counting, window anchored to the cut, and `<` at the end, each produce a mismatch on at least one fixture. (iii) On the unmodified correct SQL, zero mismatches across all fixtures. If a differential run disagrees with the protocol's independent oracle on any fixture, resolve that before the freeze, since it means one of the two references is wrong.

Trusted base, to be listed in the paper: the Lean kernel and compiler, the specification text, the fixture parser, and the identity of the compiled binary (record its hash in the receipt).

### A4. Credit integrity, and the projected score path

**Defect.** Proof hygiene is being counted as evidence.

**Change.** Treat these as an integrity ledger, separate from the evidential score:

- `lake build` succeeds with no errors and no `sorry` warnings.
- `grep -rn "sorry" ` over the project returns nothing.
- `#print axioms` on each final theorem lists only the standard set (`propext`, `Classical.choice`, `Quot.sound`) or fewer. No user `axiom` declarations exist anywhere in the project.
- The comparator check named in the existing plan is run on the final statements, so the proven statements match the frozen statements. Its exact invocation is to be recorded; I have not verified it.
- Record `lean --version`, `lake --version`, the Mathlib revision and the file hashes.

These make a proof trustworthy. They do not make it say more.

Projected evidential score, with the step that moves it:

| State | Score /10 | Reason |
|---|---|---|
| As planned: compile `R ⊆ C`, integrity checks | about 2 | True by construction; checked tautology adds no information |
| + `retExec` and `retExec_eq_ret` | about 4 | The proof now covers a program that can be wrong (off-by-one, duplicates) |
| + differential test against the SQL on every fixture | about 6 | First step that can change a publish decision; the proof localizes a mismatch to the SQL |
| + (a), (b), (c) as executable properties | about 7 | The properties can fail for plausible implementations and target the duplicate, anchoring and endpoint faults |

**Cap.** About 7, because no proof establishes that the business definition (who is eligible, what counts as a return, 24-hour versus calendar day) is the right one. The metric owner must sign off on it. The paper already says this; the score path makes the limit explicit.

---

## Part B. Experiment fixes

Pilot recap used below: 24 instances = 8 templates × 3 seeds. Clean: 2 templates, 6 instances. Defective: 6 single-fault templates, 18 instances. Numeric faults (identity swap, duplicates, endpoint): 9 instances. Process faults (coverage, stale approval, missing receipt): 9 instances.

### B1. Identical raw artifacts across all arms

**Defect.** Process faults are blockers by definition and B's checks are built to catch them. If A's reviewer cannot see the manifests, receipts and approval records that B's checks read, A-versus-B on those faults is decided by the design.

**Change.** Build one artifact bundle per case: candidate query and hash, snapshot id, source-coverage manifest, execution receipt or its absence, approval record with the candidate hash it approved, and the result. Every arm receives the same bundle, byte for byte. The arms differ only in procedure and tooling. Record the SHA-256 of the bundle per case in the run manifest.

**Information added.** The A-versus-B difference on process faults then measures what executable checks add (speed, reliability under a time limit), not access to evidence.

**Check.** A script computes the bundle hash seen by each arm and fails the run if any case's hashes differ. Reviewers' prompts and filenames are also diffed for arm-specific content other than the intended arm instructions.

### B2. Separate numeric and process faults, with predictions frozen first

**Defect.** One pooled error rate hides where each arm's signal is.

**Change.** Report two strata plus the clean controls, with predictions written into the manifest before any run. Proposed predictions (Russell to confirm or replace before freezing):

| Stratum | Instances | Arm A | Arm B | Arm C | Arm D |
|---|---|---|---|---|---|
| Numeric (swap, duplicates, endpoint) | 9 | catches 8 or 9 of 9 | same as A | same as B | same as B |
| Process (coverage, approval, receipt) | 9 | 6 to 9 of 9, limited by the time window | 9 of 9 | same as B | same as B |
| Clean controls | 6 | 0 false holds | 0 false holds | 0 to 1 | 0 to 2 |

Primary comparison: A versus B on the numeric stratum, predicted tie. Secondary: A versus B on the process stratum, predicted B ≥ A, read as a speed and reliability effect under the budget (B1). All other contrasts are exploratory and labelled so.

**Information added.** A tie on numeric and a gap on process would credit the release checks and not the numeric tooling; a gap on numeric would contradict the paper's own caveat that reconciliation may catch nearly every numerical fault.

**Check.** The manifest hash containing the table is recorded before the first run; the results table cites it.

### B3. Power, stated before the run

**Defect.** The paper and protocol give no statement of what the pilot can detect.

**Computed values** (`power_check.py`, exact, stdlib only):

- One false hold among the 6 clean instances moves the false-hold rate by 1/6 = 16.7 points.
- With 0 of 6 false holds, the exact one-sided 95% upper bound is 1 − 0.05^(1/6) = **0.3930** (39.3%). The two-sided 95% Clopper-Pearson upper bound is 1 − 0.025^(1/6) = **0.4593** (45.9%). If the true false-hold rate were 10%, the chance of seeing 0 of 6 is 0.9^6 = 0.531, so the observation is uninformative.
- Exact McNemar (two-sided, binomial with p = 0.5 on discordant pairs): all discordant pairs in one direction gives p = 0.0625 at 5 pairs and **p = 0.03125 at 6 pairs**. Six is the minimum for p < 0.05. Mixed-direction cases: 8 versus 1 gives p = 0.0391; 7 versus 1 gives 0.0703; 10 versus 2 gives 0.0386; 9 versus 2 gives 0.0654.
- Template clustering: seeds of one template are not independent. At template level there are 6 defective templates, so six of six would have to flip in the same direction to reach p = 0.03125; five of six gives p = 0.0625. Within a 9-instance stratum there are 3 templates, and the smallest achievable two-sided p is 2 × (1/2)³ = 0.25. **No stratum-level paired test in this pilot can reach significance at template level.**
- False-hold bound at 10%: with 0 false holds, the one-sided 95% upper bound drops below 10% at **29** clean instances (two-sided: **36**). Allowing one false hold needs 46 (one-sided) or 54 (two-sided); two false holds needs 61 or 70. Formula for k = 0: n ≥ ln(0.05) / ln(0.90) = 28.4, so 29.

**Change.**

1. Pre-register that the pilot can detect only large paired effects and cannot bound the false-hold rate below about 39%.
2. Pre-register the interpretation rule: a non-significant or null result means **"cannot tell,"** not "no difference." "No difference" may be claimed only for an equivalence margin chosen in advance and shown by an interval that fits inside it, which this size cannot do.
3. Report instance-level counts and template-level counts side by side; the template level is the conservative one.
4. For a replication aimed at a 10% false-hold bound: at least 29 clean instances that are template-independent (so 29 clean templates with one seed each is the conservative design). A cheaper compromise is at least 15 clean templates × 2 seeds = 30 instances, reported with both bounds; at template level, 0 of 15 gives a one-sided upper bound of 1 − 0.05^(1/15) = 18.2%, so it does not reach 10%. To reach the same bound at template level, 29 templates are needed. Defective templates should also increase beyond 6: at template level, significance needs at least 6 discordant templates in one direction, so fewer than 6 defective templates can never reach p < 0.05.

**Information added.** It stops a quiet pilot from being read as evidence of equivalence, and sets the size at which the false-hold claim would mean something.

**Check.** Re-run `python3 power_check.py`; the figures above must reproduce exactly. The pre-registration entry cites the file hash.

### B4. Make the review budget bind

**Defect.** With one fault per case and a short evidence list, five minutes suffices to read everything. Ranking (Arm C) then cannot matter, and a tie would be uninformative.

**Change.**

1. Add distractor evidence items per case: plausible, irrelevant or low-value items (passing checks on unrelated columns, benign warnings, large logs). Target a full-read cost of about 3 times the review budget. Distractors must carry no label-revealing wording and must be generated by a procedure fixed before the run.
2. Place the diagnostic evidence at a seeded random position in the optional tier. For ranking to have any effect, the diagnosing item must sit in the optional tier in at least the numeric-fault cases. Process faults produce mandatory findings in B, which bypass ranking by design (protocol step 6).
3. Log, per case and arm, whether the budget bound (the evidence full-read cost exceeded the budget) and the rank position of the diagnostic item under the fixed-severity order and under the ranker. The binding rate is binding cases divided by all cases.
4. Pre-register a threshold (proposed: binding rate ≥ 50% in the cases where the diagnostic item is optional). If it is not met, Arm C is **marked untested**, and the paper states that ranking was not tested.

**Information added.** It lets Arm C's effect show up as recall of the diagnostic item at the budget (a quantity it could fail to improve), and distinguishes "ranking does nothing" from "ranking never mattered."

**Check.** The binding-rate table is produced before unblinding and checked against the threshold.

### B5. Name the reviewer model; separate model families; convert time to a budget

**Defect.** If an LLM reviewer shares a family with Jev (Arm C) or the Arm D model, their errors correlate. "Five minutes" has no equivalent for a simulated reviewer.

**Change.**

1. If review is simulated, record the reviewer model id and version, temperature, seed, system prompt hash and tool list in the manifest. Label every simulated decision as simulated.
2. Choose a reviewer from a family different from both the Arm C ranker and the Arm D reasoning model. If that is impossible, report the shared family as a confound and run a sensitivity pass on a case subset with a second reviewer family.
3. Convert the window into a step and token budget stated in advance. Proposed derivation, for Russell to confirm: 5 minutes × 200 words per minute for technical text ≈ 1,000 words ≈ 1,350 tokens of evidence read (at about 1.35 tokens per word), plus a cap of 8 inspection steps. The same cap applies to every arm and counts towards the B4 full-read multiple.
4. At the cap, an unresolved case is no publication, reported separately (protocol step 8).

**Information added.** Separates the effect of the added mechanism from the effect of one model family's habits.

**Check.** Manifest fields present and hashed; a script confirms no reviewer model id equals an Arm C or D model id or shares its family string.

### B6. Credit TLC in the design-time ledger

**Defect.** The protocol could be read as crediting TLC with fewer stale-approval publications.

**Change.** State in the protocol and paper: Arm B's release-identity check catches the same stale-approval cases, so TLC adds **no runtime delta** in this pilot. Credit TLC in the setup-effort ledger, with three pieces of evidence: (1) the guard holds under TLC for the finite configuration; (2) with version binding removed, the negative control produces a counterexample (stale v1 approval releasing v2) that TLC returns; (3) the replay of that sequence against the executable release code behaves as the model predicts. Record TLC and Java versions, the configuration bounds and the output.

**Information added.** The negative control shows the model can fail; the replay ties it to the implementation. Without these, a passing TLC run says only that the model satisfies itself.

**Check.** The ledger lists the three items with file hashes. The pilot's error-rate tables contain no TLC column.

### B7. Shared authorship of oracle, generator and faults

**Defect.** One designer built the generator, oracle and fault set, so all three can share blind spots, and the pilot cannot reveal faults the designer did not think of.

**Change.** Keep the protocol's replication on a new metric with independently designed faults (protocol step 10), and make it a precondition for any claim beyond this pilot. Now, if possible, have a second author write or review the oracle against the metric contract without seeing the candidate SQL or the fault list, and reconcile disagreements before the freeze. Record who authored each component.

**Information added.** A second author's oracle can disagree with the first on boundary and null handling, which is where blind spots concentrate.

**Check.** Authorship table in the manifest; count of oracle disagreements found and how each was resolved.

### B8. Where the Lean differential reference goes

**Decision.** Add it as an **optional Arm B+** (Arm B plus the differential test of A3), and keep it **out of the oracle**.

**Reason.** The oracle supplies truth for scoring. If the Lean executable is part of it, the arm under test and the scoring standard share a source, and any specification misreading in the Lean program becomes "truth." The protocol's independently written per-user reference remains the oracle.

**Change.** B+ changes nothing else relative to B: same bundle (B1), same budget (B5). A differential mismatch is a mandatory finding that blocks release. Predictions, to be frozen with B2: B+ equals B on the numeric stratum when A's reconciliation already catches the fault, with possible savings in review time; B+ equals B on the process stratum because the differential test does not examine coverage, approval or receipts. Before the freeze, require the Lean executable and the oracle to agree on every fixture; any disagreement is a bug in one of them.

**Information added.** B+ versus B tests whether a proven reference adds decisions or only time savings, and the separate-oracle design keeps its errors out of the scoring standard.

**Check.** Arm B+ appears as its own column; a script confirms the oracle code imports nothing from the Lean project.

---

## Brief for Abacus Bot (theorem tightening)

**To:** Abacus Bot. **Origin:** Russell Lancaster's request, relayed by Grok Bot. **Task:** tighten the retention theorem in Part A of this document. **Method:** the Neon model at high effort, in the `abacusai` CLI.

**Context.** The current theorem is R = C ∩ E, hence 0 ≤ |R|/|C| ≤ 1. It is true by construction and changes no publish decision. Part A replaces it with informative theorems (A2), pins the endpoint (A1), and adds an executable reference with a spec-match proof (A3). Read Part A of `/workspace/research-brief/targeted-fixes.md` first. The sketches there are uncompiled and may contain errors.

**Instructions.**

1. Model: use the Neon model at high effort in the `abacusai` CLI. Choose it with the CLI's model selector (`--model` or `/model`). If Neon or a high-effort setting is not available, stop and report what is offered; do not substitute another model.
2. Workspace: write Lean 4 under a scratch folder on the box, `/workspace/lean-retention-scratch/`. Create a Lake project there. Do not write outside that folder except for the report.
3. Data: synthetic definitions only. Do not read, request or use proprietary or employer data, any production system, or any account credential.
4. Spend: no paid spend beyond Russell's Abacus Pro plan. Install nothing that costs money. Do not use any other paid API.
5. Contract: use the A1 definitions: signed integer microsecond UTC timestamps, W = 604,800,000,000, `a < t ∧ t ≤ a + W`, null rows excluded.
6. Deliverables in Lean:
   - the definitions (`Tick`, `W`, `counts`, `ret`);
   - theorems (a) `ret_dedup_invariant`, (b) `ret_partition` and `counts_shift`, (c) `counts_at_end`, `not_counts_past`, `not_counts_tie`, `counts_down_closed`, `ret_boundary`;
   - `retExec` and `retExec_eq_ret` (A3), with `retExec` structured as a single pass over the event list so the proof is not a renaming;
   - a small command-line `main` that reads a CSV fixture of users, activations and events and prints the sorted retained user ids;
   - the `boundary` fixture from A1 and its expected output.
7. Proof standard: the final files contain no `sorry`, no `admit`, and no `axiom` declaration. `#print axioms` for each theorem may list only `propext`, `Classical.choice` and `Quot.sound`. `lake build` must succeed. Do not weaken a statement to make it provable without saying so.
8. Candidate falsity: if any statement is false or unprovable as written, say which one, give a counterexample or the obstruction, and propose the corrected statement. Examine in particular `ret_partition` when activation is not a single total value per user, and the handling of null rows.
9. Do not contact any other agent or send any message. Do not run any pilot or experiment.

**Report back** in a single file `/workspace/lean-retention-scratch/REPORT.md` and a short chat summary. It must contain:

- the final theorem statements, verbatim from the Lean source;
- proof status per theorem: compiles (yes/no), `sorry` count, and the `#print axioms` output;
- `lean --version`, `lake --version`, the Mathlib revision, and the SHA-256 of each source file;
- any statement you believe is false or unprovable as written, with the evidence;
- the `boundary` fixture output from the compiled program;
- anything you could not do and why.

---

*Sources [1–4] cited in the paper are unverified pending Verification Engineer.*
