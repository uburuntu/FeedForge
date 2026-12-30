"""Post-study diagnostic: use the two larger callbacks at low selection rates."""
import argparse
from itertools import permutations
import json
import os
from pathlib import Path
import subprocess as sp

from compare import ARCHIVE, CONFIG, HERE, PHASES, a, check, metadata, paired, s, validate_row
from build import OBS
from collect import cgroup

CASES = [("clang", obs, case) for case in s.PRIMARY[:2] for obs in OBS]
LANES = ("inline", "replay", "book")
OUTPUT = HERE / "SPARSE.md"
DATA = HERE / "sparse.zip"


def schedule(i):
    rng = s.splitmix64(0xB00CBA11 + i)
    orders = {k: sorted(permutations(LANES), key=lambda _: next(rng)) for k in CASES}
    for b in range(6):
        for k in sorted(CASES, key=lambda _: next(rng)):
            for j, lane in enumerate(orders[k][b], 1):
                yield *k, i, b+1, j, lane


def collect(work, out, cpus, bins):
    def verify_inputs():
        for cc, obs, case in CASES:
            check(a.sha(a.input_file(work, case)) == a.REFS[case]["sha256"], "Input drift")
            for lane in LANES:
                key = f"{cc}-{obs}-{lane}"
                check(a.sha(work / "bin" / key) == bins[key]["sha256"], "Binary drift")

    verify_inputs()
    out.mkdir(parents=True)
    files = {}
    plan = dict(main=a.sha(ARCHIVE), script=a.sha(Path(__file__)), config=CONFIG, sessions=[])
    for i in PHASES:
        probes = s.probe(cpus)
        cpu = s.choose(probes)
        os.sched_setaffinity(0, {cpu})
        start, before = s.ticks(cpu), cgroup()
        print(s.prior.utc(), "sparse session", i, "CPU", cpu, flush=True)
        file = out / f"{i}.jsonl"
        with file.open("x", buffering=1) as f:
            for slot in schedule(i):
                check(os.sched_getaffinity(0) == {cpu}, "CPU changed")
                row = metadata(slot, bins, cpu)
                ref = a.REFS[slot[2]]["matches"]["reference"]
                cmd = [work / "bin" / row["exe"], a.input_file(work, slot[2]), str(ref["frames"]),
                       str(ref["events"]), *[str(CONFIG[k]) for k in ("target_ns", "warmups", "samples")]]
                row.update(json.loads(sp.check_output(cmd)))
                print(json.dumps(row, separators=(",", ":")), file=f)
        plan["sessions"].append(dict(probe=probes, cpu=cpu, ticks=s.delta(cpu, start),
                                     before=before, after=cgroup()))
        files[file.name] = file.read_bytes()
    verify_inputs()
    files["plan.json"] = json.dumps(plan, indent=2).encode()
    s.prior.E.write_zip(out / DATA.name, files)


def report(bins):
    files = s.prior.E.read_zip(DATA)
    plan = json.loads(files.pop("plan.json"))
    check(plan["main"] == a.sha(ARCHIVE) and plan["script"] == a.sha(Path(__file__))
          and plan["config"] == CONFIG and len(plan["sessions"]) == 3
          and set(files) == {f"{i}.jsonl" for i in PHASES}, "Missing or altered sparse data")
    runs = {case: [] for case in CASES}
    diagnostics = []
    for i, session in enumerate(plan["sessions"], 1):
        cpu = session["cpu"]
        check(cpu == s.choose(session["probe"]), "Bad CPU choice")
        for case in CASES:
            runs[case].append({})
        flagged = 0
        for slot, row in zip(schedule(i), s.prior.E.jsonl(files[f"{i}.jsonl"]), strict=True):
            result = validate_row(row, slot, bins, cpu)
            runs[slot[:3]][-1].setdefault(slot[-1], []).append(result)
            flagged += result[-1]
        diagnostics.append(f'- Session {i} on CPU {cpu} had {s.stolen(session["ticks"]):.1%} '
                           f'stolen ticks and {flagged}/108 flagged processes.')
    rows = ["# Larger callbacks on sparse Clang inputs", "",
            "[Main results](RESULTS.md) · [Raw data](sparse.zip)", "",
            "We added this diagnostic after the main study. It cannot upgrade an original miss.",
            "It reuses the same executables, inputs and [timing rules](PROTOCOL.md), removing",
            "Reorder and using all six permutations of the remaining paths in each session.",
            "Each entry lists the session ratios, their median and wins out of 18. Lower is faster.",
            "", "| Observer / input | Inline vs v1.1 | Inline vs itch-book |", "|---|---|---|"]
    for k in CASES:
        cols = [k[1] + " / " + k[2]]
        for lane in LANES[1:]:
            p = paired(runs[k], "inline", lane)
            cols.append(" · ".join(f"{x:.3f}" for x in p["ratios"]) +
                        f' → **{p["median"]:.3f}×** ({p["wins"]})')
        rows.append("| " + " | ".join(cols) + " |")
    return "\n".join([*rows, "", *diagnostics]) + "\n"


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--work", type=Path)
    cli.add_argument("--out", type=Path)
    cli.add_argument("--cpus", type=int, nargs="+")
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    bins = json.loads(s.prior.E.read_zip(ARCHIVE)["plan.json"])["build"]["bins"]
    if args.work:
        if not args.cpus or not args.out:
            cli.error("Pass --work, --out and --cpus together")
        collect(args.work, args.out, args.cpus, bins)
    elif args.write:
        OUTPUT.write_text(report(bins))
    else:
        check(OUTPUT.read_text() == report(bins), "Sparse table changed")
        print("Verified all 324 sparse observations.")
