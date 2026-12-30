"""Pinned ITCH controls, native probes and independent predictions."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from itertools import product
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys

import routing
import streams

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "itch-latency"
sys.path.insert(0, str(OLD))
import lookahead
from latency import b, B, E, a, prior, dense, CC, PASSES, check, ROOT, sources as previous

LANES = ("direct", "hint16", "stage", "sample", "batch", "guard", "run_simd", "book")
ENGINES = ("fused", "run_simd", "book")
BUILDS = tuple(product(CC, ENGINES, b.KINDS))
PARTS = ("hot", "wide", "enter_hot", "enter_wide")
FLAGS = {mode: flags + ["-DFF_DEPTH=16", "-DFF_HINT=1"] for mode, flags in b.FLAGS.items()}


def sources():
    names = ("probe.cpp", "updates.hpp", "prefix.hpp", "streams.py", "routing.py", "native.py",
             "test_policy.cpp")
    files = [HERE / name for name in names] + [OLD / name for name in ("lookahead.py", "pending.hpp")]
    return {**previous(), **{str(p.relative_to(ROOT)): a.sha(p) for p in files}}


def groups(case):
    flags = streams.labels(case)
    return bytes(int(v)+2*(v != flags[i-1] or (case == "rotate" and i % 128 == 0))
                 for i, v in enumerate(flags))


def pack(bits):
    return bytes(sum(1 << (7-j) for j in range(8) if bits[i+j]) for i in range(0,len(bits),8))


def mode(lane):
    if lane in ("sample", "batch"):
        return "sample"
    if lane == "guard":
        return "guard"
    return "on" if lane in ("stage", "hint16") else "off"


def predict(data):
    result = {}
    for p in ("sample", "guard"):
        seq = routing.choices(data, PASSES+1, p)
        result[p] = pack(seq[streams.WINDOWS:]).hex()
    return result


def decisions(ref, lane):
    p = mode(lane)
    if p in ref["routes"]:
        return ref["routes"][p]
    return ("ff" if p == "on" else "00") * (streams.WINDOWS*PASSES//8)


def inputs(work):
    for name in streams.CASES:
        data = streams.make(name)
        (work / "inputs" / (name+".bin")).write_bytes(data)
        (work / "inputs" / (name+".groups")).write_bytes(groups(name))


def reference(data):
    value = b.oracle.expected(data, PASSES+1)
    return dict(sha=sha256(data).hexdigest(), routes=predict(data), events=value["events"],
                digest=value["digest"], touched=value["touched"], short=b.oracle.expected(data,3)["digest"])


def engine(lane):
    return lane if lane in ("book", "run_simd") else "fused"


def execute(work, name, lane, case, phase):
    bank = work/"inputs"
    job = [work/"bin"/name, bank/(case+".bin"), lane if engine(lane) == "fused" else "direct",
           str(phase), bank/(case+".groups")]
    trial = sp.run(job, capture_output=True)
    check(not trial.returncode and not trial.stderr, f"Probe failure {job}: {trial.stderr[:600]!r}")
    return json.loads(trial.stdout)


def outcomes(ref, kind, lane):
    short = kind == "verify"
    result = [[ref["events"],ref["short" if short else "digest"]]]*2
    routes = decisions(ref,lane)
    return result, routes[:streams.WINDOWS*2//4] if short else routes


def includes(folder):
    folder.mkdir(parents=True)
    (folder/"activity.hpp").write_text(lookahead.transform()["activity.hpp"])
    shutil.copyfile(OLD/"pending.hpp", folder/"pending.hpp")


def test(folder, cc):
    exe = folder / "test_policy"
    sp.run([cc,*FLAGS["verify"],"-I",folder,HERE/"test_policy.cpp","-o",exe],check=True)
    sp.run([exe],check=True)


def audit_cases(engine_name, kind):
    cases = streams.CASES if kind=="verify" else ("slow",)
    return [(l,c) for l in LANES if engine(l)==engine_name for c in cases]


def intact(work, build):
    b.validate_inputs(work)
    for case in streams.CASES:
        check(a.sha(work/"inputs"/(case+".bin")) == build["refs"][case]["sha"] and
              (work/"inputs"/(case+".groups")).read_bytes() == groups(case), "Tape drift")
    check(dense.tree_hashes(work/"bin") == {n:r["sha"] for n,r in build["bins"].items()},
          "Executable drift")
    check(build["sources"] == sources(), "Sources changed")


def build(work, tools, jobs, cache):
    identity=sources()
    b.prepare(work,tools["gcc"],cache)
    inputs(work)
    inc=work/"inc"
    includes(inc)
    (work/"bin").mkdir()
    for tool in tools.values():
        test(inc,tool)
    cpus=sorted(os.sched_getaffinity(0))

    def compile_one(job):
        os.sched_setaffinity(0,{cpus[BUILDS.index(job)%len(cpus)]})
        cc, name, kind=job
        dest=work/"bin"/"-".join(job)
        cmd=[tools[cc],*FLAGS[kind],"-I",inc]
        if name=="book":
            cmd+=["-DPEER","-I",work/"deps/book/include","-I",work/"deps/decimal/cpp/include"]
        else:
            cmd+=["-I",work/"headers"/name,"-I",ROOT/"include"]
            if name=="run_simd":
                cmd+=["-DRUN"]
        sp.run([*cmd,HERE/"probe.cpp","-o",dest],check=True)
        print("Built",dest.name,flush=True)
        return dest.name,dict(sha=a.sha(dest),audit=[])

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        pending=pool.map(compile_one,BUILDS)
        refs={case:reference((work/"inputs"/(case+".bin")).read_bytes()) for case in streams.CASES}
        binaries=dict(pending)

    def preflight(job):
        os.sched_setaffinity(0,{cpus[BUILDS.index(job)%len(cpus)]})
        name="-".join(job)
        for i,(l,c) in enumerate(audit_cases(*job[1:])):
            row=execute(work,name,l,c,i%3)
            check((row["output"],row["routes"])==outcomes(refs[c],job[2],l), "Preflight mismatch "+name+l+c)
            binaries[name]["audit"].append([l,c])
        print("Checked",name,flush=True)

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        list(pool.map(preflight,BUILDS))
    info=dict(sources=identity,refs=refs,tools=dense.c.toolchain(tools),flags=FLAGS,bins=binaries,
              pins=dense.c.PINS)
    intact(work,info)
    B.write(work/"build.json",info)
