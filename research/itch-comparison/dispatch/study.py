#!/usr/bin/env python3
"""Collect a randomized, position-balanced Linux dispatch pilot or verify its archive offline."""
import argparse
from collections import Counter, defaultdict
import json
from math import exp, log
import os
from pathlib import Path
from statistics import median
import subprocess as sp

from build import COMPILERS, FF, HERE, LANES, PROJECTIONS, STUDY, check_inputs, sha, sources, write
from inputs import RATES_BP, MIXES
from analyze import process_time, validate
from corpus import check, splitmix64
from run import host_info, utc

CONFIG = dict(target_ns=6_000_000, warmups=2, samples=5, floor_ns=3_000_000)
SEED = 0x4449535041544348
FILES = ("plan.json", "raw.jsonl", "summary.json")


def workloads():
    result = [(f"sweep-{bp:05d}-{order}", "matches")
              for bp in RATES_BP for order in ("shuffled", "grouped")]
    return result + [(f"{day}-shuffled", p) for day in MIXES for p in PROJECTIONS]


def schedule():
    rng = splitmix64(SEED)

    def permute(values):
        result = list(values)
        for i in range(len(result) - 1, 0, -1):
            j = next(rng) % (i + 1)
            result[i], result[j] = result[j], result[i]
        return result

    plans = {}
    for family in COMPILERS:
        for case, projection in workloads():
            labels = permute(LANES)
            rows = [[labels[(x + k) % 5] for x in (0, 1, 4, 2, 3)] for k in range(5)]
            # Five treatments need the reversed sequences as well.
            rows += [r[::-1] for r in rows]
            check(all(set(Counter(col).values()) == {2} for col in zip(*rows)), "positions")
            pairs = Counter((a, b) for row in rows for a, b in zip(row, row[1:]))
            check(len(pairs) == 20 and set(pairs.values()) == {2}, "predecessors")
            plans[family, case, projection] = permute(rows)
    for i in range(10):
        for key in permute(plans):
            for pos, lane in enumerate(plans[key][i], 1):
                yield (*key, i + 1, pos, lane)


def scripts():
    return {f.name: sha(f) for f in (HERE / "study.py", STUDY / "analyze.py", STUDY / "run.py")}


def identity(plan, slot):
    family, case, p, block, pos, lane = slot
    name = f"{family}-{p}-{lane}"
    build = plan["build"]
    item = build["inputs"][case]
    return dict(compiler=family, case=case, projection=p, session=1, block=block, position=pos,
                lane=lane, input=item["sha256"], executable=build["binaries"][name]["sha256"])


def verify_row(plan, row, slot):
    fields = identity(plan, slot)
    check(all(row[k] == v for k, v in fields.items()), f"{slot}: incorrect process identity")
    ref = plan["build"]["inputs"][row["case"]][row["projection"]]["reference"]
    check(all(row[k] == v for k, v in ref.items()), f"{slot}: mismatched observer")
    validate(row, (1, *slot[-3:]), CONFIG, allow_zero_events=slot[1].startswith("sweep-00000-"))


def summarize(plan, rows):
    check(plan["config"] == CONFIG and plan["seed"] == SEED, "configuration mismatch")
    check(plan["build"]["sources"] == sources() and plan["scripts"] == scripts(),
          "analyze using the archived source revision")
    timings = defaultdict(lambda: defaultdict(list))
    warnings = defaultdict(list)
    for slot, row in zip(schedule(), rows, strict=True):
        verify_row(plan, row, slot)
        family, case, p, _, _, lane = slot
        key = f"{family}/{p}/{case}"
        timings[key][lane].append(process_time(row, CONFIG, warnings[key]))
    summary = {}
    for key, values in sorted(timings.items()):
        by_lane = {}
        for lane in LANES:
            times = values[lane]
            paired = [x / y for x, y in zip(times, values["switch"], strict=True)]
            center = median(times)
            by_lane[lane] = dict(ns_per_frame=center,
                                 relative_mad=median(abs(t - center) for t in times) / center,
                                 paired_ratio=exp(median(map(log, paired))),
                                 faster_pairs=sum(x < 1 for x in paired), pairs=paired)
        summary[key] = dict(lanes=by_lane, warnings=warnings[key])
    return summary


def checksums(out):
    return "".join(f"{sha(out / name)}  {name}\n" for name in FILES)


def verify(out):
    check((out / "SHA256SUMS").read_text() == checksums(out), "checksum mismatch")
    plan = json.loads((out / "plan.json").read_text())
    with (out / "raw.jsonl").open() as file:
        result = summarize(plan, map(json.loads, file))
    check(result == json.loads((out / "summary.json").read_text()), "summary mismatch")
    print("Verified", len(result), "compiler/workload combinations")


def collect(root, out, cpu):
    check(cpu in os.sched_getaffinity(0), "choose an available Linux CPU")
    os.sched_setaffinity(0, {cpu})
    build = json.loads((root / "build.json").read_text())
    check(build["sources"] == sources(), "rebuild after source changes")
    check_inputs(root, build["inputs"])
    check(not sp.check_output(["git", "status", "--porcelain", "--", "."], cwd=STUDY),
          "commit study sources first and keep outputs in results/ or outside the repo")
    revision = sp.check_output(["git", "rev-parse", "HEAD"], cwd=FF, text=True).strip()
    plan = dict(config=CONFIG, build=build, scripts=scripts(), seed=SEED, revision=revision,
                start=utc(), host=host_info())
    out.mkdir(parents=True, exist_ok=False)
    write(out / "plan.json", plan)
    with (out / "raw.jsonl").open("x") as raw:
        for i, slot in enumerate(schedule()):
            family, case, p, block, pos, lane = slot
            if i % 55 == 0:
                print(utc(), i, "completed, round", block, flush=True)
            exe = root / "bin" / f"{family}-{p}-{lane}"
            fields = identity(plan, slot)
            check(sha(exe) == fields["executable"], "binary changed")
            ref = build["inputs"][case][p]["reference"]
            args = [ref["frames"], ref["events"], CONFIG["target_ns"], CONFIG["warmups"],
                    CONFIG["samples"]]
            start = utc()
            data = root / "inputs" / f"{case}.bin"
            row = json.loads(sp.check_output([exe, data, *map(str, args)]))
            row.update(**fields, started=start, ended=utc(), load=os.getloadavg())
            print(json.dumps(row, separators=(",", ":")), file=raw, flush=True)
            verify_row(plan, row, slot)
    check_inputs(root, build["inputs"])
    with (out / "raw.jsonl").open() as raw:
        write(out / "summary.json", summarize(plan, map(json.loads, raw)))
    (out / "SHA256SUMS").write_text(checksums(out))
    verify(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="cmd", required=True)
    run = cmd.add_parser("collect")
    run.add_argument("--build", required=True, type=Path)
    run.add_argument("--out", required=True, type=Path)
    run.add_argument("--cpu", required=True, type=int)
    cmd.add_parser("verify").add_argument("path", type=Path)
    options = parser.parse_args()
    if options.cmd == "collect":
        collect(options.build.resolve(), options.out.resolve(), options.cpu)
    else:
        verify(options.path)
