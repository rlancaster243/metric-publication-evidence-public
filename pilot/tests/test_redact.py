import unittest

from pilot.models.redact import KEY_ENV_NAMES, REDACTED, Redactor, redact, redact_obj
from pilot.tests import netguard

FAKE_SK = "sk-test" + "A1" * 12
FAKE_AIZA = "AIza" + "x_-9" * 8


def setUpModule():
    netguard.block()


class RedactTests(unittest.TestCase):
    def test_key_patterns_redacted(self):
        out = redact(f"a {FAKE_SK} b {FAKE_AIZA} c")
        self.assertNotIn(FAKE_SK, out)
        self.assertNotIn(FAKE_AIZA, out)
        self.assertEqual(out.count(REDACTED), 2)

    def test_literal_secret_values_redacted(self):
        secret = "plain-secret-without-a-pattern"
        self.assertEqual(redact(f"x{secret}y", [secret]), f"x{REDACTED}y")

    def test_longest_literal_first(self):
        out = redact("abcdefgh", ["abcd", "abcdefgh"])
        self.assertEqual(out, REDACTED)

    def test_short_or_empty_literals_ignored(self):
        self.assertEqual(redact("hello", ["", "he", None]), "hello")

    def test_short_key_shapes_not_redacted(self):
        self.assertEqual(redact("sk-short and AIzaShort"), "sk-short and AIzaShort")

    def test_redactor_and_nested_objects(self):
        r = Redactor(["lit-secret-1"])
        r.add("lit-secret-2")
        self.assertEqual(r("lit-secret-1/lit-secret-2"), f"{REDACTED}/{REDACTED}")
        obj = {"a": [FAKE_SK, {"b": "lit-secret-1"}], FAKE_AIZA: 3, "n": 5}
        out = r.obj(obj)
        self.assertEqual(out, {"a": [REDACTED, {"b": REDACTED}], REDACTED: 3, "n": 5})
        self.assertEqual(redact_obj(("x", FAKE_SK)), ["x", REDACTED])

    def test_env_names_are_names_only(self):
        self.assertEqual(KEY_ENV_NAMES, ("DEEPSEEK_API_KEY", "GEMINI_API_KEY"))


if __name__ == "__main__":
    unittest.main()
