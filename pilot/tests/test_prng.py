import unittest

from pilot.prng import SplitMix64


class SplitMix64Tests(unittest.TestCase):
    def test_reference_values_seed_0(self):
        rng = SplitMix64(0)
        self.assertEqual(rng.next_u64(), 0xE220A8397B1DCDAF)
        self.assertEqual(rng.next_u64(), 0x6E789E6AA1B965F4)
        self.assertEqual(rng.next_u64(), 0x06C45D188009454F)

    def test_same_seed_same_stream(self):
        a, b = SplitMix64(12345), SplitMix64(12345)
        self.assertEqual([a.next_u64() for _ in range(50)], [b.next_u64() for _ in range(50)])

    def test_bounds(self):
        rng = SplitMix64(7)
        for _ in range(500):
            self.assertTrue(3 <= rng.randint(3, 9) <= 9)
            self.assertTrue(0 <= rng.below(5) < 5)

    def test_sample_distinct(self):
        rng = SplitMix64(1)
        got = rng.sample(list(range(20)), 7)
        self.assertEqual(len(set(got)), 7)

    def test_seed_range(self):
        with self.assertRaises(ValueError):
            SplitMix64(-1)
        with self.assertRaises(ValueError):
            SplitMix64(1 << 64)
        with self.assertRaises(TypeError):
            SplitMix64(True)


if __name__ == "__main__":
    unittest.main()
