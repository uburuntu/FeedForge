"""Checks independent of timings and pass/fail outcomes in the published study."""
from collections import Counter
from itertools import pairwise, permutations, product
import json
import unittest

import study


class IntegrationStudy(unittest.TestCase):
    def test_balanced_blocks(self):
        for session in (1, 2, 3):
            slots = list(study.schedule(session))
            self.assertEqual(len(slots), 512)
            for cell in study.CELLS:
                trials = [s for s in slots if s[:3] == cell]
                positions = Counter(s[5:] for s in trials)
                self.assertEqual(positions, {k: 2 for k in product(range(1, 5), study.LANES)})
                adjacent = Counter()
                for block in range(1, 9):
                    lanes = [s[-1] for s in trials if s[4] == block]
                    self.assertCountEqual(lanes, study.LANES)
                    adjacent.update(pairwise(lanes))
                self.assertEqual(adjacent, {k: 2 for k in permutations(study.LANES, 2)})

    def test_one_slow_session_blocks_preservation(self):
        def session(time):
            return {"case": {lane: {"ns": [time if lane == "replay" else 100] * 8}
                             for lane in study.LANES}}
        result = study.aggregate([session(70), session(60), session(106)])
        verdict = result["case"]["vs"]["default"]
        self.assertAlmostEqual(verdict["median"], .70)
        self.assertFalse(verdict["lead"])
        self.assertFalse(verdict["preserved"])

    def test_identity_observer_and_clock_corruption(self):
        files = study.prior.E.read_zip(study.ARCHIVE)
        plan = json.loads(files["plan.json"])
        bins = plan["build"]["bins"]
        cpu = plan["sessions"][0]["machine"]["cpu"]
        slots = study.schedule(1)
        records = study.prior.E.jsonl(files["session-1.jsonl"])
        slot, row = next((s, r) for s, r in zip(slots, records, strict=True)
                         if s[1] == "matches" and s[2] == "rate-0")
        study.check_row(row, slot, bins, cpu)
        for key, value in (("position", 0), ("binary", "0" * 64), ("events", 1),
                           ("cpu_samples", [0] * 5), ("words", [row["words"][0] ^ 1, *row["words"][1:]])):
            with self.subTest(field=key), self.assertRaises(ValueError):
                study.check_row({**row, key: value}, slot, bins, cpu)


if __name__ == "__main__":
    unittest.main()
