"""Collect every balanced block and reduce matched replay process records."""
from itertools import product
import json
from math import exp, log
import os
from statistics import median

from adapters import CC, PROJ, LANES, REFS, timed, input_file
from cases import DATES, RATES, check
from analyze import validate, process_time, mad
from corpus import splitmix64

MIXES = (*DATES, "flat", *(f"rate-{n}" for n in RATES))
CELLS = tuple((cc, p, case) for cc, p, case in product(CC, PROJ, MIXES) if p in REFS[case])
SEEDS = (0x4954434801, 0x4954434802, 0x4954434803)
CONFIG = dict(target_ns=6_000_000, warmups=1, samples=5, floor_ns=3_000_000)
BASES = ("book", "switch", "table", "gate", "offset")


def schedule(session):
    rng = splitmix64(SEEDS[session-1])
    plans = {}
    for cell in CELLS:
        labels = sorted(LANES, key=lambda _: next(rng))
        # A Williams square balances positions and all ordered adjacent pairs.
        square = [[labels[(pos+i) % 6] for pos in (0, 1, 5, 2, 4, 3)] for i in range(6)]
        plans[cell] = sorted(square, key=lambda _: next(rng))
    for block in range(6):
        for cell in sorted(CELLS, key=lambda _: next(rng)):
            for pos, lane in enumerate(plans[cell][block], 1):
                yield *cell, session, block+1, pos, lane


def executable(slot):
    return f"{slot[0]}-{slot[1]}-{slot[-1]}-timed"


def metadata(slot, binaries, cpu):
    cc, proj, case, run, block, pos, lane = slot
    return dict(compiler=cc, projection=proj, case=case, session=run, block=block,
                position=pos, lane=lane, cpu=cpu, binary=binaries[executable(slot)]["sha256"],
                sha256=REFS[case]["sha256"])


def collect(work, dest, binaries, session, cpu):
    with dest.open("x", buffering=1) as sink:
        for slot in schedule(session):
            _, proj, case, _, b, pos, lane = slot
            if pos == 1 and slot[:3] == CELLS[0]:
                print("Session", session, "CPU", cpu, "block", b, flush=True)
            check(os.sched_getaffinity(0) == {cpu}, "Affinity drift")
            row = timed(work / "bin" / executable(slot), input_file(work, case), proj, case,
                        CONFIG["target_ns"], CONFIG["warmups"], CONFIG["samples"])
            sink.write(json.dumps({**metadata(slot, binaries, cpu), **row}, separators=(",", ":"))+"\n")


def ratio(xs, ys):
    logs = [log(x/y) for x, y in zip(xs, ys, strict=True)]
    return dict(ratio=exp(median(logs)), faster=sum(x < 0 for x in logs))


def session_rows(rows, binaries, session, cpu):
    cases = {}
    for slot, row in zip(schedule(session), rows, strict=True):
        cc, proj, case, _, b, _, lane = slot
        validate(row, slot[3:], CONFIG, allow_zero_events=True)
        expected = {**metadata(slot, binaries, cpu), **REFS[case][proj]["reference"]}
        check(all(row[k] == v for k, v in expected.items()), "Bad process identity, counts or observer")
        obs = cases.setdefault("/".join(slot[:3]), {}).setdefault(lane, dict(times=[], flags=[]))
        warnings = []
        obs["times"].append(process_time(row, CONFIG, warnings))
        if warnings:
            obs["flags"].append(b)
    for case in cases.values():
        for obs in case.values():
            times = obs["times"]
            check(len(times) == 6, "Incomplete cell")
            ns = median(times)
            obs.update(ns=ns, mad=mad(times, ns)/ns,
                       vs={k: ratio(times, case[k]["times"]) for k in BASES})
    return cases


def summarize(runs):
    # Keep the sessions separate. Each gets equal weight regardless of absolute speed.
    combined = {}
    for cell in runs[0]:
        comparison = {}
        for base in BASES:
            pairs = [run[cell]["cursor"]["vs"][base] for run in runs]
            values = [p["ratio"] for p in pairs]
            faster = sum(p["faster"] for p in pairs)
            comparison[base] = dict(median=median(values), ratios=values, faster=faster,
                                    consistent=max(values) <= .95 and faster >= 14)
        combined[cell] = comparison
    return dict(runs=runs, cursor_vs=combined)
