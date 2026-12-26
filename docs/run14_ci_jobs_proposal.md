> **Historical status.** This file is a pre-Run `14` CI proposal. The live workflows under `.github/workflows/` supersede it. See the `## CI` ledger in [`../README.md`](../README.md).

[register: ste-core]
# Proposed CI jobs for Run 14

The Delivery Engineer must get Russell's approval before the workflow change.
Add the three entries under the existing `jobs` key in `.github/workflows/ci.yml`.
Keep the existing jobs and triggers.
The tests use local executables with network access off.

```yaml
jobs:
  pipeline-lean:
    runs-on: ubuntu-24.04
    timeout-minutes: 60
    permissions:
      contents: read
    steps:
      - name: Checkout
        uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683 # v4.2.2
        with:
          persist-credentials: false
      - name: lake build
        uses: leanprover/lean-action@ba3fdfe5c4476c925da13bf11a005ddb47e47aee # v1.7.1
        with:
          build: "true"
          test: "false"
          lint: "false"
          use-mathlib-cache: "false"
          check-reservoir-eligibility: "false"
          # Left off: what this input runs is unverified. The "Kernel replay" step below
          # takes its place and runs leanchecker explicitly.
          leanchecker: "false"
      - name: Build Pipeline and the checker
        run: |
          set -euo pipefail
          lake build Pipeline pipeline
          lake build retention guard
          test -f Pipeline/Invariants.lean
          test -f Pipeline/Exec.lean
      - name: Axiom walk over every constant in the proven sources (generated, not hand-listed)
        run: |
          set -euo pipefail
          shopt -s globstar nullglob
          srcs=(Pipeline*.lean Pipeline/**/*.lean)
          bans=(Pipeline*.lean Pipeline/**/*.lean)
          # Source ban: blank every comment (line, block, nested, doc) and string/char literal
          # (interpolation holes stay as code) with scripts/lean_gate.py, then reject the
          # trust-escaping keywords outright. The strip runs on its own so a strip failure
          # fails the step instead of reading as "no match".
          banned=0
          stripped="$RUNNER_TEMP/stripped.lean"
          for f in "${bans[@]}"; do
            python3 -I scripts/lean_gate.py strip "$f" > "$stripped"
            if grep -nE '\b(axiom|native_decide|unsafe|sorry|admit|implemented_by|extern|ofReduceBool|ofReduceNat|trustCompiler|skipKernelTC|run_cmd|run_elab|run_meta|elab|initialize|addDeclWithoutChecking)\b|#eval' "$stripped"; then
              echo "forbidden keyword in $f" >&2
              banned=1
            fi
          done
          if [ "$banned" != 0 ]; then exit 1; fi
          mods=()
          for f in "${srcs[@]}"; do
            m="${f%.lean}"
            mods+=("${m//\//.}")
          done
          if [ "${#mods[@]}" -lt 4 ]; then
            echo "axiom walk: no proven source modules found" >&2
            exit 1
          fi
          # Build every module (a file not imported from a library root is not built by default).
          targets=()
          for m in "${mods[@]}"; do targets+=("+$m"); done
          lake build "${targets[@]}"
          walk="$RUNNER_TEMP/AxiomWalk.lean"
          {
            echo "import Lean"
            echo "import Lean.Util.CollectAxioms"
            for m in "${mods[@]}"; do echo "import $m"; done
            echo
            echo "open Lean Meta"
            echo
            printf 'def mpeModules : Array Name := #['
            sep=""
            for m in "${mods[@]}"; do printf '%s`%s' "$sep" "$m"; sep=", "; done
            printf ']\n'
            cat <<'LEAN'

          def mpeAllowed : Array Name := #[`propext, `Classical.choice, `Quot.sound]

          def mpeInModules (env : Environment) (c : Name) : Bool :=
            match env.getModuleIdxFor? c with
            | none => false
            | some cIdx =>
              mpeModules.any fun m =>
                match env.getModuleIdx? m with
                | some mIdx => cIdx == mIdx
                | none => false

          def mpeConstants (env : Environment) : Array (Name × ConstantInfo) :=
            env.constants.fold (init := #[]) fun acc name info =>
              if mpeInModules env name then acc.push (name, info) else acc

          #eval show MetaM Unit from do
            let env ← getEnv
            for m in mpeModules do
              if (env.getModuleIdx? m).isNone then
                throwError "axiom walk: module {m} is not in the environment"
            let consts := mpeConstants env
            if consts.isEmpty then
              throwError "axiom walk: no constants found in the proven modules"
            let mut bad : Array String := #[]
            let mut thms : Nat := 0
            for (n, info) in consts do
              let axs ← collectAxioms n
              for a in axs do
                unless mpeAllowed.contains a do
                  bad := bad.push s!"{n}: {a}"
              if let .thmInfo _ := info then
                thms := thms + 1
                IO.println s!"MPE-THEOREM {n}"
            unless bad.isEmpty do
              let msg := String.intercalate "\n" bad.toList
              throwError "axiom walk: axioms outside the allow-list:\n{msg}"
            IO.println s!"MPE-AXIOM-WALK-OK constants={consts.size} theorems={thms}"
          LEAN
          } > "$walk"
          cat "$walk"
          lake env lean "$walk" | tee axwalk.txt
          # #eval output may arrive as an info message (first line carries a file:line prefix),
          # so match the markers unanchored.
          grep -E 'MPE-AXIOM-WALK-OK constants=[0-9]+ theorems=[0-9]+' axwalk.txt
          # Full names; a private name `_private.<Module>.0.<name>` is compared as `<name>`.
          grep -oE 'MPE-THEOREM [^[:space:]]+' axwalk.txt | sed -E 's/^MPE-THEOREM //; s/^_private\.([A-Z][A-Za-z0-9_]*\.)+0\.//' | sort -u > walked.txt
          # Every theorem/lemma declared in the sources (comments and strings blanked;
          # names fully qualified through namespace/section/end scopes) must have been walked.
          names="$(python3 -I scripts/lean_gate.py theorems "${srcs[@]}")"
          n_names="$(printf '%s\n' "$names" | grep -c . || true)"
          if [ "$n_names" -eq 0 ]; then
            echo "axiom walk: no theorem/lemma names extracted from the sources" >&2
            exit 1
          fi
          missing=0
          while IFS= read -r name; do
            if ! grep -qxF -- "$name" walked.txt; then
              echo "axiom walk: theorem $name declared in source was not walked" >&2
              missing=1
            fi
          done <<< "$names"
          if [ "$missing" != 0 ]; then exit 1; fi
          echo "axiom walk covered all $n_names source theorems"
      - name: Kernel replay of every proven source module (leanchecker and leanchecker-paranoid)
        run: |
          set -euo pipefail
          shopt -s globstar nullglob
          # Same discovery as the axiom walk; the walk step has already built every module.
          srcs=(Pipeline*.lean Pipeline/**/*.lean)
          mods=()
          for f in "${srcs[@]}"; do
            m="${f%.lean}"
            mods+=("${m//\//.}")
          done
          if [ "${#mods[@]}" -lt 4 ]; then
            echo "kernel replay: no proven source modules found" >&2
            exit 1
          fi
          # Both checkers ship in the toolchain's bin/. They run with no network (unshare -n
          # needs root) and as the runner user; HOME and ELAN_HOME are passed so the elan shim
          # finds the toolchain.
          # A pass needs positive evidence: exit 0 AND the exact line "replaying <module>" in
          # the checker's --verbose output, so a checker that silently checks nothing fails.
          sudo env "PATH=$PATH" "HOME=$HOME" "ELAN_HOME=${ELAN_HOME:-$HOME/.elan}" \
            "RUNNER_TEMP=${RUNNER_TEMP:-/tmp}" unshare -n -- \
            setpriv --reuid="$(id -u)" --regid="$(id -g)" --init-groups \
            bash -c '
              set -euo pipefail
              out="$(mktemp "$RUNNER_TEMP/kernel-replay.XXXXXX")"
              trap "rm -f \"$out\"" EXIT
              for m in "$@"; do
                for checker in leanchecker leanchecker-paranoid; do
                  echo "kernel replay: $checker --verbose $m"
                  if ! lake env "$checker" --verbose "$m" 2>&1 | tee "$out"; then
                    echo "kernel replay: $checker failed on $m" >&2
                    exit 1
                  fi
                  if ! grep -Fxq "replaying $m" "$out"; then
                    echo "kernel replay: $checker printed no \"replaying $m\" line" >&2
                    exit 1
                  fi
                done
              done
              echo "kernel replay OK: $# modules, leanchecker and leanchecker-paranoid"
            ' kernel-replay "${mods[@]}"
      - name: Live Lean integration tests (local Pipeline checker)
        run: |
          set -euo pipefail
          export MPE_PIPELINE_BIN="$PWD/.lake/build/bin/pipeline"
          test -x "$MPE_PIPELINE_BIN"
          test -x .lake/build/bin/retention
          test -x .lake/build/bin/guard
          sudo env "PATH=$PATH" PYTHONDONTWRITEBYTECODE=1 MPE_LIVE=0 MPE_PIPELINE_BIN="$MPE_PIPELINE_BIN" unshare -n -- \
            setpriv --reuid="$(id -u)" --regid="$(id -g)" --init-groups \
            python3 -B -E -s -m unittest -v \
              pilot.tests.test_run14_corpus_gate.GateTest \
              pilot.tests.test_run14_scoring \
              pilot.tests.test_run14_wrapper_runner.AdapterTest \
              pilot.tests.test_run14_wrapper_runner.CalibrationTest \
              pilot.tests.test_run14_wrapper_runner.WrapperTest 2>&1 | tee live-pipeline.log
          grep -Ex 'Ran [1-9][0-9]* tests? in .*' live-pipeline.log
          if grep -E '[.][.][.] skipped|skipped=' live-pipeline.log; then
            exit 1
          fi

  pipeline-tlc:
    runs-on: ubuntu-24.04
    timeout-minutes: 30
    permissions:
      contents: read
    env:
      JDK_URL: https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.13.1%2B2/OpenJDK21U-jdk_x64_linux_hotspot_21.0.13.1_2.tar.gz
      JDK_SHA256: bb8a93f9ae6e7a693b2b721e85dbeff26ae1a77447985a8d7afcdd9c7cf6222e
      TLC_JAR_URL: https://github.com/tlaplus/tlaplus/releases/download/v1.7.4/tla2tools.jar
      TLC_JAR_SHA1: bee4a54f3ee3d4afc347c3240ec2d9e93b075104
      TLC_JAR_SHA256: 936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88
    steps:
      - name: Set TLC workspace paths
        run: |
          echo "JAVA_HOME=$RUNNER_TEMP/jdk" >> "$GITHUB_ENV"
          echo "TLC_JAR=$RUNNER_TEMP/tla2tools.jar" >> "$GITHUB_ENV"
          echo "TLC_OUT=$RUNNER_TEMP/tlc-out" >> "$GITHUB_ENV"
      - name: Checkout
        uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683 # v4.2.2
        with:
          persist-credentials: false
      - name: Install the pinned JDK and tla2tools (hashes verified before extract or run)
        id: toolchain
        run: |
          set -euo pipefail
          mkdir -p "$TLC_OUT" "$JAVA_HOME"
          cleanup() {
            rm -f "$RUNNER_TEMP/jdk.tar.gz.part" "$TLC_JAR.part"
            if [ "${toolchain_ok:-}" != "true" ]; then
              rm -f "$TLC_JAR"
            fi
          }
          trap cleanup EXIT
          curl --fail --location --silent --show-error --retry 3 \
            --output "$RUNNER_TEMP/jdk.tar.gz.part" "$JDK_URL"
          echo "$JDK_SHA256  $RUNNER_TEMP/jdk.tar.gz.part" | sha256sum -c -
          mv "$RUNNER_TEMP/jdk.tar.gz.part" "$RUNNER_TEMP/jdk.tar.gz"
          tar -xzf "$RUNNER_TEMP/jdk.tar.gz" -C "$JAVA_HOME" --strip-components=1
          curl --fail --location --silent --show-error --retry 3 \
            --output "$TLC_JAR.part" "$TLC_JAR_URL"
          echo "$TLC_JAR_SHA1  $TLC_JAR.part" | sha1sum -c -
          echo "$TLC_JAR_SHA256  $TLC_JAR.part" | sha256sum -c -
          mv "$TLC_JAR.part" "$TLC_JAR"
          "$JAVA_HOME/bin/java" -version
          "$JAVA_HOME/bin/java" -version > "$TLC_OUT/java.version" 2>&1
          sha256sum "$TLC_JAR" | awk '{print $1}' > "$TLC_OUT/jar.sha256"
          toolchain_ok=true
          echo "toolchain_ready=true" >> "$GITHUB_OUTPUT"
      - name: Check PipelineLoad and all four negative controls
        if: steps.toolchain.outputs.toolchain_ready == 'true'
        run: |
          set -euo pipefail
          mkdir -p "$TLC_OUT/logs"
          targets=(CommittedRowsFromOneAttempt BackfillRangeCommittedOnce WatermarkLeCommittedCoverage PublishAfterAllCommits)
          rc=0
          for cfg in fixed buggy_S1 buggy_S2 buggy_S3 buggy_S4; do
            config="tla/pipeline_${cfg}.cfg"
            log="$TLC_OUT/logs/$cfg.log"
            mkdir -p "$TLC_OUT/meta-$cfg"
            status=0
            sudo unshare -n -- setpriv --reuid="$(id -u)" --regid="$(id -g)" --init-groups \
              "$JAVA_HOME/bin/java" -XX:+UseParallelGC -cp "$TLC_JAR" tlc2.TLC \
              -workers 1 -cleanup -metadir "$TLC_OUT/meta-$cfg" \
              -config "$config" tla/PipelineLoad.tla > "$log" 2>&1 || status=$?
            cat "$log"
            echo "$config exit=$status"
            grep -F "Eclipse Adoptium 21.0.13.1" "$log" || rc=1
            grep -F "TLC2 Version 2.19 of 08 August 2024 (rev: 5a47802)" "$log" || rc=1
            if [ "$cfg" = fixed ]; then
              test "$status" -eq 0 || rc=1
              for target in "${targets[@]}"; do
                grep -Fx "INVARIANT $target" "$config" || rc=1
              done
              grep -F "Model checking completed. No error has been found." "$log" || rc=1
              if grep -F 'Error:' "$log"; then rc=1; fi
            else
              index="${cfg#buggy_S}"
              target="${targets[index-1]}"
              test "$status" -eq 12 || rc=1
              grep -F "Error: Invariant $target is violated." "$log" || rc=1
              grep -F "The behavior up to this point is:" "$log" || rc=1
              grep -E '^State 2:' "$log" || rc=1
            fi
          done
          exit "$rc"
      - name: Upload TLC logs
        if: always()
        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02 # v4.6.2
        with:
          name: pipeline-tlc-logs-${{ github.sha }}
          path: ${{ runner.temp }}/tlc-out/**
          retention-days: 30
          if-no-files-found: warn

  run14-freeze:
    runs-on: ubuntu-24.04
    timeout-minutes: 10
    permissions:
      contents: read
    steps:
      - name: Checkout
        uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683 # v4.2.2
        with:
          persist-credentials: false
          fetch-depth: 0
      - name: Check frozen paths against Run 13
        run: |
          set -euo pipefail
          git diff --exit-code 115701b2d133a25cf109ece3b6fb6013cce24581 HEAD -- \
            Retention/ Guard/ Retention.lean Main.lean GuardMain.lean \
            pilot/run10 pilot/run11 pilot/run12 pilot/run13 tla/ReleaseGuard.tla
```
