"""Build, time and verify the dense replay study on Linux x86-64."""
import argparse
import json
import os
from pathlib import Path
import platform
import re
import time

import emit as c
from emit import prior, a, B, HERE, REFS, LANES, check, tree_hashes
import adaptive as previous
import design as d

# Run the frozen eight-way scheduler and reducer in a dedicated process.
# Keep the order of inputs stable for both a cache hit and a fresh build.
REFS.update(c.populations.REFS)
CASES = tuple(k for k, v in REFS.items()
              if "matches" in v and k not in ("order8", "shared22", "coverage23"))
d.CELLS = tuple((cc, "matches", k) for cc in a.CC for k in CASES)
d.LANES = LANES
d.PRIMARY = "fused"
d.SEEDS = (0x444E5301, 0x444E5302, 0x444E5303)
E = prior.E
ARCHIVE = HERE / "measurements.zip"
VERSION = "FeedForge dense replay v1"


def sources():
    files = [HERE / f for f in (
        "dense.py", "dense.inc", "dense.patch", "emit.py", "fields.cpp", "sink.cpp",
        "populations.json", "populations.py", "headers.json", "PROTOCOL.md")]
    return {**previous.sources(), **{str(p.relative_to(c.ROOT)): a.sha(p) for p in files}}


def artifacts(work):
    a.validate_inputs(work)
    bins = json.loads((work / "binaries.json").read_bytes())
    check(tree_hashes(work / "bin") == {k: v["sha256"] for k, v in bins.items()}, "Binary drift")
    return dict(binaries=bins, sources=sources(), headers=tree_hashes(work / "headers"),
                generators={k: a.sha(work / ("feedforgec-" + k)) for k in c.POLICIES},
                policies=json.loads((work / "policies.json").read_bytes()))


def validate(info):
    pins = json.loads((HERE / "headers.json").read_bytes())
    check(info["sources"] == sources() and info["flags"] == a.FAST and info["sanitizer"] == a.SAN
          and info["headers"] == pins["headers"] and info["pins"] == c.PINS
          and info["policies"] == {cc: pins["policies"] for cc in a.CC}
          and set(info["compilers"]) == set(a.CC) and set(info["generators"]) == set(c.POLICIES),
          "Study identity mismatch")
    bins = info["binaries"]
    check(set(bins) == {"-".join(t) for t in c.BUILDS}, "Missing binaries")
    for task in c.BUILDS:
        cc, proj, lane, kind = task
        row = bins["-".join(task)]
        checks = dict(guard=a.GUARD, stream=a.STREAM[proj], **{k: v[1] for k, v in c.EXTRA.items()})
        expected = checks.get(kind, [k for k, v in REFS.items() if proj in v])
        check(row["passed"] == expected and re.fullmatch("[0-9a-f]{64}", row["sha256"]),
              "Validation evidence changed")


def seal(work, compilers):
    info = dict(compilers=c.toolchain(compilers), flags=a.FAST, sanitizer=a.SAN,
                pins=c.PINS, **artifacts(work))
    validate(info)
    B.write(work / "build.json", info)


def build(work, compilers, jobs, cache):
    initial = sources()
    c.setup(work, compilers["gcc"], cache)
    c.compile_all(work, compilers, jobs)
    check(initial == sources(), "Source drift")
    seal(work, compilers)


def collect(work, dest, cpus):
    check(len(cpus) == len(d.SEEDS) == len(set(cpus)) and set(cpus) <= os.sched_getaffinity(0),
          "Choose three distinct allowed CPUs")
    info = json.loads((work / "build.json").read_bytes())
    revision = prior.checkout()

    def intact():
        check(revision == prior.checkout() and all(info[k] == v for k, v in artifacts(work).items()),
              "Source, compiler output or input changed")

    intact()
    validate(info)
    dest.mkdir(parents=True)
    plan = dict(version=VERSION, revision=revision, build=info, runs=[],
                config=d.CONFIG, seeds=list(d.SEEDS), primary=d.PRIMARY)
    for idx, cpu in enumerate(cpus, 1):
        os.sched_setaffinity(0, {cpu})
        host = prior.machine(cpu)
        time.sleep(2)
        before = prior.snapshot()
        start = time.monotonic()
        d.collect(work, dest / f"run-{idx}.jsonl", info["binaries"], idx, cpu)
        plan["runs"].append(dict(host=host, before=before, after=prior.snapshot(),
                                 elapsed=time.monotonic() - start))
        B.write(dest / "plan.json", plan)
        intact()
    files = {name: (dest / name).read_bytes() for name in members() - {"summary.json"}}
    summary = reduce_runs(plan, files)
    B.write(dest / "summary.json", summary)
    files["summary.json"] = (dest / "summary.json").read_bytes()
    archive = dest / "measurements.zip"
    E.write_zip(archive, files)
    verify(archive)
    print("Verified", archive, a.sha(archive))


def members():
    return {"plan.json", "summary.json", "run-1.jsonl", "run-2.jsonl", "run-3.jsonl"}


def reduce_runs(plan, data):
    check(plan["version"] == VERSION and re.fullmatch("[0-9a-f]{40}", plan["revision"])
          and plan["config"] == d.CONFIG and plan["primary"] == d.PRIMARY
          and plan["seeds"] == list(d.SEEDS), "Protocol changed")
    validate(plan["build"])
    runs = plan["runs"]
    check(len(runs) == len({r["host"]["cpu"] for r in runs}) == 3, "Incomplete replication")
    result = []
    for i, r in enumerate(runs, 1):
        cpu = r["host"]["cpu"]
        check(r["elapsed"] > 0 and r["before"]["affinity"] == r["after"]["affinity"] == [cpu],
              "Affinity drift")
        result.append(d.session_rows(E.jsonl(data[f"run-{i}.jsonl"]), plan["build"]["binaries"], i, cpu))
    return d.summarize(result)


def verify(archive=ARCHIVE):
    data = E.read_zip(archive)
    check(set(data) == members(), "Unexpected members")
    plan = json.loads(data["plan.json"])
    summary = reduce_runs(plan, data)
    check(prior.consistent(json.loads(data["summary.json"]), summary), "Summary drift")
    return plan, summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    subs = cli.add_subparsers(dest="action", required=True)
    make = subs.add_parser("build")
    make.add_argument("--work", type=Path, required=True)
    make.add_argument("--cache", type=Path, help="Optional previous adaptive build for pinned inputs and headers")
    make.add_argument("--gcc", default="g++")
    make.add_argument("--clang", default="clang++-19")
    make.add_argument("--jobs", type=int, default=4)
    run = subs.add_parser("collect")
    run.add_argument("--work", type=Path, required=True)
    run.add_argument("--out", type=Path, required=True)
    run.add_argument("--cpus", nargs=3, type=int, required=True)
    subs.add_parser("verify").add_argument("archive", nargs="?", type=Path, default=ARCHIVE)
    args = cli.parse_args()
    if args.action == "verify":
        verify(args.archive)
        print("Verified three balanced sessions on 18 matches inputs")
    else:
        check(platform.machine() == "x86_64" and platform.system() == "Linux", "Linux x86-64 only")
        if args.action == "build":
            build(args.work.resolve(), {"gcc": args.gcc, "clang": args.clang}, args.jobs, args.cache)
        else:
            collect(args.work.resolve(), args.out.resolve(), args.cpus)
