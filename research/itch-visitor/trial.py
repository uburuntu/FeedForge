"""Collect the predeclared four-lane study on pinned Linux CPUs."""
import argparse
import json
import os
from pathlib import Path
import subprocess as sp

from build_visitor import ARCHIVE, CONSUMERS, HERE, LANES, a, c, check, s

CELLS = c.CELLS + [(cc, obs, case) for cc, obs in CONSUMERS if obs != "matches"
                   for case in s.PRIMARY[:2]]
PHASES = (1, 2, 3)


def sources():
    return {p.name: a.sha(p) for p in (HERE / "build_visitor.py", HERE / "trial.py",
                                      HERE / "PROTOCOL.md", c.HERE / "build.py",
                                      c.HERE / "collect.py", c.HERE / "compare.py")}


def schedule(session):
    rng = s.splitmix64(0x120ACC00 + session)
    for cycle in range(2):
        orders = {}
        for cell in CELLS:
            lanes = sorted(LANES, key=lambda _: next(rng))
            square = [[lanes[(j+i) % 4] for j in (0, 1, 3, 2)] for i in range(4)]
            orders[cell] = sorted(square, key=lambda _: next(rng))
        for i in range(4):
            for cell in sorted(CELLS, key=lambda _: next(rng)):
                for pos, lane in enumerate(orders[cell][i], 1):
                    yield *cell, session, 4*cycle+i+1, pos, lane


def collect(work, out, cpus):
    check(cpus and len(set(cpus)) == len(cpus) and set(cpus) <= os.sched_getaffinity(0),
          "Select distinct permitted CPUs")
    out.mkdir(parents=True)
    record = json.loads((work / "build.json").read_bytes())
    c.check_inputs(work, record)
    git = ["git", "-C", s.ROOT]
    check(not sp.check_output([*git, "status", "--porcelain", "--untracked-files=no"]), "Dirty checkout")
    plan = dict(build=record, config=c.CONFIG, sessions=[], candidates=cpus, scripts=sources(),
                revision=sp.check_output([*git, "rev-parse", "HEAD"], text=True).strip())
    files = {}
    for session in PHASES:
        probes = s.probe(cpus)
        cpu = s.choose(probes)
        os.sched_setaffinity(0, {cpu})
        meta = dict(probe=probes, machine=s.prior.machine(cpu), start=s.prior.snapshot(),
                    before=c.cgroup(), cpu=cpu)
        path = out / f"session-{session}.jsonl"
        start = s.ticks(cpu)
        with path.open("x", buffering=1) as log:
            for slot in schedule(session):
                if slot[5] == 1 and slot[:3] == CELLS[0]:
                    print(s.prior.utc(), "session", session, "CPU", cpu, "block", slot[4], flush=True)
                check(os.sched_getaffinity(0) == {cpu}, "Affinity changed")
                row = c.metadata(slot, record["bins"], cpu)
                case = row["case"]
                ref = a.REFS[c.DENSE if case in c.EXTRA else case]["matches"]["reference"]
                cmd = [work / "bin" / row["exe"], a.input_file(work, case), str(ref["frames"]),
                       str(ref["events"]), *[str(c.CONFIG[k]) for k in ("target_ns", "warmups", "samples")]]
                row.update(json.loads(sp.check_output(cmd)))
                print(json.dumps(row, separators=(",", ":")), file=log)
        meta.update(ticks=s.delta(cpu, start), end=s.prior.snapshot(), after=c.cgroup())
        plan["sessions"].append(meta)
        files[path.name] = path.read_bytes()
    c.check_inputs(work, record)
    check(plan["scripts"] == sources(), "Collection script changed")
    files["plan.json"] = json.dumps(plan, indent=2).encode()
    s.prior.E.write_zip(out / ARCHIVE.name, files)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--work", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--cpus", type=int, nargs="+", required=True)
    args = cli.parse_args()
    collect(args.work.resolve(), args.out.resolve(), args.cpus)
