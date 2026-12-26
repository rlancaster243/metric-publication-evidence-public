import unittest

from pilot.oracle.timestamps import MAX_US_EXCLUSIVE, Quarantined, parse_us

BASE = 1767225600000000  # 2026-01-01T00:00:00Z


class ParseUsTests(unittest.TestCase):
    def test_null(self):
        self.assertIsNone(parse_us(""))

    def test_accepted_forms(self):
        cases = {
            "1767225600000000": BASE,
            "0": 0,
            "2026-01-01T00:00:00Z": BASE,
            "2026-01-01T12:00:00+05:30": BASE + 23_400_000_000,
            "2026-01-01T12:00:00-05:00": BASE + 61_200_000_000,
            "2026-01-01T00:00:00.1Z": BASE + 100_000,
            "2026-01-01T00:00:00.12Z": BASE + 120_000,
            "2026-01-01T00:00:00.123Z": BASE + 123_000,
            "2026-01-01T00:00:00.1234Z": BASE + 123_400,
            "2026-01-01T00:00:00.12345Z": BASE + 123_450,
            "2026-01-01T00:00:00.123456Z": BASE + 123_456,
            "1970-01-01T00:00:00Z": 0,
            "2099-12-31T23:59:59.999999Z": MAX_US_EXCLUSIVE - 1,
            "2026-01-01T00:00:00+23:59": BASE - (23 * 3600 + 59 * 60) * 1_000_000,
            # Local dates one day outside [1970, 2100) whose UTC instant is in range
            # (formal review F9; Retention/Parse.lean daysFromEpoch agrees).
            "1969-12-31T23:00:00-02:00": 3_600_000_000,
            "2100-01-01T00:30:00+02:00": MAX_US_EXCLUSIVE - 5_400_000_000,
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(parse_us(text), expected)

    def test_quarantined_forms(self):
        cases = [
            "2026-01-08T00:00:00.0000001Z",  # 7 fraction digits
            "1_767_225_600_000_001",
            "1767225600_000001",
            "2026-01-01T25:61:61Z",
            "2026-01-01T00:00:00+99:99",
            "2026-01-01T00:00:00+24:00",
            "2026-01-01T00:00:00+05:60",
            "2100-01-01T00:00:00Z",
            "2099-12-31T23:00:00-01:00",  # exactly 2100-01-01T00:00:00Z
            "2100000000000000000",
            str(MAX_US_EXCLUSIVE),
            "-1",
            "+5",
            " 5",
            "5 ",
            "1969-12-31T23:59:59Z",
            "1970-01-01T00:00:00+01:00",  # before the epoch in UTC
            "2026-02-30T00:00:00Z",
            "2026-13-01T00:00:00Z",
            "2026-01-01T24:00:00Z",
            "2026-01-01T00:00:60Z",
            "0000-01-01T00:00:00Z",
            "2026-01-01T00:00:00",
            "2026-01-01 00:00:00Z",
            "2026-01-01t00:00:00z",
            "2026-01-01T00:00:00.Z",
            "2026-01-01T00:00:00+0530",
            "\u0661\u0662",
            "abc",
        ]
        for text in cases:
            with self.subTest(text=text):
                self.assertIsInstance(parse_us(text), Quarantined)

    def test_range_edges(self):
        self.assertEqual(parse_us(str(MAX_US_EXCLUSIVE - 1)), MAX_US_EXCLUSIVE - 1)
        self.assertEqual(
            parse_us("2100-01-01T00:00:00Z"), Quarantined("2100-01-01T00:00:00Z")
        )


if __name__ == "__main__":
    unittest.main()
