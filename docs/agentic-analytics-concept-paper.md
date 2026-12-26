> **Status.** This concept paper is the pre-execution framing document. See [`../README.md`](../README.md) and [`PROFESSOR-RUN14B-TO-RUN17-SYNTHESIS.md`](PROFESSOR-RUN14B-TO-RUN17-SYNTHESIS.md) for the executed benchmark results. Runs `10`–`12` are the synthetic pilots. Runs `14b-v2`–`17` use real public NYC TLC data from `2021`–`2026`. Those runs cover `1,020` sealed evaluation cases.

# What Evidence Justifies Publishing an Agent-Generated Metric?

Research concept paper · Reconstructed draft · December 3, 2026

## Abstract

An analyst receives a plausible retention rate from an agent. Who entered the denominator? Which event counted as a return? Did the published number come from the reviewed query? This paper proposes binding each material claim to evidence that could expose an error, and binding that evidence to a specific release. A fast model may prioritize ambiguous findings, a reasoning model may investigate, and executable checks may establish selected properties. The open question is whether these additions improve publication decisions beyond independent reconciliation at an acceptable cost. The companion protocol specifies a synthetic pilot. The paper reports no experimental results.

## From software engineering to analytical practice

Lauren Tan describes turning recurring engineering failures into executable constraints. UiPath demonstrates Jev making bounded decisions inside a larger workflow, including reranking retrieved documents and handing complex cases to a reasoning agent. These demonstrations motivate the proposal. Whether the practices transfer to analytical work requires its own evidence. An analytical output can satisfy every implementation test while answering the wrong business question. A metric owner must establish what the measure means before an agent can test its implementation. [1, 2]

For a working analyst, the proposed unit of review is one claim on one release. A decision to publish should identify an observation that could contradict the claim, how the analyst looked for that observation, and what remains unknown. This gives the reviewer something concrete to rerun when the definition, query or data changes.

## A claim that can be checked

Consider a cohort C of distinct eligible users who first activated during a specified UTC enrollment period. A member counts as retained if a qualifying return occurred after their own activation and at or before its seventh-day anniversary. All users need a full follow-up window in the frozen input. Incomplete coverage calls for a hold. An empty cohort yields an undefined rate.

Let E contain the users who satisfy the return condition and let R = C ∩ E. Each element of R is in C by definition of intersection. For finite, nonempty C, this implies 0 ≤ |R| / |C| ≤ 1. This is a mathematical theorem about the definition. Lean can check a formal proof of it. Establishing that the SQL actually computes R requires examining the implementation and data. [3]

Suppose Ana and Bo should be retained while the query returns Ana and Cy. The count agrees and all three people may belong to C. The rate and subset check both pass. Comparing retained identities against an independently derived event history exposes the swap. If both calculations read the same incomplete snapshot, even their member-level agreement can be misleading. An independent partition manifest provides evidence for a different claim: that the required events were available. A useful check has a specific failure it can reveal.

## Proposed workflow

The analyst freezes the population, grain, time boundaries, source snapshot and intended use with the metric owner. A bounded command-line tool executes the candidate and records the query version, snapshot, result and coverage checks. A separately implemented reference calculation reconciles member identities and the rate. Where scanning is expensive, group checks on one frozen snapshot and record bytes scanned. Keep the oracle independent of candidate logic.

System One names the fast judgment role. A model such as Jev may prioritize optional evidence within a review budget. System Two names the reasoning role. It may investigate conflicting evidence, cite receipts and suggest a correction. Mandatory discrepancies and missing receipts always reach the reviewer. A correction creates a new candidate and invalidates checks that depended on the old version.

Formal tools cover narrower questions. Lean can check the set theorem. At design time a TLA+ specification can model a release guard, and TLC can explore a finite configuration for a sequence in which a delayed approval for version one releases version two. An integration test can replay that sequence against the actual implementation. Each artifact establishes evidence at its own level. The reviewer makes the publication decision against the particular definition and release. [3, 4]

## Hypotheses and competing explanations

The primary prediction is fewer incorrect publications at comparable review cost without an unacceptable increase in holds on correct releases. A second prediction is greater issue discovery at fixed review time from ranking optional evidence. A third is that a reusable proof or release-state check can justify its initial engineering cost across multiple releases.

Independent member-level reconciliation may already catch nearly every numerical fault. A fixed severity rule may equal a learned ranker. A formal proof may encode the wrong business definition. A synthetic benchmark may favor the designer’s checks simply because the designer selected the faults. The experiment therefore compares each addition separately, includes valid releases, withholds labels until scoring, and reports outcomes by fault family.

## What would change the conclusion?

For every improved decision, identify the first receipt or check that exposed the defect. Record incorrect publications, unwarranted holds, unresolved investigations, review time and compute. If ordinary reconciliation performs equally well at lower cost, retain it for this setting. If version binding prevents stale approval while ranking adds no value, credit the release guard specifically. A successful synthetic pilot warrants replication on a new metric with independently chosen faults. It cannot estimate a production error rate. The contribution of this work will be a defensible account of which evidence an analyst should gather before another person acts on a number.

## Sources

1. Lauren Tan, *All Code Is Slop (Except Mine)*, AI Engineer CODE 2026. https://ai.engineer/code/2026/talks/lauren-tan
2. Chibi Vikram and Kevin Bernstein, *Your Automation Is Overthinking It*, AI Engineer CODE 2026. https://ai.engineer/code/2026/talks/uipath
3. *The Lean Language Reference*. https://lean-lang.org/doc/reference/latest/
4. *TLC Model Checker*, TLA+ documentation. https://docs.tlapl.us/using:tlc:start

The attendee’s *Agentic Analytics — AI Engineer Summit* notes supply the proposed analytics adaptation and versioned-approval example. The experimental settings are new design choices.
