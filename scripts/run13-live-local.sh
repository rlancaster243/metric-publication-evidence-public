#!/usr/bin/env bash
# Operator-run local live Run 13 full-ladder experiment (Protocol v2 H1-H7 + Plan v3.3 H8).
# Run ONLY on the operator's machine from a clean git checkout, never in CI.
#
# Owner ruling: live provider keys never go into GitHub secrets. Keys are read only from
# the operator's shell environment (DEEPSEEK_API_KEY, GEMINI_API_KEY); this script never
# prints, logs, or writes them.
#
# Usage:
#   export DEEPSEEK_API_KEY=... GEMINI_API_KEY=...
#   export MPE_LIVE=1
#   scripts/run13-live-local.sh EXPECTED_HEAD TEMPLATE_TABLE TEMPLATE_TABLE_SHA256 [OUT_DIR]
#
# Optional environment variables:
#   MPE_RUN13_ARMS=A,B,B+,C,C-shuf,D,I   (default: all 7 arms)
#   MPE_RUN13_REPLICATES=1               (positive odd integer; default: 1)
#   MPE_RUN13_DESIGN=Q                   (Q or P; default: Q)
#   MPE_RUN13_SEED=0                     (default: 0)
set -euo pipefail

die() { echo "run13-live-local: $*" >&2; exit 1; }

[ "$#" -ge 3 ] && [ "$#" -le 4 ] || die "usage: $0 EXPECTED_HEAD TEMPLATE_TABLE TEMPLATE_TABLE_SHA256 [OUT_DIR]"
expected_head=$(printf '%s' "$1" | tr 'A-F' 'a-f')
template_table=$2
template_table_sha256=$(printf '%s' "$3" | tr 'A-F' 'a-f')

repo_root=$(git rev-parse --show-toplevel)
[ "$(pwd -P)" = "$(cd "$repo_root" && pwd -P)" ] || die "refusing: run from the repo root ($repo_root)"

if [ -n "${CI:-}" ] || [ -n "${GITHUB_ACTIONS:-}" ]; then
  die "refusing: live runs are operator-run locally, never in CI"
fi

missing=()
for name in DEEPSEEK_API_KEY GEMINI_API_KEY; do
  [ -n "${!name:-}" ] || missing+=("$name")
done
[ "${MPE_LIVE:-}" = "1" ] || missing+=("MPE_LIVE=1")
[ "${#missing[@]}" -eq 0 ] || die "refusing; missing: ${missing[*]}"

[ -z "$(git status --porcelain --untracked-files=all)" ] || die "refusing: working tree has uncommitted or untracked files"
head_sha=$(git rev-parse HEAD)
[ "$head_sha" = "$expected_head" ] || die "refusing: HEAD $head_sha is not $expected_head"
echo "run13-live-local: HEAD $head_sha"

out_dir=${4:-run13-live-out-${head_sha:0:12}}
while [ "${#out_dir}" -gt 1 ] && [ "${out_dir%/}" != "$out_dir" ]; do out_dir=${out_dir%/}; done
case "$out_dir" in ""|/|.|..) die "refusing: bad output directory '$out_dir'" ;; esac
for p in "$out_dir" "$out_dir.tar.gz" "$out_dir.tar.gz.sha256"; do
  [ ! -e "$p" ] || die "refusing: $p already exists"
done

nokeys() { env -u DEEPSEEK_API_KEY -u GEMINI_API_KEY -u MPE_LIVE "$@"; }

# 1. Build Lean binaries (retention + guard) from pinned toolchain.
nokeys lake build
test -x .lake/build/bin/retention || die "missing .lake/build/bin/retention"
test -x .lake/build/bin/guard || die "missing .lake/build/bin/guard"

# 2. Verify template table file hash and Run 13 ceiling ($50.00 hard cap).
test -f "$template_table" || die "template table $template_table not found"
actual_table_sha=$(sha256sum -- "$template_table" | cut -d' ' -f1)
[ "$actual_table_sha" = "$template_table_sha256" ] || die "template table sha256 $actual_table_sha != $template_table_sha256"
test -f pilot/run13/ceiling.json || die "missing pilot/run13/ceiling.json"

# 3. Verify Gate G4 offline before any live call.
nokeys python3 -B -E -s -m pilot.cli g4 --table "$template_table" >/dev/null

work=$(mktemp -d)
sealed_dir="$work/mpe-run13-sealed"

arms=${MPE_RUN13_ARMS:-A,B,B+,C,C-shuf,D,I}
replicates=${MPE_RUN13_REPLICATES:-1}
design=${MPE_RUN13_DESIGN:-Q}
seed=${MPE_RUN13_SEED:-0}

run_rc=0
python3 -B -E -s -m pilot.run13.runner \
  --live \
  --table "$template_table" \
  --table-sha256 "$template_table_sha256" \
  --out-dir "$out_dir" \
  --sealed-dir "$sealed_dir" \
  --arms "$arms" \
  --replicates "$replicates" \
  --design "$design" \
  --seed "$seed" \
  --ceiling pilot/run13/ceiling.json \
  --retention-bin "$PWD/.lake/build/bin/retention" \
  --guard-bin "$PWD/.lake/build/bin/guard" || run_rc=$?

# 4. Pack aggregate + run record only (never keys, never sealed truth dir).
record=()
for f in decisions.jsonl decisions.sha256 calls.jsonl spend.jsonl run13_spend.json run13_agg.json run_summary.json; do
  if [ -f "$out_dir/$f" ]; then record+=("$out_dir/$f"); fi
done
[ "${#record[@]}" -gt 0 ] || die "live run exited $run_rc; no run record files in $out_dir"
tar -czf "$out_dir.tar.gz" -- "${record[@]}"
sha256sum -- "$out_dir.tar.gz" > "$out_dir.tar.gz.sha256"
echo "run13-live-local: packed $out_dir.tar.gz ($(cut -d' ' -f1 "$out_dir.tar.gz.sha256"))"
echo "run13-live-local: sealed truth kept locally at $sealed_dir (do not commit)"
[ "$run_rc" -eq 0 ] || die "live run exited $run_rc (partial record packed above)"
