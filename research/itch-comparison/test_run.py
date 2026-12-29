"""Archive replay, tamper detection and balanced ordering without network access."""
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from run import (ALL_PINS, FLAGS, FROZEN, HERE, INPUTS, LANES, MODES, PROJECTIONS,
                 analyze, checksums, code_hashes, dump, log, runner_hashes, validate)
from schedule import schedule
from test_analyze import records


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        self.case = INPUTS[0]
        cases = {}
        for name in INPUTS:
            frozen = FROZEN[name]
            cases[name] = {
                p: dict(passed=list(LANES), reference=dict(
                    frames=frozen["frames"], bytes=frozen["bytes"], words=[0, 1, 2, 3],
                    events=frozen["order_events" if p == "orders" else "match_events"]))
                for p in PROJECTIONS
            }
        build = dict(cases=cases, code=code_hashes(), flags=FLAGS, pins=ALL_PINS, compiler="test",
                     binaries={f"orders-{lane}-timed": lane for lane in LANES})
        plan = dict(mode="smoke", config=MODES["smoke"], projection="orders", suite="primary",
                    build=build, runner=runner_hashes(), revision="test",
                    host=dict(system="test", machine="test"))
        (self.out / "plan.json").write_text(dump(plan))
        with (self.out / "raw.jsonl").open("w") as rows:
            for row in records():
                row.update(case=self.case, projection="orders", executable=row["lane"],
                           input=FROZEN[self.case]["sha256"],
                           **cases[self.case]["orders"]["reference"])
                log(rows, row)
        with (self.out / "environment.jsonl").open("w") as env:
            for b in range(1, 7):
                for phase in ("before", "after"):
                    log(env, dict(phase=phase, case=self.case, projection="orders", session=1, block=b))
        summary, report = analyze(self.out)
        (self.out / "summary.json").write_text(dump(summary))
        (self.out / "report.md").write_text(report)
        (self.out / "SHA256SUMS").write_text(checksums(self.out))

    def test_valid_and_corrupted_report(self):
        validate(self.out)
        (self.out / "report.md").write_text("altered")
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            validate(self.out)
        (self.out / "SHA256SUMS").write_text(checksums(self.out))
        with self.assertRaisesRegex(ValueError, "report differs"):
            validate(self.out)

    def test_mismatched_row(self):
        raw = self.out / "raw.jsonl"
        lines = raw.read_text().splitlines()
        for key, value in [("executable", "other"), ("case", INPUTS[1]), ("projection", "matches"),
                           ("input", "other"), ("words", [0, 1, 0, 0])]:
            row = json.loads(lines[0])
            row[key] = value
            raw.write_text("\n".join([json.dumps(row), *lines[1:]]))
            with self.subTest(key=key), self.assertRaises(ValueError):
                analyze(self.out)

    def test_missing_block_snapshot(self):
        env = self.out / "environment.jsonl"
        env.write_text("\n".join(env.read_text().splitlines()[1:]))
        with self.assertRaisesRegex(ValueError, "incomplete"):
            analyze(self.out)

    def test_schedule_matches_published_plan(self):
        with (HERE / "schedule.csv").open() as csv_file:
            real = list(csv.reader(csv_file))[1:]
        self.assertEqual(real, [list(map(str, r)) for r in schedule()])


if __name__ == "__main__":
    unittest.main()
