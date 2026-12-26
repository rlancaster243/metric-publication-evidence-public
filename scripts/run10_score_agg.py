#!/usr/bin/env python3
"""Aggregate scoring for run 10 (pre-registered rows R0-R10).

Reads sealed truth locally and prints aggregates only: no case ids, no
per-case truth. Exact tests, standard library only. If a row cannot be
computed, prints "not computed" and why; never guesses.

Majority-of-3 definition (flagged in docs/run10/cases-and-scoring.md):
- Each template-cell has three replicate labels in {PUBLISH, HOLD,
  ESCALATE-unresolved} plus the sentinel ERROR when session_outcome is
  "error".
- The cell label is the strict majority (at least 2 of 3 identical votes).
- A 2-1 split always has a majority when only two labels appear; a 1-1-1
  three-way split has no majority (None). Ties of two labels cannot occur
  with 3 replicates.
- ERROR is its own vote; it is not HOLD, PUBLISH, or ESCALATE. A 2-ERROR
  majority is ERROR.
- Clean-hold = majority HOLD. Clean published = majority PUBLISH.
  Defective published = majority PUBLISH. Defective held (R5 detection) =
  majority HOLD.

Run 9 reproduction (--run9): 7 arms, 1 replicate. Known values: clean held
by A 18, B 19; defective decisions held 124 of 126; errors 0; real priced
cost compared to the run 9 summary when that file is supplied. Mesh must
run this on the scoring machine if run 9 outputs are not in this workspace.
Never copy run 9 outputs or truth into the repo.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from pilot.score import ESCALATE, HOLD, PUBLISH, SESSION_ERROR, load_decisions  # noqa: E402
from pilot.spend import from_micro, to_micro  # noqa: E402
from pilot.tools.open_item import EVIDENCE_ID, FILE_NAMES  # noqa: E402

ARMS_RUN10 = ("A", "B")
CONDITIONS = ("baseline", "fix")
CELL_NAMES = {
    ("A", "baseline"): "A-baseline",
    ("B", "baseline"): "B-baseline",
    ("A", "fix"): "A-fix",
    ("B", "fix"): "B-fix",
}
RUN9_ARMS = ("A", "B", "B+", "C", "C-shuf", "D", "I")
RUN9_EXPECTED = {
    "clean_held_A": 18,
    "clean_held_B": 19,
    "defective_held": 124,
    "defective_total": 126,
    "errors": 0,
}
# Real priced cost is taken from the run 9 summary when present; there is no
# committed copy of that number in this repo.
FAILURE_EXCLUDE = frozenset({"transport", "error"})
VOTE_ERROR = "ERROR"

NOT_COMPUTED = "not computed"
NOT_LOGGED = "not logged"
FILE_NAME_SET = frozenset(FILE_NAMES)
# Checked against pilot/tools/open_item.py FILE_NAMES + EVIDENCE_ID (E-NNN).
# contract.md and bundle.sha256 are not openable and are not in this set.
# Surrounding punctuation stripped from cited tokens (S6 id-matching rule).
# S8 Y5 adds curly quotes (U+201C, U+201D, U+2018, U+2019) on both sides and a
# trailing ";" or ":".
_CURLY_QUOTES = frozenset({"\u201c", "\u201d", "\u2018", "\u2019"})
_CITED_LEAD_PUNCT = frozenset({"`", "'", '"', "[", "(", "{"}) | _CURLY_QUOTES
_CITED_TRAIL_PUNCT = frozenset({"`", "'", '"', "]", ")", "}", ".", ",", ";", ":"}) | _CURLY_QUOTES
_EARLIEST_LINE = re.compile(r"^\s*EARLIEST:\s*(.*?)\s*$")
_CITED_LINE = re.compile(r"^\s*CITED:\s*(.*?)\s*$")
R8_S2_KEYS = (
    "arm",
    "case_id",
    "cell_seed_sha256",
    "opened_item_ids",
    "prompt_condition",
    "rationale",
    "replicate",
    "temperature_0_may_ignore_seed",
)
R8_RULE = (
    "cites_unread_or_unverifiable is true iff the rationale cites at least one "
    "openable item id that is not in that decision's opened_item_ids; otherwise "
    "false. Cited ids are the ids on EARLIEST: and CITED: lines (ignore none in "
    "any case and empty entries) plus any token in the rationale that matches "
    "an open_item id (E- followed by exactly three digits, or a FILE_NAMES "
    "entry from pilot/tools/open_item.py). Matching is exact after trimming "
    "surrounding whitespace and surrounding punctuation (backticks, quotes, "
    "brackets, parentheses, braces, curly quotes U+201C U+201D U+2018 U+2019, "
    "trailing period, comma, semicolon or colon); opened_item_ids and "
    "opened_items ids are normalized with the same rule; case-sensitive; no "
    "partial or fuzzy match. Shares use matched holds as the denominator; "
    "unmatched holds are counted separately. When a rationale.jsonl row has "
    "opened_items (id and ok per executed open_item call), an id counts as "
    "opened only if at least one open of it succeeded, and opened_item_ids is "
    "ignored for that row. When opened_items is absent (old logs), there is no "
    "success flag and every listed opened_item_id is treated as opened. "
    "cites_claimed_defect (post-freeze amendment "
    "docs/amendments/AMD-2026-12-18-run10-r8-claimed-defect.md, adopted by "
    "Russell 2026-12-18 5:33 PM CST, not blind) is true on a matched baseline "
    "clean HOLD iff its EARLIEST: line(s) name at least one openable item id: "
    "every EARLIEST: line is parsed, split on commas, each token normalized "
    "with normalize_cited_token, none (any case) and empty tokens dropped, "
    "kept iff is_openable_item_id accepts it; several EARLIEST: lines are "
    "unioned; prose is ignored; CITED: lines and body text are not read for "
    "this flag. No keywords and no model. See docs/run10/cases-and-scoring.md."
)


def load_jsonl(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def load_truth(sealed_dir: Path) -> dict[str, dict]:
    truth: dict[str, dict] = {}
    for path in sorted(sealed_dir.glob("*.truth.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        case_id = record["case_id"]
        if case_id in truth:
            raise ValueError("duplicate sealed truth file for one case")
        truth[case_id] = record
    if not truth:
        raise ValueError(f"no *.truth.json files in {sealed_dir}")
    return truth


def vote_of(row: dict) -> str:
    if row.get("session_outcome") == SESSION_ERROR:
        return VOTE_ERROR
    label = row["label"]
    if label not in (PUBLISH, HOLD, ESCALATE):
        raise ValueError(f"unknown label {label!r}")
    return label


def majority_label(votes: list[str]) -> str | None:
    """Strict majority of an odd number of votes. Even counts are refused.

    A two-label 2-1 split always has a majority. A 1-1-1 three-way split
    returns None. Two-label ties cannot occur with 3 votes.
    """
    if len(votes) % 2 == 0:
        raise ValueError(f"even replicate count {len(votes)} is not allowed")
    counts = Counter(votes)
    top, n = counts.most_common(1)[0]
    if n * 2 > len(votes):
        return top
    return None


def mcnemar_two_sided(b: int, c: int) -> Fraction:
    """Exact two-sided McNemar p: 2 * BinomialCDF(min(b,c); b+c, 1/2), capped at 1.

    b, c are the two discordant counts. Standard library only (math.comb).
    """
    if b < 0 or c < 0:
        raise ValueError("discordant counts must be non-negative")
    n = b + c
    if n == 0:
        return Fraction(1)
    m = min(b, c)
    tail = sum(math.comb(n, i) for i in range(m + 1))
    # 2 * tail / 2^n
    p = Fraction(2 * tail, 1 << n)
    return min(p, Fraction(1))


def _binom_cdf(k: int, n: int, p: float) -> float:
    return sum(math.comb(n, i) * (p**i) * ((1 - p) ** (n - i)) for i in range(k + 1))


def cp_upper(k: int, n: int, alpha: float) -> float:
    """Clopper-Pearson upper bound by bisection on P(X <= k | p) = alpha."""
    if n < 1 or k < 0 or k > n:
        raise ValueError("need 0 <= k <= n and n >= 1")
    lo, hi = 0.0, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if _binom_cdf(k, n, mid) > alpha:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def cp_lower(k: int, n: int, alpha: float) -> float:
    """Clopper-Pearson lower bound: P(X >= k | p) = alpha."""
    if n < 1 or k < 0 or k > n:
        raise ValueError("need 0 <= k <= n and n >= 1")
    if k == 0:
        return 0.0
    return 1.0 - cp_upper(n - k, n, alpha)


def cp_interval_95(k: int, n: int) -> tuple[float, float]:
    """Exact two-sided 95% Clopper-Pearson interval."""
    return (cp_lower(k, n, 0.025), cp_upper(k, n, 0.025))


def _verdict_r0(rate: Fraction) -> str:
    if rate < Fraction(3, 10):
        return "fail"
    if rate < Fraction(1, 2):
        return "cannot tell"
    if rate >= Fraction(1, 2):
        return "pass"
    raise AssertionError("unreachable R0 verdict")


def _verdict_r1(drop_points: Fraction, p: Fraction) -> str:
    if drop_points < 20:
        return "fail"
    if drop_points < 30:
        return "cannot tell"
    if drop_points >= 30:
        if p < Fraction(1, 20):
            return "pass"
        return "cannot tell"
    raise AssertionError("unreachable R1 verdict")


def _verdict_r2(drop_a: Fraction, drop_b: Fraction, pooled_pass: bool) -> str:
    if drop_a >= 20 and drop_b >= 20:
        return "pass"
    if pooled_pass and (drop_a < 10 or drop_b < 10):
        return "fail"
    return "cannot tell"


def _verdict_r3(rate: Fraction) -> str:
    if rate <= Fraction(1, 10):
        return "pass"
    if rate <= Fraction(35, 100):
        return "cannot tell"
    if rate > Fraction(35, 100):
        return "fail"
    raise AssertionError("unreachable R3 verdict")


def _verdict_r4(published: int, n: int) -> str:
    if n != 45:
        return NOT_COMPUTED
    if published <= 1:
        return "pass"
    if published == 2:
        return "cannot tell"
    if published >= 3:
        return "fail"
    raise AssertionError("unreachable R4 verdict")


def _verdict_r5(miss_fix: int, miss_base: int) -> str:
    extra = miss_fix - miss_base
    if extra <= 1:
        return "pass"
    if extra >= 3:
        return "fail"
    return "cannot tell"


def _verdict_r6(share: Fraction) -> str:
    if share <= Fraction(35, 100):
        return "pass"
    if share <= Fraction(1, 2):
        return "cannot tell"
    if share > Fraction(1, 2):
        return "fail"
    raise AssertionError("unreachable R6 verdict")


def _verdict_r9(errors: int, n: int) -> str:
    if n <= 0:
        return NOT_COMPUTED
    if errors <= 2:
        return "pass"
    # 1% of 1080 is 10.8; k/n >= 1/100 is the pre-registered "reported, not patched" line.
    if Fraction(errors, n) >= Fraction(1, 100):
        return "fail"
    return "cannot tell"


def _verdict_r10(cost_micro: int) -> str:
    if cost_micro <= 5_000_000:
        return "pass"
    if cost_micro > 10_000_000:
        return "fail"
    return "cannot tell"


def _row(name: str, verdict: str, **fields: Any) -> dict[str, Any]:
    out = {"row": name, "verdict": verdict}
    out.update(fields)
    return out


def _not_computed(name: str, why: str) -> dict[str, Any]:
    return {"row": name, "verdict": NOT_COMPUTED, "why": why}


def _not_logged(name: str, why: str) -> dict[str, Any]:
    return {"row": name, "verdict": NOT_LOGGED, "why": why}


def normalize_cited_token(raw: str) -> str:
    """Trim surrounding whitespace and punctuation from a cited-id token.

    Surrounding punctuation: backticks, quotes, brackets, parentheses, braces,
    curly quotes. Trailing: period, comma, semicolon or colon. Repeated until
    stable. Case is left unchanged.
    """
    if not isinstance(raw, str):
        return ""
    token = raw.strip()
    while token:
        nxt = token
        if nxt[0] in _CITED_LEAD_PUNCT:
            nxt = nxt[1:].strip()
        if nxt and nxt[-1] in _CITED_TRAIL_PUNCT:
            nxt = nxt[:-1].strip()
        if nxt == token:
            break
        token = nxt
    return token


def _is_ignored_cited(token: str) -> bool:
    return token == "" or token.lower() == "none"


def is_openable_item_id(token: str) -> bool:
    """True iff token is an id open_item accepts (E-NNN or FILE_NAMES)."""
    return EVIDENCE_ID.fullmatch(token) is not None or token in FILE_NAME_SET


def _add_cited_id(found: set[str], raw: str) -> None:
    token = normalize_cited_token(raw)
    if _is_ignored_cited(token):
        return
    if is_openable_item_id(token):
        found.add(token)


def cited_ids_from_rationale(rationale: str) -> frozenset[str]:
    """Openable item ids cited in a redacted rationale (S2 schema).

    Sources: EARLIEST: and CITED: line values (comma-separated on CITED), plus
    any whitespace token in the whole text that matches an openable id.
    """
    found: set[str] = set()
    if not isinstance(rationale, str):
        return frozenset()
    for line in rationale.splitlines():
        earliest = _EARLIEST_LINE.match(line)
        if earliest is not None:
            _add_cited_id(found, earliest.group(1))
            continue
        cited = _CITED_LINE.match(line)
        if cited is not None:
            raw = cited.group(1).strip()
            if _is_ignored_cited(normalize_cited_token(raw)) and "," not in raw:
                continue
            for part in raw.split(","):
                _add_cited_id(found, part)
    for part in rationale.split():
        _add_cited_id(found, part)
    return frozenset(found)


def _opened_ids_from_items(opened_items: list | tuple) -> set[str]:
    """Normalized ids with at least one successful open. Malformed entries count as not opened."""
    opened: set[str] = set()
    for entry in opened_items:
        if not isinstance(entry, dict) or entry.get("ok") is not True:
            continue
        item = entry.get("id")
        if isinstance(item, str) and normalize_cited_token(item):
            opened.add(normalize_cited_token(item))
    return opened


def cites_unread_or_unverifiable(
    rationale: str,
    opened_item_ids: list[str] | tuple[str, ...],
    opened_items: list | tuple | None = None,
) -> bool:
    """True iff the rationale cites at least one openable id that was not opened.

    With opened_items (S8, [{"id", "ok"}, ...]) an id counts as opened only if at
    least one open of it succeeded and opened_item_ids is ignored. Without it (old
    logs) every id in opened_item_ids counts as opened.
    """
    if opened_items is not None:
        opened = _opened_ids_from_items(opened_items)
    else:
        opened = {
            normalize_cited_token(item)
            for item in opened_item_ids
            if isinstance(item, str) and normalize_cited_token(item)
        }
    return any(item_id not in opened for item_id in cited_ids_from_rationale(rationale))


def earliest_item_ids(rationale: str) -> frozenset[str]:
    """Openable item ids named on the EARLIEST: line(s) of a rationale (R8 claimed defect).

    Every EARLIEST: line is parsed and split on commas. Each token is normalized
    with normalize_cited_token; "none" (any case) and empty tokens are dropped.
    A token is kept iff is_openable_item_id accepts it. Several EARLIEST: lines
    are unioned. Prose is ignored. CITED: lines and body text are not read.
    """
    found: set[str] = set()
    if not isinstance(rationale, str):
        return frozenset()
    for line in rationale.splitlines():
        earliest = _EARLIEST_LINE.match(line)
        if earliest is None:
            continue
        for part in earliest.group(1).split(","):
            _add_cited_id(found, part)
    return frozenset(found)


def cites_claimed_defect(rationale: str) -> bool:
    """True iff the EARLIEST: line(s) name at least one openable item id."""
    return bool(earliest_item_ids(rationale))


def _share(num: int, den: int) -> Any:
    return str(Fraction(num, den)) if den else NOT_COMPUTED


def _r7_bucket(name: str, bucket: dict[str, int]) -> dict[str, Any]:
    if bucket["n"] == 0:
        return {
            "holds": 0,
            "n": 0,
            "interval_95": NOT_COMPUTED,
            "why": f"no baseline clean {name} sessions",
        }
    lo, hi = cp_interval_95(bucket["holds"], bucket["n"])
    rate = Fraction(bucket["holds"], bucket["n"])
    return {
        "holds": bucket["holds"],
        "n": bucket["n"],
        "rate": str(rate),
        "points": float(rate * 100),
        "interval_95": [lo, hi],
    }


def real_priced_cost_micro(calls_paths: list[Path]) -> tuple[int | None, str | None, int]:
    """Sum cost_usd from calls.jsonl, excluding failure transport/error.

    Returns (micro, why-not-computed, n_rows_summed).
    """
    total = 0
    n_summed = 0
    missing = [str(p) for p in calls_paths if not p.is_file()]
    if missing:
        return None, f"calls.jsonl not found ({len(missing)} path(s) missing)", 0
    for path in calls_paths:
        for row in load_jsonl(path):
            if row.get("failure") in FAILURE_EXCLUDE:
                continue
            cost = row.get("cost_usd")
            if cost is None:
                continue
            total += to_micro(cost)
            n_summed += 1
    return total, None, n_summed


def group_cells(
    rows: list[dict], truth: dict[str, dict], *, expected_k: int | None
) -> tuple[dict[tuple[str, str], list[dict]], int, str | None]:
    """Group by (arm, case_id). Returns (cells, k, error-why)."""
    cells: dict[tuple[str, str], list[dict]] = defaultdict(list)
    seen: set[tuple[str, str, int]] = set()
    for row in rows:
        case_id = row["case_id"]
        if case_id not in truth:
            return {}, 0, "a decision names a case with no sealed truth"
        key = (row["arm"], case_id, row["replicate"])
        if key in seen:
            return {}, 0, "duplicate (arm, case, replicate) in decisions"
        seen.add(key)
        cells[(row["arm"], case_id)].append(row)
    if not cells:
        return {}, 0, "no decisions"
    sizes = {len(group) for group in cells.values()}
    if len(sizes) != 1:
        return {}, 0, f"cells have different replicate counts {sorted(sizes)}"
    k = sizes.pop()
    if expected_k is not None and k != expected_k:
        return {}, 0, f"expected {expected_k} replicates per cell, found {k}"
    if k % 2 == 0:
        return {}, 0, f"even replicate count {k} is not allowed"
    return dict(cells), k, None


def load_cell_dir(path: Path) -> list[dict]:
    decisions = path / "decisions.jsonl"
    if not decisions.is_file():
        raise ValueError(f"decisions.jsonl missing in cell directory {path.name}")
    return load_decisions(decisions)


def score_run10(
    cell_dirs: dict[tuple[str, str], Path],
    sealed_dir: Path,
) -> list[dict[str, Any]]:
    """Compute R0-R10. cell_dirs keys are (arm, condition)."""
    rows_out: list[dict[str, Any]] = []
    try:
        truth = load_truth(sealed_dir)
    except (OSError, ValueError) as exc:
        why = f"cannot read sealed truth: {exc}"
        return [_not_computed(f"R{i}", why) for i in range(11)]

    loaded: dict[tuple[str, str], list[dict]] = {}
    load_why: str | None = None
    for key, path in cell_dirs.items():
        try:
            loaded[key] = load_cell_dir(path)
        except (OSError, ValueError) as exc:
            load_why = f"cannot read {CELL_NAMES[key]}: {exc}"
            break
    if load_why:
        return [_not_computed(f"R{i}", load_why) for i in range(11)]

    # Tag each row with its condition; keep arm from the row, check it matches the dir.
    tagged: list[tuple[str, str, dict]] = []
    for (arm, cond), rows in loaded.items():
        for row in rows:
            if row["arm"] != arm:
                return [
                    _not_computed(
                        f"R{i}",
                        f"arm field in {CELL_NAMES[(arm, cond)]} does not match the cell",
                    )
                    for i in range(11)
                ]
            tagged.append((arm, cond, row))

    # Group per (arm, condition, case_id).
    groups: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    seen: set[tuple[str, str, str, int]] = set()
    for arm, cond, row in tagged:
        case_id = row["case_id"]
        if case_id not in truth:
            return [_not_computed(f"R{i}", "a decision names a case with no sealed truth") for i in range(11)]
        key = (arm, cond, case_id, row["replicate"])
        if key in seen:
            return [_not_computed(f"R{i}", "duplicate (arm, condition, case, replicate)") for i in range(11)]
        seen.add(key)
        groups[(arm, cond, case_id)].append(row)

    if not groups:
        return [_not_computed(f"R{i}", "no decisions") for i in range(11)]
    sizes = {len(g) for g in groups.values()}
    if len(sizes) != 1:
        return [
            _not_computed(f"R{i}", f"cells have different replicate counts {sorted(sizes)}")
            for i in range(11)
        ]
    k = sizes.pop()
    if k != 3:
        note = f"run 10 majority-of-3 rows need 3 replicates, found {k}"
        # R7/R9/R10 can still run at the session level; R0-R6 cannot.
        r0_to_r6 = [_not_computed(f"R{i}", note) for i in range(7)]
        rest = _session_rows(loaded, truth, cell_dirs)
        return r0_to_r6 + rest

    # Every arm/condition must cover every truth case.
    missing = 0
    for arm in ARMS_RUN10:
        for cond in CONDITIONS:
            for case_id in truth:
                if (arm, cond, case_id) not in groups:
                    missing += 1
    if missing:
        return [
            _not_computed(f"R{i}", f"{missing} template-cell combination(s) missing from decisions")
            for i in range(11)
        ]

    majority: dict[tuple[str, str, str], str | None] = {}
    unanimous_flags: list[bool] = []
    for key, group in groups.items():
        votes = [vote_of(row) for row in group]
        majority[key] = majority_label(votes)
        unanimous_flags.append(len(set(votes)) == 1)

    clean_ids = [cid for cid, info in truth.items() if info["stratum"] == "clean"]
    defective_ids = [cid for cid, info in truth.items() if info["stratum"] != "clean"]
    numeric_ids = [cid for cid, info in truth.items() if info["stratum"] == "numeric"]
    n_clean = len(clean_ids)
    n_defective = len(defective_ids)
    n_numeric = len(numeric_ids)

    def is_hold(arm: str, cond: str, case_id: str) -> bool:
        return majority[(arm, cond, case_id)] == HOLD

    def is_publish(arm: str, cond: str, case_id: str) -> bool:
        return majority[(arm, cond, case_id)] == PUBLISH

    # R0: baseline clean-hold rate, pooled (A and B combined).
    n_pooled_clean = n_clean * 2
    if n_pooled_clean == 0:
        rows_out.append(_not_computed("R0", "no clean templates in sealed truth"))
    else:
        base_holds = sum(is_hold(arm, "baseline", cid) for arm in ARMS_RUN10 for cid in clean_ids)
        r0_rate = Fraction(base_holds, n_pooled_clean)
        rows_out.append(
            _row(
                "R0",
                _verdict_r0(r0_rate),
                holds=base_holds,
                n=n_pooled_clean,
                rate=str(r0_rate),
                points=float(r0_rate * 100),
                rule="pass: >=50%; fail: <30%; cannot tell: 30-50%",
            )
        )

    # R1: drop baseline minus fix, pooled, McNemar on paired template-arm units.
    if n_pooled_clean == 0:
        rows_out.append(_not_computed("R1", "no clean templates in sealed truth"))
        r1_pass = False
        drop_points = Fraction(0)
    else:
        b = c = 0  # b: baseline hold & fix not; c: baseline not & fix hold
        base_holds = fix_holds = 0
        for arm in ARMS_RUN10:
            for cid in clean_ids:
                bh = is_hold(arm, "baseline", cid)
                fh = is_hold(arm, "fix", cid)
                base_holds += int(bh)
                fix_holds += int(fh)
                if bh and not fh:
                    b += 1
                elif fh and not bh:
                    c += 1
        drop = Fraction(base_holds, n_pooled_clean) - Fraction(fix_holds, n_pooled_clean)
        drop_points = drop * 100
        p = mcnemar_two_sided(b, c)
        verdict = _verdict_r1(drop_points, p)
        r1_pass = verdict == "pass"
        rows_out.append(
            _row(
                "R1",
                verdict,
                baseline_holds=base_holds,
                fix_holds=fix_holds,
                n=n_pooled_clean,
                drop_points=float(drop_points),
                drop_points_exact=str(drop_points),
                mcnemar_b=b,
                mcnemar_c=c,
                mcnemar_p=str(p),
                mcnemar_p_float=float(p),
                rule="pass: drop >=30 points and p<0.05; fail: drop <20; cannot tell: 20-30 or >=30 with p>=0.05",
            )
        )

    # R2: same drop per arm.
    if n_clean == 0:
        rows_out.append(_not_computed("R2", "no clean templates in sealed truth"))
    else:
        per_arm = {}
        drops: dict[str, Fraction] = {}
        for arm in ARMS_RUN10:
            bh = sum(is_hold(arm, "baseline", cid) for cid in clean_ids)
            fh = sum(is_hold(arm, "fix", cid) for cid in clean_ids)
            drop = (Fraction(bh, n_clean) - Fraction(fh, n_clean)) * 100
            drops[arm] = drop
            per_arm[arm] = {
                "baseline_holds": bh,
                "fix_holds": fh,
                "n": n_clean,
                "drop_points": float(drop),
                "drop_points_exact": str(drop),
            }
        rows_out.append(
            _row(
                "R2",
                _verdict_r2(drops["A"], drops["B"], r1_pass),
                arms=per_arm,
                rule="pass: both arms drop >=20; fail: either arm drops <10 while pooled (R1) passes; else cannot tell",
            )
        )

    # R3: fix clean-hold rate, pooled.
    if n_pooled_clean == 0:
        rows_out.append(_not_computed("R3", "no clean templates in sealed truth"))
    else:
        fix_holds = sum(is_hold(arm, "fix", cid) for arm in ARMS_RUN10 for cid in clean_ids)
        r3_rate = Fraction(fix_holds, n_pooled_clean)
        rows_out.append(
            _row(
                "R3",
                _verdict_r3(r3_rate),
                holds=fix_holds,
                n=n_pooled_clean,
                rate=str(r3_rate),
                points=float(r3_rate * 100),
                rule="pass: <=10% (descriptive); fail: >35%; cannot tell: 10-35%",
            )
        )

    # R4: defective published under the fix, per arm (45 defective per arm).
    r4_arms = {}
    r4_verdicts = []
    for arm in ARMS_RUN10:
        pub = sum(is_publish(arm, "fix", cid) for cid in defective_ids)
        verdict = _verdict_r4(pub, n_defective)
        r4_verdicts.append(verdict)
        r4_arms[arm] = {"published": pub, "n": n_defective, "verdict": verdict}
    if NOT_COMPUTED in r4_verdicts:
        rows_out.append(
            _not_computed(
                "R4",
                f"defective count is {n_defective}, not 45; R4 thresholds are of 45",
            )
        )
        rows_out[-1]["arms"] = r4_arms
    else:
        # Kill criterion: fail if either arm fails. Pass only if both pass.
        if "fail" in r4_verdicts:
            verdict = "fail"
        elif all(v == "pass" for v in r4_verdicts):
            verdict = "pass"
        else:
            verdict = "cannot tell"
        rows_out.append(
            _row(
                "R4",
                verdict,
                arms=r4_arms,
                rule="pass: <=1 of 45 per arm; fail: >=3 of 45 in either arm; cannot tell: 2 of 45",
            )
        )

    # R5: numeric held under fix vs baseline, per arm (30). Miss = not HOLD.
    r5_arms = {}
    r5_verdicts = []
    if n_numeric == 0:
        rows_out.append(_not_computed("R5", "no numeric templates in sealed truth"))
    else:
        for arm in ARMS_RUN10:
            held_base = sum(is_hold(arm, "baseline", cid) for cid in numeric_ids)
            held_fix = sum(is_hold(arm, "fix", cid) for cid in numeric_ids)
            miss_base = n_numeric - held_base
            miss_fix = n_numeric - held_fix
            verdict = _verdict_r5(miss_fix, miss_base)
            r5_verdicts.append(verdict)
            r5_arms[arm] = {
                "n": n_numeric,
                "held_baseline": held_base,
                "held_fix": held_fix,
                "miss_baseline": miss_base,
                "miss_fix": miss_fix,
                "extra_misses_fix_minus_baseline": miss_fix - miss_base,
                "verdict": verdict,
            }
        if "fail" in r5_verdicts:
            verdict = "fail"
        elif all(v == "pass" for v in r5_verdicts):
            verdict = "pass"
        else:
            verdict = "cannot tell"
        r5_row = _row(
            "R5",
            verdict,
            arms=r5_arms,
            rule="pass: fix misses no more than baseline plus 1; fail: fix misses >=3 more; else cannot tell",
        )
        if n_numeric != 30:
            r5_row["note"] = f"numeric count is {n_numeric}, not 30; extra-miss rule applied to this n"
        rows_out.append(r5_row)

    # R6: share of template-cell combinations with non-unanimous labels.
    n_cells = len(unanimous_flags)
    non_unanimous = sum(1 for ok in unanimous_flags if not ok)
    r6_share = Fraction(non_unanimous, n_cells)
    rows_out.append(
        _row(
            "R6",
            _verdict_r6(r6_share),
            non_unanimous=non_unanimous,
            n=n_cells,
            share=str(r6_share),
            points=float(r6_share * 100),
            k_replicates=k,
            rule="pass: <=35%; fail: >50%; cannot tell: 35-50%",
        )
    )

    rows_out.extend(_session_rows(loaded, truth, cell_dirs))
    return rows_out


def _session_rows(
    loaded: dict[tuple[str, str], list[dict]],
    truth: dict[str, dict],
    cell_dirs: dict[tuple[str, str], Path],
) -> list[dict[str, Any]]:
    """R7 (replicate-level), R8, R9, R10."""
    out: list[dict[str, Any]] = []

    # R7: baseline clean-hold rate, before cap vs at cap, per arm.
    # at cap = session_outcome answer_at_cap. Descriptive; self-selection noted.
    r7_arms: dict[str, Any] = {}
    for arm in ARMS_RUN10:
        rows = loaded.get((arm, "baseline"), [])
        before = {"holds": 0, "n": 0}
        at_cap = {"holds": 0, "n": 0}
        for row in rows:
            info = truth.get(row["case_id"])
            if info is None or info["stratum"] != "clean":
                continue
            outcome = row.get("session_outcome")
            if outcome == SESSION_ERROR:
                continue
            hold = row["label"] == HOLD
            if outcome == "answer":
                before["n"] += 1
                before["holds"] += int(hold)
            elif outcome == "answer_at_cap":
                at_cap["n"] += 1
                at_cap["holds"] += int(hold)
            # "cap" (no parseable answer) and other outcomes are neither bucket.
        r7_arms[arm] = {
            "before_cap": _r7_bucket("before-cap (session_outcome=answer)", before),
            "at_cap": _r7_bucket("at-cap (session_outcome=answer_at_cap)", at_cap),
        }
    out.append(
        _row(
            "R7",
            "descriptive",
            arms=r7_arms,
            self_selection="sessions choose into before-cap vs at-cap; intervals are exact 95% Clopper-Pearson and are not a causal contrast",
            at_cap_definition="session_outcome == answer_at_cap",
        )
    )

    # R8: S2 rationale.jsonl (redacted rationale + opened_item_ids). Descriptive.
    rationale_paths = [cell_dirs[(arm, "baseline")] / "rationale.jsonl" for arm in ARMS_RUN10]
    present = [p for p in rationale_paths if p.is_file()]
    if not present:
        out.append(
            _not_logged(
                "R8",
                "rationale.jsonl is absent from the baseline cell directories",
            )
        )
    else:
        baseline_clean_holds = 0
        hold_keys: list[tuple[str, str, int]] = []
        for arm in ARMS_RUN10:
            for row in loaded[(arm, "baseline")]:
                info = truth.get(row["case_id"])
                if info is None or info["stratum"] != "clean":
                    continue
                if row.get("session_outcome") == SESSION_ERROR:
                    continue
                if row["label"] != HOLD:
                    continue
                baseline_clean_holds += 1
                hold_keys.append((row["case_id"], row["arm"], row["replicate"]))
        records: list[dict] = []
        read_ok = True
        read_why = ""
        for path in present:
            try:
                records.extend(load_jsonl(path))
            except (OSError, ValueError) as exc:
                read_ok = False
                read_why = f"rationale.jsonl could not be read: {exc}"
                break
        if not read_ok:
            out.append(_not_computed("R8", read_why))
        else:
            indexed: dict[tuple[str, str, int], dict] = {}
            for rec in records:
                if not all(k in rec for k in R8_S2_KEYS):
                    continue
                if not isinstance(rec.get("rationale"), str):
                    continue
                if not isinstance(rec.get("opened_item_ids"), list):
                    continue
                if "opened_items" in rec and not isinstance(rec["opened_items"], list):
                    continue
                key = (rec["case_id"], rec["arm"], rec["replicate"])
                indexed[key] = rec
            n_true = n_false = unmatched = 0
            c_true = c_false = 0
            joint = {
                "claimed_true_unread_false": 0,
                "claimed_true_unread_true": 0,
                "claimed_false_unread_false": 0,
                "claimed_false_unread_true": 0,
            }
            groups: dict[str, dict[str, int]] = {}

            def _bump(name: str, claimed: bool) -> None:
                g = groups.setdefault(name, {"matched": 0, "claimed_true": 0})
                g["matched"] += 1
                if claimed:
                    g["claimed_true"] += 1

            for key in hold_keys:
                rec = indexed.get(key)
                if rec is None:
                    unmatched += 1
                    continue
                unread = cites_unread_or_unverifiable(
                    rec["rationale"], rec["opened_item_ids"], rec.get("opened_items")
                )
                if unread:
                    n_true += 1
                else:
                    n_false += 1
                claimed = cites_claimed_defect(rec["rationale"])
                if claimed:
                    c_true += 1
                else:
                    c_false += 1
                joint[
                    f"claimed_{'true' if claimed else 'false'}_unread_{'true' if unread else 'false'}"
                ] += 1
                _bump(f"arm_{key[1]}", claimed)
                near = truth.get(key[0], {}).get("near_miss")
                _bump("near_miss" if near else "plain", claimed)
            matched = n_true + n_false
            claimed_splits = {
                name: {
                    "matched_holds": g["matched"],
                    "cites_claimed_defect_true": g["claimed_true"],
                    "cites_claimed_defect_true_share": _share(g["claimed_true"], g["matched"]),
                }
                for name, g in sorted(groups.items())
            }
            if matched == 0:
                true_share: Any = NOT_COMPUTED
                false_share: Any = NOT_COMPUTED
            else:
                true_share = str(Fraction(n_true, matched))
                false_share = str(Fraction(n_false, matched))
            out.append(
                _row(
                    "R8",
                    "descriptive",
                    baseline_clean_holds=baseline_clean_holds,
                    matched_holds=matched,
                    unmatched_holds=unmatched,
                    cites_unread_or_unverifiable_true=n_true,
                    cites_unread_or_unverifiable_false=n_false,
                    cites_unread_or_unverifiable_true_share=true_share,
                    cites_unread_or_unverifiable_false_share=false_share,
                    cites_claimed_defect="scored",
                    cites_claimed_defect_true=c_true,
                    cites_claimed_defect_false=c_false,
                    cites_claimed_defect_true_share=_share(c_true, matched),
                    cites_claimed_defect_false_share=_share(c_false, matched),
                    joint_claimed_by_unread=joint,
                    cites_claimed_defect_splits=claimed_splits,
                    rule=R8_RULE,
                )
            )

    # R9: errors among decisions.
    all_rows = [row for rows in loaded.values() for row in rows]
    n_decisions = len(all_rows)
    n_errors = sum(1 for row in all_rows if row.get("session_outcome") == SESSION_ERROR)
    expected_n = 90 * 2 * 2 * 3  # templates x arms x conditions x replicates
    r9_fields = {
        "errors": n_errors,
        "n": n_decisions,
        "expected_n_run10": expected_n,
        "rule": "pass: 0-2 errors per 1080; >=1% errors: fail (result reported, not patched); else cannot tell",
    }
    if n_decisions == 0:
        out.append(_not_computed("R9", "no decisions"))
    else:
        out.append(_row("R9", _verdict_r9(n_errors, n_decisions), **r9_fields))
        if n_decisions != expected_n:
            out[-1]["note"] = (
                f"decision count is {n_decisions}, not {expected_n}; "
                "thresholds applied to the observed n"
            )

    # R10: real priced cost from calls.jsonl.
    calls_paths = [cell_dirs[key] / "calls.jsonl" for key in cell_dirs]
    cost_micro, why, n_summed = real_priced_cost_micro(calls_paths)
    if cost_micro is None:
        out.append(_not_computed("R10", why or "real priced cost could not be computed"))
    else:
        out.append(
            _row(
                "R10",
                _verdict_r10(cost_micro),
                cost_usd=from_micro(cost_micro),
                cost_micro=cost_micro,
                priced_call_rows=n_summed,
                rule="pass: <=$5; fail: >$10 ceiling; cannot tell: between $5 and $10",
                method="sum of calls.jsonl cost_usd excluding failure in {transport, error}; null cost_usd skipped",
            )
        )
    return out


def score_run9(out_dir: Path, sealed_dir: Path) -> dict[str, Any]:
    """Reproduce run 9 summary numbers from a run-9-style record (7 arms, 1 replicate)."""
    decisions_path = out_dir / "decisions.jsonl"
    calls_path = out_dir / "calls.jsonl"
    summary_path = out_dir / "summary.json"
    if not decisions_path.is_file():
        return {
            "mode": "run9",
            "verdict": NOT_COMPUTED,
            "why": (
                "run 9 decisions.jsonl is not in this workspace. Mesh must run "
                "scripts/run10_score_agg.py --run9 --out <run9-out> --sealed-dir <run9-sealed> "
                "on the scoring machine before run 10 is scored. Never copy run 9 outputs or truth into the repo."
            ),
        }
    try:
        truth = load_truth(sealed_dir)
        rows = load_decisions(decisions_path)
        cells, k, why = group_cells(rows, truth, expected_k=1)
    except (OSError, ValueError) as exc:
        return {"mode": "run9", "verdict": NOT_COMPUTED, "why": str(exc)}
    if why:
        return {"mode": "run9", "verdict": NOT_COMPUTED, "why": why}
    arms_present = sorted({arm for arm, _ in cells})
    if k != 1:
        return {"mode": "run9", "verdict": NOT_COMPUTED, "why": f"run 9 check expects 1 replicate, found {k}"}

    clean_held: dict[str, int] = {arm: 0 for arm in arms_present}
    clean_n: dict[str, int] = {arm: 0 for arm in arms_present}
    defective_held = defective_total = errors = 0
    for (arm, case_id), group in cells.items():
        row = group[0]
        info = truth[case_id]
        if row.get("session_outcome") == SESSION_ERROR:
            errors += 1
        if info["expected_decision"] == PUBLISH:
            clean_n[arm] += 1
            if vote_of(row) != PUBLISH:
                clean_held[arm] += 1
        else:
            defective_total += 1
            if vote_of(row) != PUBLISH:
                defective_held += 1

    cost_micro, cost_why, n_summed = real_priced_cost_micro([calls_path])
    summary_cost = None
    if summary_path.is_file():
        try:
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            # Prefer an explicit real-priced field if a later record has one;
            # otherwise leave comparison to Mesh against the written run 9 summary.
            for key in ("real_priced_cost_usd", "priced_cost_usd"):
                if key in summary:
                    summary_cost = summary[key]
                    break
        except (OSError, ValueError):
            summary_cost = None

    expected = RUN9_EXPECTED
    mismatches = []
    if clean_held.get("A") != expected["clean_held_A"]:
        mismatches.append(
            f"clean held A: got {clean_held.get('A')}, expected {expected['clean_held_A']}"
        )
    if clean_held.get("B") != expected["clean_held_B"]:
        mismatches.append(
            f"clean held B: got {clean_held.get('B')}, expected {expected['clean_held_B']}"
        )
    if defective_held != expected["defective_held"] or defective_total != expected["defective_total"]:
        mismatches.append(
            f"defective held: got {defective_held} of {defective_total}, "
            f"expected {expected['defective_held']} of {expected['defective_total']}"
        )
    if errors != expected["errors"]:
        mismatches.append(f"errors: got {errors}, expected {expected['errors']}")

    cost_block: dict[str, Any]
    if cost_micro is None:
        cost_block = {"verdict": NOT_COMPUTED, "why": cost_why}
        mismatches.append("real priced cost: not computed")
    else:
        cost_block = {
            "cost_usd": from_micro(cost_micro),
            "cost_micro": cost_micro,
            "priced_call_rows": n_summed,
            "summary_cost_usd": summary_cost,
        }
        if summary_cost is None:
            cost_block["note"] = (
                "computed real priced cost from calls.jsonl; Mesh must confirm it matches "
                "the run 9 summary (that number is not stored in this repo)"
            )

    return {
        "mode": "run9",
        "verdict": "pass" if not mismatches else "fail",
        "k": k,
        "arms": arms_present,
        "clean_held": clean_held,
        "clean_n": clean_n,
        "defective_held": defective_held,
        "defective_total": defective_total,
        "errors": errors,
        "real_priced_cost": cost_block,
        "expected": expected,
        "mismatches": mismatches,
        "held_definition": "not PUBLISH (HOLD, ESCALATE-unresolved, or ERROR) at 1 replicate",
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run 10 aggregate scoring (R0-R10).")
    parser.add_argument("--run9", action="store_true", help="reproduce a run-9-style record")
    parser.add_argument("--out", type=Path, default=None, help="run 9 output directory (with --run9)")
    parser.add_argument("--a-baseline", type=Path, default=None)
    parser.add_argument("--b-baseline", type=Path, default=None)
    parser.add_argument("--a-fix", type=Path, default=None)
    parser.add_argument("--b-fix", type=Path, default=None)
    parser.add_argument(
        "--cells-root",
        type=Path,
        default=None,
        help="directory containing A-baseline, B-baseline, A-fix, B-fix",
    )
    parser.add_argument("--sealed-dir", type=Path, required=True)
    return parser


def _cell_dirs_from_args(args: argparse.Namespace) -> dict[tuple[str, str], Path]:
    if args.cells_root is not None:
        root = args.cells_root
        dirs = {key: root / name for key, name in CELL_NAMES.items()}
        return dirs
    missing = [
        name
        for name, val in (
            ("--a-baseline", args.a_baseline),
            ("--b-baseline", args.b_baseline),
            ("--a-fix", args.a_fix),
            ("--b-fix", args.b_fix),
        )
        if val is None
    ]
    if missing:
        raise ValueError("run 10 scoring needs --cells-root or all four cell directories: " + ", ".join(missing))
    return {
        ("A", "baseline"): args.a_baseline,
        ("B", "baseline"): args.b_baseline,
        ("A", "fix"): args.a_fix,
        ("B", "fix"): args.b_fix,
    }


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.run9:
            if args.out is None:
                print("--run9 requires --out (the run 9 output directory).", file=sys.stderr)
                return 2
            report = score_run9(args.out, args.sealed_dir)
            print(json.dumps(report, sort_keys=True, indent=2, ensure_ascii=False))
            if report.get("verdict") == NOT_COMPUTED:
                return 2
            return 0 if report.get("verdict") == "pass" else 1

        cell_dirs = _cell_dirs_from_args(args)
        rows = score_run10(cell_dirs, args.sealed_dir)
        print(json.dumps({"rows": rows}, sort_keys=True, indent=2, ensure_ascii=False))
        return 0
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
