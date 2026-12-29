"""Offline integrity and study design checks. No compiler or timing required."""
from collections import Counter
from io import BytesIO
from itertools import pairwise, permutations
import json
import unittest

import bench
from bench import E, a, measure


class Design(unittest.TestCase):
    def test_balance(self):
        schedules = []
        for session in (1, 2, 3):
            slots = list(measure.schedule(session))
            self.assertEqual(len(slots), 1008)
            for cell in measure.CELLS:
                square = [[s[-1] for s in slots if s[:3] == cell and s[4] == b]
                          for b in range(1, 7)]
                for column in zip(*square, strict=True):
                    self.assertCountEqual(column, a.LANES)
                self.assertEqual(Counter(p for row in square for p in pairwise(row)),
                                 Counter(permutations(a.LANES, 2)))
            schedules.append(tuple(s[-1] for s in slots))
        self.assertEqual(len(set(schedules)), 3)

    def test_pairing(self):
        v = measure.ratio([4, 6, 12, 12, 36, 72], [8, 12, 24, 24, 18, 36])
        self.assertEqual(v, dict(ratio=.5, faster=4))
        with self.assertRaises(ValueError):
            measure.ratio([1], [1, 2])

    def test_rule(self):
        def run(r, n):
            stats = {k: dict(ratio=r, faster=n) for k in measure.BASES}
            return {"case": {"cursor": {"vs": stats}}}

        def test(ratio, wins):
            s = measure.summarize([run(.85, 5), run(.9, 5), run(ratio, wins)])
            return s["cursor_vs"]["case"]["book"]["consistent"]
        self.assertTrue(test(.95, 4))
        self.assertFalse(test(.951, 6))
        self.assertFalse(test(.85, 3))

    def test_cases(self):
        self.assertEqual(len(measure.CELLS), 28)
        self.assertEqual(a.REFS["flat"]["matches"]["reference"]["events"], 27474)
        self.assertEqual(len(a.REFS["flat"]["types"]), 23)
        for bp in measure.RATES:
            ref = a.REFS[f"rate-{bp}"]["matches"]["reference"]
            self.assertEqual(ref["bytes"], 36 * ref["frames"])
            self.assertEqual(ref["events"], (ref["frames"]*bp+5000)//10000)


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = E.read_zip(bench.PILOT)

    def repack(self, key, value):
        stream = BytesIO()
        E.write_zip(stream, {**self.data, key: value})
        return stream

    def test_reordered_and_dropped_blocks(self):
        rows = self.data["run-1.jsonl"].splitlines(keepends=True)
        for altered in (rows[:-1], [rows[1], rows[0], *rows[2:]]):
            with self.assertRaises(ValueError):
                bench.verify(self.repack("run-1.jsonl", b"".join(altered)))

    def test_observer(self):
        rows = self.data["run-1.jsonl"].splitlines()
        row = json.loads(rows[0])
        row["words"][0] ^= 1
        rows[0] = json.dumps(row).encode()
        with self.assertRaisesRegex(ValueError, "observer"):
            bench.verify(self.repack("run-1.jsonl", b"\n".join(rows)))

    def test_policy_and_profile(self):
        plan = json.loads(self.data["plan.json"])
        plan["build"]["calls"]["gcc"]["cursor"]["result"] = "wrong"
        with self.assertRaisesRegex(ValueError, "compiler settings"):
            bench.verify(self.repack("plan.json", json.dumps(plan).encode()))
        with self.assertRaisesRegex(ValueError, "Profile changed"):
            bench.verify(self.repack("profiles/gcc-cursor.asm", b"nop"))

    def test_summary(self):
        data = json.loads(self.data["summary.json"])
        data["cursor_vs"]["gcc/matches/flat"]["book"]["median"] *= .5
        with self.assertRaisesRegex(ValueError, "Summary differs"):
            bench.verify(self.repack("summary.json", json.dumps(data).encode()))
