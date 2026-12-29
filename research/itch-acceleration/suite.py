"""Build and audit the Linux x86-64 ITCH acceleration experiments."""
import argparse
import json
import os
from pathlib import Path
import platform
import re
import subprocess as sp
import sys
from tempfile import TemporaryDirectory
import time
from zipfile import BadZipFile

HERE = Path(__file__).resolve().parent
PERF = HERE.parent / "itch-performance"
sys.path.insert(0, str(PERF))
import lab
from lab import B, E, check, checkout, consistent, snapshot, tree_hashes, utc
from prepare_inputs import ROOT, STUDY, REFS, prepare

CASES = ("packed", "batch", "prefetch")
VERSION = "FeedForge x86 acceleration 1"
PILOT = HERE / "measurements.zip"


def sources():
    paths = [HERE / "suite.py", HERE / "prepare_inputs.py", HERE / "packed/references.json",
             ROOT / "tests/reference/itch50_oracle.hpp", STUDY / "dispatch/conformance/replay.cpp",
             STUDY / "dispatch/baseline/conformance.json", PERF / "lab.py"]
    for folder in [STUDY, PERF / "footprint", *(HERE / name for name in CASES)]:
        paths.extend(p for p in folder.iterdir() if p.suffix in (".py", ".cpp", ".hpp", ".json")
                     and not p.name.startswith("test_"))
    return {**lab.sources(), **{str(p.relative_to(ROOT)): B.sha(p) for p in sorted(paths)}}


def module(name, action, *args):
    check(name in CASES, "Unknown experiment")
    return lab.module(HERE / name, action, *args)


def attest(work):
    headers = {"headers/"+k: v for k, v in tree_hashes(work / "headers").items()}
    check(E.fingerprint(headers) == E.PINS["headers"], "Decoder headers changed")
    check(tree_hashes(work / "inputs") == {k+".bin": v["sha256"] for k, v in REFS.items()},
          "Corpus mismatch")
    return dict(sources=sources(), headers=headers,
                artifacts={name: tree_hashes(work / name) for name in CASES})


def cpu_info(cpu):
    cache = Path(f"/sys/devices/system/cpu/cpu{cpu}/cache")
    caches = [{k: (d / k).read_text().strip() for k in
               ("type", "level", "size", "coherency_line_size", "shared_cpu_list")}
              for d in sorted(cache.glob("index*"))]
    cpus = Path("/proc/cpuinfo").read_text().strip().split("\n\n")
    records = [dict(tuple(s.strip() for s in line.split(":", 1)) for line in entry.splitlines()
                    if ":" in line) for entry in cpus]
    chip = next(r for r in records if int(r["processor"]) == cpu)
    flags = set(chip["flags"].split())
    check({"ssse3", "avx2"} <= set(flags), "Experiments require SSSE3 and AVX2")
    quota = Path("/sys/fs/cgroup/cpu.max")
    return dict(cpu=cpu, machine=platform.machine(), system=platform.system(), release=platform.release(),
                python=platform.python_version(), model=chip["model name"], caches=caches,
                flags=sorted(flags & {"ssse3", "avx2", "hypervisor"}),
                quota=quota.read_text().strip() if quota.is_file() else None)


def build(work, compilers):
    check(platform.system() == "Linux" and platform.machine() == "x86_64", "Use Linux x86-64")
    cpu_info(min(os.sched_getaffinity(0)))
    tools = lab.toolchain(compilers)
    code = sources()
    prepare(work, compilers["gcc"])
    for name in CASES:
        print("Preparing", name, flush=True)
        (work / name).mkdir()
        module(name, "build", work / name, json.dumps(compilers))
    info = attest(work)
    check(code == info["sources"], "Sources changed during build")
    B.write(work / "build.json", dict(compilers=tools, **info))


def collect(work, out, cpu):
    check(cpu in os.sched_getaffinity(0), "Choose a permitted CPU")
    revision = checkout()
    os.sched_setaffinity(0, {cpu})
    info = json.loads((work / "build.json").read_bytes())
    check(info == dict(compilers=info["compilers"], **attest(work)), "Build changed")
    out.mkdir(parents=True)
    plan = dict(version=VERSION, revision=revision, host=cpu_info(cpu), build=info, runs={})
    B.write(out / "plan.json", plan)
    for name in CASES:
        print(utc(), "Collecting", name, flush=True)
        dest = out / name
        dest.mkdir()
        time.sleep(2)
        before = snapshot()
        start = time.monotonic()
        module(name, "collect", work / name, dest)
        plan["runs"][name] = dict(before=before, after=snapshot(), elapsed=time.monotonic()-start)
        B.write(out / "plan.json", plan)
    check(info == dict(compilers=info["compilers"], **attest(work)), "Build changed")
    check(revision == checkout(), "Checkout changed during collection")
    B.write(out / "summary.json", reduce_run(out))
    files = {k: (out / k).read_bytes() for k in tree_hashes(out)}
    E.write_zip(out / "measurements.zip", files)
    verify(out / "measurements.zip")
    print("Verified", out / "measurements.zip", B.sha(out / "measurements.zip"))


def reduce_run(root):
    plan = json.loads((root / "plan.json").read_bytes())
    info = plan["build"]
    check(plan["version"] == VERSION and re.fullmatch("[0-9a-f]{40}", plan["revision"])
          and info["sources"] == sources() and E.fingerprint(info["headers"]) == E.PINS["headers"],
          "Source, format or header mismatch")
    check(tuple(plan["runs"]) == CASES and set(info["compilers"]) == {"gcc", "clang"},
          "Incomplete suite")
    host = plan["host"]
    check(host["machine"] == "x86_64" and host["system"] == "Linux"
          and {"ssse3", "avx2"} <= set(host["flags"]), "Unexpected platform")
    for name in CASES:
        record = plan["runs"][name]
        check(record["elapsed"] > 0 and all(record[k]["affinity"] == [host["cpu"]]
                                            for k in ("before", "after")), "Affinity drift")
        artifacts = info["artifacts"][name]
        check(artifacts and all(re.fullmatch("[0-9a-f]{64}", h) for h in artifacts.values()),
              "Missing build identities")
        path = root / name / ("build.json" if name == "batch" else "plan.json")
        check(artifacts["build.json"] == B.sha(path), f"{name} manifest disagrees with build")
        sub = json.loads(path.read_bytes())
        for exe, expected in sub["binaries"].items():
            check(expected == artifacts[exe], "Binary manifest mismatch")
        for f in (root / name).glob("*.asm"):
            check(B.sha(f) == artifacts[f.name], "Build disassembly changed")
        if name == "packed":
            lanes = ("switch", "table", "split", "simd", "hint", "both")
            check(set(sub["headers"]) == set(lanes), "Missing headers")
            for lane in lanes:
                for filename in ("itch50_matches.hpp", "feedforge/generated/nasdaq/itch50_order_events.hpp"):
                    h = (info["headers"][f"headers/{lane}/{filename}"] if lane in lanes[:2] else
                         artifacts[f"variants/{lane}/{filename}"])
                    check(h == sub["headers"][lane][filename], "Packed header mismatch")
        else:
            for lane, h in sub["headers"].items():
                check(info["headers"][f"headers/{lane}/itch50_matches.hpp"] == h,
                      "Header manifest mismatch")
    return {name: module(name, "verify", root / name) for name in CASES}


def verify(archive=PILOT):
    data = E.read_zip(archive)
    expected = {"plan.json", "summary.json", "packed/plan.json", "packed/raw.jsonl",
                "batch/build.json", "batch/samples.jsonl", "prefetch/plan.json", "prefetch/raw.jsonl"}
    for cc in ("gcc", "clang"):
        expected.add(f"prefetch/{cc}.asm")
        for lane in ("generated", "scalar", "ssse3", "avx2"):
            expected.add(f"batch/{cc}-{lane}.asm")
    check(expected == set(data), "Evidence file set differs")
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, content in data.items():
            dest = root / name
            dest.parent.mkdir(exist_ok=True, parents=True)
            dest.write_bytes(content)
        result = reduce_run(root)
        check(consistent(json.loads(data["summary.json"]), result), "Saved estimates differ")
        return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    subs = cli.add_subparsers(dest="cmd", required=True)
    make = subs.add_parser("build", help="generate decoders, compile and check all three probes")
    make.add_argument("--work", required=True, type=Path)
    make.add_argument("--gcc", default="g++")
    make.add_argument("--clang", default="clang++-19")
    run = subs.add_parser("collect", help="run the complete suite on one logical CPU")
    run.add_argument("--work", required=True, type=Path)
    run.add_argument("--out", required=True, type=Path)
    run.add_argument("--cpu", required=True, type=int)
    audit = subs.add_parser("verify", help="verify and recompute all estimates without a compiler")
    audit.add_argument("archive", nargs="?", type=Path, default=PILOT)
    args = cli.parse_args()
    if args.cmd == "build":
        build(args.work.resolve(), {"gcc": args.gcc, "clang": args.clang})
    elif args.cmd == "collect":
        collect(args.work.resolve(), args.out.resolve(), args.cpu)
    else:
        for name, result in verify(args.archive).items():
            print(f"Verified {name} from raw observations")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, BadZipFile, sp.CalledProcessError) as exc:
        sys.exit(f"Study stopped. {exc}")
