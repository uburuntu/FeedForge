"""Compile the exact v1.1 adapters with two new generated matches headers."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import itertools
import json
from pathlib import Path
import shutil
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "itch-integration"))
import study as s
import adapters_v11 as v
from adapters_v11 import a, check, name

LANES = ("replay", "book", "inline", "reorder")
OBS = ("matches", "varied", "activity")
TOOLS = {"gcc": "g++", "clang": "clang++"}
TARGETS = list(itertools.product(TOOLS, OBS, LANES))
DENSE = s.DENSE_CASE
CASES = (*s.PRIMARY, "rate-0")
ALT = "trade-heavy"


def previous():
    build = json.loads(s.prior.E.read_zip(s.ARCHIVE)["plan.json"])["build"]
    s.validate_build(build)
    return build


def trade_input():
    mix = dict(s.sweep_mix(10000), seed=0x50434501)
    counts = mix["types"]
    counts["E"], counts["P"] = counts["P"], counts["E"]
    return s.materialize(s.mixed(s.fixtures(s.ROOT), mix, s.FRAMES, False))[0]


def reordered(text):
    """Experimental counterfactual for the three-way fixture only."""
    start = text.index("        case 0x45U:", text.index("  struct visitor {"))
    middle = text.index("        default:", start)
    end = text.index("\n      }\n", middle)
    fallback = text[start:middle].replace("case 0x45U:", "default:")
    explicit = text[middle:end].replace("default:", "case 0x50U:")
    return text[:start] + explicit + "\n" + fallback.rstrip() + text[end:]


def header(work, lane):
    return work / "headers" / lane / "itch50_matches.hpp"


def compile_one(work, target, kind):
    return v.compile_one(work, TOOLS[target[0]], target, kind)


def make(work, base, compiler, jobs):
    original = previous()
    # Keep the two controls exactly as built, down to their linked bytes.
    check(s.prior.toolchain(TOOLS) == original["tools"], "Use the measured toolchain versions")
    s.check_inputs(base)
    (work / "bin").mkdir(parents=True)
    (work / "inputs").mkdir()
    for case in CASES:
        a.input_file(work, case).symlink_to(a.input_file(base, case))
    a.input_file(work, ALT).write_bytes(trade_input())
    (work / "deps").symlink_to(base / "deps", target_is_directory=True)
    v.observer_sources(work)
    header(work, "replay").parent.mkdir(parents=True)
    shutil.copy2(header(base, "replay"), header(work, "replay"))
    pipeline = work / "matches.toml"
    pipeline.write_text((v.STUDY / "narrow.toml").read_text().replace('"portable_checked"', '"replay_checked"'))
    for lane in LANES[2:]:
        header(work, lane).parent.mkdir(parents=True)
    sp.run([compiler, "compile", "--schema", s.ROOT / "schemas/nasdaq/totalview_itch_5_0.toml",
            "--pipeline", pipeline, "--output", header(work, "inline")], check=True)
    header(work, "reorder").write_text(reordered(header(work, "inline").read_text()))
    record = dict(bins={}, tools=original["tools"], compiler=a.sha(compiler),
                  headers={k: a.sha(header(work, k)) for k in LANES[2:]},
                  sources=s.snapshot(), baseline=a.sha(s.ARCHIVE))
    for cc, cxx in TOOLS.items():
        sp.run([cxx, *a.FAST, "-c", v.STUDY / "escape.cpp", "-o", work / f"escape-{cc}.o"],
               check=True)
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        tasks = {}
        for target in TARGETS:
            cc, obs, lane = target
            key = name(target)
            if lane in LANES[:2]:
                src = base / "bin" / key
                meta = original["bins"][key]
                check(a.sha(src) == meta["sha256"], "Control changed: " + key)
                shutil.copy2(src, work / "bin" / key)
                record["bins"][key] = meta
            else:
                tasks[target] = pool.submit(compile_one, work, target, "timed")
        traces = {t: pool.submit(compile_one, work, t, "trace")
                  for t in TARGETS if t[1] == "matches"}
        for target, job in tasks.items():
            key = name(target)
            cc = target[0]
            cost = job.result()
            exe = work / "bin" / key
            sp.run([TOOLS[cc], *a.FAST, work / (key + ".o"), work / f"escape-{cc}.o", "-o", exe], check=True)
            sections = sp.check_output(["size", "-A", exe], text=True).splitlines()
            sizes = {p[0]: int(p[1]) for line in sections
                     if (p := line.split()) and p[0] in (".text", ".rodata")}
            record["bins"][key] = dict(sha256=a.sha(exe), sections=sizes, cpu_ms=[cost])
            print(key, sizes, flush=True)
        for target, job in traces.items():
            job.result()
            key = name(target)
            trace = work / "trace"
            sp.run([TOOLS[target[0]], *a.FAST, work / (key + "-trace.o"), "-o", trace], check=True)
            hashes = {}
            for case in (*CASES, ALT):
                source = a.input_file(work, case).read_bytes()
                if case == ALT:
                    frames = events = s.FRAMES
                    expected = a.digest(s.consumer.c.populations.match_trace(source))
                else:
                    meta = a.REFS[case]["matches"]
                    frames, events = (meta["reference"][k] for k in ("frames", "events"))
                    expected = meta["trace_sha256"]
                data = sp.check_output([trace, str(frames), str(events)], input=source)
                hashes[case] = a.digest(data)
                check(hashes[case] == expected, f"Ordered trace drift: {case} / {key}")
            record["bins"][key]["traces"] = hashes
    (work / "build.json").write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for flag in ("work", "base", "compiler"):
        cli.add_argument("--" + flag, type=Path, required=True)
    cli.add_argument("--jobs", type=int, default=3)
    args = cli.parse_args()
    make(args.work.resolve(), args.base.resolve(), args.compiler.resolve(), args.jobs)
