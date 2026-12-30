"""Verify all callback measurements and reconstruct the paired comparisons offline."""
import argparse
from functools import cache
import json
from pathlib import Path
import re
from statistics import median
import struct

from build import ALT, CASES, DENSE, HERE, LANES, TARGETS, a, check, name, previous, s
from collect import (ARCHIVE, CELLS, CONFIG, EXTRA, REPEATS, challenge, metadata, schedule,
                     sources)
from reference import match_trace

OUTPUT = HERE / "RESULTS.md"
PHASES = (1, 2, 3)
PASSES = 1 + 1 + CONFIG["warmups"] + CONFIG["samples"]


@cache
def varied(data):
    # An independent fold of the ordered wire projection. The y/z lanes
    # also appear in the uniform reference. Cross-check against the dense oracle.
    rot, mask = s.consumer.rot, s.consumer.MASK
    x, y, z, w = 0, 0, 0, 0
    for tag, locate, ns, shares, match in struct.iter_unpack(">BH6sIQ", match_trace(data)):
        x = (rot(x, 13) + tag + 1) & mask
        y = (rot(y, 13) + locate + 1) & mask
        z = (rot(z, 13) + int.from_bytes(ns, "big") + 1) & mask
        if tag == ord("P"):
            w, x = rot(w + shares, 17), rot(x + match, 5)
        elif tag == ord("C"):
            w, x = rot(w ^ shares, 7), rot(x ^ match, 19)
        else:
            check(tag == ord("E"), "Unexpected selected event")
            w = (rot(w, 13) + shares + 1) & mask
            x = (rot(x, 13) + match + 1) & mask
    return [x, y, z, w]


@cache
def tape(case):
    if case in EXTRA:
        return challenge(case)
    if case == DENSE:
        return s.dense_bytes()
    mix = s.consumer.MIXES[case.removesuffix("-shuffled")]
    frames = a.REFS[case]["matches"]["reference"]["frames"]
    data = s.materialize(s.mixed(s.fixtures(s.ROOT), mix, frames, False))[0]
    check(a.digest(data) == a.REFS[case]["sha256"], "Sparse input changed")
    return data


@cache
def activity(case):
    return s.oracle.expected(tape(case), PASSES)


@cache
def expected(obs, case):
    if obs == "matches":
        return a.REFS[case]["matches"]["reference"]
    data = tape(case)
    oracle = activity(case)
    frames = s.FRAMES if case in EXTRA else a.REFS[case]["matches"]["reference"]["frames"]
    out = dict(frames=frames, bytes=len(data), events=oracle["events"], words=oracle["words"])
    if obs == "activity":
        out["digest"] = oracle["digest"]
    else:
        out["words"] = varied(data)
        if case == DENSE:
            check(out == s.consumer.varied(case), "Event-specific oracle disagreement")
    return out


def validate_build(record):
    def sha(value):
        return re.fullmatch("[0-9a-f]{64}", value)

    base = previous()
    check(record["baseline"] == a.sha(s.ARCHIVE) and record["tools"] == base["tools"],
          "Toolchains or baseline changed")
    check(sha(record["compiler"]) and set(record["headers"]) == set(LANES[2:])
          and all(sha(v) for v in record["headers"].values()), "Missing compiler output")
    check(set(record["sources"]) == set(base["snapshot"]) and
          all(sha(v) for v in record["sources"].values()), "Incomplete compiler snapshot")
    changed = {k for k, v in record["sources"].items() if v != base["snapshot"][k]}
    check(changed == {"src/feedforgec/emit_cpp.cpp", "include/feedforge/profile/replay_checked.hpp"},
          "Unexpected changes since the measured v1.1 source snapshot")
    traces = {case: a.REFS[case]["matches"]["trace_sha256"] for case in CASES}
    traces[ALT] = a.digest(match_trace(challenge(ALT)))
    bins = record["bins"]
    check(set(bins) == {name(t) for t in TARGETS}, "Binary set changed")
    for t in TARGETS:
        item = bins[name(t)]
        if t[2] in LANES[:2]:
            check(item["sha256"] == base["bins"][name(t)]["sha256"], "Control binary changed")
        check(sha(item["sha256"]) and item["sections"][".text"] > 0
              and item["sections"][".rodata"] > 0, "Missing binary identity")
        if t[1] == "matches":
            check(item["traces"] == traces, "Changed ordered trace")


def validate_row(row, slot, bins, cpu):
    s.validate(row, slot[3:], CONFIG, allow_zero_events=True)
    check(row["passes"] == 1 and len(row["cpu_samples"]) == CONFIG["samples"]
          and all(type(v) is int and v > 0 for v in row["cpu_samples"]), "Bad clock samples")
    need = {**metadata(slot, bins, cpu), **expected(slot[1], slot[2])}
    check(all(row[k] == v for k, v in need.items()), f"Identity or callback mismatch: {slot}")
    warnings = []
    ns = s.process_time(row, CONFIG, warnings)
    return (ns, median(row["cpu_samples"]) / row["frames"],
            sorted(row["samples"])[2] / row["frames"], bool(warnings))


def paired(sessions, lane, control, index=0):
    pairs = [s.ratio([v[index] for v in run[lane]], [v[index] for v in run[control]])
             for run in sessions]
    ratios = [p["ratio"] for p in pairs]
    wins = sum(p["faster"] for p in pairs)
    return dict(ratios=ratios, median=median(ratios), wins=wins,
                lead=max(ratios) <= .95 and wins >= 18, preserved=max(ratios) <= 1.05)


def verify(path=ARCHIVE):
    raw = s.prior.E.read_zip(path)
    plan = json.loads(raw.pop("plan.json"))
    check(set(raw) == {f"session-{i}.jsonl" for i in PHASES} and
          plan["scripts"] == sources() and plan["config"] == CONFIG and
          len(plan["sessions"]) == len(PHASES) and re.fullmatch("[0-9a-f]{40}", plan["revision"]),
          "Plan or collector changed")
    validate_build(plan["build"])
    runs = {cell: [] for cell in CELLS}
    for i, session in enumerate(plan["sessions"], 1):
        cpu = session["cpu"]
        check(cpu == s.choose(session["probe"])
              and [e["cpu"] for e in session["probe"]] == plan["candidates"]
              and session["start"]["affinity"] == session["end"]["affinity"] == [cpu],
              "Bad session affinity")
        for cell in CELLS:
            runs[cell].append({})
        rows = s.prior.E.jsonl(raw[f"session-{i}.jsonl"])
        flags = 0
        for slot, row in zip(schedule(i), rows, strict=True):
            observation = validate_row(row, slot, plan["build"]["bins"], cpu)
            flags += observation[-1]
            runs[slot[:3]][-1].setdefault(slot[-1], []).append(observation)
        session["warnings"] = flags
    summary = {}
    for cell, sessions in runs.items():
        result = {}
        for lane in LANES[2:]:
            result[lane] = {}
            for control in LANES[:LANES.index(lane)]:
                compare = paired(sessions, lane, control)
                compare["cpu"] = paired(sessions, lane, control, 1)["median"]
                compare["low"] = paired(sessions, lane, control, 2)["median"]
                result[lane][control] = compare
        result["ns"] = {k: median(median(row[0] for row in r[k]) for r in sessions) for k in LANES}
        if cell in REPEATS:
            result["repeat"] = paired(sessions, "repeat1", "repeat2")
        summary[cell] = result
    return plan, summary


def screen(cell):
    if cell["lead"]:
        return "L"
    return "P" if cell["preserved"] else "M"


def detail(cell):
    values = " · ".join(f"{v:.3f}" for v in cell["ratios"])
    return f'{values} → **{cell["median"]:.3f}×** ({cell["wins"]}) {screen(cell)}'


def report(plan, summary):
    parts = ["# Replay with larger callbacks",
             "[Trial design](PROTOCOL.md) · [All raw records](measurements.zip) · "
             f"[Measured source](https://github.com/uburuntu/FeedForge/tree/{plan['revision']})",
             "Each row compares the same synthetic bytes with one observer. Ratios are paired "
             "within execution blocks. Lower is faster. Values are **wall ns per input frame**, "
             "summarized by the median of the three session medians. The ratios use the "
             "paired measurements, so they may differ from the quotient of these rounded values."]
    wall = ["| Compiler / callback / input | v1.1 | itch-book | Inline | Reorder |",
            "|---|---:|---:|---:|---:|"]
    for cell, item in sorted(summary.items()):
        wall.append("| " + " / ".join(cell) + " | " +
                    " | ".join(f'{item["ns"][lane]:.3f}' for lane in LANES) + " |")
    parts += ["\n".join(wall), "## Within each session",
              "Each cell shows three session ratios, their median, then wins out of 24. "
              "**L** meets the 5% lead and win-count criteria. **P** stays within the "
              "5% limit. **M** misses that limit at least once. Only the comparisons "
              "identified in the protocol are decision criteria."]
    for lane in LANES[2:]:
        controls = LANES[:LANES.index(lane)]
        table = ["| Compiler / callback / input | vs v1.1 | vs itch-book |" +
                 (" vs Inline |" if lane == "reorder" else ""), "|---|" + "---|" * len(controls)]
        for cell, item in sorted(summary.items()):
            table.append("| " + " / ".join(cell) + " | " +
                         " | ".join(detail(item[lane][k]) for k in controls) + " |")
        parts += [f"### {lane.title()}", "\n".join(table)]
    parts += ["## Identical-binary control",
              "These additional pairs run the same Clang v1.1 executable twice per block. "
              "The ratio divides the first process by the second. Any apparent difference "
              "includes scheduling and order effects."]
    parts.append("\n".join(f'- {cell[1].title()} — {detail(summary[cell]["repeat"])}'
                           for cell in REPEATS))
    diag = ["| Compiler / callback / input | Thread CPU vs v1.1 | Thread CPU vs itch-book | Lower tail vs v1.1 | Lower tail vs itch-book |",
            "|---|---:|---:|---:|---:|"]
    for cell, item in sorted(summary.items()):
        diag.append("| " + " / ".join(cell) + " | " +
                    " | ".join(f'{item["inline"][k][clock]:.3f}×' for clock in ("cpu", "low")
                               for k in LANES[:2]) + " |")
    parts += ["## Inline diagnostics",
              "Medians of paired session ratios. The lower tail uses the third-smallest wall "
              "time among the 15 scans in each process. Neither diagnostic changes a screen.",
              "\n".join(diag), "## Machine and timing quality", plan["sessions"][0]["machine"]["model"]]
    for i, meta in enumerate(plan["sessions"], 1):
        cg = {k: value - meta["before"][k] for k, value in meta["after"].items()}
        parts.append(f'Session {i} on CPU {meta["cpu"]} had {s.stolen(meta["ticks"]):.1%} stolen ticks, '
                     f'{meta["warnings"]}/{len(list(schedule(i)))} flagged processes and '
                     f'{cg.get("nr_throttled", "unavailable")} throttled cgroup periods '
                     f'({cg.get("throttled_usec", "unavailable")} µs).')
    parts += ["## Persistent activity",
              "The table has 65,536 rows of 64 bytes. Each digest includes all rows after "
              f"{PASSES} complete replays, including setup and warm-up.",
              "\n".join(f'- {case} — {activity(case)["touched"]:,} distinct rows, '
                        f'digest `{activity(case)["digest"]:016x}`.' for case in (DENSE, *EXTRA))]
    sizes = ["| Compiler / callback | v1.1 | itch-book | Inline | Reorder |", "|---|---:|---:|---:|---:|"]
    bins = plan["build"]["bins"]
    for cc, obs in sorted({(cc, obs) for cc, obs, _ in CELLS}):
        cells = [bins[name((cc, obs, lane))]["sections"] for lane in LANES]
        sizes.append(f"| {cc} / {obs} | " +
                     " | ".join(f'{c[".text"]:,} / {c[".rodata"]:,}' for c in cells) + " |")
    parts += ["## Executable size", "Whole-binary `.text` / `.rodata` in bytes.", "\n".join(sizes)]
    return "\n\n".join(parts) + "\n"


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    cli.add_argument("--archive", type=Path, default=ARCHIVE)
    cli.add_argument("--output", type=Path, default=OUTPUT)
    args = cli.parse_args()
    result = report(*verify(args.archive))
    if args.write:
        args.output.write_text(result)
    else:
        check(args.output.read_text() == result, "Published results changed")
    print(f"Verified {sum(len(list(schedule(i))) for i in PHASES):,} processes and all comparisons.")
