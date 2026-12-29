"""Offline comparison of two already verified dispatch summaries.

The archive verifier owns source, host, binary and raw measurement checks.
This module deliberately accepts only the full panel, with no case filters.
"""
import csv
from collections import defaultdict
from pathlib import Path


TOOLCHAINS = (
    ("Linux x86-64", "GCC", "gcc"),
    ("Linux x86-64", "Clang", "clang"),
    ("macOS arm64", "AppleClang", "clang"),
)
VARIANTS = ("switch", "table", "unified", "hot", "nojt")
RATES = (0, 100, 262, 1000, 2500, 5000, 7500, 9841, 10000)
CONTROLS = [(projection, f"2019-{day}-shuffled", None, "shuffled")
            for projection in ("matches", "orders") for day in ("12-30", "08-30")]
SWEEPS = [("matches", f"sweep-{bp:05d}-{order}", bp / 100, order)
          for bp in RATES for order in ("shuffled", "grouped")]
CASES = CONTROLS + SWEEPS


def _rows(linux, apple):
    """Count each flagged process once even when several batch criteria fail."""
    for summary, families in ((linux, ("gcc", "clang")), (apple, ("clang",))):
        expected = {f"{cc}/{p}/{case}" for cc in families for p, case, _, _ in CASES}
        if set(summary) != expected:
            raise ValueError("expected the complete dispatch workload matrix")
    for (host, compiler, cc), summary in zip(TOOLCHAINS, (linux, linux, apple), strict=True):
        for projection, case, rate, order in CASES:
            result = summary[f"{cc}/{projection}/{case}"]
            if set(result["lanes"]) != set(VARIANTS):
                raise ValueError(f"{compiler}/{case} requires all five variants")
            flagged = defaultdict(set)
            for warning in result["warnings"]:
                s, session, b, block, variant, _ = warning.split(maxsplit=5)
                if (s, session, b) != ("session", "1", "block") or variant not in VARIANTS \
                        or not 1 <= int(block) <= 10:
                    raise ValueError(f"unrecognized process warning {warning!r}")
                flagged[variant].add(int(block))
            for variant in VARIANTS:
                lane = result["lanes"][variant]
                pairs = lane["pairs"]
                if len(pairs) != 10 or lane["faster_pairs"] != sum(x < 1 for x in pairs):
                    raise ValueError("expected ten paired blocks with consistent counts")
                yield dict(host=host, compiler=compiler, projection=projection, case=case,
                           target_percent=rate, order=order, variant=variant,
                           ns_per_frame=lane["ns_per_frame"], relative_mad=lane["relative_mad"],
                           paired_ratio=lane["paired_ratio"], faster_pairs=lane["faster_pairs"],
                           tied_pairs=pairs.count(1), slower_pairs=sum(x > 1 for x in pairs),
                           flagged_processes=len(flagged[variant]), processes=len(pairs))


def _markdown(rows):
    by_case = defaultdict(dict)
    for row in rows:
        by_case[row["compiler"], row["projection"], row["case"]][row["variant"]] = row

    lines = [
        "# FeedForge dispatch across two hosts",
        "",
        "**Does a 512-byte size lookup reduce the cost of skipping known messages?** "
        "Each treatment competes against the original switch on the same compiler, "
        "host, input and projection. A ratio of 0.80 means 20% less time per input frame.",
        "",
        "## Consistency of the size lookup",
        "",
        "Each cell counts blocks where the table took less time than the switch. "
        "The two controls per projection contribute ten blocks apiece. "
        "The last column includes all five builds on all 22 workloads.",
        "",
        "| Toolchain | Sparse matches | Broad orders | Flagged processes |",
        "|---|---:|---:|---:|",
    ]
    for host, cc, _ in TOOLCHAINS:
        lower = [sum(by_case[cc, p, case]["table"]["faster_pairs"]
                     for p, case, _, _ in CONTROLS if p == projection)
                 for projection in ("matches", "orders")]
        flags = sum(row["flagged_processes"] for row in rows if row["compiler"] == cc)
        lines.append(f"| {host} · {cc} | {lower[0]}/20 | {lower[1]}/20 | {flags:,}/1,100 |")

    lines += [
        "",
        "Ten balanced blocks pair each build with the switch. The ratio is the exponential "
        "of the median log time ratio across those blocks. Counts use unrounded pairs. "
        "Ties contribute zero to the lower-time count.",
        "",
        "A process is flagged once if measured batches trigger any duration or dispersion "
        "warning. All processes remain in the estimates. MAD is the median absolute "
        "deviation of process times divided by their median, shown as a percentage. "
        "It describes variation across processes. Flags describe variation or short "
        "batches inside a process.",
        "",
        "## Historical-frequency controls",
        "",
        "Each shuffled synthetic stream contains 1,048,576 frames at published 2019 tag "
        "frequencies. Matches extracts execution and non-cross trade fields from about "
        "2.6% of frames. Orders extracts eight event types from about 98.5%. "
        "Changing projections changes the fields and work per event.",
        "",
        "In the tables below, **ratio (count)** shows relative time and how many "
        "of ten paired blocks took less time than the switch. Unified combines validation "
        "and routing. A/D first prioritizes adds and deletes. No JT applies "
        "`-fno-jump-tables` to the original code. The last column counts flagged "
        "processes across all five builds.",
        "",
        "| Compiler | Date | Projection | Table | Unified | A/D first | No JT | Flagged |",
        "|---|---|---|---:|---:|---:|---:|---:|",
    ]

    def comparison(cc, p, case):
        lanes = by_case[cc, p, case]
        cells = [f"{lanes[v]['paired_ratio']:.3f} ({lanes[v]['faster_pairs']})"
                 for v in VARIANTS[1:]]
        flags = sum(lane["flagged_processes"] for lane in lanes.values())
        return " | ".join(cells) + f" | {flags}/50 |"

    for _, cc, _ in TOOLCHAINS:
        for p, case, _, _ in CONTROLS:
            lines.append(f"| {cc} | {case[:10]} | {p} | {comparison(cc, p, case)}")
    lines += [
        "",
        "### Time and dispersion on the controls",
        "",
        "Each cell gives **median ns/frame · MAD · flagged processes out of ten**. "
        "Dividing these marginal medians can reverse the direction of a close paired result.",
        "",
        "| Compiler | Date | Projection | Switch | Table | Unified |",
        "|---|---|---|---:|---:|---:|",
    ]
    for _, cc, _ in TOOLCHAINS:
        for p, case, _, _ in CONTROLS:
            lanes = by_case[cc, p, case]
            costs = [f"{r['ns_per_frame']:.3f} · {r['relative_mad']:.1%} · {r['flagged_processes']}"
                     for r in (lanes["switch"], lanes["table"], lanes["unified"])]
            lines.append(f"| {cc} | {case[:10]} | {p} | " + " | ".join(costs) + " |")
    lines += [
        "",
        "## Sensitivity to selection rate and order",
        "",
        "The matches projection stays fixed. Each rate uses 131,072 records and 4,718,592 "
        "bytes. Grouping sorts each 128-frame block by tag. The records stay identical "
        "while adjacency and alignment can change. Rates are nominal. The MAD column "
        "shows switch and table dispersion in that order.",
    ]
    for host, cc, _ in TOOLCHAINS:
        lines += [
            "", f"### {host} · {cc}", "",
            "| Selected | Order | MAD S/T | Table | Unified | A/D first | No JT | Flagged |",
            "|---:|---|---:|---:|---:|---:|---:|---:|",
        ]
        for p, case, rate, order in SWEEPS:
            lanes = by_case[cc, p, case]
            mad = " / ".join(f"{lanes[v]['relative_mad']:.1%}" for v in ("switch", "table"))
            lines.append(f"| {rate:g}% | {order} | {mad} | {comparison(cc, p, case)}")
    lines += [
        "",
        "## What the experiment can tell us",
        "",
        "The fallback runs most often on sparse inputs. Compare the two orders at "
        "2.62% and 50% to see whether the table's relative cost changes when equal tags "
        "cluster. At 100% every frame selects a handler, so any difference there also "
        "warrants checking code layout and measurement noise. A change in elapsed time "
        "alone cannot establish how many branches the CPU mispredicted.",
        "",
        "The Linux x86-64 VM and OS-scheduled M5 use different compilers and execution "
        "environments. Read each comparison within its own toolchain. These exploratory "
        "in-memory replay results describe throughput. They cannot establish individual "
        "message latency, significance or a production dispatch policy.",
        "",
        "[All 330 estimates and process flags](comparison.csv) include the switch as a "
        "self-comparison. The CSV stores relative MAD as a fraction.",
    ]
    return "\n".join(lines) + "\n"


def render(linux: dict, apple: dict) -> str:
    return _markdown(list(_rows(linux, apple)))


def write_report(linux: dict, apple: dict, out: Path):
    rows = list(_rows(linux, apple))
    report = _markdown(rows)
    out.mkdir(parents=True, exist_ok=False)
    (out / "report.md").write_text(report, encoding="utf-8")
    with (out / "comparison.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
