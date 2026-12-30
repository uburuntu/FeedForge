"""Count instructions and model branch prediction in the actual timed executables."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from study import ARCHIVE, DENSE_CASE, HERE, LANES, a, check, consumer, name, prior, validate_build
from adapters_v11 import DEC

E = prior.E
tool = prior.mechanism
CASES = (("matches", DENSE_CASE, "Fully selected"),
         ("matches", DEC, "Sparse December shuffle"),
         ("varied", DENSE_CASE, "Fully selected, event-specific arithmetic"))
TARGETS = [(cc, obs, lane) for cc, obs, lane in product(a.CC, ("matches", "varied"), LANES)
           if obs == "matches" or cc == "clang"]
LABEL = dict(default="Default", replay="Replay", research="Fused", book="itch-book")


def symbol(lane):
    # Clang outlines a lambda in varied Replay. Only the outer function has
    # this return type in its demangled name. Count the lambda as a callee.
    if lane == "book":
        return "itch::parse"
    return "feedforge::replay_summary study::itch50_matches::replay_binary_file"


def metadata(timing, version):
    plan = json.loads(E.read_zip(timing)["plan.json"])
    validate_build(plan["build"])
    return dict(version=version, flags=tool.FLAGS, timing=a.sha(timing),
                symbols={lane: symbol(lane) for lane in LANES},
                binaries={name(t): plan["build"]["bins"][name(t)]["sha256"] for t in TARGETS},
                inputs={key: a.REFS[key]["sha256"] for _, key, _ in CASES})


def collect(timing, work, dest, jobs):
    meta = metadata(timing, tool._tool("valgrind", "--version").strip())
    dest.mkdir(parents=True)
    (dest / "tool.json").write_text(json.dumps(meta, indent=2) + "\n")
    varied = consumer.varied(DENSE_CASE)

    def profile(target):
        _, obs, lane = target
        key = name(target)
        exe = work / "bin" / key
        check(a.sha(exe) == meta["binaries"][key], f"Wrong executable {key}")
        check(tool.disassemble(exe, lane, dest / f"{key}.asm"), f"No unique symbol in {key}")
        for observer, case, _ in CASES:
            if observer != obs:
                continue
            ref = varied if obs == "varied" else a.REFS[case]["matches"]["reference"]
            path = a.input_file(work, case)
            check(a.sha(path) == meta["inputs"][case], f"Wrong input {case}")
            tool.simulate(exe, path, ref, lane, dest / f"{key}-{case}.out")
            check(a.sha(path) == meta["inputs"][case], f"Input drift {case}")
        check(a.sha(exe) == meta["binaries"][key], f"Executable drift {key}")
        print("Profiled", key, flush=True)

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        list(pool.map(profile, TARGETS))
    E.write_zip(dest / "profiles.zip", {p.name: p.read_bytes() for p in sorted(dest.iterdir())})


def report(timing, archive):
    files = E.read_zip(archive)
    meta = json.loads(files.pop("tool.json"))
    check(meta == metadata(timing, meta["version"]), "Profiles and timings disagree")
    lines = ["# Instruction and branch profiles", "",
             "[Trials](RESULTS.md) · [Machine code](LOWERING.md) · [Raw profiles and disassembly](profiles.zip) · [Collector](diagnose.py)", "",
             f'Callgrind ({meta["version"]}) profiled the linked executables from the timing archive. '
             "For each input the replay symbol ran three times, including the observer check, "
             "calibration and sample. The [parser](../itch-sparse/mechanism.py) reconciles the "
             "entry address and inclusive counts across all three calls with the profile totals. "
             "The counts include callbacks and callees. Bytes cover only the outer replay symbol.", "",
             "Instructions and branches are per input frame. Misses are **simulated per 1,000 frames**. "
             "A processor may predict differently. Simulator timings do not enter the native results.", ""]
    symbols = {}
    with TemporaryDirectory() as tmp:
        for target in TARGETS:
            key = name(target)
            path = Path(tmp) / "replay.asm"
            path.write_bytes(files.pop(f"{key}.asm"))
            symbols[key] = tool.inspect(path, target[-1])
    for observer, case, title in CASES:
        ref = a.REFS[case]["matches"]["reference"]
        lines.extend([f"## {title}", "",
                      f'`{case}` · {ref["frames"]:,} frames · {ref["events"]:,} events', "",
                      "| Compiler | Path | Bytes | Instructions | Conditional | Indirect | Conditional misses | Indirect misses |",
                      "|---|---|---:|---:|---:|---:|---:|---:|"])
        for cc, obs, lane in TARGETS:
            if obs != observer:
                continue
            key = name((cc, obs, lane))
            info = symbols[key]
            text = files.pop(f"{key}-{case}.out").decode()
            check("ob=" + key in text.splitlines(), f"Unmatched profile {key}")
            counts, _ = tool.profile(text, lane, info["address"], info["bytes"])
            ir, bc, bcm, bi, bim = (counts[k] / (3 * ref["frames"]) for k in tool.METRICS)
            lines.append(f'| {cc} | {LABEL[lane]} | {info["bytes"]:,} | {ir:.2f} | {bc:.2f} | '
                         f'{bi:.3f} | {1000*bcm:.2f} | {1000*bim:.2f} |')
        lines.append("")
    check(not files, "Unexpected profile archive members")
    return "\n".join(lines)


if __name__ == "__main__":
    # Reuse the historical collector and reducer with a more precise symbol filter.
    tool.replay = symbol
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--timing", type=Path, default=ARCHIVE)
    commands = cli.add_subparsers(dest="cmd", required=True)
    measure = commands.add_parser("collect")
    measure.add_argument("--work", type=Path, required=True)
    measure.add_argument("--out", type=Path, required=True)
    measure.add_argument("--jobs", type=int, default=2)
    verify = commands.add_parser("verify")
    verify.add_argument("--dir", type=Path, default=HERE)
    args = cli.parse_args()
    if args.cmd == "collect":
        collect(args.timing, args.work.resolve(), args.out, args.jobs)
        (args.out / "PROFILES.md").write_text(report(args.timing, args.out / "profiles.zip"))
    else:
        check(report(args.timing, args.dir / "profiles.zip") == (args.dir / "PROFILES.md").read_text(),
              "Published table differs from raw profiles")
        print("Verified linked replay profiles against native timing identities.")
