"""Gate G4 template-table checks (brief 4.7, protocol :81, :93, :505, :549-553).

check(table) reports; it never rewrites a template. Under the G4 gap rule,
failing templates go back to their author; if no 29 can pass, stop and ask Russell.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations

from pilot.canonical import sha256_hex
from pilot.generator.spec import PARAM_NAMES, validate_table

MIN_PAIRWISE_DISTANCE = 2
# Near-miss clean templates required, by number of clean templates (protocol :93, :505):
# Design Q has 29 clean and needs at least 15 near-miss; Design P has 2 clean and
# needs at least 1. The protocol specifies no rule for any other clean count, so
# check() refuses such a table instead of guessing a ratio.
NEAR_MISS_RULES = {29: 15, 2: 1}


class G4Error(ValueError):
    """The table is valid but G4 has no near-miss rule for its clean-template count."""


@dataclass(frozen=True)
class G4Report:
    pairwise_ok: bool
    min_distance: int | None
    failing_pairs: list[tuple[str, str, int]]
    near_miss_count: int
    near_miss_ok: bool
    authorship_ok: bool
    table_sha256: str


def distance(a: dict, b: dict) -> int:
    """Hamming distance over the seven template parameters."""
    return sum(1 for name in PARAM_NAMES if a["params"][name] != b["params"][name])


def check(table: dict) -> G4Report:
    validate_table(table)
    clean = [t for t in table["templates"] if t["stratum"] == "clean"]
    failing: list[tuple[str, str, int]] = []
    min_d: int | None = None
    for a, b in combinations(clean, 2):
        d = distance(a, b)
        min_d = d if min_d is None else min(min_d, d)
        if d < MIN_PAIRWISE_DISTANCE:
            failing.append((a["template_id"], b["template_id"], d))
    near = sum(1 for t in clean if t["near_miss"])
    # Exactly 29 clean: at least 15 near-miss (Design Q). Exactly 2 clean: at least 1
    # near-miss (Design P). Any other clean count is unspecified and raises G4Error.
    if len(clean) not in NEAR_MISS_RULES:
        raise G4Error(
            f"G4 near-miss rule unspecified: {len(clean)} clean templates; "
            "the protocol gives a rule only for 29 (Design Q, at least 15) "
            "and 2 (Design P, at least 1)"
        )
    near_ok = near >= NEAR_MISS_RULES[len(clean)]
    authorship_ok = all(
        t["authorship"]["saw_arm_prompts"] is False and t["authorship"]["saw_predictions"] is False
        for t in table["templates"]
    )
    return G4Report(
        pairwise_ok=not failing,
        min_distance=min_d,
        failing_pairs=failing,
        near_miss_count=near,
        near_miss_ok=near_ok,
        authorship_ok=authorship_ok,
        table_sha256=sha256_hex(table),
    )
