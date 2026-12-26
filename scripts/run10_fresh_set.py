#!/usr/bin/env python3
"""Build the run 10 template table (and optionally generate sealed truth).

This script constructs a 90-template table from a recorded run 10 seed. It does
not author the fresh set: authorship flags are supplied by whoever runs the
separate sealed step, and must be stated truthfully. Outputs are written only
to directories given on the command line, and never inside the repo.

Do not run this against the old sealed set. Do not commit the table or truth.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from pilot.canonical import sha256_file, sha256_hex  # noqa: E402
from pilot.generator.spec import (  # noqa: E402
    FAULT_VARIANTS,
    HISTORY_SHAPES,
    NEAR_MISS_FEATURES,
    PARAM_BANDS,
    PARAM_NAMES,
    SPEC_VERSION,
    validate_table,
)
from pilot.pipeline import generate_to_dirs  # noqa: E402

# T000-T099 reserved for the earlier Design Q set; T900-T999 for the repo test
# table (T901-T912). Run 10 uses T200-T289 so ids do not collide with either.
ID_START = 200
N_CLEAN = 45
N_NUMERIC_PER_FAMILY = 10
N_PROCESS_PER_FAMILY = 5
NUMERIC_FAMILIES = ("N1", "N2", "N3")
PROCESS_FAMILIES = ("P1", "P2", "P3")
N2_VARIANTS = FAULT_VARIANTS["N2"]
N3_VARIANTS = FAULT_VARIANTS["N3"]
AUTHOR = "Professor"
RUN10_SEED_DOMAIN = "mpe-run10-templates-v1"

# Near-miss share for 45 clean templates. G4's protocol rule is only defined
# for 29 (Design Q, at least 15) and 2 (Design P, at least 1); 45 is unspecified
# so this script does not call g4.check. 24 of 45 is a recorded construction
# choice (strictly above the Q ratio 15/29), not a G4 pass.
N_NEAR_MISS = 24

COVERAGE_NON_P1 = ("full_margin", "exact")


class WriteRefused(SystemExit):
    """Refused because a write path is inside the repo or otherwise unsafe."""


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


def template_id_for(index: int) -> str:
    return f"T{ID_START + index:03d}"


def derived_seed(run10_seed: int, template_id: str) -> int:
    """Deterministic per-template seed from the recorded run 10 seed.

    Uses the first 16 hex digits of sha256(canonical({domain, run10_seed, template_id})),
    so the table rebuilds byte-identically for the same recorded seed.
    """
    digest = sha256_hex(
        {
            "domain": RUN10_SEED_DOMAIN,
            "run10_seed": run10_seed,
            "template_id": template_id,
        }
    )
    return int(digest[:16], 16)


def _ternary4(n: int) -> list[int]:
    digits = []
    for _ in range(4):
        digits.append(n % 3)
        n //= 3
    return digits


def _params_from_code(code: int, *, short_one: bool) -> dict[str, str]:
    """Seven parameter bands from a 0..80 codeword plus layout/profile extras.

    Four ternary digits plus a parity on input_offset_mix give Hamming distance
    at least 2 on those five parameters for distinct codewords. coverage_layout
    is never short_one except for P1.
    """
    d0, d1, d2, d3 = _ternary4(code % 81)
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


def _history(index: int, family: str | None) -> str:
    shape = HISTORY_SHAPES[index % len(HISTORY_SHAPES)]
    if family == "P2" and shape == "single":
        return "revised_2"
    return shape


def _near_miss(index: int, params: dict[str, str]) -> list[str]:
    if index >= N_NEAR_MISS:
        return []
    base = [
        "return_at_a_plus_w",
        "tie_at_a_excluded",
        "duplicate_rows",
    ]
    chosen: list[str] = [base[index % 3]]
    if index % 2 == 0:
        extra = base[(index + 1) % 3]
        if extra not in chosen:
            chosen.append(extra)
    if params["multi_activation"] != "none":
        chosen.append("multi_activation")
    if params["null_density"] != "none":
        chosen.append("null_returns_counted")
    # Keep spec order; reject unknowns by construction.
    order = {name: i for i, name in enumerate(NEAR_MISS_FEATURES)}
    return sorted(set(chosen), key=lambda name: order[name])


def _authorship(saw_arm_prompts: bool, saw_predictions: bool) -> dict[str, Any]:
    return {
        "author": AUTHOR,
        "saw_arm_prompts": saw_arm_prompts,
        "saw_predictions": saw_predictions,
    }


def _template(
    index: int,
    run10_seed: int,
    *,
    stratum: str,
    family: str | None,
    fault_variant: str | None,
    saw_arm_prompts: bool,
    saw_predictions: bool,
    code: int,
) -> dict[str, Any]:
    tid = template_id_for(index)
    short_one = family == "P1"
    params = _params_from_code(code, short_one=short_one)
    if fault_variant == "fanout_join" and params["multi_activation"] == "none":
        params = dict(params)
        params["multi_activation"] = "some"
    near = _near_miss(index, params) if stratum == "clean" else []
    return {
        "template_id": tid,
        "seed": derived_seed(run10_seed, tid),
        "stratum": stratum,
        "family": family,
        "fault_variant": fault_variant,
        "near_miss": near,
        "params": params,
        "history_shape": _history(index, family),
        "authorship": _authorship(saw_arm_prompts, saw_predictions),
    }


def build_run10_table(
    run10_seed: int,
    *,
    saw_arm_prompts: bool,
    saw_predictions: bool,
) -> dict[str, Any]:
    """Return the 90-template run 10 table. Does not write files."""
    templates: list[dict[str, Any]] = []
    index = 0
    # Stride 7 is coprime to 81, so the first 45 codewords are distinct and
    # spread through the 4-digit ternary space (not a prefix that omits a band).
    for i in range(N_CLEAN):
        templates.append(
            _template(
                index,
                run10_seed,
                stratum="clean",
                family=None,
                fault_variant=None,
                saw_arm_prompts=saw_arm_prompts,
                saw_predictions=saw_predictions,
                code=(i * 7) % 81,
            )
        )
        index += 1
    for family in NUMERIC_FAMILIES:
        variants: tuple[str | None, ...]
        if family == "N1":
            variants = (None,) * N_NUMERIC_PER_FAMILY
        elif family == "N2":
            variants = tuple(N2_VARIANTS[i % len(N2_VARIANTS)] for i in range(N_NUMERIC_PER_FAMILY))
        elif family == "N3":
            variants = tuple(N3_VARIANTS[i % len(N3_VARIANTS)] for i in range(N_NUMERIC_PER_FAMILY))
        else:
            raise AssertionError(f"unhandled numeric family {family!r}")
        for variant in variants:
            templates.append(
                _template(
                    index,
                    run10_seed,
                    stratum="numeric",
                    family=family,
                    fault_variant=variant,
                    saw_arm_prompts=saw_arm_prompts,
                    saw_predictions=saw_predictions,
                    code=((index + 50) * 7) % 81,
                )
            )
            index += 1
    for family in PROCESS_FAMILIES:
        for _ in range(N_PROCESS_PER_FAMILY):
            templates.append(
                _template(
                    index,
                    run10_seed,
                    stratum="process",
                    family=family,
                    fault_variant=None,
                    saw_arm_prompts=saw_arm_prompts,
                    saw_predictions=saw_predictions,
                    code=((index + 90) * 7) % 81,
                )
            )
            index += 1
    table = {"spec_version": SPEC_VERSION, "templates": templates}
    validate_table(table)
    return table


def counts(table: dict[str, Any]) -> dict[str, Any]:
    templates = table["templates"]
    stratum = Counter(t["stratum"] for t in templates)
    family = Counter("clean" if t["family"] is None else t["family"] for t in templates)
    n2 = Counter(t["fault_variant"] for t in templates if t["family"] == "N2")
    n3 = Counter(t["fault_variant"] for t in templates if t["family"] == "N3")
    near = sum(1 for t in templates if t["stratum"] == "clean" and t["near_miss"])
    return {
        "n_templates": len(templates),
        "stratum": dict(stratum),
        "family": dict(family),
        "n2_variants": dict(n2),
        "n3_variants": dict(n3),
        "clean_near_miss": near,
    }


def clean_min_param_distance(table: dict[str, Any]) -> int | None:
    """Hamming distance over the seven params, clean templates only. None if <2 clean."""
    clean = [t for t in table["templates"] if t["stratum"] == "clean"]
    if len(clean) < 2:
        return None
    min_d: int | None = None
    for i, a in enumerate(clean):
        for b in clean[i + 1 :]:
            d = sum(1 for name in PARAM_NAMES if a["params"][name] != b["params"][name])
            min_d = d if min_d is None else min(min_d, d)
    return min_d


def write_table(table: dict[str, Any], path: Path) -> str:
    refuse_inside_repo(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise WriteRefused(f"refusing to overwrite existing table {path}")
    data = json.dumps(table, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    path.write_text(data, encoding="utf-8")
    return sha256_file(path)


def generate_from_table(table: dict[str, Any], bundles_out: Path, sealed_out: Path) -> int:
    refuse_inside_repo(bundles_out, sealed_out)
    bundles_out.mkdir(parents=True, exist_ok=True)
    sealed_out.mkdir(parents=True, exist_ok=True)
    if any(bundles_out.iterdir()):
        raise WriteRefused(f"refusing to write into non-empty bundles dir {bundles_out}")
    if any(sealed_out.iterdir()):
        raise WriteRefused(f"refusing to write into non-empty sealed dir {sealed_out}")
    results = generate_to_dirs(table, bundles_out, sealed_out)
    return len(results)


def _print_report(table: dict[str, Any], *, file_sha256: str | None, generated: int | None) -> None:
    report = {
        "table_sha256": sha256_hex(table),
        "file_sha256": file_sha256,
        "author": AUTHOR,
        "id_start": ID_START,
        "id_end": ID_START + len(table["templates"]) - 1,
        "generated_cases": generated,
        **counts(table),
        "clean_min_param_distance": clean_min_param_distance(table),
    }
    print(json.dumps(report, sort_keys=True, indent=2, ensure_ascii=False))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Build the run 10 template table (does not author the set)."
    )
    parser.add_argument(
        "--seed",
        type=parse_seed,
        default=None,
        help="recorded run 10 seed (int). Required unless --from-table is set.",
    )
    parser.add_argument(
        "--saw-arm-prompts",
        type=parse_bool,
        default=None,
        help="true/false: the sealed-step author saw arm prompts. Required when building.",
    )
    parser.add_argument(
        "--saw-predictions",
        type=parse_bool,
        default=None,
        help="true/false: the sealed-step author saw predictions. Required when building.",
    )
    parser.add_argument(
        "--table-out",
        type=Path,
        default=None,
        help="path of the template table JSON (must be outside the repo).",
    )
    parser.add_argument(
        "--from-table",
        type=Path,
        default=None,
        help="existing table to generate from (tests / regenerate). Not a run 10 authoring path.",
    )
    parser.add_argument(
        "--bundles-out",
        type=Path,
        default=None,
        help="directory for generated bundles (outside the repo). Requires --sealed-out.",
    )
    parser.add_argument(
        "--sealed-out",
        type=Path,
        default=None,
        help="directory for sealed truth files (outside the repo). Requires --bundles-out.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.from_table is not None:
            table_path = args.from_table
            if not table_path.is_file():
                print(f"from-table is not a file: {table_path}", file=sys.stderr)
                return 2
            table = validate_table(json.loads(table_path.read_text(encoding="utf-8")))
            file_sha = sha256_file(table_path)
            generated = None
            if args.bundles_out is None or args.sealed_out is None:
                print(
                    "--from-table requires --bundles-out and --sealed-out (generate only).",
                    file=sys.stderr,
                )
                return 2
            generated = generate_from_table(table, args.bundles_out, args.sealed_out)
            _print_report(table, file_sha256=file_sha, generated=generated)
            return 0

        if args.seed is None or args.saw_arm_prompts is None or args.saw_predictions is None:
            print(
                "building the run 10 table requires --seed, --saw-arm-prompts and --saw-predictions.",
                file=sys.stderr,
            )
            return 2
        if args.table_out is None:
            print("building the run 10 table requires --table-out (outside the repo).", file=sys.stderr)
            return 2
        if (args.bundles_out is None) ^ (args.sealed_out is None):
            print("--bundles-out and --sealed-out must be given together.", file=sys.stderr)
            return 2

        table = build_run10_table(
            args.seed,
            saw_arm_prompts=args.saw_arm_prompts,
            saw_predictions=args.saw_predictions,
        )
        file_sha = write_table(table, args.table_out)
        generated = None
        if args.bundles_out is not None and args.sealed_out is not None:
            generated = generate_from_table(table, args.bundles_out, args.sealed_out)
        _print_report(table, file_sha256=file_sha, generated=generated)
        return 0
    except WriteRefused as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
