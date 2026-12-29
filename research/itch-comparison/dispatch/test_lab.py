"""Exercise the checked-in Linux observations and Mac collection safeguards offline."""
from io import BytesIO
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import apple
import evidence as E
import lab


class LabTests(unittest.TestCase):
    def test_published_baseline(self):
        host, result = E.verify_archive(lab.BASELINE)
        self.assertEqual(host, "linux")
        self.assertEqual(len(result), 44)
        lab.verify_charts(result)
        controls = [v["lanes"]["table"] for k, v in result.items() if "/matches/2019-" in k]
        self.assertEqual([row["faster_pairs"] for row in controls], [10] * 4)
        with self.assertRaises(ValueError):
            E.verify_archive(lab.BASELINE, require_peers=True)

    def test_rehashed_observer_change(self):
        files = E.read_zip(lab.BASELINE)
        rows = files["native/raw.jsonl"].splitlines()
        changed = json.loads(rows[0])
        changed["words"][0] ^= 1
        rows[0] = json.dumps(changed).encode()
        files["native/raw.jsonl"] = b"\n".join(rows) + b"\n"
        files["native/SHA256SUMS"] = E.checksums({n: files["native/"+n] for n in E.S.FILES})
        buf = BytesIO()
        E.write_zip(buf, files)
        with self.assertRaisesRegex(ValueError, "mismatched observer"):
            E.verify_archive(buf)

    def test_power_snapshot_redaction(self):
        raw = dict(phase="after", utc="time", block=3, batt="Now drawing from 'AC Power'\n"
                   " -InternalBattery-0 (id=55555) 84%; charging; 0:50 remaining",
                   custom="AC Power:\n lowpowermode 0\n hibernatefile /Users/user/test",
                   therm="CPU_Speed_Limit = 85\n/path/thermal.log")
        clean = apple.clean_snapshot(raw)
        self.assertEqual(clean["batt"], "AC Power\n84%; charging")
        self.assertEqual(clean["custom"], "AC Power:\nlowpowermode 0")
        self.assertEqual(clean["therm"], "CPU_Speed_Limit = 85")
        self.assertEqual(clean, apple.clean_snapshot(clean))
        self.assertIn("55555", raw["batt"])
        self.assertEqual(lab.private_paths({"path": b"/Users/private", "safe": b"test"}), ["path"])

    def test_power_preconditions(self):
        for answers in (["Battery Power"], [None], ["AC Power", " lowpowermode 1\n"],
                        ["AC Power", " powermode 1\n"], ["AC Power", None]):
            with self.subTest(answers=answers), patch.object(apple.run, "probe", side_effect=answers):
                with self.assertRaises(ValueError):
                    apple.require_ac()
        with patch.object(apple.run, "probe", side_effect=["AC Power", " lowpowermode 0\n"]):
            apple.require_ac()

    def test_non_native_collection_stops_before_build(self):
        for host, arch in (("Darwin", "x86_64"), ("Linux", "arm64")):
            with patch.object(apple.platform, "system", return_value=host), \
                    patch.object(apple.platform, "machine", return_value=arch), \
                    patch.object(apple, "prepare") as prepare:
                with self.assertRaisesRegex(ValueError, "natively"):
                    lab.measure(None, 1, False)
                prepare.assert_not_called()


if __name__ == "__main__":
    unittest.main()
