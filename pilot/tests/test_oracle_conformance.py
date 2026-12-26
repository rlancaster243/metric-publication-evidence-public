import re
import unittest
from pathlib import Path

from pilot.oracle.c1 import evaluate, format_lines

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "fixtures"
CONFORMANCE = ROOT / "pilot" / "oracle" / "CONFORMANCE.md"
KNOWN = {
    "boundary",
    "completeness",
    "hwm_multiline",
    "missing_hwm",
    "timestamp_forms",
    "underscore",
}


def listed_disagreements() -> set[str]:
    text = CONFORMANCE.read_text(encoding="utf-8")
    return set(re.findall(r"^- fixture: (\S+)\s*$", text, flags=re.MULTILINE))


class ConformanceTests(unittest.TestCase):
    def test_fixtures_present(self):
        names = {path.name for path in FIXTURES.iterdir() if path.is_dir()}
        self.assertTrue(KNOWN <= names)

    def test_oracle_matches_fixtures_except_listed(self):
        listed = listed_disagreements()
        mismatching = set()
        for directory in sorted(path for path in FIXTURES.iterdir() if path.is_dir()):
            expected = (directory / "expected.txt").read_text(encoding="utf-8")
            if format_lines(evaluate(directory)) != expected:
                mismatching.add(directory.name)
        self.assertEqual(
            mismatching,
            listed,
            "CONFORMANCE.md must list exactly the mismatching fixtures",
        )

    def test_hand_made_cases_match_their_expected_files(self):
        data = ROOT / "pilot" / "tests" / "data" / "oracle"
        for directory in sorted(path for path in data.iterdir() if path.is_dir()):
            with self.subTest(case=directory.name):
                expected = (directory / "expected.txt").read_text(encoding="utf-8")
                self.assertEqual(format_lines(evaluate(directory)), expected)


if __name__ == "__main__":
    unittest.main()
