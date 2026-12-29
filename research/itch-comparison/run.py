#!/usr/bin/env python3
"""Collect a balanced ITCH replay series, or check an archived run offline."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import subprocess as sp
import time

from analyze import MODES, summarize
from corpus import HERE, check
from preflight import FLAGS, LANES, digest
from prepare import ALL_PINS, FROZEN, INPUTS, PROJECTIONS, code_hashes
from schedule import schedule

SUITES = {"primary": INPUTS[:1], "replicate": INPUTS[:2], "matrix": INPUTS}
NAMES = {"ff": "FeedForge projected", "all": "FeedForge full", "book": "groovg",
         "jump": "JumpCodeFrog", "overlay": "itchcpp lazy", "eager": "itchcpp eager"}
CONTENTS = ("plan.json", "raw.jsonl", "environment.jsonl", "summary.json", "report.md")


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def dump(obj):
    return json.dumps(obj, indent=2, allow_nan=False) + "\n"


def log(file, obj):
    print(json.dumps(obj, separators=(",", ":"), allow_nan=False), file=file, flush=True)


def probe(*cmd):
    try:
        return sp.check_output(cmd, stderr=sp.DEVNULL, timeout=10, text=True).strip()
    except (OSError, sp.SubprocessError):
        return None


def host_info():
    info = dict(system=platform.system(), machine=platform.machine(), release=platform.release(),
                python=platform.python_version())
    if platform.system() == "Darwin":
        info.update(chip=probe("sysctl", "-n", "machdep.cpu.brand_string"),
                    memory=probe("sysctl", "-n", "hw.memsize"), os=probe("sw_vers"),
                    sdk=probe("xcrun", "--show-sdk-version"), translated=probe("sysctl", "-n",
                                                                             "sysctl.proc_translated"),
                    deployment=os.environ.get("MACOSX_DEPLOYMENT_TARGET", "compiler default"),
                    scheduling="foreground default QoS, OS-managed cores")
        check(info["machine"] == "arm64" and info["translated"] != "1", "use native arm64")
    elif platform.system() == "Linux":
        cpu = Path("/proc/cpuinfo").read_text().split("\n\n")[0]
        info["chip"] = next((s.split(":", 1)[1].strip() for s in cpu.splitlines()
                             if s.startswith("model name")), "unknown")
        info["hypervisor_flag"] = "hypervisor" in cpu.split()
        info["affinity"] = sorted(os.sched_getaffinity(0))
        info["cpu_quota"] = probe("cat", "/sys/fs/cgroup/cpu.max")
    return info


def snapshot(phase, case, projection, session, block):
    result = dict(phase=phase, case=case, projection=projection, session=session,
                  block=block, utc=utc())
    if platform.system() == "Darwin":
        for key in ("batt", "custom", "therm"):
            result[key] = probe("pmset", "-g", key)
    elif platform.system() == "Linux":
        result["load"] = os.getloadavg()
    return result


def trial_order(suite, projection):
    return [(case, p) for p in (PROJECTIONS if projection == "both" else (projection,))
            for case in SUITES[suite]]


def sha(path):
    return digest(path.read_bytes())


def runner_hashes():
    return {n: sha(HERE / n) for n in ("run.py", "schedule.py", "schedule.csv", "analyze.py")}


def verify_build(build, root=None):
    check(build["pins"] == ALL_PINS and build["flags"] == FLAGS, "source pins or flags changed")
    check(build["code"] == code_hashes(), "rebuild with the same benchmark source")
    for case in INPUTS:
        if root:
            check(sha(root / f"{case}.bin") == FROZEN[case]["sha256"], f"input drift: {case}")
        for p in PROJECTIONS:
            test = build["cases"][case][p]
            ref = test["reference"]
            frozen = FROZEN[case]
            count = frozen["order_events" if p == "orders" else "match_events"]
            check(test["passed"] == list(LANES) and ref["events"] == count
                  and ref["frames"] == frozen["frames"] and ref["bytes"] == frozen["bytes"],
                  f"inconsistent verification for {case} {p}")
    if root:
        for p in PROJECTIONS:
            for lane in LANES:
                name = f"{p}-{lane}-timed"
                check(sha(root / name) == build["binaries"][name], f"executable drift: {name}")


def check_row(row, plan, case, projection):
    build = plan["build"]
    key = f"{projection}-{row['lane']}-timed"
    ref = build["cases"][case][projection]["reference"]
    check(row["case"] == case and row["projection"] == projection
          and row["executable"] == build["binaries"][key]
          and row["input"] == FROZEN[case]["sha256"], f"identity mismatch for {key}")
    check(all(row[k] == v for k, v in ref.items()), f"reference mismatch for {key}")


def collect(out, root, plan):
    mode = plan["mode"]
    config = MODES[mode]
    with (out / "raw.jsonl").open("x") as raw, (out / "environment.jsonl").open("x") as env:
        for case, projection in trial_order(plan["suite"], plan["projection"]):
            data = root / f"{case}.bin"
            ref = plan["build"]["cases"][case][projection]["reference"]
            for s, b, *order in schedule():
                if s > config["sessions"]:
                    break
                if mode == "study":
                    idle = 300 if b == 1 else 60
                    print(f"Cooling for {idle} s", flush=True)
                    time.sleep(idle)
                print(f"{projection} {case} session {s} block {b}", flush=True)
                log(env, snapshot("before", case, projection, s, b))
                for pos, lane in enumerate(order, 1):
                    binary = root / f"{projection}-{lane}-timed"
                    identity = sha(binary)
                    check(identity == plan["build"]["binaries"][binary.name], "binary changed")
                    args = [ref["frames"], ref["events"], config["target_ns"],
                            config["warmups"], config["samples"]]
                    row = json.loads(sp.check_output([binary, data, *map(str, args)]))
                    row.update(case=case, projection=projection, session=s, block=b,
                               position=pos, lane=lane, executable=identity,
                               input=FROZEN[case]["sha256"])
                    log(raw, row)
                    check_row(row, plan, case, projection)
                log(env, snapshot("after", case, projection, s, b))


def render(plan, results):
    host = plan["host"]
    lines = ["# FeedForge · ITCH replay", "",
             f"**{plan['mode'].upper()}** · {host['system']} {host['machine']} · "
             f"{host.get('chip', 'unspecified CPU')} · {plan['build']['compiler']}", "",
             f"Harness revision \x60{plan['revision']}\x60. Each input contains 1,048,576 "
             "synthetic frames. All paths consume the same fields within each comparison.", "",
             "Times include framing, decoding and the observer. Medians use one estimate per "
             "process. The paired ratio compares FeedForge projected with groovg within each "
             "block. A ratio below 1 means less elapsed time for FeedForge. The intervals "
             "describe variation within this run. They exclude systematic machine effects.", "",
             "Smoke and pilot runs are exploratory. Check all warning details and host logs "
             "before drawing conclusions. No run automatically qualifies for a performance claim."]
    for key, summary in results.items():
        lines += ["", f"## {key}", "",
                  f"{summary['events']:,} emitted per pass ({summary['emit_fraction']:.2%}). "
                  f"{len(summary['warnings'])} quality flags. All observations retained.", "",
                  "| Decoder | ns/input frame | M frames/s | GB/s | MAD / median |",
                  "|---|---:|---:|---:|---:|"]
        for lane in LANES:
            v = summary["lanes"][lane]
            lines.append(f"| {NAMES[lane]} | {v['ns_per_frame']:.3f} | "
                         f"{v['frames_per_second']/1e6:.2f} | {v['gb_per_second']:.3f} | "
                         f"{v['mad_pct']:.2f}% |")
        pair = summary["paired"]
        detail = f"Paired time ratio **{pair['ratio']:.3f}**"
        if pair["ci95"]:
            lo, hi = pair["ci95"]
            detail += f" with a 95% bootstrap interval of {lo:.3f} to {hi:.3f}"
        lines += ["", detail + ".", "",
                  "Session ratios " + ", ".join(f"{x:.3f}" for x in pair["session_ratios"]) + "."]
    return "\n".join(lines) + "\n"


def analyze(out):
    plan = json.loads((out / "plan.json").read_text())
    check(plan["runner"] == runner_hashes(), "use the collection revision to analyze these rows")
    verify_build(plan["build"])
    check(plan["projection"] in (*PROJECTIONS, "both") and plan["suite"] in SUITES,
          "invalid workload selection")
    mode = plan["mode"]
    check(plan["config"] == MODES[mode], "schedule configuration changed")
    rows = [json.loads(line) for line in (out / "raw.jsonl").read_text().splitlines()]
    env = [json.loads(line) for line in (out / "environment.jsonl").read_text().splitlines()]
    groups = trial_order(plan["suite"], plan["projection"])
    n = MODES[mode]["sessions"] * 36
    check(len(rows) == len(groups) * n and len(env) == len(groups) * n // 3, "incomplete archive")
    results = {}
    for i, (case, p) in enumerate(groups):
        group = rows[i*n:(i+1)*n]
        for row in group:
            check_row(row, plan, case, p)
        for j in range(n // 3):
            r = env[i*n//3+j]
            check((r["case"], r["projection"], r["session"], r["block"], r["phase"]) ==
                  (case, p, j//12+1, j//2%6+1, ("before", "after")[j%2]), "snapshot drift")
        results[f"{p} / {case}"] = summarize(group, mode)
    # Avoid environment-specific last-bit differences in log/exp on reanalysis.
    results = json.loads(json.dumps(results), parse_float=lambda v: round(float(v), 10))
    return results, render(plan, results)


def checksums(out):
    return "".join(f"{sha(out / name)}  {name}\n" for name in CONTENTS)


def validate(out):
    check((out / "SHA256SUMS").read_text() == checksums(out), "archive hash mismatch")
    results, report = analyze(out)
    check(report == (out / "report.md").read_text(), "report differs from recomputed values")
    check(dump(results) == (out / "summary.json").read_text(), "summary differs from raw rows")
    print(f"Verified {len(results)} comparisons in {out}")


def run(args):
    root, out = args.build.resolve(), args.out.resolve()
    if args.cpu is not None:
        check(platform.system() == "Linux" and args.cpu in os.sched_getaffinity(0),
              "choose an available Linux CPU")
        os.sched_setaffinity(0, {args.cpu})
    build = json.loads((root / "build.json").read_text())
    verify_build(build, root)
    if platform.system() == "Darwin" and args.mode == "study":
        check("Apple clang" in build["compiler"] and build["target"].startswith(("arm64", "aarch64")),
              "study mode on macOS requires native AppleClang")
    revision = probe("git", "-C", str(HERE), "rev-parse", "HEAD")
    check(revision and probe("git", "-C", str(HERE), "status", "--porcelain", "--", ".") == "",
          "collect from a clean checkout of the study. Put output under results/ or outside the repository")
    plan = dict(mode=args.mode, suite=args.suite, projection=args.projection, revision=revision,
                runner=runner_hashes(), config=MODES[args.mode], started=utc(),
                host=host_info(), build=build)
    out.mkdir(parents=True, exist_ok=False)
    (out / "plan.json").write_text(dump(plan))
    collect(out, root, plan)
    verify_build(build, root)
    results, report = analyze(out)
    (out / "summary.json").write_text(dump(results))
    (out / "report.md").write_text(report)
    (out / "SHA256SUMS").write_text(checksums(out))
    validate(out)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    start = sub.add_parser("collect", help="time the verified adapters")
    start.add_argument("--build", required=True, type=Path)
    start.add_argument("--out", required=True, type=Path)
    start.add_argument("--mode", choices=MODES, default="pilot")
    start.add_argument("--suite", choices=SUITES, default="replicate")
    start.add_argument("--projection", choices=(*PROJECTIONS, "both"), default="orders")
    start.add_argument("--cpu", type=int, help="pin the process tree to a Linux logical CPU")
    verify = sub.add_parser("validate", help="verify hashes and recompute all results")
    verify.add_argument("out", type=Path)
    options = cli.parse_args()
    if options.command == "collect":
        run(options)
    else:
        validate(options.out)
