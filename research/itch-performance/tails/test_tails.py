"""Offline checks for native tick statistics, calibration and paired balance."""
from collections import Counter
import unittest

import experiment as E


class TailTest(unittest.TestCase):
    def test_pairs(self):
        jobs = list(E.schedule())
        self.assertEqual(len(jobs), 64)
        positions = Counter()
        for left, right in zip(jobs[::2], jobs[1::2], strict=True):
            self.assertEqual(left[:2] + left[3:], right[:2] + right[3:])
            self.assertNotEqual(left[2], right[2])
            positions[left[:3]] += 1
        self.assertEqual(len(positions), 8)
        self.assertEqual(set(positions.values()), {4})

    def test_discrete_tail_preserves_zeroes_and_outliers(self):
        hist = E.bins([[0, 990], [52, 9], [5_200_000, 1]], 1000)
        self.assertEqual(E.quantile(hist, 990), 0)
        self.assertEqual(E.quantile(hist, 999), 52)
        self.assertEqual(E.quantile(hist, 1000), 5_200_000)
        for bad in ([[0, 999]], [[52, 800], [52, 200]], [[1, 1000], [2, 0]],
                    [[1, 500], [0, 500]], [[True, 1000]], [[-1, 1000]]):
            with self.assertRaises(ValueError):
                E.bins(bad, 1000)

    def test_separate_process_quantiles(self):
        rows = []
        for tick in (52, 78, 104, 104, 104, 104, 104, 130):
            row = dict(involuntary=3, faults=0, pass_ns=[[E.FRAMES] * 4] * 3)
            hist = dict(empty=Counter({26: 1000}), all=Counter({tick: 1000}))
            rows.append((row, (hist, 2.6, 0.001)))
        result = E.reduce_group(rows)
        self.assertEqual(result["grid_ns"], 10)
        self.assertEqual(result["all"]["p99"], 40)
        self.assertEqual(result["all"]["max"], 50)
        self.assertEqual(result["empty"]["p99"], 10)
        self.assertEqual(result["involuntary"], 24)


if __name__ == "__main__":
    unittest.main()
