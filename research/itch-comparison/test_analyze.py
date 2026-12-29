"""Synthetic process records for the ITCH comparison analysis. No timing required."""
import json
import unittest

from analyze import MODES, summarize
from schedule import schedule


def records(mode="smoke"):
    cfg = MODES[mode]
    target = cfg["target_ns"]
    return [
        dict(session=s, block=b, position=p, lane=lane, frames=100_000, bytes=3_000_000,
             events=20_000, words=[0, 1, 2, 2**64 - 1], passes=2,
             calibration=[[1, target - 1], [2, target]], warmups=[1] * cfg["warmups"],
             samples=[target] * cfg["samples"], extra="allowed")
        for s, b, *lanes in schedule() if s <= cfg["sessions"]
        for p, lane in enumerate(lanes, 1)
    ]


class AnalysisTest(unittest.TestCase):
    def test_rates_and_normalization(self):
        rows = records()
        for row in rows:
            if row["lane"] == "ff":
                row.update(passes=1, calibration=[[1, 2_000_000]])
        report = summarize(rows, "smoke")
        json.dumps(report, allow_nan=False)
        self.assertEqual(report["emit_fraction"], 0.2)
        self.assertEqual(report["warnings"], [])
        self.assertEqual(report["lanes"]["book"], dict(
            ns_per_frame=10, frames_per_second=1e8, gb_per_second=3,
            mad_pct=0, session_ns_per_frame=[10]))
        self.assertEqual(report["paired"], dict(
            ratio=2, reduction_pct=-100, session_ratios=[2], ci95=None))

    def test_paired_and_stratified(self):
        rows = records("pilot")
        # Independent reference via sorted ratios and geometric middle pairs.
        durations = {
            "ff": [19, 22, 30, 51, 39, 44, 47, 48, 49, 18, 31, 41, 23, 20, 35, 33, 55, 38],
            "book": [43, 44, 45, 38, 53, 37, 46, 40, 36, 35, 54, 33, 24, 28, 34, 39, 50, 25],
        }
        for row in rows:
            i = (row["session"] - 1) * 6 + row["block"] - 1
            if row["lane"] in durations:
                row["samples"] = [durations[row["lane"]][i] * 1_000_000] * 5
        report = summarize(rows, "pilot")
        result = report["paired"]
        self.assertAlmostEqual(result["ratio"], 0.9895285072531599)
        for got, expected in zip(result["session_ratios"],
                                 [0.7004041959724748, 1.107288109085318, 0.9932369343933688],
                                 strict=True):
            self.assertAlmostEqual(got, expected)
        self.assertAlmostEqual(result["ci95"][0], 5 / 7)
        self.assertAlmostEqual(result["ci95"][1], 44 / 37)
        self.assertEqual(report["warnings"], [])

    def test_flags_retain_processes(self):
        rows = records("study")
        for row in rows:
            if row["lane"] == "ff":
                row["samples"] = [50_000_000] * 4 + [60_000_000] * 7 + [70_000_000] * 4
        report = summarize(rows, "study")
        self.assertEqual(len(report["warnings"]), 3 * 18)
        self.assertEqual(report["lanes"]["ff"]["session_ns_per_frame"], [300] * 3)
        self.assertAlmostEqual(report["paired"]["ratio"], 0.6)

    def test_noise_thresholds_and_process_medians(self):
        rows = records()
        for row in rows:
            row["samples"] = [1_900_000, 2_000_000, 2_300_000]  # Exactly 5% MAD.
        rows[0]["samples"] = [1_800_000, 2_000_000, 2_200_000]  # Only MAD exceeds.
        rows[1]["samples"] = [1_000_000, 2_000_000, 2_000_000]  # Floor and span.
        report = summarize(rows, "smoke")
        self.assertEqual(len(report["warnings"]), 3)
        for lane in report["lanes"].values():
            self.assertEqual(lane["ns_per_frame"], 10)

    def test_reject_incomplete_reordered_or_wrong_mode(self):
        rows = records()
        for invalid in (rows[:-1], rows + [rows[0]], [rows[1], rows[0], *rows[2:]]):
            with self.assertRaises(ValueError):
                summarize(invalid, "smoke")
        for mode in ("pilot", "other"):
            with self.assertRaises(ValueError):
                summarize(rows, mode)

    def test_reject_invalid_records(self):
        for key, value in [
            ("session", True), ("position", 1.0), ("lane", "bogus"), ("block", 0),
            ("events", 1), ("frames", 999), ("bytes", 0), ("passes", 4),
            ("words", [0, 1, 2, 3]), ("samples", [1]), ("warmups", []),
            ("samples", [True, 1, 1]), ("samples", [1, 0, 1]),
            ("calibration", []), ("calibration", [[2, 2_000_000]]),
            ("calibration", [[1, 2_000_000], [2, 2_000_000]]),
            ("calibration", [[1, 1], [2, 1]]),
        ]:
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                rows = records()
                rows[1][key] = value
                summarize(rows, "smoke")
        for value in (2**64, -1, True, 1.0):
            with self.subTest(word=value), self.assertRaises(ValueError):
                rows = records()
                for row in rows:
                    row["words"][1] = value
                summarize(rows, "smoke")


if __name__ == "__main__":
    unittest.main()
