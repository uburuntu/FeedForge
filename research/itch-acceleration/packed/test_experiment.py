"""Verify the packed schedule and rejection paths without building a decoder."""
from collections import Counter, defaultdict
from itertools import pairwise, permutations
import unittest

import experiment as x


class PackedReplay(unittest.TestCase):
    def test_design(self):
        cells = defaultdict(lambda: defaultdict(list))
        for cc, proj, case, b, pos, lane in x.schedule():
            path = cells[cc, proj, case][b]
            self.assertEqual(pos, 1 + len(path))
            path.append(lane)
        self.assertEqual(len(cells), 16)
        for blocks in cells.values():
            self.assertEqual(list(blocks), list(range(1, 11)))
            for column in zip(*blocks.values(), strict=True):
                self.assertCountEqual(column, x.LANES)
            self.assertEqual(Counter(p for row in blocks.values() for p in pairwise(row)),
                             Counter(permutations(x.LANES, 2)))

    def test_records(self):
        plan = dict(binaries={"-".join(key): "0"*64 for key in x.BUILDS})
        rows = []
        for slot in x.schedule():
            _, proj, case, _, _, lane = slot
            ns = 6_000_000 if lane != "simd" else 3_000_000
            rows.append(dict(**x.metadata(slot, plan), **x.REFS[case][proj]["reference"],
                             samples=[ns, ns, ns], passes=1, warmups=[ns], calibration=[[1, 6000000]]))
        self.assertEqual(len(rows), 1600)
        for cell in x.summarize(rows, plan).values():
            self.assertEqual(cell["simd"]["vs"]["split"]["ratio"], 0.5)
            self.assertEqual(cell["simd"]["vs"]["table"]["wins"], 10)
        for bad in (dict(executable="x"), dict(words=[1]*4), dict(samples=[0, 1, 2]),
                    dict(sha256="x"), dict(position=2), dict(frames=1)):
            with self.assertRaises(ValueError):
                x.summarize([rows[0] | bad, *rows[1:]], plan)
        with self.assertRaises(ValueError):
            x.summarize(rows[:-1], plan)

    def test_instruction_checks(self):
        for lane, asm in (("simd", "prefetcht0"), ("both", "pshufb"), ("hint", "")):
            with self.assertRaises(ValueError):
                x.validate_sites(lane, [["replay", asm]])
