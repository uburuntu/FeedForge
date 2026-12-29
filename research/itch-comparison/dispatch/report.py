#!/usr/bin/env python3
"""Regenerate the two GitHub figures and complete CSV tables from verified measurements."""
import argparse
import csv
from html import escape
import json
import math
from pathlib import Path

from study import COMPILERS, LANES, RATES_BP, verify
from simulate import parse_profile, METRICS, WORK, VARIANTS
from build import sha, check

MOON, SOFT, INK, GREEN, BLUE, GOLD = "#0e1d2e", "#a5bdd3", "#f1f6fe", "#66edc9", "#8bbfff", "#ffc471"


def txt(x, y, s, size=18, fill=INK, align="start", weight=400, mono=False):
    font = "Liberation Mono,Consolas,monospace" if mono else "Arial,Helvetica,sans-serif"
    return (f'<text x="{x:g}" y="{y:g}" font-size="{size}" font-weight="{weight}" '
            f'font-family="{font}" text-anchor="{align}" fill="{fill}">{escape(str(s))}</text>')


def line(x, y, end, bottom, color, width=1, dashed=False):
    style = ' stroke-dasharray="6 6"' if dashed else ''
    return (f'<path d="M{x:.2f} {y:.2f}L{end:.2f} {bottom:.2f}" stroke="{color}" '
            f'stroke-width="{width}"{style}/>')


def marker(x, y, grouped):
    if grouped:
        return f'<rect x="{x-5:.2f}" y="{y-5:.2f}" width="10" height="10" fill="{BLUE}"/>'
    return f'<circle cx="{x:.2f}" cy="{y:.2f}" r="5.6" fill="{GREEN}"/>'


def start(height, title, desc):
    return [f'<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="{height}" '
            f'viewBox="0 0 1280 {height}" role="img" aria-labelledby="t d">',
            f'<title id="t">{escape(title)}</title><desc id="d">{escape(desc)}</desc>',
            f'<rect width="1280" height="{height}" rx="18" fill="{MOON}"/>',
            txt(47, 57, title, 32, weight=700), txt(47, 92, desc, 20, SOFT)]


def finish(svg, path):
    path.write_text("\n".join([*svg, "</svg>", ""]))


def sweep(result, path, titles):
    def value(cc, bp, order):
        key = f"{cc}/matches/sweep-{bp:05d}-{order}"
        return result[key]["lanes"]["table"]["paired_ratio"]

    svg = start(590, "When does a size lookup beat a switch?",
                "Time per frame with the lookup ÷ time with the original switch. Lower is better.")
    for i, label in enumerate(("Shuffled", "Grouped by type")):
        svg += [marker(869 + 150*i, 48, i), txt(887 + 150*i, 55, label, 19, weight=600)]
    orders = ("shuffled", "grouped")
    top = max(1.5, math.ceil(2 * max(value(c, r, o)
                                     for c in COMPILERS for r in RATES_BP for o in orders)) / 2)
    for j, cc in enumerate(COMPILERS):
        x0 = 105 + j*609
        svg += [txt(x0, 155, titles[j], 24, weight=700)]

        def y(v):
            return 447 - v*255/top

        for tick in range(0, int(2*top) + 1):
            v = tick / 2
            color = GOLD if v == 1 else SOFT
            svg += [line(x0-10, y(v), x0+520, y(v), GOLD if v == 1 else "#2b4054", 1.4, v == 1),
                    txt(x0-20, y(v)+6, f"{v:.1f}×", 17, color, "end", mono=True)]
        for i, bp in enumerate(RATES_BP):
            x = x0 + i*63
            svg.append(txt(x, 478, f"{bp/100:g}", 17, INK, "middle", mono=True))
            # Offset the two markers slightly to keep overlapping estimates visible.
            for group, order in enumerate(orders):
                v = value(cc, bp, order)
                xx = x + (5 if group else -5)
                svg += [f'<g><title>{cc} {order}, {bp/100:g}% selected, ratio {v:.3f}</title>',
                        line(xx, y(1), xx, y(v), BLUE if group else GREEN, 2.5),
                        marker(xx, y(v), group), "</g>"]
        svg.append(txt(x0+252, 514, "Selected frames (%)", 19, SOFT, "middle"))
    svg += [line(46, 536, 1234, 536, "#314658"),
            txt(47, 568, "Linux x86-64 VM   /   131,072 synthetic frames per pass   /   10 paired blocks", 18, SOFT),
            txt(1232, 568, "1.0× = tie", 18, GOLD, "end", mono=True)]
    finish(svg, path)


def grid(result, path, titles):
    svg = start(1020, "All dispatch strategies against the original switch",
                "Paired time ratio. Teal is faster, amber is slower. Each cell compares the same input and compiler.")
    short = ("Table", "Unified", "A/D first", "No JT")
    for col in range(2):
        x = 225 + col * 520
        svg.append(txt(x, 146, titles[col], 24, weight=700))
        for i, label in enumerate(short):
            svg.append(txt(x+60+i*125, 182, label, 19, SOFT, "middle"))
    rows = [(order, f"sweep-{bp:05d}-{order}", "matches", f"{bp/100:g}%")
            for order in ("shuffled", "grouped") for bp in RATES_BP]
    rows += [("control", f"2019-{date}-shuffled", p, f"{day} {p}")
             for day, date in (("Dec", "12-30"), ("Aug", "08-30")) for p in ("matches", "orders")]
    y = 192
    for n, (order, case, p, label) in enumerate(rows):
        if n in (0, 9, 18):
            if n:
                y += 34
            svg.append(txt(45, y-10, order.upper(), 15, GREEN, mono=True))
        svg.append(txt(202, y+22, label, 18, INK, "end"))
        for col, cc in enumerate(COMPILERS):
            lanes = result[f"{cc}/{p}/{case}"]["lanes"]
            for i, variant in enumerate(LANES[1:]):
                lane = lanes[variant]
                v = lane["paired_ratio"]
                x = 225 + 520*col + i*125
                shade = GREEN if v < 1 else GOLD
                opacity = 0.045 + min(abs(math.log2(v)), 1.4) * 0.26
                hint = f"{lane['ns_per_frame']:.3f} ns/frame · {lane['faster_pairs']} of 10 pairs faster"
                svg += [f'<g><title>{hint}</title>',
                        f'<rect x="{x}" y="{y}" width="121" height="29" rx="3" '
                        f'fill="{shade}" opacity="{opacity:.3f}"/>',
                        txt(x+60, y+21, f"{v:.2f}×", 18, INK, "middle", mono=True), "</g>"]
        y += 32
    svg.append(txt(46, 998, "Controls use synthetic 2019 frequencies. No JT disables compiler jump tables. All ratios are exploratory.", 18, SOFT))
    finish(svg, path)


def validate_simulation(directory, build):
    rows = json.loads((directory / "simulation.json").read_text())["rows"]
    required = {(case, p, c, v) for case, p in WORK for c in COMPILERS for v in VARIANTS}
    for r in rows:
        case, p, cc, variant = (r[k] for k in ("case", "projection", "compiler", "variant"))
        required.remove((case, p, cc, variant))
        name = f"{cc}-{p}-{variant}"
        path = directory / "raw" / f"{name}-{case}.out"
        item = build["inputs"][case]
        check(sha(path) == r["profile_sha256"] and r["input_sha256"] == item["sha256"]
              and r["binary_sha256"] == build["binaries"][name]["sha256"], "profile identity mismatch")
        totals = parse_profile(path.read_text())
        frames = item[p]["reference"]["frames"]
        check(r["frames"] == frames and r["replays"] == 3 and r["totals"] == totals
              and r["per_frame"] == {k: totals[k]/(3*frames) for k in METRICS}, "profile drift")
    check(not required, "missing profiles")
    return rows


def report(run, output, titles, simulation=None):
    verify(run)
    result = json.loads((run / "summary.json").read_text())
    build = json.loads((run / "plan.json").read_text())["build"]
    outputs = validate_simulation(simulation, build) if simulation else None
    output.mkdir(parents=True, exist_ok=False)
    sweep(result, output / "selectivity.svg", titles)
    grid(result, output / "strategies.svg", titles)
    keys = ("ns_per_frame", "relative_mad", "paired_ratio", "faster_pairs")
    with (output / "times.csv").open("w", newline="") as f:
        csvout = csv.writer(f)
        csvout.writerow(["compiler", "projection", "case", "variant", *keys, "replay_bytes", "rodata_bytes"])
        for name, row in result.items():
            cc, p, case = name.split("/")
            for v, lane in row["lanes"].items():
                info = build["static"][f"{cc}-{p}-{v}"]
                csvout.writerow([cc, p, case, v, *[lane[k] for k in keys],
                                 info["replay_bytes"], info["sections"][".rodata"]])
    if outputs:
        with (output / "simulation.csv").open("w", newline="") as f:
            csvout = csv.writer(f)
            keys = ("compiler", "projection", "case", "variant")
            csvout.writerow([*keys, *(k + "_per_frame" for k in METRICS)])
            for row in outputs:
                csvout.writerow([*(row[k] for k in keys), *(row["per_frame"][k] for k in METRICS)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--simulation", type=Path)
    parser.add_argument("--titles", nargs=2, default=["GCC", "Clang"])
    options = parser.parse_args()
    report(options.run, options.out, options.titles, options.simulation)
