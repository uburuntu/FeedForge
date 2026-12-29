#!/usr/bin/env python3
"""Generate matched E/C/P selectivity sweeps and historical-frequency controls.

Sweep rates are artificial, expressed in basis points. Both conditional tag
mixtures have mean payload size 34 B, exactly, including after integer rounding.
Every sweep therefore occupies 36 B/frame on average including the prefix.
Individual widths, alignment and per-tag work can still differ across rates.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

STUDY = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STUDY))
from corpus import MATCHES, MIXES, ORDERS, check, fixtures, materialize, mixed
from reference import match_trace, reference

RATES_BP = (0, 100, 262, 1000, 2500, 5000, 7500, 9841, 10000)
FRAMES = 1 << 17
CONTROL_FRAMES = 1 << 20
SEED = 0x454350  # ASCII ECP. Same permutation and per-position values at each rate.


def sweep_mix(bp):
    """Choose the nearest whole event count and preserve both groups' byte budgets."""
    check(bp in RATES_BP, "unknown sweep rate")
    selected = (FRAMES * bp + 5000) // 10000
    skipped = FRAMES - selected
    # E:C:P = 4:1:1. Each residual event changes counts by (+2,-2,+1),
    # adding exactly 2*31 - 2*36 + 44 = 34 bytes. The residual can be negative.
    m = (selected + 3) // 6
    r = selected - 6 * m
    # A:D:F:I:U:X = 6:2:2:1:1:1. Replace A with two U per residual event.
    n = (skipped + 6) // 13
    s = skipped - 13 * n
    counts = dict(E=4*m + 2*r, C=m - 2*r, P=m + r,
                  A=6*n - s, D=2*n, F=2*n, I=n, U=n + 2*s, X=n)
    check(min(counts.values()) >= 0 and sum(counts.values()) == FRAMES
          and sum(counts[t] for t in MATCHES) == selected, "invalid sweep counts")
    return dict(messages=FRAMES, types={t: c for t, c in counts.items() if c}, seed=SEED)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def projected(data, hist, name, trace):
    ref = reference(data, name)
    tags = MATCHES if name == "matches" else ORDERS
    check(ref["frames"] == sum(hist.values()) and ref["bytes"] == len(data)
          and ref["events"] == sum(hist.get(t, 0) for t in tags), f"{name} counts differ")
    if name == "matches":
        check(len(trace) == 21 * ref["events"], "unexpected match trace width")
    return dict(reference=ref, trace_sha256=digest(trace))


def generate(out, ff):
    templates = fixtures(ff)
    frozen = json.loads((STUDY / "evidence/preflight-linux.json").read_text())
    controls = {r["case"]: r for r in frozen["cases"]}
    out.mkdir(parents=True, exist_ok=False)
    manifest = {}

    def write(case, inputs, rate, order):
        data, orders, hist = inputs
        item = dict(sha256=digest(data), types=hist, rate=rate, order=order,
                    matches=projected(data, hist, "matches", match_trace(data)))
        if rate is None:
            item["orders"] = projected(data, hist, "orders", orders)
            record = controls[case]
            check(item["sha256"] == record["sha256"] and hist == record["types"]
                  and item["orders"]["trace_sha256"] == record["trace_sha256"],
                  f"{case} differs from frozen preflight")
        path = out / f"{case}.bin"
        path.write_bytes(data)
        check(digest(path.read_bytes()) == item["sha256"], f"write mismatch for {case}")
        manifest[case] = item
        print(f"{case}  {len(data):,} bytes  {item['matches']['reference']['events']:,} matches",
              flush=True)

    for bp in RATES_BP:
        mix = sweep_mix(bp)
        # Build records only once, then stable-sort each 128-frame block by tag.
        # The paired orders contain byte-identical records in each block.
        rows = list(mixed(templates, mix, FRAMES, False))
        for order in ("shuffled", "grouped"):
            if order == "grouped":
                for lo in range(0, FRAMES, 128):
                    rows[lo:lo + 128] = sorted(rows[lo:lo + 128], key=lambda p: p[0])
            inputs = materialize(rows)
            check(len(inputs[0]) == FRAMES * 36 and inputs[2] == mix["types"],
                  "sweep byte budget or histogram mismatch")
            write(f"sweep-{bp:05d}-{order}", inputs, bp / 100, order)
    for date, mix in MIXES.items():
        inputs = materialize(mixed(templates, mix, CONTROL_FRAMES, False))
        write(f"{date}-shuffled", inputs, None, "shuffled")
    (out / "inputs.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new directory")
    parser.add_argument("--ff", type=Path, required=True, help="FeedForge fixture checkout")
    args = parser.parse_args()
    generate(args.out, args.ff)
