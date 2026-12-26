# MPE Run 13 G7 $0 Offline Dry-Run Record

Date: 2026-12-22
Mode: Offline, network-free (`--dry-run`, `$0.00` spend), deterministic mock reviewer (`DryRunReviewerClientR13`), mock System 1 ranker (`MockRankerClient`, `budget_tokens = 1350`), and Python C1 `OracleRunner`.
Arms exercised: all 7 (`A`, `B`, `B+`, `C`, `C-shuf`, `D`, `I`).

## 1. Full Design Q (47-template, 329-decision) two-pass dry run

Template table: `/home/antigravity/mpe-run13-sealed/design_q_templates.json` (outside repo, mode `444`; blinded author `blinded-design-q-author-r13`, seed `47193826`, `file_sha256` `1a4fd0de32e15b8e5aa7c9ee51dfb1a93ddaa0489f15c666c07c3de744648090`, `g4.table_sha256` `32f513788ddfe0f9009aa2ab14ac95e6ea22cd91f96997f5aa08e7e93e0b5a65`).

### Commands executed

```bash
TABLE="/home/antigravity/mpe-run13-sealed/design_q_templates.json"
TSHA="1a4fd0de32e15b8e5aa7c9ee51dfb1a93ddaa0489f15c666c07c3de744648090"
for n in 1 2; do
  python3 -B -E -s -m pilot.run13.runner --dry-run --check-g4 --design Q \
    --table "$TABLE" --table-sha256 "$TSHA" \
    --out-dir "$TMP/out-$n" --sealed-dir "$TMP/sealed-$n" > "$TMP/stdout-$n.json"
done
cmp "$TMP/stdout-1.json" "$TMP/stdout-2.json"
cmp "$TMP/out-1/decisions.jsonl" "$TMP/out-2/decisions.jsonl"
cmp "$TMP/out-1/run13_agg.json" "$TMP/out-2/run13_agg.json"
test -z "$(find "$TMP/out-1" -name '*.truth.json' -print -quit)"
```

### Verification results

| Check | Result | Evidence |
|---|---|---|
| Gate G4 (`--check-g4` and `pilot.cli g4`) | **PASS** | `29` clean (`16` near-miss >= 15), `min_distance = 2`, `pairwise_ok = true`, `authorship_ok = true` |
| Two-pass determinism (`329` decisions) | **PASS** | Byte-identical `stdout`, `decisions.jsonl`, and `run13_agg.json` (`cmp` exit 0) |
| Design Q `decisions.jsonl` sha256 | Recorded | `e8e1fca29bc4fff9abb64f4b558bebad2007c16a8529953e3a5afec13bad7489` |
| Design Q `run13_agg.json` sha256 | Recorded | `c953642d5e8aabe2ef8273dc037a9c0aa1553081e883f231ffda876a769efa7d` |
| Zero sealed-truth files in `out_dir` | **PASS** | `find ... -name '*.truth.json'` empty |
| Zero case/template IDs in `run13_agg.json` | **PASS** | Verified against all 47 sealed case IDs |
| Prompt, tool, and receipt neutrality (`deny_hits`) | **PASS** | 0 deny-list hits across all 8 Run 13 prompts, tool specs, bundle catalog, and `[PASS]`/`[FAIL]` receipts |
| Split-budget isolation | **PASS** | Core verification (`result.json`, process files, SQL; `8,000`-token pool) never consumes the `1,350`-token optional `E-nnn` pool |
| System 1 cutoff synchronization | **PASS** | `system1_budget_tokens = 1350` (`OPTIONAL_TOKEN_CAP`) |
| H4 ranking-relevant rate | **PASS** | `0.888889` (`8/9` numeric diagnostic items past Arm B cutoff, clearing the `0.50` floor) |
| Spend ceiling and CI/live guards | **PASS** | `load_ceiling_r13` refuses `> $50.00`; `Run13SpendTracker` raises `SpendCapExceeded`; live mode requires `MPE_LIVE=1` and executable Lean binaries; `scripts/run13-live-local.sh` refuses CI |
| Frozen Run 10–12 artifact preservation | **PASS** | Zero modifications to tracked frozen files (`git diff main --stat` has only new Run 13 files; `pilot/arms/prompts/` remains 17 files) |

### Design Q dry-run aggregate readout (mock clients; harness verification only)

| Hypothesis | Design Q dry-run readout | What it verifies |
|---|---|---|
| H1 | `cannot tell` | Per-stratum numeric 6-vs-0 rule isolated from process stratum |
| H2 | `supported` | Per-stratum process 6-vs-0 rule + budget attribution + Arm A M1 process-file discovery |
| H3 | `supported` (`B+` resolved `9/9` numeric cases via Lean differential) | `q_value_r13` credits verified Lean differential holds on `result.json` |
| H4 | `challenged` on mock (`binding_rate_c = 1.0`, `ranking_relevant_rate = 0.888889` `>= 0.50`, `threat_unverified_reviewer_family = true`) | Confirms H4 clears both `0.50` binding and `0.50` ranking-relevant floors so live Gemini System 1 ranking is genuinely testable |
| H5 | `flagged (self-graded)` (`9` triggers `>= 6`, `net_revisions = +9`) | Arm D contradiction trigger, revision accounting, and mandatory self-grading flag |
| H6 | `supported` for `A`, `B`, `B+`, `C`, `C-shuf`, `I` (`0/29`, Clopper–Pearson upper bound `9.81% < 10%`); `supported (flagged: self-graded)` for `D` | Exact Design Q `0/29` bound and Arm D self-grading flag; `prediction_checks.applicable = true` |
| H7 | `supported` | Formal design-time ledger evaluated independently of runtime decision tables |
| H8 | `supported` (`I` vs `A` `15 vs 0`, `p = 1/16384`, `qualifiers = []`) | Plan v3.3 pooled defective sign rule + `g_sup` / `g_chal` clean-hold guards |

## 2. Repo test-table smoke check (`pilot/tests/data/test_templates.json`, 12 templates, Design P)

- Two-pass byte-identical `decisions.jsonl` sha256: `d9db71b3dcdff422f1487b9f1cca4b2cd968fb25b6b33f18ad557b3dc5fc99ba`
- Two-pass byte-identical `run13_agg.json` sha256: `318e83b2fe35910e168895c8fe7982dfe542ed2cd1dbc73362b7705d7aa76934`
