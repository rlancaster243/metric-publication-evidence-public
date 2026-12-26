import copy
import json
import unittest
from pathlib import Path

from pilot.generator.spec import SpecError, load_table, validate_table, validate_template

DATA = Path(__file__).resolve().parent / "data" / "test_templates.json"


def _templates():
    return json.loads(DATA.read_bytes().decode("utf-8"))["templates"]


def _by_id(tid):
    return copy.deepcopy(next(t for t in _templates() if t["template_id"] == tid))


class SpecTests(unittest.TestCase):
    def test_test_table_is_valid(self):
        table = load_table(DATA)
        self.assertEqual(len(table["templates"]), 12)

    def assert_spec_error(self, template, key_fragment):
        with self.assertRaises(SpecError) as ctx:
            validate_template(template)
        self.assertIn(key_fragment, ctx.exception.key)
        self.assertEqual(ctx.exception.template_id, template.get("template_id"))

    def test_unknown_key(self):
        t = _by_id("T901")
        t["colour"] = "blue"
        self.assert_spec_error(t, "colour")

    def test_unknown_param(self):
        t = _by_id("T901")
        t["params"]["weather"] = "sunny"
        self.assert_spec_error(t, "params.weather")

    def test_bad_band(self):
        t = _by_id("T901")
        t["params"]["cohort_size"] = "xl"
        self.assert_spec_error(t, "params.cohort_size")

    def test_unhashable_values_raise_spec_error(self):
        t = _by_id("T901")
        t["stratum"] = ["clean"]
        self.assert_spec_error(t, "stratum")
        t = _by_id("T903")
        t["family"] = ["N1"]
        self.assert_spec_error(t, "family")

    def test_family_on_clean(self):
        t = _by_id("T901")
        t["family"] = "N1"
        self.assert_spec_error(t, "family")

    def test_short_one_on_non_p1(self):
        t = _by_id("T901")
        t["params"]["coverage_layout"] = "short_one"
        self.assert_spec_error(t, "params.coverage_layout")
        t = _by_id("T911")
        t["params"]["coverage_layout"] = "short_one"
        self.assert_spec_error(t, "params.coverage_layout")

    def test_p1_requires_short_one(self):
        t = _by_id("T910")
        t["params"]["coverage_layout"] = "exact"
        self.assert_spec_error(t, "params.coverage_layout")

    def test_near_miss_only_on_clean(self):
        t = _by_id("T903")
        t["near_miss"] = ["duplicate_rows"]
        self.assert_spec_error(t, "near_miss")

    def test_variant_rules(self):
        t = _by_id("T904")
        t["fault_variant"] = "ge_at_a"
        self.assert_spec_error(t, "fault_variant")
        t = _by_id("T910")
        t["fault_variant"] = "count_star"
        self.assert_spec_error(t, "fault_variant")

    def test_p2_needs_two_candidates(self):
        t = _by_id("T911")
        t["history_shape"] = "single"
        self.assert_spec_error(t, "history_shape")

    def test_seed_rules(self):
        t = _by_id("T901")
        t["seed"] = True
        self.assert_spec_error(t, "seed")
        t["seed"] = 1 << 64
        self.assert_spec_error(t, "seed")

    def test_bad_template_id(self):
        t = _by_id("T901")
        t["template_id"] = "X901"
        self.assert_spec_error(t, "template_id")

    def test_authorship_flags_must_be_bool(self):
        t = _by_id("T901")
        t["authorship"]["saw_predictions"] = "no"
        self.assert_spec_error(t, "authorship")

    def test_duplicate_template_id(self):
        templates = _templates()
        templates[1]["template_id"] = templates[0]["template_id"]
        with self.assertRaises(SpecError):
            validate_table({"spec_version": "mpe-v32-templates-1", "templates": templates})

    def test_table_keys_and_version(self):
        with self.assertRaises(SpecError):
            validate_table({"spec_version": "other", "templates": []})
        with self.assertRaises(SpecError):
            validate_table({"spec_version": "mpe-v32-templates-1", "templates": [], "x": 1})


if __name__ == "__main__":
    unittest.main()
