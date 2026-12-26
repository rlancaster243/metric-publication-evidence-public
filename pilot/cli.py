"""Command-line interface for the MPE pilot."""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any, Sequence

from pilot.arms.definitions import ARMS
from pilot.canonical import sha256_file
from pilot.dryrun import DryRunBudget, MockRankerClient, OracleRunner, make_dry_run_reviewer_factory
from pilot.g4 import G4Error
from pilot.g4 import check as check_g4
from pilot.generator.spec import SpecError, load_table
from pilot.live import (
    assert_live,
    check_run11_selection,
    enforce_run10_live,
    enforce_run11_live,
    load_budget,
    run11_selected,
    make_client,
    run10_live_selected,
)
from pilot.manifest import ManifestError, build_manifest, verify_manifest, write_manifest
from pilot.models.base import BudgetExceeded, LiveCallRefused, ProviderError
from pilot.pipeline import generate_to_dirs, run_pipeline
from pilot.spend import SpendGuard
from pilot.tools.runner import SubprocessRunner
from pilot.transport import env_api_key_provider, make_https_transport

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TEST_TABLE = REPO_ROOT / "pilot" / "tests" / "data" / "test_templates.json"


def _print_json(obj: object) -> None:
    print(json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False))


def _cmd_g4(args: argparse.Namespace) -> int:
    try:
        report = check_g4(load_table(args.table))
    except (OSError, ValueError, SpecError, G4Error) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    _print_json(dataclasses.asdict(report))
    return 0 if (report.pairwise_ok and report.near_miss_ok) else 1


def _cmd_generate(args: argparse.Namespace) -> int:
    try:
        results = generate_to_dirs(load_table(args.table), args.out, args.sealed_dir)
    except (OSError, ValueError, SpecError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    _print_json({"cases": len(results), "case_ids": [r.case_id for r in results]})
    return 0


def _cmd_manifest_build(args: argparse.Namespace) -> int:
    try:
        manifest = build_manifest(
            REPO_ROOT,
            template_table_path=args.table,
            template_table_sha256=args.table_sha256,
            budget_sha256=args.budget_sha256,
        )
        digest = write_manifest(manifest, args.out)
    except ManifestError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    _print_json({"manifest": str(args.out), "sha256": digest})
    return 0


def _cmd_manifest_verify(args: argparse.Namespace) -> int:
    try:
        verify_manifest(args.manifest, REPO_ROOT, template_table_path=args.table)
    except ManifestError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    _print_json({"ok": True, "manifest": str(args.manifest)})
    return 0


def _cmd_dry_run(args: argparse.Namespace) -> int:
    table_path, out_dir = Path(args.table), Path(args.out)
    sealed_dir = Path(args.sealed_dir) if args.sealed_dir else out_dir / "sealed"
    try:
        table = load_table(table_path)
        out_dir.mkdir(parents=True, exist_ok=True)
        manifest = build_manifest(
            REPO_ROOT, template_table_path=table_path, template_table_sha256=sha256_file(table_path)
        )
        manifest_path = out_dir / "manifest.json"
        write_manifest(manifest, manifest_path)
        guard = SpendGuard(DryRunBudget(), ledger_path=out_dir / "spend.jsonl")
        summary = run_pipeline(
            table,
            out_dir,
            sealed_dir,
            reviewer_client_factory=make_dry_run_reviewer_factory(),
            ranker_client=MockRankerClient(),
            guard=guard,
            runner=OracleRunner(),
            replicates=args.replicates,
            manifest_path=manifest_path,
            manifest=manifest,
            live=False,
            run_id="dry-run",
            **_run10_pipeline_kwargs(args, live=False),
        )
        _write_summary(out_dir, summary)
    except (OSError, ValueError, SpecError, ManifestError, BudgetExceeded) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    _print_json(summary)
    return 0


def _is_within(child: Path, parent: Path) -> bool:
    child_r, parent_r = child.resolve(), parent.resolve()
    return child_r == parent_r or parent_r in child_r.parents


def _write_summary(out_dir: Path, summary: dict) -> None:
    data = json.dumps(summary, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    (out_dir / "summary.json").write_text(data, encoding="utf-8")


def parse_arm_list(value: str | None) -> tuple[str, ...] | None:
    if value is None:
        return None
    parts = tuple(p.strip() for p in value.split(",") if p.strip())
    if not parts:
        raise ValueError("arms must be a non-empty comma-separated list")
    unknown = [name for name in parts if name not in ARMS]
    if unknown:
        raise ValueError(f"unknown arm: {unknown[0]!r}")
    return parts


def _add_run10_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--prompt-condition",
        choices=("baseline", "fix", "rule-only", "budget-only"),
        default=None,
        help="reviewer_common.txt (baseline), reviewer_common_fix.txt (fix), "
        "reviewer_common_rule.txt (rule-only) or reviewer_common_budget.txt (budget-only); "
        "default baseline, unrecorded",
    )
    parser.add_argument(
        "--arms",
        default=None,
        help="comma-separated arm names (default: all seven)",
    )
    parser.add_argument(
        "--skip-unused-ranker",
        action="store_true",
        default=False,
        help="skip System 1 / Gemini ranking when no selected arm uses it",
    )
    parser.add_argument(
        "--log-rationale",
        action="store_true",
        default=False,
        help="write rationale.jsonl (reviewer final answer and opened item ids); does not change requests",
    )
    parser.add_argument(
        "--record-prompt-hashes",
        action="store_true",
        default=False,
        help="write prompt_hashes.jsonl (sha256 only, never request bodies)",
    )
    parser.add_argument(
        "--record-cell-seed",
        action="store_true",
        default=False,
        help="record sha256([seed, case_id, arm, replicate]) on each decision; temperature 0 may ignore it",
    )
    parser.add_argument(
        "--run10-spend-record",
        default=None,
        help="cumulative run 10 spend JSON shared by all four cells (see pilot/run10/ceiling.json)",
    )
    parser.add_argument(
        "--run10-cell",
        default=None,
        help="A-baseline, B-baseline, A-fix, or B-fix; run 11: A-rule-only, B-rule-only, "
        "A-budget-only, or B-budget-only",
    )
    parser.add_argument(
        "--run10-init-spend-record",
        action="store_true",
        default=False,
        help="create the run 10 spend record (first cell only)",
    )
    parser.add_argument(
        "--run10-ceiling",
        default=None,
        help="path to ceiling.json; live run 10 must name pilot/run10/ceiling.json "
        "(that file is always the ceiling; default: that path)",
    )


def _run10_selected_from_args(args: argparse.Namespace) -> bool:
    return run10_live_selected(
        prompt_condition=args.prompt_condition,
        run10_cell=args.run10_cell,
        run10_init_spend_record=bool(args.run10_init_spend_record),
        run10_ceiling_path=args.run10_ceiling,
        run10_spend_record=args.run10_spend_record,
        arms=parse_arm_list(args.arms),
        replicates=args.replicates,
    )


def _run10_pipeline_kwargs(args: argparse.Namespace, *, live: bool = False) -> dict[str, Any]:
    kwargs: dict[str, Any] = {}
    arms = parse_arm_list(args.arms)
    if arms is not None:
        kwargs["arms"] = arms
    if args.prompt_condition is not None:
        kwargs["prompt_condition"] = args.prompt_condition
    if args.skip_unused_ranker:
        kwargs["skip_unused_ranker"] = True
    if args.log_rationale:
        kwargs["log_rationale"] = True
    if args.record_prompt_hashes:
        kwargs["record_prompt_hashes"] = True
    if args.record_cell_seed:
        kwargs["record_cell_seed"] = True
    if args.run10_spend_record is not None:
        kwargs["run10_spend_record"] = args.run10_spend_record
        kwargs["run10_cell"] = args.run10_cell
        kwargs["run10_init_spend_record"] = bool(args.run10_init_spend_record)
        # Live run 10 always reads pilot/run10/ceiling.json; dry-run may pass a
        # temp ceiling for tests.
        if args.run10_ceiling is not None and not live:
            kwargs["run10_ceiling_path"] = args.run10_ceiling
    elif args.run10_cell is not None:
        # Run 11 only: carry the cell so the pipeline can refuse a cell without a record.
        # Run 10 keeps its a0a392b1 behaviour (cell ignored without a spend record).
        if run11_selected(prompt_condition=args.prompt_condition, run10_cell=args.run10_cell):
            kwargs["run10_cell"] = args.run10_cell
    return kwargs


def _cmd_run(args: argparse.Namespace) -> int:
    try:
        if run11_selected(prompt_condition=args.prompt_condition, run10_cell=args.run10_cell):
            # Run 11 ($8 hard cap, pilot/run11/ceiling.json). Refuse a missing spend record
            # or a ceiling path other than the canonical run 11 file.
            check_run11_selection(
                prompt_condition=args.prompt_condition,
                run10_cell=args.run10_cell,
                arms=parse_arm_list(args.arms),
            )
            enforce_run11_live(
                spend_record=args.run10_spend_record,
                ceiling_path=args.run10_ceiling,
            )
        elif _run10_selected_from_args(args):
            enforce_run10_live(
                spend_record=args.run10_spend_record,
                ceiling_path=args.run10_ceiling,
            )
        budget = None
        if args.budget_file is not None and args.budget_sha256 is not None:
            budget = load_budget(args.budget_file, args.budget_sha256)
        # Fail closed: the triple switch first, so a refusal names every missing switch.
        auth = assert_live(bool(args.live), os.environ, budget)
        missing = [
            name
            for name, val in (
                ("--table", args.table),
                ("--manifest", args.manifest),
                ("--sealed-dir", args.sealed_dir),
                ("--retention-bin", args.retention_bin),
                ("--guard-bin", args.guard_bin),
            )
            if not val
        ]
        missing += [k for k in ("DEEPSEEK_API_KEY", "GEMINI_API_KEY") if not os.environ.get(k)]
        if missing:
            raise LiveCallRefused("live run refused; missing: " + ", ".join(missing))
        for label, binary in (("--retention-bin", args.retention_bin), ("--guard-bin", args.guard_bin)):
            if not Path(binary).is_file() or not os.access(binary, os.X_OK):
                raise LiveCallRefused(f"live run refused: {label} {binary} is not an executable file")
        manifest = verify_manifest(args.manifest, REPO_ROOT, template_table_path=args.table)
        if manifest.get("budget_sha256") != budget.file_sha256:
            raise ManifestError("manifest budget_sha256 is missing or does not match the loaded budget file")
        table = load_table(args.table)
        out_dir, sealed_dir = Path(args.out), Path(args.sealed_dir)
        if _is_within(sealed_dir, out_dir) or _is_within(out_dir, sealed_dir):
            raise ValueError("live run refused: --sealed-dir and --out must not contain each other")
        out_dir.mkdir(parents=True, exist_ok=True)
        if any(out_dir.iterdir()):
            raise ValueError(f"live run refused: output directory {out_dir} is not empty")
        # Seal next to a byte copy of the verified manifest inside out_dir, never next to the input.
        run_manifest_path = out_dir / "manifest.json"
        shutil.copyfile(args.manifest, run_manifest_path)
        transport = make_https_transport()
        deepseek_key = env_api_key_provider("DEEPSEEK_API_KEY")
        gemini_key = env_api_key_provider("GEMINI_API_KEY")

        def _reviewer_factory():
            return make_client(
                "deepseek",
                mode="live",
                argv_live=True,
                env=os.environ,
                budget=budget,
                transport=transport,
                api_key_provider=deepseek_key,
            )

        ranker_client = make_client(
            "gemini-decision",
            mode="live",
            argv_live=True,
            env=os.environ,
            budget=budget,
            transport=transport,
            api_key_provider=gemini_key,
        )
        # Live runs use the real built Lean binaries; there is no oracle fallback.
        runner = SubprocessRunner(args.retention_bin, args.guard_bin)
        guard = SpendGuard(budget, ledger_path=out_dir / "spend.jsonl")
        summary = run_pipeline(
            table,
            out_dir,
            sealed_dir,
            reviewer_client_factory=_reviewer_factory,
            ranker_client=ranker_client,
            guard=guard,
            runner=runner,
            replicates=args.replicates,
            manifest_path=run_manifest_path,
            manifest=manifest,
            live=True,
            run_id=auth.run_id,
            **_run10_pipeline_kwargs(args, live=True),
        )
        _write_summary(out_dir, summary)
    except (LiveCallRefused, ProviderError, OSError, ValueError, SpecError, ManifestError, BudgetExceeded) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    _print_json(summary)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pilot.cli", description="MPE pilot runner CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_g4 = sub.add_parser("g4", help="Run Gate G4 checks on a template table")
    p_g4.add_argument("--table", required=True)
    p_g4.set_defaults(func=_cmd_g4)

    p_gen = sub.add_parser("generate", help="Generate bundles and sealed truth")
    p_gen.add_argument("--table", required=True)
    p_gen.add_argument("--out", required=True)
    p_gen.add_argument("--sealed-dir", required=True)
    p_gen.set_defaults(func=_cmd_generate)

    p_mb = sub.add_parser("manifest-build", help="Build a pinned run manifest")
    p_mb.add_argument("--table", required=True)
    p_mb.add_argument("--table-sha256", required=True)
    p_mb.add_argument("--out", required=True)
    p_mb.add_argument("--budget-sha256", default=None)
    p_mb.set_defaults(func=_cmd_manifest_build)

    p_mv = sub.add_parser("manifest-verify", help="Verify a pinned run manifest")
    p_mv.add_argument("--manifest", required=True)
    p_mv.add_argument("--table", required=True)
    p_mv.set_defaults(func=_cmd_manifest_verify)

    p_dry = sub.add_parser("dry-run", help="Offline end-to-end pilot run with mocks")
    p_dry.add_argument("--out", default="dry-run-out")
    p_dry.add_argument("--table", default=str(DEFAULT_TEST_TABLE))
    p_dry.add_argument("--sealed-dir", default=None)
    p_dry.add_argument("--replicates", type=int, default=1)
    _add_run10_options(p_dry)
    p_dry.set_defaults(func=_cmd_dry_run)

    p_run = sub.add_parser("run", help="Live pilot run (fails closed without all switches)")
    p_run.add_argument("--live", action="store_true", default=False)
    p_run.add_argument("--budget-file", default=None)
    p_run.add_argument("--budget-sha256", default=None)
    # Optional at parse time so a missing one is a named fail-closed refusal (exit 1), not a usage error.
    p_run.add_argument("--table", default=None)
    p_run.add_argument("--manifest", default=None)
    p_run.add_argument("--out", default="pilot-run-out")
    p_run.add_argument("--sealed-dir", default=None)
    p_run.add_argument("--replicates", type=int, default=1)
    p_run.add_argument("--retention-bin", default=None)
    p_run.add_argument("--guard-bin", default=None)
    _add_run10_options(p_run)
    p_run.set_defaults(func=_cmd_run)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
