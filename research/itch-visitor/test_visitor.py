from collections import Counter
from copy import deepcopy
from itertools import pairwise, permutations, product
import json
import unittest

import analyze_visitor as av


class Study(unittest.TestCase):
    def test_position_and_carryover_balance(self):
        self.assertEqual(len(set(av.CELLS)), 26)
        for phase in av.PHASES:
            slots = list(av.schedule(phase))
            self.assertEqual(len(slots), 832)
            for cell in av.CELLS:
                trials = [t for t in slots if t[:3] == cell]
                self.assertEqual(Counter(t[5:] for t in trials),
                                 {k: 2 for k in product(range(1, 5), av.LANES)})
                adjacent = Counter()
                for block in range(1, 9):
                    lanes = [t[-1] for t in trials if t[4] == block]
                    self.assertCountEqual(lanes, av.LANES)
                    adjacent.update(pairwise(lanes))
                self.assertEqual(adjacent, {k: 2 for k in permutations(av.LANES, 2)})

    def test_reject_decision_or_artifact_drift(self):
        plan = json.loads(av.s.prior.E.read_zip(av.ARCHIVE)["plan.json"])
        record = plan["build"]
        av.validate_build(record)
        key = "clang-varied"
        for group, artifact, field, value in (
            ("choices", key, "selected", "replay"),
            ("choices", key, "symbols", record["choices"]["clang-matches"]["symbols"]),
            ("bins", key + "-auto", "sha256", record["bins"][key + "-replay"]["sha256"]),
            ("bins", key + "-book", "sha256", record["bins"][key + "-auto"]["sha256"]),
            ("bins", key + "-inline", "sections", {".text": 1}),
        ):
            changed = deepcopy(record)
            changed[group][artifact][field] = value
            with self.subTest(group, field=field), self.assertRaises(ValueError):
                av.validate_build(changed)


if __name__ == "__main__":
    unittest.main()
