"""Run 12 bundle tools: open_item, run_query, and ToolSpecs for K2 (users, signups, activations)."""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from urllib.parse import quote

from pilot.models.base import ToolSpec
from pilot.sqlrun import SqlRunError, _ALLOWED_ACTIONS, _single_query
from pilot.tools.open_item import EVIDENCE_ID, ItemError

FILE_NAMES = (
    "approval.json",
    "release_history.json",
    "coverage_manifest.json",
    "high_water_mark_us.txt",
    "receipt.json",
    "candidate.sql",
    "candidate.sha256",
    "result.json",
    "users.csv",
    "signups.csv",
    "activations.csv",
    "metric_spec.json",
    "contract.md",
)

PROCESS_DIAGNOSTIC_FILES = frozenset(
    {
        "coverage_manifest.json",
        "high_water_mark_us.txt",
        "receipt.json",
        "approval.json",
        "release_history.json",
        "candidate.sha256",
    }
)

OPEN_ITEM_R12 = ToolSpec(
    "open_item",
    "Open one item from a case bundle and return its text. item_id is an evidence id such as "
    "E-001, or a bundle file name such as result.json, signups.csv, activations.csv, users.csv, "
    "or metric_spec.json. Each call counts as one inspection step.",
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

RUN_QUERY_R12 = ToolSpec(
    "run_query",
    "Run one read-only SQL query over the bundle tables users, signups, and activations, and "
    "return every row and column. The query must be a single SELECT or WITH statement. Each "
    "call counts as one inspection step.",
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

TOOL_SPECS_R12 = (OPEN_ITEM_R12, RUN_QUERY_R12)
TOOLS_BY_NAME_R12 = {spec.name: spec for spec in TOOL_SPECS_R12}


def _inside(base: Path, rel: str) -> Path:
    path = base / rel
    try:
        resolved = path.resolve()
    except OSError as exc:
        raise ItemError(f"{rel} could not be resolved") from exc
    base_resolved = base.resolve()
    if resolved != base_resolved and base_resolved not in resolved.parents:
        raise ItemError(f"{rel} is outside the bundle")
    return path


def open_item_r12(bundle: str | Path, item_id: str) -> str:
    """Return the text of one accepted Run 12 item. Raises ItemError otherwise."""
    if not isinstance(item_id, str) or not item_id:
        raise ItemError("item id must be a non-empty string")
    if "/" in item_id or "\\" in item_id or ".." in item_id:
        raise ItemError(f"item id {item_id!r} is not a plain name")
    if item_id == "bundle.sha256":
        raise ItemError("bundle.sha256 is not an openable item")

    base = Path(bundle)
    if EVIDENCE_ID.match(item_id):
        path = _inside(base, f"evidence/{item_id}.json")
        if not path.is_file():
            raise ItemError(f"{item_id} is not present in the bundle")
        try:
            data = json.loads(path.read_bytes().decode("utf-8"))
        except (OSError, ValueError) as exc:
            raise ItemError(f"{item_id} could not be read as JSON") from exc
        if not isinstance(data, dict):
            raise ItemError(f"{item_id} is not a JSON object")
        title = data.get("title")
        body = data.get("body")
        if not isinstance(title, str) or not isinstance(body, str):
            raise ItemError(f"{item_id} needs string title and body")
        return title + "\n\n" + body

    if item_id not in FILE_NAMES:
        raise ItemError(f"unknown item id: {item_id!r}")
    path = _inside(base, item_id)
    if not path.is_file():
        raise ItemError(f"{item_id} is not present in the bundle")
    try:
        return path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ItemError(f"{item_id} could not be read as UTF-8 text") from exc


def _read_only_authorizer(action, arg1, arg2, db_name, trigger):
    return sqlite3.SQLITE_OK if action in _ALLOWED_ACTIONS else sqlite3.SQLITE_DENY


def open_sqlite_readonly(bundle: str | Path) -> sqlite3.Connection:
    """Open metric.sqlite strictly read-only."""
    db_path = (Path(bundle) / "metric.sqlite").resolve()
    if not db_path.is_file():
        raise SqlRunError("metric.sqlite is not present in the bundle")
    uri = f"file:{quote(str(db_path))}?mode=ro&immutable=1"
    conn = sqlite3.connect(uri, uri=True)
    conn.execute("PRAGMA query_only = ON")
    return conn


def run_query_r12(bundle: str | Path, sql: str) -> str:
    """Execute one read-only SELECT/WITH query against metric.sqlite."""
    if not isinstance(sql, str):
        raise SqlRunError("query must be a string")
    query = _single_query(sql)
    conn = open_sqlite_readonly(bundle)
    try:
        conn.set_authorizer(_read_only_authorizer)
        try:
            cursor = conn.execute(query)
            rows = cursor.fetchall()
            description = cursor.description or ()
        except sqlite3.Error as exc:
            raise SqlRunError(f"query rejected or failed: {exc}") from exc
        columns = tuple(str(entry[0]) for entry in description)
        lines = [" | ".join(columns)]
        for row in rows:
            lines.append(" | ".join("NULL" if value is None else str(value) for value in row))
        return "\n".join(lines)
    finally:
        conn.close()
