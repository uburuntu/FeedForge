"""Regenerate the adaptive replay study from its checksummed process records."""
import argparse
import csv
from itertools import product
import json
from math import ceil, floor, log
from pathlib import Path
import re
from statistics import median
import sys

import adaptive as lab
from adaptive import HERE, a, c, d, observe, check, REFS
sys.path.insert(0, str(lab.prior.PERF))
from report import Chart, CARD, RULE, TEXT, DIM, GREEN, BLUE, GOLD

LABELS = dict(switch="Shipped switch", book="itch-book", table="Size table",
              cursor="Sparse cursor", simd="Table + SSSE3", run="Run", window="Window",
              run_simd="Run + SSSE3")
COLORS = dict(switch=DIM, book=GOLD, table=BLUE, cursor="#c9b2ff", simd=BLUE,
              run="#82cce5", window="#82cce5", run_simd=GREEN)
DATES = tuple(d.m.DATES)
SHUFFLED = tuple(t for t in DATES if t.endswith("shuffled"))
SWEEP = tuple(f"rate-{bp}" for bp in d.m.RATES)
PHASES = tuple(c.regimes.PHASE)
NAMES = {**{k: ("Dec" if "-12-" in k else "Aug")+" · "+k.split("-")[-1] for k in DATES},
         "flat": "Flat · shuffled", **{f"rate-{bp}": f"{bp/100:g}% selected" for bp in d.m.RATES},
         "rise": "Sparse → dense", "fall": "Dense → sparse", "burst": "4,096 per phase",
         "churn": "64 per phase"}
GROUPS = {"Sparse matches": ("matches", (*DATES, "flat")), "Dense orders": ("orders", DATES),
          "Selection sweep": ("matches", SWEEP), "Changing traffic": ("matches", PHASES)}
KEYS = ["/".join(t) for t in d.CELLS]


def fig(n, h, title, subtitle, host):
    f = Chart(n, h, title, subtitle)
    label = "LINUX   /   x86-64" + ("   /   VM" if host["hypervisor"] else "")
    f.items = [s.replace("LINUX   /   x86-64   /   KVM", label)
               .replace(f"EXPERIMENT   0{n}", f"ADAPTIVE DISPATCH   /   0{n}") for s in f.items]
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
    f = fig(1, 826, "Can one path handle both traffic mixes?",
            "Shuffled December frequencies   /   1,048,576 synthetic frames   /   lower time is better", host)
    case = SHUFFLED[0]
    refs = ("book", "switch")
    cols = [(p, cc, ref) for p, ref in zip(a.PROJ, refs) for cc in a.CC]
    for i, (p, ref) in enumerate(zip(a.PROJ, refs)):
        r = REFS[case][p]["reference"]
        x = 290 + 494*i
        text = f'{p.upper()}    /    {r["events"]/r["frames"]:.2%} selected'
        f.rect(x, 183, 484, 70, CARD, 8)
        f.txt(x+242, 211, text, 21, TEXT, "middle", bold=True)
        f.txt(x+242, 238, f"relative to {LABELS[ref].lower()}", 19, DIM, "middle")
    f.txt(44, 290, "REPLAY PATH", 18, DIM, bold=True)
    for j, (proj, cc, ref) in enumerate(cols):
        key = f"{cc}/{proj}/{case}"
        left = 291 + j*247
        f.txt(left+115, 290, versions[cc], 20, DIM, "middle", bold=True)
        values = {k: d.compare(runs, key, k, ref)["median"] for k in LABELS}
        cap = ceil(max(d.compare(runs, f"{other}/{proj}/{case}", k, ref)["median"]
                       for k in LABELS for other in a.CC)*4)/4
        scale = 141/cap
        f.line(left+scale, 306, left+scale, 678, "#a4bdd2", 1.4, "3 6")
        for i, (k, name) in enumerate(LABELS.items()):
            y = 333 + i*45 + (20 if i>=5 else 0)
            if i == 7:
                f.rect(left-7, y-29, 240, 42, "#13363e", 4)
                f.line(left+scale, y-29, left+scale, y+13, "#a4bdd2", 1.4, "3 6")
            if j == 0:
                f.txt(44, y, name, 22, COLORS[k] if k in ("book", d.PRIMARY) else TEXT, bold=True)
            f.rect(left, y-16, scale*values[k], 17, COLORS[k], 3)
            f.txt(left+225, y, f"{values[k]:.2f}×", 20, COLORS[k], "end", mono=True, bold=True)
        cost = ns(runs, key, d.PRIMARY)
        f.txt(left+115, 725, f"{cost:.2f} ns", 22, GREEN, "middle", mono=True, bold=True)
    f.line(44, 543, 1276, 543)
    f.txt(44, 725, "Run + SSSE3 per frame", 20, GREEN, bold=True)
    f.foot("Dashed marks show parity. Each workload has its own scale starting at zero. Ratios pair trials within three sessions.")
    return f.finish()


def screens(runs):
    for title, proj, names, base, limit in (
        ("Sparse preservation", "matches", SHUFFLED, "cursor", 1.05),
        ("Sparse lead", "matches", SHUFFLED, "book", .95),
        ("Dense preservation", "orders", DATES, "switch", 1.05),
        ("All selected", "matches", ("rate-10000",), "switch", 1.05)):
        rows = []
        for name, cc in product(names, a.CC):
            result = d.compare(runs, f"{cc}/{proj}/{name}", d.PRIMARY, base)
            ok = result["lead" if limit == .95 else "within"]
            rows.append((cc, name, result, ok))
        yield title, base, limit, rows


def repeat(runs, versions, host):
    f = fig(2, 1238, "How often does the result hold?",
            "Run + SSSE3 relative to each control   /   each dot is one session   /   white tick is the median", host)
    groups = list(screens(runs))
    all_ratios = [v for _, _, _, rows in groups for _, _, r, _ in rows for v in r["ratios"]]
    lo = min(.7, floor(min(all_ratios)*10)/10)
    hi = max(1.2, ceil(max(all_ratios)*10)/10)
    def x(v):
        return 376+(v-lo)*556/(hi-lo)
    step = .1 if hi-lo < 1 else .2
    for i in range(ceil(lo/step-1e-7), floor(hi/step+1e-7)+1):
        f.txt(x(i*step), 198, f"{i*step:.1f}×", 16, DIM, "middle", mono=True)
    for left, text in [(44,"COMPILER"), (166,"INPUT"), (1037,"RATIO"), (1156,"Faster"), (1270,"PASS")]:
        f.txt(left, 198, text, 17, DIM, "start" if left < 200 else "end", bold=True)
    y = 214
    for title, base, limit, rows in groups:
        f.rect(40, y, 1240, 40, CARD, 6)
        label = "All ≤ 1.05×" if limit == 1.05 else "All ≤ 0.95× and ≥ 18 faster"
        f.txt(52, y+27, title+"    /    vs "+LABELS[base], 20, TEXT, bold=True)
        f.txt(1266, y+27, f"{label}  ·  {sum(ok for _, _, _, ok in rows)} / {len(rows)} pass", 19, BLUE,
              "end", bold=True)
        y += 40
        for v, col in ((1, DIM), (limit, BLUE)):
            f.line(x(v), y, x(v), y+41*len(rows), col, 1.6, "4 4")
        for cc, name, r, ok in rows:
            mid = y+22
            f.txt(44, mid+6, versions[cc], 18, DIM, bold=True)
            f.txt(166, mid+6, NAMES[name], 19, TEXT)
            xs = r["ratios"]
            f.line(x(min(xs)), mid, x(max(xs)), mid, "#7890aa", 2)
            for j, v in enumerate(xs):
                f.dot(x(v), mid+(j-1)*5, GREEN if v <= limit else GOLD, 5.5)
            u = x(r["median"])
            f.line(u, mid-12, u, mid+12, TEXT, 2.4)
            for anchor, text in [(1037, f'{r["median"]:.3f}×'), (1156, str(r["wins"])+"/24"),
                                 (1270, "Yes" if ok else "No")]:
                f.txt(anchor, mid+6, text, 19, TEXT if anchor!=1270 else GREEN if ok else GOLD,
                      "end", mono=True, bold=True)
            y += 41
        y += 12
    f.foot("Blue marks the limit. Gray marks parity. Each session uses eight matched blocks. The margin has no confidence level.")
    return f.finish()


def scenario(case, budget=8192, cutoff=.125):
    # Offline decision replay for the four paired streams. No cost model.
    tags = d.behavior._tags(case)
    phase = c.regimes.PHASE[case]
    mode = False
    sparse = wrong = changes = 0
    lo = 0
    blocks = []
    while lo < len(tags):
        hot = size = 0
        hi = lo
        while hi < len(tags) and size < budget:
            size += d.behavior.WIDTH[tags[hi]]
            hot += tags[hi] in d.behavior.SELECTION["matches"]
            wrong += ((hi // phase) % 2 == (case == "fall")) != mode
            hi += 1
        blocks.append((lo, hi, mode))
        sparse += mode * (hi-lo)
        next_mode = hot <= (hi-lo)*cutoff
        changes += hi < len(tags) and next_mode != mode
        mode = next_mode
        lo = hi
    return dict(wrong_phase_frames=wrong, sparse_frames=sparse, changes=changes,
                windows=len(blocks)), blocks


def band(f, x, y, width, length, blocks, height=14):
    f.rect(x, y, width, height, "#43699f")
    spans = []
    for lo, hi, active in blocks:
        if active and lo < length:
            if spans and spans[-1][1] == lo:
                spans[-1] = spans[-1][0], hi
            else:
                spans.append((lo, hi))
    for lo, hi in spans:
        f.rect(x+width*lo/length, y, width*(min(hi,length)-lo)/length, height, GREEN)


def phases(runs, counts, versions, host):
    f = fig(3, 800, "What if the mix changes mid-replay?",
            "Identical 131,072 records   /   50% selected   /   8 KiB decisions follow the previous window", host)
    for x, label, color in ((44, "Sparse mode", GREEN), (242, "Dense mode", "#7097d4")):
        f.rect(x, 186, 21, 14, color, 3)
        f.txt(x+31, 200, label, 19, TEXT, bold=True)
    f.txt(1275, 200, "Fast skips as a share of 65,536 unselected frames", 18, DIM, "end")
    for x, label in ((44,"PHASE"), (270,"REGIME  /  WINDOW DECISION"), (829,"MISMATCH"),
                     (1020,"WINDOW SKIPS"), (1229,"RUN SKIPS")):
        f.txt(x, 252, label, 17, DIM, "end" if x >= 829 else "start", bold=True)
    for i, case in enumerate(PHASES):
        n = 131072 if case != "churn" else 1024
        freq = c.regimes.PHASE[case]
        mode, blocks = scenario(case)
        rec = counts["matches/"+case]
        check(all(mode[k] == rec["window"][k] for k in mode), "Mode model drift")
        target = [(s, s+freq, ((s//freq) % 2 == (case == "fall"))) for s in range(0,n,freq)]
        y = 296+i*89
        f.txt(44, y, NAMES[case], 21, TEXT, bold=True)
        f.txt(44, y+27, f"{131072//freq-1:,} changes" if freq != 65536 else "1 change", 17, DIM)
        band(f, 270, y-14, 405, n, target, 17)
        band(f, 270, y+10, 405, n, blocks, 17)
        for x, num, color in ((829, mode["wrong_phase_frames"]/131072, GOLD),
                              (1020, rec["window"]["skipped"]/65536, BLUE),
                              (1229, rec["run"]["skipped"]/65536, GREEN)):
            f.txt(x, y+14, f"{num:.2%}", 23, color, "end", bold=True, mono=True)
        f.line(44, y+51, 1276, y+51)
    f.txt(44, 644, "Timing impact", 24, TEXT, bold=True)
    f.txt(44, 675, "Run / Window", 20, DIM)
    f.txt(44, 701, "Same field reads", 18, DIM)
    for j, case in enumerate(PHASES):
        x = 306+j*242
        f.txt(x+113, 631, NAMES[case], 18, DIM, "middle", bold=True)
        for i, cc in enumerate(a.CC):
            cost = d.compare(runs, f"{cc}/matches/{case}", "run", "window")["median"]
            y = 640+i*35
            f.rect(x, y, 226, 32, shade(cost), 4)
            f.txt(x+10, y+23, versions[cc], 17, TEXT)
            f.txt(x+215, y+23, f"{cost:.3f}×", 19, TEXT, "end", mono=True, bold=True)
    f.foot("Last strip zooms to the first 1,024 frames. Percentages cover full passes. Mismatch counts frames in the opposite mode.")
    return f.finish()


def effects(runs, versions, host):
    f = fig(4, 1142, "Separate dispatch from field extraction",
            "Matched time ratios   /   green is faster   /   amber is slower   /   each column changes one feature", host)
    pairs = [("run", "table"), ("run_simd", "simd"), ("run_simd", "run")]
    for j, cc in enumerate(a.CC):
        x = 263+j*512
        f.rect(x, 179, 502, 39, CARD, 6)
        f.txt(x+251, 206, versions[cc], 22, TEXT, "middle", bold=True)
        for i, (l1,l2) in enumerate([("Add run","to table"), ("Add run","to SSSE3"), ("Add SSSE3","to run")]):
            f.txt(x+83+i*168, 248, l1, 19, TEXT, "middle", bold=True)
            f.txt(x+83+i*168, 271, l2, 18, DIM, "middle")
    f.txt(44, 251, "CANDIDATE", 17, DIM, bold=True)
    f.txt(44, 274, "vs control", 18, DIM)
    y = 287
    for title, (p, cases) in GROUPS.items():
        f.txt(44, y+20, title.upper(), 17, BLUE, bold=True)
        y += 27
        for k in cases:
            f.txt(44, y+26, NAMES[k], 20, TEXT, bold=True)
            for j, cc in enumerate(a.CC):
                for i, (lane, base) in enumerate(pairs):
                    val = d.compare(runs, f"{cc}/{p}/{k}", lane, base)["median"]
                    x = 263+j*512+i*168
                    f.rect(x, y, 165, 33, shade(val), 4)
                    f.txt(x+82, y+24, f"{val:.3f}×", 20, TEXT, "middle", mono=True)
            y += 36
        y += 4
    f.foot("Run checks for more skips after the first one. SSSE3 reads pairs of projected fields with a byte shuffle.")
    return f.finish()


def table_md(runs, versions, counts, codes):
    lines = ["# Adaptive dispatch measurements", "",
             "[Findings](README.md) · [Protocol](PROTOCOL.md) · [Decision counts](#decisions) · [Code size](#code-size)", "",
             "Absolute costs are **ns per input frame**, given as the median of three session medians. "
             "Run + SSSE3 is the primary candidate. Its paired ratios use the median across three "
             "session ratios. A ratio under 1 means less time. The two estimators can differ.", "",
             "## Repeatability", "",
             "Each session has eight matched pairs. The lead screen requires at least 18 wins out "
             "of 24 and a ratio of 0.95× or less in every session. Preservation allows up to 1.05× "
             "in every session. All selected refers to the matches sweep. The last column gives the range of median ratios over all 512 ways to omit one pair per session. This exploratory sensitivity check has no confidence level. It does not affect the screens.", ""]
    for label, base, limit, rows in screens(runs):
        lines.extend([f"### {label} vs {LABELS[base]}", "",
                      "| Input | Compiler | A | B | C | Median | Faster | Pass | Omit one per session |",
                      "|---|---|---:|---:|---:|---:|---:|:---:|---:|"])
        for cc, case, r, ok in rows:
            vals = " | ".join(f"{x:.5f}×" for x in (*r["ratios"], r["median"]))
            proj = "orders" if label == "Dense preservation" else "matches"
            low, high = sensitivity(runs, f"{cc}/{proj}/{case}", d.PRIMARY, base)
            lines.append(f'| {NAMES[case]} | {versions[cc]} | {vals} | {r["wins"]}/24 | '
                         f'{"Yes" if ok else "No"} | {low:.3f}–{high:.3f}× |')
        lines.append("")
    for title, (proj, cases) in GROUPS.items():
        lines.extend(["## "+title, ""])
        for cc in a.CC:
            lines.extend(["### "+versions[cc], "", "| Input | "+" | ".join(LABELS.values())+" |",
                          "|---|"+"---:|"*8])
            for case in cases:
                k = f"{cc}/{proj}/{case}"
                vals = " | ".join(f"{ns(runs,k,lane):.3f}" for lane in LABELS)
                lines.append(f"| {NAMES[case]} | {vals} |")
            lines.extend(["", "| Run + SSSE3 relative to | Switch | itch-book | Table | Cursor | Table + SSSE3 | Run | Window |",
                          "|---|"+"---:|"*7])
            for case in cases:
                k = f"{cc}/{proj}/{case}"
                vals = " | ".join(f'{d.compare(runs,k,d.PRIMARY,b)["median"]:.3f}×'
                                  for b in LABELS if b != d.PRIMARY)
                lines.append(f"| {NAMES[case]} | {vals} |")
            lines.append("")
    lines.extend(["## Decisions", "",
                  "Untimed GCC counters per pass, verified against a separate model. The two run variants "
                  "agree. A probe can skip zero frames. Changes exclude the initial dense state. "
                  "Mismatch counts frames whose window mode differs from the designed phase.", "",
                  "| Input | Run probes | Run skips | Window probes | Window skips | Sparse windows | Changes | Mismatch |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|"])
    for proj, case in d.behavior.cases():
        rec = counts[proj+"/"+case]
        r, w = rec["run"], rec["window"]
        wrong = f'{w["wrong_phase_frames"]:,}' if case in PHASES else "—"
        lines.append(f'| {proj} · {NAMES[case]} | {r["probes"]:,} | {r["skipped"]:,} | '
                     f'{w["probes"]:,} | {w["skipped"]:,} | {w["sparse_windows"]:,} / {w["windows"]:,} | '
                     f'{w["changes"]:,} | {wrong} |')
    lines.extend(["", "## Code size", "",
                  "Identifiable replay and block symbol bytes from GNU `nm`, counting identical "
                  "address and length pairs once. Inlined wrappers, helpers and data can fall outside "
                  "these symbols. The figures give only a partial view of executable size.", "",
                  "| Path | GCC matches | Clang matches | GCC orders | Clang orders |", "|---|---:|---:|---:|---:|"])
    for k in LABELS:
        sizes = " | ".join(str(codes[f"{cc}-{p}-{k}-timed"] or "—") for p, cc in product(a.PROJ, a.CC))
        lines.append(f"| {LABELS[k]} | {sizes} |")
    return "\n".join(lines)+"\n"


def data_tables(out, runs, counts):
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
    with (out / "decisions.csv").open("w", newline="") as handle:
        writer = csv.writer(handle)
        fields = sorted(next(iter(counts.values()))["run"])
        writer.writerow(["projection", "input", "implementation", *fields])
        for key, by_lane in counts.items():
            for lane, rec in by_lane.items():
                writer.writerow([*key.split("/"), lane, *(rec[f] for f in fields)])
    with (out / "window-model.csv").open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["input", "bytes", "windows", "changes", "wrong_phase_frames", "sparse_frames"])
        for case, n in product(PHASES, range(8, 17)):
            v, _ = scenario(case, 2**n)
            writer.writerow([case, 2**n, v["windows"], v["changes"], v["wrong_phase_frames"], v["sparse_frames"]])


def export_html(out, plan, runs, versions, counts, codes, figures):
    # One small packed byte per frame. Top bit marks selection. Length includes the prefix.
    import base64
    phase_tags = d.behavior._tags("rise")
    wire = bytes(d.behavior.WIDTH[t] + (128 if t in "ECP" else 0) for t in phase_tags)
    inputs = {f"{p}/{k}": {field: REFS[k][p]["reference"][field] for field in ("frames", "events", "bytes")}
              for p, k in d.behavior.cases()}
    compared = {k: {base: {lane: dict(**d.compare(runs, k, lane, base),
                                     bounds=sensitivity(runs, k, lane, base)) for lane in LABELS}
                    for base in LABELS} for k in KEYS}
    data = dict(versions=versions, names=NAMES, lanes=LABELS, groups=GROUPS, counts=counts,
                inputs=inputs, codes=codes, colors=COLORS, runs=runs, compared=compared,
                model=plan["runs"][0]["host"]["model"], cpus=[r["host"]["cpu"] for r in plan["runs"]],
                revision=plan["revision"], phases=c.regimes.PHASE, wire=base64.b64encode(wire).decode())
    template = (HERE / "view.html.in").read_text()
    for name, svg in figures.items():
        template = template.replace("@@"+name+"@@", svg)
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    page = template.replace("@@data@@", payload)
    check("@@" not in page, "Unexpanded placeholder")
    (out / "FeedForge-Adaptive.html").write_text(page)


def render(plan, summary, out=None):
    host = plan["runs"][0]["host"]
    versions = {}
    for cc in a.CC:
        text = plan["build"]["compilers"][cc]["version"]
        matches = re.findall(r"\b(\d+\.\d+)(?:\.\d+)?\b", text)
        versions[cc] = ("GCC" if cc == "gcc" else "Clang")+(" "+matches[-1] if matches else "")
    runs = summary["runs"]
    counts = plan["build"]["decisions"]
    codes = {k: observe.code_bytes(v) for k, v in plan["build"]["symbols"].items()}
    figures = dict(overview=overview(runs, versions, host), sessions=repeat(runs, versions, host),
                   phases=phases(runs, counts, versions, host), effects=effects(runs, versions, host))
    tables = table_md(runs, versions, counts, codes)
    if out is None:
        check((HERE / "RESULTS.md").read_text() == tables, "Table drift")
        for name, svg in figures.items():
            check((HERE / "figures" / (name+".svg")).read_text() == svg, "Figure drift: "+name)
    else:
        out.mkdir(parents=True, exist_ok=True)
        (out / "RESULTS.md").write_text(tables)
        for name, svg in figures.items():
            (out / (name+".svg")).write_text(svg)
        data_tables(out, runs, counts)
        export_html(out, plan, runs, versions, counts, codes, figures)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, default=lab.ARCHIVE)
    cli.add_argument("--out", type=Path, help="Create standalone report, CSVs, Markdown and SVGs")
    args = cli.parse_args()
    render(*lab.verify(args.archive), args.out)
    print("Verified 6,912 trials, 18 decision traces per adaptive path, tables and four figures.")
