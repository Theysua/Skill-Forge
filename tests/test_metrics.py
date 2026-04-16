import unittest

from skillforge.metrics import ratio, reduction


class MetricsTest(unittest.TestCase):
    def test_ratio_handles_zero_denominator(self):
        self.assertEqual(ratio(1, 0), 0.0)

    def test_reduction(self):
        self.assertEqual(reduction(100, 75), 0.25)


if __name__ == "__main__":
    unittest.main()
