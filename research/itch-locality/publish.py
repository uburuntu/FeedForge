"""Rebuild tables, diagrams, CSV files and an offline locality explorer."""

import argparse
import csv
import json
import math
import re
import sys
from itertools import product
from pathlib import Path
from statistics import median

import experiment as lab
import recheck
from experiment import HERE, ARCHIVE, CC, LANES, CELLS, SIZE, QUANTILES, PASSES, streams
from experiment import paired, estimate, value, check, n

sys.path.insert(0, str(lab.prior.PERF))
from report import Chart, CARD, RULE, TEXT, DIM, GREEN, BLUE, GOLD, NAVY

LABEL = dict(
    direct="Direct",
    hint16="Hint 16",
    stage="Stage",
    sample="Sample",
    batch="Batch",
    guard="Guard",
    run_simd="Run + SSSE3",
    book="itch-book",
)
STREAM = dict(
    hot="Fixed hot",
    wide="Fixed wide",
    rotate="Rotating hot",
    slow="Slow switches",
    fast="Fast switches",
    skew="Skewed",
    mixed="50% selected",
    sparse="2.62% selected",
)
POP = dict(
    windows="All calls",
    all_hot="All hot",
    all_wide="All wide",
    enter_hot="First hot",
    enter_wide="First wide",
    hot="Other hot",
    wide="Other wide",
    clock="Empty clock",
)
METRICS = dict(p50="p50", p90="p90", p99="p99", p999="p99.9", max="Maximum")
COLOR = dict(
    direct=DIM,
    hint16=GOLD,
    stage=BLUE,
    sample="#ef97bb",
    batch="#c7a5ff",
    guard=GREEN,
    run_simd=BLUE,
    book=GOLD,
)


LABEL.update(five="Five", retain="Retain")
COLOR.update(five=BLUE, retain=GOLD)


def panel(num, height, title, subtitle, host):
    chart = Chart(num, height, title, subtitle)
    tag = "LINUX   /   x86-64" + ("   /   VM" if host["hypervisor"] else "")
    chart.items = [
        s.replace("LINUX   /   x86-64   /   KVM", tag).replace(
            f"EXPERIMENT   0{num}", f"LOCALITY   /   0{num}"
        )
        for s in chart.items
    ]
    return chart


def heat(ratio):
    strength = min(abs(math.log(ratio)) / 0.45, 1) ** 0.7
    target = (5, 103, 89) if ratio < 1 else (143, 69, 31)
    return "#" + "".join(f"{round(x + (y - x) * strength):02x}" for x, y in zip((30, 50, 72), target))


def counts(case):
    parts = lab.parts(case)
    return dict(
        windows=SIZE,
        clock=SIZE,
        **parts,
        **{
            "all_" + k: v + parts.get("enter_" + k, 0) for k, v in parts.items() if k in ("hot", "wide")
        },
    )


def routes(refs):
    result = {}
    for case, ref in refs.items():
        parts = n.groups(case)
        result[case] = {}
        for policy, code in ref["routes"].items():
            bits = bytes.fromhex(code)
            period = next((i for i in range(1, len(parts)) if parts[i] >= 2), len(parts))
            series = {key: [0] * period for key in ("hot", "wide") if key in counts(case)}
            totals = {key: [0] * period for key in series}
            hits = {key: 0 for key in counts(case) if key != "clock"}
            for i in range(SIZE):
                tag = n.PARTS[parts[i % len(parts)]]
                phase = tag.removeprefix("enter_")
                j = i % period
                bit = (bits[i // 8] >> (7 - i % 8)) & 1
                hits["windows"] += bit
                hits[tag] += bit
                hits["all_" + phase] += bit
                series[phase][j] += bit
                totals[phase][j] += 1
            result[case][policy] = dict(
                hits=hits, by_age={k: [u / v for u, v in zip(series[k], totals[k])] for k in series}
            )
    return result


def overview(runs, ver, host):
    f = panel(
        1,
        839,
        "When should the callback prefetch?",
        "64 frames per call   /   paired p99 time relative to direct updates   /   lower is better",
        host,
    )
    lanes = ("hint16", "stage", "guard")
    for col, cc in enumerate(CC):
        x = 259 + 512 * col
        f.rect(x, 183, 503, 50, CARD, 8)
        f.txt(x + 251, 216, ver[cc], 22, TEXT, "middle", bold=True)
        for i, lane in enumerate(lanes):
            f.txt(x + 83 + 169 * i, 269, LABEL[lane], 21, COLOR[lane], "middle", bold=True)
        for i, case in enumerate(streams.CASES):
            y = 286 + 55 * i + (10 if i >= 3 else 0) + (10 if i >= 6 else 0)
            if not col:
                f.txt(44, y + 32, STREAM[case], 21, TEXT, bold=True)
            for j, lane in enumerate(lanes):
                r = paired(runs, cc + "/" + case, lane, "direct")["median"]
                pos = x + 169 * j
                f.rect(pos, y, 164, 49, heat(r), 5)
                f.txt(pos + 82, y + 32, f"{r:.3f}×", 22, TEXT, "middle", mono=True)
    f.foot(
        "Teal means less time than Direct. Amber means more. Hint 16 and Stage always prefetch. Guard switches between Stage and Direct."
    )
    return f.finish()


def phases(runs, ver, host):
    f = panel(
        2,
        882,
        "What does the full-stream p99 hide?",
        "Guard divided by the reference in each phase   /   24 matched pairs per value",
        host,
    )
    for i, cc in enumerate(CC):
        x = 241 + i * 524
        f.rect(x, 180, 513, 48, CARD, 7)
        f.txt(x + 256, 212, ver[cc], 22, TEXT, "middle", bold=True)
        for j, (ref, pop, title) in enumerate(
            (("direct", "all_hot", "Hot / Direct"), ("hint16", "all_wide", "Wide / Hint 16"))
        ):
            pos = x + 259 * j
            f.txt(pos + 126, 266, title, 21, DIM, "middle", bold=True)
            for h, case in enumerate(streams.CASES[3:]):
                k = cc + "/" + case
                y = 288 + 100 * h
                if not i and not j:
                    f.txt(44, y + 36, STREAM[case], 20, TEXT, bold=True)
                    f.txt(
                        44,
                        y + 65,
                        {
                            "slow": "128 calls",
                            "fast": "4 calls",
                            "skew": "64 calls",
                            "mixed": "128 calls",
                            "sparse": "128 calls",
                        }[case],
                        18,
                        DIM,
                    )
                r = paired(runs, k, "guard", ref, pop=pop)
                f.rect(pos, y, 252, 92, heat(r["median"]), 7)
                f.txt(pos + 126, y + 37, f"{r['median']:.3f}×", 25, TEXT, "middle", mono=True)
                f.txt(
                    pos + 126, y + 69, f"{r['wins']} lower   /   {r['ties']} tied", 18, TEXT, "middle"
                )
    f.foot(
        "The first call of every phase is included. A ratio near 1 across sessions can still miss the 1.05× limit in an individual session."
    )
    return f.finish()


def learning(route, host):
    f = panel(
        3,
        850,
        "How quickly does the policy change course?",
        "Share of calls that defer writes at each position after a switch   /   same routing under both compilers",
        host,
    )
    for j, (key, title) in enumerate((("hot", "Entering hot"), ("wide", "Entering wide"))):
        x = 232 + j * 544
        f.txt(x + 245, 210, title, 24, TEXT, "middle", bold=True)
        for i, case in enumerate(("slow", "fast", "skew")):
            y = 258 + 178 * i
            if not j:
                f.txt(44, y + 29, STREAM[case], 21, TEXT, bold=True)
                f.txt(
                    44,
                    y + 61,
                    {"slow": "128 calls", "fast": "4 calls", "skew": "64 calls"}[case],
                    18,
                    DIM,
                )
            limit = min(16, len(route[case]["guard"]["by_age"][key]))
            for z in (0, 0.5, 1):
                f.line(x, y + 100 * z, x + 468, y + 100 * z, RULE, 1.5)
                f.txt(x - 12, y + 100 * z + 6, f"{round((1 - z) * 100)}%", 16, DIM, "end")
            for p, color in (("sample", GOLD), ("guard", GREEN)):
                values = route[case][p]["by_age"][key][:limit]
                pts = [(x + 468 * t / (limit - 1), y + (1 - v) * 100) for t, v in enumerate(values)]
                f.path(pts, color, 3.7)
                for t, (dx, dy) in enumerate(pts):
                    f.dot(dx, dy, color, 5)
                    if p == "guard" and (limit == 4 or t + 1 in [1, 4, 8, 12, 16]):
                        f.txt(dx, y + 130, str(t + 1), 17, DIM, "middle")
    f.key(410, 773, "Sample and Batch", GOLD)
    f.key(714, 773, "Guard", GREEN)
    f.foot(
        "Call 1 starts the new regime. Long phases show the first 16 calls. Rates count actual routing decisions, independent of timings."
    )
    return f.finish()


def cost(runs, ver, host):
    f = panel(
        4,
        870,
        "Does faster p99 also improve throughput?",
        "Guard divided by Direct   /   median paired ratio   /   lower is better",
        host,
    )
    for i, cc in enumerate(CC):
        x = 228 + i * 530
        f.rect(x, 184, 516, 48, CARD, 6)
        f.txt(x + 258, 216, ver[cc], 22, TEXT, "middle", bold=True)
        for j, m in enumerate(("plain", "p50", "p99")):
            f.txt(
                x + 85 + j * 174,
                270,
                {"plain": "Whole pass", "p50": "Burst p50", "p99": "Burst p99"}[m],
                20,
                DIM,
                "middle",
                bold=True,
            )
            for h, case in enumerate(streams.CASES):
                y = 288 + 62 * h
                if not i and not j:
                    f.txt(44, y + 35, STREAM[case], 20, TEXT, bold=True)
                r = paired(runs, cc + "/" + case, "guard", "direct", m)["median"]
                f.rect(x + j * 174, y, 168, 55, heat(r), 5)
                f.txt(x + 84 + j * 174, y + 35, f"{r:.3f}×", 22, TEXT, "middle", mono=True)
    f.foot(
        "Whole passes include decisions, checks and drains with no per-call clocks. The other columns retain the full clock cost."
    )
    return f.finish()


def guardrails(runs, ver, host):
    f = panel(
        5,
        766,
        "Can Guard stay within the limit every time?",
        "Paired p99 ratio in each pinned session   /   Guard divided by the stated control",
        host,
    )
    for i, cc in enumerate(CC):
        x = 382 + i * 457
        f.rect(x, 183, 435, 52, CARD, 7)
        f.txt(x + 217, 217, ver[cc], 22, TEXT, "middle", bold=True)
        for j, s in enumerate("ABC"):
            f.txt(x + 71 + 146 * j, 269, s, 20, DIM, "middle", bold=True)
        rows = [
            ("hot", "windows", "direct", "Fixed hot"),
            ("rotate", "windows", "direct", "Rotating hot"),
            ("wide", "windows", "direct", "Fixed wide"),
            ("wide", "windows", "hint16", "Fixed wide"),
            ("slow", "all_hot", "direct", "Slow · hot"),
            ("slow", "all_wide", "hint16", "Slow · wide"),
            ("fast", "all_hot", "direct", "Fast · hot"),
            ("fast", "all_wide", "hint16", "Fast · wide"),
        ]
        for h, (case, pop, ref, title) in enumerate(rows):
            y = 287 + 49 * h
            limit = 0.95 if h == 2 else 1.05
            if not i:
                f.txt(44, y + 29, title, 20, TEXT, bold=True)
                f.txt(354, y + 29, "vs " + LABEL[ref], 19, DIM, "end")
            for j, r in enumerate(paired(runs, cc + "/" + case, "guard", ref, pop=pop)["ratios"]):
                pos = x + 146 * j
                f.rect(pos, y, 141, 44, "#0b554e" if r <= limit else "#834524", 5)
                f.txt(pos + 70, y + 29, f"{r:.3f}×", 20, TEXT, "middle", mono=True)
    f.foot(
        "Amber exceeds 1.05×, or 0.95× for fixed wide vs Direct. Full decisions also check wide wins and the p99 of each switching stream."
    )
    return f.finish()


def tables(runs, tests, route):
    lines = [
        "# Adaptive prefetch measurements",
        "",
        "[Study](README.md) · [Decision rules](PROTOCOL.md) · [Streams](STREAMS.md) · [Archive](measurements.zip)",
        "",
        "Each session ratio summarizes eight process pairs. Lower is better. "
        "A pass requires the stated limits in all three sessions. Mixed, skewed and sparse streams are diagnostics. "
        "The hot and wide populations include the entry call.",
        "",
        "## Decisions",
        "",
        "| Compiler | Input | Guard / Direct | Guard / Hint 16 | Hot / Direct | Wide / Hint 16 | Result |",
        "|---|---|---|---|---|---|---|",
    ]
    for cc, case in CELLS:
        t = tests[cc + "/" + case]
        values = [
            " · ".join(f"{r:.3f}" for r in t[k]["ratios"]) if k in t else "—"
            for k in ("direct", "hint16", "hot", "wide")
        ]
        lines.append(
            f"| {cc} | {STREAM[case]} | {' | '.join(values)} | {'Pass' if t['pass'] else 'Miss'} |"
        )
    lines += [
        "",
        "## Routing",
        "",
        "Percent of calls using deferred writes. Sample and Batch make identical choices. A dash means no such calls.",
        "",
        "| Input | Policy | All | Hot | Wide | First hot | First wide |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for case, policy in product(streams.CASES, ("sample", "guard")):
        hits = route[case][policy]["hits"]
        sizes = counts(case)
        vals = [
            f"{hits[p] / sizes[p]:.2%}" if p in sizes else "—"
            for p in ("windows", "all_hot", "all_wide", "enter_hot", "enter_wide")
        ]
        lines.append(f"| {STREAM[case]} | {LABEL[policy]} | {' | '.join(vals)} |")
    lines += [
        "",
        "## All calls",
        "",
        "Median of session medians in ns per call. Max is the single worst call. Plain is whole-pass ns per frame. "
        "The last two columns compare paired p99 with Direct, including the count of lower and equal times out of 24.",
        "",
    ]
    for cc in CC:
        lines += [
            "### " + ("Clang" if cc == "clang" else "GCC"),
            "",
            "| Stream | Path | p50 | p90 | p99 | p99.9 | Max | Plain | Ratio | Lower / tied |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---|",
        ]
        for case, lane in product(streams.CASES, LANES):
            k = cc + "/" + case
            times = " | ".join(f"{estimate(runs, k, lane, q):,.1f}" for q in QUANTILES)
            r = paired(runs, k, lane, "direct")
            wins = f"{r['wins']} / {r['ties']}" if lane != "direct" else "—"
            lines.append(
                f"| {STREAM[case]} | {LABEL[lane]} | {times} | {estimate(runs, k, lane, 'plain'):.3f} | "
                f"{r['median']:.3f}× | {wins} |"
            )
        lines.append("")
    lines += [
        "## Transitions",
        "",
        "Guard versus direct writes for hot phases and Hint 16 for wide phases. All times are ns per 64 frames. "
        "The first call is also included in the complete phase. Counts are per process.",
        "",
        "| Compiler | Stream | Phase | Entries | First p50 | First p90 | First p90 ratio | Rest p99 | Full p99 | Full p99 ratio |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for cc, case in CELLS:
        for phase, base in (("hot", "direct"), ("wide", "hint16")):
            first, allp, k = "enter_" + phase, "all_" + phase, cc + "/" + case
            if first not in counts(case):
                continue
            a, b = [estimate(runs, k, "guard", m, first) for m in ("p50", "p90")]
            rr = paired(runs, k, "guard", base, "p90", first)["median"]
            c, d = [estimate(runs, k, "guard", "p99", p) for p in (phase, allp)]
            r = paired(runs, k, "guard", base, pop=allp)["median"]
            lines.append(
                f"| {cc} | {STREAM[case]} | {phase} | {counts(case)[first]:,} | {a:,.1f} | {b:,.1f} | "
                f"{rr:.3f}× | {c:,.1f} | {d:,.1f} | {r:.3f}× |"
            )
    lines += [
        "",
        "## Clock checks",
        "",
        "Median empty bracket and median ratio of instrumented to plain pass time. Switches counts processes "
        "with any involuntary switch. Spread is the largest relative calibration range.",
        "",
        "| Session | Processes | Empty p50 ns | Empty p99 ns | Instrumented / plain | Switches | Minor faults | Spread |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, session in zip("ABC", runs):
        vals = [v for cell in session.values() for group in cell.values() for v in group]
        a, b = [median(value(v, m, "clock") for v in vals) for m in ("p50", "p99")]
        lines.append(
            f"| {name} | {len(vals)} | {a:.1f} | {b:.1f} | "
            f"{median(v['instrumented'] / v['plain'] for v in vals):.3f}× | "
            f"{sum(v['context'] > 0 for v in vals)} | {sum(v['faults'] for v in vals)} | "
            f"{max(v['drift'] for v in vals):.2%} |"
        )
    return "\n".join(lines) + "\n"


def exports(out, runs, route, cells=CELLS, lanes=LANES):
    out.mkdir(exist_ok=True)
    with (out / "processes.csv").open("w", newline="") as f:
        t = csv.writer(f)
        t.writerow(
            [
                "session",
                "block",
                "compiler",
                "stream",
                "path",
                "population",
                "calls",
                *(k + "_ns" for k in METRICS),
                "plain_ns_frame",
                "instrumented_ns_frame",
                "ticks_ns",
                "spread",
                "switches",
                "minor_faults",
            ]
        )
        for i, session in enumerate(runs, 1):
            for key, cell in session.items():
                cc, case = key.split("/")
                sizes = counts(case)
                for lane, group in cell.items():
                    for j, v in enumerate(group, 1):
                        for p in v["ticks"]:
                            t.writerow(
                                [
                                    i,
                                    j,
                                    cc,
                                    case,
                                    lane,
                                    p,
                                    sizes[p],
                                    *(value(v, m, p) for m in METRICS),
                                    *(
                                        v[k]
                                        for k in (
                                            "plain",
                                            "instrumented",
                                            "scale",
                                            "drift",
                                            "context",
                                            "faults",
                                        )
                                    ),
                                ]
                            )
    with (out / "comparisons.csv").open("w", newline="") as f:
        t = csv.writer(f)
        t.writerow(
            [
                "compiler",
                "stream",
                "candidate",
                "control",
                "population",
                "metric",
                "A",
                "B",
                "C",
                "ratio",
                "lower",
                "ties",
            ]
        )
        for cc, case in cells:
            for lane, base in product(lanes, lanes):
                if lane == base:
                    continue
                for p in counts(case):
                    if p == "clock":
                        continue
                    for m in (
                        ("p99", "p90", "p50", "plain") if p == "windows" else ("p99", "p90", "p50")
                    ):
                        r = paired(runs, cc + "/" + case, lane, base, m, p)
                        t.writerow(
                            [
                                cc,
                                case,
                                lane,
                                base,
                                p,
                                m,
                                *r["ratios"],
                                r["median"],
                                r["wins"],
                                r["ties"],
                            ]
                        )
    with (out / "routes.csv").open("w", newline="") as f:
        t = csv.writer(f)
        t.writerow(["stream", "classifier", "regime", "call_in_phase", "fraction_deferred"])
        for case, data in route.items():
            for policy, row in data.items():
                for phase, rates in row["by_age"].items():
                    for j, rate in enumerate(rates, 1):
                        t.writerow([case, policy, phase, j, rate])


def gate(runs, key, lane):
    case = key.split("/")[1]
    d = paired(runs, key, lane, "direct")
    h = paired(runs, key, lane, "hint16")
    if case == "wide":
        return max(d["ratios"]) <= 0.95 and h["within"] and d["wins"] >= 12
    if case in ("rotate", "hot"):
        return d["within"]
    return (
        d["within"]
        and paired(runs, key, lane, "direct", pop="all_hot")["within"]
        and paired(runs, key, lane, "hint16", pop="all_wide")["within"]
    )


def retention(runs, route, ver, host):
    f = panel(
        6,
        794,
        "Can the policy recognize returning hot keys?",
        "Four calls per phase   /   fresh trials   /   paired p99 in each phase includes the first call",
        host,
    )
    for j, cc in enumerate(CC):
        x = 380 + j * 459
        f.rect(x, 177, 439, 50, CARD, 6)
        f.txt(x + 219, 210, ver[cc], 22, TEXT, "middle", bold=True)
        for z, title in enumerate(("Hot / Direct", "Wide / Hint 16")):
            f.txt(x + 109 + 222 * z, 265, title, 20, DIM, "middle", bold=True)
        for i, l in enumerate(("guard", "five", "retain")):
            y = 289 + 72 * i
            if not j:
                f.txt(44, y + 23, LABEL[l], 23, COLOR[l], bold=True)
                f.txt(
                    44,
                    y + 49,
                    {
                        "guard": "2 of 3 hits",
                        "five": "2 of 5 hits",
                        "retain": "2 of 5 + recurring keys",
                    }[l],
                    18,
                    DIM,
                )
            for z, (tag, base) in enumerate((("hot", "direct"), ("wide", "hint16"))):
                r = paired(runs, cc + "/fast", l, base, pop="all_" + tag)["median"]
                f.rect(x + 222 * z, y, 217, 64, heat(r), 6)
                f.txt(x + 108 + 222 * z, y + 40, f"{r:.3f}×", 24, TEXT, "middle", mono=True)
    f.line(44, 525, 1276, 525)
    f.txt(44, 567, "Hot calls sent to Stage", 23, TEXT, bold=True)
    f.txt(44, 598, "Lower means fewer", 19, DIM)
    f.txt(44, 624, "unnecessary prefetches", 19, DIM)
    vals = [
        route["fast"][l]["hits"]["all_hot"] / counts("fast")["all_hot"]
        for l in ("guard", "five", "retain")
    ]
    for i, (l, v) in enumerate(zip(("guard", "five", "retain"), vals)):
        y = 563 + 53 * i
        f.txt(380, y + 7, LABEL[l], 20, COLOR[l], bold=True)
        f.rect(493, y - 9, 616, 19, CARD, 4)
        f.rect(493, y - 9, 616 * v / max(*vals, 0.01), 19, COLOR[l], 4)
        f.txt(1264, y + 7, f"{100 * v:.2f}%", 22, TEXT, "end", mono=True)
    f.foot(
        "Each compiler contributed 18 pairs per comparison. Five isolates threshold changes. Retain also remembers keys that repeat."
    )
    return f.finish()


def follow_tables(runs, route):
    rows = [
        "# Remembering recurring keys",
        "",
        "[Design](FOLLOWUP.md) · [Raw evidence](retention.zip) · [Primary study](RESULTS.md)",
        "",
        "Separate collection with 18 pairs per comparison. A, B and C show the paired p99 ratios for each guest CPU. "
        "The last column applies all limits for a stream, including the minimum win count for fixed wide.",
        "",
        "| Compiler | Input | Policy | vs Direct | vs Hint 16 | Hot vs Direct | Wide vs Hint 16 | Result |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for cc, case in recheck.CELLS:
        key = cc + "/" + case
        for lane in ("guard", "five", "retain"):
            ratios = []
            for base, pop in (
                ("direct", "windows"),
                ("hint16", "windows"),
                ("direct", "all_hot"),
                ("hint16", "all_wide"),
            ):
                if pop not in counts(case):
                    ratios.append("—")
                    continue
                r = paired(runs, key, lane, base, pop=pop)
                ratios.append(" · ".join(f"{x:.3f}" for x in r["ratios"]) + f" ({r['wins']}/18)")
            rows.append(
                f"| {cc} | {STREAM[case]} | {LABEL[lane]} | {' | '.join(ratios)} | "
                f"{'Pass' if gate(runs, key, lane) else 'Miss'} |"
            )
    rows += [
        "",
        "## Share of calls with deferred writes",
        "",
        "Reported as percentages by phase. First calls are included in the phase totals.",
        "",
        "| Stream | Classifier | All | Hot | Wide | First hot | First wide |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for case, lane in product(recheck.CASES, ("guard", "five", "retain")):
        hits = route[case][lane]["hits"]
        values = [
            f"{hits[p] / counts(case)[p]:.2%}" if p in hits else "—"
            for p in ("windows", "all_hot", "all_wide", "enter_hot", "enter_wide")
        ]
        rows.append(f"| {STREAM[case]} | {LABEL[lane]} | {' | '.join(values)} |")
    rows += [
        "",
        "## Service time by stream",
        "",
        "Times in ns per 64-frame call. Plain gives the whole-pass cost in ns per input frame. "
        "Hot and wide p99 include the first calls after a switch. The worst call is retained.",
        "",
        "| Compiler | Input | Path | p50 | p99 | Hot p99 | Wide p99 | p99.9 | Worst | Plain |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for cc, case in recheck.CELLS:
        k = cc + "/" + case
        for lane in recheck.LANES:
            times = [
                f"{estimate(runs, k, lane, m, p):,.1f}" if p in counts(case) else "—"
                for m, p in (
                    ("p50", "windows"),
                    ("p99", "windows"),
                    ("p99", "all_hot"),
                    ("p99", "all_wide"),
                    ("p999", "windows"),
                    ("max", "windows"),
                )
            ]
            rows.append(
                f"| {cc} | {STREAM[case]} | {LABEL[lane]} | {' | '.join(times)} | "
                f"{estimate(runs, k, lane, 'plain'):.3f} |"
            )
    return "\n".join(rows) + "\n"


def main(archive, out, follow):
    plan, summary = lab.verify(archive)
    runs = summary["runs"]
    host = plan["sessions"][0]["host"]
    ver = {}
    for cc, desc in plan["build"]["tools"].items():
        versions = re.findall(r"\b(\d+\.\d+)(?:\.\d+)?\b", desc["version"])
        ver[cc] = ("Clang" if cc == "clang" else "GCC") + (" " + versions[-1] if versions else "")
    refs = plan["build"]["refs"]
    route = routes(refs)
    figs = {func.__name__: func(runs, ver, host) for func in (overview, phases, cost, guardrails)}
    figs["learning"] = learning(route, host)
    text = tables(runs, summary["tests"], route)
    more = None
    if follow or archive.resolve() == ARCHIVE.resolve():
        study, more = recheck.verify(follow or recheck.ARCHIVE, archive, plan["build"])
        newer = routes(study["build"]["refs"])
        figs["retention"] = retention(more, newer, ver, host)
        script = follow_tables(more, newer)
    if out:
        out.mkdir(parents=True, exist_ok=True)
        for name, svg in figs.items():
            (out / (name + ".svg")).write_text(svg)
        (out / "RESULTS.md").write_text(text)
        exports(out, runs, route)
        data = dict(
            runs=runs,
            route=route,
            ver=ver,
            streams=STREAM,
            paths=LABEL,
            colors=COLOR,
            metrics=METRICS,
            pops=POP,
            sizes={case: counts(case) for case in STREAM},
            host=host["model"],
            revision=plan["revision"],
            tests=summary["tests"],
        )
        data["paths"] = {l: LABEL[l] for l in LANES}
        data["cpus"] = [v["host"]["cpu"] for v in plan["sessions"]]
        if more:
            (out / "RETENTION.md").write_text(script)
            exports(out / "second", more, newer, recheck.CELLS, recheck.LANES)
            data["extra"] = dict(
                runs=more,
                route=newer,
                paths={l: LABEL[l] for l in recheck.LANES},
                cpus=[v["host"]["cpu"] for v in study["sessions"]],
            )
        payload = json.dumps(data, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
        template = (HERE / "view.html.in").read_text()
        gallery = "".join(
            "<figure>" + figs[k] + "</figure>"
            for k in ("overview", "phases", "learning", "retention", "cost", "guardrails")
            if k in figs
        )
        (out / "FeedForge-Locality.html").write_text(
            template.replace("@@data@@", payload).replace("@@charts@@", gallery)
        )
    else:
        if more:
            check((HERE / "RETENTION.md").read_text() == script, "Follow-up drift")
        check((HERE / "RESULTS.md").read_text() == text, "Table drift")
        for name, svg in figs.items():
            check((HERE / "figures" / (name + ".svg")).read_text() == svg, "Chart drift " + name)
    print("Verified", 4368 if more else 3072, "processes and", len(figs), "charts")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=ARCHIVE)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--follow", type=Path)
    args = parser.parse_args()
    main(args.archive, args.out, args.follow)
