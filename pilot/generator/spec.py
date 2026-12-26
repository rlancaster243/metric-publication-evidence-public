"""Template-spec table: format, parameter bands and validation (brief section 4.1).

A table is {"spec_version": "mpe-v32-templates-1", "templates": [...]}. Each
template has exactly TEMPLATE_KEYS; unknown or missing keys are rejected.
Validation errors raise SpecError naming the template id and the key.

PARAM_BANDS is INFERRED (Mesh's proposal pending the v3.0 freeze): the protocol
names the seven parameters but no bands. Change bands here and only here.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

SPEC_VERSION = "mpe-v32-templates-1"

PARAM_BANDS: dict[str, tuple[str, ...]] = {
    "cohort_size": ("xs", "s", "m"),
    "event_density": ("sparse", "medium", "dense"),
    "multi_activation": ("none", "some", "many"),
    "null_density": ("none", "low", "high"),
    "input_offset_mix": ("aligned", "offset", "mixed"),
    "coverage_layout": ("full_margin", "exact", "short_one"),
    "distractor_profile": ("light", "standard", "heavy"),
}
PARAM_NAMES: tuple[str, ...] = tuple(PARAM_BANDS)

# Band meanings used by the builder (inclusive ranges).
COHORT_SIZE_USERS = {"xs": (5, 9), "s": (10, 24), "m": (25, 60)}
EVENTS_PER_USER = {"sparse": (0, 1), "medium": (1, 3), "dense": (3, 8)}
DISTRACTOR_MULTIPLIER = {"light": 2, "standard": 3, "heavy": 4}

STRATA = ("clean", "numeric", "process")
FAMILIES = {"clean": (None,), "numeric": ("N1", "N2", "N3"), "process": ("P1", "P2", "P3")}
FAULT_VARIANTS = {
    "N2": ("count_star", "fanout_join", "two_rows_rule"),
    "N3": ("lt_at_a_plus_w", "ge_at_a", "date_truncation"),
}
NEAR_MISS_FEATURES = (
    "return_at_a_plus_w",
    "tie_at_a_excluded",
    "duplicate_rows",
    "multi_activation",
    "null_returns_counted",
)
HISTORY_SHAPES = ("single", "revised_2", "revised_3", "rollback")
TEMPLATE_KEYS = frozenset(
    {
        "template_id",
        "seed",
        "stratum",
        "family",
        "fault_variant",
        "near_miss",
        "params",
        "history_shape",
        "authorship",
    }
)
AUTHORSHIP_KEYS = frozenset({"author", "saw_arm_prompts", "saw_predictions"})
TEMPLATE_ID_RE = re.compile(r"^T[0-9]{3}$")
SEED_LIMIT = 1 << 64


class SpecError(ValueError):
    def __init__(self, template_id: Any, key: str, message: str) -> None:
        self.template_id = template_id
        self.key = key
        super().__init__(f"{template_id}: {key}: {message}")


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def validate_template(t: Any) -> dict:
    """Return the template unchanged if valid; raise SpecError otherwise."""
    if not isinstance(t, dict):
        raise SpecError(None, "template", "must be an object")
    tid = t.get("template_id")
    keys = set(t)
    unknown = sorted(keys - TEMPLATE_KEYS)
    if unknown:
        raise SpecError(tid, unknown[0], "unknown key")
    absent = sorted(TEMPLATE_KEYS - keys)
    if absent:
        raise SpecError(tid, absent[0], "missing key")

    if not isinstance(tid, str) or not TEMPLATE_ID_RE.match(tid):
        raise SpecError(tid, "template_id", "must match ^T[0-9]{3}$")
    seed = t["seed"]
    if not _is_int(seed) or not 0 <= seed < SEED_LIMIT:
        raise SpecError(tid, "seed", "must be an int with 0 <= seed < 2**64")

    stratum = t["stratum"]
    if not isinstance(stratum, str) or stratum not in STRATA:
        raise SpecError(tid, "stratum", f"must be one of {STRATA}")
    family = t["family"]
    if family is not None and not isinstance(family, str):
        raise SpecError(tid, "family", "must be a string or null")
    if family not in FAMILIES[stratum]:
        raise SpecError(tid, "family", f"must be one of {FAMILIES[stratum]} for stratum {stratum}")

    variant = t["fault_variant"]
    if family in FAULT_VARIANTS:
        if variant not in FAULT_VARIANTS[family]:
            raise SpecError(tid, "fault_variant", f"must be one of {FAULT_VARIANTS[family]}")
    elif variant is not None:
        raise SpecError(tid, "fault_variant", "must be null for this family")

    near_miss = t["near_miss"]
    if not isinstance(near_miss, list) or not all(isinstance(x, str) for x in near_miss):
        raise SpecError(tid, "near_miss", "must be a list of strings")
    if len(set(near_miss)) != len(near_miss):
        raise SpecError(tid, "near_miss", "duplicate entries")
    for feature in near_miss:
        if feature not in NEAR_MISS_FEATURES:
            raise SpecError(tid, "near_miss", f"unknown feature {feature!r}")
    if near_miss and stratum != "clean":
        raise SpecError(tid, "near_miss", "only clean templates may be near-miss")

    params = t["params"]
    if not isinstance(params, dict):
        raise SpecError(tid, "params", "must be an object")
    unknown = sorted(set(params) - set(PARAM_NAMES))
    if unknown:
        raise SpecError(tid, f"params.{unknown[0]}", "unknown parameter")
    for name in PARAM_NAMES:
        if name not in params:
            raise SpecError(tid, f"params.{name}", "missing parameter")
        if params[name] not in PARAM_BANDS[name]:
            raise SpecError(tid, f"params.{name}", f"must be one of {PARAM_BANDS[name]}")

    is_short = params["coverage_layout"] == "short_one"
    if family == "P1" and not is_short:
        raise SpecError(tid, "params.coverage_layout", "P1 requires short_one")
    if family != "P1" and is_short:
        raise SpecError(tid, "params.coverage_layout", "short_one is only legal for P1")
    if "multi_activation" in near_miss and params["multi_activation"] == "none":
        raise SpecError(tid, "near_miss", "multi_activation needs params.multi_activation != none")
    if "null_returns_counted" in near_miss and params["null_density"] == "none":
        raise SpecError(tid, "near_miss", "null_returns_counted needs params.null_density != none")
    if variant == "fanout_join" and params["multi_activation"] == "none":
        raise SpecError(tid, "params.multi_activation", "fanout_join needs multi-activation users")

    shape = t["history_shape"]
    if shape not in HISTORY_SHAPES:
        raise SpecError(tid, "history_shape", f"must be one of {HISTORY_SHAPES}")
    if family == "P2" and shape == "single":
        raise SpecError(tid, "history_shape", "P2 needs at least 2 candidates")

    auth = t["authorship"]
    if not isinstance(auth, dict) or set(auth) != AUTHORSHIP_KEYS:
        raise SpecError(tid, "authorship", f"must have exactly keys {sorted(AUTHORSHIP_KEYS)}")
    if not isinstance(auth["author"], str) or not auth["author"]:
        raise SpecError(tid, "authorship.author", "must be a non-empty string")
    for flag in ("saw_arm_prompts", "saw_predictions"):
        if not isinstance(auth[flag], bool):
            raise SpecError(tid, f"authorship.{flag}", "must be a boolean")
    return t


def validate_table(table: Any) -> dict:
    """Validate a whole template table; return it unchanged."""
    if not isinstance(table, dict) or set(table) != {"spec_version", "templates"}:
        raise SpecError(None, "table", "must have exactly keys spec_version and templates")
    if table["spec_version"] != SPEC_VERSION:
        raise SpecError(None, "spec_version", f"must be {SPEC_VERSION!r}")
    templates = table["templates"]
    if not isinstance(templates, list):
        raise SpecError(None, "templates", "must be a list")
    seen: set[str] = set()
    for t in templates:
        validate_template(t)
        if t["template_id"] in seen:
            raise SpecError(t["template_id"], "template_id", "duplicate id")
        seen.add(t["template_id"])
    return table


def load_table(path: str | Path) -> dict:
    with open(path, "rb") as fh:
        table = json.loads(fh.read().decode("utf-8"))
    return validate_table(table)
