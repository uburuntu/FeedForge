"""Offline checks for the bundled evidence, including rehashed negative cases."""
import io
import json
import unittest

import report
import lab


class EvidenceTests(unittest.TestCase):
    def test_derived_values(self):
        self.assertTrue(lab.consistent({"a": [1.0000000000000002]}, {"a": [1.0]}))
        self.assertFalse(lab.consistent([True, 2], [1, 2]))
        self.assertFalse(lab.consistent([1.0], [1.000000001]))
        self.assertFalse(lab.consistent(float("nan"), float("nan")))
        self.assertFalse(lab.consistent({"a": 1}, {"a": 1, "b": 2}))

    def test_link_between_outer_and_per_run_manifests(self):
        data = lab.E.read_zip(lab.PILOT)
        for section in lab.CASES:
            with self.subTest(section=section):
                path = section + ("/build.json" if section == "tails" else "/plan.json")
                obj = json.loads(data[path])
                obj["flags"] = ["-O0"]
                buf = io.BytesIO()
                lab.E.write_zip(buf, {**data, path: json.dumps(obj).encode()})
                with self.assertRaisesRegex(ValueError, "manifest disagrees"):
                    lab.verify(buf)

    def test_changed_summary_with_new_checksums(self):
        data = lab.E.read_zip(lab.PILOT)
        changed = json.loads(data["summary.json"])
        changed["footprint"]["rows"][0]["ratio"] = 0.001
        buf = io.BytesIO()
        lab.E.write_zip(buf, {**data, "summary.json": json.dumps(changed).encode()})
        with self.assertRaisesRegex(ValueError, "Saved estimates differ"):
            lab.verify(buf)

    def test_published_counts_and_block_ties(self):
        results = []
        for name in (lab.PILOT, lab.HERE / "followups/cpu-1.zip", lab.HERE / "followups/cpu-4.zip"):
            data = lab.E.read_zip(name)
            results.append(json.loads(data["summary.json"]))
            self.assertEqual(len(data["timestamp/raw.jsonl"].splitlines()), 704)
            self.assertEqual(len(data["footprint/raw.jsonl"].splitlines()), 288)
            self.assertEqual(len(data["tails/histograms.jsonl"].splitlines()), 64)
        replay = [v["paired_ratio"] for s in results for k, d in s["timestamp"].items()
                  if k in ("clang/shuffled", "clang/grouped")
                  for lane, v in d["lanes"].items() if lane != "stock"]
        self.assertEqual(len(replay), 18)
        self.assertTrue(all(r < 1 for r in replay))
        self.assertEqual(sum(r["wins"] for s in results for r in s["footprint"]["rows"]), 829)
        for pop, expect in [("selected", (0, 95, 1)), ("skipped", (96, 0, 0)), ("all", (39, 57, 0))]:
            counts = [report.pairs(s["tails"], pop, "p99") for s in results]
            self.assertEqual(tuple(map(sum, zip(*counts))), expect)


if __name__ == "__main__":
    unittest.main()
