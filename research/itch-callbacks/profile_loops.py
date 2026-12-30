"""Profile the timed Clang replay loops and verify their linked instruction sites offline."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from itertools import product
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "itch-integration"))
from diagnose import E, symbol, tool
from study import DENSE_CASE, a, check, consumer, digest, name

LANES = {"replay": "v1.1", "book": "itch-book", "inline": "Inline", "reorder": "Reorder"}
OBS = {"matches": "Uniform", "varied": "Varied", "activity": "Activity"}
TARGETS = list(product(("clang",), OBS, LANES))
DATA = a.REFS[DENSE_CASE]
PASSES = 3  # Observer check, one calibration pass and one sample.


@cache
def references():
    plain = DATA["matches"]["reference"]
    return dict(matches=plain, varied=consumer.varied(DENSE_CASE),
                activity=dict(plain, digest=digest(PASSES)))


def metadata(build, version):
    return dict(version=version, flags=tool.FLAGS, input=DATA["sha256"], observers=references(),
                binaries={name(t): build["bins"][name(t)]["sha256"] for t in TARGETS})


def costs(text):
    # The cost row directly after a calls= edge repeats inclusive callee work.
    body = re.sub(r"^calls=.*\n0x.*$", "", text, flags=re.M)
    for line in body.splitlines():
        if line.startswith("0x"):
            pc, _, *events = line.split()
            if events:
                yield int(pc, 16), [*map(int, events)] + [0] * (len(tool.METRICS) - len(events))


def assembly(text):
    return {int(m[1], 16): m[2] for m in
            re.finditer(r"^ *([a-f0-9]+):\t[a-f0-9 ]+\t(.*)$", text, re.M)}


def collect(work, out, build, jobs):
    meta = metadata(build, tool._tool("valgrind", "--version").strip())
    source = a.input_file(work, DENSE_CASE)
    check(a.sha(source) == meta["input"], "Unexpected dense input")
    out.mkdir(parents=True)
    (out / "tool.json").write_text(json.dumps(meta, indent=2) + "\n")

    def run(target):
        _, obs, lane = target
        key = name(target)
        exe = work / "bin" / key
        asm, raw = out / (key + ".asm"), out / (key + ".out")
        check(a.sha(exe) == meta["binaries"][key], f"Binary drift for {key}")
        check(tool.disassemble(exe, lane, asm), f"No unique entry in {key}")
        tool.simulate(exe, source, meta["observers"][obs], lane, raw)
        # Keep the complete outer symbol and the executed instructions of outlined callees.
        extra = {pc for pc, _ in costs(raw.read_text())} - assembly(asm.read_text()).keys()
        if extra:
            text = tool._tool("objdump", "-d", "-w", "-j", ".text", exe)
            with asm.open("a") as stream:
                print("\nExecuted callee instructions", file=stream)
                for line in text.splitlines():
                    m = re.match(r"^ *([a-f0-9]+):\t", line)
                    if m and int(m[1], 16) in extra:
                        print(line, file=stream)
        check(a.sha(exe) == meta["binaries"][key], f"Binary drift for {key}")
        print("Profiled", key, flush=True)

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        list(pool.map(run, TARGETS))
    check(a.sha(source) == meta["input"], "Input changed during profiling")
    E.write_zip(out / "profiles.zip", {p.name: p.read_bytes() for p in sorted(out.iterdir())})


def summarize(files, target, temp):
    _, obs, lane = target
    key = name(target)
    temp.write_bytes(files.pop(key + ".asm"))
    info = tool.inspect(temp, lane)
    code = assembly(temp.read_text())
    raw = files.pop(key + ".out").decode()
    check("ob=" + key in raw.splitlines(), f"Unmatched profile for {key}")
    counts, _ = tool.profile(raw, lane, info["address"], info["bytes"])
    rows = list(costs(raw))
    check([sum(col) for col in zip(*(v for _, v in rows), strict=True)] ==
          [counts[k] for k in tool.METRICS], f"Self costs differ from totals in {key}")
    calls = sum(v[0] for pc, v in rows if code[pc].startswith("call"))
    edges = re.findall(r"^calls=(\d+) .*\n(0x[0-9a-f]+) ", raw, re.M)
    check(calls == sum(int(n) for n, site in edges if int(site, 16) in code),
          f"Call instructions disagree with Callgrind edges for {key}")
    misses = sorted(((v[2], pc) for pc, v in rows if v[2]), reverse=True)
    hot = ", ".join(f"`{pc:#x}` ({n:,})" for n, pc in misses[:2])
    scale = PASSES * DATA["matches"]["reference"]["frames"]
    ir, bc, bcm, bi, bim = (counts[k] / scale for k in tool.METRICS)
    check(bi == bim == 0, f"Include indirect branches in the report for {key}")
    return (f'| {OBS[obs]} | {LANES[lane]} | {info["bytes"]:,} | {calls:,} | '
            f'{ir:.2f} | {bc:.2f} | {bcm*1000:.2f} | {hot} |')


def report(build, path):
    files = E.read_zip(path)
    meta = json.loads(files.pop("tool.json"))
    check(meta == metadata(build, meta["version"]), "Profiles disagree with the timing build")
    header = f"""# Clang callback profiles

[Study](README.md) · [Raw profiles and disassembly](profiles.zip) · [Collector](profile_loops.py)

Callgrind ({meta["version"]}) followed three passes over the same 131,072 fully
selected frames per binary. Collection checked the observer words and, for
Activity, the final table digest. Verification matches all twelve binary
hashes to the timing build and reconciles individual instruction costs with
the totals across all three replay calls.

Instructions and conditional branches are per frame. The miss column counts
**simulated conditional misses per 1,000 frames**. All twelve runs recorded
zero indirect branches. Calls count executed call instructions across all
393,216 frames, cross-checked against the recorded call edges.
The last column lists the two branches with the most simulated conditional
misses, with raw counts. Each `.asm` file includes the outer symbol and
any executed instructions in callees. Bytes cover only the outer symbol.

| Observer | Path | Bytes | Calls | Instructions | Conditional | Misses | Branch sites |
|---|---|---:|---:|---:|---:|---:|---|
"""
    with TemporaryDirectory() as tmp:
        rows = [summarize(files, t, Path(tmp) / "loop.asm") for t in TARGETS]
    check(not files, "Unexpected profile archive members")
    return header + "\n".join(rows) + """

The predictor is a simulator model. It cannot measure hardware misses,
the cost of one call, or the cycles saved by a different branch order.
Simulator timings never enter the native results.
"""


if __name__ == "__main__":
    tool.replay = symbol
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    collect_cli = sub.add_parser("collect")
    collect_cli.add_argument("--work", type=Path, required=True)
    collect_cli.add_argument("--out", type=Path, required=True)
    collect_cli.add_argument("--jobs", type=int, default=2)
    verify = sub.add_parser("verify")
    verify.add_argument("--dir", type=Path, default=HERE)
    verify.add_argument("--timing", type=Path, default=HERE / "measurements.zip")
    args = cli.parse_args()
    if args.command == "collect":
        build = json.loads((args.work / "build.json").read_bytes())
        collect(args.work.resolve(), args.out, build, args.jobs)
        (args.out / "PROFILES.md").write_text(report(build, args.out / "profiles.zip"))
    else:
        build = json.loads(E.read_zip(args.timing)["plan.json"])["build"]
        check(report(build, args.dir / "profiles.zip") == (args.dir / "PROFILES.md").read_text(),
              "Published profiles differ from raw data")
        print("Verified twelve Clang replay profiles against timed binary hashes.")
