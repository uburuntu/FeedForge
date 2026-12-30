"""Fixed-work, paired, four-way Linux replay collection. See PROTOCOL.md."""
import argparse
from functools import cache
import json
import os
from pathlib import Path
import subprocess as sp

from build import (ALT, CASES, DENSE, HERE, LANES, OBS, TOOLS, a, check, header, name,
                   s, trade_input)

ARCHIVE = HERE / "measurements.zip"
CONFIG = dict(target_ns=1, warmups=1, samples=15, floor_ns=100_000)
HOT, WIDE = "hot", "wide"
EXTRA = (ALT, HOT, WIDE)
CELLS = [(cc, "matches", case) for cc in TOOLS for case in CASES]
CELLS += [(cc, obs, case) for cc in TOOLS for obs in OBS[1:] for case in (DENSE, ALT)]
CELLS += [("clang", "activity", case) for case in (HOT, WIDE)]
REPEATS = [("clang", obs, DENSE) for obs in OBS]


@cache
def challenge(case):
    if case == ALT:
        return trade_input()
    mask = {HOT: 127, WIDE: 65535}[case]
    data = bytearray(s.dense_bytes())
    i = 0
    rng = s.splitmix64(0x10CA7E)
    while i < len(data):
        data[i+3:i+5] = (next(rng) & mask).to_bytes(2, "big")
        i += 2 + int.from_bytes(data[i:i+2], "big")
    check(i == len(data), "Invalid frame")
    return bytes(data)


@cache
def fingerprint(case):
    return a.digest(challenge(case)) if case in EXTRA else a.REFS[case]["sha256"]


def schedule(session):
    rng = s.splitmix64(0xCB502600 + session)
    for cycle in range(2):
        orders = {}
        for cell in CELLS:
            lanes = sorted(LANES, key=lambda _: next(rng))
            square = [[lanes[(j + i) % 4] for j in (0, 1, 3, 2)] for i in range(4)]
            orders[cell] = sorted(square, key=lambda _: next(rng))
        for i in range(4):
            block = 4 * cycle + i + 1
            for cell in sorted(CELLS, key=lambda _: next(rng)):
                for pos, lane in enumerate(orders[cell][i], 1):
                    yield *cell, session, block, pos, lane
            for cell in sorted(REPEATS, key=lambda _: next(rng)):
                for pos in (1, 2):
                    yield *cell, session, block, pos, f"repeat{pos}"


def metadata(slot, bins, cpu):
    cc, obs, case, session, block, position, lane = slot
    key = name((cc, obs, "replay" if lane.startswith("repeat") else lane))
    return dict(cc=cc, observer=obs, case=case, session=session, block=block, position=position,
                cpu=cpu, lane=lane, exe=key, binary=bins[key]["sha256"], sha256=fingerprint(case))


def sources():
    return {file: a.sha(HERE / file) for file in ("build.py", "collect.py", "PROTOCOL.md")}


def check_inputs(work, record):
    check(record["sources"] == s.snapshot(), "Source changed")
    for key, item in record["bins"].items():
        check(a.sha(work / "bin" / key) == item["sha256"], "Executable drift: " + key)
    for lane, expected in record["headers"].items():
        check(a.sha(header(work, lane)) == expected, "Header drift")
    for case in (*CASES, *EXTRA):
        check(a.sha(a.input_file(work, case)) == fingerprint(case), "Input changed: " + case)


def cgroup():
    path = Path("/sys/fs/cgroup/cpu.stat")
    if not path.is_file():
        return {}
    return {key: int(n) for key, n in map(str.split, path.read_text().splitlines())
            if key in ("nr_periods", "nr_throttled", "throttled_usec")}


def collect(work, out, cpus):
    check(cpus and len(set(cpus)) == len(cpus) and set(cpus) <= os.sched_getaffinity(0),
          "Select distinct permitted CPUs")
    out.mkdir(parents=True)
    record = json.loads((work / "build.json").read_bytes())
    for case in (HOT, WIDE):
        a.input_file(work, case).write_bytes(challenge(case))
    check_inputs(work, record)
    git = ["git", "-C", s.ROOT]
    check(not sp.check_output([*git, "status", "--porcelain", "--untracked-files=no"]), "Dirty checkout")
    plan = dict(build=record, config=CONFIG, sessions=[], candidates=cpus, scripts=sources(),
                revision=sp.check_output([*git, "rev-parse", "HEAD"], text=True).strip())
    files = {}
    for session in (1, 2, 3):
        probes = s.probe(cpus)
        cpu = s.choose(probes)
        os.sched_setaffinity(0, {cpu})
        meta = dict(probe=probes, machine=s.prior.machine(cpu), start=s.prior.snapshot(),
                    before=cgroup(), cpu=cpu)
        path = out / f"session-{session}.jsonl"
        start = s.ticks(cpu)
        with path.open("x", buffering=1) as log:
            for slot in schedule(session):
                if slot[5] == 1 and slot[:3] == CELLS[0]:
                    print(s.prior.utc(), "session", session, "CPU", cpu, "block", slot[4], flush=True)
                check(os.sched_getaffinity(0) == {cpu}, "Affinity changed")
                row = metadata(slot, record["bins"], cpu)
                case = row["case"]
                ref = a.REFS[DENSE if case in EXTRA else case]["matches"]["reference"]
                cmd = [work / "bin" / row["exe"], a.input_file(work, case), str(ref["frames"]),
                       str(ref["events"]), *[str(CONFIG[k]) for k in ("target_ns", "warmups", "samples")]]
                row.update(json.loads(sp.check_output(cmd)))
                print(json.dumps(row, separators=(",", ":")), file=log)
        meta.update(ticks=s.delta(cpu, start), end=s.prior.snapshot(), after=cgroup())
        plan["sessions"].append(meta)
        files[path.name] = path.read_bytes()
    check_inputs(work, record)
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
