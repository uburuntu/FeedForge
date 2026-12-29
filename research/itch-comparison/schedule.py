#!/usr/bin/env python3
"""Emit the planned order for one six-way comparison of one fixed workload."""
import csv
import sys
from collections import Counter

from corpus import check, splitmix64
from preflight import LANES


def schedule():
    rng = splitmix64(20261229)

    def permute(values):
        values = list(values)
        for i in range(len(values) - 1, 0, -1):
            j = next(rng) % (i + 1)
            values[i], values[j] = values[j], values[i]
        return values

    for session in range(1, 4):
        labels = permute(LANES)
        rows = [[labels[(x+k) % 6] for x in (0, 1, 5, 2, 4, 3)]
                for k in permute(range(6))]
        # Each path appears once per position, each ordered pair once within blocks.
        check(all(set(column) == set(LANES) for column in zip(*rows)), "position imbalance")
        pairs = Counter((a, b) for r in rows for a, b in zip(r, r[1:]))
        check(len(pairs) == 30 and set(pairs.values()) == {1}, "carryover imbalance")
        for block, row in enumerate(rows, 1):
            yield session, block, *row


if __name__ == "__main__":
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["session", "block", *(f"position_{i}" for i in range(1, 7))])
    writer.writerows(schedule())
