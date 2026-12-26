#!/usr/bin/env python3
"""MPE Run 13 aggregate scorer CLI (Protocol v2 H1-H7 + Plan v3.3 H8).

Reads decisions.jsonl and sealed truth files (outside the repository), computes
all pre-registered hypothesis verdicts, and prints aggregate-only JSON with zero
template IDs, case IDs, or sealed truth leakage.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from pilot.run13.scoring import score_run13
from pilot.score import load_decisions


def load_sealed_truth_dir(sealed_dir: Path) -> dict[str, dict[str, Any]]:
    truth: dict[str, dict[str, Any]] = {}
    for path in sorted(sealed_dir.glob("*.truth.json")):
        data = json.loads(path.read_bytes().decode("utf-8"))
        cid = str(data.get("case_id") or path.name.removesuffix(".truth.json"))
        truth[cid] = data
    if not truth:
        raise FileNotFoundError(f"no *.truth.json files found under {sealed_dir}")
    return truth


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score Run 13 decisions for H1-H7 and H8")
    parser.add_argument("--decisions", required=True, type=Path, help="Path to decisions.jsonl")
    parser.add_argument("--sealed-dir", required=True, type=Path, help="Path to sealed truth dir")
    parser.add_argument("--design", choices=("Q", "P"), default="Q")
    parser.add_argument("--replicates", type=int, default=None)
    parser.add_argument("--out", type=Path, default=None, help="Optional output JSON path")
    args = parser.parse_args(argv)

    rows = load_decisions(args.decisions)
    truth = load_sealed_truth_dir(args.sealed_dir)
    agg = score_run13(rows, truth, k=args.replicates, design=args.design)
    rendered = json.dumps(agg, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
