[register: ste-core]
# Run 14 offline checks for G7 and G8

On 2026-12-23 the runner used the local Lean checker and dry adapters.
The run made **0 live API calls** and spent **$0.00**.
These previews leave the sealed evaluations and live G8 calibration pending.
Russell must approve any live spend.

## G7 results

Each preview has 204 cases, 7 arms and 3 replicates.
The totals exclude G8 and the probes.

| Measure | Set A (2024) | Set B (2025) | Both |
|---|---:|---:|---:|
| Decisions | 4,284 | 4,284 | 8,568 |
| Dry calls on cache misses | 1,836 | 1,836 | 3,672 |
| Cache hits on `[PASS]` | 792 | 792 | 1,584 |
| `gate_fail` on `[FAIL]` | 432 | 432 | 864 |
| Offline ablations | 1,224 | 1,224 | 2,448 |
| Null `cost_usd` values | 0 | 0 | 0 |
| Peak estimated 14a input tokens | 19,608 | 20,016 | 20,016 |
| Peak estimated 14b total tokens | 27,864 | 28,436 | 28,436 |
| Stored certificates | 204 | 204 | 408 |
| Live API calls | 0 | 0 | 0 |

Every decision has `run_mode=dry_run`. The runner uses `source=live` for fresh responses.
The runner stores certificates outside the bundles. Each gated decision and ablation records the SHA-256 of its certificate.
Each set had 1,224 initial `G0` calls and 612 separate `AL-B` calls.
The guarded arms had zero cache misses.

- All 1,584 hits preserved the original `consumer_ms` and `cost_usd`. Each dry response took 1 ms by definition.
- The prompt hash, response hash, decision and reason matched the corresponding `G0` record on every hit.
- All 864 gate failures returned `HOLD` with 0 consumer calls, 0 consumer ms and $0 consumer cost.
- Gate time still counts toward latency. The forecast charges each fresh call once.
- No DE certificate reached a consumer. The audit checked the prompt hashes and searched for certificate fields and property names.
- Only `AL-B` includes the separate Run 13 receipts from `lean_diff` and `guard_trace`.

The 14a token estimate uses the JSON character count divided by 3.5, rounded down.
It includes the questions and adds 16 tokens per question.
Both sets returned `g7_14a_passed=true` below 50,000 tokens. Provider counts can differ.

For 14b the runner renders the full LoRA JSON request for each S1 prompt.
It divides the UTF-8 byte count by 3, adds 20%, rounds up and reserves 512 output tokens.
Both estimates for `max_14b_total_tokens` fall below 32,768.
Both sets returned `g7_14b_tokenizer_status=pending_pinned_lora_tokenizer`.
**Only 14a passed G7.** Russell must approve live spend for 14a.
The 14b check on both saved sets returned `g7_14b_passed=false`.
The runner blocks 14b before the first consumer call.

For 14b, supply the same `tokenizer_fn` and `tokenizer_sha256` to `runner.g7` and `LoRAAdapter`.
The caller must verify the SHA-256 of the Qwen3.5-4B tokenizer files and chat template before loading them.
The function takes the request body and returns the exact token count for its messages with the generation prefix.
The runner records the supplied hash. Each count plus 512 output tokens must be below 32,768.
The adapter checks that the reported input count matches and the output uses at most 512 tokens.

## G8 results

The check used 16,714 real rows from 12 green taxi files for 2024.
It covered 24 cases, with 12 S and 12 T cases.
Each family supplied 3 cases.
The independent Python reference agreed with the Lean gate on **24/24** reasons (100%).
All 24 SQL reruns reproduced the published results.

The audit read pickup zones and days from the parquet slices.
G8 used 17 of the 25 reserved zones on days 1 and 2.
Both previews used days 4 through 20.
G8 shared 0 zones, 0 days of the month and 0 slice keys with each preview.

| Split | SHA-256 of sorted slice keys |
|---|---|
| G8 | `82b4f777d82873256d29d1a951d8c6c42673d6f0c4a6411d1121bdf29c649b68` |
| A | `8bbe912e12012fbd5aac6078818b506926452d8ba8f6fc93c71e3375c122aaec` |
| B | `a10486758857c0be85c7772875ca0ed0a02f0c222c58a848c725190a9d188ba2` |

G8 cost $0.00 offline. The live test requires at most 16 correct reasons from `G0-B` in 24 cases.
The offline result was `checker_agreement_passed=true` and `live_calibration_status=pending`.
It cannot authorize sealing. The live calibration allows one initial attempt and two redesigns.

## Estimated 14a charges

The rates come from `pilot/run14/adapters.py` in USD per million tokens.
DeepSeek Flash costs $0.30 for uncached input and $1.20 for output.
Gemini Decision 1 costs $0.10 for input and $0 for output.
The estimate assumes no provider cache discount.
Each DeepSeek decision uses 15 output tokens. Each DeepSeek probe uses 12.
Gemini returns choices with zero output tokens in this forecast.

| Group | Calls | Input tokens | Output tokens | Estimated USD |
|---|---:|---:|---:|---:|
| A · G0-B | 612 | 7,918,278 | 9,180 | 2.3864994 |
| A · G0-S1 | 612 | 7,981,404 | 0 | 0.7981404 |
| A · AL-B | 612 | 7,970,709 | 9,180 | 2.4022287 |
| **Set A arms** | **1,836** | | | **5.5868685** |
| G8 · G0-B, one attempt | 24 | 220,886 | 360 | 0.0666978 |
| A · memorization probe | 48 | 16,944 | 288 | 0.0023232 |
| **Primary 14a forecast** | **1,908** | | | **5.6558895** |
| B · G0-B | 612 | 8,051,244 | 9,180 | 2.4263892 |
| B · G0-S1 | 612 | 8,114,352 | 0 | 0.8114352 |
| B · AL-B | 612 | 8,103,699 | 9,180 | 2.4421257 |
| **Set B arms** | **1,836** | | | **5.6799501** |
| B · memorization probe | 48 | 16,944 | 288 | 0.0023232 |
| **Both sets with both probes and one G8** | **3,792** | | | **11.3381628** |

The primary forecast comes from `runner.estimate_14a`. It leaves $39.3441105 under the $45.00 hard ceiling.
The Set B extension uses the same rates on its dry records for the later comparison.
Each probe covers all 12 months for Yellow and Green taxis and both consumers.
With both probes, the estimate leaves **$33.6618372** under the ceiling.
The guarded arms and ablations add $0.
The totals exclude redesigns, retries and 14b training and inference.

## Reproduction and freeze

Run these commands from the repository root.
Keep the temporary files private because they contain real trip rows.

```bash
set -euo pipefail
export MPE_LIVE=0
export MPE_PIPELINE_BIN="$PWD/.lake/build/bin/pipeline"
PY=/workspace/mpe-run14-design/corpus-probe/.venv/bin/python
out="$(mktemp -d)"
for split in G8 A B; do
  "$PY" -B -m pilot.run14.runner "$out/$split" --split "$split" > "$out/$split.json"
done
git diff --name-status 115701b2d133a25cf109ece3b6fb6013cce24581..HEAD
git diff --exit-code 115701b2d133a25cf109ece3b6fb6013cce24581 -- \
  Retention/ Guard/ Retention.lean Guard.lean Main.lean GuardMain.lean .github/workflows/ \
  pilot/run10 pilot/run11 pilot/run12 pilot/run13 tla/ReleaseGuard.tla
git status --short
```

The checker binary had SHA-256 `ad2aeb8cd380c15ce14b8302502c9093b02665291bed44ee083aba74a03e567b`.
[Section 14](../RUN14-PREREGISTRATION.md#14-frozen-artifact-hashes) lists the source hashes and the reserved zones.
The frozen paths had no changes. Only `lakefile.toml` changed among files present at the baseline.
