#!/usr/bin/env python3
"""Build, collect and independently reduce the three Linux ITCH experiments."""
import argparse
from datetime import datetime, timezone
import json
import math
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
ROOT = HERE.parents[1]
DISPATCH = HERE.parent / "itch-comparison/dispatch"
sys.path.insert(0, str(DISPATCH))
import build as B
import evidence as E
import variants
from codegen import COMPILER_PINS
from corpus import check
from preflight import sources as fetch

CASES = ("timestamp", "footprint", "tails")
PILOT = HERE / "measurements.zip"
VERSION = 1


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sources():
    paths = [HERE / "lab.py", ROOT / "generated/include" / variants.ORDERS,
             DISPATCH / "evidence.py", DISPATCH.parent / "codegen.py",
             DISPATCH.parent / "preflight.py"]
    for name in CASES:
        paths.extend(p for p in (HERE / name).rglob("*")
                     if p.suffix in (".hpp", ".cpp", ".py", ".inc", ".patch")
                     and not p.name.startswith("test_"))
    base = B.sources()
    check(E.fingerprint(base) == E.PINS["sources"], "Dispatch source revision changed")
    return {**base, **{str(p.relative_to(ROOT)): B.sha(p) for p in sorted(paths)}}


def tree_hashes(root):
    return {str(p.relative_to(root)): B.sha(p) for p in sorted(root.rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts}


def toolchain(compilers):
    return {key: dict(name=Path(exe).name,
                      version=sp.check_output([exe, "--version"], text=True).splitlines()[0],
                      target=sp.check_output([exe, "-dumpmachine"], text=True).strip())
            for key, exe in compilers.items()}


def module(name, action, *args):
    # Each experiment owns its build and validation code. Isolate imports by working directory.
    driver = """
import contextlib, json, sys
from pathlib import Path
import experiment
cmd, *args = sys.argv[1:]
with contextlib.redirect_stdout(sys.stderr):
    if cmd == 'build':
        experiment.build(Path(args[0]), json.loads(args[1]))
    elif cmd == 'collect':
        experiment.collect(Path(args[0]), Path(args[1]))
    elif cmd == 'verify':
        result = experiment.verify(Path(args[0]))
if cmd == 'verify':
    print(json.dumps(result, allow_nan=False, sort_keys=True))
"""
    call = [sys.executable, "-B", "-c", driver, action, *args]
    if action == "verify":
        return json.loads(sp.check_output(call, cwd=HERE / name))
    sp.run(call, cwd=HERE / name, check=True)


def build(work, compilers):
    check(platform.system() == "Linux" and platform.machine() == "x86_64", "Use Linux x86-64")
    tools = toolchain(compilers)
    code = sources()
    work.mkdir(parents=True)
    toml = fetch(work, COMPILER_PINS)["toml"]
    variants.generate(work / "headers", ROOT, toml, compilers["gcc"])
    headers = {"headers/"+name: h for name, h in tree_hashes(work / "headers").items()}
    check(E.fingerprint(headers) == E.PINS["headers"], "Generated header drift")
    for name in CASES:
        print("Preparing", name, flush=True)
        (work / name).mkdir()
        module(name, "build", work / name, json.dumps(compilers))
    check(code == sources(), "Sources changed during build")
    B.write(work / "build.json", dict(compilers=tools, sources=code, headers=headers,
                                      artifacts={name: tree_hashes(work / name) for name in CASES}))


def check_build(work, info):
    check(info["sources"] == sources(), "Study sources changed")
    actual = {"headers/"+name: h for name, h in tree_hashes(work / "headers").items()}
    check(actual == info["headers"] and E.fingerprint(actual) == E.PINS["headers"],
          "Generated headers changed")
    for name in CASES:
        check(info["artifacts"][name] == tree_hashes(work / name), f"{name} build changed")


def describe_cpu(cpu):
    root = Path(f"/sys/devices/system/cpu/cpu{cpu}/cache")
    caches = [{k: (d / k).read_text().strip() for k in
               ("type", "level", "size", "coherency_line_size", "shared_cpu_list")}
              for d in sorted(root.glob("index*"))]
    text = Path("/proc/cpuinfo").read_text().split("\n\n")[0]
    chip = dict(tuple(s.strip() for s in line.split(":", 1)) for line in text.splitlines() if ":" in line)
    flags = set(chip["flags"].split())
    check({"rdtscp", "constant_tsc", "nonstop_tsc"} <= flags, "Need RDTSCP and an invariant TSC")
    quota = Path("/sys/fs/cgroup/cpu.max")
    return dict(cpu=cpu, machine=platform.machine(), system=platform.system(), release=platform.release(),
                python=platform.python_version(), model=chip["model name"], caches=caches,
                flags=sorted(flags & {"rdtscp", "constant_tsc", "nonstop_tsc", "hypervisor"}),
                quota=quota.read_text().strip() if quota.is_file() else None)


def snapshot():
    import resource
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    return dict(utc=utc(), load=os.getloadavg(), affinity=sorted(os.sched_getaffinity(0)),
                children=dict(user=r.ru_utime, system=r.ru_stime, voluntary=r.ru_nvcsw,
                              involuntary=r.ru_nivcsw, major_faults=r.ru_majflt))


def checkout():
    status = sp.check_output(["git", "status", "--porcelain"], cwd=ROOT)
    check(not status, "Use a clean checkout and an output directory under results/ or outside Git")
    return sp.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()


def collect(work, out, cpu):
    check(cpu in os.sched_getaffinity(0), "Choose a permitted CPU")
    revision = checkout()
    os.sched_setaffinity(0, {cpu})
    info = json.loads((work / "build.json").read_bytes())
    check_build(work, info)
    out.mkdir(parents=True)
    plan = dict(version=VERSION, revision=revision, host=describe_cpu(cpu), build=info, runs={})
    B.write(out / "plan.json", plan)
    for name in CASES:
        print(utc(), "Collecting", name, flush=True)
        dest = out / name
        dest.mkdir()
        time.sleep(2)
        before = snapshot()
        start = time.monotonic()
        module(name, "collect", work / name, dest)
        duration = time.monotonic() - start
        plan["runs"][name] = dict(before=before, after=snapshot(), elapsed=duration)
        B.write(out / "plan.json", plan)
    check_build(work, info)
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
          "Checkout, format or generated decoder mismatch")
    check(tuple(plan["runs"]) == CASES and set(info["compilers"]) == {"gcc", "clang"},
          "Incomplete suite")
    host = plan["host"]
    check(host["machine"] == "x86_64" and host["system"] == "Linux", "Unexpected platform")
    for name in CASES:
        record = plan["runs"][name]
        check(record["elapsed"] > 0 and all(record[k]["affinity"] == [host["cpu"]]
                                            for k in ("before", "after")), "Affinity drift")
        artifacts = info["artifacts"][name]
        check(artifacts and all(re.fullmatch("[0-9a-f]{64}", h) for h in artifacts.values()),
              "Missing build identities")
        manifest = "plan.json" if name == "timestamp" else "build.json"
        path = root / name / ("build.json" if name == "tails" else "plan.json")
        check(artifacts[manifest] == B.sha(path), f"{name} manifest disagrees with build")
        sub = json.loads(path.read_bytes())
        for exe, expected in sub["binaries"].items():
            if name == "timestamp":
                expected = expected["sha256"]
            check(expected == artifacts[exe], "Binary manifest mismatch")
        if name != "timestamp":
            for lane in ("switch", "table"):
                check(info["headers"][f"headers/{lane}/itch50_matches.hpp"] == sub["headers"][lane],
                      "Header manifest mismatch")
    return {name: module(name, "verify", root / name) for name in CASES}


def consistent(saved, computed):
    # Only derived floating-point numbers can differ across libm versions.
    if type(saved) is not type(computed):
        return False
    if isinstance(saved, dict):
        return saved.keys() == computed.keys() and all(consistent(saved[k], computed[k]) for k in saved)
    if isinstance(saved, list):
        return len(saved) == len(computed) and all(map(consistent, saved, computed))
    if isinstance(saved, float):
        return math.isfinite(saved) and math.isclose(saved, computed, rel_tol=1e-14)
    return saved == computed


def verify(archive):
    data = E.read_zip(archive)
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, content in data.items():
            check(name in ("plan.json", "summary.json") or
                  (name.split("/")[0] in CASES and re.fullmatch(r"[\w./-]+", name)
                   and not name.endswith((".py", ".pyc", ".so"))), "Unexpected evidence path")
            dest = root / name
            dest.parent.mkdir(exist_ok=True, parents=True)
            dest.write_bytes(content)
        result = reduce_run(root)
        check(consistent(json.loads(data["summary.json"]), result), "Saved estimates differ from observations")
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
