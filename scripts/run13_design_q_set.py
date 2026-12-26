#!/usr/bin/env python3
"""Build and G4-validate a fresh Protocol v2 Design Q (47-template) table for Run 13.

Constructs 47 templates (T300-T346) from a recorded seed:
- 29 independent clean templates (>= 15 near-miss; pairwise Hamming distance >= 2
  across the 7 template parameters, verified directly by `pilot.g4.check`)
- 9 numeric defective templates (3 x N1, 3 x N2 rotating all 3 variants,
  3 x N3 rotating all 3 variants)
- 9 process defective templates (3 x P1, 3 x P2, 3 x P3)

Outputs are written ONLY outside the repository (refuses any path under the repo root)
so sealed template tables and truth files are never committed.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from pilot.canonical import sha256_file, sha256_hex  # noqa: E402
from pilot.g4 import check as check_g4  # noqa: E402
from pilot.generator.spec import (  # noqa: E402
    FAULT_VARIANTS,
    HISTORY_SHAPES,
    PARAM_BANDS,
    SPEC_VERSION,
    validate_table,
)
from pilot.prng import SplitMix64  # noqa: E402

# Non-colliding ID block: T000-T099 (early Q), T200-T289 (Run 10), T901-T912 (tests).
ID_START = 300
N_CLEAN = 29
N_NEAR_MISS = 16  # >= 15 required by Protocol v2 Gate G4
N_PER_FAMILY = 3
NUMERIC_FAMILIES = ("N1", "N2", "N3")
PROCESS_FAMILIES = ("P1", "P2", "P3")
COVERAGE_NON_P1 = ("full_margin", "exact")
RUN13_SEED_DOMAIN = "mpe-run13-design-q-templates-v1"


class WriteRefused(SystemExit):
    """Refused because a target path is inside the repository."""


def parse_bool(value: str) -> bool:
    key = value.strip().lower()
    if key in ("true", "yes", "1"):
        return True
    if key in ("false", "no", "0"):
        return False
    raise argparse.ArgumentTypeError(f"expected true/false, got {value!r}")


def parse_seed(value: str) -> int:
    text = value.strip()
    try:
        seed = int(text, 0)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"seed must be an int, got {value!r}") from exc
    if isinstance(seed, bool) or seed < 0 or seed >= 1 << 64:
        raise argparse.ArgumentTypeError("seed must satisfy 0 <= seed < 2**64")
    return seed


def is_inside_repo(path: Path, repo: Path = REPO_ROOT) -> bool:
    try:
        path.resolve().relative_to(repo.resolve())
    except ValueError:
        return False
    return True


def refuse_inside_repo(*paths: Path) -> None:
    for path in paths:
        if is_inside_repo(path):
            raise WriteRefused(
                f"refusing to write inside the repo: {path.resolve()} is under {REPO_ROOT.resolve()}"
            )


def _ternary4(n: int) -> tuple[int, int, int, int]:
    d0 = n % 3
    n //= 3
    d1 = n % 3
    n //= 3
    d2 = n % 3
    n //= 3
    d3 = n % 3
    return d0, d1, d2, d3


def _params_from_code(code: int, *, short_one: bool, force_multi: bool = False) -> dict[str, str]:
    """Build 7-parameter bands from a ternary MDS codeword (0..80).

    Any two distinct codes in 0..80 differ in at least 2 of the first 5 parameters
    (4 ternary digits + sum-mod-3 parity on input_offset_mix), guaranteeing pairwise
    Hamming distance >= 2 by construction.
    """
    d0, d1, d2, d3 = _ternary4(code % 81)
    if force_multi and d2 == 0:
        d2 = 1
    parity = (d0 + d1 + d2 + d3) % 3
    layout = "short_one" if short_one else COVERAGE_NON_P1[code % 2]
    profile = PARAM_BANDS["distractor_profile"][(code // 2) % 3]
    return {
        "cohort_size": PARAM_BANDS["cohort_size"][d0],
        "event_density": PARAM_BANDS["event_density"][d1],
        "multi_activation": PARAM_BANDS["multi_activation"][d2],
        "null_density": PARAM_BANDS["null_density"][d3],
        "input_offset_mix": PARAM_BANDS["input_offset_mix"][parity],
        "coverage_layout": layout,
        "distractor_profile": profile,
    }


def _derived_seed(run13_seed: int, template_id: str) -> int:
    digest = sha256_hex(
        {
            "domain": RUN13_SEED_DOMAIN,
            "run13_seed": run13_seed,
            "template_id": template_id,
        }
    )
    return int(digest[:16], 16)


def _near_miss_features(index: int, params: dict[str, str]) -> list[str]:
    if index >= N_NEAR_MISS:
        return []
    always_legal = ("return_at_a_plus_w", "tie_at_a_excluded", "duplicate_rows")
    picked = [always_legal[index % len(always_legal)]]
    if index % 2 == 1:
        second = always_legal[(index + 1) % len(always_legal)]
        if second not in picked:
            picked.append(second)
    if params["multi_activation"] != "none" and index % 3 == 0:
        picked.append("multi_activation")
    if params["null_density"] != "none" and index % 4 == 1:
        picked.append("null_returns_counted")
    return picked


def _history(index: int, family: str | None) -> str:
    shape = HISTORY_SHAPES[index % len(HISTORY_SHAPES)]
    if family == "P2" and shape == "single":
        return "revised_2"
    return shape


def build_design_q_table(
    run13_seed: int,
    *,
    author: str,
    saw_arm_prompts: bool,
    saw_predictions: bool,
) -> dict[str, Any]:
    """Deterministically build a 47-template Design Q table passing validate_table and G4."""
    if not isinstance(author, str) or not author.strip():
        raise ValueError("author must be a non-empty string")
    rng = SplitMix64(
        int(sha256_hex({"domain": RUN13_SEED_DOMAIN, "seed": run13_seed})[:16], 16)
    )
    codes = list(range(81))
    # Fisher-Yates shuffle with deterministic SplitMix64
    for i in range(len(codes) - 1, 0, -1):
        j = rng.below(i + 1)
        codes[i], codes[j] = codes[j], codes[i]

    auth = {
        "author": author.strip(),
        "saw_arm_prompts": bool(saw_arm_prompts),
        "saw_predictions": bool(saw_predictions),
    }

    templates: list[dict[str, Any]] = []
    idx = 0

    # 29 clean templates (distinct codewords -> pairwise Hamming distance >= 2).
    for c_idx in range(N_CLEAN):
        tid = f"T{ID_START + idx:03d}"
        params = _params_from_code(codes[idx], short_one=False)
        templates.append(
            {
                "template_id": tid,
                "seed": _derived_seed(run13_seed, tid),
                "stratum": "clean",
                "family": None,
                "fault_variant": None,
                "near_miss": _near_miss_features(c_idx, params),
                "params": params,
                "history_shape": _history(idx, None),
                "authorship": dict(auth),
            }
        )
        idx += 1

    # 9 numeric templates (3 x N1, 3 x N2 rotating variants, 3 x N3 rotating variants).
    for fam in NUMERIC_FAMILIES:
        variants = FAULT_VARIANTS.get(fam, (None, None, None))
        for v_idx in range(N_PER_FAMILY):
            tid = f"T{ID_START + idx:03d}"
            variant = variants[v_idx % len(variants)]
            params = _params_from_code(
                codes[idx],
                short_one=False,
                force_multi=(variant == "fanout_join"),
            )
            templates.append(
                {
                    "template_id": tid,
                    "seed": _derived_seed(run13_seed, tid),
                    "stratum": "numeric",
                    "family": fam,
                    "fault_variant": variant,
                    "near_miss": [],
                    "params": params,
                    "history_shape": _history(idx, fam),
                    "authorship": dict(auth),
                }
            )
            idx += 1

    # 9 process templates (3 x P1, 3 x P2, 3 x P3).
    for fam in PROCESS_FAMILIES:
        for _ in range(N_PER_FAMILY):
            tid = f"T{ID_START + idx:03d}"
            params = _params_from_code(codes[idx], short_one=(fam == "P1"))
            templates.append(
                {
                    "template_id": tid,
                    "seed": _derived_seed(run13_seed, tid),
                    "stratum": "process",
                    "family": fam,
                    "fault_variant": None,
                    "near_miss": [],
                    "params": params,
                    "history_shape": _history(idx, fam),
                    "authorship": dict(auth),
                }
            )
            idx += 1

    table = {"spec_version": SPEC_VERSION, "templates": templates}
    validate_table(table)
    return table


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build and G4-validate Run 13 Design Q (47-template) table outside the repo"
    )
    parser.add_argument("--seed", required=True, type=parse_seed)
    parser.add_argument("--out-table", required=True, type=Path)
    parser.add_argument("--author", required=True)
    parser.add_argument("--saw-arm-prompts", required=True, type=parse_bool)
    parser.add_argument("--saw-predictions", required=True, type=parse_bool)
    args = parser.parse_args(argv)

    refuse_inside_repo(args.out_table)
    table = build_design_q_table(
        args.seed,
        author=args.author,
        saw_arm_prompts=args.saw_arm_prompts,
        saw_predictions=args.saw_predictions,
    )
    report = check_g4(table)

    args.out_table.parent.mkdir(parents=True, exist_ok=True)
    args.out_table.write_text(
        json.dumps(table, sort_keys=True, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    file_sha = sha256_file(args.out_table)

    summary = {
        "design": "Q",
        "templates": len(table["templates"]),
        "clean": sum(1 for t in table["templates"] if t["stratum"] == "clean"),
        "numeric": sum(1 for t in table["templates"] if t["stratum"] == "numeric"),
        "process": sum(1 for t in table["templates"] if t["stratum"] == "process"),
        "file_sha256": file_sha,
        "g4": dataclasses.asdict(report),
    }
    print(json.dumps(summary, sort_keys=True, indent=2, ensure_ascii=False))
    ok = report.pairwise_ok and report.near_miss_ok and report.authorship_ok
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
