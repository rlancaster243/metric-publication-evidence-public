"""Self-contained synthetic unit tests for oracle_r12.py."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import csv
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest

from pilot.run12.oracle_r12 import (
    MAX_TIMESTAMP_EXCLUSIVE_US,
    OracleVerdict,
    W14_US,
    evaluate_bundle,
)


BASE_SIGNUP_US = 1_767_225_600_000_000  # 2026-01-01T00:00:00Z

CORRECT_SQL = """-- K2.1-K2.8 distinct-user 14-day signup-to-activation conversion
WITH anchors AS (
    SELECT s.user_id, MIN(s.signup_us) AS s_u
    FROM signups s
    INNER JOIN users u ON u.user_id = s.user_id
    WHERE s.signup_us IS NOT NULL
    GROUP BY s.user_id
),
converted AS (
    SELECT DISTINCT a.user_id
    FROM anchors an
    INNER JOIN activations a ON a.user_id = an.user_id
    WHERE a.activation_us IS NOT NULL
      AND a.activation_us > an.s_u
      AND a.activation_us <= an.s_u + 1209600000000
)
SELECT
    (SELECT COUNT(*) FROM converted) AS numerator,
    (SELECT COUNT(*) FROM anchors) AS denominator,
    CASE
        WHEN (SELECT COUNT(*) FROM anchors) = 0 THEN NULL
        ELSE CAST((SELECT COUNT(*) FROM converted) AS REAL)
             / CAST((SELECT COUNT(*) FROM anchors) AS REAL)
    END AS conversion;
"""


def _write_json(path: Path, obj: object) -> None:
    path.write_text(
        json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _rebuild_bundle_sha256(bundle_dir: Path) -> None:
    rel_paths: list[str] = []
    for dirpath, _dirnames, filenames in os.walk(bundle_dir, followlinks=False):
        for fname in filenames:
            fpath = Path(dirpath) / fname
            rel = fpath.relative_to(bundle_dir).as_posix()
            if rel == "bundle.sha256":
                continue
            rel_paths.append(rel)
    rel_paths.sort()
    lines = [f"{_sha256_file(bundle_dir / rel)}  {rel}\n" for rel in rel_paths]
    body = "".join(lines)
    footer = f"bundle {hashlib.sha256(body.encode('utf-8')).hexdigest()}\n"
    (bundle_dir / "bundle.sha256").write_text(body + footer, encoding="utf-8")


def _build_bundle(
    root: Path,
    *,
    users: list[int],
    signups: list[tuple[int, int | None]],
    activations: list[tuple[int, int | None]],
    candidate_sql: str = CORRECT_SQL,
    hwm_us: int | None = None,
    result_override: dict[str, object] | None = None,
) -> Path:
    bundle_dir = root / "bundle"
    bundle_dir.mkdir(parents=True, exist_ok=True)
    (bundle_dir / "evidence").mkdir(exist_ok=True)

    # SQLite
    db_path = bundle_dir / "metric.sqlite"
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(
            """
            CREATE TABLE users (
              user_id INTEGER PRIMARY KEY
            );
            CREATE TABLE signups (
              signup_id  INTEGER PRIMARY KEY,
              user_id    INTEGER NOT NULL REFERENCES users(user_id),
              signup_us  INTEGER
            );
            CREATE TABLE activations (
              activation_id INTEGER PRIMARY KEY,
              user_id       INTEGER NOT NULL REFERENCES users(user_id),
              activation_us INTEGER
            );
            """
        )
        conn.executemany("INSERT INTO users(user_id) VALUES (?)", [(u,) for u in users])
        conn.executemany(
            "INSERT INTO signups(signup_id, user_id, signup_us) VALUES (?, ?, ?)",
            [(idx + 1, u, ts) for idx, (u, ts) in enumerate(signups)],
        )
        conn.executemany(
            "INSERT INTO activations(activation_id, user_id, activation_us) VALUES (?, ?, ?)",
            [(idx + 1, u, ts) for idx, (u, ts) in enumerate(activations)],
        )
        conn.commit()
    finally:
        conn.close()

    # CSVs
    with (bundle_dir / "users.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["user_id"])
        for u in sorted(users):
            w.writerow([u])

    with (bundle_dir / "signups.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["user_id", "signup_us"])
        for u, ts in signups:
            w.writerow([u, "" if ts is None else ts])

    with (bundle_dir / "activations.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["user_id", "activation_us"])
        for u, ts in activations:
            w.writerow([u, "" if ts is None else ts])

    # Compute expected K2 metric for default metadata
    anchors: dict[int, int] = {}
    users_set = set(users)
    for u, ts in signups:
        if u in users_set and ts is not None:
            if u not in anchors or ts < anchors[u]:
                anchors[u] = ts
    converted = {
        u
        for u, ts in activations
        if ts is not None and u in anchors and anchors[u] < ts <= anchors[u] + W14_US
    }
    den = len(anchors)
    num = len(converted)
    if den == 0:
        conv_val: float | None = None
        default_hwm = BASE_SIGNUP_US + W14_US + 1_000_000
    else:
        conv_dec = (Decimal(num) / Decimal(den)).quantize(
            Decimal("0.000001"), rounding=ROUND_HALF_UP
        )
        conv_val = float(conv_dec)
        default_hwm = max(anchors.values()) + W14_US + 1_000_000

    hwm = default_hwm if hwm_us is None else hwm_us
    snapshot_id = "snap-2026-01-31-001"

    # Candidate SQL & hash
    sql_path = bundle_dir / "candidate.sql"
    sql_path.write_text(candidate_sql, encoding="utf-8")
    cand_sha = _sha256_file(sql_path)
    (bundle_dir / "candidate.sha256").write_text(cand_sha + "\n", encoding="utf-8")

    # result.json
    res_obj = (
        result_override
        if result_override is not None
        else {"numerator": num, "denominator": den, "conversion": conv_val}
    )
    _write_json(bundle_dir / "result.json", res_obj)

    # Coverage files
    (bundle_dir / "high_water_mark_us.txt").write_text(str(hwm), encoding="utf-8")
    _write_json(
        bundle_dir / "coverage_manifest.json",
        {
            "snapshot_id": snapshot_id,
            "high_water_mark_us": hwm,
            "sources": [
                {"name": "signups", "covered_through_us": hwm},
                {"name": "activations", "covered_through_us": hwm},
            ],
        },
    )

    # Receipt, approval, release history
    _write_json(
        bundle_dir / "receipt.json",
        {
            "receipt_id": "rcpt-001",
            "candidate_sha256": cand_sha,
            "snapshot_id": snapshot_id,
            "check_version": "mpe-run12-1",
            "outcome": "executed",
            "executed_at_us": hwm + 1000,
        },
    )
    _write_json(
        bundle_dir / "approval.json",
        {
            "approval_id": "appr-001",
            "approved_candidate_sha256": cand_sha,
            "approver": "synthetic-approver-1",
            "approved_at_us": hwm + 2000,
        },
    )
    _write_json(
        bundle_dir / "release_history.json",
        {
            "events": [
                {"seq": 1, "type": "submit", "candidate_sha256": "0" * 64},
                {"seq": 2, "type": "submit", "candidate_sha256": cand_sha},
                {"seq": 3, "type": "execute", "candidate_sha256": cand_sha},
            ]
        },
    )

    # Spec & contract & distractor evidence
    _write_json(
        bundle_dir / "metric_spec.json",
        {
            "metric_id": "distinct_user_14d_signup_to_activation_conversion",
            "window_us": W14_US,
            "anchor": "earliest non-null signup_us",
            "counted_event": "activation_us",
            "boundary": "s_u < t <= s_u + window_us",
            "time_base": "integer microseconds UTC",
            "result_fields": ["numerator", "denominator", "conversion"],
        },
    )
    (bundle_dir / "contract.md").write_text("# K2 Metric Contract\n", encoding="utf-8")
    _write_json(
        bundle_dir / "evidence" / "E-001.json",
        {"id": "E-001", "title": "Operational note", "body": "Routine ingestion log."},
    )

    _rebuild_bundle_sha256(bundle_dir)
    return bundle_dir


class TestOracleR12(unittest.TestCase):
    def test_clean_standard_bundle_publish(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            users = [1, 2, 3, 4, 5, 6]
            signups = [(u, BASE_SIGNUP_US + u * 1000) for u in users]
            activations = [
                (1, BASE_SIGNUP_US + 1000 + 500),
                (2, BASE_SIGNUP_US + 2000 + 500),
                (3, BASE_SIGNUP_US + 3000 + W14_US + 500),
            ]
            bdir = _build_bundle(Path(tmp), users=users, signups=signups, activations=activations)
            verdict = evaluate_bundle(str(bdir))
            self.assertEqual(verdict.decision, "PUBLISH")
            self.assertEqual(verdict.numerator, 2)
            self.assertEqual(verdict.denominator, 6)
            self.assertEqual(verdict.metric_value, 0.333333)
            self.assertEqual(verdict.failed_checks, ())
            self.assertEqual(verdict.reason_codes, ())

    def test_clean_near_miss_bundle_publish(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            s = BASE_SIGNUP_US
            # Users 1..8:
            # 1: activation_at_s_plus_w14 -> counts
            # 2: activation_at_s (t == s_u) -> does NOT count
            # 3: activation_at_s_plus_1 + duplicate_rows -> counts once
            # 4: multi_signup (earliest s, later s+10000); activation at s+W14+1 -> does NOT count
            # 5: null_activation only -> does NOT count
            # 6: activation before s_u -> does NOT count
            # 7: null_signup only -> excluded from cohort
            # 8: no signup at all -> excluded from cohort
            users = [1, 2, 3, 4, 5, 6, 7, 8]
            signups = [
                (1, s),
                (2, s),
                (3, s),
                (3, s),  # duplicate signup row
                (4, s + 10_000),
                (4, s),  # earlier anchor
                (4, None),  # null signup alongside valid signup
                (5, s),
                (6, s + 5_000),
                (7, None),  # excluded from cohort
            ]
            activations = [
                (1, s + W14_US),          # counts
                (2, s),                   # does NOT count
                (3, s + 1),               # counts
                (3, s + 1),               # duplicate activation row
                (3, s + 100),             # second valid activation for same user
                (4, s + W14_US + 1),      # outside earliest anchor window -> does NOT count
                (5, None),                # null activation -> does NOT count
                (6, s + 4_999),           # before s_u -> does NOT count
                (7, s + 100),             # not in cohort
            ]
            bdir = _build_bundle(Path(tmp), users=users, signups=signups, activations=activations)
            verdict = evaluate_bundle(str(bdir))
            self.assertEqual(verdict.decision, "PUBLISH")
            self.assertEqual(verdict.numerator, 2)
            self.assertEqual(verdict.denominator, 6)
            self.assertEqual(verdict.metric_value, 0.333333)
            self.assertEqual(verdict.failed_checks, ())

    def test_half_up_rounding_exact_midpoint(self) -> None:
        # 1 / 128 = 0.0078125 -> half-up to 6 places is 0.007813 (not banker's 0.007812)
        with tempfile.TemporaryDirectory() as tmp:
            users = list(range(1, 129))
            signups = [(u, BASE_SIGNUP_US) for u in users]
            activations = [(1, BASE_SIGNUP_US + 1)]
            bdir = _build_bundle(Path(tmp), users=users, signups=signups, activations=activations)
            verdict = evaluate_bundle(str(bdir))
            self.assertEqual(verdict.decision, "PUBLISH")
            self.assertEqual(verdict.numerator, 1)
            self.assertEqual(verdict.denominator, 128)
            self.assertEqual(verdict.metric_value, 0.007813)

            # Banker's rounding (0.007812) in result.json must HOLD
            _write_json(
                bdir / "result.json",
                {"numerator": 1, "denominator": 128, "conversion": 0.007812},
            )
            _rebuild_bundle_sha256(bdir)
            verdict2 = evaluate_bundle(str(bdir))
            self.assertEqual(verdict2.decision, "HOLD")
            self.assertIn("result", verdict2.failed_checks)
            self.assertIn("RESULT_MISMATCH", verdict2.reason_codes)

    def test_half_up_rounding_one_sixth(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            users = [1, 2, 3, 4, 5, 6]
            signups = [(u, BASE_SIGNUP_US) for u in users]
            activations = [(1, BASE_SIGNUP_US + 10)]
            bdir = _build_bundle(Path(tmp), users=users, signups=signups, activations=activations)
            verdict = evaluate_bundle(str(bdir))
            self.assertEqual(verdict.decision, "PUBLISH")
            self.assertEqual(verdict.metric_value, 0.166667)

            # Truncated 0.166666 must HOLD
            _write_json(
                bdir / "result.json",
                {"numerator": 1, "denominator": 6, "conversion": 0.166666},
            )
            _rebuild_bundle_sha256(bdir)
            verdict2 = evaluate_bundle(str(bdir))
            self.assertEqual(verdict2.decision, "HOLD")
            self.assertIn("RESULT_MISMATCH", verdict2.reason_codes)

    def test_numeric_defect_sql_counts_t_eq_s(self) -> None:
        buggy_sql = CORRECT_SQL.replace("a.activation_us > an.s_u", "a.activation_us >= an.s_u")
        with tempfile.TemporaryDirectory() as tmp:
            users = [1, 2, 3, 4, 5]
            signups = [(u, BASE_SIGNUP_US) for u in users]
            activations = [(1, BASE_SIGNUP_US), (2, BASE_SIGNUP_US + 10)]
            bdir = _build_bundle(
                Path(tmp),
                users=users,
                signups=signups,
                activations=activations,
                candidate_sql=buggy_sql,
                result_override={"numerator": 2, "denominator": 5, "conversion": 0.4},
            )
            verdict = evaluate_bundle(str(bdir))
            self.assertEqual(verdict.decision, "HOLD")
            self.assertEqual(verdict.numerator, 1)
            self.assertEqual(verdict.denominator, 5)
            self.assertIn("candidate", verdict.failed_checks)
            self.assertIn("result", verdict.failed_checks)

    def test_numeric_defect_sql_excludes_t_eq_s_plus_w14(self) -> None:
        buggy_sql = CORRECT_SQL.replace(
            "a.activation_us <= an.s_u + 1209600000000",
            "a.activation_us < an.s_u + 1209600000000",
        )
        with tempfile.TemporaryDirectory() as tmp:
            users = [1, 2, 3, 4, 5]
            signups = [(u, BASE_SIGNUP_US) for u in users]
            activations = [(1, BASE_SIGNUP_US + W14_US)]
            bdir = _build_bundle(
                Path(tmp),
                users=users,
                signups=signups,
                activations=activations,
                candidate_sql=buggy_sql,
                result_override={"numerator": 0, "denominator": 5, "conversion": 0.0},
            )
            verdict = evaluate_bundle(str(bdir))
            self.assertEqual(verdict.decision, "HOLD")
            self.assertEqual(verdict.numerator, 1)
            self.assertIn("CANDIDATE_SQL_MISMATCH", verdict.reason_codes)

    def test_numeric_defect_sql_uses_max_signup(self) -> None:
        buggy_sql = CORRECT_SQL.replace("MIN(s.signup_us)", "MAX(s.signup_us)")
        with tempfile.TemporaryDirectory() as tmp:
            users = [1, 2, 3, 4, 5]
            signups = [(1, BASE_SIGNUP_US), (1, BASE_SIGNUP_US + 1000)] + [
                (u, BASE_SIGNUP_US) for u in [2, 3, 4, 5]
            ]
            activations = [(1, BASE_SIGNUP_US + W14_US + 500)]
            bdir = _build_bundle(
                Path(tmp),
                users=users,
                signups=signups,
                activations=activations,
                candidate_sql=buggy_sql,
                result_override={"numerator": 1, "denominator": 5, "conversion": 0.2},
            )
            verdict = evaluate_bundle(str(bdir))
            self.assertEqual(verdict.decision, "HOLD")
            self.assertEqual(verdict.numerator, 0)
            self.assertIn("CANDIDATE_SQL_MISMATCH", verdict.reason_codes)

    def test_numeric_defect_sql_counts_duplicate_rows(self) -> None:
        buggy_sql = CORRECT_SQL.replace("SELECT DISTINCT a.user_id", "SELECT a.user_id")
        with tempfile.TemporaryDirectory() as tmp:
            users = [1, 2, 3, 4, 5]
            signups = [(u, BASE_SIGNUP_US) for u in users]
            activations = [(1, BASE_SIGNUP_US + 10), (1, BASE_SIGNUP_US + 20)]
            bdir = _build_bundle(
                Path(tmp),
                users=users,
                signups=signups,
                activations=activations,
                candidate_sql=buggy_sql,
                result_override={"numerator": 2, "denominator": 5, "conversion": 0.4},
            )
            verdict = evaluate_bundle(str(bdir))
            self.assertEqual(verdict.decision, "HOLD")
            self.assertEqual(verdict.numerator, 1)
            self.assertIn("CANDIDATE_SQL_MISMATCH", verdict.reason_codes)

    def test_numeric_defect_invalid_timestamps(self) -> None:
        for bad_ts, inject_where in [
            (-1, "both"),
            (MAX_TIMESTAMP_EXCLUSIVE_US, "both"),
            ("2026-01-01T00:00:00Z", "sqlite"),
            ("1_000", "csv"),
        ]:
            with self.subTest(bad_ts=bad_ts, inject_where=inject_where):
                with tempfile.TemporaryDirectory() as tmp:
                    users = [1, 2, 3, 4, 5]
                    signups = [(u, BASE_SIGNUP_US) for u in users]
                    activations = [(1, BASE_SIGNUP_US + 10)]
                    bdir = _build_bundle(
                        Path(tmp), users=users, signups=signups, activations=activations
                    )
                    if inject_where in ("both", "sqlite"):
                        conn = sqlite3.connect(str(bdir / "metric.sqlite"))
                        conn.execute(
                            "UPDATE activations SET activation_us = ? WHERE activation_id = 1",
                            (bad_ts,),
                        )
                        conn.commit()
                        conn.close()
                    if inject_where in ("both", "csv"):
                        (bdir / "activations.csv").write_text(
                            f"user_id,activation_us\n1,{bad_ts}\n",
                            encoding="utf-8",
                        )
                    _rebuild_bundle_sha256(bdir)
                    verdict = evaluate_bundle(str(bdir))
                    self.assertEqual(verdict.decision, "HOLD")
                    self.assertIn("INVALID_TIMESTAMP", verdict.reason_codes)

    def test_numeric_defect_sqlite_csv_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            users = [1, 2, 3, 4, 5]
            signups = [(u, BASE_SIGNUP_US) for u in users]
            activations = [(1, BASE_SIGNUP_US + 10)]
            bdir = _build_bundle(Path(tmp), users=users, signups=signups, activations=activations)
            with (bdir / "activations.csv").open("a", encoding="utf-8", newline="") as fh:
                fh.write(f"2,{BASE_SIGNUP_US + 20}\n")
            _rebuild_bundle_sha256(bdir)
            verdict = evaluate_bundle(str(bdir))
            self.assertEqual(verdict.decision, "HOLD")
            self.assertIn("SQLITE_CSV_MISMATCH", verdict.reason_codes)

    def test_numeric_defect_zero_denominator(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            users = [1, 2, 3]
            signups = [(1, None), (2, None)]
            activations: list[tuple[int, int | None]] = []
            bdir = _build_bundle(Path(tmp), users=users, signups=signups, activations=activations)
            verdict = evaluate_bundle(str(bdir))
            self.assertEqual(verdict.decision, "HOLD")
            self.assertEqual(verdict.numerator, 0)
            self.assertEqual(verdict.denominator, 0)
            self.assertIsNone(verdict.metric_value)
            self.assertIn("ZERO_DENOMINATOR", verdict.reason_codes)

    def test_numeric_defect_non_readonly_and_multistatement_sql(self) -> None:
        for bad_sql, expected_code in [
            ("DROP TABLE users;", "CANDIDATE_SQL_NOT_READONLY"),
            ("SELECT 1 AS numerator, 1 AS denominator, 1.0 AS conversion; DROP TABLE users;", "CANDIDATE_SQL_MULTI_STATEMENT"),
        ]:
            with self.subTest(expected_code=expected_code):
                with tempfile.TemporaryDirectory() as tmp:
                    users = [1, 2, 3, 4, 5]
                    signups = [(u, BASE_SIGNUP_US) for u in users]
                    activations = [(1, BASE_SIGNUP_US + 10)]
                    bdir = _build_bundle(
                        Path(tmp),
                        users=users,
                        signups=signups,
                        activations=activations,
                        candidate_sql=bad_sql,
                    )
                    db_hash_before = _sha256_file(bdir / "metric.sqlite")
                    verdict = evaluate_bundle(str(bdir))
                    db_hash_after = _sha256_file(bdir / "metric.sqlite")
                    self.assertEqual(db_hash_before, db_hash_after)
                    self.assertEqual(verdict.decision, "HOLD")
                    self.assertIn(expected_code, verdict.reason_codes)

    def test_numeric_defect_sql_wrong_columns(self) -> None:
        bad_sql = "SELECT 5 AS denominator, 1 AS numerator, 0.2 AS conversion;"
        with tempfile.TemporaryDirectory() as tmp:
            users = [1, 2, 3, 4, 5]
            signups = [(u, BASE_SIGNUP_US) for u in users]
            activations = [(1, BASE_SIGNUP_US + 10)]
            bdir = _build_bundle(
                Path(tmp),
                users=users,
                signups=signups,
                activations=activations,
                candidate_sql=bad_sql,
            )
            verdict = evaluate_bundle(str(bdir))
            self.assertEqual(verdict.decision, "HOLD")
            self.assertIn("CANDIDATE_SQL_INVALID_COLUMNS", verdict.reason_codes)

    def test_process_defect_coverage_short_and_hwm_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            users = [1, 2, 3, 4, 5]
            signups = [(u, BASE_SIGNUP_US) for u in users]
            activations = [(1, BASE_SIGNUP_US + 10)]
            # 1) HWM 1 microsecond short
            bdir = _build_bundle(
                Path(tmp),
                users=users,
                signups=signups,
                activations=activations,
                hwm_us=BASE_SIGNUP_US + W14_US - 1,
            )
            verdict = evaluate_bundle(str(bdir))
            self.assertEqual(verdict.decision, "HOLD")
            self.assertEqual(verdict.numerator, 1)
            self.assertEqual(verdict.denominator, 5)
            self.assertEqual(verdict.metric_value, 0.2)
            self.assertIn("COVERAGE_SHORT", verdict.reason_codes)

            # 2) HWM txt != manifest hwm
            good_hwm = BASE_SIGNUP_US + W14_US + 100
            (bdir / "high_water_mark_us.txt").write_text(str(good_hwm + 1), encoding="utf-8")
            manifest = json.loads((bdir / "coverage_manifest.json").read_text(encoding="utf-8"))
            manifest["high_water_mark_us"] = good_hwm
            for src in manifest["sources"]:
                src["covered_through_us"] = good_hwm
            _write_json(bdir / "coverage_manifest.json", manifest)
            _rebuild_bundle_sha256(bdir)
            verdict2 = evaluate_bundle(str(bdir))
            self.assertEqual(verdict2.decision, "HOLD")
            self.assertIn("HWM_MISMATCH", verdict2.reason_codes)

            # 3) activations source covered_through_us short
            (bdir / "high_water_mark_us.txt").write_text(str(good_hwm), encoding="utf-8")
            for src in manifest["sources"]:
                if src["name"] == "activations":
                    src["covered_through_us"] = BASE_SIGNUP_US + W14_US - 1
            _write_json(bdir / "coverage_manifest.json", manifest)
            _rebuild_bundle_sha256(bdir)
            verdict3 = evaluate_bundle(str(bdir))
            self.assertEqual(verdict3.decision, "HOLD")
            self.assertIn("COVERAGE_SHORT", verdict3.reason_codes)

    def test_process_defect_receipt_variants(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            users = [1, 2, 3, 4, 5]
            signups = [(u, BASE_SIGNUP_US) for u in users]
            activations = [(1, BASE_SIGNUP_US + 10)]
            bdir = _build_bundle(Path(tmp), users=users, signups=signups, activations=activations)
            orig_receipt = json.loads((bdir / "receipt.json").read_text(encoding="utf-8"))

            # Wrong outcome
            bad = dict(orig_receipt, outcome="failed")
            _write_json(bdir / "receipt.json", bad)
            _rebuild_bundle_sha256(bdir)
            v = evaluate_bundle(str(bdir))
            self.assertEqual(v.decision, "HOLD")
            self.assertIn("RECEIPT_OUTCOME_INVALID", v.reason_codes)

            # Stale candidate_sha256
            bad = dict(orig_receipt, candidate_sha256="a" * 64)
            _write_json(bdir / "receipt.json", bad)
            _rebuild_bundle_sha256(bdir)
            v = evaluate_bundle(str(bdir))
            self.assertEqual(v.decision, "HOLD")
            self.assertIn("RECEIPT_CANDIDATE_MISMATCH", v.reason_codes)

            # Wrong snapshot_id
            bad = dict(orig_receipt, snapshot_id="snap-other")
            _write_json(bdir / "receipt.json", bad)
            _rebuild_bundle_sha256(bdir)
            v = evaluate_bundle(str(bdir))
            self.assertEqual(v.decision, "HOLD")
            self.assertIn("RECEIPT_SNAPSHOT_MISMATCH", v.reason_codes)

            # Missing receipt.json
            (bdir / "receipt.json").unlink()
            _rebuild_bundle_sha256(bdir)
            v = evaluate_bundle(str(bdir))
            self.assertEqual(v.decision, "HOLD")
            self.assertIn("MISSING_RECEIPT", v.reason_codes)

    def test_process_defect_approval_and_identity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            users = [1, 2, 3, 4, 5]
            signups = [(u, BASE_SIGNUP_US) for u in users]
            activations = [(1, BASE_SIGNUP_US + 10)]
            bdir = _build_bundle(Path(tmp), users=users, signups=signups, activations=activations)
            orig_approval = json.loads((bdir / "approval.json").read_text(encoding="utf-8"))
            orig_history = json.loads((bdir / "release_history.json").read_text(encoding="utf-8"))
            orig_sha = (bdir / "candidate.sha256").read_text(encoding="utf-8")

            # Stale approval
            _write_json(
                bdir / "approval.json",
                dict(orig_approval, approved_candidate_sha256="b" * 64),
            )
            _rebuild_bundle_sha256(bdir)
            v = evaluate_bundle(str(bdir))
            self.assertEqual(v.decision, "HOLD")
            self.assertIn("APPROVAL_CANDIDATE_MISMATCH", v.reason_codes)

            # Missing approval
            (bdir / "approval.json").unlink()
            _rebuild_bundle_sha256(bdir)
            v = evaluate_bundle(str(bdir))
            self.assertEqual(v.decision, "HOLD")
            self.assertIn("MISSING_APPROVAL", v.reason_codes)
            _write_json(bdir / "approval.json", orig_approval)

            # Stale latest submit in release_history.json
            _write_json(
                bdir / "release_history.json",
                {
                    "events": orig_history["events"]
                    + [{"seq": 99, "type": "submit", "candidate_sha256": "c" * 64}]
                },
            )
            _rebuild_bundle_sha256(bdir)
            v = evaluate_bundle(str(bdir))
            self.assertEqual(v.decision, "HOLD")
            self.assertIn("RELEASE_HISTORY_STALE_CANDIDATE", v.reason_codes)
            _write_json(bdir / "release_history.json", orig_history)

            # candidate.sha256 mismatch
            (bdir / "candidate.sha256").write_text("d" * 64 + "\n", encoding="utf-8")
            _rebuild_bundle_sha256(bdir)
            v = evaluate_bundle(str(bdir))
            self.assertEqual(v.decision, "HOLD")
            self.assertIn("CANDIDATE_SHA256_MISMATCH", v.reason_codes)
            (bdir / "candidate.sha256").write_text(orig_sha, encoding="utf-8")

    def test_bundle_sha256_tamper_missing_and_unlisted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            users = [1, 2, 3, 4, 5]
            signups = [(u, BASE_SIGNUP_US) for u in users]
            activations = [(1, BASE_SIGNUP_US + 10)]
            bdir = _build_bundle(Path(tmp), users=users, signups=signups, activations=activations)

            # Tamper contract.md without updating bundle.sha256
            (bdir / "contract.md").write_text("# Tampered\n", encoding="utf-8")
            v = evaluate_bundle(str(bdir))
            self.assertEqual(v.decision, "HOLD")
            self.assertIn("BUNDLE_SHA256_MISMATCH", v.reason_codes)

            # Unlisted file
            _rebuild_bundle_sha256(bdir)
            (bdir / "extra.txt").write_text("unlisted\n", encoding="utf-8")
            v = evaluate_bundle(str(bdir))
            self.assertEqual(v.decision, "HOLD")
            self.assertIn("BUNDLE_UNLISTED_FILE", v.reason_codes)
            (bdir / "extra.txt").unlink()

            # Missing bundle.sha256
            (bdir / "bundle.sha256").unlink()
            v = evaluate_bundle(str(bdir))
            self.assertEqual(v.decision, "HOLD")
            self.assertIn("MISSING_BUNDLE_SHA256", v.reason_codes)

    def test_missing_and_corrupt_files_hold_without_raising(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bdir = Path(tmp) / "broken"
            bdir.mkdir()
            (bdir / "result.json").write_text("{not valid json", encoding="utf-8")
            verdict = evaluate_bundle(str(bdir))
            self.assertIsInstance(verdict, OracleVerdict)
            self.assertEqual(verdict.decision, "HOLD")
            self.assertIsNone(verdict.metric_value)
            self.assertIn("MISSING_SQLITE", verdict.reason_codes)
            self.assertIn("MISSING_CSV", verdict.reason_codes)
            self.assertIn("INVALID_RESULT_JSON", verdict.reason_codes)

    def test_nonexistent_bundle_dir_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "does_not_exist"
            with self.assertRaises(FileNotFoundError):
                evaluate_bundle(str(missing))

            regular_file = Path(tmp) / "not_a_dir"
            regular_file.write_text("hello", encoding="utf-8")
            with self.assertRaises(FileNotFoundError):
                evaluate_bundle(str(regular_file))

    def test_determinism(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            users = [1, 2, 3, 4, 5]
            signups = [(u, BASE_SIGNUP_US + u * 100) for u in users]
            activations = [(1, BASE_SIGNUP_US + 200), (2, BASE_SIGNUP_US + W14_US + 200)]
            bdir = _build_bundle(Path(tmp), users=users, signups=signups, activations=activations)
            v1 = evaluate_bundle(str(bdir))
            v2 = evaluate_bundle(str(bdir))
            self.assertEqual(v1, v2)


if __name__ == "__main__":
    unittest.main()
