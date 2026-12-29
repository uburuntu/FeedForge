#!/usr/bin/env python3
"""Compare observable ITCH order events. This script has no timing path."""
import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess as sp
import tempfile
from pathlib import Path

from corpus import HERE, MATCHES, ORDERS, cases, check, fixtures

PINS = json.loads((HERE / "sources.json").read_text())
LANES = ("ff", "all", "book", "jump", "overlay", "eager")
FLAGS = ["-std=c++23", "-O3", "-DNDEBUG", "-fno-lto"]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sources(work, pins=PINS):
    result = {}
    for key, (repo, sha) in pins.items():
        path = work / key
        sp.run(["git", "init", "-q", path], check=True)
        sp.run(["git", "fetch", "-q", "--depth=1", "--no-tags",
                f"https://github.com/{repo}.git", sha], cwd=path, check=True)
        sp.run(["git", "checkout", "-q", "--detach", sha], cwd=path, check=True)
        head = sp.check_output(["git", "rev-parse", "HEAD"], cwd=path, text=True).strip()
        check(head == sha and not sp.check_output(["git", "status", "--porcelain"], cwd=path),
              f"Source mismatch for {key}")
        result[key] = path
    return result


def targets(src):
    ff = ["-I", src["ff"] / "include", "-I", src["ff"] / "generated/include", HERE / "feedforge.cpp"]
    cpp = ["-I", src["cpp"] / "include"]
    return {
        "ff": ff,
        "all": ["-DALL_FIELDS", *ff],
        "book": ["-I", src["book"] / "include", "-I", src["decimal"] / "cpp/include", HERE / "book.cpp"],
        "jump": ["-I", src["jump"] / "include", HERE / "jump.cpp"],
        "overlay": [*cpp, HERE / "overlay.cpp"],
        "eager": [*cpp, HERE / "eager.cpp", src["cpp"] / "src/parser.cpp"],
    }


def compile_all(src, work, cxx):
    args = targets(src)
    binaries = {}
    for lane in LANES:
        print(f"Building {lane}", flush=True)
        exe = work / f"check-{lane}"
        sp.run([cxx, *FLAGS, *args[lane], "-o", exe], check=True)
        binaries[lane] = exe
    return binaries


def verify(name, inputs, binaries, save):
    data, expected, counts = inputs
    frames = sum(counts.values())
    emitted = sum(counts.get(t, 0) for t in ORDERS)
    matches = sum(counts.get(t, 0) for t in MATCHES)
    record = dict(case=name, frames=frames, order_events=emitted, match_events=matches,
                  bytes=len(data), types=counts, sha256=digest(data), trace_sha256=digest(expected),
                  pass_lanes=[], exclusions=[])
    if save:
        (save / f"{name}.bin").write_bytes(data)
    for lane, exe in binaries.items():
        result = sp.run([exe, str(frames), str(emitted)], input=data, capture_output=True)
        if lane == "jump" and "O" in counts:
            check(result.returncode == 3 and result.stderr == b"unsupported O\n"
                  and result.stdout == expected,
                  f"{lane}: unexpected outcome for O")
            record["exclusions"].append("jump: unknown O")
            continue
        check(result.returncode == 0, f"{name}/{lane}: {result.stderr.decode(errors='replace')}")
        if result.stdout != expected:
            at = next((i for i, (x, y) in enumerate(zip(result.stdout, expected)) if x != y),
                      min(len(result.stdout), len(expected)))
            raise ValueError(f"{name}/{lane}: projection differs at trace byte {at}")
        record["pass_lanes"].append(lane)
    print(f"{name}: {frames:,} frames, {emitted:,} events, "
          f"{len(record['pass_lanes'])} exact matches", flush=True)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="2^20 frames per mix instead of 2^16")
    parser.add_argument("--out", type=Path, required=True, help="new output directory")
    parser.add_argument("--keep-inputs", action="store_true", help="write the seven generated input files")
    args = parser.parse_args()
    cxx = os.environ.get("CXX", "c++")
    check(shutil.which(cxx) and shutil.which("git"), "need a C++ compiler and Git")
    version = sp.check_output([cxx, "--version"], text=True).splitlines()[0]
    if platform.system() == "Darwin":
        check(platform.machine() == "arm64", "run natively on Apple silicon")
        target = sp.check_output([cxx, "-dumpmachine"], text=True).strip()
        check(target.startswith(("arm64", "aarch64")), "select a native arm64 compiler")
    args.out.mkdir(parents=True, exist_ok=False)
    size = 2**20 if args.full else 2**16
    report = dict(kind="correctness-only", compiler=version, os=platform.system(),
                  machine=platform.machine(), flags=FLAGS, sources=PINS, mix_frames=size, cases=[])
    with tempfile.TemporaryDirectory(dir=args.out) as temp:
        work = Path(temp).resolve()
        src = sources(work)
        templates = fixtures(src["ff"])
        binaries = compile_all(src, work, cxx)
        for name, inputs in cases(templates, size):
            report["cases"].append(verify(name, inputs, binaries, args.out if args.keep_inputs else None))
    evidence = args.out / "preflight.json"
    evidence.write_text(json.dumps(report, indent=2) + "\n")
    print(f"Verified. Evidence in {evidence}. No performance measurements.")


if __name__ == "__main__":
    main()
