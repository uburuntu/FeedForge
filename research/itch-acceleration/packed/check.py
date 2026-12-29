#!/usr/bin/env python3
"""Validate four generated readers with the original replay model and transcript pins."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from itertools import product
import json
import os
from pathlib import Path
import subprocess as sp
import sys
from tempfile import TemporaryDirectory

from generate import MATCHES, ORDERS, VARIANTS

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
STUDY = ROOT / "research/itch-comparison"
DISPATCH = STUDY / "dispatch"
sys.path.insert(0, str(STUDY))
from corpus import fixtures, check


def verify(headers, cxx, jobs, sanitize=False):
    pins = json.loads((DISPATCH / "baseline/conformance.json").read_text())
    data = b"".join(fixtures(ROOT).values())
    options = ["-std=c++20", "-mssse3", "-Wall", "-Wextra", "-Wpedantic"]
    if sanitize:
        options += ["-O1", "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                    "-fno-sanitize-recover=all", "-no-pie"]
    else:
        options += ["-O2"]

    with TemporaryDirectory() as tmp:
        def run(pair):
            lane, projection = pair
            header = headers / lane / (ORDERS if projection == "orders" else MATCHES)
            check(header.is_file(), f"Missing {header}")
            name = f"{lane}-{projection}"
            flags = ["-DITCH_MATCHES"] if projection == "matches" else []
            command = [cxx, *options, *flags, "-I", headers / lane, "-I", ROOT / "include",
                       "-I", ROOT / "tests/reference", "-I", STUDY]
            exe = Path(tmp) / name
            sp.run([*command, DISPATCH / "conformance/replay.cpp", "-o", exe], check=True)
            output = sp.run([exe], input=data, stdout=sp.PIPE, check=True).stdout
            result = dict(totals=output.rsplit(b"\n", 2)[-2].decode(), sha256=sha256(output).hexdigest())
            check(result == pins[projection], f"{name} differs from the original replay transcript")
            if sanitize:
                sp.run([*command, HERE / "edges.cpp", "-o", exe], check=True)
                sp.run([exe], check=True)
            return name, result

        with ThreadPoolExecutor(max_workers=jobs) as pool:
            return dict(pool.map(run, product(VARIANTS, ("orders", "matches"))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--headers", type=Path, required=True)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--cxx", default=os.environ.get("CXX", "c++"))
    parser.add_argument("--sanitize", action="store_true",
                        help="add ASan, UBSan and exact-allocation boundary checks")
    args = parser.parse_args()
    if args.jobs <= 0:
        parser.error("jobs must be positive")
    result = verify(args.headers.resolve(), args.cxx, args.jobs, args.sanitize)
    for name, item in result.items():
        print(name, item["totals"])
    if args.manifest:
        with args.manifest.open("x") as f:
            json.dump(result, f, indent=2)
            f.write("\n")


if __name__ == "__main__":
    main()
