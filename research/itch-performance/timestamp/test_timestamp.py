"""Offline tests for exact-width input layout, pairing and evidence rejection."""
from collections import Counter, defaultdict
from itertools import islice, pairwise
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import experiment as exp


class TimestampTests(unittest.TestCase):
    def test_offsets_and_identical_values(self):
        previous = None
        for offset, (case, data, ref) in zip(exp.OFFSETS, islice(exp.inputs(), 9), strict=True):
            self.assertEqual(case, f"offset-{offset:02}")
            self.assertEqual(data[-1], offset)
            self.assertEqual(len(data), 257*64)
            words = [int.from_bytes(data[pos:pos+6], "big")
                     for pos in range(offset, 256*64, 64)]
            self.assertEqual(len(words), 256)
            self.assertEqual(ref["words"], [sum(words), 0, 0, 0])
            if previous is not None:
                self.assertEqual(previous, words)
            previous = words

    def test_williams_order(self):
        rows = defaultdict(lambda: defaultdict(list))
        slots = list(exp.schedule())
        self.assertEqual(len(slots), 704)
        self.assertEqual(list(exp.schedule()), slots)
        for cc, case, block, pos, lane in slots:
            row = rows[cc, case][block]
            self.assertEqual(len(row) + 1, pos)
            row.append(lane)
        self.assertEqual(len(rows), 22)
        for cases in rows.values():
            self.assertEqual(len(cases), 8)
            for base in (1, 5):
                square = [cases[b] for b in range(base, base+4)]
                for row in square:
                    self.assertCountEqual(row, exp.READERS)
                for col in zip(*square, strict=True):
                    self.assertCountEqual(col, exp.READERS)
                neighbors = Counter(pair for row in square for pair in pairwise(row))
                self.assertEqual(len(neighbors), 12)
                self.assertEqual(set(neighbors.values()), {1})

    def test_row_drift(self):
        slot = next(exp.schedule())
        cc, case, _, _, lane = slot
        ref = dict(frames=256, events=256, bytes=16448, words=[42, 0, 0, 0])
        plan = dict(binaries={exp.binary(cc, case, lane): dict(sha256="binary")},
                    inputs={case: dict(sha256="input", reference=ref)})
        target = exp.SERIES["target_ns"]
        row = dict(**exp.identity(plan, slot), **ref, passes=1,
                   calibration=[[1, target]], warmups=[target]*2, samples=[target]*5)
        exp.check_row(plan, row, slot)
        for name, value in dict(compiler="other", case="other", lane="other", input="new",
                                executable="new", words=[0]*4, frames=1, passes=3, events=0,
                                samples=[0]*5, warmups=[], calibration=[[1, target-1]]).items():
            with self.subTest(field=name), self.assertRaises(ValueError):
                exp.check_row(plan, {**row, name: value}, slot)


if __name__ == "__main__":
    unittest.main()
