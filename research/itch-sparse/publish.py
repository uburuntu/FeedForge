"""Regenerate figures, Markdown tables and the self-contained explorer from the verified ZIP."""
import argparse
import csv
from itertools import product
import json
import math
from pathlib import Path
import re
from statistics import median
import sys

import bench
from bench import a, E, HERE, check, measure
sys.path.insert(0, str(bench.PERF))
from report import Chart, CARD, RULE, TEXT, DIM, GREEN, BLUE, GOLD

NAMES = dict(switch="Shipped switch", book="itch-book", table="Size table",
             gate="Skip gate", offset="Offset loop", cursor="Pointer loop")
COLORS = dict(switch=DIM, book=GOLD, table=BLUE, gate=BLUE, offset=BLUE, cursor=GREEN)
MIXES = {**{k: ("Dec" if "-12-" in k else "Aug")+" · "+k.split("-")[-1] for k in measure.DATES},
         "flat": "Flat · shuffled", **{f"rate-{bp}": f"Sweep · {bp/100:g}%" for bp in measure.RATES}}
SHUFFLED = tuple(case for case in measure.DATES if case.endswith("shuffled"))
LEAD = tuple(f"{cc}/matches/{k}" for k in SHUFFLED for cc in a.CC)


def fig(index, h, title, subtitle, host):
    chart = Chart(index, h, title, subtitle)
    label = "LINUX   /   x86-64" + ("   /   VM" if host["hypervisor"] else "")
    chart.items = [s.replace("LINUX   /   x86-64   /   KVM", label)
                   .replace(f"EXPERIMENT   0{index}", f"SPARSE REPLAY   /   0{index}") for s in chart.items]
    return chart


def shade(v):
    distance = min(1., abs(math.log(v))/.45)**.62
    target = (6, 108, 95) if v < 1 else (132, 66, 42)
    return "#"+"".join(f"{round(a+(b-a)*distance):02x}" for a, b in zip((30, 50, 72), target))


def primary(summary, version, host):
    chart = fig(1, 755, "From a tag switch to a checked skip loop",
                "Time relative to itch-book    /    1,048,576 shuffled frames    /    3 sessions per cell    /    lower is faster", host)
    col, step = 300, 248
    for j, label in enumerate(("DECEMBER    /    2.62% selected", "AUGUST    /    2.63% selected")):
        x = col+j*2*step
        chart.rect(x, 183, 480, 41, CARD, 6)
        chart.txt(x+240, 211, label, 20, TEXT, "middle", bold=True)
    for j, key in enumerate(LEAD):
        chart.txt(col+j*step+113, 259, version[key.split("/")[0]], 21, DIM, "middle", bold=True)
    chart.txt(44, 257, "DECODER PATH", 17, DIM, bold=True)
    def ratios(key, lane):
        return [run[key][lane]["vs"]["book"]["ratio"] for run in summary["runs"]]
    ceiling = math.ceil(max(max(ratios(k, lane)) for k in LEAD for lane in NAMES)*2)/2
    for j in range(4):
        x = col+j*step+151/ceiling
        chart.line(x, 277, x, 585, "#698298", 1.5, "3 6")
    for i, (lane, label) in enumerate(NAMES.items()):
        y = 310+i*51+11*(i >= 3)
        color = COLORS[lane]
        if i == 3:
            chart.line(44, y-38, 1276, y-38)
        chart.txt(44, y, label, 23, color if lane in ("cursor", "book") else TEXT, bold=True)
        for j, key in enumerate(LEAD):
            x = col+j*step
            values = ratios(key, lane)
            v = median(values)
            scale = 151/ceiling
            chart.rect(x, y-17, v*scale, 18, color, 4)
            chart.txt(x+228, y, f"{v:.2f}×", 21, color, "end", bold=True, mono=True)
    chart.rect(42, 605, 1236, 57, CARD, 7)
    chart.txt(58, 641, "Pointer faster", 21, GREEN, bold=True)
    for j, key in enumerate(LEAD):
        n = summary["cursor_vs"][key]["book"]["faster"]
        chart.txt(col+j*step+110, 642, f"{n} of 18 pairs", 20, TEXT, "middle", bold=True)
    chart.foot("Bars start at zero. Dashed line = itch-book at 1×. Each bar shows the median of three paired ratios. Synthetic ITCH 5.0.")
    return chart.finish()


def profile_rows(profile):
    result = {}
    for row in profile["rows"]:
        if not row["available"]:
            continue
        result[row["compiler"], row["lane"], row["case"].split("-")[-1]] = row
    return result


def mechanism(profile, version, host):
    chart = fig(2, 750, "What the processor has to dispatch",
                "December matches    /    linked replay code and Callgrind simulation    /    instruction and branch counts", host)
    rows = profile_rows(profile)
    for j, cc in enumerate(a.CC):
        x = 42+625*j
        chart.rect(x, 181, 608, 480, CARD, 12)
        chart.txt(x+20, 225, version[cc], 24, TEXT, bold=True)
        chart.txt(x+587, 223, "Indirect misses / 1k frames", 18, DIM, "end")
        for xpos, label in [(20, "Path"), (274, "B code"), (355, "Ins/f"), (478, "Shuffled"), (586, "Grouped")]:
            chart.txt(x+xpos, 274, label, 18, DIM, "start" if xpos==20 else "end", bold=True)
        for i, (lane, label) in enumerate(NAMES.items()):
            y = 327+57*i
            chart.line(x+19, y-35, x+588, y-35, RULE, 1)
            chart.txt(x+19, y, label, 20, COLORS[lane], bold=True)
            if (cc, lane, "shuffled") not in rows:
                chart.txt(x+582, y, "no isolated replay symbol", 17, DIM, "end")
                continue
            rec = rows[cc, lane, "shuffled"]
            chart.txt(x+274, y, rec["bytes"], 19, TEXT, "end", mono=True)
            chart.txt(x+355, y, f'{rec["per_frame"]["Ir"]:.1f}', 19, TEXT, "end", mono=True)
            for k, order in enumerate(("shuffled", "grouped")):
                rate = rows[cc, lane, order]["per_frame"]["Bim"]*1000
                xx = x+478+108*k
                chart.rect(xx-94, y-25, 96, 35, "#76462f" if rate > 25 else "#15394a", 4)
                chart.txt(xx-7, y, f"{rate:.2f}", 19, TEXT, "end", mono=True)
    chart.foot("B code = replay symbol bytes. Ins/f = dynamic instructions per shuffled frame. Misses are modeled, hardware counters unavailable.")
    return chart.finish()


def grid(summary, version, host):
    chart = fig(3, 1110, "Where does the pointer loop help?",
                "Pointer time divided by baseline time    /    median of three session ratios    /    18 pairs per comparison", host)
    for j, cc in enumerate(a.CC):
        x = 340+475*j
        chart.rect(x, 181, 461, 40, CARD, 6)
        chart.txt(x+230, 209, version[cc], 21, TEXT, "middle", bold=True)
        for i, label in enumerate(("Switch", "Table", "itch-book")):
            chart.txt(x+75+i*155, 253, label, 19, GOLD if i == 2 else DIM, "middle", bold=True)
    chart.txt(44, 250, "BELOW 1×", 17, GREEN, bold=True)
    chart.txt(173, 250, "ABOVE 1×", 17, GOLD, bold=True)
    y = 280
    for group, proj, cases in (("Sparse matches", "matches", (*measure.DATES, "flat")),
                               ("Selectivity sweep", "matches", tuple(f"rate-{n}" for n in measure.RATES)),
                               ("Broad orders", "orders", measure.DATES)):
        chart.txt(44, y+16, group.upper(), 17, BLUE, bold=True)
        y += 46
        for case in cases:
            chart.txt(44, y+2, MIXES[case], 21, TEXT, bold=True)
            for j, cc in enumerate(a.CC):
                row = summary["cursor_vs"][f"{cc}/{proj}/{case}"]
                for i, base in enumerate(("switch", "table", "book")):
                    r = row[base]["median"]
                    x = 340+475*j+i*155
                    chart.rect(x, y-25, 151, 37, shade(r), 5)
                    chart.txt(x+75, y+1, f"{r:.3f}×", 21, TEXT, "middle", mono=True)
            y += 41
        y += 8
    chart.foot("Sweep inputs always average 36 bytes/frame. Flat balances all 20 skipped tags. Grouping sorts within blocks of 128.")
    return chart.finish()


def stability(summary, version, host):
    chart = fig(4, 830, "Does the result repeat?",
                "Pointer loop relative to itch-book    /    one dot per paired block    /    white tick marks the session ratio", host)
    vals = []
    for key in LEAD:
        for run in summary["runs"]:
            rows = run[key]
            vals += [x/y for x, y in zip(rows["cursor"]["times"], rows["book"]["times"], strict=True)]
    left = min(.5, math.floor(min(vals)*4)/4)
    right = max(1.25, math.ceil(max(vals)*4)/4)
    def x(v):
        return 310+(v-left)*810/(right-left)
    span = int(round((right-left)*4))
    for i in range(0, span+1, max(1, math.ceil(span/9))):
        v = left+i*.25
        chart.line(x(v), 217, x(v), 731, RULE, 1)
        chart.txt(x(v), 202, f"{v:g}×", 17, DIM, "middle", mono=True)
    chart.line(x(1), 216, x(1), 730, GOLD, 2, "5 6")
    chart.line(x(.95), 216, x(.95), 730, BLUE, 1.5, "3 6")
    chart.txt(1275, 202, "Ratio", 18, DIM, "end", bold=True)
    for i, key in enumerate(LEAD):
        top = 250+i*130
        cc, _, mix = key.split("/")
        chart.txt(44, top+18, version[cc], 21, TEXT, bold=True)
        chart.txt(44, top+47, "December" if "-12-" in mix else "August", 20, DIM)
        if i:
            chart.line(44, top-32, 1276, top-32)
        for j, run in enumerate(summary["runs"]):
            y = top+j*32
            chart.txt(230, y+6, "ABC"[j], 18, DIM, "middle", mono=True)
            rows = run[key]
            values = [a/b for a, b in zip(rows["cursor"]["times"], rows["book"]["times"], strict=True)]
            r = rows["cursor"]["vs"]["book"]["ratio"]
            chart.line(x(min(values)), y, x(max(values)), y, "#58758b", 2)
            for k, v in enumerate(values):
                chart.dot(x(v), y+(-3 if k%2 else 3), GREEN if v < 1 else GOLD, 5.5)
            chart.line(x(r), y-11, x(r), y+11, TEXT, 3.2)
            chart.txt(1275, y+6, f"{r:.3f}×", 19, TEXT, "end", mono=True)
    chart.foot("Shuffled matches. Blue marks 0.95× and orange marks parity. Sessions A, B and C ran on different CPUs of one Linux guest.")
    return chart.finish()


def tables(summary, version):
    lines = ["# Replay measurements", "",
             "[Findings](README.md) · [Decision rule](PROTOCOL.md) · [Definitions](MECHANISM.md)",
             "", "The first table in each section gives **nanoseconds per input frame**. "
             "Each number is the median of the three session medians. Each session contains six "
             "balanced process trials. The last three columns describe experimental headers.",
             "", "The second table compares the pointer loop with itch-book using matched blocks. "
             "A value of 0.80× means 20% less time. The rule requires 0.95× or lower in all "
             "three sessions and at least 14 faster pairs. Only the shuffled December and August "
             "matches were primary comparisons.", ""]
    for p, compiler in product(a.PROJ, a.CC):
        lines += [f"## {p.capitalize()} with {version[compiler]}", "",
                  "| Input | Switch | itch-book | Table | Gate | Offset | Pointer |",
                  "|---|---:|---:|---:|---:|---:|---:|"]
        rows = []
        for case, label in MIXES.items():
            key = f"{compiler}/{p}/{case}"
            if key not in summary["cursor_vs"]:
                continue
            costs = [median(run[key][lane]["ns"] for run in summary["runs"]) for lane in NAMES]
            lines.append("| " + label + " | " + " | ".join(f"{n:.3f}" for n in costs) + " |")
            cmp = summary["cursor_vs"][key]["book"]
            ratios = " | ".join(f"{n:.3f}×" for n in cmp["ratios"])
            verdict = "Yes" if cmp["consistent"] else "No"
            rows.append(f'| {label} | {ratios} | {cmp["faster"]}/18 | {verdict} |')
        lines += ["", "| Pointer / itch-book | A | B | C | Faster | Meets rule |",
                  "|---|---:|---:|---:|---:|---:|", *rows, ""]
    return "\n".join(lines)


def export(folder, plan, summary, profile):
    with (folder / "blocks.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["session", "cpu", "compiler", "projection", "input", "lane", "block",
                         "ns_per_frame", "book_ns_per_frame", "ratio_vs_book", "flagged"])
        for i, run in enumerate(summary["runs"]):
            cpu = plan["runs"][i]["host"]["cpu"]
            for key, rows in sorted(run.items()):
                for lane, rec in rows.items():
                    for n, (ns, b) in enumerate(zip(rec["times"], rows["book"]["times"], strict=True), 1):
                        writer.writerow(["ABC"[i], cpu, *key.split("/"), lane, n, ns, b, ns/b, n in rec["flags"]])
    with (folder / "comparisons.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["compiler", "projection", "input", "control", "pointer_ratio_a", "pointer_ratio_b",
                         "pointer_ratio_c", "median_ratio", "faster_pairs", "total_pairs", "meets_rule"])
        for key, rows in sorted(summary["cursor_vs"].items()):
            for name, r in rows.items():
                writer.writerow([*key.split("/"), name, *r["ratios"], r["median"], r["faster"], 18, r["consistent"]])
    with (folder / "profiles.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["compiler", "lane", "order", "symbol_bytes", "instructions_per_frame",
                         "conditional_per_frame", "conditional_misses_per_frame",
                         "indirect_per_frame", "indirect_misses_per_frame"])
        for key, row in profile_rows(profile).items():
            writer.writerow([*key, row["bytes"], *(row["per_frame"][k] for k in bench.mechanism.METRICS)])


def render(archive, out):
    plan, summary, profile = bench.verify(archive)
    host = plan["runs"][0]["host"]
    version = {}
    for cc in a.CC:
        nums = re.findall(r"\b(\d+\.\d+)(?:\.\d+)?\b", plan["build"]["compilers"][cc]["version"])
        version[cc] = ("Clang" if cc == "clang" else "GCC") + (" "+nums[-1] if nums else "")
    figs = dict(comparison=primary(summary, version, host), sessions=stability(summary, version, host),
                dispatch=mechanism(profile, version, host), workloads=grid(summary, version, host))
    md = tables(summary, version)
    if out is None:
        for label, svg in figs.items():
            check((HERE / "figures" / (label+".svg")).read_bytes() == svg.encode(), "Drift in " + label)
        check((HERE / "RESULTS.md").read_text() == md, "Tables changed")
    else:
        out.mkdir(parents=True, exist_ok=True)
        for label, svg in figs.items():
            (out / (label+".svg")).write_bytes(svg.encode())
        export(out, plan, summary, profile)
        files = E.read_zip(archive)
        assembly = {name.split("/")[-1][:-4]: blob.decode() for name, blob in files.items() if name.endswith(".asm")}
        data = dict(names=NAMES, versions=version, mixes=MIXES, summary=summary,
                    model=host["model"], cpus=[r["host"]["cpu"] for r in plan["runs"]],
                    revision=plan["revision"], asm=assembly, profile=profile,
                    inputs={f"{p}/{c}": {k: a.REFS[c][p]["reference"][k] for k in ("frames", "events", "bytes")}
                            for _, p, c in measure.CELLS})
        page = (HERE / "view.html.in").read_text()
        for label, svg in figs.items():
            page = page.replace("@@"+label+"@@", svg)
        body = json.dumps(data, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
        page = page.replace("@@data@@", body)
        check("@@" not in page, "Unexpanded template")
        (out / "FeedForge-Sparse.html").write_bytes(page.encode())
        (out / "RESULTS.md").write_text(md)
    print("Verified 3,024 process records, 24 branch profiles, four charts and all replay tables.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, default=bench.PILOT)
    cli.add_argument("--out", type=Path, help="export figures, explorer and CSVs instead of checking published tables")
    args = cli.parse_args()
    render(args.archive, args.out)
