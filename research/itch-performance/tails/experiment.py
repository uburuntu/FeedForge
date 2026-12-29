"""Linux per-record decoding with an explicit observer-cost control."""
from collections import Counter, defaultdict
from functools import lru_cache
import hashlib
import json
from math import gcd
from pathlib import Path
from statistics import median
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "research/itch-comparison/dispatch"))
from inputs import FRAMES, fixtures, mixed, sweep_mix
from corpus import MASK, check, splitmix64

BLOCKS, PASSES = 8, 4
SELECTED = 3434
ORDERS = ("shuffled", "grouped")
COMPILERS = ("gcc", "clang")
LANES = ("switch", "table")
FLAGS = ["-std=c++23", "-O3", "-DNDEBUG", "-fno-lto"]
INPUTS = {"shuffled": "00ee4c9fde0ceaab9a200e5901ff64c5944019f7eb7cce352c3465e30d1c1760",
          "grouped": "88d41b1728ddc6d314d9f54a8cfb416249e687bc37cd41bda69951caa0f124d8"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def rotate(word, n):
    return ((word << n) | (word >> (64 - n))) & MASK


@lru_cache
def corpus(order):
    data = bytearray()
    expected = events = 0
    for p in mixed(fixtures(ROOT), sweep_mix(262), FRAMES, order == "grouped"):
        data.extend(len(p).to_bytes(2, "big") + p)
        if p[0] in b"ECP":
            events += 1
            q, m = (20, 36) if p[0] == ord("P") else (19, 23)
            word = (int.from_bytes(p[m:m+8], "big") ^ rotate(int.from_bytes(p[5:11], "big"), 13)
                    ^ int.from_bytes(p[q:q+4], "big") << 17 ^ int.from_bytes(p[1:3], "big") << 42
                    ^ p[0])
        else:
            word = 1
        expected = (rotate(expected, 9) + word) & MASK
    check(events == SELECTED and sha(data) == INPUTS[order], "sparse corpus drift")
    return data, expected


def schedule():
    rng = splitmix64(0x48535441)
    groups = [(cc, order) for cc in COMPILERS for order in ORDERS]
    for block in range(BLOCKS):
        # Every pair has both orders in each two-block span.
        for cc, order in sorted(groups, key=lambda _: next(rng)):
            reverse = (block + groups.index((cc, order))) % 2
            for lane in LANES[::(-1 if reverse else 1)]:
                yield cc, order, lane, block + 1


def build(work, compilers):
    check(sys.platform.startswith("linux"), "need x86-64 Linux")
    manifest = dict(flags=FLAGS, inputs=INPUTS, binaries={}, headers={})
    for order in ORDERS:
        (work / order).write_bytes(corpus(order)[0])
    for cc in COMPILERS:
        for lane in LANES:
            folder = work.parent / "headers" / lane
            name = f"{cc}-{lane}"
            binary = work / name
            subprocess.run([compilers[cc], *FLAGS, "-I", folder, "-I", ROOT / "include",
                            HERE / "probe.cpp", "-o", binary], check=True)
            manifest["binaries"][name] = sha(binary.read_bytes())
            manifest["headers"][lane] = sha((folder / "itch50_matches.hpp").read_bytes())
    (work / "build.json").write_text(json.dumps(manifest, indent=2) + "\n")


def collect(work, out):
    manifest = (work / "build.json").read_bytes()
    plan = json.loads(manifest)
    (out / "build.json").write_bytes(manifest)
    for order in ORDERS:
        check(sha((work / order).read_bytes()) == INPUTS[order], "input drift")
    with (out / "histograms.jsonl").open("x") as f:
        for cc, order, lane, block in schedule():
            name = f"{cc}-{lane}"
            binary = work / name
            check(sha(binary.read_bytes()) == plan["binaries"][name], "binary drift")
            row = json.loads(subprocess.check_output([binary, work / order, str(block % 3)]))
            row.update(compiler=cc, order=order, lane=lane, block=block,
                       executable=plan["binaries"][name], input=INPUTS[order])
            print(json.dumps(row, separators=(",", ":")), file=f, flush=True)
            validate(row, plan)


def uint(x):
    return type(x) is int and 0 <= x <= MASK


def bins(hist, n):
    result = Counter()
    prev = -1
    for tick, freq in hist:
        check(uint(tick) and tick > prev and uint(freq) and freq > 0, "invalid histogram")
        result[tick] = freq
        prev = tick
    check(result.total() == n, "sample count")
    return result


def quantile(hist, permille):
    # Nearest rank. The observed value is always a real tick bin.
    target = (hist.total() * permille + 999) // 1000
    for tick, freq in sorted(hist.items()):
        target -= freq
        if target <= 0:
            return tick
    raise ValueError("missing observations")


def validate(row, plan):
    name = row["compiler"] + "-" + row["lane"]
    check(row["executable"] == plan["binaries"][name] and row["input"] == INPUTS[row["order"]],
          "process identity")
    check(row["observer"] == corpus(row["order"])[1], "observer mismatch")
    check(all(uint(row[k]) for k in ("involuntary", "faults", "aux")), "invalid diagnostic")
    check(len(row["pass_ns"]) == 3 and all(len(g) == PASSES and all(uint(t) and t for t in g)
                                          for g in row["pass_ns"]), "missing pass duration")
    check(len(row["before"]) == len(row["after"]) == 3, "clock samples")
    samples = row["before"] + row["after"]
    rates = []
    for ticks, ns in samples:
        check(uint(ticks) and ticks and uint(ns) and ns >= 5_000_000, "invalid calibration")
        rates.append(ticks / ns)
    rate = median(rates)
    hist = dict(empty=bins(row["empty"], FRAMES * PASSES),
                skipped=bins(row["skipped"], (FRAMES - SELECTED) * PASSES),
                selected=bins(row["selected"], SELECTED * PASSES))
    hist["all"] = hist["skipped"] + hist["selected"]
    return hist, rate, (max(rates) - min(rates)) / rate


def reduce_group(rows):
    hist, rates, spreads = zip(*(entry[1] for entry in rows))
    base = sum((h["empty"] for h in hist), start=Counter())
    grid = gcd(*(t for h in hist for name in ("empty", "all") for t in h[name]))
    result = dict(ticks_per_ns=median(rates), ns_per_tick=1 / median(rates),
                  tick_gcd=grid, grid_ns=grid / median(rates),
                  empty_top=[[t, n / base.total()] for t, n in base.most_common(5)],
                  max_calibration_spread=max(spreads),
                  involuntary=sum(r["involuntary"] for r, _ in rows),
                  faults=sum(r["faults"] for r, _ in rows))
    for name, idx in (("instrumented", 0), ("unbracketed", 2)):
        result[name + "_ns_per_frame"] = median(median(r["pass_ns"][idx]) / FRAMES for r, _ in rows)
    for name in hist[0]:
        population = [h[name] for h in hist]
        values = dict(n=sum(h.total() for h in population),
                      max=max(max(h) / rate for h, rate in zip(population, rates)))
        for key, permille in (("p50", 500), ("p95", 950), ("p99", 990), ("p999", 999)):
            estimates = [quantile(h, permille) / rate for h, rate in zip(population, rates)]
            values[key] = median(estimates)
            values[key + "_blocks"] = estimates
            values[key + "_ticks"] = [quantile(h, permille) for h in population]
        result[name] = values
    return result


def verify(out):
    plan = json.loads((out / "build.json").read_bytes())
    check(plan["flags"] == FLAGS and plan["inputs"] == INPUTS, "plan drift")
    check(set(plan["binaries"]) == {f"{cc}-{lane}" for cc in COMPILERS for lane in LANES}
          and set(plan["headers"]) == set(LANES)
          and all(len(bytes.fromhex(x)) == 32 for k in ("binaries", "headers")
                  for x in plan[k].values()), "invalid binaries")
    groups = defaultdict(list)
    aux = set()
    with (out / "histograms.jsonl").open() as f:
        for slot, row in zip(schedule(), map(json.loads, f), strict=True):
            check(tuple(row[k] for k in ("compiler", "order", "lane", "block")) == slot,
                  "incorrect schedule")
            aux.add(row["aux"])
            groups["/".join(slot[:3])].append((row, validate(row, plan)))
    check(len(aux) == 1, "cross-process TSC_AUX drift")
    return {k: reduce_group(v) for k, v in sorted(groups.items())}
