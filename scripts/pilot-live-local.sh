#!/usr/bin/env bash
# Operator-run live pilot (plan v3.3 sections d and e). Run on the operator's own machine,
# from a clean checkout of main, never in CI.
#
# Owner ruling: live provider keys never go into GitHub secrets. The keys are read only
# from this shell's environment (DEEPSEEK_API_KEY, GEMINI_API_KEY); this script never
# prints, logs or writes them. The spend go comes only after the G7 dry run
# (docs/G7-DRY-RUN.md) and the owner's go/no-go card.
#
# Usage:
#   export DEEPSEEK_API_KEY=... GEMINI_API_KEY=...   # typed by the operator, not from a file in the repo
#   export MPE_LIVE=1                                # deliberate live switch; this script never sets it
#   cd <repo root>   # paths are repo-relative, as in the manifest
#   scripts/pilot-live-local.sh EXPECTED_HEAD BUDGET_FILE BUDGET_SHA256 TEMPLATE_TABLE TEMPLATE_TABLE_SHA256 [OUT_DIR]
#
# Run 10 extras are optional environment variables. Unset keeps a0a392b1 CLI
# defaults. They do not change the positional argument check (5 or 6 args):
#   MPE_PROMPT_CONDITION=baseline|fix
#   MPE_ARMS=A,B
#   MPE_REPLICATES=3
#   MPE_SKIP_UNUSED_RANKER=1
#   MPE_LOG_RATIONALE=1
#   MPE_RECORD_CELL_SEED=1
#   MPE_RECORD_PROMPT_HASHES=1
#   MPE_RUN10_SPEND_RECORD=/path/to/run10-spend.json
#   MPE_RUN10_CELL=A-baseline
#   MPE_RUN10_INIT_SPEND_RECORD=1   # first cell only; creates the record file
# The $10 ceiling is always pilot/run10/ceiling.json. There is no environment
# variable that overrides the ceiling path or value. A run 10 live run
# (MPE_PROMPT_CONDITION, MPE_RUN10_CELL, MPE_RUN10_INIT_SPEND_RECORD, or
# MPE_ARMS naming only A and/or B, whatever MPE_REPLICATES is) refuses without
# MPE_RUN10_SPEND_RECORD. First cell creates the record and its <record>.init
# marker with MPE_RUN10_INIT_SPEND_RECORD=1; later cells refuse if the record or
# the marker is missing, and init refuses if either exists.
# An operator watch of the same spent_usd field is part of the S4 procedure.
#
# EXPECTED_HEAD is the full commit sha named on the go/no-go card (a commit on main).
# Steps: refuse unless HEAD is that commit, the tree is clean and every switch is present;
# build the Lean binaries; check the budget sha256; build and verify the run manifest; run
# `python3 -E -s -m pilot.cli run --live ...`; pack the run record (never keys, never the
# sealed truth dir) into OUT_DIR.tar.gz with a .sha256 for attaching to the go/no-go record.
# Requires GNU coreutils (sha256sum), git, lake and python3.
set -euo pipefail

die() { echo "pilot-live-local: $*" >&2; exit 1; }

[ "$#" -ge 5 ] && [ "$#" -le 6 ] || die "usage: $0 EXPECTED_HEAD BUDGET_FILE BUDGET_SHA256 TEMPLATE_TABLE TEMPLATE_TABLE_SHA256 [OUT_DIR]"
expected_head=$(printf '%s' "$1" | tr 'A-F' 'a-f')
budget_file=$2
budget_sha256=$(printf '%s' "$3" | tr 'A-F' 'a-f')
template_table=$4
template_table_sha256=$5

repo_root=$(git rev-parse --show-toplevel)
[ "$(pwd -P)" = "$(cd "$repo_root" && pwd -P)" ] || die "refusing: run from the repo root ($repo_root)"

# Never in CI: the live call is refused there by design.
if [ -n "${CI:-}" ] || [ -n "${GITHUB_ACTIONS:-}" ]; then
  die "refusing: the live run is operator-run locally, never in CI"
fi

# Switches, by name only (values are never echoed).
missing=()
for name in DEEPSEEK_API_KEY GEMINI_API_KEY; do
  [ -n "${!name:-}" ] || missing+=("$name")
done
[ "${MPE_LIVE:-}" = "1" ] || missing+=("MPE_LIVE=1")
[ "${#missing[@]}" -eq 0 ] || die "refusing; missing: ${missing[*]}"

# The manifest pins git_head; a dirty tree would not match what it pins. Untracked files
# count too: python -m puts the repo root first on the import path, so they could shadow code.
[ -z "$(git status --porcelain --untracked-files=all)" ] || die "refusing: working tree has uncommitted or untracked files"
head_sha=$(git rev-parse HEAD)
[ "$head_sha" = "$expected_head" ] || die "refusing: HEAD $head_sha is not the go/no-go card commit $expected_head"
echo "pilot-live-local: HEAD $head_sha"

out_dir=${6:-pilot-run-out-${head_sha:0:12}}
while [ "${#out_dir}" -gt 1 ] && [ "${out_dir%/}" != "$out_dir" ]; do out_dir=${out_dir%/}; done
case "$out_dir" in ""|/|.|..) die "refusing: bad output directory '$out_dir'" ;; esac
for p in "$out_dir" "$out_dir.tar.gz" "$out_dir.tar.gz.sha256"; do
  [ ! -e "$p" ] || die "refusing: $p already exists"
done

# Steps that do not call providers run without the keys or the live switch in their env.
nokeys() { env -u DEEPSEEK_API_KEY -u GEMINI_API_KEY -u MPE_LIVE "$@"; }

# 1. Build the Lean binaries (same lean-toolchain + lake-manifest.json as CI).
nokeys lake build
test -x .lake/build/bin/retention || die "missing .lake/build/bin/retention"
test -x .lake/build/bin/guard || die "missing .lake/build/bin/guard"

# 2. Budget sha256 (raw bytes, the hash pilot/live.py load_budget checks).
test -f "$budget_file" || die "budget file $budget_file not found"
actual=$(sha256sum -- "$budget_file" | cut -d' ' -f1)
[ "$actual" = "$budget_sha256" ] || die "budget file sha256 $actual does not match the go/no-go card hash"

# 3. Build and verify the run manifest (pins git_head, prompts, prices, formal pins, table and budget hashes).
work=$(mktemp -d)
sealed_dir="$work/mpe-sealed"
manifest="$work/run-manifest.json"
nokeys python3 -E -s -m pilot.cli manifest-build --table "$template_table" \
  --table-sha256 "$template_table_sha256" --budget-sha256 "$budget_sha256" --out "$manifest"
nokeys python3 -E -s -m pilot.cli manifest-verify --manifest "$manifest" --table "$template_table"

# 4. Live run. pilot/cli.py run refuses unless --live, MPE_LIVE=1, the budget file matching
#    its sha256, a manifest pinning that budget, both keys and both built binaries are present.
#    Run 10 extras are forwarded from the environment; empty run10_args is a no-op.
#    No MPE_RUN10_CEILING: live run 10 always uses pilot/run10/ceiling.json.
run10_args=()
if [ -n "${MPE_PROMPT_CONDITION:-}" ]; then
  run10_args+=(--prompt-condition "$MPE_PROMPT_CONDITION")
fi
if [ -n "${MPE_ARMS:-}" ]; then
  run10_args+=(--arms "$MPE_ARMS")
fi
if [ -n "${MPE_REPLICATES:-}" ]; then
  run10_args+=(--replicates "$MPE_REPLICATES")
fi
if [ "${MPE_SKIP_UNUSED_RANKER:-}" = "1" ]; then
  run10_args+=(--skip-unused-ranker)
fi
if [ "${MPE_LOG_RATIONALE:-}" = "1" ]; then
  run10_args+=(--log-rationale)
fi
if [ "${MPE_RECORD_CELL_SEED:-}" = "1" ]; then
  run10_args+=(--record-cell-seed)
fi
if [ "${MPE_RECORD_PROMPT_HASHES:-}" = "1" ]; then
  run10_args+=(--record-prompt-hashes)
fi
run10_live=0
if [ -n "${MPE_PROMPT_CONDITION:-}" ] || [ -n "${MPE_RUN10_CELL:-}" ] || [ "${MPE_RUN10_INIT_SPEND_RECORD:-}" = "1" ]; then
  run10_live=1
fi
# S8 N1: an arm selection of only A and/or B is run 10 whatever MPE_REPLICATES is
# (same rule as pilot/live.py run10_live_selected). Spaces and empty entries are
# ignored, as pilot.cli parse_arm_list ignores them.
if [ -n "${MPE_ARMS:-}" ]; then
  arms_ab_only=1
  arms_seen=0
  IFS=',' read -r -a arm_list <<< "$MPE_ARMS"
  for arm in "${arm_list[@]}"; do
    arm=${arm//[[:space:]]/}
    [ -n "$arm" ] || continue
    arms_seen=1
    case "$arm" in
      A|B) ;;
      *) arms_ab_only=0 ;;
    esac
  done
  if [ "$arms_seen" -eq 1 ] && [ "$arms_ab_only" -eq 1 ]; then
    run10_live=1
  fi
fi
if [ "$run10_live" -eq 1 ]; then
  [ -n "${MPE_RUN10_SPEND_RECORD:-}" ] || die "refusing: run 10 live requires MPE_RUN10_SPEND_RECORD"
fi
if [ -n "${MPE_RUN10_SPEND_RECORD:-}" ]; then
  run10_args+=(--run10-spend-record "$MPE_RUN10_SPEND_RECORD")
fi
if [ -n "${MPE_RUN10_CELL:-}" ]; then
  run10_args+=(--run10-cell "$MPE_RUN10_CELL")
fi
if [ "${MPE_RUN10_INIT_SPEND_RECORD:-}" = "1" ]; then
  run10_args+=(--run10-init-spend-record)
fi
run_rc=0
python3 -E -s -m pilot.cli run --live --budget-file "$budget_file" --budget-sha256 "$budget_sha256" \
  --table "$template_table" --manifest "$manifest" \
  --out "$out_dir" --sealed-dir "$sealed_dir" \
  --retention-bin "$PWD/.lake/build/bin/retention" --guard-bin "$PWD/.lake/build/bin/guard" \
  "${run10_args[@]}" || run_rc=$?

# 5. Run record only: decisions, seal, manifest, call log, spend ledger, summary.
#    Never keys and never the sealed truth dir. Packed even when the run fails, so a
#    partial spend ledger and call log are kept.
record=()
for f in decisions.jsonl decisions.sha256 manifest.json calls.jsonl spend.jsonl summary.json; do
  if [ -f "$out_dir/$f" ]; then record+=("$out_dir/$f"); else echo "pilot-live-local: warning: $out_dir/$f missing" >&2; fi
done
for f in rationale.jsonl prompt_hashes.jsonl; do
  if [ -f "$out_dir/$f" ]; then record+=("$out_dir/$f"); fi
done
[ "${#record[@]}" -gt 0 ] || die "live run exited $run_rc; no run record files in $out_dir"
tar -czf "$out_dir.tar.gz" -- "${record[@]}"
sha256sum -- "$out_dir.tar.gz" > "$out_dir.tar.gz.sha256"
echo "pilot-live-local: run record $out_dir.tar.gz ($(cut -d' ' -f1 "$out_dir.tar.gz.sha256"))"
echo "pilot-live-local: sealed truth kept locally at $sealed_dir (do not upload or commit)"
[ "$run_rc" -eq 0 ] || die "live run exited $run_rc (partial run record packed above)"
