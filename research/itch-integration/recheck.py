"""Require the release candidate to reproduce the measured Replay binaries."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory

from study import ARCHIVE, snapshot, validate_build
from adapters_v11 import (ROOT, STUDY, TARGETS, a, check, compile_one, name,
                          observer_sources, prior)


def reproduce(work, compiler, compilers, archive, jobs):
    plan = json.loads(prior.E.read_zip(archive)["plan.json"])
    build = plan["build"]
    validate_build(build)
    check(prior.toolchain(compilers) == build["tools"], "Use the measured toolchains")
    current = snapshot()
    changes = {f for f in current.keys() | build["snapshot"].keys()
               if build["snapshot"].get(f) != current.get(f)}
    check(changes <= {"include/feedforge/profile/replay_checked.hpp"},
          f"Unexpected compiler/runtime differences: {sorted(changes)}")
    print("Compared with", plan["revision"], "changes", sorted(changes))
    schema = ROOT / "schemas/nasdaq/totalview_itch_5_0.toml"
    for proj, rel in a.HEADERS.items():
        source = STUDY / "narrow.toml" if proj == "matches" else ROOT / "pipelines/order_events.toml"
        pipeline = work / f"{proj}.toml"
        pipeline.write_text(source.read_text().replace('"portable_checked"', '"replay_checked"'))
        header = work / "headers/replay" / rel
        header.parent.mkdir(parents=True, exist_ok=True)
        sp.run([compiler, "compile", "--schema", schema, "--pipeline", pipeline,
                "--output", header], check=True)
        check(a.sha(header) == build["headers"][f"{proj}/replay"]["sha256"],
              f"Generated header differs for {proj}")

    observer_sources(work)
    for cc, cxx in compilers.items():
        sp.run([cxx, *a.FAST, "-c", STUDY / "escape.cpp", "-o", work / f"escape-{cc}.o"],
               check=True)
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        tasks = {target: pool.submit(compile_one, work, compilers[target[0]], target, "timed")
                 for target in TARGETS if target[-1] == "replay"}
        for target, task in tasks.items():
            task.result()
            cc = target[0]
            exe = work / name(target)
            sp.run([compilers[cc], *a.FAST, exe.with_suffix(".o"),
                    work / f"escape-{cc}.o", "-o", exe], check=True)
            check(a.sha(exe) == build["bins"][exe.name]["sha256"], f"Binary changed: {exe.name}")
            print(exe.name, a.sha(exe))
    check(current == snapshot(), "Sources changed during rebuild")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--compiler", required=True, type=Path)
    cli.add_argument("--gcc", default="g++")
    cli.add_argument("--clang", default="clang++")
    cli.add_argument("--archive", type=Path, default=ARCHIVE)
    cli.add_argument("--jobs", type=int, default=3)
    args = cli.parse_args()
    with TemporaryDirectory() as work:
        reproduce(Path(work), args.compiler.resolve(), dict(gcc=args.gcc, clang=args.clang),
                  args.archive, args.jobs)
