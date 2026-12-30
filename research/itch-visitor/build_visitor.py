"""Build four independent binaries per consumer and check against pinned controls."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from itertools import product
import json
from pathlib import Path
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "itch-callbacks"))
import compare as old
import collect as c
import build as b
from build import OBS, TOOLS, a, check, header, name, s, v

LANES = ("replay", "inline", "book", "auto")
CONSUMERS = list(product(TOOLS, OBS))
TARGETS = list(product(TOOLS, OBS, LANES))
ARCHIVE = HERE / "measurements.zip"


def controls():
    record = json.loads(s.prior.E.read_zip(c.ARCHIVE)["plan.json"])["build"]
    old.validate_build(record)
    return record


def build(work, base, compiler, jobs):
    prior = controls()
    check(s.prior.toolchain(TOOLS) == prior["tools"], "Use the measured toolchains")
    s.check_inputs(base)
    (work / "bin").mkdir(parents=True)
    (work / "inputs").mkdir()
    for case in b.CASES:
        a.input_file(work, case).symlink_to(a.input_file(base, case))
    for case in c.EXTRA:
        a.input_file(work, case).write_bytes(c.challenge(case))
    (work / "deps").symlink_to(base / "deps", target_is_directory=True)
    v.observer_sources(work)
    pipeline = work / "matches.toml"
    pipeline.write_text((v.STUDY / "narrow.toml").read_text().replace('"portable_checked"', '"replay_checked"'))
    record = dict(bins={}, choices={}, tools=prior["tools"], compiler=a.sha(compiler),
                  headers={}, sources=s.snapshot(), baseline=a.sha(c.ARCHIVE),
                  nm=sp.check_output(["nm", "--version"], text=True).splitlines()[0])

    def generate(lane, *options):
        dest = header(work, lane)
        dest.parent.mkdir(parents=True)
        sp.run([compiler, "compile", "--schema", s.ROOT / "schemas/nasdaq/totalview_itch_5_0.toml",
                "--pipeline", pipeline, "--output", dest, *options], check=True)
        record["headers"][lane] = a.sha(dest)
        return dest.read_bytes()

    for lane, expected in (("replay", b.previous()["headers"]["matches/replay"]["sha256"]),
                           ("inline", prior["headers"]["inline"])):
        data = generate(lane, *(["--inline-visitor"] if lane == "inline" else []))
        check(data.count(b"1.2.0") == 2 and a.digest(data.replace(b"1.2.0", b"1.1.0")) == expected,
              "Generated control differs beyond version metadata")
    for cc, cxx in TOOLS.items():
        sp.run([cxx, *a.FAST, "-c", v.STUDY / "escape.cpp", "-o", work / f"escape-{cc}.o"], check=True)

    def link(target, obj, cost):
        cc, obs, lane = target
        key = name(target)
        exe = work / "bin" / key
        sp.run([TOOLS[cc], *a.FAST, obj, work / f"escape-{cc}.o", "-o", exe], check=True)
        sections = sp.check_output(["size", "-A", exe], text=True).splitlines()
        sizes = {p[0]: int(p[1]) for line in sections
                 if (p := line.split()) and p[0] in (".text", ".rodata")}
        if lane == "auto":
            lane = record["choices"][f"{cc}-{obs}"]["selected"]
            check(exe.read_bytes() == (work / "bin" / name((cc, obs, lane))).read_bytes(),
                  "Adaptive executable changed")
        check(a.sha(exe) == prior["bins"][name((cc, obs, lane))]["sha256"], "Binary drift: " + key)
        record["bins"][key] = dict(sha256=a.sha(exe), sections=sizes, cpu_ms=cost)
        print(key, sizes, flush=True)

    with ProcessPoolExecutor(max_workers=jobs) as pool:
        # Only the ordinary optimized translation unit informs selection.
        probes = {(cc, obs): pool.submit(b.compile_one, work, (cc, obs, "replay"), "timed")
                  for cc, obs in CONSUMERS}
        tasks = {t: (pool.submit(b.compile_one, work, t, "timed"), t)
                 for t in TARGETS if t[-1] in ("inline", "book")}
        for (cc, obs), job in probes.items():
            key = f"{cc}-{obs}"
            obj = work / f"{key}-replay.o"
            link((cc, obs, "replay"), obj, job.result())
            report = work / (key + ".nm")
            report.write_bytes(sp.check_output(["nm", "-S", "-C", "--defined-only", obj]))
            lane = "auto-" + key
            content = generate(lane, "--visitor-symbols", report)
            selected, = [k for k in ("replay", "inline") if content == header(work, k).read_bytes()]
            record["choices"][key] = dict(selected=selected, symbols=report.read_text(), probe=a.sha(obj))
            print(key, "->", selected, flush=True)
            target = (cc, obs, lane)
            tasks[cc, obs, "auto"] = (pool.submit(b.compile_one, work, target, "timed"), target)
        for target, (job, actual) in tasks.items():
            link(target, work / (name(actual) + ".o"), job.result())
    check(record["compiler"] == a.sha(compiler) and record["sources"] == s.snapshot(), "Source drift")
    c.check_inputs(work, record)
    (work / "build.json").write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for flag in ("work", "base", "compiler"):
        cli.add_argument("--" + flag, type=Path, required=True)
    cli.add_argument("--jobs", type=int, default=3)
    args = cli.parse_args()
    build(args.work.resolve(), args.base.resolve(), args.compiler.resolve(), args.jobs)
