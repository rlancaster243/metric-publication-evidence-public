> **Historical status.** This file is a pre-Run `14` LeanBot proposal. [`.github/workflows/leanbot.yml`](../.github/workflows/leanbot.yml) supersedes it. See the `## CI` ledger in [`../README.md`](../README.md).

[register: ste-core]
# Proposed Pipeline comparator job for Run 14

The Delivery Engineer must get Russell's approval before any workflow change.
Add this job under the existing `jobs` key in `.github/workflows/leanbot.yml`.
Keep the Retention job, triggers, and workflow permissions unchanged.

The job checks eight theorems in `Pipeline`.
It uses the same action pins and Lean checksum as the Retention job.
Each job installs Lean on its own runner.
The Pipeline job needs only read access to the repository contents.
It uses no live keys or secrets.

## Select the comparison mode

The job uses bootstrap mode only if the base has no `formal-pipeline/` directory.
If the directory exists without `Spec/Challenge.lean`, the job fails.

In bootstrap mode, the job checks both head specifications against `Pipeline/Invariants.lean` byte for byte.
It takes the harness and both specifications from the head.
The summary identifies this mode because it gives no independent base comparison.

In base-vs-head mode, the job takes the harness from the base.
The job rejects changes to any trusted harness file.
Use a separate review process for intentional harness updates.
After the checks, the job copies the base harness files as an extra precaution.
The head solution must match the head `Pipeline/Invariants.lean` byte for byte.
The base challenge is the fixed reference, so it can differ from the changed Pipeline source.
After the gates run, the job replaces the head challenge with the base copy.
The comparator then checks the head solution against the base challenge.

Both initial specifications match `Pipeline/Invariants.lean` byte for byte.
This file has no imports.
The Pipeline package has no `Spec.FSet` module.
So `GateCheck.lean` scans only `Spec.Challenge`.
The solution gate rejects all dependencies on `sorryAx`.

Test f changes the local theorem name inside `namespace Pipeline`.
It adds a theorem with the original local name in `Spec.Aux`.
The gate must report that `Pipeline.checkS1_iff` is missing.

## Known limits

The proposed Pipeline job follows the design of the Retention job.
Before the comparator step, the gates run Lean code from the pull request.
The gates and the comparator use the same writable workspace on the runner.
Thus, the head code can change the trusted comparison files.
The existing Retention job has the same limit.
Stronger isolation needs a separate change for both jobs.
Russell must decide whether to make that change.

Three deliberate differences from Retention make only the Pipeline job stricter.

- The harness check prevents a weaker harness from becoming the next base.
- The directory check prevents an incomplete base from triggering bootstrap mode.
- The byte comparisons detect specifications that no longer match the Pipeline source.

## Add the job

```yaml
  comparator-pipeline:
    if: github.event.pull_request.head.repo.full_name == github.repository
    runs-on: ubuntu-24.04
    timeout-minutes: 30
    permissions:
      contents: read
    env:
      MPE_LIVE: "0"
      LEAN_URL: https://github.com/leanprover/lean4/releases/download/v4.37.0-rc2/lean-4.37.0-rc2-linux.tar.zst
      LEAN_SHA256: 21f6c1950765a2fcfd34d9925904fe0032f85ca0601df147037b38b3fe0a1ce6
    steps:
      - name: Checkout base
        uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683 # v4.2.2
        with:
          ref: ${{ github.event.pull_request.base.sha }}
          path: base
          persist-credentials: false
      - name: Checkout head
        uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683 # v4.2.2
        with:
          ref: ${{ github.event.pull_request.head.sha }}
          path: head
          persist-credentials: false
      - name: Install pinned Lean toolchain
        id: lean
        working-directory: head
        run: |
          set -euo pipefail
          curl --fail --location --silent --show-error --retry 3 \
            --output lean-4.37.0-rc2-linux.tar.zst.part "${LEAN_URL}"
          echo "${LEAN_SHA256}  lean-4.37.0-rc2-linux.tar.zst.part" | sha256sum -c -
          mv lean-4.37.0-rc2-linux.tar.zst.part lean-4.37.0-rc2-linux.tar.zst
          zstd -dc lean-4.37.0-rc2-linux.tar.zst | tar -xf -
          rm -f lean-4.37.0-rc2-linux.tar.zst
          LEAN_ROOT="$(find . -maxdepth 1 -type d -name 'lean-*' | head -n1)"
          if [ -z "$LEAN_ROOT" ] || [ ! -x "$LEAN_ROOT/bin/lean" ]; then
            echo "Lean unpack failed: expected lean-*/bin/lean under $PWD" >&2
            ls -la
            exit 1
          fi
          echo "$(cd "$LEAN_ROOT" && pwd)/bin" >> "$GITHUB_PATH"
          export PATH="$LEAN_ROOT/bin:$PATH"
          lean --version
          lake --version
      - name: Use base-branch harness files (Lake config, comparator.json, Gate*.lean)
        working-directory: head/formal-pipeline
        run: |
          set -euo pipefail
          BASE_FORMAL="$GITHUB_WORKSPACE/base/formal-pipeline"
          if [ ! -e "$BASE_FORMAL" ] && [ ! -L "$BASE_FORMAL" ]; then
            echo "Bootstrap: the base has no formal-pipeline directory. Use the head harness."
            exit 0
          fi
          if [ ! -f "$BASE_FORMAL/Spec/Challenge.lean" ]; then
            echo "Incomplete base: formal-pipeline/Spec/Challenge.lean is missing. Bootstrap is prohibited." >&2
            exit 1
          fi
          harness=(lakefile.toml lake-manifest.json lean-toolchain comparator.json
                   GateCheck.lean GateCheckSolution.lean GateVerifyTheoremSet.lean GateWalker.lean)
          if [ -e "$BASE_FORMAL/lakefile.lean" ] || [ -L "$BASE_FORMAL/lakefile.lean" ]; then
            harness+=(lakefile.lean)
          elif [ -e lakefile.lean ] || [ -L lakefile.lean ]; then
            echo "PR adds trusted harness file lakefile.lean. Use a separate review process." >&2
            exit 1
          fi
          for f in "${harness[@]}"; do
            if [ ! -f "$BASE_FORMAL/$f" ] || [ -L "$BASE_FORMAL/$f" ]; then
              echo "Invalid or missing trusted harness file on base: $f" >&2
              exit 1
            fi
            if [ ! -f "$f" ] || [ -L "$f" ] || ! cmp -s "$BASE_FORMAL/$f" "$f" ||
               [ "$(stat -c %a "$BASE_FORMAL/$f")" != "$(stat -c %a "$f")" ]; then
              echo "PR changes trusted harness file $f. Use a separate review process." >&2
              exit 1
            fi
          done
          for f in "${harness[@]}"; do
            cp --remove-destination -- "$BASE_FORMAL/$f" "$f"
          done
      - name: Check head specifications against Pipeline source
        working-directory: head/formal-pipeline
        run: |
          set -euo pipefail
          BASE_FORMAL="$GITHUB_WORKSPACE/base/formal-pipeline"
          specs=(Spec/Solution.lean)
          if [ ! -e "$BASE_FORMAL" ] && [ ! -L "$BASE_FORMAL" ]; then
            specs+=(Spec/Challenge.lean)
          fi
          for spec in "${specs[@]}"; do
            if ! cmp -s ../Pipeline/Invariants.lean "$spec"; then
              echo "Head $spec must match head Pipeline/Invariants.lean byte for byte." >&2
              exit 1
            fi
          done
      - name: Sorry gate (Mesh ruling — source)
        working-directory: head/formal-pipeline
        run: |
          set -euo pipefail
          if grep -rwE 'sorry|admit' Spec/Solution*.lean; then
            echo "Sorry gate failed: Spec/Solution* must contain no sorry or admit" >&2
            exit 1
          fi
          echo "Sorry gate: Spec/Solution* has no sorry or admit"
          echo "Sorry gate: Spec/Challenge.lean sorry/admit only in theorem bodies — enforced by Lean environment walk (next step)"
      - name: Sorry gate (Lean environment walk + theorem set)
        working-directory: head/formal-pipeline
        run: |
          set -euo pipefail
          lake build 2>&1 | tee gate-build.log
          lake env lean GateCheck.lean 2>&1 | tee gate-challenge.log
          lake env lean GateCheckSolution.lean 2>&1 | tee gate-solution.log
          lake env lean GateVerifyTheoremSet.lean 2>&1 | tee gate-theorem-set.log
      - name: Sorry gate negative tests (expected failure)
        working-directory: head/formal-pipeline
        run: |
          set -euo pipefail
          cp Spec/Challenge.lean Spec/Challenge.lean.gatebak
          restore_challenge() {
            mv Spec/Challenge.lean.gatebak Spec/Challenge.lean
            if [ -f Spec/Solution.lean.gatebak ]; then
              mv Spec/Solution.lean.gatebak Spec/Solution.lean
            fi
          }
          trap restore_challenge EXIT
          run_negative() {
            local id="$1"
            local scratch="$2"
            local expect_name="$3"
            cp Spec/Challenge.lean.gatebak Spec/Challenge.lean
            printf '\nnamespace GateNeg\n%s\nend GateNeg\n' "$scratch" >> Spec/Challenge.lean
            lake clean
            set +e
            lake build 2>&1 | tee "gate-negative-build-${id}.log"
            build_rc=$?
            lake env lean GateCheck.lean 2>&1 | tee "gate-negative-${id}.log"
            gate_rc=$?
            set -e
            if [ "$build_rc" -ne 0 ]; then
              echo "Sorry gate negative test ${id} failed: expected scratch module to build (build_rc=${build_rc})" >&2
              exit 1
            fi
            if [ "$gate_rc" -eq 0 ]; then
              echo "Sorry gate negative test ${id} failed: expected gate to fail (gate_rc=0)" >&2
              exit 1
            fi
            fail_line="$(grep -m1 'Sorry gate failed:' "gate-negative-${id}.log" || true)"
            if [ -z "$fail_line" ]; then
              echo "Sorry gate negative test ${id} failed: log must contain a Sorry gate failed line" >&2
              exit 1
            fi
            actual_name="${fail_line##*Sorry gate failed: }"
            actual_name="${actual_name%%[[:space:]]*}"
            if [ -z "$expect_name" ]; then
              echo "Sorry gate negative test ${id} failed: expected failure name is empty" >&2
              exit 1
            fi
            if [ "$actual_name" != "$expect_name" ]; then
              echo "Sorry gate negative test ${id} failed: expected Sorry gate failed: ${expect_name}, got: ${actual_name}" >&2
              exit 1
            fi
            echo "Sorry gate negative test ${id} passed (build_rc=${build_rc}, gate_rc=${gate_rc}, line=Sorry gate failed: ${expect_name})"
          }
          run_theorem_set_negative() {
            cp Spec/Solution.lean Spec/Solution.lean.gatebak
            grep -qx "namespace Pipeline" Spec/Solution.lean
            grep -q "^theorem checkS1_iff " Spec/Solution.lean
            sed -i 's/^theorem checkS1_iff /theorem checkS1_iff_gatebak /' Spec/Solution.lean
            printf '\nnamespace Spec.Aux\ntheorem checkS1_iff : True := trivial\nend Spec.Aux\n' >> Spec/Solution.lean
            lake clean
            set +e
            lake build 2>&1 | tee gate-negative-build-f.log
            build_rc=$?
            lake env lean GateVerifyTheoremSet.lean 2>&1 | tee gate-negative-f.log
            gate_rc=$?
            set -e
            mv Spec/Solution.lean.gatebak Spec/Solution.lean
            if [ "$build_rc" -ne 0 ]; then
              echo "Sorry gate negative test f failed: expected scratch Solution to build (build_rc=${build_rc})" >&2
              exit 1
            fi
            if [ "$gate_rc" -eq 0 ]; then
              echo "Sorry gate negative test f failed: expected theorem-set gate to fail (gate_rc=0)" >&2
              exit 1
            fi
            fail_line="$(grep -Fm1 'Sorry gate failed: comparator.json theorem_names entry `Pipeline.checkS1_iff` missing' gate-negative-f.log || true)"
            if [ -z "$fail_line" ]; then
              echo "Sorry gate negative test f failed: log must contain missing Pipeline.checkS1_iff entry failure" >&2
              exit 1
            fi
            echo "Sorry gate negative test f passed (alias in Spec.Aux does not satisfy theorem_names entry)"
          }
          run_negative a '@[simp] def gateScratchA : Nat := sorry' 'GateNeg.gateScratchA'
          run_negative b 'scoped instance gateScratchB : Inhabited Nat := sorry' 'GateNeg.gateScratchB'
          run_negative c 'opaque gateScratchC : Nat := sorry' 'GateNeg.gateScratchC'
          run_negative d 'instance : Inhabited Nat := sorry' 'GateNeg.instInhabitedNat_spec'
          run_negative e $'theorem gateT : True := trivial\nprivate def gateT.evil : Nat := sorry' '_private.Spec.Challenge.0.GateNeg.gateT.evil'
          cp Spec/Challenge.lean.gatebak Spec/Challenge.lean
          run_theorem_set_negative
          restore_challenge
          trap - EXIT
          lake clean
          lake build 2>&1 | tee gate-post-neg-build.log
      - name: Prepare comparator workspace
        id: mode
        working-directory: head/formal-pipeline
        run: |
          set -euo pipefail
          BASE_FORMAL="$GITHUB_WORKSPACE/base/formal-pipeline"
          BASE_CHALLENGE="$BASE_FORMAL/Spec/Challenge.lean"
          if [ ! -e "$BASE_FORMAL" ] && [ ! -L "$BASE_FORMAL" ]; then
            echo "mode=bootstrap" >> "$GITHUB_OUTPUT"
          elif [ ! -f "$BASE_CHALLENGE" ]; then
            echo "Incomplete base: formal-pipeline/Spec/Challenge.lean is missing. Bootstrap is prohibited." >&2
            exit 1
          else
            echo "mode=base-vs-head" >> "$GITHUB_OUTPUT"
            rm -rf -- Spec/Challenge.lean
            cp -- "$BASE_CHALLENGE" Spec/Challenge.lean
          fi
      - name: lake build
        working-directory: head/formal-pipeline
        run: |
          set -euo pipefail
          lake build 2>&1 | tee build.log
      - name: Install bubblewrap for lake comparator sandbox
        working-directory: head/formal-pipeline
        run: |
          set -euo pipefail
          sudo apt-get update
          sudo apt-get install -y bubblewrap
          command -v bwrap
          dpkg-query -W bubblewrap | tee "$GITHUB_WORKSPACE/head/formal-pipeline/bubblewrap-version.txt"
      - name: Enable bubblewrap user namespaces on ubuntu-24.04
        run: |
          set -euo pipefail
          sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0
      - name: lake comparator --paranoid
        id: comparator
        working-directory: head/formal-pipeline
        run: |
          set -euo pipefail
          export COMPARATOR_MODE="${{ steps.mode.outputs.mode }}"
          export COMPARATOR_BWRAP=/usr/bin/bwrap
          COMPARATOR_CONFIG_SHA="$(sha256sum comparator.json | awk '{print $1}')"
          APPARMOR_RESTRICT_USERNS="$(sysctl -n kernel.apparmor_restrict_unprivileged_userns)"
          set +e
          sudo env "PATH=$PATH" unshare -n -- setpriv --reuid=$(id -u) --regid=$(id -g) --init-groups lake comparator --paranoid --json 2> comparator.stderr | tee comparator-out.json
          rc=${PIPESTATUS[0]}
          set -e
          if [ "$rc" -ne 0 ]; then
            echo "::group::comparator stderr"
            cat comparator.stderr
            echo "::endgroup::"
          fi
          cat comparator.stderr comparator-out.json > comparator-verdict.log || true
          PERMITTED_AXIOMS="$(python3 - <<'PY'
          import json
          try:
              with open("comparator-out.json") as f:
                  d = json.load(f)
              axioms = d.get("report", {}).get("config", {}).get("permitted_axioms")
              if axioms:
                  print(",".join(axioms))
              else:
                  print("configured (not observed)")
          except Exception:
              print("configured (not observed)")
          PY
          )"
          PARANOID_KERNELS="$(python3 - <<'PY'
          import json
          try:
              with open("comparator-out.json") as f:
                  d = json.load(f)
              kernels = d.get("report", {}).get("kernel_reports")
              if isinstance(kernels, dict) and kernels:
                  print(",".join(sorted(kernels.keys())))
              else:
                  print("configured (not observed)")
          except Exception:
              print("configured (not observed)")
          PY
          )"
          {
            echo "exit_code=${rc}"
            echo "mode=${COMPARATOR_MODE}"
            echo "toolchain=leanprover/lean4:v4.37.0-rc2"
            echo "challenge_sha=$(sha256sum Spec/Challenge.lean | awk '{print $1}')"
            echo "solution_sha=$(sha256sum Spec/Solution.lean | awk '{print $1}')"
            echo "comparator_config_sha=${COMPARATOR_CONFIG_SHA}"
            echo "permitted_axioms=${PERMITTED_AXIOMS}"
            echo "paranoid_kernels=${PARANOID_KERNELS}"
            echo "bubblewrap_package=$(cat "$GITHUB_WORKSPACE/head/formal-pipeline/bubblewrap-version.txt")"
            echo "kernel.apparmor_restrict_unprivileged_userns=${APPARMOR_RESTRICT_USERNS}"
          } > comparator-metadata.txt
          if [ "$COMPARATOR_MODE" = "bootstrap" ]; then
            echo "**bootstrap: challenge-not-at-base** (Challenge and Solution both from head; not a base-vs-head compare)" >> "$GITHUB_STEP_SUMMARY"
          fi
          exit "$rc"
      - name: Print comparator stderr on failure
        if: failure() && steps.comparator.conclusion == 'failure'
        working-directory: head/formal-pipeline
        run: |
          set -euo pipefail
          if [ -s comparator.stderr ]; then
            echo "::group::comparator stderr (failure step)"
            cat comparator.stderr
            echo "::endgroup::"
          fi
      - name: Upload comparator verdict
        if: always()
        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02 # v4.6.2
        with:
          name: leanbot-comparator-pipeline-${{ github.event.pull_request.number }}
          path: |
            head/formal-pipeline/comparator-out.json
            head/formal-pipeline/comparator-verdict.log
            head/formal-pipeline/comparator-metadata.txt
            head/formal-pipeline/comparator.stderr
            head/formal-pipeline/build.log
            head/formal-pipeline/bubblewrap-version.txt
          retention-days: 30
          if-no-files-found: warn
```

## Local verification

Run these commands in Bash from the repository root.
Run one check at a time.

```bash
set -euo pipefail
export MPE_LIVE=0 LEAN_NUM_THREADS=1
cd formal-pipeline
lake clean && lake build
lake env lean GateCheck.lean
lake env lean GateCheckSolution.lean
lake env lean GateVerifyTheoremSet.lean
for module in Spec.Solution Spec.Challenge; do
  lake env leanchecker "$module"
  lake env leanchecker --fresh "$module"
  {
    echo "import $module"
    for name in Pipeline.check{S,T}{1..4}_iff; do
      echo "#print axioms $name"
    done
  } | lake env lean --stdin
done
diff -u ../Pipeline/Invariants.lean Spec/Challenge.lean
diff -u ../Pipeline/Invariants.lean Spec/Solution.lean
stripped=$(mktemp)
trap 'rm -f "$stripped"' EXIT
for file in *.lean Spec/*.lean; do
  python3 -I ../scripts/lean_gate.py strip "$file" > "$stripped"
  if grep -nwE 'sorry|admit|axiom|native_decide|unsafe|implemented_by' "$stripped"; then
    exit 1
  else
    test "$?" = 1
  fi
done
cd ../formal
lake build
lake env lean GateCheck.lean
lake env lean GateCheckSolution.lean
lake env lean GateVerifyTheoremSet.lean
```

Both builds and all six gate runs passed.
Retention gave lint warnings.
The Pipeline gates scanned 168 constants in each module.
The theorem gates found all eight Pipeline entries and all 20 Retention entries.

Both modes of `leanchecker` passed for each module.
The source scan found no prohibited words in the code.
Both file comparisons found no differences.

In each module, `checkS2_iff` and `checkT1_iff` use only `propext`.
The other six theorems use `propext`, `Classical.choice`, and `Quot.sound`.
The configuration permits these three axioms.

I ran the proposed negative tests in a temporary copy.
All five challenge tests failed at the expected declaration.
Test f reported the missing theorem by its full name.
Both files matched their originals after the tests.

I tested both comparison modes with local copies of the package.
I used `js-yaml` to parse the job and the full workflow.
The original jobs did not change.
Each shell step passed `bash -n`.
I did not run the workflow on GitHub.

After the review fixes, I tested the changed steps with temporary copies of the base and the head.
The bootstrap case selected `mode=bootstrap`.
The unchanged base-vs-head case selected `mode=base-vs-head`.
A head change to `comparator.json` failed the harness check.
A base with `formal-pipeline/` but no `Spec/Challenge.lean` failed in the harness step and in the mode step.
A head solution that differed from `Pipeline/Invariants.lean` failed the byte comparison.
In bootstrap mode, a head challenge that differed from `Pipeline/Invariants.lean` also failed.
A head that added `lakefile.lean` failed.
The combined workflow parsed, and the original jobs did not change.
All 23 shell steps passed `bash -n`.

## Comparator results

The operator ran each command separately in `formal-pipeline`.

```bash
lake comparator --paranoid --json
unshare -rm sh -c 'mount -t tmpfs tmpfs /run && mkdir -p /run/user && export COMPARATOR_BWRAP=/usr/bin/bwrap && lake comparator --paranoid --json'
lake comparator --paranoid --json --inadvisably-no-sandbox
```

1. The first command failed at `resolve_dependencies`, before proof checks.
   The host mounts `/run` as read-only.
   Bubblewrap reported `bwrap: Can't create file /run/user: Read-only file system`.
2. The second command gave the namespace a writable `/run`.
   The comparator reported `accepted` and `sandboxed: true`.
   All six kernels passed.
3. The diagnostic run reported `accepted` and `sandboxed: false`.
   The proposed job keeps the sandbox on.
