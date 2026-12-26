# ADR-001: Mathlib is not a dependency; infra path deferred

## Status

Accepted, 2026-12-04, decided by Russell Lancaster on his voice call.

## Context

PR #1's lean CI job, on the old base `086352ec` with Mathlib `v4.37.0-rc2` at `0c200c9b` and lean-action `v1.7.1` with `use-mathlib-cache` set to true, died on `ubuntu-24.04` GitHub runners with "No space left on device". That happened on 4 of 4 attempts of run 47373476201 (10:13–10:49 AM CT) and on `b5b04469`.

Debug Examiner's read-only log pull found that passing runs carried a ~2.2 GB (2,215,746,033 bytes) restored `.lake` cache plus a fresh `lake exe cache get` of 9165 Mathlib files on top of it: a double copy, the same pattern as leanprover/lean-action issue #3. The root cause is not formally proven.

PR #2 (merge `aaae0fe9`, 11:20 AM CT) made the core Mathlib-free: the lakefile has no Mathlib, `lake-manifest` packages are `[]`, and `ci.yml` sets `use-mathlib-cache` to `"false"`. PR #1 was then updated onto main (head `198fbc48`). That head went green on both lean and tlc (run 47395481687, 12:14 PM CT) and was merged at 12:44 PM CT (`9e60d05c`).

## Decision

`main` stays Mathlib-free (Lean core only). Do not add Mathlib or Batteries as a dependency.

Switch to the deferred Plan B only if Mathlib is required to pursue the evidence this plan seeks (for example, a proof needs a Mathlib lemma). Until then, stay on the Mathlib-free ("canary") path.

## Deferred plan

Plan B, the "infra path", was proposed by Principal Architect at 12:22 PM CT on 2026-12-04. If triggered, it would re-add Mathlib pinned in the manifest and use Mathlib's prebuilt cache (`lake exe cache get`) as the only cache, setting lean-action `use-github-cache: false`, and optionally caching only `.lake/build` keyed on `lean-toolchain` and `lake-manifest.json`. It would also add a SHA-pinned disk cleanup step before the fetch (for example, `jlumbroso/free-disk-space`, as lean-eval does) and a free-space check (`df`) that fails the job loudly under a set threshold, so a runner image change shows up as a clear error. lean-action and the cleanup action would be pinned to full SHAs.

Rejected alternatives: larger or self-hosted runners (cost; self-hosted would run builder code on owner hardware), and split prep/verify jobs (those would push `.lake` through the 10 GB GitHub cache).

Estimated one-time cost: one builder PR of about 20 lines across `ci.yml`, the lakefile, and the manifest, taken through the full review loop and Russell's merge. A cold first run fetches about 2.2 GB, and time to first green is realistically hours. It also needs Russell to lift the current Mathlib-off policy and decide on deleting the two stale ~2.2 GB cache entries on `refs/pull/1/merge`.

## Consequences

`main` remains Lean core only. Plan B is recorded here and is not implemented until the trigger above fires. A later Plan B PR still requires Russell to lift the Mathlib-off policy and to decide whether to delete those two stale cache entries. The stale Mathlib pin in `docs/grokbot-experiment-protocol-v2.md` is replaced in this same PR.

## Follow-ups

The stale Mathlib pin in `docs/grokbot-experiment-protocol-v2.md` (previously at lines 171 and 566 on `main` at `9e60d05c`, Mathlib `v4.37.0-rc2` / `0c200c9b` at old base `086352ec`) is fixed in this same PR. The protocol now states that Mathlib is not a dependency and has been removed, and points here for the deferral and the Plan B trigger.

## References

- [PR #1](https://github.com/rlancaster243/metric-publication-evidence/pull/1)
- [PR #2](https://github.com/rlancaster243/metric-publication-evidence/pull/2)
- GitHub Actions run [47373476201](https://github.com/rlancaster243/metric-publication-evidence/actions/runs/47373476201) (lean failures on the old Mathlib-bearing base)
- GitHub Actions run [47395481687](https://github.com/rlancaster243/metric-publication-evidence/actions/runs/47395481687) (green lean and tlc on `198fbc48`)
- [lean-action issue #3](https://github.com/leanprover/lean-action/issues/3)
- [LeanProject template workflow](https://github.com/leanprover-community/LeanProject/blob/main/.github/workflows/build-project.yml)
