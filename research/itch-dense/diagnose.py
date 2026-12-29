"""Post-hoc instruction and branch profiles for exactly the timed matches binaries."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from itertools import product
import json
from pathlib import Path
import re
import tempfile

from dense import E, HERE, REFS, ARCHIVE, prior, a, check, LANES

tool = prior.mechanism
CASES = {
    "rate-10000": "100% selected, original shuffle",
    "cluster": "100% selected, clustered in blocks of 128",
    "2019-12-30-shuffled": "Sparse matches, shuffled December frequencies",
    "rate-5000": "50% selected, shuffled",
}


def targets(timing):
    bins = json.loads(E.read_zip(timing)["plan.json"])["build"]["binaries"]
    names = [f"{cc}-matches-{lane}-timed" for cc, lane in product(a.CC, LANES)]
    return {name: bins[name]["sha256"] for name in names}


def metadata(binaries, version):
    return dict(version=version, flags=tool.FLAGS, binaries=binaries,
                inputs={case: REFS[case]["sha256"] for case in CASES})


def measure(work, root, jobs, timing):
    binaries = targets(timing)
    meta = metadata(binaries, tool._tool("valgrind", "--version").strip())
    root.mkdir(parents=True)
    (root / "tool.json").write_text(json.dumps(meta, indent=2)+"\n")
    for case in CASES:
        check(a.sha(a.input_file(work, case)) == meta["inputs"][case], "Unexpected input")

    def collect(pair):
        cc, lane = pair
        key = f"{cc}-matches-{lane}-timed"
        exe = work / "bin" / key
        check(a.sha(exe) == binaries[key], f"Unmatched timed binary {key}")
        check(tool.disassemble(exe, lane, root / (key+".asm")), f"No isolated replay for {key}")
        for case in CASES:
            path = a.input_file(work, case)
            ref = REFS[case]["matches"]["reference"]
            tool.simulate(exe, path, ref, lane, root / f"{key}-{case}.out")
        check(a.sha(exe) == binaries[key], "Executable drift")
        print("Profiled", key, flush=True)

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        list(pool.map(collect, product(a.CC, LANES)))
    for case in CASES:
        check(a.sha(a.input_file(work, case)) == meta["inputs"][case], "Input drift")
    E.write_zip(root / "profiles.zip", {p.name: p.read_bytes() for p in sorted(root.iterdir())})


def stack_sites(asm):
    """Linked instruction addresses referencing the stack via an explicit %rsp operand."""
    sites = set()
    for line in asm.splitlines():
        m = re.fullmatch(r"\s*([0-9a-f]+):\t[0-9a-f ]+\t(.+)", line)
        if m:
            insn = m[2].strip()
            if "(%rsp" in insn and not insn.startswith(("lea", "nop")):
                sites.add(int(m[1], 16))
    return sites


def stack_counts(profile, lane, sites):
    # Function-local costs only. The line after "calls=" carries a callee total.
    local = call = False
    count = 0
    for line in profile.splitlines():
        if line.startswith("fn="):
            local = tool.replay(lane)+"<" in line[3:]
        elif line.startswith("calls="):
            call = True
        elif line.startswith("0x"):
            pc, _, *events = line.split()
            if local and not call and events and int(pc, 16) in sites:
                count += int(events[0])
            call = False
    return count


def reduce(data, timing):
    meta = json.loads(data["tool.json"])
    check(meta == metadata(targets(timing), meta["version"]), "Timing and profile identities differ")
    names = {"tool.json"}
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for cc, lane in product(a.CC, LANES):
            key = f"{cc}-matches-{lane}-timed"
            names.add(key+".asm")
            path = Path(tmp) / "replay.asm"
            path.write_bytes(data[key+".asm"])
            info = tool.inspect(path, lane)
            sites = stack_sites(path.read_text())
            for case in CASES:
                name = f"{key}-{case}.out"
                names.add(name)
                text = data[name].decode()
                check("ob="+key in text.splitlines(), "Unexpected Callgrind binary")
                counts, _ = tool.profile(text, lane, info["address"], info["bytes"])
                stack = stack_counts(text, lane, sites)
                check(0 <= stack <= counts["Ir"], "Invalid stack count")
                n = 3 * REFS[case]["matches"]["reference"]["frames"]
                rows.append(dict(compiler=cc, lane=lane, case=case, size=info["bytes"],
                                 stack=stack/n, **{k: v/n for k, v in counts.items()}))
    check(names == set(data), "Profile archive members differ")
    return meta, rows


def tables(meta, rows):
    lines = ["# Instruction paths for dense and sparse matches", "",
             "[Findings](README.md) · [Raw profiles and assembly](profiles.zip) · [Collector](diagnose.py)", "",
             "These follow-up profiles use the same linked executables as the native trials. "
             "Callgrind ("+meta["version"]+") counted instructions and modeled branches in three complete "
             "replays per case, including callees. The [profile checks](../itch-sparse/MECHANISM.md) reconcile "
             "entry addresses, call counts and inclusive event totals. No simulator timing enters the benchmark.", "",
             "Instructions, stack references and branches are per input frame. Misses are **modeled misses per "
             "1,000 frames**. Stack counts use the execution frequency of instructions in the replay symbol "
             "with explicit `%rsp`-based operands, excluding LEA and NOP. They omit implicit stack effects, "
             "other base registers and callees. They cannot establish a spill cost.", "",
             "Bytes cover only the identifiable replay symbol, including its error paths. "
             "The clustered stream uses the same records as [repeat](POPULATIONS.md) and a different seed "
             "from the original shuffle. Compare implementations within each input.", ""]
    for case, title in CASES.items():
        ref = REFS[case]["matches"]["reference"]
        lines.extend(["## "+title, "",
                      f'`{case}` · {ref["frames"]:,} frames · {ref["events"]:,} events · {ref["bytes"]:,} input bytes', "",
                      "| Compiler | Path | Code bytes | Instructions | Stack | Conditional | Indirect | Conditional misses | Indirect misses |",
                      "|---|---|---:|---:|---:|---:|---:|---:|---:|"])
        for row in rows:
            if row["case"] == case:
                lines.append(f'| {row["compiler"]} | {row["lane"]} | {row["size"]:,} | {row["Ir"]:.2f} | '
                             f'{row["stack"]:.2f} | {row["Bc"]:.2f} | {row["Bi"]:.3f} | '
                             f'{1000*row["Bcm"]:.2f} | {1000*row["Bim"]:.2f} |')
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
    verify = sub.add_parser("verify")
    verify.add_argument("--dir", type=Path, default=HERE)
    args = p.parse_args()
    if args.cmd == "collect":
        measure(args.work.resolve(), args.out, args.jobs, args.timing)
        archive = args.out / "profiles.zip"
        (args.out / "PROFILES.md").write_text(tables(*reduce(E.read_zip(archive), args.timing)))
    else:
        meta, rows = reduce(E.read_zip(args.dir / "profiles.zip"), args.timing)
        check(tables(meta, rows) == (args.dir / "PROFILES.md").read_text(), "Profile tables changed")
        print(f"Verified {len(rows)} function profiles against timed binary identities")
