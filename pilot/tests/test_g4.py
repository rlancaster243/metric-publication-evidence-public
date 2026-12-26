import copy
import unittest

from pilot.canonical import sha256_hex
from pilot.g4 import G4Error, check
from pilot.generator.spec import PARAM_BANDS


def _clean_template(i, near_miss):
    d = [i % 3, (i // 3) % 3, (i // 9) % 3, (i // 27) % 3]
    parity = sum(d) % 3  # any two codewords differ in >= 2 positions
    return {
        "template_id": f"T{i:03d}",
        "seed": 1000 + i,
        "stratum": "clean",
        "family": None,
        "fault_variant": None,
        "near_miss": ["tie_at_a_excluded"] if near_miss else [],
        "params": {
            "cohort_size": PARAM_BANDS["cohort_size"][d[0]],
            "event_density": PARAM_BANDS["event_density"][d[1]],
            "multi_activation": PARAM_BANDS["multi_activation"][d[2]],
            "null_density": PARAM_BANDS["null_density"][d[3]],
            "input_offset_mix": PARAM_BANDS["input_offset_mix"][parity],
            "coverage_layout": "full_margin",
            "distractor_profile": "standard",
        },
        "history_shape": "single",
        "authorship": {"author": "test", "saw_arm_prompts": False, "saw_predictions": False},
    }


def _table(near_miss_count=15, clean_count=29):
    return {
        "spec_version": "mpe-v32-templates-1",
        "templates": [_clean_template(i, i < near_miss_count) for i in range(clean_count)],
    }


class G4Tests(unittest.TestCase):
    def test_passing_table(self):
        table = _table()
        report = check(table)
        self.assertTrue(report.pairwise_ok)
        self.assertGreaterEqual(report.min_distance, 2)
        self.assertEqual(report.failing_pairs, [])
        self.assertEqual(report.near_miss_count, 15)
        self.assertTrue(report.near_miss_ok)
        self.assertTrue(report.authorship_ok)
        self.assertEqual(report.table_sha256, sha256_hex(table))

    def test_distance_one_pair_fails(self):
        table = _table()
        t0, t1 = table["templates"][0], table["templates"][1]
        t1["params"] = copy.deepcopy(t0["params"])
        t1["params"]["distractor_profile"] = "heavy"
        report = check(table)
        self.assertFalse(report.pairwise_ok)
        self.assertEqual(report.min_distance, 1)
        self.assertIn(("T000", "T001", 1), report.failing_pairs)

    def test_fourteen_near_miss_fails(self):
        report = check(_table(near_miss_count=14))
        self.assertEqual(report.near_miss_count, 14)
        self.assertFalse(report.near_miss_ok)

    def test_authorship_flag_fails(self):
        for flag in ("saw_arm_prompts", "saw_predictions"):
            table = _table()
            table["templates"][5]["authorship"][flag] = True
            self.assertFalse(check(table).authorship_ok)

    def test_design_p_one_of_two_near_miss_passes(self):
        report = check(_table(near_miss_count=1, clean_count=2))
        self.assertEqual(report.near_miss_count, 1)
        self.assertTrue(report.near_miss_ok)

    def test_design_p_zero_of_two_near_miss_fails(self):
        report = check(_table(near_miss_count=0, clean_count=2))
        self.assertEqual(report.near_miss_count, 0)
        self.assertFalse(report.near_miss_ok)

    def test_design_q_fifteen_of_twenty_nine_passes(self):
        report = check(_table(near_miss_count=15, clean_count=29))
        self.assertEqual(report.near_miss_count, 15)
        self.assertTrue(report.near_miss_ok)

    def test_unspecified_clean_count_raises(self):
        for clean_count in (0, 1, 3, 15, 28, 30):
            with self.subTest(clean_count=clean_count):
                with self.assertRaises(G4Error) as ctx:
                    check(_table(near_miss_count=clean_count, clean_count=clean_count))
                self.assertIn("unspecified", str(ctx.exception))
                self.assertIn(str(clean_count), str(ctx.exception))

    def test_check_does_not_rewrite(self):
        table = _table()
        before = sha256_hex(table)
        check(table)
        self.assertEqual(sha256_hex(table), before)


if __name__ == "__main__":
    unittest.main()
