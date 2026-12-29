"""Portable correctness build plus native Apple silicon dispatch collection."""
from concurrent.futures import ThreadPoolExecutor
import itertools
import json
import os
from pathlib import Path
import platform
import re
import subprocess as sp
import sys

import build as B
import evidence as E
import inputs
import macho
import run
import study as S
import variants
from codegen import COMPILER_PINS
from corpus import check
from preflight import sources as fetch


def cmd(*args):
    return sp.check_output(args, text=True).strip()


def configure():
    check(platform.system() == "Darwin" and platform.machine() == "arm64",
          "Run natively on Apple silicon")
    for key in ("CFLAGS", "CXXFLAGS", "CPPFLAGS", "LDFLAGS", "ARCHFLAGS", "CPATH",
                "CPLUS_INCLUDE_PATH", "LIBRARY_PATH"):
        os.environ.pop(key, None)
    os.environ.update(CXX=cmd("xcrun", "--find", "clang++"),
                      SDKROOT=cmd("xcrun", "--sdk", "macosx", "--show-sdk-path"),
                      MACOSX_DEPLOYMENT_TARGET=cmd("sw_vers", "-productVersion"))


def toolchain(cxx):
    info = dict(host=run.host_info(), compiler=cmd(cxx, "--version").splitlines()[0],
                target=cmd(cxx, "-dumpmachine"))
    if platform.system() == "Darwin":
        check("Apple clang" in info["compiler"] and info["target"].startswith(("arm64", "aarch64")),
              "Expected AppleClang targeting arm64")
        info.update(model=run.probe("sysctl", "-n", "hw.model"),
                    sdk_build=run.probe("xcrun", "--sdk", "macosx", "--show-sdk-build-version"),
                    cpu_counts=[run.probe("sysctl", "-n", f"hw.perflevel{i}.physicalcpu")
                                for i in (0, 1)])
    return info


def compile_one(root, cxx, task):
    cc, p, lane, kind = task
    if kind != "sanitize" or platform.system() != "Darwin":
        return B.compile_one(root, {cc: cxx}, task)
    # Match the frozen Linux runner's sanitizer build except for -no-pie.
    flags = [*B.FLAGS, "-O1", "-fsanitize=address,undefined",
             "-fno-sanitize-recover=all", "-fno-omit-frame-pointer"]
    if lane == "nojt":
        flags.append("-fno-jump-tables")
    if p == "matches":
        flags.append("-DITCH_MATCHES")
    exe = root / "bin" / "-".join(task)
    header = root / "headers" / ("switch" if lane == "nojt" else lane)
    args = [*flags, "-I", header, "-I", B.FF / "include", B.STUDY / "feedforge.cpp", "-o", exe]
    sp.run([cxx, *args], check=True)
    clean = [str(a).replace(str(root), "$BUILD").replace(str(B.FF), "$ROOT") for a in args]
    return exe.name, dict(sha256=B.sha(exe), cmd=[Path(cxx).name, *clean])


def inspect_build(root, build):
    E.pin_inputs(build)
    B.check_inputs(root, build["inputs"])
    for name, info in build["binaries"].items():
        check(B.sha(root / "bin" / name) == info["sha256"], "Binary changed")
    for path, expected in build["headers"].items():
        check(B.sha(root / path) == expected, "Header changed")


def prepare(root, jobs):
    """Exercise all gates under one compiler, without retaining any timing samples."""
    check(1 <= jobs <= 8, "Choose 1–8 jobs")
    cxx = os.environ.get("CXX", "c++")
    meta = toolchain(cxx)
    cc = "clang" if "clang" in meta["compiler"].lower() else "gcc"
    root.mkdir(parents=True)
    src = fetch(root, COMPILER_PINS)
    variants.generate(root / "headers", B.FF, src["toml"], cxx)
    inputs.generate(root / "inputs", B.FF)
    sp.run([sys.executable, B.HERE / "test_inputs.py", "--inputs", root / "inputs", "-q"], check=True)
    build = dict(toolchain=meta, toml=COMPILER_PINS, sources=B.sources(),
                 inputs=json.loads((root / "inputs/inputs.json").read_text()),
                 headers={str(f.relative_to(root)): B.sha(f)
                          for f in (root / "headers").rglob("*.hpp")})
    E.pin_inputs(build)
    B.check_inputs(root, build["inputs"])
    sp.run([sys.executable, B.HERE / "conformance/check.py", "--headers", root / "headers",
            "--cxx", cxx, "--jobs", str(jobs), "--manifest", root / "conformance.json"], check=True)
    build["conformance"] = json.loads((root / "conformance.json").read_text())
    E.check_conformance(build)
    (root / "bin").mkdir()
    tasks = itertools.product([cc], B.PROJECTIONS, B.LANES, B.KINDS)
    names = [f"{cc}-{p}-{v}" for p in B.PROJECTIONS for v in B.LANES]
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        build["binaries"] = dict(pool.map(lambda t: compile_one(root, cxx, t), tasks))
        build["checks"] = dict(pool.map(lambda n: B.run_checks(root, build["inputs"], n), names))
    if platform.system() == "Darwin":
        build["mach_o"] = {n: macho.capture(root / "bin" / n, root / "assembly") for n in names}
    E.check_build(build, (cc,))
    inspect_build(root, build)
    B.write(root / "build.json", build)
    n = sum(len(c["traces"]) for c in build["checks"].values())
    print(f"Checked all ten {cc} builds across {n} workload and build combinations")
    return build


def clean_snapshot(item):
    """Only retain the power source, charge status and relevant numeric policy/thermal lines."""
    result = dict(item)
    if item.get("batt"):
        result["batt"] = "\n".join(re.findall(
            r"AC Power|Battery Power|\d+%;\s*[a-zA-Z ]+", item["batt"])) or None
    if item.get("custom"):
        result["custom"] = "\n".join(line.strip() for line in item["custom"].splitlines()
                                      if re.fullmatch(r"\s*(?:Battery Power:|AC Power:|"
                                                      r"(?:lowpower|power)mode\s+\d+)\s*", line)) or None
    if item.get("therm"):
        result["therm"] = "\n".join(line.strip() for line in item["therm"].splitlines()
                                     if re.search(r"CPU_|thermal|performance|power.level", line, re.I)
                                     and "/" not in line) or None
    return result


def require_ac():
    check("AC Power" in (run.probe("pmset", "-g", "batt") or ""),
          "Connect AC power before measuring")
    active = run.probe("pmset", "-g") or ""
    check(active, "Unable to read active power settings")
    check(not re.search(r"(?m)^\s*(?:lowpower|power)mode\s+1\s*$", active),
          "Turn off Low Power Mode before measuring")


def collect(root, out, build, revision):
    """Run the exact Clang subsequence with OS-managed core assignment."""
    check(toolchain(os.environ["CXX"]) == build["toolchain"], "Build host or compiler changed")
    inspect_build(root, build)
    slots = E.clang_slots()
    out.mkdir(parents=True)
    plan = dict(format=E.FORMAT, build=build, config=S.CONFIG, seed=S.SEED, scripts=S.scripts(),
                revision=revision, collector=B.sha(Path(__file__)), schedule_sha256=E.CLANG_ORDER,
                start=run.utc())
    B.write(out / "plan.json", plan)
    with (out / "raw.jsonl").open("x") as raw, (out / "environment.jsonl").open("x") as env:
        for i, slot in enumerate(slots):
            cc, case, p, block, pos, variant = slot
            if i % 110 == 0:
                print(run.utc(), "round", block, flush=True)
            if pos == 1:
                run.log(env, clean_snapshot(run.snapshot("before", case, p, 1, block)))
            fields = S.identity(plan, slot)
            exe = root / "bin" / f"{cc}-{p}-{variant}"
            check(B.sha(exe) == fields["executable"], "Executable drift")
            ref = build["inputs"][case][p]["reference"]
            args = [ref["frames"], ref["events"], S.CONFIG["target_ns"],
                    S.CONFIG["warmups"], S.CONFIG["samples"]]
            start = run.utc()
            data = root / "inputs" / f"{case}.bin"
            row = json.loads(sp.check_output([exe, data, *map(str, args)]))
            row.update(**fields, started=start, ended=run.utc(), load=os.getloadavg())
            run.log(raw, row)
            S.verify_row(plan, row, slot)
            if pos == 5:
                run.log(env, clean_snapshot(run.snapshot("after", case, p, 1, block)))
    inspect_build(root, build)
    with (out / "raw.jsonl").open() as raw:
        B.write(out / "summary.json", E.reconstruct(plan, map(json.loads, raw), slots))
    (out / "SHA256SUMS").write_text(S.checksums(out))
