--------------------------- MODULE ReleaseGuard ---------------------------
(***************************************************************************)
(* Release guard: proposal revision, delayed approval delivery,            *)
(* authorization, and execution. StrictMatch controls whether Authorize    *)
(* requires approval = proposal (TRUE) or ignores version binding (FALSE). *)
(*                                                                         *)
(* Negative control (buggy.cfg): stale approval can authorize a revised proposal. *)
(* Fixed config (fixed.cfg): version binding enforced.                     *)
(***************************************************************************)
EXTENDS TLC

CONSTANTS Versions, None, StrictMatch

VARIABLES proposal, approval, approvalPending, authorized, executed

vars == <<proposal, approval, approvalPending, authorized, executed>>

TypeOK ==
  /\ proposal \in Versions \union {None}
  /\ approval \in Versions \union {None}
  /\ approvalPending \in Versions \union {None}
  /\ authorized \in BOOLEAN
  /\ executed \in Versions \union {None}

Init ==
  /\ proposal = None
  /\ approval = None
  /\ approvalPending = None
  /\ authorized = FALSE
  /\ executed = None

NotFinished ==
  executed = None

\* Submit or revise the release proposal while execution has not occurred.
SubmitProposal(v) ==
  /\ NotFinished
  /\ ~authorized
  /\ proposal' = v
  /\ UNCHANGED <<approval, approvalPending, authorized, executed>>

\* Approval is issued but not yet visible to the guard (delayed delivery).
IssueApproval(v) ==
  /\ NotFinished
  /\ ~authorized
  /\ approvalPending' = v
  /\ UNCHANGED <<proposal, approval, authorized, executed>>

\* Delayed delivery: pending approval becomes the on-record approval.
DeliverApproval ==
  /\ NotFinished
  /\ ~authorized
  /\ approvalPending # None
  /\ approval' = approvalPending
  /\ approvalPending' = None
  /\ UNCHANGED <<proposal, authorized, executed>>

CanAuthorize ==
  /\ proposal # None
  /\ approval # None
  /\ ~authorized
  /\ NotFinished
  /\ IF StrictMatch THEN approval = proposal ELSE TRUE

Authorize ==
  /\ CanAuthorize
  /\ authorized' = TRUE
  /\ UNCHANGED <<proposal, approval, approvalPending, executed>>

Execute ==
  /\ authorized
  /\ NotFinished
  /\ executed' = proposal
  /\ UNCHANGED <<proposal, approval, approvalPending, authorized>>

Terminating ==
  /\ executed # None
  /\ UNCHANGED vars

Next ==
  \/ \E v \in Versions: SubmitProposal(v)
  \/ \E v \in Versions: IssueApproval(v)
  \/ DeliverApproval
  \/ Authorize
  \/ Execute
  \/ Terminating

Spec == Init /\ [][Next]_vars

\* Mismatched approval must not authorize or execute a different proposal version.
NoV1ApprovalForV2Proposal ==
  /\ ~(authorized /\ approval = "v1" /\ proposal = "v2")
  /\ ~(executed = "v2" /\ approval = "v1")

\* B6: on-record approval must match proposal when authorized; execution must match approval.
GeneralApprovalMatch ==
  /\ (authorized => approval = proposal)
  /\ (executed # None => approval = executed)

=============================================================================
