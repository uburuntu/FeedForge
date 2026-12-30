"""Reconstruct both schedules and check the verifier against damaged evidence."""

from collections import Counter
from copy import deepcopy
from itertools import pairwise, permutations
import json
import unittest

import experiment as lab
import recheck


class Trials(unittest.TestCase):
    def test_schedules(self):
        for study in (lab, recheck):
            n = len(study.LANES)
            layouts = set()
            for session in (1, 2, 3):
                slots = list(study.schedule(session))
                layouts.add(tuple(slots))
                self.assertEqual(len(slots), n * n * len(study.CELLS))
                for cell in study.CELLS:
                    square = []
                    for row in range(n):
                        seq = [(i, k) for c, b, i, k in slots if c == cell and b == row]
                        self.assertEqual([i for i, _ in seq], list(range(n)))
                        square.append([k for _, k in seq])
                    for series in [*square, *zip(*square, strict=True)]:
                        self.assertCountEqual(series, study.LANES)
                    self.assertEqual(
                        Counter(t for line in square for t in pairwise(line)),
                        Counter(permutations(study.LANES, 2)),
                    )
            self.assertEqual(len(layouts), 3)

    def test_persistent_entry_populations(self):
        self.assertEqual(lab.parts("wide"), dict(wide=65536))
        self.assertEqual(lab.parts("rotate"), dict(hot=65024, enter_hot=512))
        self.assertEqual(lab.parts("slow"), dict(hot=32512, wide=32512, enter_wide=256, enter_hot=256))
        self.assertEqual(
            lab.parts("fast"), dict(hot=24576, wide=24576, enter_wide=8192, enter_hot=8192)
        )

    def test_binning_before_quantiles(self):
        joined = lab.merge([[10, 98], [20, 1]], [[10, 1], [40, 1]])
        self.assertEqual(joined, [[10, 99], [20, 1], [40, 1]])
        self.assertEqual(lab.quantile(joined, 990), 20)

    def test_session_gate(self):
        def compare(times):
            def group(vals):
                return [{"ticks": {"windows": {"p99": x}}, "scale": 1.0} for x in vals]

            return [
                {
                    "clang/wide": {
                        "guard": group(v),
                        "direct": group([100] * 8),
                        "hint16": group([91] * 8),
                    }
                }
                for v in times
            ]

        good = [94] * 6 + [101] * 2
        few = [94] * 5 + [101] * 3
        for sessions, expected in (
            ((good, good, good), True),
            ((good, good, [96] * 8), False),
            ((few, few, few), False),
            ((good, few, few), True),
        ):
            self.assertEqual(lab.decision(compare(sessions), "clang", "wide")["pass"], expected)

    def test_input_and_decisions(self):
        for study in (lab, recheck):
            files = lab.E.read_zip(study.ARCHIVE)
            plan = json.loads(files["plan.json"])
            build = plan["build"]
            cpu = plan["sessions"][0]["host"]["cpu"]
            for slot, row in zip(study.schedule(1), lab.E.jsonl(files["run-1.jsonl"]), strict=True):
                if slot[-1] != ("guard" if study == lab else "retain") or slot[0][1] != "fast":
                    continue
                if study == lab:
                    meta = lab.metadata(build, 1, cpu, slot)
                    ref = build["refs"]["fast"]
                else:
                    meta, ref = recheck.trial(build, 1, cpu, slot)
                lab.process(row, meta, ref)
                for field in (
                    "routes",
                    "cpu",
                    "position",
                    "sha",
                    "binary",
                    "phase",
                    "block",
                    "case",
                    "lane",
                ):
                    bad = dict(row)
                    bad[field] = "incorrect"
                    with self.assertRaises(ValueError):
                        lab.process(bad, meta, ref)
                for pop in ("hot", "enter_hot", "wide", "enter_wide", "windows", "clock"):
                    bad = deepcopy(row)
                    bad[pop][0][1] += 1
                    with self.assertRaises(ValueError):
                        lab.process(bad, meta, ref)
                bad = deepcopy(row)
                bad["hot"][-1][0] += 1
                with self.assertRaisesRegex(ValueError, "Phase bins"):
                    lab.process(bad, meta, ref)
                bad = deepcopy(row)
                bad["output"][0][1] ^= 1
                with self.assertRaisesRegex(ValueError, "observer"):
                    lab.process(bad, meta, ref)
                break
            else:
                self.fail("missing fast trial")
