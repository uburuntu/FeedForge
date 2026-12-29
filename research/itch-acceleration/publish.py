"""Regenerate the figures, a portable HTML explorer and tidy CSV tables."""
import argparse
import csv
import json
import math
from pathlib import Path
import re
from statistics import median
import sys

import suite
from suite import B, E, REFS, HERE, check
sys.path.insert(0, str(suite.PERF))
from report import Chart, CARD, RULE, TEXT, GREEN, GOLD, DIM, BLUE

PROJECT = {"switch": "FeedForge · shipped", "book": "groovg / itch-book",
           "jump": "JumpCodeFrog / itch50-decoder", "overlay": "itchcpp · lazy views",
           "eager": "itchcpp · eager parser", "table": "Size table", "split": "Table + scalar 2 + 4",
           "simd": "Table + SSSE3", "hint": "Table + prefetch", "both": "Table + SSSE3 + prefetch"}
GROUPS = {"generated": "Generated", "scalar": "Scalar", "ssse3": "SSSE3", "avx2": "AVX2"}
HINTS = {"none": "No hint", "addr16": "Address 16", "t0_1": "T0 +1", "t0_4": "T0 +4",
         "t0_16": "T0 +16", "t0_32": "T0 +32", "t0_64": "T0 +64", "nta_16": "NTA +16"}
SIZES = {16: "16 KiB", 1024: "1 MiB", 16384: "16 MiB", 131072: "128 MiB"}
LENS = (1, 2, 7, 32, 256, 8192, 131072, 1048576)
LEAD = "2019-12-30-shuffled"
PROJ = ("orders", "matches")
CC = ("gcc", "clang")

EFFECTS = (("simd", "table"), ("simd", "split"), ("hint", "table"), ("both", "simd"))


def tint(ratio):
    # Symmetric in log space, saturating at 1.4x or its reciprocal.
    f = min(1, abs(math.log(ratio)/math.log(1.4))) ** .72
    end = (7, 109, 95) if ratio < 1 else (143, 69, 43)
    return "#" + "".join(f"{round(a+(b-a)*f):02x}" for a, b in zip((28, 47, 70), end))


def band(fig, y, label):
    fig.txt(44, y, label, 17, DIM, bold=True)
    fig.line(360, y-6, 1276, y-6)


def peers(data, versions):
    fig = Chart(1, 860, "Four projects on the same million frames",
                "Median ns per input frame   /   lower is faster   /   synthetic December mix, shuffled   /   10 trials per path")
    cells = [data[f"{cc}/{proj}/{LEAD}"] for proj in PROJ for cc in CC]
    ceiling = math.ceil(max(v["ns"] for cell in cells for v in cell.values())/5)*5
    left, step = 392, 224
    for i, text in enumerate(("ORDERS    /    98.41% emitted", "MATCHES    /    2.62% emitted")):
        x = left+2*step*i
        fig.rect(x, 184, 436, 39, CARD, 6)
        fig.txt(x+218, 211, text, 20, TEXT, "middle", bold=True)
    for j in range(4):
        fig.txt(left+j*step+105, 253, versions[CC[j % 2]], 20, DIM, "middle", bold=True)
    band(fig, 286, "PUBLIC DECODERS")
    band(fig, 548, "FEEDFORGE EXPERIMENTS")
    for i, (lane, text) in enumerate(PROJECT.items()):
        y = 326 + 44*i + 40*(i >= 5)
        col = GREEN if not i else BLUE if i >= 5 else GOLD
        fig.rect(44, y-17, 6, 20, col, 3)
        fig.txt(62, y, text, 21, TEXT, bold=not i)
        for j, cell in enumerate(cells):
            x = left + j*step
            ns = cell[lane]["ns"]
            fig.rect(x, y-15, 136, 15, CARD, 4)
            fig.rect(x, y-15, 136*ns/ceiling, 15, col, 4)
            fig.txt(x+211, y, f"{ns:.2f}", 20, TEXT, "end", mono=True)
    fig.foot(f"All scales span 0 to {ceiling} ns/frame.  Same ordered fields on valid inputs.  API and validation costs differ.")
    return fig.finish()


def key(fig, y):
    for i in range(71):
        fig.rect(44+i*4, y-14, 4.4, 15, tint(1.4**((i-35)/35)))
    fig.txt(44, y+24, "Less time", 17, GREEN, bold=True)
    fig.txt(326, y+24, "More time", 17, GOLD, "end", bold=True)
    fig.txt(185, y+24, "1×", 17, DIM, "middle")


def effects(data, versions):
    fig = Chart(2, 1028, "What changes inside mixed replay?",
                "Paired time ratio and faster trials out of 10   /   each pair changes one part of the decoder")
    key(fig, 207)
    for i, (top, base) in enumerate((("SSSE3", "original reader"), ("SSSE3", "scalar 2 + 4"),
                                      ("Prefetch", "no hint"), ("SSSE3 + hint", "SSSE3"))):
        x = 470 + 229*i
        fig.txt(x, 201, top, 23, TEXT, "middle", bold=True)
        fig.txt(x, 231, "vs " + base, 19, DIM, "middle")
    for g, (p, cc) in enumerate((p, cc) for p in PROJ for cc in CC):
        y = 275 + g*173
        fig.rect(44, y-21, 139, 151, CARD, 8)
        fig.txt(113, y+43, p.capitalize(), 23, TEXT, "middle", bold=True)
        fig.txt(113, y+74, versions[cc], 18, BLUE, "middle")
        for r, case in enumerate((LEAD, "2019-12-30-grouped", "2019-08-30-shuffled", "2019-08-30-grouped")):
            v = data[f"{cc}/{p}/{case}"]
            label = ("Dec" if "-12-" in case else "Aug") + " · " + case.split("-")[-1]
            fig.txt(197, y+39*r+2, label, 18)
            for j, (a, b) in enumerate(EFFECTS):
                stat = v[a]["vs"][b]
                x, yy = 360+j*229, y+r*39
                fig.rect(x, yy-21, 223, 34, tint(stat["ratio"]), 5)
                fig.txt(x+16, yy+3, f'{stat["ratio"]:.3f}×', 20, TEXT, mono=True)
                fig.txt(x+203, yy+2, f'{stat["wins"]}/10', 17, TEXT, "end", mono=True)
    fig.foot("All cells use the size table.  0.90× means 10% less time.  Prefetch issues a T0 hint 512 bytes ahead in the input.")
    return fig.finish()


def batch(data, versions):
    fig = Chart(3, 747, "One execution per vector, or two?",
                "Median ns per record   /   31 bytes in, 32 bytes out   /   pre-separated executions   /   lower is faster")
    styles = dict(generated=(DIM, "4 6"), scalar=(GOLD, "10 6"), ssse3=(GREEN, ""), avx2=(BLUE, ""))
    for i, (lane, (col, dash)) in enumerate(styles.items()):
        fig.key(44+230*i, 201, GROUPS[lane], col, dash)
    fig.txt(1276, 201, "8 trials per point", 19, DIM, "end")
    high = max(row["ns_per_record"] for case in data.values() for row in case.values())
    step = max(.5, math.ceil(high/5*2)/2)
    for i, cc in enumerate(CC):
        left = 44+630*i
        fig.rect(left, 231, 602, 414, CARD, 12)
        fig.txt(left+22, 272, versions[cc], 24, TEXT, bold=True)
        fig.txt(left+580, 272, "ns / record", 18, DIM, "end")
        x = lambda pos: left+68+70*pos
        y = lambda ns: 560-256*ns/(step*5)
        for n in range(6):
            yy = y(n*step)
            fig.line(x(0), yy, x(7), yy, RULE, 1)
            fig.txt(x(0)-14, yy+6, f"{n*step:g}", 17, DIM, "end", mono=True)
        for j, label in enumerate(("1", "2", "7", "32", "256", "8K", "128K", "1M")):
            fig.txt(x(j), 592, label, 18, TEXT, "middle", mono=True)
        fig.txt(left+301, 627, "Records per call", 19, DIM, "middle")
        for lane, (col, dash) in styles.items():
            pts = [(x(j), y(data[f"{cc}/{n}"][lane]["ns_per_record"])) for j, n in enumerate(LENS)]
            fig.path(pts, col, 3.3, dash)
            for u, v in pts:
                fig.dot(u, v, col, 5.8 if lane == "ssse3" else 4.7)
    fig.foot("Sizes are categories.  K = 1,024 and M = 1,048,576.  AVX2 uses a scalar tail.  Forming a batch is outside the timer.")
    return fig.finish()


def prefetch(data, versions):
    fig = Chart(4, 1050, "How far ahead should a decoder read?",
                "Paired time relative to no hint   /   T0 and NTA distances count future messages in the index")
    key(fig, 202)
    rows = {(r["compiler"], r["decoder"], r["order"], r["kib"], r["lane"]): r for r in data["rows"]}
    labels = ["Addr 16", "T0 +1", "T0 +4", "T0 +16", "T0 +32", "T0 +64", "NTA +16"]
    for j, text in enumerate(labels):
        fig.txt(429+130*j, 218, text, 19, BLUE if j in (0, 6) else TEXT, "middle", bold=True)
    for g, (cc, decoder) in enumerate((c, d) for c in CC for d in ("switch", "table")):
        y = 271+179*g
        fig.rect(44, y-21, 133, 161, CARD, 8)
        fig.txt(110, y+45, versions[cc], 20, TEXT, "middle", bold=True)
        fig.txt(110, y+73, decoder.capitalize(), 19, BLUE, "middle")
        for i, kib in enumerate([*SIZES, 131072]):
            order = "random" if i < 4 else "linear"
            yy = y+33*i
            fig.txt(193, yy, ("Rnd " if i < 4 else "Seq ") + SIZES[kib], 18, DIM if i < 4 else BLUE, mono=True)
            for j, lane in enumerate(list(HINTS)[1:]):
                ratio = rows[cc, decoder, order, kib, lane]["ratio"]
                x = 367+j*130
                fig.rect(x, yy-21, 124, 29, tint(ratio), 4)
                fig.txt(x+62, yy, f"{ratio:.2f}×", 19, TEXT, "middle", mono=True)
    fig.foot("Rnd = permuted slots.  Seq = linear control.  Addr computes the future address only.  Eight pairs per estimate.")
    return fig.finish()
def views(result, raw):
    # Standardize only the display format. Each reducer owns its unit, scheduling and checks.
    packed, batches, indexed = {}, {}, {}
    for key, records in result["packed"].items():
        packed[key] = {lane: dict(ns=r["ns"], mad=r["mad"], times=r["times"], flags=len(r["flags"]))
                       for lane, r in records.items()}
    for line in raw["batch/samples.jsonl"].splitlines():
        obs = json.loads(line)
        key = f'{obs["compiler"]}/{obs["records"]}'
        for entry in obs["runs"]:
            lane = entry["lane"]
            s = result["batch"][key][lane]
            record = batches.setdefault(key, {}).setdefault(
                lane, dict(ns=s["ns_per_record"], mad=s["relative_mad"], flags=s["flagged"], times=[]))
            record["times"].append(median(entry["samples"]) / (obs["records"] * entry["passes"]))
    for r in result["prefetch"]["rows"]:
        key = "/".join(str(r[k]) for k in ("compiler", "decoder", "order", "kib"))
        indexed.setdefault(key, {})[r["lane"]] = dict(ns=r["ns"], mad=r["mad"], times=r["times"])
    check([len(v) for v in (packed, batches, indexed)] == [16, 16, 32], "Missing view")
    return dict(packed=packed, batch=batches, prefetch=indexed)


def export(out, tables):
    with (out / "estimates.csv").open("w", newline="") as f, (out / "blocks.csv").open("w", newline="") as g:
        summary, detail = csv.writer(f), csv.writer(g)
        keys = ["experiment", "compiler", "projection_or_decoder", "mix_order_or_layout",
                "records_or_slot_KiB", "lane", "control", "unit"]
        summary.writerow(keys + ["ns", "relative_mad", "paired_ratio", "faster", "trials", "flagged"])
        detail.writerow(keys + ["block", "ns", "control_ns", "ratio"])
        for name, base in zip(suite.CASES, ("book", "scalar", "none"), strict=True):
            for key, rows in sorted(tables[name].items()):
                cc, *parts = key.split("/")
                dims = (parts+["1048576"] if name == "packed" else
                        ["", "", *parts] if name == "batch" else parts)
                for lane, row in rows.items():
                    fields = [name, cc, *dims, lane, base, "record" if name == "batch" else "frame"]
                    ratios = []
                    for i, (x, y) in enumerate(zip(row["times"], rows[base]["times"], strict=True), 1):
                        ratios.append(x/y)
                        detail.writerow(fields + [i, x, y, x/y])
                    summary.writerow(fields + [row["ns"], row["mad"], math.exp(median(map(math.log, ratios))),
                                               sum(r < 1 for r in ratios), len(ratios), row.get("flags", "")])


def collection(archive, tag):
    result = suite.verify(archive)
    raw = E.read_zip(archive)
    plan = json.loads(raw["plan.json"])
    versions = {}
    for cc in CC:
        version = plan["build"]["compilers"][cc]["version"]
        nums = re.findall(r"\b(\d+\.\d+)(?:\.\d+)?\b", version)
        versions[cc] = ("GCC" if cc == "gcc" else "Clang") + (" " + nums[-1] if nums else "")
    svgs = dict(peers=peers(result["packed"], versions), effects=effects(result["packed"], versions),
                batch=batch(result["batch"], versions), prefetch=prefetch(result["prefetch"], versions))
    tables = views(result, raw)
    sites = json.loads(raw["packed/plan.json"])["sites"]
    data = dict(versions=versions, tables=tables, names=dict(packed=PROJECT, batch=GROUPS, prefetch=HINTS),
                model=plan["host"]["model"], cpu=plan["host"]["cpu"], revision=plan["revision"],
                events={k: {p: REFS[k][p]["reference"]["events"] for p in PROJ}
                        for k in REFS if k.startswith("2019-")},
                instructions={k: [line.split("#")[0].strip() for _, line in entries] for k, entries in sites.items()},
                asm={k: v.decode() for k, v in raw.items() if k.endswith(".asm") and k.startswith("batch/")})
    check(sum(len(c) for group in tables.values() for c in group.values()) == 480, "Missing estimates")
    for name, svg in svgs.items():
        label = f"RUN {tag}   /   LINUX   /   CPU {plan['host']['cpu']}"
        svgs[name] = re.sub(r"panel(\d+)-", rf"panel{tag}\1-",
                            svg.replace("LINUX   /   x86-64   /   KVM", label))
    print(f"Verified {tag} · 480 estimates from {B.sha(archive)}")
    return data, svgs, plan["build"]


def scorecard(data):
    lines = ["# Ten paths on common valid ITCH input", "",
             "[Study](README.md) · [Protocol](PROTOCOL.md) · [API and validation differences](../itch-comparison/README.md)",
             "", "Median **nanoseconds per input frame** in collection order "
             + " / ".join(f"**{k}** (CPU {v['cpu']})" for k, v in data.items())
             + ". Lower values mean less time. Each number summarizes ten fresh processes. "
             "Compare within one column and one run. The five rows below itchcpp use experimental headers.",
             "", "Each input has 1,048,576 synthetic frames. The shuffled and grouped versions use the same records. "
             "Grouping sorts by tag within each block of 128. The dates identify sources of type frequencies. "
             "The [offline explorer](README.md#verify-or-rerun) includes dispersion and every paired trial.", ""]
    cases = [LEAD, "2019-12-30-grouped", "2019-08-30-shuffled", "2019-08-30-grouped"]
    for proj in PROJ:
        for cc in CC:
            lines += [f"## {proj.capitalize()} with {data['A']['versions'][cc]}", "",
                      "| Path | Dec shuffled | Dec grouped | Aug shuffled | Aug grouped |",
                      "|---|---:|---:|---:|---:|"]
            for lane, label in PROJECT.items():
                cells = [label]
                for case in cases:
                    key = f"{cc}/{proj}/{case}"
                    cells.append(" / ".join(f'{r["tables"]["packed"][key][lane]["ns"]:.2f}'
                                            for r in data.values()))
                lines.append("| " + " | ".join(cells) + " |")
            lines.append("")
    return "\n".join(lines)


def generate(archive, out):
    runs = [archive] if archive else [suite.PILOT, HERE / "followups/cpu-4.zip"]
    data, figures, embedded = {}, {}, []
    for tag, path in zip("AB", runs):
        run, charts, build = collection(path, tag)
        if tag == "A":
            reference = build
        else:
            check(reference == build, "Replication requires an identical build")
        data[tag] = run
        for name, svg in charts.items():
            key = name if tag == "A" else name+"-repeat"
            figures[key] = svg
            group = "packed" if name in ("peers", "effects") else name
            embedded.append(f'<figure data-section="{group}" data-run="{tag}">{svg}</figure>')
    if len(data) == 2:
        figures["replication"] = replication(data)
        embedded.append('<h2>Across collections</h2><figure data-section="replication">'
                        + figures["replication"] + '</figure>')
    payload = json.dumps(data, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
    page = (HERE / "view.html.in").read_text().replace("@@figures@@", "\n".join(embedded))
    page = page.replace("@@data@@", payload)
    check("@@" not in page, "Incomplete explorer")
    if out is None:
        check(not archive, "Specify --out for custom collections")
        check(scorecard(data) == (HERE / "PEERS.md").read_text(), "Peer tables changed")
        for name, svg in figures.items():
            check((HERE / "figures" / (name+".svg")).read_bytes() == svg.encode(), "Figure drift " + name)
    else:
        out.mkdir(parents=True, exist_ok=True)
        if not archive:
            (out / "PEERS.md").write_text(scorecard(data))
        for name, svg in figures.items():
            (out / (name+".svg")).write_bytes(svg.encode())
        for tag, run in data.items():
            target = out / tag
            target.mkdir(exist_ok=True)
            export(target, run["tables"])
        (out / "FeedForge-Acceleration.html").write_text(page, encoding="utf-8")
    print(f"Verified {len(figures)} figures")
def replication(data):
    fig = Chart(5, 866, "Which effects survived a second run?",
                "Paired time ratios   /   same binaries on two guest CPUs   /   points to the left of 1× favor the candidate")
    fig.items = [x.replace("EXPERIMENT   05", "REPLICATION") for x in fig.items]
    fig.key(44, 199, f'Run A  ·  CPU {data["A"]["cpu"]}', GREEN)
    fig.key(265, 199, f'Run B  ·  CPU {data["B"]["cpu"]}', BLUE)
    specs = [
        ("packed", "orders/"+LEAD, "simd", "split", "Shuffle vs 2 + 4", "Orders"),
        ("packed", "matches/"+LEAD, "simd", "split", "Shuffle vs 2 + 4", "Matches"),
        ("packed", "orders/"+LEAD, "hint", "table", "Hint vs table", "Orders"),
        ("packed", "matches/"+LEAD, "hint", "table", "Hint vs table", "Matches"),
        ("batch", "32", "avx2", "scalar", "AVX2 vs scalar", "32 records"),
        ("batch", "256", "avx2", "scalar", "AVX2 vs scalar", "256 records"),
        ("batch", "1048576", "avx2", "scalar", "AVX2 vs scalar", "1M records"),
        ("prefetch", "table/linear/131072", "t0_16", "none", "T0 vs no hint", "Linear"),
        ("prefetch", "table/random/131072", "t0_16", "none", "T0 vs no hint", "Permuted"),
        ("prefetch", "table/random/131072", "t0_16", "addr16", "T0 vs address", "Permuted"),
    ]
    for j, cc in enumerate(CC):
        left = 414 + j*446
        fig.txt(left+204, 199, data["A"]["versions"][cc], 23, TEXT, "middle", bold=True)
        x = lambda n: left + n*190
        for t in (.25, .5, .75, 1, 1.25):
            fig.line(x(t), 241, x(t), 759, DIM if t == 1 else RULE, 2 if t == 1 else 1, "4 6")
            fig.txt(x(t), 233, f"{t:g}", 16, DIM, "middle", mono=True)
        for k, tag in enumerate(("A", "B")):
            fig.txt(left+299+78*k, 233, tag, 17, (GREEN, BLUE)[k], "middle", bold=True)
        for i, (group, cell, a, b, label, kind) in enumerate(specs):
            y = 276+48*i+22*((i >= 4)+(i >= 7))
            if j == 0:
                if i in (4, 7):
                    fig.line(44, y-38, 1276, y-38)
                fig.txt(44, y, label, 20, TEXT, bold=True)
                fig.txt(248, y, kind, 19, DIM)
            ratios = []
            for tag in ("A", "B"):
                v = data[tag]["tables"][group][cc+"/"+cell]
                ratios.append(math.exp(median(math.log(u/w) for u, w in
                                              zip(v[a]["times"], v[b]["times"], strict=True))))
            fig.line(x(ratios[0]), y-10, x(ratios[1]), y, DIM, 2)
            for k, (r, color) in enumerate(zip(ratios, (GREEN, BLUE), strict=True)):
                fig.dot(x(r), y-10+10*k, color, 6.8)
                fig.txt(left+299+78*k, y, f"{r:.3f}", 19, color, "middle", mono=True)
    fig.foot("Replay uses shuffled December.  Batches start pre-split.  Indexed scans use the table, 128 MiB and a 16-slot lookahead.")
    return fig.finish()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, help="export a single new collection")
    cli.add_argument("--out", type=Path, help="export HTML, CSV and figures instead of checking published SVGs")
    args = cli.parse_args()
    generate(args.archive, args.out)
