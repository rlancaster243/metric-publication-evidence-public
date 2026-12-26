"""Run one read-only query over a bundle (brief 4.3).

Returns every column and every row as text lines. A `pilot.sqlrun.SqlRunError`
is left to the agent loop, which turns it into an error text for the model and
still charges one inspection step.

PROVISIONAL: one header line, then `value | value` rows; None renders as NULL.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from pilot import sqlrun


def run_query(bundle: str | Path, sql: str) -> str:
    """Execute one SELECT/WITH query and return a header line plus row lines."""
    if not isinstance(sql, str):
        raise sqlrun.SqlRunError("query must be a string")
    query = sqlrun._single_query(sql)
    conn = sqlrun.load(bundle)
    try:
        conn.set_authorizer(sqlrun._read_only)
        try:
            cursor = conn.execute(query)
            rows = cursor.fetchall()
            description = cursor.description or ()
        except sqlite3.Error as exc:
            raise sqlrun.SqlRunError(f"query rejected or failed: {exc}") from exc
        columns = tuple(str(entry[0]) for entry in description)
        lines = [" | ".join(columns)]
        for row in rows:
            lines.append(" | ".join("NULL" if value is None else str(value) for value in row))
        return "\n".join(lines)
    finally:
        conn.close()
