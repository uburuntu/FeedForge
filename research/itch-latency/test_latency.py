"""Protocol and archived evidence checks. No C++ toolchain or new timings."""
from collections import Counter
from copy import deepcopy
from itertools import pairwise, permutations
import json
import unittest

import latency as lab


class Design(unittest.TestCase):
    def test_williams_balance(self):
        self.assertEqual(len(set(lab.CELLS)), 32)
        schedules = set()
        for session in (1, 2, 3):
            jobs = tuple(lab.schedule(session))
            self.assertEqual(len(jobs), 512)
            schedules.add(jobs)
            for cell in lab.CELLS:
                square = []
                for block in range(4):
                    row = [(p, lane) for c, b, p, lane in jobs if c == cell and b == block]
                    self.assertEqual([p for p, _ in row], list(range(4)))
                    square.append([lane for _, lane in row])
                for group in [*square, *zip(*square, strict=True)]:
                    self.assertCountEqual(group, lab.LANES)
                self.assertEqual(Counter(p for row in square for p in pairwise(row)),
                                 Counter(permutations(lab.LANES, 2)))
        self.assertEqual(len(schedules), 3)

    def test_nearest_rank(self):
        # N=2048 has ranks 1024, 2028 and 2046 for these three percentiles.
        hist = [[1, 1024], [2, 1003], [3, 19], [4, 1], [5, 1]]
        lab.histogram(hist, 2048)
        self.assertEqual([lab.quantile(hist, q) for q in (500, 990, 999, 1000)], [1, 3, 3, 5])
        self.assertEqual(lab.quantile([[1, 999], [2, 1]], 999), 1)

    def test_invalid_bins(self):
        for bins in ([], [[1, 2]], [[3, 1], [3, 2]], [[4, 1], [3, 2]], [[-1, 3]],
                     [[1 << 64, 3]], [[2, 0], [3, 3]], [[1, True], [2, 2]]):
            with self.subTest(bins=bins), self.assertRaises(ValueError):
                lab.histogram(bins, 3)

    def test_paired_limits(self):
        def compare(*sessions):
            def rows(ticks):
                return [dict(ticks={"windows": {"p99": t}}, scale=2.5) for t in ticks]
            runs = [{"cell": {"path": rows(s), "base": rows([100]*4)}} for s in sessions]
            return lab.paired(runs, "cell", "path", "base")
        good = [94, 94, 94, 100]
        result = compare(good, good, good)
        self.assertTrue(result["lead"])
        self.assertEqual((result["wins"], result["ties"]), (9, 3))
        self.assertFalse(compare(good, good, [80, 80, 100, 100])["lead"])  # Eight wins.
        self.assertFalse(compare(good, good, [96]*4)["lead"])  # One session outside the limit.
        self.assertTrue(compare(good, good, [105]*4)["within"])
        self.assertFalse(compare(good, good, [106]*4)["within"])
        self.assertAlmostEqual(compare(*[[50, 50, 200, 200]]*3)["median"], 1)


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        files = lab.E.read_zip(lab.ARCHIVE)
        plan = json.loads(files["plan.json"])
        cls.build = plan["build"]
        cls.cpu = plan["sessions"][0]["host"]["cpu"]
        cls.rows = list(lab.E.jsonl(files["run-1.jsonl"]))

    def sample(self, population):
        for slot, row in zip(lab.schedule(1), self.rows, strict=True):
            if population in row:
                meta = lab.metadata(self.build, 1, self.cpu, slot)
                lab.process(row, meta)
                return deepcopy(row), meta
        self.fail("Missing population " + population)

    def test_identity_and_state(self):
        for field in ("binary", "sha256", "cpu", "phase", "position", "width"):
            row, meta = self.sample("windows")
            row[field] = -1
            with self.subTest(field=field), self.assertRaises(ValueError):
                lab.process(row, meta)
        for i in range(3):
            row, meta = self.sample("first")
            row["output"][i][1] ^= 1
            with self.subTest(scan=i), self.assertRaises(ValueError):
                lab.process(row, meta)

    def test_histogram_counts(self):
        for key in ("windows", "clock", "with", "without", "first", "next", "rest"):
            row, meta = self.sample(key)
            row[key][0][1] += 1
            with self.subTest(population=key), self.assertRaises(ValueError):
                lab.process(row, meta)

    def test_selection_partition(self):
        row, meta = self.sample("without")
        # Preserve ordering and population counts but break the exact per-bin sum.
        row["without"][-1][0] += 1
        with self.assertRaisesRegex(ValueError, "Selection totals"):
            lab.process(row, meta)

    def test_session_integrity(self):
        changed = [dict(self.rows[0], aux=self.rows[0]["aux"] ^ 1), *self.rows[1:]]
        for bad in (changed, self.rows[:-1], [self.rows[1], self.rows[0], *self.rows[2:]]):
            with self.assertRaises(ValueError):
                lab.session_rows(bad, self.build, 1, self.cpu)


if __name__ == "__main__":
    unittest.main()
