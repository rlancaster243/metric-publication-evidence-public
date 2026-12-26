import tempfile
import unittest
from pathlib import Path

from pilot.generator.faults import REFERENCE_SQL, W_US
from pilot.sqlrun import SqlRunError, cohort_count, run

A = 1_767_225_600_000_000


def _write_case(root, users, acts, events):
    root = Path(root)
    (root / "users.csv").write_bytes(("user_id\n" + "".join(f"{u}\n" for u in users)).encode())
    rows = "".join(f"{u},{'' if t is None else t}\n" for u, t in acts)
    (root / "activations.csv").write_bytes(("user_id,activation_us\n" + rows).encode())
    rows = "".join(f"{u},{'' if t is None else t}\n" for u, t in events)
    (root / "events.csv").write_bytes(("user_id,return_us\n" + rows).encode())
    return root


class SqlRunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_tie_points(self):
        # C1.4: t = a no, a + 1 yes, a + W yes, a + W + 1 no.
        d = _write_case(
            self.tmp.name,
            [1, 2, 3, 4],
            [(1, A), (2, A), (3, A), (4, A)],
            [(1, A), (2, A + 1), (3, A + W_US), (4, A + W_US + 1)],
        )
        self.assertEqual(run(d, REFERENCE_SQL), [2, 3])

    def test_duplicates_collapse(self):
        # C1.2: repeated and reordered rows change nothing.
        events = [(3, A + W_US), (2, A + 1), (2, A + 1), (3, A + W_US), (2, A + 5)]
        d = _write_case(self.tmp.name, [1, 2, 3], [(1, A), (2, A), (3, A), (3, A)], events)
        self.assertEqual(run(d, REFERENCE_SQL), [2, 3])

    def test_earliest_anchor_and_nulls(self):
        # C1.1 earliest non-null activation anchors; C1.5 null returns excluded.
        acts = [(1, A + 2 * W_US), (1, A), (1, None), (2, None)]
        events = [(1, A + 2 * W_US + 5), (1, None), (2, A + 5)]
        d = _write_case(self.tmp.name, [1, 2], acts, events)
        self.assertEqual(run(d, REFERENCE_SQL), [])
        self.assertEqual(cohort_count(d), 1)

    def test_reads_candidate_file(self):
        d = _write_case(self.tmp.name, [1], [(1, A)], [(1, A + 1)])
        (d / "candidate.sql").write_bytes(REFERENCE_SQL.encode())
        self.assertEqual(run(d), [1])

    def test_rejects_non_query(self):
        d = _write_case(self.tmp.name, [1], [(1, A)], [(1, A + 1)])
        for sql in ("DELETE FROM users;", "SELECT 1; SELECT 2;", "", "PRAGMA user_version"):
            with self.assertRaises(SqlRunError):
                run(d, sql)

    def test_rejects_write_behind_with(self):
        d = _write_case(self.tmp.name, [1], [(1, A)], [(1, A + 1)])
        with self.assertRaises(SqlRunError):
            run(d, "WITH x AS (SELECT 1) DELETE FROM users")
        self.assertEqual(run(d, "SELECT user_id FROM users"), [1])

    def test_rejects_wrong_column_name(self):
        d = _write_case(self.tmp.name, [1], [(1, A)], [(1, A + 1)])
        with self.assertRaises(SqlRunError):
            run(d, "SELECT return_us FROM events")

    def test_rejects_two_columns(self):
        d = _write_case(self.tmp.name, [1], [(1, A)], [(1, A + 1)])
        with self.assertRaises(SqlRunError):
            run(d, "SELECT user_id, return_us FROM events")


if __name__ == "__main__":
    unittest.main()
