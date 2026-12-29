"""Synthetic observations and disassembly fixtures. No compiler required."""
from collections import Counter, defaultdict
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


def fake_asm():
    sections = []
    for decoder, lane in e.PATHS.values():
        name = "scan_" + decoder + ("" if lane == "none" else "_" + lane)
        inst = "mov" if lane in ("none", "addr16") else (
            "prefetchnta" if lane == "nta_16" else "prefetcht0")
        sections.append(f"0000 <{name}(Slot const*, int)>:\n  0: {inst} [rdi]")
    return "\n\n".join(sections).encode()


def synthetic(out):
    tiles = e.fp.tiles()
    plan = dict(**e.manifest(tiles), scans={}, binaries={})
    asm = fake_asm()
    for cc in e.fp.FAMILIES:
        (out/f"{cc}.asm").write_bytes(asm)
        plan["scans"][cc] = dict(sha256=e.fp.digest(asm), sites=e.inspect(asm.decode()))
        plan["binaries"][cc+"-timed"] = "fixture"
    (out/"plan.json").write_text(json.dumps(plan))
    rows = []
    for req in e.schedule():
        kib = req["kib"]
        word, events, _ = e.fp.oracle(tiles[req["tile"]], kib)
        repeats = max(1, 32768//kib)
        runs = {}
        for code in req["paths"]:
            decoder, lane = e.PATHS[code]
            cost = 8 if req["block"] <= 4 else 16
            if lane == "t0_16":
                cost = 6 if req["block"] <= 4 else 18
            ns = cost*kib*16*repeats*(2 if decoder == "switch" else 1)
            samples = [ns] if kib == 131072 else [ns+1, ns-1, ns]
            runs[code] = dict(word=word, events=events, warm=ns, samples=samples)
        rows.append(dict(**req, executable="fixture", mapping=req["seed"], runs=runs,
                         repeats=repeats))
    return rows


class PrefetchTests(unittest.TestCase):
    def test_position_and_predecessor_balance(self):
        cases = defaultdict(list)
        rows = list(e.schedule())
        self.assertEqual(len(rows), 128)
        for r in rows:
            self.assertCountEqual(r["paths"], e.PATHS.keys())
            cases[r["compiler"], r["order"], r["kib"]].append(r["paths"])
        self.assertEqual(len(cases), 16)
        for orders in cases.values():
            self.assertEqual(len(orders), 8)
            self.assertEqual(sum(r[0] in "abcdefgh" for r in orders), 4)
            for letters in ("abcdefgh", "ijklmnop"):
                paths = ["".join(c for c in row if c in letters) for row in orders]
                for row, seq in zip(orders, paths, strict=True):
                    self.assertIn(seq, row)
                for pos in zip(*paths, strict=True):
                    self.assertCountEqual(pos, letters)
                pairs = Counter((a, b) for path in paths for a, b in zip(path, path[1:]))
                self.assertEqual(pairs, Counter(itertools.permutations(letters, 2)))

    def test_hint_types(self):
        asm = fake_asm().decode()
        self.assertEqual(len(e.inspect(asm)), 16)
        for wrong in (asm.replace("prefetchnta", "prefetcht0"), asm.replace("mov", "prefetchnta"),
                      asm.replace("prefetcht0", "nop"), asm.replace("scan_table(", "unknown(")):
            with self.assertRaises(ValueError):
                e.inspect(wrong)

    def test_reduction_and_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            rows = synthetic(out)

            def read(items):
                (out/"raw.jsonl").write_text("".join(json.dumps(r)+"\n" for r in items))
                return e.verify(out)["rows"]

            panel = read(rows)
            self.assertEqual(len(panel), 256)
            for item in panel:
                self.assertEqual(item["ns"], 24 if item["decoder"] == "switch" else 12)
                if item["lane"] == "t0_16":
                    self.assertEqual(item["wins"], 4)
                    self.assertAlmostEqual(item["ratio"], math.sqrt(0.75*1.125))
                else:
                    self.assertEqual(item["ratio"], 1)
            with self.assertRaises(ValueError):
                read(rows[:-1])
            with self.assertRaises(ValueError):
                read([rows[1], rows[0], *rows[2:]])
            for change in (dict(repeats=0), dict(mapping=-1), dict(executable="bad")):
                with self.assertRaises(ValueError):
                    read([dict(rows[0], **change), *rows[1:]])
            rows[0]["runs"]["a"]["events"] += 1
            with self.assertRaisesRegex(ValueError, "observer"):
                read(rows)
            rows[0]["runs"]["a"]["events"] -= 1
            rows[0]["runs"]["b"]["samples"][0] = 0
            with self.assertRaisesRegex(ValueError, "durations"):
                read(rows)


if __name__ == "__main__":
    unittest.main()
