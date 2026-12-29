#!/usr/bin/env python3
"""Draw the published figures directly from verified observations, with no external packages."""
import argparse
from collections import Counter, defaultdict
import csv
from html import escape
import json
import math
from pathlib import Path
from statistics import median

import lab

NAVY = "#0c192a"
CARD = "#112338"
RULE = "#30435a"
TEXT = "#f4f7fc"
DIM = "#b1c2d8"
GREEN = "#66ecd0"
BLUE = "#92b7ff"
GOLD = "#ffbe7b"
GREY = "#adbbd0"
W = 1320
FAMILIES = {"gcc": "GCC 14.2", "clang": "Clang 19.1"}
READERS = dict(stock="Stock", split42="4 + 2", split24="2 + 4", overlap44="4 + 4")
METHODS = {"switch": ("Switch", BLUE), "table": ("Size table", GREEN), "touch": ("Length + tag", GOLD)}
OFFSETS = [0, 1, 56, 58, 59, 60, 61, 62, 63]


class Chart:
    def __init__(self, num, h, title, desc):
        self.name = "panel" + str(num)
        self.height = h
        self.items = [f'<svg xmlns="http://www.w3.org/2000/svg" role="img" width="{W}" height="{h}" '
                      f'viewBox="0 0 {W} {h}" aria-labelledby="{self.name}-t {self.name}-d">',
                      f'<title id="{self.name}-t">{escape(title)}</title>',
                      f'<desc id="{self.name}-d">{escape(desc)}</desc>']
        self.rect(0, 0, W, h, NAVY, 22)
        tag = f"EXPERIMENT   0{num}" if num else "THREE  COLLECTIONS"
        self.txt(44, 48, f"FEEDFORGE    /    ITCH  5.0      +      {tag}", 18, GREEN, bold=True)
        self.txt(W-44, 48, "LINUX   /   x86-64   /   KVM", 17, DIM, "end", mono=True)
        self.txt(42, 106, title, 42, bold=True)
        self.txt(44, 149, desc, 22, DIM)

    def txt(self, x, y, text, size=19, color=TEXT, align="start", *, bold=False, mono=False):
        font = "DejaVu Sans Mono,monospace" if mono else "Liberation Sans,Arial,sans-serif"
        self.items.append(f'<text x="{x:.2f}" y="{y:.2f}" fill="{color}" text-anchor="{align}" '
                          f'font-family="{font}" font-size="{size}" font-weight="{700 if bold else 400}">'
                          f'{escape(str(text))}</text>')

    def rect(self, x, y, w, h, color, r=0):
        self.items.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" '
                          f'rx="{r}" fill="{color}"/>')

    def line(self, x, y, u, v, color=RULE, width=1, dash=""):
        self.path([(x, y), (u, v)], color, width, dash)

    def path(self, points, color, width=3.6, dash=""):
        coords = " ".join(f"{x:.2f},{y:.2f}" for x, y in points)
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.items.append(f'<polyline points="{coords}" stroke="{color}" stroke-width="{width}" '
                          f'fill="none" stroke-linejoin="round" stroke-linecap="round"{d}/>')

    def dot(self, x, y, color, r=5):
        self.items.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}" fill="{color}" '
                          f'stroke="{CARD}" stroke-width="1.5"/>')

    def key(self, x, y, label, color, dash=""):
        self.line(x, y-6, x+36, y-6, color, 3.6, dash)
        if not dash:
            self.dot(x+18, y-6, color)
        self.txt(x+48, y, label, 19, TEXT, bold=True)

    def foot(self, note):
        self.line(44, self.height-68, W-44, self.height-68)
        self.txt(44, self.height-28, note, 18, DIM)

    def finish(self):
        return "\n".join(self.items + ["</svg>\n"])


def heat(ratio):
    # Equal ratios in log space have equal colour weight.
    v = min(1.0, abs(math.log2(ratio))/(1.25 if ratio < 1 else .32))
    start = (31, 51, 73)
    end = (10, 111, 101) if ratio < 1 else (127, 67, 46)
    return "#" + "".join(f"{round(a+v*(b-a)):02x}" for a, b in zip(start, end))


def timestamp(data):
    chart = Chart(1, 858, "Six bytes across a cache line",
                  "Time relative to stock at each byte offset. The last two columns measure full orders replay.")
    chart.txt(42, 204, "BYTE OFFSET", 16, DIM, bold=True)
    for x, w, name, color in [(224, 366, "Inside one line", BLUE), (596, 459, "Across two lines", GOLD),
                              (1073, 207, "Replay", TEXT)]:
        chart.txt(x+w/2, 201, name, 21, color, "middle", bold=True)
        chart.line(x+3, 217, x+w-3, 217, color, 2)
    cols = [(224+93*i, 87, str(n), f"offset-{n:02}") for i, n in enumerate(OFFSETS)]
    cols += [(1073, 100, "Shuffled", "shuffled"), (1179, 100, "Grouped", "grouped")]
    for x, w, tag, _ in cols:
        chart.txt(x+w/2, 247, tag, 18, DIM, "middle", bold=True)
    for i, (cc, title) in enumerate(FAMILIES.items()):
        top = 267+254*i
        chart.txt(43, top+32, title, 21, TEXT, bold=True)
        for j, (lane, name) in enumerate(READERS.items()):
            y = top+j*56
            if j:
                chart.txt(44, y+32, name, 20, TEXT, bold=True, mono=True)
                for k in range(6):
                    left = k < (2 if j == 2 else 4)
                    both = j == 3 and k in (2, 3)
                    chart.rect(126+k*13, y+14, 10, 10 if both else 22, BLUE if left else GREEN, 2)
                    if both:
                        chart.rect(126+k*13, y+26, 10, 10, GREEN, 2)
            for x, w, _, case in cols:
                row = data[f"{cc}/{case}"]["lanes"][lane]
                ratio = row["paired_ratio"]
                if j:
                    chart.rect(x, y, w, 50, heat(ratio), 6)
                    chart.txt(x+w/2, y+32, f"{ratio:.2f}×", 20, TEXT, "middle", mono=True, bold=True)
                else:
                    chart.txt(x+w/2, y+32, f"{row['ns_per_frame']:.2f}", 19, DIM, "middle", mono=True)
        chart.txt(44, top+52, "Stock · ns", 15, DIM)
    chart.rect(44, 761, 18, 18, heat(0.42), 4)
    chart.txt(73, 776, "Lower cost", 18)
    chart.rect(218, 761, 18, 18, heat(2.4), 4)
    chart.txt(247, 776, "Higher cost", 18)
    chart.txt(428, 776, "4 + 4 reads bytes 2 and 3 twice. All loads stay inside the six-byte field.", 18, DIM)
    chart.foot("Stock gives ns per field or input frame. Ratios use eight matched blocks. Each line is 64 bytes. Lower is better.")
    return chart.finish()


def scale(peak):
    for step in (0.25, 0.5, 1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10, 15, 20, 25, 50, 100, 200):
        if peak <= 3.84*step:
            return step
    return math.ceil(peak/3)


def footprint(data):
    chart = Chart(2, 951, "Same messages, different addresses",
                  "Median nanoseconds per input record. Both layouts follow the same logical sequence through a 32-bit index.")
    chart.key(44, 205, "Switch", BLUE)
    chart.key(220, 205, "Size table", GREEN)
    chart.key(432, 205, "Length + tag only", GOLD, "6 5")
    chart.txt(1274, 205, "Slot array size   ·   log₂ scale", 18, DIM, "end")
    for i, (layout, label) in enumerate([("linear", "Linear"), ("random", "Permuted")]):
        group = [r for r in data["rows"] if r["order"] == layout]
        step = scale(max(r[lane] for r in group for lane in METHODS))
        for j, (cc, compiler) in enumerate(FAMILIES.items()):
            rows = sorted((r for r in group if r["compiler"] == cc), key=lambda r: r["kib"])
            left, top = 40+631*j, 235+321*i
            chart.rect(left, top, 609, 302, CARD, 13)
            chart.txt(left+24, top+36, label, 23, TEXT, bold=True)
            chart.txt(left+585, top+36, compiler, 20, DIM, "end")
            x = lambda kib: left+62+(math.log2(kib)-4)*509/13
            y = lambda value: top+253-value/(4*step)*181
            for level in range(5):
                val = level*step
                chart.txt(left+47, y(val)+6, f"{val:g}", 17, DIM, "end", mono=True)
                chart.line(x(16), y(val), x(131072), y(val))
            for v, tag in [(16, "16K"), (256, "256K"), (1024, "1M"), (8192, "8M"),
                           (32768, "32M"), (131072, "128M")]:
                chart.txt(x(v), top+281, tag, 17, DIM, "middle", mono=True)
            for kib, lab_name in [(32, "L1d"), (1024, "L2"), (32768, "L3")]:
                chart.line(x(kib), top+70, x(kib), top+253, "#576c85", 1.3, "3 6")
                chart.txt(x(kib), top+61, lab_name, 14, DIM, "middle", mono=True)
            for lane in ("touch", "switch", "table"):
                color = METHODS[lane][1]
                points = [(x(r["kib"]), y(r[lane])) for r in rows]
                chart.path(points, color, 3.2, "6 5" if lane == "touch" else "")
                for px, py in points:
                    chart.dot(px, py, color, 4.6)
    chart.foot("Different vertical scales by row. L1d, L2 and L3 mark guest-reported capacities. Add 6.25% for indices. K = KiB, M = MiB.")
    return chart.finish()


def pairs(data, population, quantile):
    counts = [0, 0, 0]
    for cc in FAMILIES:
        for order in ("shuffled", "grouped"):
            s, t = [data[f"{cc}/{order}/{lane}"][population][quantile+"_ticks"]
                    for lane in ("switch", "table")]
            for x, y in zip(s, t, strict=True):
                counts[0 if y < x else 2 if y > x else 1] += 1
    return counts


def tails(data, records):
    chart = Chart(3, 862, "How much can the clock resolve?",
                  "Each decode has two timestamp reads. The empty control keeps both reads and skips the decoder.")
    histograms = defaultdict(Counter)
    for row in records:
        for key in ("selected", "skipped", "empty"):
            histograms["empty" if key == "empty" else "all"].update(dict(row[key]))
    h = histograms["all"]
    common = sorted(t for t, _ in h.most_common(3))
    rate = median(item["ticks_per_ns"] for item in data.values())
    chart.txt(44, 210, "Share of all recorded intervals", 24, bold=True)
    chart.txt(1278, 209, f"{h.total():,} intervals per row   ·   pooled across processes", 18, DIM, "end")
    for j, tick in enumerate([*common, None]):
        x = 200 + j*274
        chart.rect(x, 231, 258, 152, CARD, 12)
        tag = f"{tick} ticks   ≈   {tick/rate:.0f} ns" if tick else "Other intervals"
        chart.txt(x+18, 264, tag, 19, TEXT, bold=True)
        for i, name in enumerate(("empty", "all")):
            hist = histograms[name]
            n = hist[tick] if tick else hist.total()-sum(hist[t] for t in common)
            fraction = n/hist.total()
            start, color = 295+53*i, (GOLD, BLUE)[i]
            chart.rect(x+18, start-8, 132, 11, RULE, 4)
            chart.rect(x+18, start-8, 132*fraction, 11, color, 4)
            fmt = f"{fraction:.2%}" if fraction >= 0.01 else f"{fraction:.3%}"
            chart.txt(x+240, start+4, fmt, 17, TEXT, "end", mono=True)
    chart.txt(44, 299, "Empty", 21, GOLD, bold=True)
    chart.txt(44, 352, "Decode", 21, BLUE, bold=True)
    chart.txt(44, 446, "Size table vs. switch", 25, TEXT, bold=True)
    for x, tag, color in [(636, "Lower", GREEN), (827, "Tied", GREY), (994, "Higher", GOLD)]:
        chart.rect(x, 430, 20, 18, color, 4)
        chart.txt(x+31, 446, tag+" in ticks", 18)
    for i, (q, label) in enumerate((("p99", "p99"), ("p999", "p99.9"))):
        x = 228 + i*532
        chart.txt(x, 499, label, 24, TEXT, bold=True)
        chart.txt(x+487, 498, "32 paired blocks", 17, DIM, "end")
        for j, (population, tag) in enumerate((("all", "All records"), ("skipped", "Skipped"),
                                               ("selected", "Emitted"))):
            y = 519 + 65*j
            if i == 0:
                chart.txt(44, y+29, tag, 21, bold=True)
            offset = x
            for count, color in zip(pairs(data, population, q), (GREEN, GREY, GOLD), strict=True):
                if count == 0:
                    continue
                width = 490*count/32
                chart.rect(offset, y, width-3, 44, color, 5)
                chart.txt(offset+width/2-1, y+29, count, 20, NAVY, "middle", mono=True, bold=True)
                offset += width
    chart.txt(44, 750, "Each pair shares a compiler, message order and round. Compare raw ticks before converting to nanoseconds.", 20, DIM)
    chart.foot("Nearest-rank quantiles within each process. Instrumentation changes execution. Subtracting the empty p99 would be misleading.")
    return chart.finish()


def export_tables(results, dest):
    groups = defaultdict(list)
    for key, group in sorted(results["timestamp"].items()):
        cc, case = key.split("/")
        for reader in READERS:
            item = group["lanes"][reader]
            groups["timestamp"].append(dict(compiler=cc, case=case, reader=reader,
                                          unit="ns/field" if case.startswith("offset") else "ns/frame",
                                          time=item["ns_per_frame"], relative_mad=item["relative_mad"],
                                          paired_ratio=item["paired_ratio"], lower=item["faster_pairs"],
                                          flagged=item["flagged"], blocks=len(item["pairs"])))
    for row in results["footprint"]["rows"]:
        groups["footprint"].append({k: v for k, v in row.items() if k != "pairs"})
    for key, r in sorted(results["tails"].items()):
        cc, order, lane = key.split("/")
        for p in ("all", "empty", "selected", "skipped"):
            group = r[p]
            groups["tails"].append(dict(compiler=cc, order=order, lane=lane, population=p,
                                        n=group["n"], p50_ns=group["p50"], p95_ns=group["p95"],
                                        p99_ns=group["p99"], p999_ns=group["p999"], max_ns=group["max"],
                                        loop_ns_per_frame=r["unbracketed_ns_per_frame"],
                                        instrumented_ns_per_frame=r["instrumented_ns_per_frame"],
                                        involuntary=r["involuntary"], max_spread=r["max_calibration_spread"]))
    for suite, rows in groups.items():
        with (dest / f"{suite}.csv").open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)


def figures(archive):
    results = lab.verify(archive)
    raw = lab.E.read_zip(archive)
    records = lab.E.jsonl(raw["tails/histograms.jsonl"])
    return results, {"timestamp": timestamp(results["timestamp"]),
                     "footprint": footprint(results["footprint"]),
                     "tails": tails(results["tails"], records)}


def stability(collections):
    chart = Chart(0, 830, "Does a faster timestamp load speed up replay?",
                  "Each mark compares a reader with stock on the same CPU. Below 1× means less elapsed time.")
    colors = (GREEN, BLUE, GOLD)
    for j, (cpu, color) in enumerate(zip(collections, colors, strict=True)):
        x = 49+229*j
        chart.dot(x, 199, color, 7)
        chart.txt(x+20, 206, f"{'ABC'[j]}   /   CPU {cpu}", 19, bold=True)
    chart.txt(1274, 207, "One KVM guest    ·    identical binaries", 19, DIM, "end")
    for panel, (cc, compiler) in enumerate(FAMILIES.items()):
        left = 39+panel*630
        chart.rect(left, 236, 613, 505, CARD, 13)
        chart.txt(left+22, 274, compiler, 24, TEXT, bold=True)
        at = lambda t: left+115+(t-.25)*454
        for tick in (.25, .5, .75, 1, 1.25):
            chart.line(at(tick), 310, at(tick), 716, "#778ba3" if tick == 1 else RULE,
                       1.8 if tick == 1 else 1, "" if tick == 1 else "4 6")
            chart.txt(at(tick), 297, f"{tick:g}×", 16, TEXT if tick == 1 else DIM, "middle", mono=True)
        for j, (case, title) in enumerate((("field", "Field loop"), ("shuffled", "Shuffled replay"),
                                             ("grouped", "Grouped replay"))):
            y = 325+j*139
            chart.rect(left+16, y-16, 160, 20, CARD)
            chart.txt(left+22, y, title, 18, TEXT, bold=True)
            for index, (lane, label) in enumerate(list(READERS.items())[1:]):
                center = y+25+33*index
                chart.txt(left+22, center+6, label, 17, DIM, mono=True)
                points = []
                for run in collections.values():
                    rows = run["summary"]["timestamp"]
                    if case == "field":
                        val = median(rows[f"{cc}/offset-{o:02}"]["lanes"][lane]["paired_ratio"] for o in OFFSETS)
                    else:
                        val = rows[f"{cc}/{case}"]["lanes"][lane]["paired_ratio"]
                    if not .25 <= val <= 1.25:
                        raise ValueError("Expand the published ratio axis")
                    points.append(at(val))
                chart.line(min(points), center, max(points), center, "#6b7d95", 2.5)
                for idx, (x, color) in enumerate(zip(points, colors, strict=True)):
                    chart.dot(x, center+8*(idx-1), color, 5.9)
    chart.foot("Field loop shows the median ratio across nine offsets. Both replay tests include framing, checked decoding and field consumption.")
    return chart.finish()


def collection(path):
    results, charts = figures(path)
    raw = lab.E.read_zip(path)
    plan = json.loads(raw["plan.json"])
    asm = {f"{cc}-{lane}": raw[f"timestamp/{cc}-probe-{lane}.asm"].decode()
           for cc in FAMILIES for lane in READERS}
    samples = defaultdict(list)
    for row in lab.E.jsonl(raw["tails/histograms.jsonl"]):
        bins = row["selected"]+row["skipped"]
        key = "/".join(row[k] for k in ("compiler", "order", "lane"))
        samples[key].append(sum(n for t, n in bins if t > 78)/sum(n for _, n in bins))
    return plan, dict(summary=results, charts=charts, asm=asm,
                      exceed={k: median(v) for k, v in samples.items()})


def published():
    runs = {}
    initial = None
    for cpu in (3, 1, 4):
        path = lab.PILOT if cpu == 3 else lab.HERE / f"followups/cpu-{cpu}.zip"
        plan, data = collection(path)
        if initial is None:
            initial = plan
        if (plan["build"] != initial["build"] or plan["revision"] != initial["revision"]
                or plan["host"]["cpu"] != cpu or plan["host"]["model"] != initial["host"]["model"]):
            raise ValueError("Collections differ in build or CPU identity")
        runs[cpu] = data
        print(f"Verified timestamp, footprint and tails on CPU {cpu}.", flush=True)
    return runs


def render(runs, out):
    out.mkdir(parents=True, exist_ok=False)
    for cpu, data in runs.items():
        folder = out if cpu == 3 else out / f"cpu-{cpu}"
        folder.mkdir(exist_ok=True)
        export_tables(data["summary"], folder)
        for name, body in data["charts"].items():
            (folder / (name+".svg")).write_text(body, encoding="utf-8")
    (out / "replication.svg").write_text(stability(runs), encoding="utf-8")
    runs[3]["replication"] = stability(runs)
    template = (lab.HERE / "view.html.in").read_text()
    payload = json.dumps(runs, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    (out / "FeedForge-Performance.html").write_text(template.replace("__RESULTS__", payload), encoding="utf-8")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, help="a new directory for the explorer, charts and CSV tables")
    args = cli.parse_args()
    runs = published()
    if args.out:
        render(runs, args.out)
    else:
        charts = {**runs[3]["charts"], "replication": stability(runs)}
        for name, body in charts.items():
            path = lab.HERE / "figures" / (name+".svg")
            if path.read_bytes() != body.encode():
                raise ValueError(f"Figure differs from reconstructed data: {path}")
        print("Rebuilt all four published figures byte for byte.")


if __name__ == "__main__":
    main()
