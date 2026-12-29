#!/usr/bin/env python3
"""Exploratory A/B test of the size check for known, unselected ITCH messages."""
import argparse
import json
import os
from pathlib import Path
import shutil
from statistics import median
import subprocess as sp
import tempfile

from analyze import MODES, process_time, validate
from codegen import build_compiler
from corpus import HERE, check
from preflight import FLAGS, digest
from prepare import FROZEN, INPUTS, PROJECTIONS
from run import dump, host_info, log, sha, utc, verify_build

PATCH = HERE / "probe/lookup.patch"
OUTCOMES = HERE / "probe/outcomes.cpp"
CONFIG = dict(MODES["pilot"], sessions=1)
EMITTER = "90936fb75b502601ef5edff0f59dcbbf4be4194e0dceb96a6fe619a9ea65d7d0"


def generate(root, work, cxx):
    ff = root / "ff"
    emitter = work / "src/feedforgec/emit_cpp.cpp"
    for tree in ("src", "include"):
        shutil.copytree(ff / tree, work / tree)
    check(sha(emitter) == EMITTER, "unexpected emitter revision")
    sp.run(["git", "apply", "--no-index", "--unidiff-zero", PATCH], cwd=work, check=True)
    check(sha(emitter) != EMITTER, "patch did not apply")
    compiler = work / "feedforgec"
    build_compiler({"ff": work, "toml": root / "toml"}, cxx, compiler)
    headers = {}
    for p, pipeline, path in (
        ("orders", ff / "pipelines/order_events.toml",
         "feedforge/generated/nasdaq/itch50_order_events.hpp"),
        ("matches", HERE / "narrow.toml", "itch50_matches.hpp"),
    ):
        header = work / path
        header.parent.mkdir(parents=True, exist_ok=True)
        sp.run([compiler, "compile", "--schema", ff / "schemas/nasdaq/totalview_itch_5_0.toml",
                "--pipeline", pipeline, "--output", header], check=True)
        check("sizes[discriminator]" in header.read_text(), "lookup missing")
        headers[p] = sha(header)
    return headers


def compile_and_check(root, work, build, cxx, p):
    args = ["-DITCH_MATCHES"] if p == "matches" else []
    args += ["-I", root, "-I", root / "ff/include", "-I", root / "ff/generated/include"]
    inc = ["-I", work]
    outcomes = []
    for flags in ([], inc):
        exe = work / "outcomes"
        sp.run([cxx, *FLAGS, *flags, *args, OUTCOMES, "-o", exe], check=True)
        outcomes.append(sp.check_output([exe]))
    check(outcomes[0] == outcomes[1] and outcomes[0].count(b"\n") == 2 * 256 * 65,
          f"{p}: status, size, tag or callback count differs")
    # Reuse the original commands, inserting only an include path for the variant.
    checks = {}
    for kind in ("sanitize", "timed"):
        exe = work / f"{p}-{kind}"
        cmd = build["commands"][f"{p}-ff-{kind}"]
        flags = [s.replace("$BUILD", str(root)).replace("$STUDY", str(HERE)) for s in cmd[1:-2]]
        sp.run([cxx, *inc, *flags, "-o", exe], check=True)
        for case, info in build["cases"].items():
            ref = info[p]["reference"]
            counts = [str(ref["frames"]), str(ref["events"])]
            data = root / f"{case}.bin"
            check(sha(data) == FROZEN[case]["sha256"], "input changed")
            if kind == "sanitize":
                result = sp.run([exe, *counts], input=data.read_bytes(), check=True, capture_output=True)
                check(not result.stderr and digest(result.stdout) == info[p]["trace_sha256"],
                      f"{p}/{case}: sanitized trace mismatch")
                checks[case] = digest(result.stdout)
            else:
                row = json.loads(sp.check_output([exe, data, *counts, "1", "0", "1"]))
                check(all(row[k] == v for k, v in ref.items()), f"{p}/{case}: digest mismatch")
    return dict(outcomes=digest(outcomes[0]), traces=checks, table=sha(work / f"{p}-timed"),
                switch=build["binaries"][f"{p}-ff-timed"])


def measure(root, work, plan, p, case, raw):
    ref = plan["build"]["cases"][case][p]["reference"]
    args = [ref["frames"], ref["events"], CONFIG["target_ns"], CONFIG["warmups"], CONFIG["samples"]]
    samples = {"switch": [], "table": []}
    warnings = []
    for block in range(1, 7):
        order = ("switch", "table") if block % 2 else ("table", "switch")
        for pos, lane in enumerate(order, 1):
            exe = root / f"{p}-ff-timed" if lane == "switch" else work / f"{p}-timed"
            identity = sha(exe)
            check(identity == plan["checks"][p][lane], "binary changed")
            row = json.loads(sp.check_output([exe, root / f"{case}.bin", *map(str, args)]))
            row.update(session=1, block=block, position=pos, lane=lane, projection=p, case=case,
                       executable=identity, input=FROZEN[case]["sha256"])
            log(raw, row)
            validate(row, (1, block, pos, lane), CONFIG)
            check(all(row[k] == v for k, v in ref.items()), "observer mismatch")
            samples[lane].append(process_time(row, CONFIG, warnings))
    ratios = [a / b for a, b in zip(samples["table"], samples["switch"], strict=True)]
    times = {key: median(values) for key, values in samples.items()}
    print(p, case, times, "paired table/switch", round(median(ratios), 3), flush=True)
    return dict(ns_per_frame=times, paired_median=median(ratios), ratios=ratios, warnings=warnings)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--cpu", type=int, help="Linux logical CPU")
    options = parser.parse_args()
    root, out = options.build.resolve(), options.out.resolve()
    build = json.loads((root / "build.json").read_text())
    verify_build(build, root)
    cxx = os.environ.get("CXX", "c++")
    check(sp.check_output([cxx, "--version"], text=True).splitlines()[0] == build["compiler"]
          and sp.check_output([cxx, "-dumpmachine"], text=True).strip() == build["target"],
          "use the same compiler and target as prepare.py")
    out.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        headers = generate(root, work, cxx)
        checks = {p: compile_and_check(root, work, build, cxx, p) for p in PROJECTIONS}
        if options.cpu is not None:
            check(hasattr(os, "sched_getaffinity") and options.cpu in os.sched_getaffinity(0),
                  "select an available Linux CPU")
            os.sched_setaffinity(0, {options.cpu})
        plan = dict(start=utc(), host=host_info(), config=CONFIG, headers=headers, checks=checks,
                    build=build, code={f.name: sha(f) for f in (PATCH, OUTCOMES, Path(__file__))})
        (out / "plan.json").write_text(dump(plan))
        with (out / "raw.jsonl").open("x") as raw:
            summary = {f"{p} / {case}": measure(root, work, plan, p, case, raw)
                       for p in PROJECTIONS for case in INPUTS}
        verify_build(build, root)
        (out / "summary.json").write_text(dump(summary))
        (out / "SHA256SUMS").write_text("".join(f"{sha(out / f)}  {f}\n"
                                                for f in ("plan.json", "raw.jsonl", "summary.json")))


if __name__ == "__main__":
    main()
