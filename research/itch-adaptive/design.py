"""Balanced native trials. Every cost includes framing, validation and the common observer."""
import json
import os
from statistics import median

from compilers import LANES, REFS, a, prior, check
import behavior

m = prior.measure
CELLS = tuple((cc, p, k) for cc in a.CC for p, k in behavior.cases())
SEEDS = (0x4144505401, 0x4144505402, 0x4144505403)
CONFIG = dict(target_ns=6_000_000, warmups=1, samples=5, floor_ns=3_000_000)
PRIMARY = "run_simd"


def schedule(session):
    rng = m.splitmix64(SEEDS[session - 1])
    squares = {}
    for cell in CELLS:
        labels = sorted(LANES, key=lambda _: next(rng))
        # The seven adjacent differences of the base row cover 1..7 modulo eight.
        rows = [[labels[(i + j) % 8] for j in (0, 1, 7, 2, 6, 3, 5, 4)] for i in range(8)]
        squares[cell] = sorted(rows, key=lambda _: next(rng))
    for b in range(8):
        for cell in sorted(CELLS, key=lambda _: next(rng)):
            for pos, lane in enumerate(squares[cell][b], 1):
                yield *cell, session, b + 1, pos, lane


def collect(work, dest, binaries, session, cpu):
    with dest.open("x", buffering=1) as sink:
        for slot in schedule(session):
            _, proj, case, _, b, pos, lane = slot
            if pos == 1 and slot[:3] == CELLS[0]:
                print(prior.utc(), "session", session, "block", b, flush=True)
            check(os.sched_getaffinity(0) == {cpu}, "Affinity drift")
            row = a.timed(work / "bin" / m.executable(slot), a.input_file(work, case),
                          proj, case, CONFIG["target_ns"], CONFIG["warmups"], CONFIG["samples"])
            sink.write(json.dumps({**m.metadata(slot, binaries, cpu), **row},
                                  separators=(",", ":")) + "\n")


def session_rows(rows, binaries, session, cpu):
    cases = {}
    for slot, row in zip(schedule(session), rows, strict=True):
        cc, proj, case, _, b, _, lane = slot
        m.validate(row, slot[3:], CONFIG, allow_zero_events=True)
        expected = {**m.metadata(slot, binaries, cpu), **REFS[case][proj]["reference"]}
        check(all(row[k] == v for k, v in expected.items()), "Bad identity or observer")
        cell = cases.setdefault("/".join(slot[:3]), {})
        rec = cell.setdefault(lane, dict(times=[], flags=[]))
        warnings = []
        rec["times"].append(m.process_time(row, CONFIG, warnings))
        if warnings:
            rec["flags"].append(b)
    for case in cases.values():
        for rec in case.values():
            ts = rec["times"]
            check(len(ts) == 8, "Incomplete cell")
            rec["ns"] = median(ts)
            rec["mad"] = m.mad(ts, rec["ns"]) / rec["ns"]
    return cases


def compare(runs, key, lane, base):
    cells = [r[key] for r in runs]
    costs = [m.ratio(c[lane]["times"], c[base]["times"]) for c in cells]
    ratios = [c["ratio"] for c in costs]
    wins = sum(c["faster"] for c in costs)
    return dict(median=median(ratios), ratios=ratios, wins=wins, within=max(ratios) <= 1.05,
                lead=max(ratios) <= .95 and wins >= 18)


def summarize(runs):
    return dict(runs=runs, primary={key: {base: compare(runs, key, PRIMARY, base)
                                         for base in LANES if base != PRIMARY} for key in runs[0]})
