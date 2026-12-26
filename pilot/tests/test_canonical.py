import math
import unittest

from pilot.canonical import canonical_bytes, sha256_bytes, sha256_hex


class CanonicalTests(unittest.TestCase):
    def test_key_order_does_not_matter(self):
        self.assertEqual(sha256_hex({"b": 1, "a": [1, 2]}), sha256_hex({"a": [1, 2], "b": 1}))

    def test_exact_bytes(self):
        self.assertEqual(canonical_bytes({"b": 1, "a": "é"}), '{"a":"é","b":1}'.encode("utf-8"))

    def test_known_digest(self):
        self.assertEqual(sha256_hex({}), sha256_bytes(b"{}"))
        self.assertEqual(
            sha256_bytes(b"{}"),
            "44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a",
        )

    def test_nan_refused(self):
        with self.assertRaises(ValueError):
            canonical_bytes({"x": math.nan})


if __name__ == "__main__":
    unittest.main()
