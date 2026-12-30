"""Collected process histograms for bounded ITCH replay service time."""
import argparse
import json
from math import exp, gcd, log, isfinite
import os
from pathlib import Path
import platform
import re
from statistics import median
import time

import build_probe as b
from build_probe import B, E, a, dense, prior, HERE, ROOT, tapes, CC, LANES, PASSES, SINKS, WIDTHS, check

VERSION = "FeedForge matches windows 1"
ARCHIVE = HERE / "measurements.zip"
REFS = json.loads((HERE / "references.json").read_bytes())
SEEDS = (0x5441494C01, 0x5441494C02, 0x5441494C03)
CELLS = tuple((cc, case+"-"+locality, sink, width)
              for cc in CC for case in tapes.CASES for locality in tapes.LOCALITIES for sink in SINKS
              for width in (WIDTHS if sink == "activity" and case == "dense" else (64,)))
QUANTILES = {"p50": 500, "p90": 900, "p99": 990, "p999": 999, "max": 1000}


def sources():
    files = [HERE / p for p in ("tapes.py", "tapes.json", "activity.hpp", "oracle.py", "references.json",
                                 "build_probe.py", "probe.cpp", "latency.py", "PROTOCOL.md")]
    return {**dense.sources(), **{str(p.relative_to(ROOT)): a.sha(p) for p in files}}


def verify_build(build):
    check(build["flags"] == b.FLAGS and build["sources"] == sources() and build["pins"] == dense.c.PINS
          and set(build["tools"]) == set(CC), "Build or source drift")
    bins = build["binaries"]
    check(set(bins) == {"-".join(j) for j in b.BUILDS}, "Missing probes")
    for cc, lane, sink, kind in b.BUILDS:
        row = bins["-".join((cc, lane, sink, kind))]
        inputs = list(REFS) if kind == "verify" else ["mixed-wide"]
        expected = []
        for i, tape in enumerate(inputs):
            compete = kind == "verify" and i == 0
            expected.append([tape, WIDTHS[(i+1)%3], compete, b.outputs(REFS[tape], sink, kind, compete)])
        check(row["audit"] == expected and re.fullmatch("[0-9a-f]{64}", row["sha256"]),
              "Invalid build evidence")


def seal(work, tools):
    build = dict(sources=sources(), flags=b.FLAGS, tools=b.dense.c.toolchain(tools), pins=dense.c.PINS,
                 binaries=json.loads((work / "binaries.json").read_bytes()))
    verify_build(build)
    B.write(work / "build.json", build)


def build_all(work, tools, jobs, cache):
    identity = sources()
    b.prepare(work, tools["gcc"], cache)
    check(b.references(work) == REFS, "Reference mismatch")
    b.compile_all(work, tools, jobs, REFS)
    check(identity == sources(), "Source drift during build")
    seal(work, tools)


def key(cell):
    return "/".join(map(str, cell))


def schedule(session):
    rng = prior.measure.splitmix64(SEEDS[session-1])
    squares = {}
    for cell in CELLS:
        names = sorted(LANES, key=lambda _: next(rng))
        rows = [[names[(i+j) % 4] for j in (0, 1, 3, 2)] for i in range(4)]
        squares[cell] = sorted(rows, key=lambda _: next(rng))
    for block in range(4):
        for cell in sorted(CELLS, key=lambda _: next(rng)):
            for position, lane in enumerate(squares[cell][block]):
                yield cell, block, position, lane


def metadata(build, session, cpu, slot):
    (cc, tape, sink, width), block, pos, lane = slot
    exe = f"{cc}-{lane}-{sink}-release"
    return dict(cc=cc, tape=tape, sha256=tapes.REFS[tape]["sha256"], sink=sink, width=width,
                compete=width == 64 and tape.startswith("dense-") and sink == "activity",
                phase=(session-1 + block) % 3, block=block+1, session=session, cpu=cpu,
                lane=lane, position=pos+1, exe=exe, binary=build["binaries"][exe]["sha256"])


def positive(v):
    return type(v) is int and v > 0


def histogram(items, size):
    check(isinstance(items, list) and 0 < len(items) <= size, "Empty or oversized distribution")
    prev = -1
    count = 0
    for tick, frequency in items:
        check(type(tick) is int and prev < tick < 1 << 64 and positive(frequency),
              "Invalid or unsorted bin")
        prev = tick
        count += frequency
    check(count == size, "Wrong window count")


def quantile(items, q):
    """Integer nearest rank for a quantile expressed in thousandths."""
    rank = (sum(n for _, n in items)*q + 999)//1000
    for value, n in items:
        rank -= n
        if rank <= 0:
            return value
    raise ValueError("Rank out of range")


def process(row, meta):
    check(all(row[k] == v for k, v in meta.items()), "Unexpected binary, input or schedule")
    ref = REFS[meta["tape"]]
    sink, width, compete = meta["sink"], meta["width"], meta["compete"]
    check(row["output"] == b.outputs(ref, sink, "release", compete), "Bad observer state")
    check(type(row["aux"]) is int and row["aux"] >= 0, "Invalid TSC_AUX")
    for k in ("faults", "context"):
        check(len(row[k]) == 2 and all(type(v) is int and v >= 0 for v in row[k]), "Invalid host data")
    for k in ("pre", "post"):
        check(len(row[k]) == 3 and all(positive(t) and positive(dt) for t, dt in row[k]), "Bad calibration")
    scales = [t/dt for t, dt in row["pre"] + row["post"]]
    scale = median(scales)
    elapsed = row["elapsed"]
    check(len(elapsed) == 3 and all(len(arr) == PASSES and all(map(positive, arr)) for arr in elapsed),
          "Missing full pass")
    n = tapes.FRAMES // width
    populations = {"windows": n*PASSES, "clock": n*PASSES}
    skipped = ref["shape"][str(width)]["no_callbacks"]
    if skipped:
        populations.update(without=skipped*PASSES, **{"with": (n-skipped)*PASSES})
    if compete:
        # The second call after a sweep cannot cross a pass boundary.
        populations.update(first=n, next=n-1, rest=(PASSES-2)*n+1)
    check(set(row) == set(meta) | set(populations) | {"aux", "output", "faults", "context", "pre",
                                                     "post", "elapsed"}, "Unexpected populations")
    for pop, size in populations.items():
        histogram(row[pop], size)
    if skipped:
        joined = dict(row["with"])
        for tick, count in row["without"]:
            joined[tick] = joined.get(tick, 0) + count
        check(joined == dict(row["windows"]), "Selection totals disagree")
    ticks = {pop: {q: quantile(row[pop], v) for q, v in QUANTILES.items()} for pop in populations}
    check(all(value > 0 for pop in ticks.values() for value in pop.values()), "Zero quantile")
    return dict(ticks=ticks, scale=scale, drift=(max(scales)-min(scales))/scale,
                grid=gcd(*(t for t, _ in row["clock"])), plain=median(elapsed[1])/tapes.FRAMES,
                instrumented=median(elapsed[0])/tapes.FRAMES, context=row["context"], faults=row["faults"])


def session_rows(rows, build, i, cpu):
    result = {}
    aux = set()
    for slot, row in zip(schedule(i), rows, strict=True):
        aux.add(row["aux"])
        dest = result.setdefault(key(slot[0]), {}).setdefault(slot[-1], [])
        dest.append(process(row, metadata(build, i, cpu, slot)))
    check(len(aux) == 1 and len(result) == len(CELLS), "Unstable AUX or missing cell")
    return result


def value(rec, metric, pop="windows", raw=False):
    if metric in ("plain", "instrumented"):
        return rec[metric]
    return rec["ticks"][pop][metric] / (1 if raw else rec["scale"])


def estimate(runs, cell, lane, metric, pop="windows"):
    groups = [run[cell][lane] for run in runs]
    if metric == "max":
        return max(value(r, metric, pop) for group in groups for r in group)
    return median(median(value(r, metric, pop) for r in group) for group in groups)


def paired(runs, cell, lane, base, metric="p99", pop="windows", other=None, control_pop=None):
    ratios = []
    wins = ties = 0
    for run in runs:
        xs = run[cell][lane]
        ys = run[other or cell][base]
        logs = []
        for x, y in zip(xs, ys, strict=True):
            left = value(x, metric, pop, True)
            right = value(y, metric, control_pop or pop, True)
            logs.append(log(left/right))
            wins += left < right
            ties += left == right
        ratios.append(exp(median(logs)))
    return dict(median=median(ratios), ratios=ratios, wins=wins, ties=ties,
                lead=max(ratios) <= .95 and wins >= 9, within=max(ratios) <= 1.05)


def reduce_runs(plan, files):
    check(plan["version"] == VERSION and plan["seeds"] == list(SEEDS) and
          re.fullmatch("[0-9a-f]{40}", plan["revision"]), "Protocol changed")
    verify_build(plan["build"])
    sessions = plan["sessions"]
    check(len(sessions) == len({s["host"]["cpu"] for s in sessions}) == 3, "Missing sessions")
    runs = []
    for i, record in enumerate(sessions, 1):
        cpu = record["host"]["cpu"]
        check(record["before"]["affinity"] == record["after"]["affinity"] == [cpu] and
              isfinite(record["elapsed"]) and record["elapsed"] > 0, "Affinity or timing drift")
        runs.append(session_rows(E.jsonl(files[f"run-{i}.jsonl"]), plan["build"], i, cpu))
    tests = {cell: {base: paired(runs, cell, "fused", base) for base in LANES if base != "fused"}
             for cell in runs[0]}
    return dict(runs=runs, p99=tests)


def verify(archive=ARCHIVE):
    files = E.read_zip(archive)
    check(set(files) == {"plan.json", "summary.json", "run-1.jsonl", "run-2.jsonl", "run-3.jsonl"},
          "Unexpected members")
    plan = json.loads(files["plan.json"])
    summary = reduce_runs(plan, files)
    check(prior.consistent(json.loads(files["summary.json"]), summary), "Summary drift")
    return plan, summary


def collect(work, out, cpus):
    check(len(set(cpus)) == len(cpus) == 3 and set(cpus) <= os.sched_getaffinity(0),
          "Select three distinct available CPUs")
    build = json.loads((work / "build.json").read_bytes())
    plan = dict(version=VERSION, seeds=list(SEEDS), revision=prior.checkout(), build=build, sessions=[])

    def intact():
        check(prior.checkout() == plan["revision"], "Checkout changed")
        verify_build(build)
        b.validate_inputs(work)
        check(dense.tree_hashes(work / "bin") ==
              {k: v["sha256"] for k, v in build["binaries"].items()}, "Executable drift")

    intact()
    out.mkdir(parents=True)
    for i, cpu in enumerate(cpus, 1):
        os.sched_setaffinity(0, {cpu})
        host = prior.machine(cpu)
        time.sleep(2)
        before = prior.snapshot()
        start = time.monotonic()
        path = out / f"run-{i}.jsonl"
        with path.open("x", buffering=1) as f:
            for j, slot in enumerate(schedule(i)):
                meta = metadata(build, i, cpu, slot)
                if j % 64 == 0:
                    print(prior.utc(), "session", i, "block", meta["block"], "process", j+1, flush=True)
                check(os.sched_getaffinity(0) == {cpu}, "Affinity drift")
                row = b.execute(work / "bin" / meta["exe"], work, meta["tape"], meta["width"],
                                meta["phase"], meta["compete"])
                check(set(row).isdisjoint(meta), "Unexpected probe fields")
                row.update(meta)
                process(row, meta)
                f.write(json.dumps(row, separators=(",", ":"))+"\n")
        plan["sessions"].append(dict(host=host, before=before, after=prior.snapshot(),
                                     elapsed=time.monotonic()-start))
        B.write(out / "plan.json", plan)
        intact()
    files = {p.name: p.read_bytes() for p in out.iterdir()}
    B.write(out/"summary.json", reduce_runs(plan, files))
    files["summary.json"] = (out/"summary.json").read_bytes()
    archive = out/"measurements.zip"
    E.write_zip(archive, files)
    verify(archive)
    print("Verified", archive, a.sha(archive))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    subs = cli.add_subparsers(dest="cmd", required=True)
    make = subs.add_parser("build")
    make.add_argument("--work", type=Path, required=True)
    make.add_argument("--cache", type=Path, help="Use a previous dense build for pinned sources and headers")
    make.add_argument("--gcc", default="g++")
    make.add_argument("--clang", default="clang++-19")
    make.add_argument("--jobs", type=int, default=4)
    run = subs.add_parser("collect")
    run.add_argument("--work", type=Path, required=True)
    run.add_argument("--out", type=Path, required=True)
    run.add_argument("--cpus", nargs=3, type=int, required=True)
    subs.add_parser("verify").add_argument("archive", nargs="?", type=Path, default=ARCHIVE)
    args = cli.parse_args()
    if args.cmd == "verify":
        verify(args.archive)
        print("Verified three complete sessions and all process histograms")
    else:
        check(platform.machine() == "x86_64" and platform.system() == "Linux", "Linux x86-64 required")
        if args.cmd == "build":
            build_all(args.work.resolve(), dict(gcc=args.gcc, clang=args.clang), args.jobs, args.cache)
        else:
            collect(args.work.resolve(), args.out.resolve(), args.cpus)
