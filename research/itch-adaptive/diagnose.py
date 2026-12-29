"""Post-collection Callgrind diagnostic for matches. Simulator times are never compared."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from itertools import product
import json
from pathlib import Path
import tempfile

from adaptive import E, HERE, REFS, ARCHIVE, prior, a, check
from observe import code_bytes

tool = prior.mechanism
LANES = ("switch", "book", "table", "cursor", "simd", "run", "run_simd")
CASES = {"rate-262": "2.62% selected", "rate-5000": "50% shuffled",
         "churn": "50% in alternating 64-frame phases", "rate-10000": "100% selected"}


def measure(work, root, jobs):
    root.mkdir(parents=True)
    (root / "tool.json").write_text(json.dumps(dict(version=tool._tool("valgrind", "--version").strip(),
                                                     flags=tool.FLAGS)))
    def collect(pair):
        cc, lane = pair
        key = f"{cc}-matches-{lane}-timed"
        exe = work / "bin" / key
        check(tool.disassemble(exe, lane, root / (key+".asm")), f"No isolated symbol for {key}")
        sha = a.sha(exe)
        (root / (key+".sha256")).write_text(sha)
        for case in CASES:
            data = a.input_file(work, case)
            check(a.sha(data) == REFS[case]["sha256"], "Input drift")
            ref = REFS[case]["matches"]["reference"]
            tool.simulate(exe, data, ref, lane, root / f"{key}-{case}.out")
        check(sha == a.sha(exe), "Executable drift")
        print("Profiled", key, flush=True)

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        list(pool.map(collect, product(a.CC, LANES)))
    E.write_zip(root / "profiles.zip", {p.name: p.read_bytes() for p in sorted(root.iterdir())})


def reduce(data, timing):
    meta = json.loads(data["tool.json"])
    check(meta["flags"] == tool.FLAGS, "Unexpected simulator flags")
    build = json.loads(E.read_zip(timing)["plan.json"])["build"]
    names = {"tool.json"}
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        for cc, lane in product(a.CC, LANES):
            key = f"{cc}-matches-{lane}-timed"
            names.update([key+".sha256", key+".asm"])
            check(data[key+".sha256"].decode() == build["binaries"][key]["sha256"],
                  "Profiled binary differs from timed binary")
            path = Path(tmp) / "replay.asm"
            path.write_bytes(data[key+".asm"])
            info = tool.inspect(path, lane)
            check(info["bytes"] == code_bytes(build["symbols"][key]), "Replay size drift")
            for case in CASES:
                name = f"{key}-{case}.out"
                names.add(name)
                counts, _ = tool.profile(data[name].decode(), lane, info["address"], info["bytes"])
                n = 3 * REFS[case]["matches"]["reference"]["frames"]
                out.append(dict(compiler=cc, lane=lane, case=case, size=info["bytes"],
                                **{k: v/n for k, v in counts.items()}))
    check(names == set(data), "Profile archive members differ")
    return meta, out


def tables(meta, rows):
    lines = ["# Instruction paths on sparse and dense matches", "",
             "[Findings](README.md) · [Profile archive](profiles.zip) · [Collector](diagnose.py)", "",
             "These follow-up profiles use the same timed executables after the native trials. "
             "Callgrind ("+meta["version"]+") counts instructions and models branch prediction. "
             "Counts cover three complete replay calls including callees. Every input has 131,072 "
             "frames totaling 4,718,592 bytes. The two 50% streams have different payload populations. "
             "The window variant has separately compiled block functions and lacks a comparable single "
             "entry point. We excluded it from this diagnostic.", "",
             "Instructions, conditional branches and indirect branches are per frame. Misses are "
             "**simulated misses per 1,000 frames**. No simulator duration is a performance estimate. "
             "The [methods](../itch-sparse/MECHANISM.md) explain the limits of inference on this VM.", ""]
    for case, title in CASES.items():
        lines.extend(["## "+title, "", "| Compiler | Path | Instructions | Conditional | Indirect | Conditional misses | Indirect misses |",
                      "|---|---|---:|---:|---:|---:|---:|"])
        for row in rows:
            if row["case"] == case:
                lines.append(f'| {row["compiler"]} | {row["lane"]} | {row["Ir"]:.2f} | {row["Bc"]:.2f} | '
                             f'{row["Bi"]:.3f} | {1000*row["Bcm"]:.2f} | {1000*row["Bim"]:.2f} |')
        lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--timing", type=Path, default=ARCHIVE)
    sub = p.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("collect")
    run.add_argument("--work", type=Path, required=True)
    run.add_argument("--out", type=Path, required=True)
    run.add_argument("--jobs", type=int, default=3)
    sub.add_parser("verify")
    args = p.parse_args()
    if args.cmd == "collect":
        measure(args.work.resolve(), args.out, args.jobs)
        archive = args.out / "profiles.zip"
        (args.out / "PROFILES.md").write_text(tables(*reduce(E.read_zip(archive), args.timing)))
    else:
        report = tables(*reduce(E.read_zip(HERE / "profiles.zip"), args.timing))
        check(report == (HERE / "PROFILES.md").read_text(), "Profile tables changed")
        print("Verified 56 function profiles against timed binary identities")
