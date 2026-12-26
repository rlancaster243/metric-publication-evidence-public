# Fail unless the last counterexample state has proposal and approval in {v1,v2}
# and they differ (orientation-symmetric stale-approval check), and authorized = TRUE.
BEGIN { in_trace = 0; saw_state = 0; finalized = 0 }
/^State [0-9]+: <Initial predicate>/ { in_trace = 1; next }
in_trace && /^State [0-9]+:/ {
  saw_state = 1
  cur_approval = ""
  cur_proposal = ""
  cur_authorized = ""
  next
}
in_trace && /\/\\ approval = "/ {
  if (match($0, /"v[12]"/)) {
    cur_approval = substr($0, RSTART + 1, RLENGTH - 2)
  }
  next
}
in_trace && /\/\\ proposal = "/ {
  if (match($0, /"v[12]"/)) {
    cur_proposal = substr($0, RSTART + 1, RLENGTH - 2)
  }
  next
}
in_trace && /\/\\ authorized = / {
  if (match($0, /(TRUE|FALSE)/)) {
    cur_authorized = substr($0, RSTART, RLENGTH)
  }
  next
}
in_trace && /^[0-9]+ states generated/ { finalize(); exit }
END { if (!finalized) finalize() }
function finalize() {
  if (finalized) return
  finalized = 1
  if (in_trace && saw_state) {
    # The final state's own values only; a missing value must not fall back to the previous state.
    last_approval = cur_approval
    last_proposal = cur_proposal
    last_authorized = cur_authorized
  }
  if (last_approval == "" || last_proposal == "" || last_approval == last_proposal || last_authorized != "TRUE") {
    print "counterexample final state: approval=" last_approval " proposal=" last_proposal " authorized=" last_authorized > "/dev/stderr"
    exit 1
  }
  print "counterexample final state: approval=" last_approval " proposal=" last_proposal " authorized=" last_authorized
  exit 0
}
