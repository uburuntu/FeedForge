"""Study invariants and negative archive checks. No C++ toolchain required."""
from collections import Counter
import copy
from itertools import pairwise, permutations, product
import json
from statistics import median
import unittest

# Resolve this report before the shared harness adds older study folders.
import publish
import adaptive as lab
from adaptive import c, d, E, observe, REFS


class Protocol(unittest.TestCase):
    def test_schedule(self):
        self.assertEqual(len(d.CELLS), 36)
        sessions = []
        for i in (1, 2, 3):
            jobs = list(d.schedule(i))
            self.assertEqual(len(jobs), 2304)
            sessions.append(tuple(jobs))
            for key in d.CELLS:
                square = [[j[-1] for j in jobs if j[:3] == key and j[4] == b] for b in range(1, 9)]
                for row in square:
                    self.assertCountEqual(row, c.LANES)
                for col in zip(*square, strict=True):
                    self.assertCountEqual(col, c.LANES)
                self.assertEqual(Counter(p for row in square for p in pairwise(row)),
                                 Counter(permutations(c.LANES, 2)))
        self.assertEqual(len({tuple(slot[-1] for slot in jobs) for jobs in sessions}), 3)

    def test_fixed_controls(self):
        self.assertEqual(d.PRIMARY, "run_simd")
        self.assertEqual(set(c.LANES), set(publish.LABELS))
        for bp in d.m.RATES:
            r = REFS[f"rate-{bp}"]["matches"]["reference"]
            self.assertEqual(r["bytes"], 36*r["frames"])
            self.assertEqual(r["events"], (r["frames"]*bp+5000)//10000)

    def test_ratio_and_limits(self):
        def compare(times):
            runs = [{"k": {"a": {"times": t}, "b": {"times": [100]*8}}} for t in times]
            return d.compare(runs, "k", "a", "b")
        good = [94]*6+[102]*2
        self.assertTrue(compare([good, good, good])["lead"])
        self.assertFalse(compare([good, good, [94]*5+[102]*3])["lead"])
        self.assertFalse(compare([good, good, [96]*8])["lead"])
        self.assertTrue(compare([good, good, [105]*8])["within"])
        self.assertFalse(compare([good, good, [106]*8])["within"])
        self.assertAlmostEqual(compare([[50]*4+[200]*4]*3)["median"], 1)

    def test_aliases(self):
        self.assertEqual(observe.code_bytes(["1000 0010 W a", "1000 0010 W b", "1010 000f T c"]), 31)

    def test_sensitivity_bounds(self):
        def ratios(a):
            return {"case": {"a": {"times": a}, "b": {"times": [1]*8}}}
        seqs = [[1, 2, 3, 4, 5, 6, 7, 8], [2, 2, 3, 3, 4, 4, 5, 5], [3, 3, 3, 4, 6, 7, 8, 9]]
        vals = [median([median(s[:i]+s[i+1:]) for s, i in zip(seqs, idx, strict=True)])
                for idx in product(range(8), repeat=3)]
        self.assertEqual(publish.sensitivity(list(map(ratios, seqs)), "case", "a", "b"),
                         (min(vals), max(vals)))


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = E.read_zip(lab.ARCHIVE)
        cls.build = json.loads(raw["plan.json"])["build"]
        cls.rows = list(E.jsonl(raw["run-1.jsonl"]))
        cls.cpu = cls.rows[0]["cpu"]

    def test_instrumentation(self):
        cases = self.build["decisions"]
        for case in publish.PHASES:
            observed = cases["matches/"+case]["window"]
            stats, _ = publish.scenario(case)
            self.assertEqual(stats, {k: observed[k] for k in stats})
        self.assertEqual(cases["matches/churn"]["window"]["sparse_frames"], 0)
        self.assertEqual(cases["matches/churn"]["window"]["wrong_phase_frames"], 65536)
        self.assertEqual(cases["matches/rate-10000"]["run"]["probes"], 0)

    def test_historical_control_binaries(self):
        # Applies to the published run on this VM. Local rebuilds need not match its toolchain.
        sparse = E.read_zip(c.prior.PILOT)
        controls = json.loads(sparse["plan.json"])["build"]["binaries"]
        packed = E.read_zip(c.OLD / "measurements.zip")
        vector = json.loads(packed["packed/plan.json"])["binaries"]
        for cc, proj, lane in product(c.a.CC, c.a.PROJ, ("switch", "book", "cursor", "table", "simd")):
            key = f"{cc}-{proj}-{lane}-timed"
            expected = vector[key] if lane == "simd" else controls[key]["sha256"]
            self.assertEqual(self.build["binaries"][key]["sha256"], expected, key)

    def test_permutations(self):
        tags = [d.behavior._tags(k) for k in publish.PHASES]
        self.assertEqual(len(set(tags)), 4)
        self.assertEqual(len({REFS[k]["sha256"] for k in publish.PHASES}), 4)
        for case, text in zip(publish.PHASES, tags, strict=True):
            self.assertCountEqual(text, tags[0])
            self.assertEqual(Counter(text), REFS[case]["types"])
            self.assertEqual(sum(t in "ECP" for t in text), 65536)
            self.assertEqual(REFS[case]["matches"]["reference"]["bytes"], 4718592)

    def read(self, rows):
        return d.session_rows(rows, self.build["binaries"], 1, self.cpu)

    def test_missing_or_swapped(self):
        for bad in (self.rows[:-1], [self.rows[1], self.rows[0], *self.rows[2:]]):
            with self.assertRaises(ValueError):
                self.read(bad)

    def test_incorrect_observer_or_identity(self):
        for field in ("cpu", "binary", "sha256", "events", "words", "bytes", "samples"):
            rows = self.rows.copy()
            rows[0] = copy.deepcopy(rows[0])
            if field == "words":
                rows[0][field][0] ^= 1
            elif field == "samples":
                rows[0][field].pop()
            else:
                rows[0][field] = -1
            with self.assertRaises(ValueError):
                self.read(rows)

    def test_short_batch_retained(self):
        rows = self.rows.copy()
        rows[0] = copy.deepcopy(rows[0])
        rows[0]["samples"][0] = 1
        row = rows[0]
        data = self.read(rows)
        path = "/".join(row[k] for k in ("compiler", "projection", "case"))
        self.assertIn(row["block"], data[path][row["lane"]]["flags"])
        self.assertEqual(len(data[path][row["lane"]]["times"]), 8)


if __name__ == "__main__":
    unittest.main()
