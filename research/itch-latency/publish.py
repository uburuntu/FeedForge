"""Render the bounded replay experiment from verified raw distributions."""
import argparse
import csv
import json
import re
from itertools import product
from math import log
from pathlib import Path
from statistics import median
import sys

import latency as lab
from latency import CC, HERE, REFS, LANES, WIDTHS, PASSES, QUANTILES, tapes, check, estimate, paired, value

sys.path.insert(0, str(lab.prior.PERF))
from report import Chart, CARD, RULE, TEXT, DIM, GREEN, BLUE, GOLD

LABEL = dict(switch="Shipped switch", book="itch-book", run_simd="Run + SSSE3", fused="Fused")
COL = dict(switch=DIM, book=GOLD, run_simd=BLUE, fused=GREEN)
TRAFFIC = dict(dense="100% selected", mixed="50% selected", sparse="2.62% selected")
POP = {"windows": "All bursts", "with": "With callbacks", "without": "No callbacks",
       "clock": "Empty clock", "first": "After sweep", "next": "Second burst", "rest": "Remaining"}
METRIC = dict(p50="p50", p90="p90", p99="p99", p999="p99.9", max="Maximum")


def cell(cc, case, loc, sink="activity", width=64):
    return lab.key((cc, case+"-"+loc, sink, width))


def panel(n, h, title, subtitle, host):
    f = Chart(n, h, title, subtitle)
    tag = "LINUX   /   x86-64" + ("   /   VM" if host["hypervisor"] else "")
    f.items = [s.replace("LINUX   /   x86-64   /   KVM", tag)
               .replace(f"EXPERIMENT   0{n}", f"BURST LATENCY   /   0{n}") for s in f.items]
    return f


def heat(v):
    strength = min(abs(log(v))/.55, 1)**.75
    target = (5, 103, 89) if v < 1 else (137, 68, 34)
    return "#" + "".join(f"{round(x+(y-x)*strength):02x}" for x, y in zip((30, 50, 72), target))


def overview(runs, ver, host):
    f = panel(1, 965, "How long does a 64-frame burst take?",
              f"{ver['clang']}   /   per-symbol activity   /   ns per call   /   lower is better", host)
    for col, loc in enumerate(tapes.LOCALITIES):
        x = 265 + 511*col
        f.rect(x, 180, 495, 66, CARD, 8)
        f.txt(x+16, 208, ["Hot keys", "Wide keys"][col], 22, TEXT, bold=True)
        f.txt(x+16, 232, ["64 possible rows", "65,536 possible rows"][col], 18, DIM)
        f.txt(x+379, 222, "p50", 21, DIM, "end", bold=True)
        f.txt(x+477, 222, "p99", 21, TEXT, "end", bold=True)
        peak = max(estimate(runs, cell("clang", case, local), l, "p99")
                   for l, case, local in product(LANES, TRAFFIC, tapes.LOCALITIES))
        for i, case in enumerate(TRAFFIC):
            y = 278 + 203*i
            key = cell("clang", case, loc)
            if col == 0:
                f.txt(44, y, TRAFFIC[case].upper(), 18, BLUE, bold=True)
            f.txt(x+6, y, f'{REFS[case+"-"+loc]["touched"]:,} active rows', 17, DIM)
            for j, lane in enumerate(LANES):
                yy = y+34+40*j
                if col == 0:
                    f.txt(44, yy+7, LABEL[lane], 21, COL[lane], bold=True)
                mid, high = [estimate(runs, key, lane, q) for q in ("p50", "p99")]
                start, end = x+6+mid/peak*286, x+6+high/peak*286
                f.rect(x+6, yy-7, start-x-6, 14, COL[lane], 3)
                f.line(start, yy, end, yy, COL[lane], 2.5)
                f.dot(end, yy, COL[lane], 6.5)
                for xx, val, color in ((379, mid, DIM), (477, high, TEXT)):
                    f.txt(x+xx, yy+7, f"{val:,.0f}", 19, color, "end", mono=True)
    f.foot("Bars end at p50. Dots mark p99 on a common scale. Each estimate uses 12 processes with 65,536 timed calls per process.")
    return f.finish()


def locality(runs, ver, host):
    f = panel(2, 857, "What does a larger working set cost?",
              "Wide keys divided by hot keys   /   same messages and ordering   /   above 1 means more time", host)
    for i, cc in enumerate(CC):
        x = 249 + 519*i
        f.rect(x, 179, 508, 43, CARD, 6)
        f.txt(x+254, 208, ver[cc], 22, TEXT, "middle", bold=True)
        for j, head in enumerate(("Fold p50", "Fold p99", "State p50", "State p99")):
            f.txt(x+62+128*j, 255, head, 18, TEXT, "middle", bold=True)
    for i, case in enumerate(TRAFFIC):
        y = 289 + 167*i
        f.txt(44, y, TRAFFIC[case].upper(), 17, BLUE, bold=True)
        size = REFS[case+"-wide"]["touched"] / 16
        f.txt(249, y, f"4 KiB  →  {size:,.0f} KiB of active rows", 17, DIM)
        for j, l in enumerate(LANES):
            yy = y+10+32*j
            f.txt(44, yy+22, LABEL[l], 19, TEXT, bold=True)
            for col, cc in enumerate(CC):
                for z, (sink, q) in enumerate(product(lab.SINKS, ("p50", "p99"))):
                    v = paired(runs, cell(cc, case, "wide", sink), l, l, q,
                               other=cell(cc, case, "hot", sink))["median"]
                    x = 249+519*col+128*z
                    f.rect(x, yy, 124, 29, heat(v), 4)
                    f.txt(x+62, yy+21, f"{v:.3f}×", 18, TEXT, "middle", mono=True)
    f.foot("State writes a 64-byte row by stock locate. Fold consumes the same fields without indexing state. All calls contain 64 frames.")
    return f.finish()


def pressure(runs, ver, host):
    f = panel(3, 745, "The first call after competing memory traffic",
              "Dense activity   /   64 frames per call   /   p99 in ns   /   sweep time outside the clock", host)
    f.key(265, 201, "First burst", GOLD)
    f.key(523, 201, "Second burst", GREEN)
    f.key(803, 201, "Remaining bursts", BLUE)
    for i, loc in enumerate(tapes.LOCALITIES):
        x = 252+518*i
        f.rect(x, 226, 502, 46, CARD, 6)
        f.txt(x+251, 256, ("Hot keys", "Wide keys")[i], 22, TEXT, "middle", bold=True)
        peak = max(estimate(runs, cell(cc, "dense", loc), l, "p99", pop)
                   for cc, l, pop in product(CC, LANES, ("first", "next", "rest")))
        for j, cc in enumerate(CC):
            key = cell(cc, "dense", loc)
            y = 303 + 182*j
            if i == 0:
                f.txt(44, y, ver[cc], 18, BLUE, bold=True)
            for k, h in enumerate(("First", "2nd", "Rest")):
                f.txt(x+313+88*k, y, h, 17, DIM, "end")
            for z, l in enumerate(LANES):
                yy = y + 28+36*z
                if i == 0:
                    f.txt(44, yy+6, LABEL[l], 20, TEXT, bold=True)
                for k, (pop, color) in enumerate(zip(("first", "next", "rest"), (GOLD, GREEN, BLUE))):
                    v = estimate(runs, key, l, "p99", pop)
                    xp, yp = x+3+212*v/peak, yy+9*(k-1)
                    f.line(x+3, yp, xp, yp, color, 2)
                    f.dot(xp, yp, color, 5)
                    f.txt(x+313+88*k, yy+7, f"{v:,.0f}", 18, color, "end", mono=True)
    f.foot("One sweep reads a word per line of a separate 2 MiB buffer. Each panel starts at zero. Neither panel counts cache misses.")
    return f.finish()


def sizes(runs, ver, host):
    f = panel(4, 814, "Where does the fast path end?",
              "Dense activity   /   Fused on wide keys   /   complete calls at three buffer sizes", host)
    f.key(295, 198, "Fast prefix", GREEN)
    f.key(542, 198, "Checked fallback", GOLD)
    for j, width in enumerate(WIDTHS):
        y = 241+48*j
        share = REFS["dense-wide"]["shape"][str(width)]["fast_frames"]/tapes.FRAMES
        f.txt(44, y+8, f"{width} frames", 22, TEXT, bold=True)
        f.rect(295, y-11, 777, 22, GOLD, 4)
        f.rect(295, y-11, 777*share, 22, GREEN, 4)
        f.txt(1266, y+8, f"{share:.2%} fast", 20, TEXT, "end", mono=True)
    f.line(44, 380, 1276, 380)
    for col, h in ((44, "Compiler"), (234, "Frames"), (416, "p50 ns"), (586, "p99 ns"),
                   (752, "p99.9 ns"), (949, "Plain ns/frame"), (1165, "vs peer")):
        f.txt(col, 422, h, 19, DIM, bold=True)
    for j, (cc, width) in enumerate(product(CC, WIDTHS)):
        k = cell(cc, "dense", "wide", width=width)
        y = 464+44*j+(16 if j>=3 else 0)
        if j%3 == 0:
            f.txt(44, y, ver[cc], 21, BLUE, bold=True)
        f.txt(282, y, width, 20, TEXT, "end", mono=True)
        for x, metric in zip((493, 659, 843, 1078), ("p50", "p99", "p999", "plain")):
            v = estimate(runs, k, "fused", metric)
            f.txt(x, y, f"{v:.2f}" if metric == "plain" else f"{v:,.0f}", 20, TEXT, "end", mono=True)
        ratio = paired(runs, k, "fused", "book")["median"]
        f.txt(1257, y, f"{ratio:.3f}×", 20, GREEN if ratio<1 else GOLD, "end", mono=True)
    f.foot("Plain measures whole passes without per-call clocks. The final column compares p99 with itch-book at the same width.")
    return f.finish()


def queue(runs, ver, host):
    f = panel(5, 752, "Does prefetching the next state row help?",
              "Fused decoder   /   64-frame bursts   /   p99 divided by direct updates   /   lower is better", host)
    for j, cc in enumerate(CC):
        x = 273+j*505
        f.rect(x, 185, 487, 46, CARD, 7)
        f.txt(x+244, 216, ver[cc], 21, TEXT, "middle", bold=True)
        for i, head in enumerate(("Queue 8", "Hint 8", "Hint 16")):
            f.txt(x+80+i*164, 275, head, 20, DIM, "middle", bold=True)
        for i, (case, loc) in enumerate((("dense","wide"), ("dense","hot"), ("mixed","wide"), ("sparse","wide"))):
            y = 298+i*80
            if j == 0:
                f.txt(44, y+29, TRAFFIC[case], 22, TEXT, bold=True)
                f.txt(44, y+54, loc.title()+" keys", 19, DIM)
            for n, path in enumerate(("queue8", "hint8", "hint16")):
                r = paired(runs, cell(cc, case, loc), path, "direct")
                pos = x+n*164
                f.rect(pos, y, 158, 70, heat(r["median"]), 6)
                f.txt(pos+79, y+31, f'{r["median"]:.3f}×', 22, TEXT, "middle", mono=True)
                f.txt(pos+79, y+55, f'{r["wins"]}/12 faster', 16, TEXT, "middle")
    f.txt(44, 647, "Each queue delays the state write by up to 8 or 16 callbacks. Every pending update finishes inside the clock.", 20, BLUE)
    f.foot("Queue 8 issues no prefetch. Compare it with Hint 8 to separate early memory requests from the cost of queueing.")
    return f.finish()


def screens(lines, runs):
    lines += ["## Primary comparisons and replications", "",
              "Fused p99 divided by itch-book on dense activity or Run + SSSE3 on sparse activity, 64 frames per call. "
              "Clang with wide keys is primary. Each session pairs four processes in log space. "
              "The final ratio is the median of those three ratios. [Rules](PROTOCOL.md).", "",
              "| Compiler | Keys | Selected | Control | A | B | C | Median | Lower | Tied | Result |",
              "|---|---|---:|---|---:|---:|---:|---:|---:|---:|---|"]
    for cc, loc, case in product(CC, ("wide", "hot"), ("dense", "sparse")):
        base, rule = ("book", "lead") if case == "dense" else ("run_simd", "within")
        r = paired(runs, cell(cc, case, loc), "fused", base)
        vals = " | ".join(f"{v:.4f}×" for v in [*r["ratios"], r["median"]])
        lines.append(f'| {cc} | {loc} | {TRAFFIC[case].split()[0]} | {LABEL[base]} | {vals} | '
                     f'{r["wins"]}/12 | {r["ties"]} | {"Pass" if r[rule] else "Miss"} |')
    lines.append("")


def tables(runs, extra):
    lines = ["# Burst service times", "", "[Findings](README.md) · [Methods](PROTOCOL.md) · "
             "[Raw primary histograms](measurements.zip) · [Update experiment](lookahead.zip)", "",
             "Each percentile is the median of three session medians of four process percentiles, in **ns per call**. "
             "The maximum is the worst individual burst. Plain is the median whole-pass cost **per input frame** in ns. "
             "Clock cost stays in every instrumented result. Directly dividing displayed medians can give a different ratio.", ""]
    screens(lines, runs)
    for cc, sink in product(CC, lab.SINKS):
        lines += [f"## {'GCC' if cc == 'gcc' else 'Clang'} · {sink}", "",
                  "| Input | Frames | Path | p50 | p90 | p99 | p99.9 | Max | Plain |",
                  "|---|---:|---|---:|---:|---:|---:|---:|---:|"]
        for c, tape, s, w in lab.CELLS:
            if (c, s) != (cc, sink):
                continue
            k = lab.key((cc, tape, sink, w))
            for l in LANES:
                vals = " | ".join(f"{estimate(runs, k, l, m):,.1f}" for m in QUANTILES)
                lines.append(f'| {tape} | {w} | {LABEL[l]} | {vals} | {estimate(runs,k,l,"plain"):.3f} |')
        lines.append("")
    for title, case, pops in (("After a sweep", "dense", ("first","next","rest")),
                              ("Callback presence", "sparse", ("with","without"))):
        lines += ["## "+title, "", "64-frame activity calls. Counts are per process.", "",
                  "| Compiler | Keys | Path | Population | Bursts | p50 | p99 |",
                  "|---|---|---|---|---:|---:|---:|"]
        for cc, loc, lane, pop in product(CC, tapes.LOCALITIES, LANES, pops):
            k = cell(cc, case, loc)
            n = samples(k, pop)
            vals = " | ".join(f"{estimate(runs,k,lane,m,pop):,.1f}" for m in ("p50","p99"))
            lines.append(f"| {cc} | {loc} | {LABEL[lane]} | {POP[pop]} | {n:,} | {vals} |")
        lines.append("")
    lines += ["## Measurement diagnostics", "",
              "Medians across all processes per session except for counts, worst calibration spread and the range of timer grids. "
              "Overhead is the ratio of instrumented to plain whole-pass time, using the same sequence of replay calls.", "",
              "| Session | Processes | Clock p50 ns | Clock p99 ns | Overhead | Grid ticks | Worst calibration spread | "
              "Processes with an involuntary switch | Minor faults |",
              "|---|---:|---:|---:|---:|---|---:|---:|---:|"]
    for label, run in zip("ABC", runs, strict=True):
        recs = [v for group in run.values() for vs in group.values() for v in vs]
        grid = [v["grid"] for v in recs]
        clocks = [median(value(v, m, "clock") for v in recs) for m in ("p50","p99")]
        lines.append(f'| {label} | {len(recs)} | {clocks[0]:.1f} | {clocks[1]:.1f} | '
                     f'{median(v["instrumented"]/v["plain"] for v in recs):.3f}× | {min(grid)}–{max(grid)} | '
                     f'{max(v["drift"] for v in recs):.2%} | {sum(any(v["context"]) for v in recs)} | '
                     f'{sum(sum(v["faults"]) for v in recs)} |')
    lines.append("")
    if extra:
        lines += ["## Deferred updates", "",
                  "Separate Fused activity experiment. Ratios use the direct callback in this collection. "
                  "Queue 8 postpones updates without a hint. Hint 8 and Hint 16 prefetch rows before queueing. "
                  "The bracket includes the final drain.", "",
                  "| Compiler | Input | Callback | p50 | p99 | p99.9 | Plain | p99 ratios A / B / C | Median | Lower |",
                  "|---|---|---|---:|---:|---:|---:|---|---:|---:|"]
        for k in extra[0]:
            cc, tape, *_ = k.split("/")
            for policy in ("direct","queue8","hint8","hint16"):
                r = paired(extra, k, policy, "direct")
                vals = " | ".join(f"{estimate(extra,k,policy,m):,.1f}" for m in ("p50","p99","p999"))
                ratios = " / ".join(f"{v:.3f}" for v in r["ratios"])
                lines.append(f'| {cc} | {tape} | {policy} | {vals} | {estimate(extra,k,policy,"plain"):.3f} | '
                             f'{ratios} | {r["median"]:.3f}× | {r["wins"] if policy!="direct" else "—"} |')
        lines.append("")
    return "\n".join(lines)


def samples(k, pop):
    _, tape, _, width = k.split("/")
    n = tapes.FRAMES // int(width)
    skipped = REFS[tape]["shape"][width]["no_callbacks"]
    return {"first": n, "next": n-1, "rest": n*(PASSES-2)+1, "with": (n-skipped)*PASSES,
            "without": skipped*PASSES}.get(pop, n*PASSES)


def exports(out, runs, prefix):
    with (out/(prefix+"-processes.csv")).open("w", newline="") as handle:
        table = csv.writer(handle)
        table.writerow(["session","block","compiler","input","sink","width","path","population",
                        "calls",*[m+"_ns" for m in QUANTILES],"plain_ns_frame","instrumented_ns_frame",
                        "clock_ticks_ns","calibration_spread","switches","minor_faults"])
        for i, s in enumerate(runs, 1):
            for key, by_lane in s.items():
                for lane, group in by_lane.items():
                    for j, rec in enumerate(group, 1):
                        for pop in rec["ticks"]:
                            table.writerow([i,j,*key.split("/"),lane,pop,samples(key,pop),
                                            *(value(rec,m,pop) for m in QUANTILES),rec["plain"],
                                            rec["instrumented"],rec["scale"],rec["drift"],
                                            sum(rec["context"]),sum(rec["faults"])])
    with (out/(prefix+"-pairs.csv")).open("w", newline="") as handle:
        table = csv.writer(handle)
        table.writerow(["compiler","input","sink","width","candidate","control","population","metric",
                        "session_a","session_b","session_c","median_ratio","lower","tied"])
        for k, by_lane in runs[0].items():
            for lane, base in product(by_lane, repeat=2):
                if lane == base:
                    continue
                for pop in by_lane[lane][0]["ticks"]:
                    for metric in ("p50","p90","p99","p999"):
                        r = paired(runs,k,lane,base,metric,pop)
                        table.writerow([*k.split("/"),lane,base,pop,metric,*r["ratios"],r["median"],r["wins"],r["ties"]])


def main(archive, fifo, out):
    plan, summary = lab.verify(archive)
    runs = summary["runs"]
    ver = {}
    for cc in CC:
        desc = plan["build"]["tools"][cc]["version"]
        versions = re.findall(r"\b(\d+\.\d+)(?:\.\d+)?\b", desc)
        ver[cc] = ("Clang" if cc == "clang" else "GCC")+(" "+versions[-1] if versions else "")
    host = plan["sessions"][0]["host"]
    figures = {func.__name__: func(runs, ver, host) for func in (overview, locality, pressure, sizes)}
    extra = None
    if fifo or archive.resolve() == lab.ARCHIVE.resolve():
        import lookahead
        extra = lookahead.verify(fifo or lookahead.STUDY, archive, plan["build"])
        figures["queue"] = queue(extra, ver, host)
    text = tables(runs, extra)
    if not out:
        check((HERE/"RESULTS.md").read_text() == text, "Tables changed")
        for name, svg in figures.items():
            check((HERE/"figures"/(name+".svg")).read_text() == svg, f"Chart changed {name}")
    else:
        out.mkdir(parents=True, exist_ok=True)
        (out/"RESULTS.md").write_text(text)
        for name, svg in figures.items():
            (out/(name+".svg")).write_text(svg)
        exports(out, runs, "primary")
        if extra:
            exports(out, extra, "queue")
        data = dict(main=runs, extra=extra, refs=REFS, ver=ver, pop=POP, lanes=LABEL,
                    metrics=METRIC, host=host["model"], revision=plan["revision"],
                    cpus=[s["host"]["cpu"] for s in plan["sessions"]])
        payload = json.dumps(data, separators=(",",":"),allow_nan=False).replace("<","\\u003c")
        template = (HERE/"view.html.in").read_text()
        gallery = "".join(f'<figure data-chart="{k}">{v}</figure>' for k,v in figures.items())
        (out/"FeedForge-Latency.html").write_text(template.replace("@@charts@@",gallery).replace("@@data@@",payload))
    print("Verified", sum(len(v) for r in runs for group in r.values() for v in group.values()),
          "primary processes and",len(figures),"figures")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=lab.ARCHIVE)
    parser.add_argument("--fifo", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    main(args.archive, args.fifo, args.out)
