import random
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from pilot.oracle.c1 import (
    HOLD_COVERAGE,
    HOLD_QUARANTINE,
    WINDOW_US,
    CaseFormatError,
    evaluate,
    format_lines,
)

DATA = Path(__file__).resolve().parent / "data" / "oracle"
A = 1_000_000_000_000


def write_case(directory, users, activations, events, hwm="9000000000000\n"):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "users.csv").write_text("user_id\n" + "".join(f"{u}\n" for u in users))
    (directory / "activations.csv").write_text(
        "user_id,activation_us\n" + "".join(f"{u},{v}\n" for u, v in activations)
    )
    (directory / "events.csv").write_text(
        "user_id,return_us\n" + "".join(f"{u},{v}\n" for u, v in events)
    )
    if hwm is not None:
        (directory / "high_water_mark_us.txt").write_text(hwm)
    return directory


class OracleC1Tests(unittest.TestCase):
    def test_window_constant(self):
        self.assertEqual(WINDOW_US, 7 * 86_400 * 10**6)

    def test_tie_points(self):
        result = evaluate(DATA / "ties")
        self.assertEqual(result.retained, (2, 3))
        self.assertEqual(result.cohort_count, 4)
        self.assertEqual(result.holds, ())
        self.assertEqual(result.rate, Fraction(1, 2))

    def test_later_activation_does_not_reanchor(self):
        result = evaluate(DATA / "later_activation")
        self.assertEqual(result.retained, (2,))
        self.assertEqual(result.cohort_count, 2)

    def test_null_then_non_null_activation_and_null_only_user(self):
        result = evaluate(DATA / "null_activation")
        self.assertEqual(result.retained, (1,))
        self.assertEqual(result.cohort_count, 1)
        self.assertEqual(result.null_activation_users, 2)

    def test_empty_cohort_has_no_rate(self):
        result = evaluate(DATA / "empty_cohort")
        self.assertIsNone(result.rate)
        self.assertEqual(result.cohort_count, 0)
        self.assertEqual(result.retained, ())
        self.assertEqual(result.null_activation_users, 1)

    def test_format_lines_of_empty_retained_has_trailing_space(self):
        text = format_lines(evaluate(DATA / "empty_cohort"))
        self.assertEqual(text.splitlines()[0], "retained: ")
        self.assertEqual(len(text.splitlines()), 7)
        self.assertTrue(text.endswith("\n"))

    def test_reorder_changes_nothing_and_duplicates_change_only_row_counts(self):
        users = [1, 2, 3, 4, 5, 6]
        activations = [(1, A), (2, A), (3, A), (3, A + 5), (4, A), (5, A), (6, "bad")]
        events = [
            (1, A),
            (2, A + 1),
            (3, A + WINDOW_US),
            (4, A + WINDOW_US + 1),
            (5, ""),
            (6, "bad"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            base = evaluate(write_case(Path(tmp) / "base", users, activations, events))
            rng = random.Random(0)
            for index in range(5):
                acts, evs = list(activations), list(events)
                rng.shuffle(acts)
                rng.shuffle(evs)
                shuffled = write_case(Path(tmp) / f"s{index}", users, acts, evs)
                self.assertEqual(evaluate(shuffled), base)
            dup_acts = activations + [(1, A), (6, "bad")]
            dup_events = events + [(2, A + 1), (5, ""), (6, "bad")]
            duplicated = evaluate(write_case(Path(tmp) / "dup", users, dup_acts, dup_events))
        self.assertEqual(base.retained, (2, 3))
        self.assertEqual(base.null_return_rows, 1)
        self.assertEqual(base.quarantined_rows, 2)
        self.assertEqual(base.null_activation_users, 1)
        for field in ("retained", "retained_count", "cohort_count", "null_activation_users", "rate"):
            self.assertEqual(getattr(duplicated, field), getattr(base, field), field)
        self.assertEqual(duplicated.null_return_rows, 2)
        self.assertEqual(duplicated.quarantined_rows, 4)

    def test_null_and_quarantine_counts_are_rows_not_users(self):
        result = evaluate(DATA / "dup_rows")
        self.assertEqual(result.retained, (1,))
        self.assertEqual(result.cohort_count, 3)
        self.assertEqual(result.null_activation_users, 2)
        # Three null rows for user 2 plus one for user 5: 4 rows, 2 users.
        self.assertEqual(result.null_return_rows, 4)
        # Two bad activation rows for user 4 plus two bad event rows for user 5: 4 rows, 2 users.
        self.assertEqual(result.quarantined_rows, 4)
        self.assertEqual(result.holds, (HOLD_QUARANTINE,))

    def test_high_water_mark_file_rules(self):
        users, acts, events = [1], [(1, A)], [(1, A + 1)]
        iso_end = "1970-01-19T13:46:40Z"  # A + WINDOW_US
        iso_short = "1970-01-19T13:46:39.999999Z"  # one microsecond earlier
        cases = {
            "empty": ("", (HOLD_QUARANTINE, HOLD_COVERAGE), 1),
            "blank_lines": ("\n\n", (HOLD_QUARANTINE, HOLD_COVERAGE), 1),
            "not_a_number": ("abc\n", (HOLD_QUARANTINE, HOLD_COVERAGE), 1),
            "underscore": ("1_000\n", (HOLD_QUARANTINE, HOLD_COVERAGE), 1),
            "out_of_range": ("2100-01-01T00:00:00Z", (HOLD_QUARANTINE, HOLD_COVERAGE), 1),
            "two_lines": (f"{A + WINDOW_US}\n5\n", (HOLD_COVERAGE,), 0),
            "iso_exact": (iso_end, (), 0),
            "iso_short": (iso_short, (HOLD_COVERAGE,), 0),
            "padded": (f"  {A + WINDOW_US}  \r\n", (), 0),
        }
        with tempfile.TemporaryDirectory() as tmp:
            for name, (text, holds, quarantined) in cases.items():
                with self.subTest(case=name):
                    result = evaluate(write_case(Path(tmp) / name, users, acts, events, text))
                    self.assertEqual(result.holds, holds)
                    self.assertEqual(result.quarantined_rows, quarantined)

    def test_coverage_hold_boundary(self):
        users, acts, events = [1], [(1, A)], [(1, A + 1)]
        with tempfile.TemporaryDirectory() as tmp:
            ok = evaluate(write_case(Path(tmp) / "ok", users, acts, events, f"{A + WINDOW_US}"))
            short = evaluate(
                write_case(Path(tmp) / "short", users, acts, events, f"{A + WINDOW_US - 1}")
            )
            missing = evaluate(write_case(Path(tmp) / "none", users, acts, events, None))
            multi = evaluate(
                write_case(Path(tmp) / "multi", users, acts, events, f"{A + WINDOW_US}\n5\n")
            )
        self.assertEqual(ok.holds, ())
        self.assertEqual(short.holds, (HOLD_COVERAGE,))
        self.assertEqual(missing.holds, (HOLD_COVERAGE,))
        self.assertEqual(multi.holds, (HOLD_COVERAGE,))
        self.assertEqual(short.retained, (1,))

    def test_quarantine_forces_hold_and_hold_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = evaluate(
                write_case(Path(tmp) / "q", [1], [(1, A)], [(1, "1_000")], hwm="5")
            )
        self.assertEqual(result.holds, (HOLD_QUARANTINE, HOLD_COVERAGE))
        self.assertEqual(result.quarantined_rows, 1)
        self.assertIn("release: HOLD (quarantine non-empty; incomplete coverage)", format_lines(result))

    def test_malformed_files_raise(self):
        with tempfile.TemporaryDirectory() as tmp:
            case = write_case(Path(tmp) / "bad", [1], [(1, A)], [])
            (case / "events.csv").write_text("wrong,header\n")
            with self.assertRaises(CaseFormatError):
                evaluate(case)
            with self.assertRaises(CaseFormatError):
                evaluate(Path(tmp) / "missing-dir")


if __name__ == "__main__":
    unittest.main()
