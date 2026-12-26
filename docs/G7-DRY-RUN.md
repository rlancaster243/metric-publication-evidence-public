# G7 dry run

Owner ruling: the spend go comes only after a G7 dry run. This note says what G7
needs, what the CI job proves, and what it cannot prove.

## What G7 needs

1. An end-to-end run of the real pipeline code (`pilot/pipeline.py run_pipeline`)
   through every stage: generate bundles and sealed truth, System 1 ranking, all
   seven arms, decisions written and sealed (`decisions.sha256`) before any truth
   is read, then scoring.
2. No network and no spend: mock reviewer and ranker clients, a `SpendGuard`
   over an in-memory budget (never accepted by `assert_live`).
3. Determinism: two independent runs give byte-identical summaries and decisions.
4. Sealed truth only under the sealed directory; none in the output directory.
5. A visible record: the summary as a CI artifact.

## What the CI job proves

Job `offline` in `.github/workflows/pilot-replay.yml`, step "G7 dry run":

- runs `python3 -E -s -m pilot.cli dry-run` twice inside `unshare -n` (no network
  namespace), on the repo test table `pilot/tests/data/test_templates.json`;
- `cmp`s stdout, `decisions.jsonl` and `summary.json` across the two runs;
- checks no `*.truth.json` sits under the output directory;
- the mock reviewer (`pilot/dryrun.py make_dry_run_reviewer_factory`) alternates cells,
  not sessions: the pipeline builds one `MockClient` per cell, and Arm D's reasoner
  shares it. In even cells the reviewer answers at once; in odd cells it asks for
  `STEP_CAP + 1` (17) parallel `open_item` calls, so the budget binds (step cap, or the token cap first),
  the calls left over are skipped, and the reviewer answers in the one final turn at
  the cap (`session_outcome "answer_at_cap"`, AMD-2026-12-12). In the dry run a bound
  cell makes 2 reviewer calls (the tool-call response, then the final turn); a bound
  Arm D cell whose reasoner runs makes 3 (2 reviewer + 1 reasoner). In general a
  session makes at most step_cap + 1 = 17 calls (step cap 16 since
  `docs/amendments/AMD-2026-12-12-step-cap-16.md`; was 9 at step cap 8);
- uploads `summary.json`, `decisions.jsonl`, `decisions.sha256`, `manifest.json`
  as artifact `g7-dry-run` and prints the summary into the job summary.

The dry run uses the Python C1 oracle and an in-process guard replay simulator
(`pilot/dryrun.py OracleRunner`), not the built Lean binaries. The Lean binaries
are exercised against the pilot wrappers in `ci.yml` ("Live Lean integration
tests"); the `pilot-run.yml` readiness job and `scripts/pilot-live-local.sh` build
them, and the live CLI refuses to run without them.

The unit suite also covers the live CLI's refusals (`pilot/tests/test_cli.py`):
missing `--live`, missing `MPE_LIVE=1`, missing or mismatched budget file.

## What it does not prove (still required before the spend go)

- **L6 sealed case set (Professor).** The dry run uses the repo test table, not the
  sealed L6 templates. The L6 table and its sha256 (quoted on the go card) must
  exist before a live run; the `pilot-run.yml` readiness job and the local live
  wrapper both build the run manifest
  (`pilot.cli manifest-build --table-sha256 ... --budget-sha256 ...`).
  This lane does not author L6 templates or the truth table.
- **Owner's spend go.** A signed budget file (abort <= $100 total, Gemini cap <= $20,
  enforced by `pilot/live.py load_budget`) whose sha256 is quoted on the go/no-go
  card, a green `pilot-run` readiness dispatch from main, then the operator-run local
  live run (below). The live call never runs in CI.
- Real provider behavior: DeepSeek echoes its model name and `check_returned_model`
  compares it with the pin; the Gemini Decisions API response has no model field, so
  for Gemini `returned_model` is the pinned id sent in the request and the check only
  proves the request was on the pin (it cannot detect the server serving another
  model); real usage accounting (calls with estimated usage are charged the full session
  reservation; a failed call is too, except a response-phase transport failure, which is
  charged its per-call worst case and retried once, see "Failed-call charging" below);
  latency.

## Failed-call charging

- A response-phase transport failure (`ProviderError.kind == "transport"`: the request was
  sent, the response failed) is charged the per-call worst case
  (`pipeline.worst_case_call_micro`): the UTF-8 byte length of the request's deterministic
  JSON (messages with tool calls and results, tool schemas, response_format) as input
  tokens, priced both as all cache-miss and as all cache-hit input, taking the larger (a
  budget override could raise the hit rate above the miss rate; a token covers at least
  one byte, so bytes >= tokens),
  plus a fixed allowance for provider chat-template tokens
  (`input_tokens = utf8_bytes + 1024 + 16 * (messages + tools)`, constants
  `TEMPLATE_BASE_TOKENS` and `TEMPLATE_TOKENS_PER_ITEM`), plus `max_tokens` output tokens, priced with `spend.cost_micro` and the budget's price
  overrides. It is retried once with the identical request, at any step, only if the
  retry plus one more worst-case call fit in the session reservation (charged + 2 * worst
  case <= reservation, so a retried session does not sit at the cap). A session whose
  later normal calls reach its reservation still hits the existing PIPE-4
  `check_in_flight` stop, as before this change. The spend guard's in-flight check sees the failed attempt's charge before
  the retry. If the retry also fails, or does not fit, the session errors; the run is not
  aborted. Each failed attempt gets its own `calls.jsonl` row (`failure`, `retry_attempt`,
  `error_class`, `retried`, `cost_usd` = the charge); `retried` is true only if a retry call was
  made after that attempt; it is false on every no-retry path (thinking mode or unpriceable, no headroom,
  global `BudgetExceeded` at the retry check) and always false on a retry-attempt row (`retry_attempt: 1`); the retried call's row carries `retry_attempt: 1`
  and `retry_error_class`. Failed-attempt rows have `failure` = `transport` (the response-phase transport
  failure) or `error` (a retry that failed another way). On failed-attempt rows `attempts: 1`,
  `latency_ms: 0` and `http_status: null` are placeholders, not measurements: the row stands for one
  guarded-client attempt, which may contain several unbilled `RequestNotSent` resends or 429/5xx
  resends inside `post_with_retries`. To get real priced cost from `calls.jsonl`, exclude rows that have a
  `failure` key of `transport` or `error`, because their `cost_usd` is a worst-case or reservation charge, not a priced
  usage cost. Failed-attempt rows are an explicit exception to the run-6 F3 rule (a
  `usage_estimated` row has null `cost_usd`): they carry `usage_estimated` true and a non-null `cost_usd`, the
  guard's charge, so the per-session `cost_usd` sum still equals the settle. When checking F3, exclude rows
  with a `failure` key. Decision rows add
  `retries`/`retry_error_classes` (retried sessions). Errored rows always carry
  `error_class` (raw class name only, never a message) and `retried` (the failing call was
  retried once). `retries`/`retry_error_classes` appear whenever any call in the session
  was retried, including the failing call itself; then `retry_error_classes` holds the
  first attempt's class and `error_class` the retry's. Scoring ignores these.
- Fail closed: a request in thinking mode (reasoning tokens are not bounded by
  `max_tokens`), a provider other than `deepseek`, `max_tokens` that is not an int >= 1, or an
  unpriceable model has no worst case, so it is
  charged the full session reservation and is not retried. In practice the thinking-mode
  exclusion affects only arm D's reasoner session (the only thinking-mode caller; see
  `pilot/arms/definitions.py`). Its calls are never retried and a transport failure there
  still charges the full reservation, so for arm D's second phase the retry rule is not
  arm-neutral.
- Every other failure (http_*, parse, key, other exceptions, `transport_not_sent` after its
  own transport-level retry) is still charged the full session reservation and not retried.
- One token per session, settled once with the session's total charge; no reservation is
  created per attempt.

## Live run (operator-run, local)

Owner ruling: live provider keys never go into GitHub secrets. So the live call never
happens in GitHub Actions:

- `.github/workflows/pilot-run.yml` is a readiness check only (manual dispatch from main).
  It reads no secret and uses no GitHub environment. It builds the Lean binaries, checks
  the budget file sha256, builds and verifies a run manifest for the dispatched HEAD
  (which checks the table sha256), then refuses the live call in CI with a notice.
- `pilot/tests/test_no_key_secrets.py` (run by the `offline` job of `pilot-replay.yml`)
  fails CI if any workflow references a provider-key secret (`DEEPSEEK_API_KEY`,
  `GEMINI_API_KEY`, or any provider or `*API_KEY` name), uses `secrets: inherit` or
  `toJSON(secrets)`, or wires a key env var from an expression.
- The live run is operator-run on a local machine. The CLI reads only
  `DEEPSEEK_API_KEY` / `GEMINI_API_KEY` from the process env.

Steps (wrapped by `scripts/pilot-live-local.sh`, which never prints the keys):

1. Prerequisites: G7 dry run green on main; the L6 table and the signed budget file
   committed on main; their sha256s quoted on the go/no-go card; a green `pilot-run`
   readiness dispatch for that HEAD; the owner's spend go.
2. Clean checkout of main at the HEAD named on the card (`git status` clean).
3. In the operator's shell only (never in a file in the repo, never in CI):
   `export DEEPSEEK_API_KEY=... GEMINI_API_KEY=...` and `export MPE_LIVE=1`.
4. From the repo root, run
   `scripts/pilot-live-local.sh EXPECTED_HEAD BUDGET_FILE BUDGET_SHA256 TABLE TABLE_SHA256 [OUT_DIR]`
   (EXPECTED_HEAD: the full commit sha on the card; paths repo-relative; GNU coreutils needed).
   It:
   - refuses in CI, outside the repo root, when HEAD is not EXPECTED_HEAD, on a dirty
     tree, with either key or `MPE_LIVE=1` missing, or when OUT_DIR or its tarball exists;
   - runs the steps that make no provider call (`lake build`, manifest) with the keys
     and `MPE_LIVE` removed from their environment;
   - builds the Lean binaries with `lake build` and checks
     `.lake/build/bin/retention` and `.lake/build/bin/guard`;
   - checks the budget sha256: `sha256sum BUDGET_FILE` must equal the card hash
     (raw bytes, as `pilot/live.py load_budget` checks);
   - builds and verifies the manifest:
     `python3 -E -s -m pilot.cli manifest-build --table T --table-sha256 TS --budget-sha256 S --out M`,
     then `python3 -E -s -m pilot.cli manifest-verify --manifest M --table T`;
   - runs the pilot:
     ```
     python3 -E -s -m pilot.cli run --live --budget-file F --budget-sha256 S \
       --table T --manifest M --out OUT_DIR --sealed-dir "$TMPDIR_RUN/mpe-sealed" \
       --retention-bin "$PWD/.lake/build/bin/retention" --guard-bin "$PWD/.lake/build/bin/guard"
     ```
   - packs the run record (decisions, seal, manifest copy, call log, spend ledger,
     summary; also after a failed run) into `OUT_DIR.tar.gz` and writes
     `OUT_DIR.tar.gz.sha256`.
5. Attach `OUT_DIR.tar.gz` and its sha256 to the go/no-go record. Never upload keys or
   the sealed truth directory.
6. `unset DEEPSEEK_API_KEY GEMINI_API_KEY MPE_LIVE`.
