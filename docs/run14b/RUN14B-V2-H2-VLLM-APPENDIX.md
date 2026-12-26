# MPE Run 14b-v2 appendix: exploratory H2 vLLM serving benchmark

**Status: SECONDARY / EXPLORATORY. This appendix does not change the confirmatory verdict `H2` = "can't tell".**

This appendix holds aggregates and hashes only. It holds no case ids, no per-case labels, no sealed ground truth, no prompts, and no adapter weights.

Russell chose "Commit short exploratory H2 vLLM appendix PR (Recommended)" on `t2445s19664` (2026-12-25).

## 1. Scope

The confirmatory Set B pass ran `GTL-S1` with HF eager serving on L40S. Its `H2` verdict is "can't tell". Accuracy passed, but latency and cost missed the `1/5` limits.

This benchmark changes the serving stack only. It serves the same frozen `epoch3` adapter with `vLLM` and prefix caching. It is exploratory. It does not replace the confirmatory pass.

## 2. Hardware and budget provenance

| Item | Value |
|---|---|
| Planned hardware | Nebius L40S, `eu-north1` |
| L40S capacity | All `4` `eu-north1` L40S presets timed out with insufficient hardware resources. `8` other checked Nebius regions have no L40S platforms. |
| L40S presets tried | `gpu-l40s-d/1gpu-16vcpu-96gb` (twice), `gpu-l40s-a/1gpu-16vcpu-64gb`, `gpu-l40s-a/1gpu-8vcpu-32gb`, `gpu-l40s-a/1gpu-24vcpu-96gb` |
| Fallback hardware | `1x H100`, preset `gpu-h100-sxm/1gpu-16vcpu-200gb`, image `ubuntu24.04-cuda13.0` |
| Rates | H100 `$2.95/hr`. L40S reference `$1.8172/hr`. |
| Run 1 (CUDA 12 abort) | `602 s`, about `$0.4933`. The default `vLLM` PyTorch wheel needed a newer CUDA driver than the image. |
| Run 2 (completed) | `900 s`, about `$0.7375`. |
| Total | `1,502 s`, `$1.2308`, under the `$3.00` cap. |
| Teardown | Verified. Nebius showed `0` instances and `0` disks after the run. |
| Cumulative Run 14b spend | `$25.87` of `$30.00` (`$4.13` remaining). |

The hardware differs from the confirmatory L40S run. This appendix reports H100 latency, actual H100 cost, and L40S-rate equivalent cost.

## 3. Frozen adapter and serving stack

| Item | Value |
|---|---|
| Base model | `Qwen/Qwen3.5-4B` rev `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a` |
| Architecture | `Qwen3_5ForConditionalGeneration` |
| Tokenizer | `tokenizer.json` sha256 `5f9e4d4901a92b997e463c1f46055088b6cca5ca61a6522d1b9f64c4bb81cb42` |
| Frozen adapter | `epoch3`, `adapter_model.safetensors` sha256 `065a05b48ff66a4ba41ac721e5cbbf11b6730b3d3e29520eb490fef6d0b61f5b` |
| Adapter training | 4-bit NF4 QLoRA (see `docs/run14b/PROFESSOR-RUN14B-V2-WRITEUP.md`) |
| Merge | `peft` `0.22.0` `merge_and_unload()` into `bfloat16` |
| Packages | `vllm` `0.35.0`, `torch` `2.14.0+cu130`, `transformers` `5.25.1`, `tokenizers` `0.23.3`, `triton` `3.8.0` |
| GDN kernels | `vLLM` used the FlashInfer GDN prefill kernel. `flash-linear-attention` and `causal-conv1d` were not installed. |
| Prompt slice | Set B stratum `C` prompts, sha256 `6566e52e64d38dffa377ce42c42c0fc49b690a278187a2f3aa844e31bdd2f296` |
| Source summary | `h2_vllm_benchmark_summary.json` sha256 `2f16fbf3e8c712d2ff1925825a9eb42939044914e1a84e5f393b8e8068b96d1e` |
| Amendment record | `amendment-h2-vllm-exploratory.json` sha256 `0d2e1e88ca8a1f4bb483c1f4f772e506fcc63e50e70628776f0130c76e8ecf9a` (local, not committed) |

`docs/run14b/run14b-v2-h2-vllm-summary.json` is a byte-identical copy of the source summary. The source holds no local paths, so nothing was stripped.

`LLM` kwargs for the `bfloat16` modes: `dtype="bfloat16"`, `max_model_len=73728`, `enable_prefix_caching=True`, `gpu_memory_utilization=0.9`, `max_num_seqs=16`, `trust_remote_code=False`, `language_model_only=True`.

The `fp8` modes use the same kwargs and add `quantization="fp8"`.

`SamplingParams`: `temperature=0.0`, `max_tokens=64`, `stop_token_ids=[248046, 248044]`.

## 4. Results on Set B stratum `C`

The slice has `n = 84` cases and `3,794,566` prompt tokens. The mean is `45,173` tokens per case. The shared prompt prefix is `1,444` characters.

Total latency adds the `GTL-S1` gate time `48.11 ms` to consumer latency. `H2 <= 1/5` needs total latency `<= 184.31 ms` and cost `<= $0.000063`.

| Mode | Accuracy (95% Wilson) | FP / WR | Consumer ms/case | Total ms/case | $/case H100 | $/case L40S-rate | Latency ratio vs `GTL-B` | Cost ratio vs `GTL-B` (H100 / L40S-rate) | `H2 <= 1/5` |
|---|---|---|---|---|---|---|---|---|---|
| `GTL-B` (reference) | `3/84` (`3.57%`) | `0 / 81` | `871.60` | `921.54` | n/a | `$0.000316` | `1.000` | `1.000` | Reference |
| `GTL-S1` HF eager L40S (confirmatory) | `84/84` (`100.0%`, [`95.63%`, `100.0%`]) | `0 / 0` | `6,080.15` | `6,132.43` | n/a | `$0.003069` | `6.655` | `9.712` | Fail |
| `vLLM bf16` sequential (`c = 1`) | `82/84` (`97.62%`, [`91.73%`, `99.34%`]) | `2 / 0` | `846.88` | `894.99` | `$0.000694` | `$0.000428` | `0.971` | `2.196 / 1.353` | Fail |
| `vLLM bf16` batched (`n = 84`) | `81/84` (`96.43%`, [`90.02%`, `98.78%`]) | `2 / 1` | `813.32` | `861.43` | `$0.000667` | `$0.000411` | `0.935` | `2.109 / 1.299` | Fail |
| `vLLM fp8` sequential (`c = 1`) | `81/84` (`96.43%`, [`90.02%`, `98.78%`]) | `2 / 1` | `688.15` | `736.26` | `$0.000564` | `$0.000347` | `0.799` | `1.785 / 1.099` | Fail |
| `vLLM fp8` batched (`n = 84`) | `80/84` (`95.24%`, [`88.39%`, `98.13%`]) | `2 / 2` | `672.56` | `720.67` | `$0.000551` | `$0.000340` | `0.782` | `1.744 / 1.074` | Fail |

FP means false publish. WR means wrong reason. All `4` `vLLM` modes returned valid JSON for `84/84` cases.

Sequential modes report the median per-case latency. Batched modes report the wall time divided by `84`.

## 5. Findings

**Finding A: latency drops, but the prefill floor blocks `1/5`.** `vLLM` cuts total latency by `6.85x` to `8.51x` against confirmatory HF eager `GTL-S1` (`6,132.43 ms`). All `4` `vLLM` modes beat `GTL-B` latency (`921.54 ms`). The fastest mode is `fp8` batched at `720.67 ms`. That value is still about `3.9x` the `184.31 ms` limit.

The stratum `C` prompts average `45,173` tokens. Only `1,444` characters are shared, so prefix caching saves little. In `fp8` batched mode, the wall time is `56.495 s` for `3,794,566` prompt tokens. That is about `67,166` prompt tokens per second. Consumer time is `672.56 ms` per case, which is mostly prefill. A faster serving stack alone does not reach `1/5`. Shorter or compressed prompts are necessary.

**Finding B: parity drift gives `2` false publishes in every mode.** Every `vLLM` mode has `2` false publishes. Accuracy is `80/84` to `82/84`. The confirmatory HF eager result is `84/84` with `0` false publishes. The likely cause is the merge of the NF4-trained QLoRA into `bfloat16`, together with the `vLLM` FlashInfer GDN kernels on H100. This benchmark does not isolate the two causes. The accuracy parity gate (`84/84`, `0` false publishes) fails.

**Cost:** every `vLLM` mode costs more per case than `GTL-B`. The lowest L40S-rate cost is `$0.000340`. The lowest H100 cost is `$0.000551`. Both are above `$0.000063`.

## 6. Limits

- The benchmark ran on H100, not on the confirmatory L40S. The L40S-rate cost is a rate conversion, not a measured L40S run.
- The results cover Set B stratum `C` only.
- The confirmatory verdict `H2` = "can't tell" stays unchanged.
