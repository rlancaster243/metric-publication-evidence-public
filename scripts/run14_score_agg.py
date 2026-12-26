"""Aggregate a cases.json and decisions.jsonl pair. No per-case output."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pilot.run14.gate import verify_records
from pilot.run14.scoring import JOINT_ALPHA, compare_set_b, drift_table, score


def decisions(path):
    with path.open() as rows:
        records = list(map(json.loads, rows))
    verify_records(records, path.parent / "certificates")
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", type=Path)
    parser.add_argument("decisions", type=Path)
    parser.add_argument("--ledger", type=Path)
    parser.add_argument("--allow-dry-preview", action="store_true")
    parser.add_argument("--joint-sensitivity", action="store_true")
    parser.add_argument("--drift-from-a", type=Path, metavar="SET_A_REPORT")
    parser.add_argument("--compare-14b", type=Path, metavar="SET_B_14B_DECISIONS")
    args = parser.parse_args()
    ledger = json.loads(args.ledger.read_text()) if args.ledger else None
    cases, rows = json.loads(args.cases.read_text()), decisions(args.decisions)
    options = dict(allow_dry_preview=args.allow_dry_preview)
    report = score(cases, rows, ledger, **options)
    if args.joint_sensitivity:
        report["joint_sensitivity"] = score(cases, rows, ledger, alpha=JOINT_ALPHA, **options)
    if args.drift_from_a:
        report["descriptive_drift"] = drift_table(json.loads(args.drift_from_a.read_text()), report)
    if args.compare_14b:
        report["matched_14b_minus_14a"] = compare_set_b(cases, rows, decisions(args.compare_14b), **options)
    print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
