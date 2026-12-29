#!/usr/bin/env python3
"""Build isolated benchmark adapters and check their outputs before timing."""
import argparse
import json
import os
import platform
import subprocess as sp
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from codegen import COMPILER_PINS, build_compiler
from corpus import HERE, cases, check, fixtures
from preflight import FLAGS, LANES, PINS, digest, sources, targets
from reference import match_trace, reference

PROJECTIONS = ("orders", "matches")
KINDS = ("trace", "sanitize", "probe", "timed")
ALL_PINS = {**PINS, **COMPILER_PINS}
FROZEN = {r["case"]: r for r in json.loads((HERE / "evidence/preflight-linux.json").read_text())["cases"]}
INPUTS = tuple(f"{date}-{order}" for order in ("shuffled", "grouped")
               for date in ("2019-12-30", "2019-08-30"))


def code_hashes():
    files = ["prepare.py", "preflight.py", "codegen.py", "corpus.py", "reference.py",
             "sources.json", "narrow.toml", "mixes.json", "evidence/preflight-linux.json"]
    files.extend(f.name for ext in ("*.cpp", "*.hpp") for f in HERE.glob(ext))
    return {file: digest((HERE / file).read_bytes()) for file in sorted(files)}


def build(out, src, cxx, jobs):
    compiler = out / "feedforgec"
    build_compiler(src, cxx, compiler)
    header = out / "itch50_matches.hpp"
    sp.run([compiler, "compile", "--schema", src["ff"] / "schemas/nasdaq/totalview_itch_5_0.toml",
            "--pipeline", HERE / "narrow.toml", "--output", header], check=True)
    args = targets(src)
    commands = {}

    def compile_one(name):
        projection, lane, kind = name.split("-")
        flags = list(FLAGS)
        if kind == "sanitize":
            flags = ["-std=c++23", "-O1", "-g0", "-fsanitize=address,undefined",
                     "-fno-sanitize-recover=all", "-fno-omit-frame-pointer"]
            if platform.system() == "Linux":
                flags.append("-no-pie")
        if projection == "matches":
            flags.extend(["-DITCH_MATCHES", "-I", out])
        if kind in ("probe", "timed"):
            flags.extend(["-DITCH_TIMED", HERE / "escape.cpp"])
        if kind == "probe":
            flags.append("-DITCH_ALLOC_CHECK")
        command = [cxx, *flags, *args[lane], "-o", out / name]
        sp.run(command, check=True)
        return [Path(cxx).name] + [str(s).replace(str(out), "$BUILD").replace(str(HERE), "$STUDY")
                                    for s in command[1:]]

    names = [f"{p}-{l}-{kind}" for p in PROJECTIONS for l in LANES for kind in KINDS]
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        for name, command in zip(names, pool.map(compile_one, names), strict=True):
            print(f"Built {name}", flush=True)
            commands[name] = command
    return dict(commands=commands, binaries={n: digest((out / n).read_bytes()) for n in names},
                narrow_header=digest(header.read_bytes()))


def verify_case(out, name, inputs):
    data, orders, counts = inputs
    frozen = FROZEN[name]
    check(counts == frozen["types"] and digest(data) == frozen["sha256"]
          and digest(orders) == frozen["trace_sha256"], f"frozen data mismatch: {name}")
    path = out / f"{name}.bin"
    path.write_bytes(data)
    reports = {}
    for projection in PROJECTIONS:
        trace = orders if projection == "orders" else match_trace(data)
        ref = reference(data, projection)
        check(ref["frames"] == frozen["frames"] and
              ref["events"] == frozen["order_events" if projection == "orders" else "match_events"],
              "independent event counts differ")
        args = [str(ref["frames"]), str(ref["events"])]
        passed = []
        for lane in LANES:
            key = f"{projection}-{lane}"
            excluded = lane == "jump" and "O" in counts
            for kind in ("trace", "sanitize"):
                result = sp.run([out / f"{key}-{kind}", *args], input=data, capture_output=True)
                check(result.returncode == (3 if excluded else 0)
                      and result.stderr == (b"unsupported O\n" if excluded else b"")
                      and result.stdout == trace,
                      f"{name}/{key}-{kind}: trace or status mismatch {result.stderr[:500]!r}")
            if excluded:
                continue
            probe = json.loads(sp.check_output([out / f"{key}-probe", path, *args, "0", "0", "0"]))
            check(probe == {"allocations": 0}, f"operator new called in {key}: {probe}")
            # One pass per batch to exercise the final executable, no timings retained.
            trial = json.loads(sp.check_output([out / f"{key}-timed", path, *args, "1", "0", "1"]))
            check(all(trial[k] == v for k, v in ref.items()), f"{name}/{key}: digest mismatch")
            passed.append(lane)
        check(passed == frozen["pass_lanes"], "unexpected coverage change")
        reports[projection] = dict(reference=ref, trace_sha256=digest(trace), passed=passed)
        print(f"{name} {projection}: {ref['events']:,} events, {len(passed)} adapters verified",
              flush=True)
    check(digest(path.read_bytes()) == frozen["sha256"], "input changed")
    return reports


def prepare(out, jobs):
    check(1 <= jobs <= 32, "select 1 to 32 compiler jobs")
    cxx = os.environ.get("CXX", "c++")
    target = sp.check_output([cxx, "-dumpmachine"], text=True).strip()
    if platform.system() == "Darwin":
        check(platform.machine() == "arm64" and target.startswith(("arm64", "aarch64")),
              "use native arm64 tools")
    out.mkdir(parents=True, exist_ok=False)
    code = code_hashes()
    src = sources(out, ALL_PINS)
    info = build(out, src, cxx, jobs)
    info.update(pins=ALL_PINS, flags=FLAGS, code=code, target=target,
                compiler=sp.check_output([cxx, "--version"], text=True).splitlines()[0])
    info["cases"] = {name: verify_case(out, name, inputs)
                     for name, inputs in cases(fixtures(src["ff"]), 2**20)}
    check(code == code_hashes(), "study code changed while building")
    (out / "build.json").write_text(json.dumps(info, indent=2) + "\n")
    print(f"Verified build: {out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new build directory")
    parser.add_argument("--jobs", type=int, default=2)
    options = parser.parse_args()
    prepare(options.out.resolve(), options.jobs)
