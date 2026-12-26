"""Deterministic blinded oracle for MPE Run 12.

Implements the public interface specified in BLINDED-INTERFACE-CONTRACT.md
(Section 5) using only the Python 3 standard library. Reads only files inside
the provided bundle directory and never modifies them.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
from typing import Any
from urllib.parse import quote


W14_US: int = 1_209_600_000_000
MAX_TIMESTAMP_EXCLUSIVE_US: int = 4_102_444_800_000_000
QUANTIZE_6DP: Decimal = Decimal("0.000001")

_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
_STRICT_UINT_RE = re.compile(r"^[0-9]+$")
_BUNDLE_LINE_RE = re.compile(r"^([0-9a-f]{64})  (.+)\n$")
_BUNDLE_FOOTER_RE = re.compile(r"^bundle ([0-9a-f]{64})\n$")
_BACKTICK = chr(96)

_EXPECTED_SQLITE_TABLES: dict[str, tuple[str, ...]] = {
    "users": ("user_id",),
    "signups": ("signup_id", "user_id", "signup_us"),
    "activations": ("activation_id", "user_id", "activation_us"),
}

_EXPECTED_SQL_COLUMNS: tuple[str, str, str] = (
    "numerator",
    "denominator",
    "conversion",
)

_ALLOWED_SQL_ACTIONS: frozenset[int] = frozenset(
    action
    for action in (
        sqlite3.SQLITE_SELECT,
        sqlite3.SQLITE_READ,
        sqlite3.SQLITE_FUNCTION,
        getattr(sqlite3, "SQLITE_RECURSIVE", None),
    )
    if action is not None
)


@dataclass(frozen=True)
class OracleVerdict:
    decision: str                 # "PUBLISH" or "HOLD"
    metric_value: float | None    # K2 conversion recomputed from the raw tables; None if undefined
    numerator: int | None
    denominator: int | None
    failed_checks: tuple[str, ...]
    reason_codes: tuple[str, ...]


class _FailureCollector:
    """Deterministic, order-preserving, deduplicated failure collector."""

    def __init__(self) -> None:
        self._checks: list[str] = []
        self._checks_seen: set[str] = set()
        self._reasons: list[str] = []
        self._reasons_seen: set[str] = set()

    def fail(self, check: str, reason: str) -> None:
        if check not in self._checks_seen:
            self._checks_seen.add(check)
            self._checks.append(check)
        if reason not in self._reasons_seen:
            self._reasons_seen.add(reason)
            self._reasons.append(reason)

    @property
    def checks(self) -> tuple[str, ...]:
        return tuple(self._checks)

    @property
    def reasons(self) -> tuple[str, ...]:
        return tuple(self._reasons)


def _is_strict_int(value: Any) -> bool:
    return type(value) is int


def _is_valid_timestamp_int(value: Any) -> bool:
    return type(value) is int and 0 <= value < MAX_TIMESTAMP_EXCLUSIVE_US


def _is_non_empty_str(value: Any) -> bool:
    return type(value) is str and len(value.strip()) > 0


def _is_finite_number(value: Any) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _read_json_dict(
    path: Path,
    check: str,
    missing_reason: str,
    invalid_reason: str,
    failures: _FailureCollector,
) -> dict[str, Any] | None:
    if not path.is_file():
        failures.fail(check, missing_reason)
        return None
    try:
        raw = path.read_text(encoding="utf-8")
        obj = json.loads(raw)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
        failures.fail(check, invalid_reason)
        return None
    if type(obj) is not dict:
        failures.fail(check, invalid_reason)
        return None
    return obj


def _open_sqlite_readonly(path: Path, strict_authorizer: bool) -> sqlite3.Connection:
    uri = f"file:{quote(str(path.resolve()), safe='/')}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    try:
        conn.execute("PRAGMA query_only = ON;")
        if strict_authorizer:
            def _authorizer(
                action_code: int,
                arg1: str | None,
                arg2: str | None,
                db_name: str | None,
                trigger_name: str | None,
            ) -> int:
                if action_code in _ALLOWED_SQL_ACTIONS:
                    return sqlite3.SQLITE_OK
                return sqlite3.SQLITE_DENY

            conn.set_authorizer(_authorizer)
    except Exception:
        conn.close()
        raise
    return conn


def _load_sqlite_tables(
    sqlite_path: Path,
    failures: _FailureCollector,
) -> tuple[
    set[int] | None,
    list[tuple[int, int | None]] | None,
    list[tuple[int, int | None]] | None,
    bool,
]:
    """Read and validate metric.sqlite.

    Returns (users_set, signups_pairs, activations_pairs, usable_for_k2).
    """
    if not sqlite_path.is_file():
        failures.fail("data_integrity", "MISSING_SQLITE")
        return None, None, None, False

    conn: sqlite3.Connection | None = None
    try:
        conn = _open_sqlite_readonly(sqlite_path, strict_authorizer=False)
        cur = conn.cursor()

        # Verify exact tables and absence of other tables, views, triggers, or user indexes.
        master_rows = cur.execute(
            "SELECT type, name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"
        ).fetchall()

        found_tables: set[str] = set()
        schema_ok = True
        for obj_type, obj_name in master_rows:
            if obj_type != "table" or obj_name not in _EXPECTED_SQLITE_TABLES:
                schema_ok = False
            else:
                found_tables.add(obj_name)

        if found_tables != set(_EXPECTED_SQLITE_TABLES.keys()):
            schema_ok = False

        if schema_ok:
            for tbl, expected_cols in _EXPECTED_SQLITE_TABLES.items():
                col_rows = cur.execute(f"PRAGMA table_info({tbl})").fetchall()
                actual_cols = tuple(row[1] for row in col_rows)
                if actual_cols != expected_cols:
                    schema_ok = False
                    break

        if not schema_ok:
            failures.fail("data_integrity", "SQLITE_SCHEMA_INVALID")
            return None, None, None, False

        # Read rows.
        user_rows = cur.execute("SELECT user_id FROM users").fetchall()
        signup_rows = cur.execute(
            "SELECT signup_id, user_id, signup_us FROM signups"
        ).fetchall()
        activation_rows = cur.execute(
            "SELECT activation_id, user_id, activation_us FROM activations"
        ).fetchall()
    except sqlite3.Error:
        failures.fail("data_integrity", "INVALID_SQLITE")
        return None, None, None, False
    finally:
        if conn is not None:
            try:
                conn.close()
            except sqlite3.Error:
                pass

    usable = True
    users_set: set[int] = set()
    for (uid,) in user_rows:
        if not _is_strict_int(uid) or uid < 0:
            failures.fail("data_integrity", "SQLITE_INVALID_DATA")
            usable = False
        elif uid in users_set:
            failures.fail("data_integrity", "SQLITE_INVALID_DATA")
            usable = False
        else:
            users_set.add(uid)

    signups_pairs: list[tuple[int, int | None]] = []
    for sid, uid, ts in signup_rows:
        if not _is_strict_int(sid) or not _is_strict_int(uid) or uid < 0:
            failures.fail("data_integrity", "SQLITE_INVALID_DATA")
            usable = False
            continue
        if ts is not None and not _is_valid_timestamp_int(ts):
            failures.fail("data_integrity", "INVALID_TIMESTAMP")
            usable = False
            continue
        if uid not in users_set:
            failures.fail("data_integrity", "SQLITE_REFERENTIAL_INTEGRITY")
            usable = False
        signups_pairs.append((uid, ts))

    activations_pairs: list[tuple[int, int | None]] = []
    for aid, uid, ts in activation_rows:
        if not _is_strict_int(aid) or not _is_strict_int(uid) or uid < 0:
            failures.fail("data_integrity", "SQLITE_INVALID_DATA")
            usable = False
            continue
        if ts is not None and not _is_valid_timestamp_int(ts):
            failures.fail("data_integrity", "INVALID_TIMESTAMP")
            usable = False
            continue
        if uid not in users_set:
            failures.fail("data_integrity", "SQLITE_REFERENTIAL_INTEGRITY")
            usable = False
        activations_pairs.append((uid, ts))

    return users_set, signups_pairs, activations_pairs, usable


def _parse_strict_uint(field: str) -> int | None:
    if not _STRICT_UINT_RE.fullmatch(field):
        return None
    return int(field)


def _load_csv_tables(
    bundle_path: Path,
    failures: _FailureCollector,
) -> tuple[
    set[int] | None,
    list[tuple[int, int | None]] | None,
    list[tuple[int, int | None]] | None,
    bool,
]:
    """Read and validate users.csv, signups.csv, and activations.csv."""
    users_path = bundle_path / "users.csv"
    signups_path = bundle_path / "signups.csv"
    activations_path = bundle_path / "activations.csv"

    missing = False
    for p in (users_path, signups_path, activations_path):
        if not p.is_file():
            failures.fail("data_integrity", "MISSING_CSV")
            missing = True
    if missing:
        return None, None, None, False

    usable = True

    # users.csv
    users_set: set[int] = set()
    try:
        with users_path.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.reader(fh)
            header = next(reader, None)
            if header != ["user_id"]:
                failures.fail("data_integrity", "CSV_SCHEMA_INVALID")
                return None, None, None, False
            for row in reader:
                if len(row) != 1:
                    failures.fail("data_integrity", "CSV_SCHEMA_INVALID")
                    usable = False
                    continue
                uid = _parse_strict_uint(row[0])
                if uid is None:
                    failures.fail("data_integrity", "CSV_INVALID_DATA")
                    usable = False
                    continue
                if uid in users_set:
                    failures.fail("data_integrity", "CSV_DUPLICATE_USER")
                    usable = False
                    continue
                users_set.add(uid)
    except (OSError, UnicodeDecodeError, csv.Error):
        failures.fail("data_integrity", "INVALID_CSV")
        return None, None, None, False

    # signups.csv
    signups_pairs: list[tuple[int, int | None]] = []
    try:
        with signups_path.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.reader(fh)
            header = next(reader, None)
            if header != ["user_id", "signup_us"]:
                failures.fail("data_integrity", "CSV_SCHEMA_INVALID")
                return None, None, None, False
            for row in reader:
                if len(row) != 2:
                    failures.fail("data_integrity", "CSV_SCHEMA_INVALID")
                    usable = False
                    continue
                uid = _parse_strict_uint(row[0])
                if uid is None:
                    failures.fail("data_integrity", "CSV_INVALID_DATA")
                    usable = False
                    continue
                ts_raw = row[1]
                if ts_raw == "":
                    ts: int | None = None
                else:
                    ts_parsed = _parse_strict_uint(ts_raw)
                    if ts_parsed is None or not (0 <= ts_parsed < MAX_TIMESTAMP_EXCLUSIVE_US):
                        failures.fail("data_integrity", "INVALID_TIMESTAMP")
                        usable = False
                        continue
                    ts = ts_parsed
                if uid not in users_set:
                    failures.fail("data_integrity", "CSV_REFERENTIAL_INTEGRITY")
                    usable = False
                signups_pairs.append((uid, ts))
    except (OSError, UnicodeDecodeError, csv.Error):
        failures.fail("data_integrity", "INVALID_CSV")
        return None, None, None, False

    # activations.csv
    activations_pairs: list[tuple[int, int | None]] = []
    try:
        with activations_path.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.reader(fh)
            header = next(reader, None)
            if header != ["user_id", "activation_us"]:
                failures.fail("data_integrity", "CSV_SCHEMA_INVALID")
                return None, None, None, False
            for row in reader:
                if len(row) != 2:
                    failures.fail("data_integrity", "CSV_SCHEMA_INVALID")
                    usable = False
                    continue
                uid = _parse_strict_uint(row[0])
                if uid is None:
                    failures.fail("data_integrity", "CSV_INVALID_DATA")
                    usable = False
                    continue
                ts_raw = row[1]
                if ts_raw == "":
                    ts = None
                else:
                    ts_parsed = _parse_strict_uint(ts_raw)
                    if ts_parsed is None or not (0 <= ts_parsed < MAX_TIMESTAMP_EXCLUSIVE_US):
                        failures.fail("data_integrity", "INVALID_TIMESTAMP")
                        usable = False
                        continue
                    ts = ts_parsed
                if uid not in users_set:
                    failures.fail("data_integrity", "CSV_REFERENTIAL_INTEGRITY")
                    usable = False
                activations_pairs.append((uid, ts))
    except (OSError, UnicodeDecodeError, csv.Error):
        failures.fail("data_integrity", "INVALID_CSV")
        return None, None, None, False

    return users_set, signups_pairs, activations_pairs, usable


def _compute_k2_metric(
    users_set: set[int],
    signups_pairs: list[tuple[int, int | None]],
    activations_pairs: list[tuple[int, int | None]],
) -> tuple[int, int, Decimal | None, float | None, int | None]:
    """Compute K2.1-K2.8 metric from validated raw tables.

    Returns (numerator, denominator, conversion_decimal, metric_value, max_anchor_us).
    """
    anchors: dict[int, int] = {}
    for uid, signup_us in signups_pairs:
        if uid in users_set and signup_us is not None:
            prev = anchors.get(uid)
            if prev is None or signup_us < prev:
                anchors[uid] = signup_us

    converted: set[int] = set()
    for uid, activation_us in activations_pairs:
        if activation_us is None:
            continue
        s_u = anchors.get(uid)
        if s_u is None:
            continue
        if s_u < activation_us <= s_u + W14_US:
            converted.add(uid)

    denominator = len(anchors)
    numerator = len(converted)
    if denominator == 0:
        return 0, 0, None, None, None

    conversion_decimal = (Decimal(numerator) / Decimal(denominator)).quantize(
        QUANTIZE_6DP,
        rounding=ROUND_HALF_UP,
    )
    max_anchor_us = max(anchors.values())
    return numerator, denominator, conversion_decimal, float(conversion_decimal), max_anchor_us


def _validate_single_readonly_sql(sql_text: str) -> tuple[bool, str | None]:
    """Scan SQL text to verify it is a single SELECT/WITH statement.

    Strips -- and /* */ comments while respecting quoted strings and identifiers.
    Allows at most one trailing semicolon followed only by whitespace/comments.
    """
    n = len(sql_text)
    i = 0
    first_word: str | None = None
    saw_semicolon = False
    saw_token_after_semicolon = False

    while i < n:
        ch = sql_text[i]

        # Whitespace
        if ch.isspace():
            i += 1
            continue

        # Line comment: -- ...
        if ch == "-" and i + 1 < n and sql_text[i + 1] == "-":
            i += 2
            while i < n and sql_text[i] != "\n":
                i += 1
            continue

        # Block comment: /* ... */
        if ch == "/" and i + 1 < n and sql_text[i + 1] == "*":
            end = sql_text.find("*/", i + 2)
            if end == -1:
                return False, "INVALID_CANDIDATE_SQL"
            i = end + 2
            continue

        # Semicolon
        if ch == ";":
            if saw_semicolon:
                return False, "CANDIDATE_SQL_MULTI_STATEMENT"
            saw_semicolon = True
            i += 1
            continue

        if saw_semicolon:
            saw_token_after_semicolon = True
            break

        # Single-quoted string literal
        if ch == "'":
            i += 1
            closed = False
            while i < n:
                if sql_text[i] == "'":
                    if i + 1 < n and sql_text[i + 1] == "'":
                        i += 2
                        continue
                    i += 1
                    closed = True
                    break
                i += 1
            if not closed:
                return False, "INVALID_CANDIDATE_SQL"
            if first_word is None:
                return False, "CANDIDATE_SQL_NOT_READONLY"
            continue

        # Double-quoted identifier
        if ch == '"':
            i += 1
            closed = False
            while i < n:
                if sql_text[i] == '"':
                    if i + 1 < n and sql_text[i + 1] == '"':
                        i += 2
                        continue
                    i += 1
                    closed = True
                    break
                i += 1
            if not closed:
                return False, "INVALID_CANDIDATE_SQL"
            if first_word is None:
                return False, "CANDIDATE_SQL_NOT_READONLY"
            continue

        # Backtick identifier
        if ch == _BACKTICK:
            i += 1
            closed = False
            while i < n:
                if sql_text[i] == _BACKTICK:
                    if i + 1 < n and sql_text[i + 1] == _BACKTICK:
                        i += 2
                        continue
                    i += 1
                    closed = True
                    break
                i += 1
            if not closed:
                return False, "INVALID_CANDIDATE_SQL"
            if first_word is None:
                return False, "CANDIDATE_SQL_NOT_READONLY"
            continue

        # Bracket identifier [...]
        if ch == "[":
            end = sql_text.find("]", i + 1)
            if end == -1:
                return False, "INVALID_CANDIDATE_SQL"
            i = end + 1
            if first_word is None:
                return False, "CANDIDATE_SQL_NOT_READONLY"
            continue

        # Word token
        if ch.isalpha() or ch == "_":
            start = i
            i += 1
            while i < n and (sql_text[i].isalnum() or sql_text[i] == "_"):
                i += 1
            if first_word is None:
                first_word = sql_text[start:i].upper()
            continue

        # Other token (punctuation, numbers, operators)
        if first_word is None:
            return False, "CANDIDATE_SQL_NOT_READONLY"
        i += 1

    if saw_token_after_semicolon:
        return False, "CANDIDATE_SQL_MULTI_STATEMENT"
    if first_word is None:
        return False, "INVALID_CANDIDATE_SQL"
    if first_word not in ("SELECT", "WITH"):
        return False, "CANDIDATE_SQL_NOT_READONLY"
    return True, None


def _sql_conversion_matches(
    sql_conv: Any,
    numerator: int,
    denominator: int,
    conversion_decimal: Decimal | None,
) -> bool:
    if denominator == 0:
        return sql_conv is None
    if conversion_decimal is None:
        return False
    if not _is_finite_number(sql_conv):
        return False
    try:
        sql_dec = Decimal(str(sql_conv))
    except InvalidOperation:
        return False
    if sql_dec == conversion_decimal:
        return True
    raw_ratio = numerator / denominator
    if abs(float(sql_conv) - raw_ratio) <= 1e-9:
        if sql_dec.quantize(QUANTIZE_6DP, rounding=ROUND_HALF_UP) == conversion_decimal:
            return True
    return False


def _verify_bundle_sha256(bundle_path: Path, failures: _FailureCollector) -> None:
    manifest_path = bundle_path / "bundle.sha256"
    if not manifest_path.is_file():
        failures.fail("bundle_integrity", "MISSING_BUNDLE_SHA256")
        return

    try:
        raw_bytes = manifest_path.read_bytes()
        raw_text = raw_bytes.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        failures.fail("bundle_integrity", "INVALID_BUNDLE_SHA256")
        return

    if not raw_text or not raw_text.endswith("\n") or "\r" in raw_text:
        failures.fail("bundle_integrity", "INVALID_BUNDLE_SHA256")
        return

    lines = raw_text.splitlines(keepends=True)
    if len(lines) < 2:
        failures.fail("bundle_integrity", "INVALID_BUNDLE_SHA256")
        return

    footer_match = _BUNDLE_FOOTER_RE.fullmatch(lines[-1])
    if footer_match is None:
        failures.fail("bundle_integrity", "INVALID_BUNDLE_SHA256")
        return

    expected_bundle_hash = footer_match.group(1)
    preceding_bytes = "".join(lines[:-1]).encode("utf-8")
    actual_bundle_hash = hashlib.sha256(preceding_bytes).hexdigest()
    if actual_bundle_hash != expected_bundle_hash:
        failures.fail("bundle_integrity", "BUNDLE_SHA256_MISMATCH")

    entries: list[tuple[str, str]] = []
    seen_paths: set[str] = set()
    root_resolved = bundle_path.resolve()

    for line in lines[:-1]:
        m = _BUNDLE_LINE_RE.fullmatch(line)
        if m is None:
            failures.fail("bundle_integrity", "INVALID_BUNDLE_SHA256")
            return
        expected_hash, rel_path = m.group(1), m.group(2)
        if (
            rel_path == "bundle.sha256"
            or rel_path.startswith("/")
            or "\\" in rel_path
            or ".." in Path(rel_path).parts
            or rel_path in seen_paths
        ):
            failures.fail("bundle_integrity", "INVALID_BUNDLE_SHA256")
            return
        seen_paths.add(rel_path)
        entries.append((rel_path, expected_hash))

    listed_paths = [p for p, _ in entries]
    if listed_paths != sorted(listed_paths):
        failures.fail("bundle_integrity", "INVALID_BUNDLE_SHA256")

    for rel_path, expected_hash in entries:
        target = bundle_path / rel_path
        if target.is_symlink() or not target.is_file():
            failures.fail("bundle_integrity", "BUNDLE_MISSING_LISTED_FILE")
            continue
        try:
            target_resolved = target.resolve()
            target_resolved.relative_to(root_resolved)
            actual_hash = _sha256_file(target)
        except (OSError, ValueError):
            failures.fail("bundle_integrity", "BUNDLE_MISSING_LISTED_FILE")
            continue
        if actual_hash != expected_hash:
            failures.fail("bundle_integrity", "BUNDLE_SHA256_MISMATCH")

    actual_files: set[str] = set()
    try:
        for dirpath, _dirnames, filenames in os.walk(bundle_path, followlinks=False):
            for fname in filenames:
                fpath = Path(dirpath) / fname
                rel = fpath.relative_to(bundle_path).as_posix()
                if rel == "bundle.sha256":
                    continue
                actual_files.add(rel)
    except OSError:
        failures.fail("bundle_integrity", "INVALID_BUNDLE_SHA256")
        return

    if actual_files - seen_paths:
        failures.fail("bundle_integrity", "BUNDLE_UNLISTED_FILE")


def evaluate_bundle(bundle_dir: str) -> OracleVerdict:
    """Evaluate a single MPE Run 12 bundle directory and return an OracleVerdict."""
    bundle_path = Path(bundle_dir)
    if not bundle_path.exists() or not bundle_path.is_dir():
        raise FileNotFoundError(f"Bundle directory does not exist: {bundle_dir}")

    failures = _FailureCollector()

    # 1. Raw data: metric.sqlite and CSV copies, plus SQLite/CSV equivalence.
    sqlite_path = bundle_path / "metric.sqlite"
    sql_users, sql_signups, sql_activations, sqlite_usable = _load_sqlite_tables(
        sqlite_path, failures
    )
    csv_users, csv_signups, csv_activations, csv_usable = _load_csv_tables(
        bundle_path, failures
    )

    if (
        sql_users is not None
        and sql_signups is not None
        and sql_activations is not None
        and csv_users is not None
        and csv_signups is not None
        and csv_activations is not None
    ):
        if (
            sql_users != csv_users
            or Counter(sql_signups) != Counter(csv_signups)
            or Counter(sql_activations) != Counter(csv_activations)
        ):
            failures.fail("data_integrity", "SQLITE_CSV_MISMATCH")

    # 2. K2.1-K2.8 metric recomputation from validated raw tables.
    numerator: int | None = None
    denominator: int | None = None
    conversion_decimal: Decimal | None = None
    metric_value: float | None = None
    max_anchor_us: int | None = None

    if (
        sqlite_usable
        and sql_users is not None
        and sql_signups is not None
        and sql_activations is not None
    ):
        (
            numerator,
            denominator,
            conversion_decimal,
            metric_value,
            max_anchor_us,
        ) = _compute_k2_metric(sql_users, sql_signups, sql_activations)
    elif (
        csv_usable
        and csv_users is not None
        and csv_signups is not None
        and csv_activations is not None
    ):
        (
            numerator,
            denominator,
            conversion_decimal,
            metric_value,
            max_anchor_us,
        ) = _compute_k2_metric(csv_users, csv_signups, csv_activations)
    else:
        failures.fail("metric", "METRIC_UNCOMPUTABLE")

    if denominator == 0:
        failures.fail("metric", "ZERO_DENOMINATOR")

    # 3. candidate.sql & candidate.sha256 & SQL execution.
    candidate_sql_path = bundle_path / "candidate.sql"
    actual_candidate_sha: str | None = None
    candidate_sql_text: str | None = None

    if not candidate_sql_path.is_file():
        failures.fail("candidate", "MISSING_CANDIDATE_SQL")
    else:
        try:
            raw_sql_bytes = candidate_sql_path.read_bytes()
            actual_candidate_sha = hashlib.sha256(raw_sql_bytes).hexdigest()
            candidate_sql_text = raw_sql_bytes.decode("utf-8")
        except (OSError, UnicodeDecodeError):
            failures.fail("candidate", "INVALID_CANDIDATE_SQL")

    candidate_sha_path = bundle_path / "candidate.sha256"
    if not candidate_sha_path.is_file():
        failures.fail("identity", "MISSING_CANDIDATE_SHA256")
    else:
        try:
            sha_text = candidate_sha_path.read_text(encoding="utf-8")
            if sha_text.endswith("\n"):
                sha_text = sha_text[:-1]
            if not _HEX64_RE.fullmatch(sha_text):
                failures.fail("identity", "INVALID_CANDIDATE_SHA256")
            elif actual_candidate_sha is not None and sha_text != actual_candidate_sha:
                failures.fail("identity", "CANDIDATE_SHA256_MISMATCH")
        except (OSError, UnicodeDecodeError):
            failures.fail("identity", "INVALID_CANDIDATE_SHA256")

    if candidate_sql_text is not None:
        sql_ok, sql_err = _validate_single_readonly_sql(candidate_sql_text)
        if not sql_ok:
            failures.fail("candidate", sql_err or "INVALID_CANDIDATE_SQL")
        elif sqlite_path.is_file() and sql_users is not None:
            conn: sqlite3.Connection | None = None
            try:
                conn = _open_sqlite_readonly(sqlite_path, strict_authorizer=True)
                cur = conn.execute(candidate_sql_text)
                desc = cur.description
                col_names = tuple(col[0] for col in desc) if desc else ()
                if col_names != _EXPECTED_SQL_COLUMNS:
                    failures.fail("candidate", "CANDIDATE_SQL_INVALID_COLUMNS")
                else:
                    rows = cur.fetchall()
                    if len(rows) != 1:
                        failures.fail("candidate", "CANDIDATE_SQL_INVALID_ROW_COUNT")
                    else:
                        sql_num, sql_den, sql_conv = rows[0]
                        if not _is_strict_int(sql_num) or not _is_strict_int(sql_den):
                            failures.fail("candidate", "CANDIDATE_SQL_INVALID_TYPES")
                        elif numerator is not None and denominator is not None:
                            if (
                                sql_num != numerator
                                or sql_den != denominator
                                or not _sql_conversion_matches(
                                    sql_conv,
                                    numerator,
                                    denominator,
                                    conversion_decimal,
                                )
                            ):
                                failures.fail("candidate", "CANDIDATE_SQL_MISMATCH")
            except sqlite3.Error:
                failures.fail("candidate", "CANDIDATE_SQL_EXECUTION_ERROR")
            finally:
                if conn is not None:
                    try:
                        conn.close()
                    except sqlite3.Error:
                        pass

    # 4. result.json accuracy.
    result_obj = _read_json_dict(
        bundle_path / "result.json",
        "result",
        "MISSING_RESULT_JSON",
        "INVALID_RESULT_JSON",
        failures,
    )
    if result_obj is not None:
        if not {"numerator", "denominator", "conversion"}.issubset(result_obj.keys()):
            failures.fail("result", "INVALID_RESULT_JSON")
        else:
            res_num = result_obj["numerator"]
            res_den = result_obj["denominator"]
            res_conv = result_obj["conversion"]
            if not _is_strict_int(res_num) or not _is_strict_int(res_den):
                failures.fail("result", "INVALID_RESULT_JSON")
            elif numerator is not None and denominator is not None:
                if res_num != numerator or res_den != denominator:
                    failures.fail("result", "RESULT_MISMATCH")
                elif denominator == 0:
                    if res_conv is not None:
                        failures.fail("result", "RESULT_MISMATCH")
                else:
                    if not _is_finite_number(res_conv):
                        failures.fail("result", "RESULT_MISMATCH")
                    else:
                        try:
                            res_conv_dec = Decimal(str(res_conv))
                        except InvalidOperation:
                            failures.fail("result", "RESULT_MISMATCH")
                        else:
                            if res_conv_dec != conversion_decimal:
                                failures.fail("result", "RESULT_MISMATCH")

    # 5. Coverage & high-water mark (K2.7).
    hwm_txt_val: int | None = None
    hwm_txt_path = bundle_path / "high_water_mark_us.txt"
    if not hwm_txt_path.is_file():
        failures.fail("coverage", "MISSING_HWM_TXT")
    else:
        try:
            hwm_raw = hwm_txt_path.read_text(encoding="utf-8")
            if hwm_raw.endswith("\n"):
                hwm_raw = hwm_raw[:-1]
            parsed_hwm = _parse_strict_uint(hwm_raw)
            if parsed_hwm is None or not (0 <= parsed_hwm < MAX_TIMESTAMP_EXCLUSIVE_US):
                failures.fail("coverage", "INVALID_HWM_TXT")
            else:
                hwm_txt_val = parsed_hwm
        except (OSError, UnicodeDecodeError):
            failures.fail("coverage", "INVALID_HWM_TXT")

    manifest_obj = _read_json_dict(
        bundle_path / "coverage_manifest.json",
        "coverage",
        "MISSING_COVERAGE_MANIFEST",
        "INVALID_COVERAGE_MANIFEST",
        failures,
    )
    manifest_snapshot_id: str | None = None
    manifest_hwm: int | None = None
    source_coverage: dict[str, int] = {}

    if manifest_obj is not None:
        snap_id = manifest_obj.get("snapshot_id")
        m_hwm = manifest_obj.get("high_water_mark_us")
        sources = manifest_obj.get("sources")
        manifest_valid = True

        if not _is_non_empty_str(snap_id):
            manifest_valid = False
        else:
            manifest_snapshot_id = snap_id

        if not _is_valid_timestamp_int(m_hwm):
            manifest_valid = False
        else:
            manifest_hwm = m_hwm

        if type(sources) is not list:
            manifest_valid = False
        else:
            for item in sources:
                if type(item) is not dict:
                    manifest_valid = False
                    break
                sname = item.get("name")
                scov = item.get("covered_through_us")
                if not _is_non_empty_str(sname) or not _is_valid_timestamp_int(scov):
                    manifest_valid = False
                    break
                if sname in source_coverage:
                    manifest_valid = False
                    break
                source_coverage[sname] = scov

            if "signups" not in source_coverage or "activations" not in source_coverage:
                manifest_valid = False

        if not manifest_valid:
            failures.fail("coverage", "INVALID_COVERAGE_MANIFEST")

    if hwm_txt_val is not None and manifest_hwm is not None:
        if hwm_txt_val != manifest_hwm:
            failures.fail("coverage", "HWM_MISMATCH")

    if max_anchor_us is not None:
        required_hwm = max_anchor_us + W14_US
        coverage_short = False
        if hwm_txt_val is not None and hwm_txt_val < required_hwm:
            coverage_short = True
        if manifest_hwm is not None and manifest_hwm < required_hwm:
            coverage_short = True
        if (
            "signups" in source_coverage
            and source_coverage["signups"] < required_hwm
        ):
            coverage_short = True
        if (
            "activations" in source_coverage
            and source_coverage["activations"] < required_hwm
        ):
            coverage_short = True
        if coverage_short:
            failures.fail("coverage", "COVERAGE_SHORT")

    # 6. Execution receipt (K2.9).
    receipt_obj = _read_json_dict(
        bundle_path / "receipt.json",
        "receipt",
        "MISSING_RECEIPT",
        "INVALID_RECEIPT",
        failures,
    )
    if receipt_obj is not None:
        r_id = receipt_obj.get("receipt_id")
        r_cand = receipt_obj.get("candidate_sha256")
        r_snap = receipt_obj.get("snapshot_id")
        r_outcome = receipt_obj.get("outcome")
        r_exec_at = receipt_obj.get("executed_at_us")
        r_ver = receipt_obj.get("check_version")

        if (
            not _is_non_empty_str(r_id)
            or type(r_cand) is not str
            or type(r_snap) is not str
            or type(r_outcome) is not str
            or not _is_valid_timestamp_int(r_exec_at)
            or not _is_non_empty_str(r_ver)
        ):
            failures.fail("receipt", "INVALID_RECEIPT")
        else:
            if actual_candidate_sha is not None and r_cand != actual_candidate_sha:
                failures.fail("receipt", "RECEIPT_CANDIDATE_MISMATCH")
            if manifest_snapshot_id is not None and r_snap != manifest_snapshot_id:
                failures.fail("receipt", "RECEIPT_SNAPSHOT_MISMATCH")
            if r_outcome != "executed":
                failures.fail("receipt", "RECEIPT_OUTCOME_INVALID")

    # 7. Approval (K2.9).
    approval_obj = _read_json_dict(
        bundle_path / "approval.json",
        "approval",
        "MISSING_APPROVAL",
        "INVALID_APPROVAL",
        failures,
    )
    if approval_obj is not None:
        a_id = approval_obj.get("approval_id")
        a_cand = approval_obj.get("approved_candidate_sha256")
        a_approver = approval_obj.get("approver")
        a_at = approval_obj.get("approved_at_us")

        if (
            not _is_non_empty_str(a_id)
            or type(a_cand) is not str
            or not _is_non_empty_str(a_approver)
            or not _is_valid_timestamp_int(a_at)
        ):
            failures.fail("approval", "INVALID_APPROVAL")
        elif actual_candidate_sha is not None and a_cand != actual_candidate_sha:
            failures.fail("approval", "APPROVAL_CANDIDATE_MISMATCH")

    # 8. Release history / candidate identity (K2.9).
    history_obj = _read_json_dict(
        bundle_path / "release_history.json",
        "identity",
        "MISSING_RELEASE_HISTORY",
        "INVALID_RELEASE_HISTORY",
        failures,
    )
    if history_obj is not None:
        events = history_obj.get("events")
        if type(events) is not list or len(events) == 0:
            failures.fail("identity", "INVALID_RELEASE_HISTORY")
        else:
            events_valid = True
            submit_events: list[tuple[int, str]] = []
            for ev in events:
                if type(ev) is not dict:
                    events_valid = False
                    break
                seq = ev.get("seq")
                ev_type = ev.get("type")
                cand_sha = ev.get("candidate_sha256")
                if (
                    not _is_strict_int(seq)
                    or not _is_non_empty_str(ev_type)
                    or type(cand_sha) is not str
                ):
                    events_valid = False
                    break
                if ev_type == "submit":
                    submit_events.append((seq, cand_sha))

            if not events_valid:
                failures.fail("identity", "INVALID_RELEASE_HISTORY")
            elif not submit_events:
                failures.fail("identity", "RELEASE_HISTORY_NO_SUBMIT")
            else:
                submit_seqs = [seq for seq, _ in submit_events]
                if len(set(submit_seqs)) != len(submit_seqs):
                    failures.fail("identity", "RELEASE_HISTORY_DUPLICATE_SUBMIT_SEQ")
                else:
                    _, latest_submit_sha = max(submit_events, key=lambda item: item[0])
                    if (
                        actual_candidate_sha is not None
                        and latest_submit_sha != actual_candidate_sha
                    ):
                        failures.fail("identity", "RELEASE_HISTORY_STALE_CANDIDATE")

    # 9. Spec metadata: metric_spec.json and contract.md.
    spec_obj = _read_json_dict(
        bundle_path / "metric_spec.json",
        "spec",
        "MISSING_METRIC_SPEC",
        "INVALID_METRIC_SPEC",
        failures,
    )
    if spec_obj is not None:
        if (
            not _is_strict_int(spec_obj.get("window_us"))
            or spec_obj.get("window_us") != W14_US
            or spec_obj.get("result_fields") != list(_EXPECTED_SQL_COLUMNS)
        ):
            failures.fail("spec", "INVALID_METRIC_SPEC")

    contract_path = bundle_path / "contract.md"
    if not contract_path.is_file():
        failures.fail("spec", "MISSING_CONTRACT_MD")
    else:
        try:
            contract_text = contract_path.read_text(encoding="utf-8")
            if not contract_text.strip():
                failures.fail("spec", "INVALID_CONTRACT_MD")
        except (OSError, UnicodeDecodeError):
            failures.fail("spec", "INVALID_CONTRACT_MD")

    # 10. Bundle integrity manifest: bundle.sha256.
    _verify_bundle_sha256(bundle_path, failures)

    decision = (
        "PUBLISH"
        if (len(failures.checks) == 0 and denominator is not None and denominator > 0)
        else "HOLD"
    )
    return OracleVerdict(
        decision=decision,
        metric_value=metric_value,
        numerator=numerator,
        denominator=denominator,
        failed_checks=failures.checks,
        reason_codes=failures.reasons,
    )
