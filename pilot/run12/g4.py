"""Run 12 G4 clean-set independence rule for 30 clean templates (PREREG §5 G4)."""

from __future__ import annotations

from collections.abc import Sequence

REQUIRED_CLEAN_COUNT = 30
MIN_NEAR_MISS_COUNT = 15


def check_clean_set_r12(templates: Sequence[dict]) -> dict:
    """Validate Run 12 clean-set count (30) and near-miss minimum (>= 15)."""
    clean = [t for t in templates if t.get("stratum") == "clean"]
    if len(clean) != REQUIRED_CLEAN_COUNT:
        raise ValueError(
            f"Run 12 G4 requires exactly {REQUIRED_CLEAN_COUNT} clean templates, got {len(clean)}"
        )
    near_miss = sum(1 for t in clean if bool(t.get("near_miss")))
    if near_miss < MIN_NEAR_MISS_COUNT:
        raise ValueError(
            f"Run 12 G4 requires at least {MIN_NEAR_MISS_COUNT} near-miss clean templates, got {near_miss}"
        )
    return {
        "clean_count": len(clean),
        "near_miss_count": near_miss,
        "standard_count": len(clean) - near_miss,
        "passed": True,
    }
