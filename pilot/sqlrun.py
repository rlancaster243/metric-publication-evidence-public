"""Run a case's candidate.sql over its CSVs with the standard-library sqlite3 (brief 4.7).

Tables: users(user_id), activations(user_id, activation_us), events(user_id, return_us),
all INTEGER. An empty CSV field loads as NULL. The database is in memory and set to
query_only before the candidate runs; only a single SELECT or WITH query is accepted.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

TABLES = {
    "users": ("users.csv", ("user_id",)),
    "activations": ("activations.csv", ("user_id", "activation_us")),
    "events": ("events.csv", ("user_id", "return_us")),
}

# Authorizer actions a candidate may use: read tables, select, call functions,
# recursive CTEs. Anything else (writes, PRAGMA, ATTACH, DDL) is denied.
_ALLOWED_ACTIONS = frozenset(
    {
        sqlite3.SQLITE_SELECT,
        sqlite3.SQLITE_READ,
        sqlite3.SQLITE_FUNCTION,
        getattr(sqlite3, "SQLITE_RECURSIVE", 33),
    }
)

COHORT_SQL = """SELECT COUNT(DISTINCT u.user_id)
FROM users AS u
JOIN activations AS a ON a.user_id = u.user_id
WHERE a.activation_us IS NOT NULL;
"""


class SqlRunError(ValueError):
    pass


def _read_csv(path: Path, columns: tuple[str, ...]) -> list[tuple]:
    text = path.read_bytes().decode("utf-8")
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    if not lines or lines[0] != ",".join(columns):
        raise SqlRunError(f"{path.name}: header must be {','.join(columns)}")
    rows = []
    for n, line in enumerate(lines[1:], start=2):
        fields = line.split(",")
        if len(fields) != len(columns):
            raise SqlRunError(f"{path.name}:{n}: expected {len(columns)} fields")
        row = []
        for field in fields:
            if field == "":
                row.append(None)
            else:
                try:
                    row.append(int(field))
                except ValueError as exc:
                    raise SqlRunError(f"{path.name}:{n}: not an integer: {field!r}") from exc
        rows.append(tuple(row))
    return rows


def _single_query(sql: str) -> str:
    body = sql.strip()
    if body.endswith(";"):
        body = body[:-1].rstrip()
    if not body or ";" in body:
        raise SqlRunError("candidate must be exactly one statement")
    first = body.split(None, 1)[0].upper()
    if first not in ("SELECT", "WITH"):
        raise SqlRunError("candidate must be a SELECT or WITH query")
    return body


def load(bundle_dir: str | Path) -> sqlite3.Connection:
    base = Path(bundle_dir)
    conn = sqlite3.connect(":memory:")
    for table, (filename, columns) in TABLES.items():
        cols = ", ".join(f"{c} INTEGER" for c in columns)
        conn.execute(f"CREATE TABLE {table} ({cols})")
        marks = ", ".join("?" for _ in columns)
        conn.executemany(
            f"INSERT INTO {table} VALUES ({marks})", _read_csv(base / filename, columns)
        )
    conn.commit()
    conn.execute("PRAGMA query_only = ON")
    return conn


def _read_only(action, arg1, arg2, db_name, trigger):
    return sqlite3.SQLITE_OK if action in _ALLOWED_ACTIONS else sqlite3.SQLITE_DENY


def run(bundle_dir: str | Path, sql: str | None = None) -> list[int]:
    """Return the user_id column of candidate.sql (or of `sql` if given), in row order."""
    if sql is None:
        sql = (Path(bundle_dir) / "candidate.sql").read_bytes().decode("utf-8")
    query = _single_query(sql)
    conn = load(bundle_dir)
    try:
        conn.set_authorizer(_read_only)
        try:
            cur = conn.execute(query)
            rows = cur.fetchall()
        except sqlite3.Error as exc:
            raise SqlRunError(f"candidate rejected or failed: {exc}") from exc
        if cur.description is None or len(cur.description) != 1:
            raise SqlRunError("candidate must return exactly one column")
        if cur.description[0][0] != "user_id":
            raise SqlRunError("candidate column must be named user_id")
        return [row[0] for row in rows]
    finally:
        conn.close()


def cohort_count(bundle_dir: str | Path) -> int:
    """Users in users.csv with at least one non-null activation (C1.1)."""
    conn = load(bundle_dir)
    try:
        return conn.execute(_single_query(COHORT_SQL)).fetchone()[0]
    finally:
        conn.close()
