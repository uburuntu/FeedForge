"""Offline schedule, observer and pairing guards."""
from collections import Counter, defaultdict
from copy import deepcopy
import unittest
import experiment as E


class BatchTest(unittest.TestCase):
    def test_balanced_schedule(self):
        jobs = defaultdict(list)
        for cc, n, block, order in E.schedule():
            rows = jobs[cc, n]
            self.assertEqual(block, len(rows)+1)
            self.assertCountEqual(order, E.LANES)
            rows.append(order)
        self.assertEqual(len(jobs), 16)
        for rows in jobs.values():
            self.assertEqual(len(rows), 8)
            for column in zip(*rows):
                self.assertCountEqual(column, E.LANES*2)
            pairs = Counter((a,b) for row in rows for a,b in zip(row, row[1:]))
            self.assertEqual(len(pairs), 12)
            self.assertEqual(set(pairs.values()), {2})

    def test_reference(self):
        E.reference(8192)

    def test_guard_observer_and_timing(self):
        slot = cc, n, block, order = next(E.schedule())
        plan = dict(binaries={cc: "identity"})
        row = dict(compiler=cc, records=n, binary="identity", block=block,
                   runs=[dict(lane=name, passes=2, observer=E.OBSERVERS[n],
                              calibration=[1_500_000, 2_500_000], samples=[2_400_000]*3)
                         for name in order])
        values = E.validate(row, slot, plan)
        self.assertEqual(values["scalar"], (1_200_000/n,False))
        for key, bad in dict(observer=-1, passes=4, samples=[0]*3,
                             calibration=[2_000_000,2_500_000],lane=order[-1]).items():
            copy = deepcopy(row)
            copy["runs"][0][key] = bad
            with self.assertRaises(ValueError):
                E.validate(copy, slot, plan)

    def test_paired_estimate_retains_flags(self):
        rows = []
        for i in range(8):
            row = {name: (2.0 if i<4 else 8.0, False) for name in E.LANES}
            row["avx2"] = (4.0 if i<4 else 6.0, i==0)
            rows.append(row)
        result = E.reduce_case(rows)["avx2"]
        self.assertEqual(result["ns_per_record"], 5)
        self.assertAlmostEqual(result["paired_ratio"], (2 * 0.75)**0.5)
        self.assertEqual(result["flagged"], 1)
        self.assertEqual(result["faster_pairs"], 4)


if __name__ == "__main__":
    unittest.main()
