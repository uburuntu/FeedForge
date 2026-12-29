"""Audit rehashed copies of the bundled ZIP offline. Never build or time a decoder."""
from functools import partial
from hashlib import sha256
from io import BytesIO
import json
import subprocess
import unittest
from unittest.mock import patch

import suite


def encode(obj):
    return json.dumps(obj, allow_nan=False).encode()


class SuiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = suite.E.read_zip(suite.PILOT)

    def repack(self, changes):
        # A fresh outer manifest ensures each test reaches the semantic checks.
        buf = BytesIO()
        suite.E.write_zip(buf, {**self.files, **changes})
        return buf

    def test_bundled_evidence(self):
        self.assertEqual(tuple(suite.verify()), suite.CASES)

    def test_published_comparisons(self):
        # Keep the README's paired counts tied to the two named collections.
        second = suite.E.read_zip(suite.HERE / "followups/cpu-4.zip")
        for data, cpu, flags, gcc, clang in ((self.files, 3, 865, 20, 36), (second, 4, 571, 24, 39)):
            self.assertEqual(json.loads(data["plan.json"])["host"]["cpu"], cpu)
            results = json.loads(data["summary.json"])
            replay = results["packed"]
            self.assertEqual(sum(len(v["flags"]) for c in replay.values() for v in c.values()), flags)
            for cc, count in (("gcc", gcc), ("clang", clang)):
                orders = [c["simd"]["vs"]["split"] for k, c in replay.items()
                          if k.startswith(cc+"/orders/")]
                self.assertEqual(sum(x["wins"] for x in orders), count)
                sparse = replay[cc+"/matches/2019-12-30-shuffled"]
                self.assertEqual(sparse["switch"]["vs"]["book"]["wins"], 0)
                for n in (32, 256):
                    self.assertEqual(results["batch"][f"{cc}/{n}"]["avx2"]["faster_pairs"], 8)
                for decoder in ("switch", "table"):
                    v = {r["lane"]: r["times"] for r in results["prefetch"]["rows"]
                         if (r["compiler"], r["decoder"], r["order"], r["kib"])
                         == (cc, decoder, "random", 131072)}
                    self.assertEqual(len(v["t0_16"]), 8)
                    for a, b, c in zip(v["t0_16"], v["addr16"], v["none"], strict=True):
                        self.assertLess(a, min(b, c))

    def test_member_set_and_disassembly(self):
        with self.assertRaisesRegex(ValueError, "file set"):
            suite.verify(self.repack({"extra.txt": b"extra"}))
        with self.assertRaisesRegex(ValueError, "disassembly changed"):
            suite.verify(self.repack({"prefetch/gcc.asm": b"nop\n"}))

    def test_affinity(self):
        for phase in ("before", "after"):
            plan = json.loads(self.files["plan.json"])
            plan["runs"]["batch"][phase]["affinity"] = [plan["host"]["cpu"] + 1]
            with self.subTest(phase=phase), self.assertRaisesRegex(ValueError, "Affinity drift"):
                suite.verify(self.repack({"plan.json": encode(plan)}))

    def test_manifest_and_header_binding(self):
        sub = json.loads(self.files["batch/build.json"])
        sub["headers"]["switch"] = "0" * 64
        changed = {"batch/build.json": encode(sub)}
        with self.assertRaisesRegex(ValueError, "manifest disagrees"):
            suite.verify(self.repack(changed))
        # Rehash the inner manifest too. The header must still match the pinned build.
        plan = json.loads(self.files["plan.json"])
        artifacts = plan["build"]["artifacts"]["batch"]
        artifacts["build.json"] = sha256(changed["batch/build.json"]).hexdigest()
        changed["plan.json"] = encode(plan)
        with self.assertRaisesRegex(ValueError, "Header manifest mismatch"):
            suite.verify(self.repack(changed))

    def test_dropped_and_reordered_trials(self):
        # Keep the real Python reducers. Capture stderr from expected failures only.
        capture = partial(subprocess.check_output, stderr=subprocess.PIPE)
        for name, drop in (("packed/raw.jsonl", True), ("batch/samples.jsonl", False),
                           ("prefetch/raw.jsonl", False)):
            lines = self.files[name].splitlines(keepends=True)
            if drop:
                lines.pop()
            else:
                lines[0], lines[1] = lines[1], lines[0]
            archive = self.repack({name: b"".join(lines)})
            with self.subTest(name=name), patch.object(subprocess, "check_output", capture):
                with self.assertRaises(subprocess.CalledProcessError) as error:
                    suite.verify(archive)
                self.assertIn(b"ValueError", error.exception.stderr)

    def test_changed_estimate(self):
        summary = json.loads(self.files["summary.json"])
        summary["prefetch"]["rows"][0]["ratio"] += 0.1
        with self.assertRaisesRegex(ValueError, "Saved estimates differ"):
            suite.verify(self.repack({"summary.json": encode(summary)}))


if __name__ == "__main__":
    unittest.main()
