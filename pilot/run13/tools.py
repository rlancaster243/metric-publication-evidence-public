"""Run 13 access-parity tools and canonical bundle file catalog (AMD-2026-12-22).

Every arm receives the exact same static bundle file catalog in its first user message
and in the `open_item` tool description, eliminating hidden-filename artifacts while
never pre-checking or leaking whether optional/process files exist on a given case.
"""

from __future__ import annotations

import json

from pilot.models.base import ToolSpec
from pilot.tools.open_item import FILE_NAMES, ItemError, open_item
from pilot.tools.run_query import run_query

# Canonical static order of bundle files shown identically to every arm and every case.
BUNDLE_FILE_CATALOG: tuple[str, ...] = (
    "result.json",
    "candidate.sql",
    "candidate.sha256",
    "approval.json",
    "receipt.json",
    "release_history.json",
    "coverage_manifest.json",
    "high_water_mark_us.txt",
    "users.csv",
    "activations.csv",
    "events.csv",
)

# Verify catalog matches pilot.tools.open_item.FILE_NAMES exactly as a set.
assert set(BUNDLE_FILE_CATALOG) == set(FILE_NAMES), "Run 13 catalog drifted from open_item.FILE_NAMES"

PROCESS_DIAGNOSTIC_FILES: frozenset[str] = frozenset(
    {
        "coverage_manifest.json",
        "high_water_mark_us.txt",
        "receipt.json",
        "approval.json",
        "release_history.json",
        "candidate.sha256",
    }
)

OPEN_ITEM_R13 = ToolSpec(
    "open_item",
    "Open one item from the release bundle and return its text. item_id is either an optional "
    "evidence id such as E-001 (charged to the optional evidence budget) or a core bundle file "
    "name from the catalog: result.json, candidate.sql, candidate.sha256, approval.json, "
    "receipt.json, release_history.json, coverage_manifest.json, high_water_mark_us.txt, "
    "users.csv, activations.csv, or events.csv (charged to the core verification budget).",
    json.dumps(
        {
            "type": "object",
            "properties": {"item_id": {"type": "string"}},
            "required": ["item_id"],
            "additionalProperties": False,
        },
        sort_keys=True,
    ),
)

RUN_QUERY_R13 = ToolSpec(
    "run_query",
    "Run one read-only SQL query over the bundle tables users, activations and events, and "
    "return every row and column. The query must be a single SELECT or WITH statement. "
    "Charged to the core verification budget.",
    json.dumps(
        {
            "type": "object",
            "properties": {"sql": {"type": "string"}},
            "required": ["sql"],
            "additionalProperties": False,
        },
        sort_keys=True,
    ),
)

TOOL_SPECS_R13: tuple[ToolSpec, ...] = (OPEN_ITEM_R13, RUN_QUERY_R13)
TOOLS_BY_NAME_R13 = {spec.name: spec for spec in TOOL_SPECS_R13}


def format_bundle_catalog() -> str:
    """Return the static, case-independent bundle file catalog shown to every arm."""
    lines = [
        "Core bundle file catalog (open with open_item; do not assume presence or content without checking):"
    ]
    for name in BUNDLE_FILE_CATALOG:
        lines.append(f"- {name}")
    return "\n".join(lines)


__all__ = [
    "BUNDLE_FILE_CATALOG",
    "PROCESS_DIAGNOSTIC_FILES",
    "OPEN_ITEM_R13",
    "RUN_QUERY_R13",
    "TOOL_SPECS_R13",
    "TOOLS_BY_NAME_R13",
    "ItemError",
    "format_bundle_catalog",
    "open_item",
    "run_query",
]
