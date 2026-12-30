"""Does the installed compiler reproduce both measured paths with the flag off/on?"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory

from build import TOOLS, TARGETS, a, check, compile_one, header, name, previous, s, v
from collect import ARCHIVE


def recheck(compiler, work, jobs):
    record = json.loads(s.prior.E.read_zip(ARCHIVE)["plan.json"])["build"]
    check(s.prior.toolchain(TOOLS) == record["tools"], "Use the recorded C++ toolchains")
    schema = s.ROOT / "schemas/nasdaq/totalview_itch_5_0.toml"
    pipeline = work / "matches.toml"
    pipeline.write_text((v.STUDY / "narrow.toml").read_text().replace('"portable_checked"', '"replay_checked"'))
    hashes = {"inline": record["headers"]["inline"],
              "replay": previous()["headers"]["matches/replay"]["sha256"]}
    for lane, digest in hashes.items():
        dest = header(work, lane)
        dest.parent.mkdir(parents=True)
        args = ["--inline-visitor"] if lane == "inline" else []
        sp.run([compiler, "compile", "--schema", schema, "--pipeline", pipeline, "--output", dest,
                *args], check=True)
        check(a.sha(dest) == digest, f"{lane} generated header changed")
        print("Verified header", lane, digest)
    v.observer_sources(work)
    for cc, cxx in TOOLS.items():
        sp.run([cxx, *a.FAST, "-c", v.STUDY / "escape.cpp", "-o", work / f"escape-{cc}.o"], check=True)
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        tasks = {target: pool.submit(compile_one, work, target, "timed")
                 for target in TARGETS if target[2] in hashes}
        for target, job in tasks.items():
            job.result()
            cc = target[0]
            exe = work / name(target)
            sp.run([TOOLS[cc], *a.FAST, exe.with_suffix(".o"), work / f"escape-{cc}.o", "-o", exe],
                   check=True)
            check(a.sha(exe) == record["bins"][exe.name]["sha256"], "Rebuild differs: " + exe.name)
            print("Verified", exe.name, a.sha(exe))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--compiler", type=Path, required=True)
    cli.add_argument("--jobs", type=int, default=3)
    args = cli.parse_args()
    with TemporaryDirectory() as temp:
        recheck(args.compiler.resolve(), Path(temp), args.jobs)
