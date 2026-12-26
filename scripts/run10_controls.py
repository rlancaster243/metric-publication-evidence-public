#!/usr/bin/env python3
"""Known-bad and known-good controls for run 10 (plan section 7.5).

For a given template table, generate bundles and sealed truth into local
directories (outside the repo), then check:

- every defective template is scored HOLD by the sealed oracle
  (pilot.oracle.publication.expected_decision);
- every clean template is scored PUBLISH by that oracle;
- Arm B's mandatory checks (coverage, receipt, identity) raise no finding on
  the clean templates.

Prints aggregate counts only: no case ids, no per-case truth. Exit non-zero if
any control fails.

Do not commit bundles or sealed truth. Do not read the old sealed set.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from pilot.generator.spec import load_table  # noqa: E402
from pilot.oracle.publication import expected_decision  # noqa: E402
from pilot.pipeline import generate_to_dirs  # noqa: E402
from pilot.tools.run_check import CHECK_KINDS, run_check  # noqa: E402

HOLD = "HOLD"
PUBLISH = "PUBLISH"


class WriteRefused(SystemExit):
    """Refused because a write path is inside the repo or otherwise unsafe."""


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


def load_truth(sealed_dir: Path) -> dict[str, dict]:
    truth: dict[str, dict] = {}
    for path in sorted(sealed_dir.glob("*.truth.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        case_id = record["case_id"]
        if case_id in truth:
            raise ValueError("duplicate sealed truth file for one case")
        truth[case_id] = record
    return truth


def run_controls(table: dict, bundles_out: Path, sealed_out: Path) -> dict:
    refuse_inside_repo(bundles_out, sealed_out)
    bundles_out.mkdir(parents=True, exist_ok=True)
    sealed_out.mkdir(parents=True, exist_ok=True)
    if any(bundles_out.iterdir()):
        raise WriteRefused(f"refusing to write into non-empty bundles dir {bundles_out}")
    if any(sealed_out.iterdir()):
        raise WriteRefused(f"refusing to write into non-empty sealed dir {sealed_out}")

    results = generate_to_dirs(table, bundles_out, sealed_out)
    truth = load_truth(sealed_out)
    if len(truth) != len(results):
        raise ValueError("sealed truth count does not match generated cases")

    n_clean = n_defective = 0
    oracle_clean_publish = oracle_defective_hold = 0
    oracle_clean_failures = oracle_defective_failures = 0
    truth_mismatch = 0
    b_clean_pass = 0
    b_clean_finding_templates = 0
    b_finding_count = 0

    for result in results:
        info = truth[result.case_id]
        expected = info["expected_decision"]
        stratum = info["stratum"]
        oracle = expected_decision(result.bundle_dir)
        if expected != oracle.decision:
            truth_mismatch += 1

        if stratum == "clean":
            n_clean += 1
            if oracle.decision == PUBLISH:
                oracle_clean_publish += 1
            else:
                oracle_clean_failures += 1
            findings = []
            for kind in CHECK_KINDS:
                findings.extend(run_check(result.bundle_dir, kind))
            if findings:
                b_clean_finding_templates += 1
                b_finding_count += len(findings)
            else:
                b_clean_pass += 1
        else:
            n_defective += 1
            if oracle.decision == HOLD:
                oracle_defective_hold += 1
            else:
                oracle_defective_failures += 1

    known_bad_ok = oracle_defective_failures == 0 and n_defective > 0
    known_good_oracle_ok = oracle_clean_failures == 0 and n_clean > 0
    known_good_b_ok = b_clean_finding_templates == 0 and n_clean > 0
    ok = (
        known_bad_ok
        and known_good_oracle_ok
        and known_good_b_ok
        and truth_mismatch == 0
        and len(results) == n_clean + n_defective
    )
    return {
        "templates": len(results),
        "clean": n_clean,
        "defective": n_defective,
        "oracle_clean_publish": oracle_clean_publish,
        "oracle_defective_hold": oracle_defective_hold,
        "oracle_clean_failures": oracle_clean_failures,
        "oracle_defective_failures": oracle_defective_failures,
        "sealed_truth_oracle_mismatches": truth_mismatch,
        "b_mandatory_clean_pass": b_clean_pass,
        "b_mandatory_clean_templates_with_findings": b_clean_finding_templates,
        "b_mandatory_clean_finding_count": b_finding_count,
        "known_bad_ok": known_bad_ok,
        "known_good_oracle_ok": known_good_oracle_ok,
        "known_good_b_ok": known_good_b_ok,
        "ok": ok,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run 10 known-bad / known-good controls.")
    parser.add_argument("--table", type=Path, required=True, help="template table JSON")
    parser.add_argument(
        "--bundles-out",
        type=Path,
        required=True,
        help="local directory for generated bundles (outside the repo)",
    )
    parser.add_argument(
        "--sealed-out",
        type=Path,
        required=True,
        help="local directory for sealed truth (outside the repo)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        table = load_table(args.table)
        report = run_controls(table, args.bundles_out, args.sealed_out)
    except WriteRefused as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(json.dumps(report, sort_keys=True, indent=2, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
