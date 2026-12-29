"""Offline schedule, wire oracle and reduction checks. All durations here are synthetic."""
from collections import defaultdict
import itertools
import json
import math
from pathlib import Path
import tempfile
import unittest

if __package__:
    from . import experiment as e
else:
    import experiment as e


class FootprintTests(unittest.TestCase):
    def test_balanced_orders(self):
        grouped = defaultdict(list)
        for req in e.schedule():
            grouped[req["compiler"], req["order"], req["kib"]].append(req["paths"])
        self.assertEqual(len(grouped), 48)
        for sequence in grouped.values():
            self.assertCountEqual(sequence, ["".join(p) for p in itertools.permutations("str")])

    def test_repeating_wire_observer(self):
        for tile in e.tiles():
            self.assertEqual(len(tile), 16384)
            word, events, touch = e.oracle(tile, 16)
            self.assertEqual(events, 7)
            repeated = 0
            for _ in range(16):
                repeated = (repeated * 257**7 + word) & e.MASK
            self.assertEqual(e.oracle(tile, 256), (repeated, 16*events, 16*touch))

    def test_offline_evidence(self):
        tiles = e.tiles()
        raw = []
        for req in e.schedule():
            passes = max(1, 32768 // req["kib"])
            word, events, access = e.oracle(tiles[req["block"]-1], req["kib"])
            runs = {}
            for name in e.PATHS.values():
                total, count = (access, 0) if name == "touch" else (word, events)
                duration = (8 if req["block"] <= 3 else 16)
                if name == "table":
                    duration = 6 if req["block"] <= 3 else 18
                ns = duration * passes * req["kib"] * 16
                runs[name] = dict(word=total, events=count, warm=100, samples=[ns-1, ns, ns*5])
            # Use the seed as the test permutation fingerprint.
            raw.append(dict(**req, runs=runs, mapping=req["seed"], repeats=passes, executable="test"))
        plan = dict(headers=e.HEADERS, tiles=[e.digest(t) for t in tiles], flags=e.FLAGS,
                    binaries={cc+"-timed": "test" for cc in e.FAMILIES})
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out/"plan.json").write_text(json.dumps(plan))

            def evaluate(rows):
                (out/"raw.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
                return e.verify(out)

            rows = evaluate(raw)["rows"]
            self.assertEqual(len(rows), 48)
            for row in rows:
                self.assertEqual(row["switch"], row["table"])
                self.assertAlmostEqual(row["ratio"], math.sqrt(0.75 * 1.125))
                self.assertEqual(row["wins"], 3)
            for change in (dict(mapping=-1), dict(executable="other"), dict(repeats=0),
                           dict(seed=42), dict(paths="unknown")):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    evaluate([dict(raw[0], **change), *raw[1:]])
            with self.assertRaises(ValueError):
                evaluate(raw[:-1])
            raw[0]["runs"]["table"]["word"] ^= 1
            with self.assertRaisesRegex(ValueError, "observer"):
                evaluate(raw)


if __name__ == "__main__":
    unittest.main()
