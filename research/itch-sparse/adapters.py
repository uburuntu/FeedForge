"""Build and validate every replay path before collecting process samples."""
from concurrent.futures import ThreadPoolExecutor
from itertools import product
import json
from pathlib import Path
import subprocess as sp

from cases import ROOT, HERE, STUDY, PINS, check, digest, fixtures
from emitter import TREATMENTS, HEADERS
from preflight import FLAGS

REFS = json.loads((HERE / "references.json").read_bytes())
CC = ("gcc", "clang")
PROJ = ("matches", "orders")
LANES = ("book", "switch", "table", *TREATMENTS)
KINDS = ("timed", "trace", "sanitize", "probe")
CHECKS = ("guard", "stream")
FAST = [*FLAGS, "-mssse3"]
SAN = ["-O1", "-g0", "-fno-omit-frame-pointer", "-fsanitize=address,undefined",
       "-fno-sanitize-recover=all", "-no-pie", "-mssse3"]
STREAM = json.loads((STUDY / "dispatch/baseline/conformance.json").read_bytes())
GUARD = "772392 replay checks passed\n"
BUILDS = [*product(CC, PROJ, LANES, KINDS), *product(CC, PROJ, TREATMENTS, CHECKS)]


def sha(path):
    return digest(path.read_bytes())


def input_file(work, case):
    return work / "inputs" / (case+".bin")


def validate_inputs(work):
    for case, ref in REFS.items():
        check(sha(input_file(work, case)) == ref["sha256"], f"Corpus changed {case}")
    for name, (_, expected) in PINS.items():
        path = work / "deps" / name
        check(sp.check_output(["git", "rev-parse", "HEAD"], cwd=path, text=True).strip() == expected
              and not sp.check_output(["git", "status", "--porcelain"], cwd=path), "Peer drift")


def command(work, proj, lane, kind):
    flags = (["-std=c++20", *SAN] if kind in CHECKS else
             ["-std=c++23", *SAN] if kind == "sanitize" else list(FAST))
    if proj == "matches":
        flags.append("-DITCH_MATCHES")
    if kind in ("timed", "probe"):
        flags.extend(["-DITCH_TIMED", STUDY / "escape.cpp"])
    if kind == "probe":
        flags.append("-DITCH_ALLOC_CHECK")
    if lane == "book":
        return [*flags, "-I", work / "deps/book/include", "-I", work / "deps/decimal/cpp/include",
                STUDY / "book.cpp"]
    flags.extend(["-I", work / "headers" / lane, "-I", ROOT / "include"])
    if kind == "guard":
        return [*flags, HERE / "guard.cpp"]
    if kind == "stream":
        return [*flags, "-I", ROOT / "tests/reference", "-I", STUDY, STUDY / "dispatch/conformance/replay.cpp"]
    return [*flags, STUDY / "feedforge.cpp"]


def timed(exe, path, proj, case, target_ns, warmups, samples):
    ref = REFS[case][proj]["reference"]
    args = (ref["frames"], ref["events"], target_ns, warmups, samples)
    row = json.loads(sp.check_output([exe, path, *map(str, args)]))
    check(all(row[k] == v for k, v in ref.items()), f"Incorrect digest {exe.name} / {case}")
    return row


def audit(exe, work, proj, kind):
    if kind == "guard":
        result = sp.check_output([exe], text=True)
        check(result == GUARD, "Boundary test count changed")
        return result
    if kind == "stream":
        data = b"".join(fixtures(ROOT).values())
        raw = sp.check_output([exe], input=data)
        result = dict(totals=raw.rsplit(b"\n", 2)[-2].decode(), sha256=digest(raw))
        check(result == STREAM[proj], "Conformance changed")
        return result
    passed = []
    for case, entry in REFS.items():
        if proj not in entry:
            continue
        path = input_file(work, case)
        ref = entry[proj]["reference"]
        args = [str(ref["frames"]), str(ref["events"])]
        if kind in ("trace", "sanitize"):
            with path.open("rb") as src:
                output = sp.run([exe, *args], stdin=src, capture_output=True, check=True)
            check(not output.stderr and digest(output.stdout) == entry[proj]["trace_sha256"],
                  f"Ordered trace changed {exe.name}/{case}")
        elif kind == "probe":
            result = json.loads(sp.check_output([exe, path, *args, "0", "0", "0"]))
            check(result == {"allocations": 0}, "Allocation during replay")
        else:
            timed(exe, path, proj, case, 1, 0, 1)
        passed.append(case)
    return passed


def build(work, compilers, jobs):
    validate_inputs(work)
    out = work / "bin"
    out.mkdir()

    def compile_one(task):
        cc, proj, lane, kind = task
        exe = out / "-".join(task)
        sp.run([compilers[cc], *command(work, proj, lane, kind), "-o", exe], check=True)
        result = audit(exe, work, proj, kind)
        print("Validated", exe.name, flush=True)
        return exe.name, dict(sha256=sha(exe), passed=result)

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        binaries = dict(pool.map(compile_one, BUILDS))
    validate_inputs(work)
    (work / "binaries.json").write_text(json.dumps(binaries, indent=2)+"\n")
