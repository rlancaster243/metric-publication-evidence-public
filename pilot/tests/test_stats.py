import unittest

from pilot import stats


class SignRuleTests(unittest.TestCase):
    def test_sign_one_sided(self):
        self.assertEqual(stats.sign_one_sided(6, 0), 0.015625)
        self.assertEqual(stats.sign_one_sided(7, 0, k=7), 0.0078125)
        self.assertIsNone(stats.sign_one_sided(5, 0))
        self.assertIsNone(stats.sign_one_sided(6, 1))
        self.assertIsNone(stats.sign_one_sided(0, 6))

    def test_h8(self):
        self.assertEqual(stats.h8(6, 0), "supported")
        self.assertEqual(stats.h8(0, 6), "challenged")
        self.assertEqual(stats.h8(6, 1), "cannot tell")
        self.assertEqual(stats.h8(5, 0), "cannot tell")
        self.assertEqual(stats.h8(0, 0), "cannot tell")
        self.assertEqual(stats.h8(6, 0, k=7), "cannot tell")
        self.assertEqual(stats.h8(7, 0, k=7), "supported")

    def test_fwer(self):
        self.assertEqual(stats.fwer(6), 0.03125)
        self.assertEqual(stats.fwer(7), 0.015625)

    def test_bad_input(self):
        with self.assertRaises(ValueError):
            stats.sign_one_sided(-1, 0)
        with self.assertRaises(ValueError):
            stats.sign_one_sided(6, 0, k=0)


class GuardTests(unittest.TestCase):
    def test_g_sup(self):
        self.assertTrue(stats.g_sup(3, 1))
        self.assertTrue(stats.g_sup(2, 0))
        self.assertTrue(stats.g_sup(3, 3))
        self.assertFalse(stats.g_sup(2, 1))
        self.assertFalse(stats.g_sup(0, 0))
        self.assertFalse(stats.g_sup(1, 0))

    def test_g_chal(self):
        self.assertTrue(stats.g_chal(3, 1))
        self.assertTrue(stats.g_chal(4, 2))
        self.assertFalse(stats.g_chal(2, 0))
        self.assertFalse(stats.g_chal(3, 3))

    def test_guards_only_qualify(self):
        self.assertEqual(
            stats.qualifiers("supported", 3, 3), ("supported, clean-hold guard failed",)
        )
        self.assertEqual(stats.qualifiers("supported", 1, 0), ())
        self.assertEqual(
            stats.qualifiers("cannot tell", 3, 1), ("challenged (clean dimension)",)
        )
        self.assertEqual(stats.qualifiers("cannot tell", 2, 0), ())
        self.assertNotIn("supported", " ".join(stats.qualifiers("cannot tell", 0, 0)))


class ClopperPearsonTests(unittest.TestCase):
    def test_protocol_values(self):
        self.assertEqual(round(stats.cp_upper(0, 29), 3), 0.098)
        self.assertEqual(round(stats.cp_upper(1, 29), 3), 0.153)

    def test_closed_form_for_zero(self):
        self.assertAlmostEqual(stats.cp_upper(0, 29), 1 - 0.05 ** (1 / 29), places=9)

    def test_bad_input(self):
        with self.assertRaises(ValueError):
            stats.cp_upper(5, 3)


if __name__ == "__main__":
    unittest.main()
