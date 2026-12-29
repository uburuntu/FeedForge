"""Schedule balance, failed identities, observer drift and malformed timings."""
from collections import Counter, defaultdict
import unittest

import study


class StudyTests(unittest.TestCase):
    def test_schedule(self):
        slots = list(study.schedule())
        self.assertEqual(slots, list(study.schedule()))
        self.assertEqual(len(slots), 2200)
        groups = defaultdict(lambda: defaultdict(list))
        for family, case, p, block, pos, lane in slots:
            row = groups[family, case, p][block]
            self.assertEqual(len(row) + 1, pos)
            row.append(lane)
        self.assertEqual(len(groups), 44)
        for blocks in groups.values():
            self.assertEqual(set(blocks), set(range(1, 11)))
            rows = list(blocks.values())
            for row in rows:
                self.assertCountEqual(row, study.LANES)
            for col in zip(*rows):
                self.assertCountEqual(col, study.LANES * 2)
            pairs = Counter(pair for row in rows for pair in zip(row, row[1:]))
            self.assertEqual(len(pairs), 20)
            self.assertEqual(set(pairs.values()), {2})

    def test_reject_drift(self):
        slot = next(study.schedule())
        cc, case, p, *_, variant = slot
        name = f"{cc}-{p}-{variant}"
        ref = dict(frames=10, events=3, bytes=360, words=[4, 3, 2, 1])
        plan = dict(build=dict(inputs={case: {"sha256": "in", p: dict(reference=ref)}},
                               binaries={name: dict(sha256="exe")}))
        row = dict(**study.identity(plan, slot), **ref, calibration=[[1, 6100000]], passes=1,
                   warmups=[6100001] * 2, samples=[6100002] * 5)
        study.verify_row(plan, row, slot)
        for key, bad in dict(input="moved", compiler="cc", projection="all", case="bad", block=11,
                             executable="new", samples=[1], passes=2, words=[1, 2, 3, 4]).items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                study.verify_row(plan, {**row, key: bad}, slot)


if __name__ == "__main__":
    unittest.main()
