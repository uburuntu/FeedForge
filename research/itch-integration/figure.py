"""Render a paired comparison directly from the checked process records."""
import argparse
import json
import sys

from study import (ARCHIVE, HERE, WORKLOADS, aggregate, check, prior,
                   reduce_session, stolen, verify)

sys.path.insert(0, str(HERE.parent))
from dashboard import (BLUE, CARD, DIM, GOLD, GREEN, NAVY, TEXT, Chart,
                       compiler_labels, replay_shade)

OUTPUT = HERE / "figures" / "overview.svg"
LABELS = ("Matches · 2.62%", "Matches · 2.63%", "Matches · 100%", "Matches · 0%",
          "100% · varied callback", "100% · activity table", "Orders · shuffled", "Orders · grouped")


def draw(plan, runs, times):
    wall, cpu = aggregate(runs), aggregate(runs, "cpu")
    versions = compiler_labels(plan["build"]["tools"])
    chart = Chart(1, 1030, "Single-span replay across two compilers",
                  "Time with replay_checked divided by each control. Lower is better. Each comparison uses 24 matched pairs.",
                  study="COMPILER  1.1", host=plan["sessions"][0]["machine"])
    chart.txt(44, 217, "SYNTHETIC INPUT", 17, DIM, bold=True)
    chart.txt(44, 258, "Projection and selection", 19, TEXT, bold=True)
    for j, cc in enumerate(("clang", "gcc")):
        left = 306 + 490*j
        chart.rect(left, 175, 478, 40, CARD, 8)
        chart.txt(left+239, 203, versions[cc], 24, BLUE, "middle", bold=True)
        for k, label in enumerate(("vs default", "vs itch-book")):
            mid = left + 119 + 240*k
            chart.txt(mid, 243, label, 21, TEXT, "middle", bold=True)
            chart.line(mid-109, 251, mid+109, 251)
            chart.txt(mid-60, 274, "Wall", 18, DIM, "middle")
            chart.txt(mid+60, 274, "CPU", 18, DIM, "middle")
        rows = ((obs, case) for obs, cases in WORKLOADS.items() for case in cases)
        for i, ((obs, case), label) in enumerate(zip(rows, LABELS, strict=True)):
            key = f"{cc}/{obs}/{case}"
            top = 287 + 54*i + 9*(i >= 4) + 9*(i >= 6)
            if j == 0:
                chart.txt(44, top+31, label, 21, TEXT, bold=True)
            for k, control in enumerate(("default", "book")):
                x = left + 240*k
                result = wall[key]["vs"][control]
                for offset, value in ((0, result), (120, cpu[key]["vs"][control])):
                    ratio = value["median"]
                    chart.rect(x+offset, top, 116, 49, replay_shade(ratio), 6)
                    chart.txt(x+offset+(48 if offset == 0 else 58), top+31,
                              f"{ratio:.3f}×", 19, TEXT, "middle", bold=True, mono=True)
                status, color = (("L", GREEN) if result["lead"] else
                                 ("P", BLUE) if result["preserved"] else ("M", GOLD))
                chart.rect(x+88, top+12, 22, 25, NAVY, 5)
                chart.txt(x+99, top+31, status, 17, color, "middle", bold=True, mono=True)
    chart.line(44, 751, 1276, 751)
    chart.txt(44, 788, "WALL TIME", 17, DIM, bold=True)
    chart.txt(185, 788, "L   Lead screen passed", 20, GREEN, bold=True)
    chart.txt(480, 788, "P   Within 5% limit", 20, BLUE, bold=True)
    chart.txt(735, 788, "M   Missed limit", 20, GOLD, bold=True)
    chart.txt(1276, 788, "CPU is diagnostic only", 18, DIM, "end")
    for i, (meta, data) in enumerate(zip(plan["sessions"], runs, strict=True)):
        flags = sum(len(lane["flagged"]) for cell in data.values() for lane in cell.values())
        count = sum(len(lane["ns"]) for cell in data.values() for lane in cell.values())
        x = 44 + i*415
        chart.rect(x, 817, 402, 120, CARD, 12)
        chart.txt(x+18, 851, f'SESSION  {i+1}     /     vCPU {meta["machine"]["cpu"]}', 18, DIM, bold=True)
        chart.txt(x+18, 888, f"{flags} of {count} processes flagged", 23, TEXT, bold=True)
        chart.txt(x+18, 919, f'{stolen(meta["ticks"]):.1%} steal   ·   CPU > 1.01× wall in {times[i]:.1%}',
                  17, GOLD)
    chart.foot("All processes retained. Flags mark short or noisy batches. Ratios are medians across sessions, paired within blocks.")
    return chart.finish()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    verify(ARCHIVE)
    files = prior.E.read_zip(ARCHIVE)
    plan = json.loads(files["plan.json"])
    runs = [reduce_session(files[f"session-{i}.jsonl"], plan["build"]["bins"],
                           i, session["machine"]["cpu"])
            for i, session in enumerate(plan["sessions"], 1)]
    times = []
    for i in range(1, 4):
        delays = [cpu > 1.01 * wall for row in prior.E.jsonl(files[f"session-{i}.jsonl"])
                  for cpu, wall in zip(row["cpu_samples"], row["samples"], strict=True)]
        times.append(sum(delays) / len(delays))
    svg = draw(plan, runs, times).encode()
    if args.write:
        OUTPUT.parent.mkdir(exist_ok=True)
        OUTPUT.write_bytes(svg)
    else:
        check(OUTPUT.read_bytes() == svg, "Published figure changed")
        print("Verified the integration chart byte for byte.")
