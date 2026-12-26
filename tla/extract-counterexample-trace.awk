# Extract guard replay steps from a TLC counterexample log (ReleaseGuard.tla).
# Emits one replay step per TLC transition (submit/issue lines include version tags).
# Fails closed (exit 1, nothing further printed) if a submit/issue state ends without
# yielding its version, so a stale `pending` can never attach to a later state.
BEGIN { in_trace = 0; pending = ""; failed = 0 }
function fail(why) {
  print "extract-counterexample-trace: " why > "/dev/stderr"
  failed = 1
  exit 1
}
/^State [0-9]+: <Initial predicate>/ { in_trace = 1; next }
in_trace && /^[0-9]+ states generated/ { exit }
in_trace && /^State [0-9]+:/ && pending != "" {
  fail("state header reached while a " pending " step still lacked its version")
}
in_trace && /^State [0-9]+: <SubmitProposal/ { pending = "submit"; next }
in_trace && /^State [0-9]+: <IssueApproval/ { pending = "issue"; next }
in_trace && /^State [0-9]+: <DeliverApproval/ { print "deliver"; next }
in_trace && /^State [0-9]+: <Authorize/ { print "authorize"; next }
in_trace && /^State [0-9]+: <Execute/ { print "execute"; next }
in_trace && pending == "submit" && /\/\\ proposal = "/ {
  if (match($0, /"[^"]+"/)) {
    print "submit:" substr($0, RSTART + 1, RLENGTH - 2)
    pending = ""
  } else {
    fail("submit state without a quoted proposal version")
  }
  next
}
in_trace && pending == "issue" && /\/\\ approvalPending = "/ {
  if (match($0, /"[^"]+"/)) {
    print "issue:" substr($0, RSTART + 1, RLENGTH - 2)
    pending = ""
  } else {
    fail("issue state without a quoted approvalPending version")
  }
  next
}
END {
  if (!failed && pending != "") {
    print "extract-counterexample-trace: trace ended while a " pending " step still lacked its version" > "/dev/stderr"
    exit 1
  }
}
