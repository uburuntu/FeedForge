"""Build, collect and verify the sparse replay study on Linux x86-64."""
import argparse
import json
import os
from pathlib import Path
import platform
import re
import subprocess as sp
import sys
import tempfile
import time

import adapters as a
import emitter
import measure
import mechanism
from cases import ROOT, HERE, STUDY, OLD, PINS, check, digest, prepare

PERF = HERE.parent / "itch-performance"
sys.path.insert(0, str(PERF))
from lab import B, E, checkout, consistent, snapshot, toolchain, tree_hashes, utc

PILOT = HERE / "measurements.zip"
VERSION = "FeedForge sparse replay v1"
PINNED = json.loads((HERE / "headers.json").read_bytes())


def sources():
    files = [HERE / f for f in (
        "adapters.py", "bench.py", "cases.py", "emitter.py", "emitter.patch", "guard.cpp",
        "headers.json", "measure.py", "mechanism.py", "references.json", "skip.inc",
        "policy.py", "policy.cpp")]
    files += [PERF / "lab.py", OLD / "packed/references.json", ROOT / "tests/reference/itch50_oracle.hpp",
              ROOT / "pipelines/all_messages.toml", ROOT / "generated/include" / a.HEADERS["orders"],
              ROOT / "generated/include/feedforge/generated/nasdaq/itch50_all.hpp",
              STUDY / "dispatch/conformance/replay.cpp", STUDY / "dispatch/baseline/conformance.json"]
    files += [STUDY / name for name in (
        "sources.json", "preflight.py", "codegen.py", "book.cpp", "analyze.py", "schedule.py",
        "run.py", "dispatch/evidence.py", "dispatch/study.py")]
    return {**B.sources(), **{str(p.relative_to(ROOT)): a.sha(p) for p in sorted(files)}}


def machine(cpu):
    root = Path(f"/sys/devices/system/cpu/cpu{cpu}/cache")
    caches = [{k: (d / k).read_text().strip() for k in
               ("type", "level", "size", "coherency_line_size", "shared_cpu_list")}
              for d in sorted(root.glob("index*"))]
    entries = Path("/proc/cpuinfo").read_text().strip().split("\n\n")
    chips = [dict(tuple(s.strip() for s in line.split(":", 1)) for line in entry.splitlines()
                  if ":" in line) for entry in entries]
    chip = next(r for r in chips if int(r["processor"]) == cpu)
    flags = set(chip["flags"].split())
    check("ssse3" in flags, "Requires SSSE3 to match the previous compilation target")
    quota = Path("/sys/fs/cgroup/cpu.max")
    return dict(cpu=cpu, model=chip["model name"], caches=caches, release=platform.release(),
                python=platform.python_version(), hypervisor="hypervisor" in flags,
                quota=quota.read_text().strip() if quota.is_file() else None)


def validate_checks(binaries):
    check(set(binaries) == {"-".join(t) for t in a.BUILDS}, "Missing adapters")
    for task in a.BUILDS:
        cc, proj, lane, kind = task
        record = binaries["-".join(task)]
        expected = (a.GUARD if kind == "guard" else a.STREAM[proj] if kind == "stream"
                    else [k for k, v in a.REFS.items() if proj in v])
        check(record["passed"] == expected and re.fullmatch("[0-9a-f]{64}", record["sha256"]),
              "Build check missing")


def artifacts(work):
    a.validate_inputs(work)
    binaries = json.loads((work / "binaries.json").read_bytes())
    validate_checks(binaries)
    check(tree_hashes(work / "headers") == PINNED["headers"], "Header drift")
    check(tree_hashes(work / "bin") == {k: v["sha256"] for k, v in binaries.items()},
          "Replay executables changed")
    return dict(binaries=binaries, generators={name: a.sha(work / ("feedforgec-"+name))
                                             for name in a.TREATMENTS},
                profiles=tree_hashes(work / "profiles"), sources=sources())


def seal(work, compilers):
    import policy
    profile = mechanism.verify(work / "profiles")
    check(profile["lanes"] == list(a.LANES), "Missing profile")
    extra = {cc: policy.verify(work, cxx) for cc, cxx in compilers.items()}
    check(extra == PINNED["policy"], "Additional policy results changed")
    B.write(work / "build.json", dict(compilers=toolchain(compilers), pins=PINS,
                                     calls=extra, flags=a.FAST, sanitizer=a.SAN, **artifacts(work)))


def build(work, compilers, jobs):
    code = sources()
    prepare(work, compilers["gcc"])
    emitter.generate(work, compilers["gcc"])
    a.build(work, compilers, jobs)
    mechanism.collect(work / "bin", work / "inputs", work / "profiles", list(a.LANES), jobs)
    check(code == sources(), "Source drift")
    seal(work, compilers)


def validate_build(work, info):
    check(all(info[k] == v for k, v in artifacts(work).items()), "Build identity drift")


def collect(work, dest, cpus):
    check(len(cpus) == len(measure.SEEDS) == len(set(cpus))
          and set(cpus) <= os.sched_getaffinity(0), "Choose three distinct, permitted logical CPUs")
    revision = checkout()
    info = json.loads((work / "build.json").read_bytes())
    validate_build(work, info)
    dest.mkdir(parents=True)
    plan = dict(version=VERSION, revision=revision, build=info, runs=[],
                config=measure.CONFIG, seeds=list(measure.SEEDS))
    for idx, cpu in enumerate(cpus, 1):
        print(utc(), "Collecting", idx, cpu, flush=True)
        os.sched_setaffinity(0, {cpu})
        host = machine(cpu)
        time.sleep(2)
        before = snapshot()
        start = time.monotonic()
        measure.collect(work, dest/f"run-{idx}.jsonl", info["binaries"], idx, cpu)
        plan["runs"].append(dict(host=host, before=before, after=snapshot(), elapsed=time.monotonic()-start))
        B.write(dest / "plan.json", plan)
        validate_build(work, info)
        check(revision == checkout(), "Checkout changed during collection")
    raw = {f"run-{i}.jsonl": (dest/f"run-{i}.jsonl").read_bytes() for i in (1, 2, 3)}
    summary = reduce_runs(plan, raw)
    B.write(dest / "summary.json", summary)
    files = {**raw, "plan.json": (dest/"plan.json").read_bytes(),
             "summary.json": (dest/"summary.json").read_bytes()}
    files.update({"profiles/"+k: (work/"profiles"/k).read_bytes() for k in info["profiles"]})
    archive = dest / "measurements.zip"
    E.write_zip(archive, files)
    verify(archive)
    print("Verified", archive, a.sha(archive))


def reduce_runs(plan, raw):
    info = plan["build"]
    check(plan["version"] == VERSION and re.fullmatch("[0-9a-f]{40}", plan["revision"])
          and plan["config"] == measure.CONFIG and plan["seeds"] == list(measure.SEEDS),
          "Protocol changed")
    check(info["sources"] == sources() and info["flags"] == a.FAST and info["sanitizer"] == a.SAN
          and info["pins"] == PINS and info["calls"] == PINNED["policy"]
          and set(info["compilers"]) == set(a.CC) and set(info["generators"]) == set(a.TREATMENTS),
          "Inputs or compiler settings changed")
    validate_checks(info["binaries"])
    runs = plan["runs"]
    check(len(runs) == len({r["host"]["cpu"] for r in runs}) == 3, "Incomplete replication")
    sessions = []
    for i, r in enumerate(runs, 1):
        cpu = r["host"]["cpu"]
        check(r["elapsed"] > 0 and r["before"]["affinity"] == r["after"]["affinity"] == [cpu],
              "Affinity drift")
        rows = E.jsonl(raw[f"run-{i}.jsonl"])
        sessions.append(measure.session_rows(rows, info["binaries"], i, cpu))
    return measure.summarize(sessions)


def verify(archive=PILOT):
    data = E.read_zip(archive)
    plan = json.loads(data["plan.json"])
    info = plan["build"]
    profiles = info["profiles"]
    expected = {"plan.json", "summary.json", "run-1.jsonl", "run-2.jsonl", "run-3.jsonl"}
    check(set(data) == expected | {"profiles/"+k for k in profiles}, "Unexpected members")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, sha in profiles.items():
            check(re.fullmatch(r"[\w-]+\.(asm|json|out)", name), "Unexpected filename")
            content = data["profiles/"+name]
            check(digest(content) == sha, "Profile changed")
            (root / name).write_bytes(content)
        attribution = mechanism.verify(root)
        check(attribution["lanes"] == list(a.LANES), "Profile lanes changed")
        for row in attribution["rows"]:
            key = f'{row["compiler"]}-matches-{row["lane"]}-timed'
            check(row["binary_sha256"] == info["binaries"][key]["sha256"], "Executable mismatch")
    result = reduce_runs(plan, data)
    check(consistent(json.loads(data["summary.json"]), result), "Summary differs from raw observations")
    return plan, result, attribution


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    subs = p.add_subparsers(dest="cmd", required=True)
    make = subs.add_parser("build")
    make.add_argument("--work", type=Path, required=True)
    make.add_argument("--gcc", default="g++")
    make.add_argument("--clang", default="clang++-19")
    make.add_argument("--jobs", type=int, default=4)
    run = subs.add_parser("collect")
    run.add_argument("--work", type=Path, required=True)
    run.add_argument("--out", type=Path, required=True)
    run.add_argument("--cpus", nargs=3, type=int, required=True)
    audit = subs.add_parser("verify")
    audit.add_argument("archive", nargs="?", type=Path, default=PILOT)
    args = p.parse_args()
    if args.cmd == "verify":
        verify(args.archive)
        print("Verified three matched sessions and the linked branch profiles")
    else:
        check(platform.machine() == "x86_64" and platform.system() == "Linux", "Requires Linux x86-64")
        if args.cmd == "build":
            build(args.work.resolve(), {"gcc": args.gcc, "clang": args.clang}, args.jobs)
        else:
            collect(args.work.resolve(), args.out.resolve(), args.cpus)
