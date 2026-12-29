"""Synthetic checks only. No measured archive or host tools required."""
import csv
from pathlib import Path
import tempfile
import unittest

if __package__:
    from . import compare
else:
    import compare


def summary(*families):
    def lane(variant):
        pairs = [1.0] * 10 if variant == "switch" else [0.8] * 6 + [1.0] + [1.2] * 3
        # Marginal medians are deliberately equal. The paired estimate must survive.
        return dict(paired_ratio=1.0 if variant == "switch" else 0.8,
                    faster_pairs=sum(p < 1 for p in pairs), pairs=pairs,
                    ns_per_frame=2.5, relative_mad=0.0625)

    return {f"{cc}/{p}/{case}": dict(lanes={v: lane(v) for v in compare.VARIANTS}, warnings=[])
            for cc in families for p, case, _, _ in compare.CASES}


class CompareTests(unittest.TestCase):
    def setUp(self):
        self.linux = summary("gcc", "clang")
        self.apple = summary("clang")

    def test_complete_panel_and_unique_flags(self):
        case = "clang/matches/2019-12-30-shuffled"
        self.apple[case]["warnings"] = [
            "session 1 block 1 table MAD/median exceeds 5%",
            "session 1 block 1 table p95–p05 span exceeds 20% of the median",
            "session 1 block 1 switch MAD/median exceeds 5%",
        ]
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "results"
            compare.write_report(self.linux, self.apple, out)
            text = (out / "report.md").read_text(encoding="utf-8")
            self.assertEqual(text, compare.render(self.linux, self.apple))
            self.assertIn("AppleClang | 12/20 | 12/20 | 2/1,100", text)
            self.assertIn("Clang | 2019-12-30 | matches | 0.800 (6)", text)
            self.assertEqual(text.count("| 98.41% | grouped |"), 3)
            with (out / "comparison.csv").open(encoding="utf-8", newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 330)
            indexed = {(r["compiler"], r["projection"], r["case"], r["variant"]): r for r in rows}
            self.assertEqual(len(indexed), 330)
            for cc, flags in (("Clang", "0"), ("AppleClang", "1")):
                row = indexed[cc, "matches", "2019-12-30-shuffled", "table"]
                self.assertEqual(row["flagged_processes"], flags)
                self.assertEqual((row["faster_pairs"], row["tied_pairs"], row["slower_pairs"]),
                                 ("6", "1", "3"))
            with self.assertRaises(FileExistsError):
                compare.write_report(self.linux, self.apple, out)

    def test_missing_workload_or_treatment(self):
        self.apple.pop("clang/matches/sweep-00000-grouped")
        with self.assertRaisesRegex(ValueError, "workload"):
            compare.render(self.linux, self.apple)
        self.linux["gcc/orders/2019-08-30-shuffled"]["lanes"].pop("hot")
        with self.assertRaisesRegex(ValueError, "five variants"):
            compare.render(self.linux, summary("clang"))

    def test_inconsistent_pairs_and_unrecognized_flags(self):
        case = self.apple["clang/matches/sweep-10000-grouped"]
        case["lanes"]["table"]["faster_pairs"] = 9
        with self.assertRaisesRegex(ValueError, "paired blocks"):
            compare.render(self.linux, self.apple)
        case["warnings"] = ["session 1 block 1 missing arbitrary warning"]
        with self.assertRaisesRegex(ValueError, "warning"):
            compare.render(self.linux, self.apple)


if __name__ == "__main__":
    unittest.main()
