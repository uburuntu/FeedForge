"""Post-pilot sensitivity check using the same binaries, longer batches and three lanes."""
import argparse
from itertools import permutations
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import time

import study as s

# Decided from the first session: repeat the primary cells and two early
# preservation misses. These are diagnostics, never replacements for the main run.
CELLS = [("clang", "matches", case) for case in s.PRIMARY] + [
    ("clang", "activity", s.DENSE_CASE), ("gcc", "orders", s.PRIMARY[0])]
LANES = ("replay", "default", "book")
CONFIG = dict(s.CONFIG, target_ns=50_000_000, floor_ns=25_000_000)
HERE = Path(__file__).resolve().parent
ARCHIVE = HERE / "sustained.zip"
REPORT = HERE / "SUSTAINED.md"


def schedule(session):
    rng = s.splitmix64(0xB1000 + session)
    orders = {cell: sorted(permutations(LANES), key=lambda _: next(rng)) for cell in CELLS}
    for block in range(6):
        for cell in sorted(CELLS, key=lambda _: next(rng)):
            for pos, lane in enumerate(orders[cell][block], 1):
                yield *cell, session, block + 1, pos, lane


def collect(work, out, build, cpus):
    s.check_build(work, build)
    s.check(set(cpus) <= os.sched_getaffinity(0), "CPUs unavailable")
    out.mkdir(parents=True)
    meta = dict(config=CONFIG, main=s.a.sha(s.ARCHIVE), script=s.a.sha(Path(__file__)),
                cpus=cpus, sessions=[])
    files = {}
    for session in range(1, 4):
        probes = s.probe(cpus)
        cpu = s.choose(probes)
        os.sched_setaffinity(0, {cpu})
        time.sleep(1)
        print(s.prior.utc(), "Session", session, "CPU", cpu, flush=True)
        path = out / f"{session}.jsonl"
        start = s.ticks(cpu)
        with path.open("x") as log:
            for slot in schedule(session):
                cc, obs, case, _, _, _, lane = slot
                ref = s.a.REFS[case][s.projection(obs)]["reference"]
                args = (ref["frames"], ref["events"], CONFIG["target_ns"],
                        CONFIG["warmups"], CONFIG["samples"])
                exe = work / "bin" / s.name((cc, obs, lane))
                cmd = [exe, s.a.input_file(work, case), *map(str, args)]
                s.check(os.sched_getaffinity(0) == {cpu}, "Affinity changed")
                row = s.metadata(slot, build["bins"], cpu)
                row.update(json.loads(subprocess.check_output(cmd)))
                print(json.dumps(row, separators=(",", ":")), file=log, flush=True)
        meta["sessions"].append(dict(cpu=cpu, probes=probes, ticks=s.delta(cpu, start)))
        files[path.name] = path.read_bytes()
    s.check_build(work, build)
    files["plan.json"] = json.dumps(meta, indent=2).encode()
    s.prior.E.write_zip(out / ARCHIVE.name, files)


def report(path, build):
    files = s.prior.E.read_zip(path)
    s.check(set(files) == {"plan.json", "1.jsonl", "2.jsonl", "3.jsonl"}, "Unexpected archive")
    plan = json.loads(files["plan.json"])
    s.check(plan["config"] == CONFIG and plan["main"] == s.a.sha(s.ARCHIVE) and
            plan["script"] == s.a.sha(Path(__file__)) and len(plan["sessions"]) == 3,
            "Sustained trial metadata changed")
    rows = ["# Sensitivity to longer timing windows", """[Original results](RESULTS.md) · [Raw data](sustained.zip)

After the first session, we chose the three primary Clang cases and two
early preservation misses. This follow-up uses the **same executables**
and raises the calibration target from 6 to 50 ms. The warning floor rises
from 3 to 25 ms. Each of three sessions uses all six permutations of Replay,
Default and itch-book, in randomized blocks. Each trial has one warm-up and
five recorded batches. The selection was informed by earlier data. These
18 pairs per comparison cannot replace or upgrade the original screens.

Ratios are Replay divided by its control. Each cell lists the three paired
wall-time ratios, their median and the count of faster pairs. Lower is better.
The thread clock is recorded as a diagnostic. All 270 processes are retained.""",
            "| Workload | vs Default | vs itch-book |", "|---|---|---|"]
    sessions, notes = [], []
    for number, meta in enumerate(plan["sessions"], 1):
        cpu = meta["cpu"]
        s.check([p["cpu"] for p in meta["probes"]] == plan["cpus"] and
                s.choose(meta["probes"]) == cpu, "Bad affinity")
        samples = {cell: {lane: [] for lane in LANES} for cell in CELLS}
        warned = 0
        raw = s.prior.E.jsonl(files[f"{number}.jsonl"])
        for slot, row in zip(schedule(number), raw, strict=True):
            elapsed, _, warnings = s.check_row(row, slot, build["bins"], cpu)
            samples[slot[:3]][slot[-1]].append(elapsed)
            warned += bool(warnings)
        sessions.append(samples)
        notes.append(f"- Session {number} on CPU {cpu} had {s.stolen(meta['ticks']):.1%} "
                     f"stolen ticks and {warned}/90 processes with timing warnings.")
    for cell in CELLS:
        line = [" / ".join(cell)]
        for control in LANES[1:]:
            ratios = [s.ratio(r[cell]["replay"], r[cell][control]) for r in sessions]
            vals = [r["ratio"] for r in ratios]
            wins = sum(r["faster"] for r in ratios)
            line.append(" · ".join(f"{v:.3f}" for v in vals) + f" → **{median(vals):.3f}×** ({wins}/18)")
        rows.append("| " + " | ".join(line) + " |")
    return "\n\n".join(rows[:2]) + "\n\n" + "\n".join(rows[2:]) + "\n\n" + "\n".join(notes) + "\n"


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--work", type=Path, help="Reuse the main experiment's binary directory")
    cli.add_argument("--out", type=Path, help="New collection directory")
    cli.add_argument("--cpus", type=int, nargs="+")
    cli.add_argument("--write", action="store_true", help="Regenerate the published table")
    args = cli.parse_args()
    build = json.loads(s.prior.E.read_zip(s.ARCHIVE)["plan.json"])["build"]
    s.validate_build(build)
    if args.work:
        if not args.out or not args.cpus:
            cli.error("Pass --work, --out and --cpus together")
        collect(args.work.resolve(), args.out.resolve(), build, args.cpus)
        return
    # Use the original row verifier with the longer calibration and warning floors.
    s.CONFIG = CONFIG
    text = report(ARCHIVE, build)
    if args.write:
        REPORT.write_text(text)
    else:
        s.check(REPORT.read_text() == text, "Sustained timing table changed")
    print("Verified 270 longer-window observations and their matched comparisons.")


if __name__ == "__main__":
    main()
