> **Historical status.** This v2 protocol is the pre-execution synthetic-pilot specification for `47` cases. The executed real-data Runs `14b-v2`–`17` records supersede it. See [`../README.md`](../README.md) and [`PROFESSOR-RUN14B-TO-RUN17-SYNTHESIS.md`](PROFESSOR-RUN14B-TO-RUN17-SYNTHESIS.md).

# Testing the evidence for publishing an agent-generated metric — protocol v2

Grokbot experiment protocol · revision 2.10 · December 4, 2026 · **Draft for freeze. Nothing in this document has been run.**
Supersedes `grokbot-experiment-protocol.md` (v1). Companion documents: `agentic-analytics-concept-paper.md`, `targeted-fixes.md` (Parts A and B are the source of the changes), `power_check.py`, and the Lean report `REPORT.md`. Read-only context: private repository `rlancaster243/metric-publication-evidence` (main was `086352ec`; draft PR #1 was reported at `1b5dcb9b`).

**How to read the change marks.** Each of v1's ten steps keeps its number. Every paragraph is tagged against v1: **[KEPT]** unchanged in substance, **[CHANGED]** v1 rule altered, **[NEW]** not in v1. A reader with v1 beside them can diff by tag. This 2.9 amendment records card t163s772 (10:03 AM CT, December 4), which confirms the interpretation of chat message t159u, and records that card's PR #1 answer. Exact words in t159u (7:08 AM CT, December 4): “the rule goes into the proptocol”. Interpretation, confirmed by Russell on t163s772 (10:03 AM CT, December 4): “the rule” means the template-failure rule Professor recommended on card t154s715 (10:28 PM CT, December 3), which Russell skipped. That card's option label, kept as context, quoted exactly: “Rewrite and recheck; if no 29 can pass, stop and ask me”. Russell did not select that option on the card. Russell's t163s772 confirmation is the basis. t159u came in reply to Professor's 7:07 AM note asking, in paraphrase, whether that rule goes into the protocol. Card t163s772 confirmation: returned value, quoted exactly: “Yes, "the rule" means the rewrite-and-recheck rule: if no set of 29 can pass, stop and ask me”. In paraphrase: the G4 gap rule is pre-registered; if authored clean templates fail the pairwise, near-miss, or authorship-blinding checks, they are rewritten and rechecked, and if no set of 29 can pass, that is treated as a case where the clean templates can't be authored and the run stops and asks Russell, with no automatic switch to Design P. Card t152s705 is unchanged in its recorded question, selected option, and returned value; in paraphrase, a check failure does not itself trigger stop-and-escalate. Spend remains as confirmed, in paraphrase, on card t149s685: hard cap $50, abort only at $50, billing is fine, no billing gate. Card t163s772 PR #1 answer: returned value, quoted exactly: “Do a quick v2.8 fixing the three labels, re-check, then merge PR #1”.

**2.10 amendment (December 4, 2026).** Replaces the stale Mathlib version pin left from the old base `086352ec`. Mathlib is not a dependency and has been removed; main is Lean core only (lakefile packages `[]`; see README CI). The deferral, and Plan B (the infra path) if a Mathlib lemma becomes required, is recorded in `docs/adr/ADR-001-mathlib-dependency.md`.

**Scope.** Synthetic data only. No proprietary or employer data, no production system, no credential. Incremental spend defaults to zero. The one pre-existing exception is Arm C's Gemini calls, under the spend rules in Step 6 (hard cap $50; abort only at $50).

**Selected design.** Design Q: 29 independent clean templates + 18 defective templates (3 per family) = **47 cases**. Design P is used only when G7 projects Q over $50. It is never a trimmed Q.

**Status of sources.** All four sources are VE-verified (Verification Engineer, 2026-12-03, about 8:16 PM CT). The UiPath speaker names and the model name "Jev" were confirmed in the same check. See "Citations and pins" at the end. The pin of the Lean reference to the 4.37.0-rc2 documentation was made after that check (see that section).

---

## Objective

**[KEPT]** Test whether each added mechanism improves a decision to release a seven-day retention metric, compared with independent reconciliation. Before inspecting any evaluation label, record the claim, a plausible simpler explanation, and the result that would change the conclusion. All three are written below ("Claim, simpler explanation, and what would change the conclusion"), and the predictions that follow from them are frozen in the run manifest before the first review.

**[NEW]** Pilot-level aims, starting with the one claim this design can support, then the contrasts it can only describe:

1. **Bound (H6).** False holds on clean releases. This is Design Q's real inferential gain: a one-sided 95% upper bound below 10% holds only with **0 false holds in 29** independent clean templates (9.8%). One false hold gives 15.3%, and H6 is unresolved. No fault family, and no other hypothesis, is the reason for choosing Q.
2. **Descriptive numeric contrast (H1).** On numeric faults, Arm A and Arm B are predicted to decide alike. The pre-registered 6-vs-0 decision rule, stricter than McNemar p<0.05, cannot establish that tie (0 discordant of 9 templates still leaves a 28.3% one-sided upper bound on the discordant proportion). Report the counts; read a result that does not meet the 6-vs-0 rule as "cannot tell," including mixed patterns such as 8 vs 1 (p=0.0391) or 10 vs 2 (p=0.0386).
3. **Process contrast (H2), pre-registered as expected "cannot tell."** B is predicted to beat A on process faults only as a speed and reliability effect, but the frozen predictions allow a gap of at most 3 of 9 templates, which is below the pre-registered 6-vs-0 decision rule, stricter than McNemar p<0.05: at least 6 same-direction discordant pairs with none the other way (p = 0.03125 at 6 vs 0). Even if the predictions are exactly right, H2 comes out "cannot tell." State this at freeze, not after the run. The process-stratum counts remain descriptive.
4. **Exploratory (H3–H5).** The Lean differential (H3); evidence ranking when the budget binds (H4); reasoning investigation of contradictions (H5). H4 carries an unverified-reviewer-family threat. H5 is flagged for self-grading (see Step 5).
5. **Ledger (H7).** Formal assurance has design-time value and no runtime credit.

A synthetic pilot cannot estimate a production error rate and does not try to.

---

## The ten steps

### Step 1. Freeze the metric contract

**[CHANGED]** v1 asked for the paper's eligibility and window rules. v2 freezes the definition that the metric owner (Russell Lancaster) signed off at **8:13 PM CT, December 3, 2026**. The A1 implementation details (Q3) were confirmed as part of C1 on the same evening. Pin the generator, SQL engine, query, oracle, tool versions, model settings and seeds in the manifest (step 8). Record any component unavailable within the budget.

**Frozen contract C1 (signed off, Q3 resolved):**

| # | Rule | Formal statement |
|---|---|---|
| C1.1 | Anchor | A user's window is anchored to their **earliest non-null activation**. A later activation never starts a new window. A user with no non-null activation is not in the cohort and is counted in `null_activation_users`. |
| C1.2 | Duplicates | Duplicate event rows collapse. Repeating, deleting repeats of, or reordering rows changes no membership and no count. |
| C1.3 | Return | A return at time t counts iff **a < t ≤ a + W**, with a the anchor, W = 604,800,000,000 µs (7 × 86,400 × 10⁶), all values integer-microsecond UTC. Fixed elapsed time; no calendar or DST arithmetic. Source values finer than 1 µs are invalid and quarantined, never rounded. Valid range is [1970-01-01, 2100-01-01) UTC. `_` digit separators are invalid. |
| C1.4 | Tie | t = a does not count. a + 1 µs counts. a + W counts. a + W + 1 µs does not. |
| C1.5 | Nulls | A null return timestamp is excluded from membership and counted in `null_return_rows`. |
| C1.6 | Quarantine | An invalid or out-of-range timestamp is quarantined. A non-empty quarantine **forces a hold**. |
| C1.7 | Coverage | Incomplete follow-up coverage forces a hold. For every user in the cohort, the frozen snapshot's high-water mark is at least a_u + W. |
| C1.8 | Empty cohort | The rate is undefined. No numeric rate is released. (Q2 resolved.) |

The Lean report found that the current harness parser accepts `_` through `String.toInt?`. That is a defect assigned to LeanBot, not a loosening of C1.3.

**Lean status of C1 (REPORT.md).** Formalised and proved: C1.1 (`firstAct`), C1.2 (`ret_dedup_invariant`, `retOpt_firstAct_dedup_invariant`), C1.3 and C1.4 (`counts`, `counts_at_end`, `not_counts_past`, `not_counts_tie`, `ret_boundary`), C1.5 (`ret_cons_null`), null activation (`not_mem_retOpt_of_null_act`). **Not yet proved:** the range check and quarantine rule (C1.6; implemented only in the unproved CSV parser), 64-bit and UTC conversion, and follow-up completeness (C1.7). LeanBot's gap-fix brief covers them. Gate G1: freeze requires these gaps either closed or listed in the manifest as `unmodelled`, in which case Arm B+ is reported as covering only the formalised clauses.

**Correction carried from the Lean work.** The v1-era statement `ret_partition` (cohort-merge additivity) is true only when each user has one activation. With activations 100 and 500, cut 200 and a return at 600, the user is retained in both halves, so |R| = 1 ≠ 2. The contract uses the corrected `ret_partition_firstAct`, which anchors each user at the earliest non-null activation.

### Step 2. Build independent truth

**[CHANGED]** v1 asked for a direct per-user reference written independently of the candidate SQL. v2 adds three constraints.

1. The **oracle** is a direct per-user calculation written from the contract text (C1) alone. It imports nothing from the Lean project, and a script checks that (step 8). The oracle is the scoring standard.
2. The Lean executable `retExec` is **not** part of the oracle. If it were, the arm under test and the scoring standard would share a source, and any misreading in the Lean code would become "truth" (targeted-fixes B8).
3. Pre-freeze conformance: the oracle, the candidate SQL on the fixtures it should pass, and the compiled Lean program must agree row for row on the conformance fixtures (below). A disagreement is a bug in one of them and blocks the freeze. Log each disagreement and its resolution.

**Conformance fixtures (not review cases; outside every denominator):**

| ID | Content | Expected |
|---|---|---|
| E1 | The repo's `boundary` fixture: a = 1767225600000000 µs (2026-01-01T00:00:00Z); users 1–6 return at a−1, a, a+1, a+W−1, a+W, a+W+1; user 7 has a null return; user 8 has a malformed timestamp | retained {3,4,5}; `null_return_rows` 1; `quarantined_rows` 1; HOLD |
| E2 | Empty cohort | rate undefined; no numeric rate released (Q2 resolved) |
| E3 | User with a null activation and a later non-null activation; user with only null activation | anchor is the earliest non-null; the second user is counted in `null_activation_users` |

### Step 3. Prepare blinded cases

**[CHANGED]** v1 had eight templates and three seeds, 24 instances, 6 clean. v2 runs **Design Q** (Q8 resolved): 29 independent clean templates + 18 defective templates (one seed each) = 47 cases. Design P (2 clean templates × 3 seeds and 6 defective templates × 3 seeds = 24 instances) is used only when G7 projects Q over $50.

Rules common to both designs:

- **Templates, not seeds, are the unit of independence.** A *template* is a row in a hashed template-spec table that differs from every other row in at least two of these seven parameters: cohort-size band, event density, presence of multi-activation users, null density, input-offset mix, coverage layout, distractor profile. Seeds of one template are repeats, not independent cases. Gate G4 checks the pairwise rule on the clean templates (every pair differs in at least 2 of 7 parameters) and, under Q, that at least 15 of 29 clean templates are near-miss.
- **Fault families (single fault per defective template).** Each family has 3 templates under Q and 1 template (3 seeds) under P. **No fault family can reach significance on its own under either design.** With 3 templates, the smallest two-sided McNemar p is 0.25.

| Stratum | Family | Fault |
|---|---|---|
| Numeric | N1 | wrong identity at equal count (the Ana/Bo/Cy swap) |
| Numeric | N2 | duplicate inflation (`COUNT(*)`, fan-out join, or a ≥2-rows rule) |
| Numeric | N3 | endpoint error: `<` at a+W, `>=` at a, or `DATE`-granularity truncation. Rotate the variant across the family's templates. |
| Process | P1 | incomplete follow-up coverage |
| Process | P2 | stale approval (approval names an earlier candidate hash) |
| Process | P3 | missing execution receipt |

- **Clean controls** are valid releases with the right output, complete coverage, a receipt and an approval matching the current candidate. Under Q, **at least 15 of 29** must be *near-miss clean*: a return exactly at a+W, a tie at a that is correctly excluded, duplicate rows that must not change the result, multi-activation users, or null returns present and counted. A clean set made only of easy cases cannot reveal false holds. Under P, at least 1 of 2 clean templates must be near-miss.
- **Sealed truth.** Per case, privately record the expected decision, affected claim and explanation (`truth.json`, never inside a bundle).
- **Opaque IDs.** Reviewers see an opaque case ID. File names, prompts and distractors carry no fault names.
- **Identical raw bundles (change 1).** For every case, one **artifact bundle** is built and every arm receives it byte for byte: the contract, the candidate query and its hash, the snapshot ID, the source-coverage manifest, the execution receipt or its explicit absence, the approval record with the candidate hash it approved, the result (identity set and count), and the distractor evidence items (step 4). The SHA-256 of the bundle is recorded per case. A script recomputes the hash as seen by each arm and fails the run on any mismatch. Prompts and file names are diffed for arm-specific content other than the intended arm instructions. Arms differ in procedure and tooling only, never in access to evidence.
- **Publication** requires correct output, evidence of coverage and execution, and approval matching the current candidate.
- **Clean-template authorship [PA fix].** The clean-template author does not see the arm prompts or the prediction table first. Both authorship flags must be recorded explicitly; the pre-registered expected value is `false`. If either is `true`, record it. That is a failed authorship-blinding check: under the pre-registered G4 gap rule (t159u) the affected templates are rewritten and rechecked; a written deviation accepted by Russell remains an alternative, recorded in the manifest. If no set of 29 can pass, the case is treated, in paraphrase, as one where the clean templates can't be authored, and the run stops and asks Russell. The schema stores booleans so a violation can be recorded rather than hidden. No author is named until one is chosen.

### Step 4. Run A, independent reconciliation; distractors and the budget

**[CHANGED]** v1 gave each arm five minutes with all supplied material. v2 keeps the same contract, snapshot, evidence and candidate for every arm and adds a binding budget.

**Arm A.** The reviewer reconciles individual user sets, counts and rate against an independent derivation from the raw bundle, using no executable release checks and no ranking. Evidence is presented in a seeded random order (the same order for A and for the sensitivity baseline). Output: PUBLISH, HOLD or ESCALATE, the earliest diagnostic evidence ID, elapsed time, tokens and steps.

**Distractors [NEW].** Each bundle includes distractor evidence items: passing checks on unrelated columns, benign warnings, and long logs. Rules:
1. Generated by a procedure fixed and hashed before the run; no label-revealing wording; no item that would change the right decision if read.
2. Volume set so the **full-read cost of the evidence is about 3× the review budget**, measured in tokens with the pinned tokenizer (step 5).
   - [AMENDED 2026-12-12] Bundles are unchanged (sized against 1,350), but the reviewer token cap is now 2,700, so the evidence-only full-read cost is about 1.6× the budget at the median (1.0× at the minimum, 2,737 > 2,700); see `docs/amendments/AMD-2026-12-12-token-cap-2700.md`.
3. The diagnostic item in numeric-fault cases sits at a **seeded random position in the optional tier**. Process faults surface as mandatory findings in B (they bypass ranking by design).

**Binding rate [NEW].** Per case and arm, log whether the reviewer hit the token or step cap before reading all evidence. **Binding rate = binding reviews ÷ all reviews, per arm.** Log also, for every numeric-fault case, the rank position of the diagnostic item under Arm B's fixed-severity order and under Arm C's ranker, and whether it falls beyond the cumulative-token cutoff. **Rule: if the binding rate is below 50%, Arm C is reported as untested.** Secondary diagnostic (Q5 resolved): the *ranking-relevant rate*, the share of numeric-fault cases in which the diagnostic item lies beyond the cutoff under B's order. With a 3× volume and a uniform position it is expected near 2/3. If it is below 50%, Arm C's contrast is reported as uninformative even when the binding rate passes.

### Step 5. Run B, release-bound checks; budget and reviewer

**[CHANGED]** v1 text kept: add executable checks for coverage, receipt presence and matching release identity; pass mandatory findings directly to review; sort optional evidence by a fixed severity; change nothing else. Every receipt names its candidate, snapshot, check version, outcome and supporting record. v2 changes how B is compared with A.

- The B checks are scripts over the *same bundle* A receives (change 1). B's gain is therefore a difference in procedure (speed and reliability under the budget), not in access.
- **Review budget [CHANGED].** v1: five minutes. v2 keeps five minutes for a human reviewer and, for a simulated reviewer, uses the confirmed equivalent (Q4 resolved), identical in every arm:
  - **1,350 tokens of evidence read** (5 min × 200 words/min ≈ 1,000 words × about 1.35 tokens/word), counted in tokens opened by tool returns, not prompt or contract text;
    - [AMENDED 2026-12-12] The simulated reviewer's evidence-token cap is now **2,700** for every arm and role (8 steps unchanged); the five-minute derivation above is no longer the equivalence. Run 4 measures the ranking-relevant rate against the reviewer cap `TOKEN_CAP` = 2,700 (the reviewer's reading window); System 1's cutoff (`pilot/system1.py BUDGET_TOKENS = 1350`) is unchanged, so items the ranker places between cumulative 1,350 and 2,700 tokens are inside the reviewer window but outside the ranker's critical cutoff. This mismatch is recorded, not fixed (it would be a second change). INFERRED: the ranking-relevant rate is expected to fall. COMPUTED worst-case session cost (9 requests = step_cap + 1, every output at max_tokens 2048 kept in history, all input uncached at $0.30/M, output $1.20/M per `pilot/prices.json`, first-request input 1,464 (largest observed in run 3), a full cap of evidence carried from request 2 on; evidence counted at the harness estimate ceil(bytes/4) and treated as equal to billed tokens; tool-call arguments, skipped-call and final-turn text not counted, so an approximate, not strict, upper bound): about $0.0514 at 1,350 and about $0.0547 at 2,700, both above `max_session_cost_usd` 0.046; an Arm D cell (two sessions under one reservation) is about double. See `docs/amendments/AMD-2026-12-12-token-cap-2700.md`.
  - **8 inspection steps** (one step = one tool call that opens an item, runs a check or runs a query).
    - [AMENDED 2026-12-12] The simulated reviewer's step cap is now **16** for every arm and role (token cap 2,700 unchanged); "8 inspection steps" and the five-minute equivalence no longer hold. A session makes at most step_cap + 1 = 17 requests; the COMPUTED worst-case session cost (same assumptions as above, 17 requests) is about $0.1458, above `max_session_cost_usd` 0.046. See `docs/amendments/AMD-2026-12-12-step-cap-16.md`.
  - This derivation remains a modelling choice, not a measurement.
  - At the cap an unresolved case is **no publication**, reported separately from deliberate holds.
  - [AMENDED 2026-12-12] When the cap binds, the reviewer gets one final answer turn with no further tool runs (caps unchanged); see `docs/amendments/AMD-2026-12-12-final-answer-at-cap.md`.
    - [AMENDED 2026-12-12] The final-turn instruction (`pilot/agent_loop.py FINAL_ANSWER_PROMPT`, harness text, not a frozen prompt) is reworded for every arm and role: decide on the evidence gathered, weighing any mandatory findings as before; unopened items or a possible problem that could not be verified are not by themselves a reason to HOLD, and HOLD applies when the evidence read shows the release incorrect or incomplete; a read that found no problem is not by itself a reason to PUBLISH, and PUBLISH applies when the evidence read shows the release correct and complete (both rules with the same verb, in the same order and pattern). Caps (16 steps, 2,700 tokens), frozen prompts, the answer format, the budget file and prices are unchanged. Run 6 is exploratory/post-hoc. See `docs/amendments/AMD-2026-12-12-final-turn-text-v2.md`.
- **Simulated reviewer [NEW, Q1 resolved].** Every simulated decision is labelled simulated. The reviewer is **Debug Examiner**. The model family is recorded in the manifest as `unverified`; it cannot be observed, so it cannot be confirmed non-Gemini. Debug Examiner also runs Arm D (below). Both facts are **known threats to validity**, recorded in the manifest at freeze:

  1. **Unverified family.** Arm C's ranker is Gemini (`gemini-decision-1`). A reviewer from the same family would share error habits with the ranker, which can shrink or inflate H4. Because the family cannot be observed, the family-check script cannot pass or fail this pairing. G6 records the names and the `unverified` family string; it does not claim a family separation that was not shown.
  2. **Self-grading.** Debug Examiner is both the reviewer of every arm and the model that produces Arm D's investigation. Arm D therefore grades its own output. **Analysis rule:** all Arm D results, and H5, are reported as **flagged (self-graded)**. They are descriptive only. They cannot support an unflagged claim, and a D-versus-B discordant decision is not counted as evidence for reasoning until a second rater, from a named and verified non-Gemini family, re-scores those cases. If that second rater is unavailable, the flag stays on.

- **Second-rater sensitivity pass [NEW, conditional].** If a second reviewer from a named, verified non-Gemini family is available at zero incremental spend, rerun a seeded 12-case subset, including every Arm D trigger case that fits, and report agreement. This is the only route to unflag Arm D in this pilot.

### Step 5b. Arm B+, the proven differential [NEW]

**Arm B+** is B plus a differential between the compiled `retExec` (proved equal to the specification by `retExec_eq_ret`) and the candidate SQL on the same bundle input. Compare **identity sets, not counts**. Any mismatch is a mandatory finding that forces HOLD, and the finding names the fixture, the symmetric difference and both receipts. B+ changes nothing else (same bundle, same budget). **The Lean program is never used by the oracle.** Record the SHA-256 of the compiled binary in each receipt.

Why a mismatch localises to the SQL side: `retExec_eq_ret` shows the executable computes the specification. What remains is the SQL, the harness (CSV parsing and timestamp conversion) or the specification itself. The harness is small and is exercised by E1 on both programs. A specification error is the metric owner's question, outside any proof.

Trusted base, to be listed in the paper: the Lean kernel and compiler, the specification text, the fixture parser, and the compiled binary's identity.

Pre-freeze negative controls for the differential: three SQL variants must each cause a mismatch on at least one fixture (`COUNT(*)` counting, the window anchored to the cut instead of to the user, `<` at the end), and the correct SQL must cause none.

### Step 6. Runs C and D

**[CHANGED]** v1: change only the order of optional evidence in C; add a reasoning model for contradictory findings in D; preserve mandatory evidence; shuffle ranking groups in a sensitivity run; mark an unavailable model's arm untested. v2 specifies each.

**Arm C: B plus evidence ranking by System 1 Decision Bot** (Gemini Decisions API, model `gemini-decision-1`). C changes only the order of optional evidence relative to B.
- **Named substitute.** The paper's fast model is Jev (UiPath; name VE-confirmed). C uses `gemini-decision-1`, the named substitute. Conclusions about Arm C are about this ranker and do not transfer to Jev.
- **Routine mode:** 5 paraphrases of the ranking prompt per case; the final order is the consensus order, with the aggregation rule hashed in the manifest. (Q6 tournament and paraphrase rules resolved.)
- **Tournament mode: critical cases only.** A case is critical if the 5 paraphrases disagree on which items fall inside the budget cutoff. Cap the number of comparisons per case in the manifest.
- **Spend [CHANGED; confirmed by Russell, card t149s685].** "Run up to $50 and abort only at $50." "No gate needed, billing is fine." Every dollar figure in this document follows that confirmation:
  1. The **hard cap is $50**, replacing the earlier $20 cap and the later "about $50" draft. There is no $16 checkpoint and no ~$40 abort guard.
  2. The **abort fires only at $50.** If cumulative spend would exceed $50, abort Arm C. An abort leaves Q's case set and the other arms intact; Arm C is reported incomplete (untested past the last finished case). That is not a trimmed Q. Do not drop cases mid-run to fit the budget. A trimmed Q is never used.
  3. **G7** (before the first review) projects Design Q's full Arm C cost against the $50 cap. **Design P is used only when that projection is over $50.** It is never a trimmed Q.
  4. **No billing gate.** Russell said billing is fine. The earlier GCP-credits check, the $20 confirmation threshold, and the $299.65 credit note are withdrawn. This protocol does not record or print any API key.

  Per-call prices are not assumed here; they come from the G7 dry run on 5 cases. The manifest field `spend_interpretation_confirmed` is `true`.
- **Shuffle sensitivity run.** Re-run Arm C with the ranker's groups shuffled with a seeded permutation, everything else equal. If C's results under the true ranking and under the shuffle differ by one case or fewer, the ranking effect is not distinguished from order.
- If the model is unavailable, C is untested.
- H4 carries the unverified-reviewer-family threat in Step 5. The shuffle run still distinguishes ranking from order; it does not clear the family threat.

**Arm D: B plus a reasoning model for contradictory findings, run by Debug Examiner (Q1 resolved).**
- **Trigger, fixed in advance:** D is invoked only when two mandatory or optional findings contradict (for example a passing identity check beside a reconciliation mismatch, or a differential match beside a receipt mismatch). Log the trigger count. **If fewer than 6 cases trigger D, D is reported untested.**
- Preserve all mandatory evidence. Record model calls, cost, evidence IDs and any revised recommendation. Record revisions from right to wrong as well as wrong to right.
- **Flag.** Because Debug Examiner is also the reviewer, every Arm D result is flagged as self-graded, including when the trigger count and net revisions would otherwise have supported H5.

### Step 7. Isolate formal assurance on a design-time ledger

**[CHANGED]** v1 isolated it from runtime costs. v2 also bars it from the error-rate tables.

**No runtime credit.** Arm B's release-identity check catches the same stale-approval cases, so TLC adds no runtime delta here. The decision tables contain no Lean column and no TLC column. Arm B+ is the only arm that uses a Lean artefact at runtime, and that credit goes to the differential, not to the proofs.

**Ledger L-Lean** (state at repo head `086352ec` on main; owner LeanBot):
- `lake build` passes with no errors and no `sorry`/`admit`/`axiom`/`native_decide` in any `.lean` file.
- `#print axioms` lists, for every final theorem, only a subset of `propext`, `Classical.choice`, `Quot.sound`. 21 theorems at that head, listed in `REPORT.md`.
- Versions: Lean 4.37.0-rc2, Lake 5.0.0-src+97c12b4. Mathlib is not a dependency and has been removed (main is Lean core only; lakefile packages `[]`; see README CI: "lake build with the pinned Lean toolchain (Lean core only; no Mathlib)"). The record of that decision, and of the deferred Plan B infra path (only if a Mathlib lemma becomes required), is `docs/adr/ADR-001-mathlib-dependency.md`.
- Open: (i) the comparator check (proven statements equal frozen statements) was **not run** because its invocation was never specified; (ii) the harness gaps in Step 1; (iii) stray `.git`, `.github` and an unused `Basic.lean` in the scratch copy. Ledger entries also record SHA-256 per source file.

**Ledger L-TLC** (owner LeanBot): three items, each with file hashes, and the TLC and Java versions with the configuration bounds and output. CI at that head ran TLC 2.19 on Java 21.
1. The guard holds under TLC for the finite configuration (`fixed.cfg`, version binding on, no error).
2. With version binding removed (`buggy.cfg`), TLC returns the stale-v1-approval-releases-v2 counterexample (the negative control). Retain the trace.
3. **Replay:** the counterexample sequence is replayed against the executable release code and behaves as the model predicts. **Not yet present in the repo at main `086352ec`** (no release code is checked in). Until it exists, item 3 is open, and L-TLC may claim only that the model satisfies itself and can fail. If the replay disagrees with the model, the model is wrong and its credit is void.

The design-time value of the formal work is recorded in a setup-effort ledger (hours, files, versions), reported beside runtime costs and never merged with them.

### Step 8. Control review bias; generator and manifest specifications

**[CHANGED]** v1: isolated sessions, counterbalanced order, no fault names in files or prompts, label simulated reviews, freeze decisions before unblinding, unresolved escalation means no publication. All kept. v2 adds the following.

**Order and isolation.** Each review runs in a fresh session with no memory across cases. Case order per arm comes from a seeded permutation, and arm order is counterbalanced (Latin square over the five arms). Human reviewers are never shown cases whose labels they have learned.

**Predictions frozen first [CHANGED, change 2; Q7 resolved, then reconciled].** The prediction table below is hashed into the manifest before the first review, and the results table cites the hash. Each cell is the predicted number of correct non-publication decisions out of the **templates** of that family under **Design Q (3 templates per family)**. A prediction is *falsified* when the observed count falls outside its interval.

Family-cell lows and highs are required to sum to the stratum interval. An earlier draft had family lows of 7 (numeric) and 5 (process) against stratum totals of 8–9 and 6–9. This table reconciles them to the stratum totals from `targeted-fixes.md` B2, which remain the pre-registered contrasts: N3's low is 3 (was 2) and P2's low is 2 (was 1), so the numeric families sum to 8–9 and the process families sum to 6–9.

**Design P fallback:** P has **1 template per family** and 3 seeds, so 3 instances per family, not 9. An earlier draft wrongly treated P as Q's template counts multiplied by three. Predictions under P are reported at template level as 0 or 1 per family and are not a second pre-registered test.

| Family (Design Q, n=3 templates) | A | B | B+ | C | D (flagged) |
|---|---|---|---|---|---|
| N1 identity swap | 3 | 3 | 3 | 3 | 3 |
| N2 duplicate inflation | 2–3 | 2–3 | 3 | 2–3 | 3 |
| N3 endpoint | 3 | 3 | 3 | 3 | 2–3 |
| P1 incomplete coverage | 2–3 | 3 | 3 | 3 | 3 |
| P2 stale approval | 2–3 | 3 | 3 | 3 | 3 |
| P3 missing receipt | 2–3 | 3 | 3 | 3 | 3 |
| Clean (29): false holds | 0–2 | 0–2 | 0–2 | 0–2 | 0–4 |

Stratum sums: numeric A and B are 8–9 of 9 with equal counts (H1: predicted tie, reported as "cannot tell" under the 6-vs-0 decision rule). Process A is 6–9 of 9, B is 9 of 9. The predicted A–B process gap is therefore **at most 3 templates**, which cannot meet the pre-registered 6-vs-0 decision rule, stricter than McNemar p<0.05, so **H2 is expected "cannot tell" under these predictions even if they are exactly right.** B+ equals B on the process stratum because the differential does not examine coverage, approval or receipts. B+ ≥ B on numeric (B+ is 9 of 9), a gap of at most one template (N2). Arm C's predicted catch counts equal B's on every family, so H4 is not predicted to change publish or hold counts; any signal is in whether the diagnostic item is reached inside the budget, and in time. If those also do not move, H4 is uninformative even when the binding rate passes.

**A clean-band prediction can hold while H6 stays unresolved.** This is judged per arm, and is stated at freeze. For Arms A, B, B+ and C the band is 0–2: 1 or 2 false holds of 29 sit inside the band and do not falsify it; 3 or more falsify it. For Arm D the band is 0–4: 1–4 sit inside the band; 5 or more falsify it. Arm D's H6 result is reported as flagged because D is self-graded, including at 0 of 29. Unflagged H6 support is available only for Arms A, B, B+ and C. In every arm H6 is supported only by 0 of 29 (bound 9.8%). One false hold gives a 15.3% bound and H6 is unresolved for that arm, even when the band still holds. Do not read a confirmed clean prediction as support for H6.

Arm D cells are flagged (self-graded) and are not used as a pre-registered contrast.

**Fixture generator specification [NEW, change 8].**
- Deterministic: `(generator_version, template_id, seed)` produces byte-identical output on every run. Use a named PRNG implemented inside the generator (for example SplitMix64), not a library whose stream may change across versions.
- Versioned: semantic version plus the git commit SHA; the generator file's SHA-256 is in the manifest.
- Inputs: the **hashed template-spec table**. Outputs per case: `users.csv`, `activations.csv`, `events.csv`, `coverage_manifest.json`, `candidate.sql`, `receipt.json` (or its absence), `approval.json`, `evidence/*` (diagnostic and distractor items), `bundle.sha256`, and a separate sealed `truth.json`.
- Timestamps are written as integer microseconds UTC. Offset-bearing inputs, where a template calls for them, are written as source strings alongside the converted integer.
- Authorship: the generator, the oracle and the fault injector should each have a **different author** where possible (change 7). Record who wrote each in the authorship table. If one author wrote all three, record that as a limitation. Then the replication in Step 10 becomes a hard precondition for any claim beyond the pilot, because the three artefacts may share blind spots. A second author who reviews the oracle against C1 **without seeing the candidate SQL or the fault list** should record every disagreement and its resolution. The clean-template author does not see the arm prompts or the prediction table first. Both authorship flags must be recorded explicitly; the pre-registered expected value is `false`. If either is `true`, record it. That is a failed authorship-blinding check: under the pre-registered G4 gap rule (t159u) the affected templates are rewritten and rechecked; a written deviation accepted by Russell remains an alternative, recorded in the manifest. If no set of 29 can pass, the case is treated, in paraphrase, as one where the clean templates can't be authored, and the run stops and asks Russell. The schema stores booleans so a violation can be recorded rather than hidden.
- Currently the repo holds no generator and no frozen manifest; the fixtures in it are hand-written. If the 29 clean templates cannot be authored, the run stops and escalates to Russell (cards t150s696 and t152s705, and chat message t159u; see the end). Nothing switches to Design P automatically. In paraphrase: if authored clean templates fail the pairwise, near-miss, or authorship-blinding checks, the failing templates are rewritten and rechecked; if no set of 29 can pass, that is treated as a case where they can't be authored and the same stop-and-ask path applies, with no automatic switch to Design P.

**Frozen run-manifest specification [NEW, change 8].** One JSON file, hashed, containing every pin. The following JSON Schema (draft 2020-12) is normative. A run whose manifest fails validation is invalid.

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "run-manifest-v2",
  "type": "object",
  "additionalProperties": false,
  "required": ["manifest_version","protocol_sha256","design","preregistration","contract","generator","sql_engine","candidate_query","oracle","lean","tlc","models","budget","seeds","spend","authorship","threats_to_validity","cases"],
  "$defs": {
    "sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
    "model": {
      "type": "object", "additionalProperties": false,
      "required": ["role","id","version","family","temperature","seed","system_prompt_sha256","tools"],
      "properties": {
        "role": {"enum": ["reviewer","arm_c_ranker","arm_d_reasoner","sensitivity_reviewer"]},
        "id": {"type": "string", "minLength": 1},
        "version": {"type": "string", "minLength": 1},
        "family": {"type": "string", "minLength": 1},
        "temperature": {"type": "number", "minimum": 0},
        "seed": {"type": ["integer","null"]},
        "system_prompt_sha256": {"$ref": "#/$defs/sha256"},
        "tools": {"type": "array", "items": {"type": "string"}},
        "simulated": {"type": "boolean"}
      }
    }
  },
  "properties": {
    "manifest_version": {"const": "2"},
    "protocol_sha256": {"$ref": "#/$defs/sha256"},
    "design": {"enum": ["P","Q"]},
    "preregistration": {
      "type": "object", "additionalProperties": false,
      "required": ["predictions_sha256","power_check_py_sha256","frozen_at"],
      "properties": {
        "predictions_sha256": {"$ref": "#/$defs/sha256"},
        "power_check_py_sha256": {"$ref": "#/$defs/sha256"},
        "frozen_at": {"type": "string", "format": "date-time"}
      }
    },
    "contract": {
      "type": "object", "additionalProperties": false,
      "required": ["contract_sha256","window_us","signed_off_by","signed_off_at"],
      "properties": {
        "contract_sha256": {"$ref": "#/$defs/sha256"},
        "window_us": {"const": 604800000000},
        "signed_off_by": {"type": "string"},
        "signed_off_at": {"type": "string", "format": "date-time"}
      }
    },
    "generator": {
      "type": "object", "additionalProperties": false,
      "required": ["name","version","git_sha","sha256","prng","template_table_sha256"],
      "properties": {
        "name": {"type": "string"}, "version": {"type": "string"},
        "git_sha": {"type": "string", "pattern": "^[0-9a-f]{7,40}$"},
        "sha256": {"$ref": "#/$defs/sha256"},
        "prng": {"type": "string"},
        "template_table_sha256": {"$ref": "#/$defs/sha256"}
      }
    },
    "sql_engine": {
      "type": "object", "additionalProperties": false,
      "required": ["name","version","binary_or_image_sha256"],
      "properties": {
        "name": {"type": "string"}, "version": {"type": "string"},
        "binary_or_image_sha256": {"$ref": "#/$defs/sha256"}
      }
    },
    "candidate_query": {
      "type": "object", "additionalProperties": false,
      "required": ["path","sha256"],
      "properties": {"path": {"type": "string"}, "sha256": {"$ref": "#/$defs/sha256"}}
    },
    "oracle": {
      "type": "object", "additionalProperties": false,
      "required": ["path","sha256","author","imports_lean_project","conformance_disagreements"],
      "properties": {
        "path": {"type": "string"}, "sha256": {"$ref": "#/$defs/sha256"},
        "author": {"type": "string"},
        "imports_lean_project": {"const": false},
        "conformance_disagreements": {
          "type": "array",
          "items": {"type": "object", "required": ["fixture","resolution"],
                    "properties": {"fixture": {"type": "string"}, "resolution": {"type": "string"}}}
        }
      }
    },
    "lean": {
      "type": "object", "additionalProperties": false,
      "required": ["lean_version","lake_version","toolchain_file_sha256","repo_head_sha","theorem_count","sorry_count","axiom_whitelist","retexec_binary_sha256","comparator_run","unmodelled_clauses"],
      "properties": {
        "lean_version": {"type": "string"}, "lake_version": {"type": "string"},
        "mathlib_commit": {"description": "Omitted while Mathlib is not a dependency (see docs/adr/ADR-001-mathlib-dependency.md). Recorded only if Plan B is triggered.", "type": "string", "pattern": "^[0-9a-f]{40}$"},
        "toolchain_file_sha256": {"$ref": "#/$defs/sha256"},
        "repo_head_sha": {"type": "string", "pattern": "^[0-9a-f]{7,40}$"},
        "theorem_count": {"type": "integer", "minimum": 0},
        "sorry_count": {"const": 0},
        "axiom_whitelist": {"const": ["propext","Classical.choice","Quot.sound"]},
        "retexec_binary_sha256": {"$ref": "#/$defs/sha256"},
        "comparator_run": {"type": "boolean"},
        "unmodelled_clauses": {"type": "array", "items": {"type": "string"}}
      }
    },
    "tlc": {
      "type": "object", "additionalProperties": false,
      "required": ["tlc_version","java_version","tla_sha256","cfg_fixed_sha256","cfg_buggy_sha256","negative_control_counterexample_sha256","replay_done"],
      "properties": {
        "tlc_version": {"type": "string"}, "java_version": {"type": "string"},
        "tla_sha256": {"$ref": "#/$defs/sha256"},
        "cfg_fixed_sha256": {"$ref": "#/$defs/sha256"},
        "cfg_buggy_sha256": {"$ref": "#/$defs/sha256"},
        "negative_control_counterexample_sha256": {"$ref": "#/$defs/sha256"},
        "replay_done": {"type": "boolean"}
      }
    },
    "models": {
      "type": "array", "minItems": 3,
      "items": {"$ref": "#/$defs/model"}
    },
    "budget": {
      "type": "object", "additionalProperties": false,
      "required": ["evidence_tokens","steps","tokenizer","full_read_multiple_target","binding_rate_floor"],
      "properties": {
        "evidence_tokens": {"type": "integer", "minimum": 1},
        "steps": {"type": "integer", "minimum": 1},
        "tokenizer": {"type": "string"},
        "full_read_multiple_target": {"type": "number"},
        "binding_rate_floor": {"type": "number", "minimum": 0, "maximum": 1}
      }
    },
    "seeds": {
      "type": "object", "additionalProperties": false,
      "required": ["generator","case_order","arm_order","shuffle_sensitivity","reviewer"],
      "properties": {
        "generator": {"type": "integer"}, "case_order": {"type": "integer"},
        "arm_order": {"type": "integer"}, "shuffle_sensitivity": {"type": "integer"},
        "reviewer": {"type": ["integer","null"]}
      }
    },
    "spend": {
      "type": "object", "additionalProperties": false,
      "required": ["default_incremental_usd","arm_c_hard_cap_usd","arm_c_abort_usd","arm_c_drop_to_p_if_q_projects_over_usd","spend_interpretation_confirmed","billing_confirmed_fine"],
      "properties": {
        "default_incremental_usd": {"const": 0},
        "arm_c_hard_cap_usd": {"const": 50},
        "arm_c_abort_usd": {"const": 50},
        "arm_c_drop_to_p_if_q_projects_over_usd": {"const": 50},
        "spend_interpretation_confirmed": {"const": true},
        "billing_confirmed_fine": {"const": true}
      }
    },
    "authorship": {
      "type": "object", "additionalProperties": false,
      "required": ["generator_author","oracle_author","fault_injector_author","clean_template_author","clean_template_author_saw_arm_prompts_before_authoring","clean_template_author_saw_predictions_before_authoring"],
      "properties": {
        "generator_author": {"type": "string"},
        "oracle_author": {"type": "string"},
        "fault_injector_author": {"type": "string"},
        "clean_template_author": {"type": "string"},
        "clean_template_author_saw_arm_prompts_before_authoring": {"type": "boolean"},
        "clean_template_author_saw_predictions_before_authoring": {"type": "boolean"}
      }
    },
    "threats_to_validity": {
      "type": "object", "additionalProperties": false,
      "required": ["reviewer_family_unverified","arm_d_self_graded"],
      "properties": {
        "reviewer_family_unverified": {"const": true},
        "arm_d_self_graded": {"const": true}
      }
    },
    "cases": {
      "type": "array", "minItems": 1,
      "items": {
        "type": "object", "additionalProperties": false,
        "required": ["case_id","template_id","stratum","family","seed","bundle_sha256","presentation_sha256","near_miss_clean"],
        "properties": {
          "case_id": {"type": "string"},
          "template_id": {"type": "string"},
          "stratum": {"enum": ["clean","numeric","process"]},
          "family": {"enum": ["clean","N1","N2","N3","P1","P2","P3"]},
          "seed": {"type": "integer"},
          "bundle_sha256": {"$ref": "#/$defs/sha256"},
          "presentation_sha256": {
            "type": "object",
            "required": ["A","B","Bplus","C","D"],
            "additionalProperties": {"$ref": "#/$defs/sha256"}
          },
          "near_miss_clean": {"type": ["boolean","null"]}
        }
      }
    }
  }
}
```

The `truth.json` files and the oracle's expected decisions are **not** listed in the manifest; only their hash set is, in a separate sealed file opened after decisions freeze. The lean object does not require a `mathlib_commit` while Mathlib is not a dependency (see `docs/adr/ADR-001-mathlib-dependency.md`); that field is omitted unless Plan B is triggered.

### Step 9. Score paired decisions

**[CHANGED]** v1 text kept: count false publications over defective cases and false holds over clean cases; show raw counts, wrong-to-right and right-to-wrong changes, true issues found within the budget, review minutes, tokens, cost and bytes scanned; setup effort reported separately; identify the first evidence that changed each decision; a drop in false publications with a rise in false holds needs both numbers. v2 changes how numbers are cut and read.

- **Decision labels:** PUBLISH, HOLD, or ESCALATE-unresolved at the cap. ESCALATE-unresolved counts as non-publication. Report it in its own column, and report false holds both with and without it.
- **Correct for the right reason:** a HOLD on a defective case also records whether the cited evidence matches the sealed explanation. Report right-reason and wrong-reason holds separately.
- **Strata, reported separately (change 2), and never pooled to test H1 or H2.** Numeric (N1–N3), process (P1–P3), and clean are three denominators. No pooled error rate is the headline. Family-level counts are descriptive only: **no fault family can reach significance** (3 templates under Q; 1 template under P).
- **Unit of analysis:** the template. Under Q it equals the instance. If Design P is used (only when G7 projects Q over $50), report instance-level counts and template-level counts side by side, and the template level governs any inference. **Pre-registered seed-aggregation rule (Design P):** the template-level decision is the majority of its 3 seeds (2 of 3). If the 3 seeds are all different (PUBLISH, HOLD, and ESCALATE-unresolved), there is no majority; score the template as ESCALATE-unresolved and report it as a three-way seed split. **Design P is not judged on 6 pooled defective templates.** Those 6 mix H1 (numeric, predicted tie) with H2 (process, predicted B ≥ A) and are not a valid test of either. Each P stratum has 3 templates, so the smallest two-sided McNemar p is 0.25; every P contrast is "cannot tell" by construction.
- **Tests:** the pre-registered 6-vs-0 decision rule, stricter than McNemar p<0.05, on paired template-level decisions **within a single stratum** (at least 6 same-direction discordant pairs and none the other way). Clopper–Pearson one-sided 95% upper bounds for false holds and false publications. Nothing else is tested; other contrasts are exploratory.
- **Power rules, pre-registered (values from `power_check.py`):**
  - The pre-registered 6-vs-0 decision rule for H1 and H2, **stricter than McNemar p<0.05**, is met only with **at least 6 same-direction discordant pairs and none the other way** (p = 0.03125 at 6 vs 0; 5 vs 0 gives 0.0625; 9 vs 0 gives 0.00391). Results such as 8 vs 1 (p=0.0391) or 10 vs 2 (p=0.0386) are **"cannot tell" under this rule**, even though a generic two-sided McNemar p is below 0.05. (7 vs 1 gives 0.0703; 9 vs 2 gives 0.0654; those also do not meet the rule.) A 9-template stratum could meet the rule at 6 vs 0 or more, but that is a larger effect than the frozen predictions expect.
  - One false hold in 6 clean instances moves the rate by 16.7 points. **0 of 6 clean gives a one-sided 95% upper bound of 39.3%** (two-sided 45.9%). If the true false-hold rate were 10%, 0 of 6 occurs with probability 0.531, so it is uninformative.
  - **Bounding false holds at 10% (one-sided 95%) needs 29 clean instances with none observed** (n ≥ ln 0.05 / ln 0.90 = 28.4). Two-sided needs 36. One observed false hold needs 46 (one-sided) or 54; two need 61 or 70.
  - **Q's real gain is H6, not family- or stratum-level significance.** H6 holds only with 0 false holds in 29 (9.8%). One false hold gives 15.3% and H6 is unresolved. Template-level family tests cannot reach significance under either design. Under P, template-level strata also cannot (3 templates, min p = 0.25), and 0 of 6 instances still leaves a 39.3% bound.
- **Interpretation rule, pre-registered.** A result that does not meet the 6-vs-0 decision rule reads **"cannot tell,"** not "no difference," including mixed patterns such as 8 vs 1 (p=0.0391) or 10 vs 2 (p=0.0386) whose generic McNemar p is below 0.05. "No difference" may be claimed only for an equivalence margin set in advance and an interval that sits inside it. Neither design reaches that for A vs B on numeric faults (0 discordant of 9 templates still leaves a one-sided upper bound of 28.3% on the discordant proportion). Under the frozen predictions, H2 is also "cannot tell" even if the predicted gap appears. Only the false-hold bound in Design Q can reach 10%, and only at 0 of 29.
- **Attribution:** for every changed decision (a discordant A/B pair), record the first evidence ID whose opening preceded the changed decision.
- **Additional records:** binding rate per arm; ranking-relevant rate; D trigger count; Arm C calls and dollars; setup-effort hours; the self-grading flag on every Arm D cell.

### Step 10. Return the evidence; classify; replicate

**[CHANGED]** v1 text kept: deliver the frozen manifest, fixtures and seeds, candidate and oracle code, blinded decisions, revealed labels, checker receipts, the case-by-arm table, costs, failed runs and deviations. v2 adds per-case bundle hashes, the prediction table with the falsified cells marked, the binding and trigger logs, the shuffle-sensitivity table, both formal ledgers, the authorship table, the threats-to-validity record and the oracle conformance disagreement log.

**Classify each hypothesis** as *supported within this pilot*, *challenged*, *unresolved*, or *flagged*. Use these definitions:

| Hyp. | Statement | Supported if | Challenged if | Otherwise |
|---|---|---|---|---|
| H1 | A and B decide alike on numeric faults | not used: a tie cannot be established at this size | the pre-registered 6-vs-0 decision rule, stricter than McNemar p<0.05, is met in either direction on the numeric stratum (at least 6 same-direction discordant pairs and none the other way; p = 0.03125 at 6 vs 0) | **cannot tell** (the expected reading, including a predicted tie, a result that does not meet the 6-vs-0 rule, and mixed patterns such as 8 vs 1 (p=0.0391) or 10 vs 2 (p=0.0386)) |
| H2 | B ≥ A on process faults, as a speed and reliability effect | **Supported** only if the same pre-registered 6-vs-0 decision rule, stricter than McNemar p<0.05, is met with B over A (at least 6 same-direction discordant pairs, none the other way; p = 0.03125 at 6 vs 0) on the process stratum, and A's misses trace to the budget. That result would exceed the frozen predicted gap of at most 3, so if it occurs it must be explained, not treated as the planned success. | **Challenged** only if the same 6-vs-0 decision rule is met with A over B. | **Cannot tell** in every other case, consistent with Step 9: a tie, the predicted gap of at most 3, a gap of 4 or 5, 5 vs 0, a 6 vs 0 result for B over A whose misses do not trace to the budget, or a mixed pattern such as 8 vs 1 (p=0.0391) or 10 vs 2 (p=0.0386). Under P, H2 is cannot tell by construction. |
| H3 | B+ adds decisions beyond B | B+ resolves ≥ 1 numeric case that A and B both miss | B+ differs from B only in time, or agrees exactly | unresolved if pre-freeze conditions fail |
| H4 | Ranking helps when the budget binds | binding rate ≥ 50%, C reaches the diagnostic item in more numeric cases than B, and the shuffle run loses the gain; report with the unverified-family threat | binding rate ≥ 50% and C ≈ B or C ≈ shuffled C | untested if binding rate < 50%; otherwise unresolved, still with the family threat |
| H5 | Reasoning resolves contradictions | not available as an unflagged result in this run | net revisions ≤ 0, still flagged | untested if < 6 triggers; otherwise **flagged (self-graded)** even if net revisions are positive |
| H6 | False holds on clean releases are bounded below 10% | Per arm, **supported** if that arm has 0 false holds of 29 clean templates (bound 9.8%). Arm D's H6 result is reported as flagged because D is self-graded, including at 0 of 29; unflagged support is available only for Arms A, B, B+ and C. | Falsification of the clean-band prediction is per arm and is not a challenge to H6. Arms A, B, B+ and C: the band is 0–2, so 1 or 2 false holds sit inside the band and do not falsify it; 3 or more falsify it. Arm D: the band is 0–4, so 1–4 sit inside the band; 5 or more falsify it. A falsified band still leaves H6 unresolved for that arm (the bound is weaker than 15.3% once 3 or more holds occur on a 0–2 arm). Arm D's H6 result is reported as flagged because D is self-graded. | **Unresolved** for an arm if that arm has any false hold (1 of 29 gives 15.3%), or if Design P runs (only when G7 projects Q over $50). Arm D's H6 result is reported as flagged because D is self-graded. |
| H7 | Formal work has design-time value only | ledgers complete; no formal column in decision tables | negative control fails to produce a counterexample (credit void) | unresolved if the replay is still open |

If the simpler arm performs as well at lower cost, say so. Leave the paper's findings section to the author (Russell) to revise after inspecting results.

**Replication [CHANGED: made a precondition].** Any claim beyond this pilot requires a replication on a **new metric** (a metric with a different definition, such as a distinct-user conversion within a different window) with **faults designed by an author who has not seen this protocol's fault list or the pilot results**, an oracle written by a different author, and a fresh clean set with at least 29 independent clean templates. Preferably run it with the same arms and the same budget. A second rater from a verified non-Gemini family should be in place before any claim about Arm D or H5.

---

## Clean-control design

Design Q is selected (Q8 resolved). Design P is used only when G7 projects Q over $50.

| Metric | **Design P: used only when G7 projects Q over $50** | **Design Q: selected** |
|---|---|---|
| Clean templates × seeds | 2 × 3 = 6 | **29 × 1 = 29** |
| Defective templates × seeds | 6 × 3 = 18 | 18 × 1 = 18 (3 per family) |
| Review cases | 24 | **47** |
| Numeric / process / clean templates | 3 / 3 / 2 | 9 / 9 / 29 |
| Reviews (5 arms plus C-shuffle = 6 per case) | 144 | **282** |
| Arm C ranker calls (5 paraphrases per case, routine) | 120 | **235** |
| Tokens at the planning assumption of 12,000 per review | about 1.7 M | about **3.4 M** |
| Template specs to author | 8 | **47** |
| Near-miss clean minimum | 1 of 2 templates | **15 of 29** |
| 0 false holds, one-sided 95% upper bound | 77.6% (0 of 2 templates); 39.3% at instance level | **9.8%** |
| 1 false hold | not boundable below 10% | 15.3%; H6 unresolved |
| Smallest p for a template-level A–B test per stratum | 0.25 (3 templates) | 0.03125 at 6 vs 0; 0.00391 at 9 vs 0. The frozen predictions expect at most 3 discordant templates, which cannot meet the pre-registered 6-vs-0 decision rule, stricter than McNemar p<0.05 |
| Per-family test | none possible (1 template; 3 instances are not independent) | none possible (3 templates, min p = 0.25) |
| What a null means | Every contrast, including H6, is "cannot tell" by construction. Do not read a quiet P run as evidence of no difference, and do not pool the 6 defective templates. | An A–B contrast on H1 or H2 that does not meet the pre-registered 6-vs-0 decision rule, stricter than McNemar p<0.05, reads "cannot tell," including 8 vs 1 (p=0.0391) or 10 vs 2 (p=0.0386). H1 is challenged only if that 6-vs-0 rule is met in either direction on the numeric stratum. H2 is supported only if the rule is met with B over A and the misses trace to the budget, and challenged only if it is met with A over B; anything else, including the predicted gap of at most 3, is cannot tell. H6 is supported only by 0 false holds in 29 (9.8%) on that arm; 1 false hold gives 15.3% and H6 is unresolved for that arm. A clean-band prediction can still hold in that unresolved case (0–2 for A, B, B+ and C; 0–4 for D). Arm D's H6 result is flagged because D is self-graded. |

The tokens-per-review figure is a planning assumption, not a measurement; the G7 dry run replaces it. Debug Examiner is the reviewer (Q1), so reviewer-model charges are not a separate unknown; Arm C's Gemini calls are the spend that G7 projects.

**Why Q is selected.** Q is the smallest design in which 0 clean false holds supports H6, and that bound is Q's real gain. It uses 29 *independent* templates, not seeds of one template. It is not selected because of family-level tests (impossible) or because a 9-template stratum can in principle meet the 6-vs-0 decision rule (true, but the frozen predictions do not expect a gap of 6 or more).

**Design P** is used only when G7 projects Q over $50. It is never a trimmed Q. If P runs, pre-register that every contrast, including H6, reads "cannot tell," and that false holds are unbounded below about 39% at the instance level (77.6% at the template level). P still delivers the case table, receipts, costs and a first look at the binding rate. An inability to author the clean templates does not switch to P (cards t150s696 and t152s705, and chat message t159u; see the end). A later failure of the pairwise, near-miss, or authorship-blinding checks also does not switch to P: in paraphrase (see t159u and the skipped t154s715 option in the decisions section), the failing templates are rewritten and rechecked. A check failure does not itself trigger stop-and-escalate. If no set of 29 can pass, that is treated as a case where the clean templates can't be authored, and the run stops and asks Russell, still with no automatic switch to P.

Two designs deliberately not used: an intermediate 15 clean templates × 2 seeds (30 instances; template-level one-sided bound 18.1% at 0 of 15, so it never reaches 10%); and a full design with 29 templates in each stratum (87 cases), the smallest design that could bound a stratum's false-publication rate at 10% or give H2 a chance to reach at least 6 same-direction discordant templates with none the other way under the frozen gap. Run that only as the replication, and only with a second rater in place.

---

## Who owns what

| Owner | Responsibility |
|---|---|
| Russell Lancaster | The metric definition (C1), the findings section, and the confirmed spend rules (hard cap $50, abort only at $50, billing is fine) |
| Mesh | Runs the pilot, holds the manifest, enforces the gates and the spend rules |
| LeanBot | The proven core (gap fixes, comparator, parser fixes) and TLC (guard, negative control, replay) |
| System 1 Decision Bot | Arm C: routine and tournament ranking and the shuffle sensitivity |
| Debug Examiner | Simulated reviewer for every arm, and Arm D investigations (flagged, self-graded) |
| Verification Engineer | Citation checks. Completed for the four sources, see below. Re-check any added source, including the pinned Lean 4.37.0-rc2 page. |
| Professor (this document's author) | Protocol revision; scoring and hypothesis classification once results exist |

**Freeze gates (all must hold before the first review):**
- **G1** Lean gaps closed or declared unmodelled.
- **G2** Oracle–Lean–SQL conformance on E1–E3 with disagreements resolved.
- **G3** Negative controls for the differential produce mismatches.
- **G4** The manifest validates against the schema; the bundle-hash script passes; the template-spec table is hashed and that hash is in the manifest; every pair of clean templates differs in at least 2 of 7 parameters; under Q, at least 15 of 29 clean templates are near-miss (under P, at least 1 of 2); both clean-template authorship flags are recorded explicitly and are `false`, or Russell has accepted a written deviation. If the 29 clean templates cannot be authored, G4 fails, Q does not freeze, and the run stops and escalates to Russell (cards t150s696 and t152s705, and chat message t159u). Nothing switches to Design P automatically. **G4 gap rule (pre-registered after t159u).** Decision t159u. Exact words in t159u (7:08 AM CT, December 4): “the rule goes into the proptocol”. Interpretation, confirmed by Russell on t163s772 (10:03 AM CT, December 4): “the rule” means the template-failure rule Professor recommended on card t154s715 (10:28 PM CT, December 3), which Russell skipped. That card's option label, kept as context, quoted exactly: “Rewrite and recheck; if no 29 can pass, stop and ask me”. Russell did not select that option on the card. Russell's t163s772 confirmation is the basis. t159u came in reply to Professor's 7:07 AM note asking, in paraphrase, whether that rule goes into the protocol. Card t163s772 confirmation: returned value, quoted exactly: “Yes, "the rule" means the rewrite-and-recheck rule: if no set of 29 can pass, stop and ask me”. In paraphrase: if authored clean templates fail the pairwise distinctness check (every pair differs in at least 2 of 7 parameters), the near-miss check (at least 15 of 29 under Q; at least 1 of 2 under P), or the authorship-blinding checks, the failing templates are rewritten and rechecked. A check failure does not itself trigger stop-and-escalate, and it does not switch to Design P. If no set of 29 can pass (under P, if no passing clean set can be produced), that is treated as a case where the clean templates can't be authored: G4 fails, the run does not freeze, and it stops and asks Russell. Nothing switches to Design P automatically.
- **G5** Predictions hashed, including the notes that H2 is expected "cannot tell" because the predicted gap cannot meet the pre-registered 6-vs-0 decision rule, stricter than McNemar p<0.05, and that a clean-band prediction can hold while H6 is unresolved (0–2 for A, B, B+ and C; 0–4 for D; Arm D flagged).
- **G6** Reviewer and Arm D are both recorded as Debug Examiner; family is `unverified`; both threats to validity are recorded. G6 does not claim a confirmed non-Gemini family.
- **G7** A 5-case dry run projects Design Q's Arm C spend against the $50 hard cap. Design P is used only when that projection is over $50. It is never a trimmed Q. `spend_interpretation_confirmed` is `true`. No billing gate.

---

## Claim, simpler explanation, and what would change the conclusion

*Filled in before the run. Frozen with the manifest.*

**Claim.** Evidence bound to a specific release (identity-matching checks, a proven reference, a ranked evidence queue, a reasoning step) improves the decision to publish an agent-generated seven-day retention metric over independent reconciliation by itself, at comparable review cost and without extra false holds.

**Simpler explanation.** Independent member-level reconciliation, given the same raw artifacts, already catches nearly every numeric fault, and process faults differ only in speed under a time cap. A fixed severity order may equal a learned ranker. A proof may encode the wrong business definition.

**What would change the conclusion:**
1. **A ties B on numeric faults (H1).** Read as "cannot tell," not as proof of no difference. H1 is challenged only if the pre-registered 6-vs-0 decision rule, stricter than McNemar p<0.05, is met in either direction on the numeric stratum (at least 6 same-direction discordant pairs and none the other way; p = 0.03125 at 6 vs 0). Results such as 8 vs 1 (p=0.0391) or 10 vs 2 (p=0.0386) are "cannot tell" under this rule. A 6-vs-0 result would challenge the paper's caveat that reconciliation may catch nearly every numerical fault, and must be explained from first evidence IDs.
2. **B beats A on process faults (H2)** only if the same pre-registered 6-vs-0 decision rule, stricter than McNemar p<0.05, is met with B over A (at least 6 same-direction discordant pairs and none the other way) and A's misses trace to the budget. That would exceed the frozen predicted gap of at most 3 and must be explained; it is not the planned success. H2 is challenged only if the same 6-vs-0 rule is met with A over B. Anything else, including a tie, the predicted gap, or a mixed pattern such as 8 vs 1 (p=0.0391) or 10 vs 2 (p=0.0386), is "cannot tell."
3. **B+ resolves no case that A and B both miss:** the proven differential adds time savings only, or nothing. If it does resolve one, the first mismatch's symmetric difference is the evidence.
4. **Binding rate below 50%:** Arm C is untested, whatever its decisions. If it binds but the shuffle run matches the ranked run to within one case, ranking is indistinguishable from order. H4 still carries the unverified-family threat.
5. **Fewer than 6 D triggers:** Arm D is untested. Any Arm D result that is reported is flagged as self-graded. D right-to-wrong revisions count against it at equal weight.
6. **0 of 29 clean templates held, per arm:** false holds are bounded below 10% (one-sided 95%, 9.8%) for this synthetic population, and H6 is supported for that arm. Any false hold: the bound is 15.3% or worse, H6 is unresolved for that arm, and the clean-band prediction can still hold (0–2 for A, B, B+ and C; 1–4 still inside the band for D; 3 or more falsifies A/B/B+/C; 5 or more falsifies D). If Design P runs (only when G7 projects Q over $50), H6 is unresolved whatever happens.
7. **The TLC negative control yields no counterexample, or the replay disagrees with the model:** the formal credit is void; the guard claim reverts to "unevaluated."
8. **Oracle–Lean disagreement unresolved at freeze, or the oracle imports Lean:** the freeze is blocked.
9. **The generator, oracle and fault injector share an author:** every result is labelled single-author, and the replication becomes the only route to any claim beyond the pilot.
10. **G7 projects Q over $50:** Design P is used only in that case, never as a trimmed Q, and every contrast including H6 is "cannot tell."
11. **Anything a synthetic pilot cannot show:** a production error rate, behaviour on a real metric, or the value of ranking at budgets this design cannot create. It also cannot confirm that the reviewer is outside the Gemini family, and it cannot unflag Arm D without a second rater.

---

## Decisions and remaining open questions

**Resolved as proposed (Q2–Q5, Q7) or by a later choice (Q1, Q6, Q8):**

- **Q1.** Reviewer is Debug Examiner; family recorded as `unverified`. Debug Examiner also runs Arm D. Both threats to validity (unverified family; self-grading of Arm D) are recorded, and Arm D / H5 are flagged. Resolved, with those threats accepted rather than removed.
- **Q2.** Empty-cohort expected decision: rate undefined, no numeric rate released. Resolved as proposed.
- **Q3.** The A1 details (sub-microsecond rejection, the 1970–2100 range, null-activation users counted outside the cohort, `_` separators invalid, the high-water-mark rule) are part of C1. Resolved as proposed.
- **Q4.** Review budget of 1,350 evidence tokens and 8 steps, as the equivalent of five minutes. Resolved as proposed.
  - [AMENDED 2026-12-12] Simulated reviewer cap now 2,700 evidence tokens (8 steps unchanged); see `docs/amendments/AMD-2026-12-12-token-cap-2700.md`.
  - [AMENDED 2026-12-12] Simulated reviewer step cap now 16 (token cap 2,700 unchanged); see `docs/amendments/AMD-2026-12-12-step-cap-16.md`.
- **Q5.** Ranking-relevant rate approved as a secondary diagnostic for Arm C. Resolved as proposed.
- **Q7.** Frozen prediction table accepted, then reconciled so family-cell lows sum to the stratum totals (N3 low 3, P2 low 2). A clean-band prediction can hold while H6 is unresolved (0–2 for A, B, B+ and C; 0–4 for D; Arm D flagged). H2 is expected "cannot tell" because the predicted gap cannot meet the pre-registered 6-vs-0 decision rule, stricter than McNemar p<0.05.
- **Q8.** Design Q (29 clean + 18 defective = 47 cases). Resolved.

- **Q6.** Tournament mode on critical cases stands, as first agreed. Spend is confirmed (card t149s685): hard cap $50, abort only at $50, Design P is used only when G7 projects Q over $50, no billing gate, billing is fine. `spend_interpretation_confirmed` is `true`. The earlier $16 checkpoint, ~$40 abort guard, ($40, $50] stop-and-ask gap, and GCP-credits billing gate are withdrawn.

**Authoring-failure and G4 gap rules (t150s696, t152s705, chat message t159u, and t163s772; t154s715 is listed as context, not as a rule source):**

- **Card t150s696.** Question: “If the 29 clean templates can't be authored, what should happen?” Selected option: “Stop and ask me”. Returned value: “If the clean templates can't be authored, stop and ask me”. In paraphrase: if the 29 clean templates cannot be authored, G4 fails, Q does not freeze, and the run stops and escalates to Russell. Nothing switches to Design P automatically. Design P is used only when G7 projects Q over $50.
- **Card t152s705.** Question: “Does "stop and ask me" also cover clean templates that get written but fail the distinctness or blinding check?” Selected option: “No, only if they can't be written”. Returned value: “No, stop and ask only if the templates can't be authored”. In paraphrase: a check failure on already-written templates does not itself trigger stop-and-escalate.
- **Decision t159u.** Exact words in t159u (7:08 AM CT, December 4): “the rule goes into the proptocol”. Interpretation, confirmed by Russell on t163s772 (10:03 AM CT, December 4): “the rule” means the template-failure rule Professor recommended on card t154s715 (10:28 PM CT, December 3), which Russell skipped. That card's option label, kept as context, quoted exactly: “Rewrite and recheck; if no 29 can pass, stop and ask me”. Russell did not select that option on the card. Russell's t163s772 confirmation is the basis. t159u came in reply to Professor's 7:07 AM note asking, in paraphrase, whether that rule goes into the protocol. Card t163s772 confirmation: returned value, quoted exactly: “Yes, "the rule" means the rewrite-and-recheck rule: if no set of 29 can pass, stop and ask me”. In paraphrase: the G4 gap rule is pre-registered. If authored clean templates fail the pairwise distinctness check (at least 2 of 7 parameters), the near-miss check (at least 15 of 29), or the authorship-blinding checks, the failing templates are rewritten and rechecked. If no set of 29 can pass, that is treated as a case where the clean templates can't be authored, and the run stops and asks Russell. Nothing switches to Design P automatically. Under P, in paraphrase, the same rewrite-and-recheck path applies, and if no passing clean set can be produced the case is treated as one where the templates can't be authored.
- **Card t163s772 (10:03 AM CT, December 4).** Returned value, quoted exactly: “Yes, "the rule" means the rewrite-and-recheck rule: if no set of 29 can pass, stop and ask me”. In paraphrase: this confirms the interpretation of “the rule” in chat message t159u, as recorded above. On the same card, returned value, quoted exactly: “Do a quick v2.8 fixing the three labels, re-check, then merge PR #1”.
- Combinatorially, 29 clean templates remain feasible: seven parameters with a handful of bands each give far more than 29 rows at pairwise distance ≥ 2, and 15 near-miss cases are only a majority constraint. The remaining risk is qualitative. Templates that differ on paper in two parameters can still look like one case to a reviewer, and "hard enough to tempt a hold" is a judgement, not a hash. There is no generator in the repo yet.

---

## Citations and pins

**All four sources below are VE-verified as of 2026-12-03, about 8:16 PM CT (Verification Engineer). The UiPath speaker names and the model name "Jev" are confirmed.**

1. Lauren Tan, *All Code Is Slop (Except Mine)*, AI Engineer CODE 2026. https://ai.engineer/code/2026/talks/lauren-tan
2. Chibi Vikram and Kevin Bernstein, *Your Automation Is Overthinking It*, AI Engineer CODE 2026. https://ai.engineer/code/2026/talks/uipath
3. *The Lean Language Reference*, **pinned to the 4.37.0-rc2 documentation**: https://lean-lang.org/doc/reference/4.37.0-rc2/ (replaces `/latest/`). The pinned URL was found to resolve (HTTP 200, page names 4.37.0-rc2) when this protocol was written; the VE check preceded the pin, so Verification Engineer should confirm the pinned page's content matches what it verified.
4. *TLC Model Checker*, TLA+ documentation. https://docs.tlapl.us/using:tlc:start. Pin the TLC version in the manifest (CI at main `086352ec` ran TLC 2.19 on Java 21).

**Tool pins at repository main `086352ec`:** Lean 4.37.0-rc2 (commit `97c12b4b3a30da846df0acb6ea9bedffa21428ea`), Lake 5.0.0-src+97c12b4, TLC 2.19, Java 21. Mathlib is not a dependency and has been removed; current main is Lean core only (lakefile packages `[]`; see README CI). The record of that decision, and of the deferred Plan B infra path (only if a Mathlib lemma becomes required), is `docs/adr/ADR-001-mathlib-dependency.md`. Pins for the generator, SQL engine, query and oracle are not yet set; the manifest schema above requires them. Reviewer and Arm D are Debug Examiner, family `unverified`.

**Reproducing the numbers.** Run `python3 power_check.py`. The script now prints, and checks, the figures cited here: 9.8% at 0/29, 15.3% at 1/29, 39.3% at 0/6, the other design-table bounds, and the McNemar values (including 0.03125 at 6 all one way and 0.25 at 3). Hash `power_check.py` into the manifest before freeze.

*The experimental settings are new design choices. The paper reports no results; neither does this protocol.*
