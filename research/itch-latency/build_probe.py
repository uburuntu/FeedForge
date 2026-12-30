"""Rebuild the same four decoders with a shared burst-level measurement harness."""
from concurrent.futures import ThreadPoolExecutor
from itertools import product
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys

import oracle
import tapes
from tapes import HERE, ROOT, check

DENSE = HERE.parent / "itch-dense"
sys.path.insert(0, str(DENSE))
import dense
from dense import B, E, a, prior

LANES = ("switch", "book", "run_simd", "fused")
CC = ("clang", "gcc")
SINKS = ("fold", "activity")
KINDS = ("release", "verify")
BUILDS = tuple(product(CC, LANES, SINKS, KINDS))
PASSES = 32
WIDTHS = (16, 64, 256)
FLAGS = {"release": a.FAST, "verify": ["-std=c++23", *a.SAN, "-DVERIFY"]}


def validate_inputs(work):
    for name, (repo, revision) in dense.c.PINS.items():
        path = work / "deps" / name
        check(sp.check_output(["git", "rev-parse", "HEAD"], cwd=path, text=True).strip() == revision
              and not sp.check_output(["git", "status", "--porcelain"], cwd=path), f"Source drift {repo}")
    for name, v in tapes.REFS.items():
        check(a.sha(work / "inputs" / (name+".bin")) == v["sha256"], "Input drift")
    check(dense.tree_hashes(work / "headers") == json.loads((DENSE / "headers.json").read_bytes())["headers"],
          "Header drift")


def prepare(work, gcc, cache):
    if cache:
        work.mkdir(parents=True)
        for name in ("headers", "deps"):
            shutil.copytree(cache / name, work / name)
    else:
        dense.c.setup(work, gcc)
    tapes.prepare(work)
    validate_inputs(work)


def geometry(data, width):
    pos = skips = fast = 0
    for _ in range(tapes.FRAMES // width):
        offsets = []
        selected = False
        for _ in range(width):
            offsets.append(pos)
            selected |= data[pos+2] in b"ECP"
            pos += 2 + int.from_bytes(data[pos:pos+2], "big")
        skips += not selected
        fast += sum(pos - off >= 257 for off in offsets)
    check(pos == len(data), "Tape geometry changed")
    return dict(no_callbacks=skips, fast_frames=fast)


def references(work):
    result = {}
    for name, meta in tapes.REFS.items():
        data = (work / "inputs" / (name+".bin")).read_bytes()
        val = oracle.expected(data, PASSES+1)
        check(all(val[k] == meta[k] for k in ("events", "touched")), "Activity mismatch")
        result[name] = dict(**val, short=oracle.expected(data, 3)["digest"],
                            shape={str(w): geometry(data, w) for w in WIDTHS})
    return result


def outputs(ref, sink, kind, compete):
    if sink == "activity":
        state = [ref["short" if kind == "verify" else "digest"]]
    else:
        state = ref["words"]
    return [[ref["events"], *state]] * (3 if compete else 2)


def execute(exe, work, tape, width, phase, compete):
    path = work / "inputs" / (tape+".bin")
    proc = sp.run([exe, path, str(width), str(phase), str(int(compete))],
                  stdout=sp.PIPE, stderr=sp.PIPE)
    check(not proc.returncode and not proc.stderr, f"Probe {exe} failed {proc.stderr[:800]!r}")
    return json.loads(proc.stdout)


def compile_all(work, tools, jobs, refs):
    out = work / "bin"
    out.mkdir()

    # Linux affinity is per thread. Each child inherits the calling worker's CPU.
    cpus = sorted(os.sched_getaffinity(0))
    def one(job):
        os.sched_setaffinity(0, {cpus[BUILDS.index(job) % len(cpus)]})
        cc, lane, sink, kind = job
        name = "-".join(job)
        exe = out / name
        args = [tools[cc], *FLAGS[kind], "-I", a.STUDY]
        if sink == "activity":
            args.append("-DSTATEFUL")
        if lane == "book":
            args += ["-DPEER", "-I", work/"deps/book/include", "-I", work/"deps/decimal/cpp/include"]
        else:
            args += ["-I", work/"headers"/lane, "-I", ROOT/"include"]
        sp.run([*args, HERE/"probe.cpp", "-o", exe], check=True)
        audit = []
        inputs = (list(refs) if kind == "verify" else ["mixed-wide"])
        for i, tape in enumerate(inputs):
            width = WIDTHS[(i+1) % len(WIDTHS)]
            compete = kind == "verify" and i == 0
            data = execute(exe, work, tape, width, i%3, compete)
            check(data["output"] == outputs(refs[tape], sink, kind, compete), "Callback mismatch "+name)
            audit.append([tape, width, compete, data["output"]])
        print("Checked", name, flush=True)
        return name, dict(sha256=a.sha(exe), audit=audit)

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        bins = dict(pool.map(one, BUILDS))
    validate_inputs(work)
    B.write(work/"binaries.json", bins)
