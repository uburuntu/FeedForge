"""Balanced BinaryFILE replay. Only the generated header varies across FeedForge lanes."""
from concurrent.futures import ThreadPoolExecutor
from itertools import product
import json
from math import exp, log
from pathlib import Path
import re
from statistics import median
import subprocess as sp
import sys

import generate as gen
import check as conformance

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from prepare_inputs import ROOT, STUDY, REFS, PINS
from preflight import targets, FLAGS, digest
from corpus import splitmix64, check
from analyze import validate, mad, process_time

FF = ("switch", "table", *gen.VARIANTS)
LANES = (*FF, "book", "jump", "overlay", "eager")
CC = ("gcc", "clang")
PROJ = ("orders", "matches")
CASES = tuple(case for case in REFS if case.startswith("2019-"))
CONFIG = dict(target_ns=5_000_000, warmups=1, samples=3, floor_ns=2_500_000)
BASE = [*FLAGS, "-mssse3"]
SAN = ["-std=c++23", "-O1", "-mssse3", "-fsanitize=address,undefined",
       "-fno-sanitize-recover=all", "-fno-omit-frame-pointer", "-no-pie"]
KINDS = ("timed", "trace", "sanitize", "probe")
BUILDS = tuple(product(CC, PROJ, LANES, KINDS))


def inputs(work):
    for case, entry in REFS.items():
        path = work.parent / "inputs" / (case + ".bin")
        check(digest(path.read_bytes()) == entry["sha256"], f"input mismatch {case}")
        yield case, path


def header(work, lane):
    return (work.parent / "headers" if lane in ("switch", "table") else work / "variants") / lane


def arguments(work, proj, lane, kind):
    src = {key: work.parent / "deps" / key for key in PINS}
    args = targets(dict(src, ff=ROOT))[lane if lane not in FF else "ff"]
    flags = list(SAN if kind == "sanitize" else BASE)
    if proj == "matches":
        flags.append("-DITCH_MATCHES")
    if lane in FF:
        flags.extend(["-I", header(work, lane)])
    if kind in ("probe", "timed"):
        flags.extend(["-DITCH_TIMED", STUDY / "escape.cpp"])
    if kind == "probe":
        flags.append("-DITCH_ALLOC_CHECK")
    return [*flags, *args]


def trial(exe, path, proj, case, target, warmups, samples):
    ref = REFS[case][proj]["reference"]
    record = json.loads(sp.check_output([exe, path, str(ref["frames"]), str(ref["events"]),
                                         str(target), str(warmups), str(samples)]))
    check(all(record[k] == v for k, v in ref.items()), f"{exe.name}/{case} checksum")
    return record


def audit(exe, path, case, proj, lane, kind):
    ref = REFS[case][proj]["reference"]
    args = [str(ref["frames"]), str(ref["events"])]
    excluded = lane == "jump" and case == "coverage23"
    if kind in ("trace", "sanitize"):
        result = sp.run([exe, *args], input=path.read_bytes(), capture_output=True)
        check(result.returncode == (3 if excluded else 0)
              and result.stderr == (b"unsupported O\n" if excluded else b"")
              and digest(result.stdout) == REFS[case][proj]["trace_sha256"],
              f"{exe.name}/{case} trace mismatch {result.stderr[:400]}")
    elif not excluded:
        if kind == "probe":
            obs = json.loads(sp.check_output([exe, path, *args, "0", "0", "0"]))
            check(obs == {"allocations": 0}, f"{exe.name}/{case} operator new")
        else:
            trial(exe, path, proj, case, 1, 0, 1)


def instructions(exe):
    output = sp.check_output(["objdump", "-d", "-Mintel", "--no-show-raw-insn", exe], text=True)
    # Keep function, offset and instruction for every static site, including compiler choices.
    sites = []
    symbol = ""
    for line in output.splitlines():
        if line.endswith(">:"):
            symbol = line.split("<", 1)[1][:-2]
        if re.search(r":\s+(?:pshufb|prefetch\w+)\s", line):
            sites.append([symbol, line.strip()])
    return sites


def validate_sites(lane, sites):
    text = "\n".join(asm for _, asm in sites)
    check(("prefetcht0" in text) == (lane in ("hint", "both")), "unexpected T0 lowering")
    if lane in ("both", "simd"):
        check("pshufb" in text, "SSSE3 instruction missing")


def build(work: Path, compilers):
    paths = dict(inputs(work))
    gen.generate(work.parent / "headers", work / "variants")
    for dep, (_, sha) in PINS.items():
        root = work.parent / "deps" / dep
        check(sp.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip() == sha
              and not sp.check_output(["git", "status", "--porcelain"], cwd=root), "Source drift")
    meta = dict(config=CONFIG, flags=BASE, sanitizer=SAN, pins=PINS, binaries={}, sites={},
                headers={lane: {str(p): digest((header(work, lane)/p).read_bytes())
                                for p in gen.PINS} for lane in FF}, conformance={})

    def compile_one(key):
        cc, proj, lane, kind = key
        exe = work / "-".join(key)
        command = [compilers[cc], *arguments(work, proj, lane, kind), "-o", exe]
        sp.run(command, check=True)
        for case, path in paths.items():
            audit(exe, path, case, proj, lane, kind)
        sites = None
        if kind == "timed":
            sites = instructions(exe)
            if lane in FF:
                validate_sites(lane, sites)
        return exe.name, digest(exe.read_bytes()), sites

    with ThreadPoolExecutor(max_workers=4) as pool:
        for name, sha, sites in pool.map(compile_one, BUILDS):
            print("Validated", name, flush=True)
            meta["binaries"][name] = sha
            if sites is not None:
                meta["sites"][name] = sites
    for cc in CC:
        meta["conformance"][cc] = conformance.verify(
            work / "variants", compilers[cc], jobs=4, sanitize=True)
    (work / "build.json").write_text(json.dumps(meta, indent=2) + "\n")


def schedule():
    rng = splitmix64(0x53494D44)
    cells = list(product(CC, PROJ, CASES))
    plans = {}
    for cell in cells:
        labels = sorted(LANES, key=lambda _: next(rng))
        # Even Williams square. Every directed adjacent pair occurs once per cell.
        rows = [[labels[(offset+i) % 10] for i in (0, 1, 9, 2, 8, 3, 7, 4, 6, 5)]
                for offset in range(10)]
        plans[cell] = sorted(rows, key=lambda _: next(rng))
    for b in range(10):
        for cell in sorted(cells, key=lambda _: next(rng)):
            for pos, lane in enumerate(plans[cell][b], 1):
                yield *cell, b+1, pos, lane


def metadata(slot, plan):
    cc, projection, case, b, pos, lane = slot
    name = f"{cc}-{projection}-{lane}-timed"
    return dict(compiler=cc, projection=projection, case=case, block=b, position=pos,
                lane=lane, session=1, executable=plan["binaries"][name],
                sha256=REFS[case]["sha256"])


def collect(work: Path, out: Path):
    saved = (work / "build.json").read_bytes()
    plan = json.loads(saved)
    paths = dict(inputs(work))
    (out / "plan.json").write_bytes(saved)
    with (out / "raw.jsonl").open("x", buffering=1) as sink:
        for slot in schedule():
            cc, proj, case, b, pos, lane = slot
            if pos == 1:
                print("Block", b, cc, proj, case, flush=True)
            executable = work / f"{cc}-{proj}-{lane}-timed"
            obs = trial(executable, paths[case], proj, case, CONFIG["target_ns"],
                        CONFIG["warmups"], CONFIG["samples"])
            sink.write(json.dumps({**obs, **metadata(slot, plan)}) + "\n")
    dict(inputs(work))  # Recheck every file after the last timed invocation.


def check_plan(plan):
    pins = json.loads((STUDY / "dispatch/baseline/conformance.json").read_bytes())
    expected = {f"{l}-{p}": pins[p] for l, p in product(gen.VARIANTS, PROJ)}
    check(plan["config"] == CONFIG and plan["flags"] == BASE and plan["sanitizer"] == SAN
          and plan["pins"] == PINS and plan["conformance"] == {cc: expected for cc in CC},
          "invalid protocol or transcript")
    check(set(plan["binaries"]) == {"-".join(t) for t in BUILDS}, "binary set mismatch")
    names = {"-".join(t): t[2] for t in BUILDS if t[-1] == "timed"}
    check(names.keys() == plan["sites"].keys(), "missing instruction records")
    for name, lane in names.items():
        if lane in FF:
            validate_sites(lane, plan["sites"][name])


def pair(xs, ys):
    ratios = [x/y for x, y in zip(xs, ys, strict=True)]
    return dict(ratio=exp(median(map(log, ratios))), wins=sum(r < 1 for r in ratios),
                pairs=ratios)


def summarize(rows, plan):
    timings = {}
    for slot, row in zip(schedule(), rows, strict=True):
        cc, proj, case, b, pos, lane = slot
        validate(row, (1, b, pos, lane), CONFIG)
        expected = {**metadata(slot, plan), **REFS[case][proj]["reference"]}
        check(all(row.get(k) == v for k, v in expected.items()), "identity or checksum mismatch")
        result = timings.setdefault("/".join(slot[:3]), {}).setdefault(lane, dict(times=[], flags=[]))
        warnings = []
        result["times"].append(process_time(row, CONFIG, warnings))
        if warnings:
            result["flags"].append(b)

    for cell in timings.values():
        for lane, obs in cell.items():
            times = obs["times"]
            ns = median(times)
            obs.update(ns=ns, mad=mad(times, ns)/ns,
                       vs={base: pair(times, cell[base]["times"])
                           for base in ("switch", "book", "table", "split", "simd")})
    return timings


def verify(out: Path):
    plan = json.loads((out / "plan.json").read_bytes())
    check_plan(plan)
    with (out / "raw.jsonl").open() as f:
        return summarize(map(json.loads, f), plan)
