"""Audit build decisions, process records, paired ratios and the published chart."""
import argparse
import json
from pathlib import Path
import re
from statistics import median
import subprocess as sp
from tempfile import TemporaryDirectory

from figure import render
from build_visitor import ARCHIVE, CONSUMERS, HERE, LANES, TARGETS, a, c, check, controls, name, old, s, v
from trial import CELLS, PHASES, schedule, sources


def validate_build(record):
    prior = controls()
    bins, choices, headers = (record[k] for k in ("bins", "choices", "headers"))
    keys = {f"{cc}-{obs}" for cc, obs in CONSUMERS}
    check(record["baseline"] == a.sha(c.ARCHIVE) and record["tools"] == prior["tools"]
          and record["nm"].startswith("GNU nm"), "Toolchain or control drift")
    check(set(bins) == {name(t) for t in TARGETS} and set(choices) == keys and
          set(headers) == {"replay", "inline", *("auto-" + k for k in keys)}
          and headers["inline"] != headers["replay"], "Missing or duplicate artifact")
    changed = {k for k in prior["sources"] if record["sources"].get(k) != prior["sources"][k]}
    check(changed == {"include/feedforge/version.hpp", "src/feedforgec/main.cpp",
                      "src/feedforgec/emit_cpp.cpp", "src/feedforgec/emit_cpp.hpp",
                      "src/feedforgec/parse_toml.cpp", "src/feedforgec/parse_toml.hpp"}
          and set(record["sources"]) == set(prior["sources"]) | {"src/feedforgec/visitor_symbols.hpp"},
          "Unexpected measured source changes")
    for sha in [record["compiler"], *record["sources"].values(), *headers.values(),
                *(v["probe"] for v in choices.values())]:
        check(re.fullmatch("[0-9a-f]{64}", sha), "Missing hash")
    for cc, obs in CONSUMERS:
        key = f"{cc}-{obs}"
        choice = choices[key]
        # Predeclared predictions for this study only. feedforgec never sees these labels.
        outlined = cc == "clang" and obs != "matches"
        lane = choice["selected"]
        symbols = choice["symbols"]
        check(lane == ("inline" if outlined else "replay") and
              headers["auto-" + key] == headers[lane] and
              symbols.count("feedforge::replay_summary study::itch50_matches::replay_binary_file<") == 1
              and symbols.count("::{lambda(unsigned char, std::byte const*, feedforge::profile::detail::replay_route)#1}") == int(outlined),
              "Unexpected choice: " + key)
        for k in LANES:
            item = bins[key + "-" + k]
            ref = prior["bins"][key + "-" + (lane if k == "auto" else k)]
            check(item["cpu_ms"] > 0 and item["sha256"] == ref["sha256"]
                  and item["sections"] == ref["sections"], "Changed executable: " + key + "-" + k)


def regenerate(record, compiler):
    """Replay the six recorded, unfiltered symbol reports through the real CLI."""
    with TemporaryDirectory() as tmp:
        report, pipeline, header = (Path(tmp) / k for k in ("probe.nm", "matches.toml", "matches.hpp"))
        pipeline.write_text((v.STUDY / "narrow.toml").read_text().replace('"portable_checked"', '"replay_checked"'))
        for key, item in record["choices"].items():
            report.write_text(item["symbols"])
            sp.run([compiler, "compile", "--schema", s.ROOT / "schemas/nasdaq/totalview_itch_5_0.toml",
                    "--pipeline", pipeline, "--visitor-symbols", report, "--output", header], check=True)
            check(a.sha(header) == record["headers"]["auto-" + key], "Regeneration failed: " + key)


def verify(path=ARCHIVE):
    raw = s.prior.E.read_zip(path)
    plan = json.loads(raw.pop("plan.json"))
    check(set(raw) == {f"session-{i}.jsonl" for i in PHASES} and
          plan["scripts"] == sources() and plan["config"] == c.CONFIG and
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
        session["warnings"] = 0
        for slot, row in zip(schedule(i), rows, strict=True):
            observation = old.validate_row(row, slot, plan["build"]["bins"], cpu)
            session["warnings"] += observation[-1]
            runs[slot[:3]][-1].setdefault(slot[-1], []).append(observation)
    summary = {}
    for cell, sessions in runs.items():
        item = {}
        for control in LANES[:-1]:
            item[control] = old.paired(sessions, "auto", control)
            for i, clock in enumerate(("cpu", "low"), 1):
                item[control][clock] = old.paired(sessions, "auto", control, i)["median"]
        item["ns"] = {k: median(median(row[0] for row in r[k]) for r in sessions) for k in LANES}
        summary[cell] = item
    return plan, summary


def report(plan, summary):
    rows = ["# Adaptive visitor results",
            "[Protocol](PROTOCOL.md) · [Raw records and symbol reports](measurements.zip) · "
            f"[Measured revision](https://github.com/uburuntu/FeedForge/tree/{plan['revision']})",
            "## Build decisions",
            "Each adaptive executable matched the selected control byte for byte. "
            "The size columns give linked `.text` bytes. CPU seconds cover a single "
            "consumer compilation for the ordinary probe and one for the adaptive "
            "header. They exclude generation, inspection and linking.",
            "| Compiler / observer | Selected | v1.1 | Forced | Adaptive | itch-book | Probe + final (s) |\n"
            "|---|---|---:|---:|---:|---:|---:|"]
    build = plan["build"]
    bins = build["bins"]
    for key, choice in sorted(build["choices"].items()):
        text = [str(bins[key + "-" + lane]["sections"][".text"]) for lane in ("replay", "inline", "auto", "book")]
        costs = [bins[key + "-" + k]["cpu_ms"] / 1000 for k in ("replay", "auto")]
        rows[-1] += f'\n| {key} | {choice["selected"]} | ' + " | ".join(text) + f" | {costs[0]:.2f} + {costs[1]:.2f} |"
    rows += ["## Adaptive wall time relative to each control",
             "Lower is faster. Each entry shows three paired session ratios, their median and wins "
             "out of 24. **L** meets the 5% lead and win-count screen, **P** stays within 5%, "
             "and **M** misses preservation at least once. Only the specified primary comparisons "
             "decide the timing questions. The last column identifies the byte-identical control.",
             "| Compiler / observer / input | vs v1.1 | vs itch-book | vs forced | Same bytes |\n"
             "|---|---|---|---|---|"]
    for cell, item in sorted(summary.items()):
        lane = build["choices"]["-".join(cell[:2])]["selected"]
        ratios = [old.detail(item[k]) for k in ("replay", "book", "inline")]
        rows[-1] += "\n| " + " | ".join([" / ".join(cell), *ratios, "v1.1" if lane == "replay" else "forced"]) + " |"
    rows += ["## Wall ns per input frame",
             "Median of session medians, including skipped frames. Pairing happens before reduction "
             "in the table above, so dividing these rounded times can give different answers.",
             "| Compiler / observer / input | v1.1 | Forced | itch-book | Adaptive |\n|---|---:|---:|---:|---:|"]
    for cell, item in sorted(summary.items()):
        rows[-1] += "\n| " + " / ".join(cell) + " | " + " | ".join(f'{item["ns"][k]:.3f}' for k in LANES) + " |"
    rows += ["## Timing diagnostics",
             "Median paired ratios using thread CPU time or the third-fastest of 15 wall samples. "
             "Neither changes a primary result.",
             "| Compiler / observer / input | CPU vs v1.1 | CPU vs itch-book | Low vs v1.1 | Low vs itch-book |\n"
             "|---|---:|---:|---:|---:|"]
    for cell, item in sorted(summary.items()):
        vals = [f"{item[k][clock]:.3f}×" for clock in ("cpu", "low") for k in ("replay", "book")]
        rows[-1] += "\n| " + " / ".join(cell) + " | " + " | ".join(vals) + " |"
    rows += ["## Timing quality", plan["sessions"][0]["machine"]["model"]]
    for i, meta in enumerate(plan["sessions"], 1):
        cg = {k: value - meta["before"][k] for k, value in meta["after"].items()}
        rows.append(f'Session {i} on CPU {meta["cpu"]} had {s.stolen(meta["ticks"]):.1%} stolen ticks, '
                    f'{meta["warnings"]}/{len(list(schedule(i)))} flagged processes and '
                    f'{cg.get("nr_throttled", "unavailable")} throttled cgroup periods.')
    deviations = [abs(ratio - 1) for cell, item in summary.items()
                  for ratio in item[build["choices"]["-".join(cell[:2])]["selected"]]["ratios"]]
    rows.append(f'Of {len(deviations)} session ratios for identical binaries, '
                f'{sum(v > .05 for v in deviations)} differed from parity by more than 5%. '
                f'The median absolute difference from parity was {median(deviations):.1%}.')
    return "\n\n".join(rows) + "\n"


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, default=ARCHIVE)
    cli.add_argument("--compiler", type=Path, help="Also regenerate from archived probes with feedforgec 1.2.0")
    cli.add_argument("--out", type=Path, help="Write a new report and SVG instead of checking the published pair")
    args = cli.parse_args()
    plan, summary = verify(args.archive)
    if args.compiler:
        regenerate(plan["build"], args.compiler.resolve())
    for file, content in (("RESULTS.md", report(plan, summary)), ("visitor.svg", render(plan, summary))):
        if args.out:
            args.out.mkdir(parents=True, exist_ok=True)
            (args.out / file).write_text(content)
        else:
            check((HERE / file).read_text() == content, "Stale " + file)
    print(f"Verified {len(CELLS)} cells, {len(CELLS) * 96} processes and six adaptive executables.")
