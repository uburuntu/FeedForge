#!/usr/bin/env python3
"""Build the Linux dispatch experiment and check semantics before collecting any samples."""
import argparse
import itertools
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess as sp

from inputs import STUDY, digest, check
from variants import VARIANTS
from inspect_code import inspect_binary
from reference import _SIZES

HERE = Path(__file__).resolve().parent
FF = STUDY.parents[1]
LANES = (*VARIANTS, "nojt")
COMPILERS = ("gcc", "clang")
PROJECTIONS = ("matches", "orders")
FLAGS = ["-std=c++23", "-O3", "-DNDEBUG", "-fno-lto"]
KINDS = ("timed", "outcomes", "probe", "sanitize")


def sha(path):
    return digest(path.read_bytes())


def write(path, obj):
    path.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n")


def sources():
    files = [HERE / name for name in ("inputs.py", "variants.py", "build.py", "inspect_code.py")]
    files += list((HERE / "generator").glob("*"))
    files += [STUDY / name for name in (
        "feedforge.cpp", "verify.hpp", "timing.hpp", "escape.cpp", "driver.hpp",
        "corpus.py", "reference.py", "mixes.json", "narrow.toml", "probe/lookup.patch",
        "probe/outcomes.cpp", "evidence/preflight-linux.json")]
    for tree in ("include/feedforge", "src/feedforgec", "tests/fixtures/itch50"):
        files.extend(p for p in (FF / tree).rglob("*") if p.is_file())
    files += [FF / "pipelines/order_events.toml", FF / "schemas/nasdaq/totalview_itch_5_0.toml"]
    return {str(p.relative_to(FF)): sha(p) for p in sorted(files)}


def compile_one(root, compilers, task):
    family, projection, lane, kind = task
    name = f"{family}-{projection}-{lane}"
    variant = "switch" if lane == "nojt" else lane
    exe = root / "bin" / (name if kind == "timed" else f"{name}-{kind}")
    flags = list(FLAGS)
    if kind == "sanitize":
        flags += ["-O1", "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                  "-fno-omit-frame-pointer", "-no-pie"]
    if lane == "nojt":
        flags.append("-fno-jump-tables")
    if projection == "matches":
        flags.append("-DITCH_MATCHES")
    if kind in ("timed", "probe"):
        flags += ["-DITCH_TIMED", STUDY / "escape.cpp"]
    if kind == "probe":
        flags.append("-DITCH_ALLOC_CHECK")
    source = "probe/outcomes.cpp" if kind == "outcomes" else "feedforge.cpp"
    cmd = [compilers[family], *flags, "-I", root / "headers" / variant,
           "-I", FF / "include", STUDY / source, "-o", exe]
    sp.run(cmd, check=True)
    print("Built", exe.name, flush=True)
    return exe.name, dict(sha256=sha(exe), cmd=[Path(cmd[0]).name] + [
        str(arg).replace(str(root), "$BUILD").replace(str(FF), "$ROOT") for arg in cmd[1:]])


def outcome_trace(projection):
    """Independent expected output for probe/outcomes.cpp, including early stop."""
    selected = b"ECP" if projection == "matches" else b"AFECXDUP"
    rows = []
    for stop in (False, True):
        for tag in range(256):
            for size in range(65):
                expected = _SIZES.get(tag, 0) if size else 0
                if size == 0:
                    status = 4  # empty
                elif not expected:
                    status = 5  # unknown
                elif size != expected:
                    status = 6  # wrong length, including on skipped records
                elif tag not in selected:
                    status = 1
                else:
                    status = 3 if stop else 0
                calls = int(status in (0, 3))
                rows.append(f"{status} {tag if size else 0} {expected} {size} {calls}\n")
    return "".join(rows).encode()


def run_checks(root, manifest, name):
    _, p, _ = name.split("-")
    prefix = root / "bin" / name
    outcomes = sp.check_output([f"{prefix}-outcomes"])
    check(outcomes == outcome_trace(p), f"{name}: unexpected status, size, tag or callbacks")
    traces = {}
    for case, item in manifest.items():
        if p not in item:
            continue
        data = root / "inputs" / f"{case}.bin"
        ref = item[p]["reference"]
        args = [str(ref["frames"]), str(ref["events"])]
        with data.open("rb") as source:
            trace = sp.run([f"{prefix}-sanitize", *args], stdin=source,
                           capture_output=True, check=True)
        check(not trace.stderr and digest(trace.stdout) == item[p]["trace_sha256"],
              f"{name} / {case}: sanitized trace mismatch")
        traces[case] = digest(trace.stdout)
        allocation = json.loads(sp.check_output([f"{prefix}-probe", data, *args, "0", "0", "0"]))
        check(allocation == {"allocations": 0}, f"{name} / {case}: C++ allocation")
        result = json.loads(sp.check_output([prefix, data, *args, "1", "0", "1"]))
        check(all(result[k] == v for k, v in ref.items()), f"{name} / {case}: digest mismatch")
    print("Verified", name, len(traces), "cases", flush=True)
    return name, dict(outcomes=digest(outcomes), traces=traces, operator_new_calls=0)


def check_inputs(root, inputs):
    for case, item in inputs.items():
        check(sha(root / "inputs" / f"{case}.bin") == item["sha256"], f"input drift: {case}")


def build(root, compilers, jobs):
    check(1 <= jobs <= 16, "choose 1 to 16 jobs")
    inputs = json.loads((root / "inputs/inputs.json").read_text())
    check_inputs(root, inputs)
    code = sources()
    headers = {str(path.relative_to(root)): sha(path) for path in sorted(
        (root / "headers").rglob("*.hpp"))}
    check(len(headers) == 8, "expected eight generated headers")
    versions = {key: sp.check_output([exe, "--version"], text=True).splitlines()[0]
                for key, exe in compilers.items()}
    check("clang" in versions["clang"].lower() and "clang" not in versions["gcc"].lower(),
          "supply one GCC and one Clang driver")
    (root / "bin").mkdir()
    combos = list(itertools.product(COMPILERS, PROJECTIONS, LANES))
    tasks = [(*c, kind) for kind in KINDS for c in combos]
    names = ["-".join(c) for c in combos]
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        binaries = dict(pool.map(lambda t: compile_one(root, compilers, t), tasks))
        checks = dict(pool.map(lambda n: run_checks(root, inputs, n), names))
    for p in PROJECTIONS:
        digests = {checks[n]["outcomes"] for n in names if n.split("-")[1] == p}
        check(len(digests) == 1, f"{p}: outcome mismatch")
    static = {n: inspect_binary(root / "bin" / n) for n in names}
    check_inputs(root, inputs)
    check(sources() == code, "sources changed during build")
    write(root / "build.json", dict(compilers=versions, sources=code, headers=headers, inputs=inputs,
                                    binaries=binaries, checks=checks, static=static))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, required=True, help="workspace with headers/ and inputs/")
    parser.add_argument("--gcc", default="g++")
    parser.add_argument("--clang", default="clang++")
    parser.add_argument("--jobs", type=int, default=2)
    options = parser.parse_args()
    build(options.build.resolve(), dict(gcc=options.gcc, clang=options.clang), options.jobs)
