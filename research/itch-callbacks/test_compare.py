from collections import Counter
from itertools import pairwise, permutations, product
import json
import unittest

import compare as c
from collect import ARCHIVE, CELLS, LANES, REPEATS, schedule


class Verification(unittest.TestCase):
    def test_balanced_design(self):
        for i in c.PHASES:
            slots = list(schedule(i))
            self.assertEqual(len(slots), 624)
            for key in CELLS:
                trials = [t for t in slots if t[:3] == key and t[-1] in LANES]
                self.assertEqual(Counter(t[5:] for t in trials),
                                 {k: 2 for k in product(range(1, 5), LANES)})
                adjacent = Counter()
                for block in range(1, 9):
                    lanes = [t[-1] for t in trials if t[4] == block]
                    self.assertCountEqual(lanes, LANES)
                    adjacent.update(pairwise(lanes))
                self.assertEqual(adjacent, {k: 2 for k in permutations(LANES, 2)})
            repeats = Counter((t[:3], t[-1]) for t in slots if t[-1] not in LANES)
            self.assertEqual(repeats, {k: 8 for k in product(REPEATS, ("repeat1", "repeat2"))})

    def test_one_bad_session_blocks_claim(self):
        sessions = [{"a": [(v,)] * 8, "b": [(100,)] * 8} for v in (70, 75, 106)]
        result = c.paired(sessions, "a", "b")
        self.assertEqual(result["wins"], 16)
        self.assertEqual(c.screen(result), "M")

    def test_reject_identity_state_time_and_schedule_drift(self):
        files = c.s.prior.E.read_zip(ARCHIVE)
        plan = json.loads(files["plan.json"])
        bins = plan["build"]["bins"]
        cpu = plan["sessions"][0]["cpu"]
        slot, row = next((t, r) for t, r in zip(schedule(1), c.s.prior.E.jsonl(files["session-1.jsonl"]))
                         if t[1:3] == ("activity", c.DENSE))
        c.validate_row(row, slot, bins, cpu)
        for field in ("digest", "binary", "position", "passes", "samples", "cpu_samples", "words"):
            changed = row.copy()
            changed[field] = [0] if isinstance(row[field], list) else 0
            with self.subTest(field), self.assertRaises(ValueError):
                c.validate_row(changed, slot, bins, cpu)


if __name__ == "__main__":
    unittest.main()
