"""Regenerate the dense replay study from its checksummed process records."""
import argparse
import csv
from itertools import product
import json
from math import ceil, floor, log
from pathlib import Path
import re
from statistics import median
import sys

import dense as lab
from dense import HERE, a, c, d, check, REFS
sys.path.insert(0, str(lab.prior.PERF))
from report import Chart, CARD, RULE, TEXT, DIM, GREEN, BLUE, GOLD

LABELS = dict(switch="Shipped switch", cursor="Sparse cursor", run="Run", run_simd="Run + SSSE3",
              book="itch-book", split="Split", shared="Shared", fused="Fused")
COLORS = dict(switch=DIM, cursor=DIM, run="#82cce5", run_simd=BLUE, book=GOLD,
              split="#c9b2ff", shared="#c9b2ff", fused=GREEN)
CC = ("clang", "gcc")
DATES = tuple(d.m.DATES)
SHUFFLED = tuple(t for t in DATES if t.endswith("shuffled"))
SWEEP = tuple(f"rate-{bp}" for bp in d.m.RATES)
DENSE = ("rate-10000", "repeat", "cluster", "equal", "trades")
NAMES = {**{k: ("Dec" if "-12-" in k else "Aug")+" · "+k.split("-")[-1] for k in DATES},
         "flat": "Flat · shuffled", **{f"rate-{bp}": f"{bp/100:g}% selected" for bp in d.m.RATES},
         "rise": "Sparse → dense", "fall": "Dense → sparse", "burst": "4,096 per phase",
         "churn": "64 per phase", "rate-10000": "Original shuffle", "repeat": "New shuffle", "cluster": "Grouped by tag",
         "equal": "Equal mix", "trades": "Trades only"}
GROUPS = {"All selected": DENSE, "Sparse matches": (*DATES, "flat"),
          "Selection sweep": SWEEP, "Changing traffic": tuple(c.control.regimes.PHASE)}
KEYS = ["/".join(t) for t in d.CELLS]


def fig(n, h, title, subtitle, host):
    f = Chart(n, h, title, subtitle)
    label = "LINUX   /   x86-64" + ("   /   VM" if host["hypervisor"] else "")
    f.items = [s.replace("LINUX   /   x86-64   /   KVM", label)
               .replace(f"EXPERIMENT   0{n}", f"DENSE MATCHES   /   0{n}") for s in f.items]
    return f
def shade(v):
    f = min(abs(log(v))/.45, 1)**.7
    dest = (5, 108, 96) if v < 1 else (134, 69, 42)
    return "#" + "".join(f"{round(x+(y-x)*f):02x}" for x, y in zip((30, 50, 72), dest))


def ns(runs, key, lane):
    return median(r[key][lane]["ns"] for r in runs)


def sensitivity(runs, key, lane, base):
    """Range over 8³ ways to omit one matched pair per session (descriptive only)."""
    # For eight sorted pairs, the median after deleting one lies at rank four or five.
    # The median across sessions is monotone in each of these three choices.
    def center(run):
        cell = run[key]
        return sorted(x/y for x, y in zip(cell[lane]["times"], cell[base]["times"], strict=True))[3:5]
    centers = [center(r) for r in runs]
    return median(v[0] for v in centers), median(v[1] for v in centers)


def overview(runs, versions, host):
    f = fig(1, 815, "What if every message needs a callback?",
            f"{versions['clang']}   /   in-memory ITCH replay   /   nanoseconds per input frame   /   lower is better", host)
    for j, (case, desc) in enumerate(zip((DENSE[0], SHUFFLED[0]), ("Original shuffle", "December shuffle"))):
        key = "clang/matches/"+case
        ref = REFS[case]["matches"]["reference"]
        x = 256 + 522*j
        f.rect(x, 181, 500, 76, CARD, 8)
        f.txt(x+20, 213, desc, 24, TEXT, bold=True)
        f.txt(x+20, 240, f'{ref["frames"]:,} synthetic frames', 18, DIM)
        pct = ref["events"]/ref["frames"]
        f.txt(x+480, 227, "100%" if pct == 1 else f"{pct:.2%}", 31, GREEN, "end", bold=True)
        cost = {l: ns(runs, key, l) for l in LABELS}
        unit = 400/max(cost.values())
        for i, (l, label) in enumerate(LABELS.items()):
            y = 294 + 51*i
            if j == 0:
                f.txt(44, y+7, label, 22, COLORS[l], bold=True)
            size = cost[l]*unit
            f.rect(x, y-10, size, 20, COLORS[l], 4)
            f.txt(x+489, y+7, f"{cost[l]:.3f}", 20, TEXT, "end", mono=True)
        mark = x + cost["book"]*unit
        f.line(mark, 268, mark, 676, GOLD, 1.8, "4 6")
        r = d.compare(runs, key, "fused", "book")
        f.txt(x, 717, f"Fused / itch-book    {r['median']:.3f}×", 21, GREEN, bold=True)
        f.txt(x+478, 717, f"{r['wins']} of 24 faster", 20, DIM, "end")
    f.foot("Each panel starts at zero with its own scale. Dashed lines mark itch-book. Ratios use matched trials across three sessions.")
    return f.finish()


def populations(runs, versions, host):
    f = fig(2, 820, "Keep the messages. Change their order.",
            "100% selected   /   five populations of 131,072 frames   /   ns per frame   /   lower is better", host)
    lanes = ("book", "run_simd", "split", "shared", "fused")
    f.txt(44, 207, "TIME", 17, DIM, bold=True)
    for i, l in enumerate(lanes):
        x = 247+i*206
        f.dot(x, 200, COLORS[l] if l != "shared" else "#f495be", 8)
        f.txt(x+16, 207, LABELS[l], 19, TEXT, bold=True)
    for j, cc in enumerate(CC):
        x = 261+j*518
        grid = {k: [ns(runs, f"{cc}/matches/{k}", l) for l in lanes] for k in DENSE}
        end = max(2, 2*ceil(max(map(max, grid.values()))/2))
        f.rect(x, 235, 487, 40, CARD, 6)
        f.txt(x+244, 263, versions[cc], 22, TEXT, "middle", bold=True)
        for i in range(6):
            xi = x+12+i*92
            f.line(xi, 309, xi, 678, RULE, 1)
            f.txt(xi, 301, f"{i*end/5:g}", 16, DIM, "middle", mono=True)
        for n, (k, values) in enumerate(grid.items()):
            y = 345+75*n
            if not j:
                f.txt(44, y-1, NAMES[k], 21, TEXT, bold=True)
                f.txt(44, y+23, ["4 : 1 : 1 mix", "Same counts", "Same records ↑", "1 : 1 : 1 mix", "Only P"][n], 17, DIM)
            # Offsets make all five estimates visible even at equal costs.
            for i, (l, v) in enumerate(zip(lanes, values, strict=True)):
                yi = y+10*(i-2)
                xp = x+12+460*v/end
                col = COLORS[l] if l != "shared" else "#f495be"
                f.line(x+12, yi, xp, yi, col, 1.6)
                f.dot(xp, yi, col, 5.7)
    f.line(31, 388, 31, 521, BLUE, 3)
    f.txt(44, 727, "Only the new shuffle and its grouped copy contain identical records. Grouping sorts within blocks of 128.", 20, BLUE)
    f.foot("A fixed tag simplifies dispatch. The trades-only stream also changes payload size and offsets. Compare paths within each row.")
    return f.finish()


def sessions(runs, versions, host):
    f = fig(3, 850, "How much changed between sessions?",
            "Fused time divided by control time   /   three paired estimates per comparison   /   lower is better", host)
    rows = [(cc, case, base) for cc in CC for case, base in (
        (DENSE[0], "book"), (SHUFFLED[0], "book"), (SHUFFLED[1], "book"),
        (SHUFFLED[0], "run_simd"), (SHUFFLED[1], "run_simd"),
        (SHUFFLED[0], "cursor"), (SHUFFLED[1], "cursor"))]
    data = [d.compare(runs, f"{cc}/matches/{case}", "fused", base) for cc, case, base in rows]
    low = floor(min(min(r["ratios"]) for r in data)*5)*.2
    high = max(1.2, ceil(max(max(r["ratios"]) for r in data)*5)*.2)

    def point(v):
        return 519 + (v-low)/(high-low)*487

    for col, txt in ((43, "Compiler"), (180, "Input"), (331, "Control"), (1044, "Median"), (1175, "Wins")):
        f.txt(col, 205, txt, 19, DIM, bold=True)
    for i in range(round((high-low)*5)+1):
        value = low+i*.2
        x = point(value)
        f.line(x, 222, x, 722, DIM if abs(value-1)<.001 else RULE, 1.7, "5 5")
        f.txt(x, 205, f"{value:.1f}×", 17, DIM, "middle", mono=True)
    for i, ((cc, case, base), r) in enumerate(zip(rows, data, strict=True)):
        y = 245+i*34+(22 if i>=7 else 0)
        if i%7 == 0:
            f.txt(43, y+6, versions[cc], 20, BLUE, bold=True)
        if i == 7:
            f.line(43, y-28, 1276, y-28)
        f.txt(180, y+6, "Dense" if case == DENSE[0] else NAMES[case][:3]+" sparse", 19, TEXT)
        f.txt(331, y+6, LABELS[base], 19, TEXT)
        lead = base == "book"
        limit = point(.95 if lead else 1.05)
        f.line(limit, y-12, limit, y+12, GOLD, 2.3)
        col = GREEN if r["lead" if lead else "within"] else GOLD
        pts = [(point(v), y+7*(j-1)) for j,v in enumerate(r["ratios"])]
        f.path(pts, DIM, 2)
        for x, yy in pts:
            f.dot(x, yy, col, 4.8)
        f.txt(1044, y+6, f'{r["median"]:.3f}×', 19, col, mono=True)
        f.txt(1176, y+6, f'{r["wins"]:2}/24', 19, TEXT, mono=True)
    f.txt(44, 755, "Dots run from session A to C, top to bottom. Green rows pass the screen. Amber ticks mark the time limits.", 19, DIM)
    f.foot("Against itch-book, every session must reach 0.95× or less and at least 18 pairs must win. Other rows require 1.05× or less.")
    return f.finish()


def effects(runs, versions, host):
    f = fig(4, 1170, "Which change pays for itself?",
            "Fused time divided by each control   /   green is faster   /   amber is slower   /   matched medians", host)
    pairs = ("split", "shared", "run_simd", "book")
    for j, cc in enumerate(CC):
        x = 263+j*512
        f.rect(x, 179, 502, 39, CARD, 6)
        f.txt(x+251, 206, versions[cc], 22, TEXT, "middle", bold=True)
        for i, l in enumerate(pairs):
            f.txt(x+62+i*126, 250, LABELS[l], 17, TEXT, "middle", bold=True)
    f.txt(44, 249, "CONTROL", 17, DIM, bold=True)
    y = 266
    for title, cases in GROUPS.items():
        f.txt(44, y+21, title.upper(), 17, BLUE, bold=True)
        y += 30
        for k in cases:
            if title == "Selection sweep" and k == DENSE[0]:
                continue
            f.txt(44, y+26, NAMES[k], 20, TEXT, bold=True)
            for j, cc in enumerate(CC):
                for i, base in enumerate(pairs):
                    val = d.compare(runs, f"{cc}/matches/{k}", "fused", base)["median"]
                    x = 263+j*512+i*126
                    f.rect(x, y, 123, 34, shade(val), 4)
                    f.txt(x+61, y+24, f"{val:.3f}×", 19, TEXT, "middle", mono=True)
            y += 38
        y += 5
    f.foot("Split reads fields inside each switch arm. Shared moves reads before dispatch. Fused adds explicit scalar byte swaps to Shared.")
    return f.finish()


def callbacks(summary, versions, host):
    """Re-time both receivers together, keeping the original results separate."""
    f = fig(5, 888, "Does the callback change the advantage?",
            f"{versions['clang']}   /   768 additional processes   /   Fused time relative to the same consumer in each control", host)
    rows = [(case, base) for case in ("rate-10000", "cluster", *SHUFFLED)
            for base in ("book", "run_simd", "split")]
    labels = ["Original shuffle", "Grouped by tag", "December sparse", "August sparse"]
    data = summary["comparisons"]
    values = [[data[case+"/"+k][base]["median"] for k in ("uniform", "varied")] for case, base in rows]
    peak = max(1.2, ceil(max(map(max, values))*5)/5)
    def point(v):
        return 465+520*v/peak

    for x, label in ((44, "Input"), (281, "Control"), (552, "← Less time for Fused")):
        f.txt(x, 210, label, 20, DIM, bold=True)
    for x, col, label in [(1080, BLUE, "Uniform"), (1225, GREEN, "Varied")]:
        f.dot(x-57, 203, col, 7)
        f.txt(x+5, 210, label, 20, col, "middle", bold=True)
    for i in range(round(peak*5)+1):
        v = i/5
        f.line(point(v), 226, point(v), 743, DIM if i==5 else RULE, 1.6, "4 5")
        f.txt(point(v), 780, f"{v:.1f}×", 16, DIM, "middle", mono=True)
    for i, ((_, base), (u, v)) in enumerate(zip(rows, values, strict=True)):
        y = 252+38*i+17*(i//3)
        if i%3 == 0:
            f.txt(44, y+7, labels[i//3], 21, TEXT, bold=True)
            if i:
                f.line(44, y-28, 1276, y-28, RULE)
        f.txt(281, y+7, LABELS[base], 20, TEXT)
        f.line(point(u), y-3, point(v), y+3, DIM, 2.2)
        for x, val, col, delta in [(1085, u, BLUE, -3), (1230, v, GREEN, 3)]:
            f.dot(point(val), y+delta, col, 7)
            f.txt(x, y+7, f"{val:.3f}×", 20, col, "middle", mono=True)
    f.foot("Uniform applies the same arithmetic to every event. Varied changes two updates by tag. Each column compares like with like.")
    return f.finish()


def machine(rows, versions, host):
    f = fig(6, 740, "What runs inside the replay loop?",
            f"{versions['clang']}   /   original all-selected shuffle   /   three replays in Callgrind   /   counts per input frame", host)
    by_lane = {r["lane"]: r for r in rows if r["compiler"] == "clang" and r["case"] == DENSE[0]}
    for x, h, align in [(44, "Path", "start"), (263, "Instructions", "start"), (757, "Stack refs", "end"),
                        (911, "Branches", "end"), (1106, "Misses / 1k", "end"), (1273, "Code bytes", "end")]:
        f.txt(x, 210, h, 20, DIM, align, bold=True)
    peak = max(r["Ir"] for r in by_lane.values())
    for i, lane in enumerate(LABELS):
        r = by_lane[lane]
        y = 250+i*49
        f.txt(45, y+7, LABELS[lane], 21, COLORS[lane], bold=True)
        size = r["Ir"]*291/peak
        f.rect(263, y-9, size, 18, COLORS[lane], 4)
        f.txt(274+size, y+7, f'{r["Ir"]:.1f}', 19, TEXT, mono=True)
        for x, val in [(757, f'{r["stack"]:.2f}'), (911, f'{r["Bc"]+r["Bi"]:.2f}'),
                       (1106, f'{1000*(r["Bcm"]+r["Bim"]):.2f}'), (1273, f'{r["size"]:,}')]:
            f.txt(x, y+7, val, 20, TEXT, "end", mono=True)
    f.txt(44, 647, "Misses per 1,000 frames come from a predictor model. Code size covers the named replay symbol only.", 19, BLUE)
    f.foot("Counts include callees except for explicit stack references, which count instructions addressing memory through %rsp in the symbol.")
    return f.finish()
def screens(runs):
    for title, cases, base in (
        ("Original dense shuffle", DENSE[:1], "book"),
        ("Preserve sparse performance", SHUFFLED, "run_simd"),
        ("Prior sparse control", SHUFFLED, "cursor"),
        ("Sparse lead", SHUFFLED, "book"),
        ("Other dense populations", DENSE[1:], "book")):
        rows = []
        for cc, case in product(CC, cases):
            key = f"{cc}/matches/{case}"
            r = d.compare(runs, key, d.PRIMARY, base)
            ok = r["lead" if base == "book" else "within"]
            lo, hi = sensitivity(runs, key, d.PRIMARY, base)
            vals = " | ".join(f"{v:.5f}×" for v in (*r["ratios"], r["median"]))
            rows.append((cc, case, vals, r["wins"], "Pass" if ok else "Miss", lo, hi))
        yield title, base, rows


def table_md(runs, versions):
    lines = ["# Dense matches results", "", "[Study](README.md) · [Protocol](PROTOCOL.md) · "
             "[Input guide](POPULATIONS.md) · [Raw trials](measurements.zip)", "",
             "Fused is the fixed candidate. Each ratio pairs process medians in the same block, "
             "takes the median in log space per session, then the median across sessions. Lower is better. "
             "Absolute times below are medians of three session medians and can give different ratios.",
             "", "A lead over itch-book requires ≤0.95× in every session and at least 18 faster pairs. "
             "For the two sparse controls, the limit is ≤1.05× in every session. The final column gives "
             "the range of medians after dropping one pair per session in all 512 possible ways. "
             "This sensitivity check has no confidence level and does not affect the decision.", ""]
    for title, base, rows in screens(runs):
        lines.extend([f"## {title} against {LABELS[base]}", "",
                      "| Compiler | Input | A | B | C | Median | Faster | Screen | Omit one |",
                      "|---|---|---:|---:|---:|---:|---:|---|---:|"])
        for cc, k, vals, wins, ok, lo, hi in rows:
            lines.append(f"| {versions[cc]} | {NAMES[k]} | {vals} | {wins}/24 | {ok} | {lo:.3f}–{hi:.3f}× |")
        lines.append("")
    names = list(dict.fromkeys(k for ks in GROUPS.values() for k in ks))
    check(set(names) == set(lab.CASES), "Missing cases")
    for title in ("Nanoseconds per input frame", "Paired time relative to itch-book", "Paired time relative to Run + SSSE3"):
        base = "book" if "itch-book" in title else "run_simd" if "SSSE3" in title else None
        lines.extend(["## "+title, ""])
        for cc in CC:
            lines.extend(["### "+versions[cc], "", "| Input | "+" | ".join(LABELS.values())+" |",
                          "|---|"+"---:|"*len(LABELS)])
            for k in names:
                key = f"{cc}/matches/{k}"
                values = [f'{d.compare(runs, key, lane, base)["median"]:.3f}×' if base
                          else f"{ns(runs, key, lane):.3f}" for lane in LABELS]
                lines.append(f"| {NAMES[k]} | "+" | ".join(values)+" |")
            lines.append("")
    lines.extend(["## Variation by session", "",
                  "Every trial is retained. The [protocol](PROTOCOL.md) defines the short or variable batch flag.", "",
                  "| Session | Processes | Flagged | Median relative MAD across cells and paths |",
                  "|---|---:|---:|---:|"])
    for label, run in zip("ABC", runs, strict=True):
        recs = [v for case in run.values() for v in case.values()]
        flags = sum(len(v["flags"]) for v in recs)
        lines.append(f'| {label} | {8*len(recs):,} | {flags:,} | {median(v["mad"] for v in recs):.2%} |')
    return "\n".join(lines + [""])
def data_tables(out, runs):
    with (out / "blocks.csv").open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["session", "compiler", "projection", "input", "implementation", "block",
                         "ns_per_input_frame", "flagged"])
        for i, run in enumerate(runs):
            for key in KEYS:
                for lane in LABELS:
                    row = run[key][lane]
                    for j, t in enumerate(row["times"], 1):
                        writer.writerow(["ABC"[i], *key.split("/"), lane, j, t, j in row["flags"]])
    with (out / "comparisons.csv").open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["compiler", "projection", "input", "implementation", "baseline", "A", "B", "C",
                         "median_ratio", "faster_pairs", "within_5pct_all_sessions", "lead_screen",
                         "omit_one_low", "omit_one_high"])
        for key, lane, base in product(KEYS, LABELS, LABELS):
            if lane == base:
                continue
            v = d.compare(runs, key, lane, base)
            writer.writerow([*key.split("/"), lane, base, *v["ratios"], v["median"], v["wins"],
                             v["within"], v["lead"], *sensitivity(runs, key, lane, base)])


def export_html(out, plan, runs, versions, figures):
    inputs = {k: {field: REFS[k]["matches"]["reference"][field] for field in ("frames", "events", "bytes")}
              for k in lab.CASES}
    wire = {k: list(v) for k, v in c.populations.fixtures(c.ROOT).items() if k in "ECP"}
    compared = {k: {base: {lane: dict(**d.compare(runs, k, lane, base),
                                     bounds=sensitivity(runs, k, lane, base)) for lane in LABELS}
                    for base in LABELS} for k in KEYS}
    data = dict(versions=versions, names=NAMES, lanes=LABELS, groups=GROUPS, inputs=inputs,
                colors=COLORS, runs=runs, compared=compared, wire=wire,
                model=plan["runs"][0]["host"]["model"], cpus=[r["host"]["cpu"] for r in plan["runs"]],
                revision=plan["revision"])
    template = (HERE / "view.html.in").read_text()
    template = template.replace("@@extras@@", "".join(
        '<figure data-fig="'+k+'">'+figures[k]+'</figure>' for k in ("callbacks", "machine") if k in figures))
    for name, svg in figures.items():
        template = template.replace("@@"+name+"@@", svg)
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    page = template.replace("@@data@@", payload)
    check("@@" not in page, "Unexpanded placeholder")
    (out / "FeedForge-Dense.html").write_text(page)


def render(plan, summary, archive, out=None):
    host = plan["runs"][0]["host"]
    versions = {}
    for cc in CC:
        text = plan["build"]["compilers"][cc]["version"]
        matches = re.findall(r"\b(\d+\.\d+)(?:\.\d+)?\b", text)
        versions[cc] = ("GCC" if cc == "gcc" else "Clang")+(" "+matches[-1] if matches else "")
    runs = summary["runs"]
    figures = {f.__name__: f(runs, versions, host) for f in (overview, populations, sessions, effects)}
    # Separate native and simulator archives. Also support publishing a fresh
    # core run before its follow-ups are available.
    if archive.resolve() == lab.ARCHIVE.resolve():
        sys.path.insert(0, str(HERE))
        import consumer
        import diagnose
        extra = consumer.verify(HERE / "consumer.zip", archive)
        figures["callbacks"] = callbacks(extra, versions, host)
        _, profiles = diagnose.reduce(lab.E.read_zip(HERE / "profiles.zip"), archive)
        figures["machine"] = machine(profiles, versions, host)
    tables = table_md(runs, versions)
    if out is None:
        check((HERE / "RESULTS.md").read_text() == tables, "Table drift")
        for name, svg in figures.items():
            check((HERE / "figures" / (name+".svg")).read_text() == svg, "Figure drift: "+name)
    else:
        out.mkdir(parents=True, exist_ok=True)
        (out / "RESULTS.md").write_text(tables)
        for name, svg in figures.items():
            (out / (name+".svg")).write_text(svg)
        data_tables(out, runs)
        export_html(out, plan, runs, versions, figures)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, default=lab.ARCHIVE)
    cli.add_argument("--out", type=Path, help="Create standalone report, CSVs, Markdown and SVGs")
    args = cli.parse_args()
    render(*lab.verify(args.archive), args.archive, args.out)
    print("Verified 6,912 dense replay trials, tables and figures.")
