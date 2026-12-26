--------------------------- MODULE PipelineLoad ---------------------------
EXTENDS Naturals, FiniteSets

CONSTANTS BugS1, BugS2, BugS3, BugS4
\* Two ordered partitions, each with an initial attempt and a retry.
\* Partition 2 is a late zone/day range with an out-of-month row.
Parts == 1..2
Attempts == 1..2
Late == 2

VARIABLES pending, rows, fills, quarantined, watermark, snapshot
vars == <<pending, rows, fills, quarantined, watermark, snapshot>>

Init ==
  /\ pending = {}
  /\ rows = [p \in Parts |-> {}]
  /\ fills = 0
  /\ quarantined = FALSE
  /\ watermark = 0
  /\ snapshot = [done |-> FALSE, busy |-> {}]

Begin(p,a) ==
  /\ a \notin rows[p]
  /\ <<p,a>> \notin pending
  /\ pending' = pending \union {<<p,a>>}
  /\ UNCHANGED <<rows, fills, quarantined, watermark, snapshot>>

\* A losing attempt finishes without appending unless the retry guard fails.
Finish(p,a) ==
  /\ <<p,a>> \in pending
  /\ pending' = pending \ {<<p,a>>}
  /\ rows' = IF rows[p] = {} \/ BugS1
             THEN [rows EXCEPT ![p] = @ \union {a}] ELSE rows
  /\ UNCHANGED <<fills, quarantined, watermark, snapshot>>

\* Replay of the same late commit (same attempt, same range).
Backfill ==
  /\ rows[Late] # {}
  /\ fills < 2
  /\ fills = 0 \/ BugS2
  /\ fills' = fills + 1
  /\ UNCHANGED <<pending, rows, quarantined, watermark, snapshot>>

Quarantine ==
  /\ ~quarantined
  /\ quarantined' = TRUE
  /\ UNCHANGED <<pending, rows, fills, watermark, snapshot>>

Covered(w) ==
  \A p \in 1..w: rows[p] # {} /\ (p # Late \/ quarantined)

Advance ==
  /\ watermark < 2
  /\ Covered(watermark + 1) \/ BugS3
  /\ watermark' = watermark + 1
  /\ UNCHANGED <<pending, rows, fills, quarantined, snapshot>>

Publish ==
  /\ \A p \in Parts: rows[p] # {}
  /\ pending = {} \/ BugS4
  /\ snapshot' = [done |-> TRUE, busy |-> pending]
  /\ UNCHANGED <<pending, rows, fills, quarantined, watermark>>

Next ==
  \/ /\ ~snapshot.done
     /\ \/ \E p \in Parts, a \in Attempts: Begin(p,a) \/ Finish(p,a)
        \/ Backfill
        \/ Quarantine
        \/ Advance
        \/ Publish
  \/ /\ snapshot.done
     /\ UNCHANGED vars

Spec == Init /\ [][Next]_vars

CommittedRowsFromOneAttempt == \A p \in Parts: Cardinality(rows[p]) <= 1
BackfillRangeCommittedOnce == fills <= 1
WatermarkLeCommittedCoverage == Covered(watermark)
PublishAfterAllCommits == ~snapshot.done \/ snapshot.busy = {}
=============================================================================
