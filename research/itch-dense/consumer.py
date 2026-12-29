"""Clang matches follow-up. Reuse the dense study's binaries and vary only Trace::match."""
import argparse
from functools import cache
import json
import os
from pathlib import Path
import re
import shutil
from statistics import median
import struct
import subprocess as sp
import time

import dense
from dense import a, B, c, check, d, E, HERE, prior, REFS
from corpus import MIXES, MASK, fixtures, materialize, mixed

CONFIG = dict(d.CONFIG, target_ns=12_000_000)
CASES = ("rate-10000", "2019-12-30-shuffled", "2019-08-30-shuffled", "cluster")
PATHS = ("book", "run_simd", "split", "fused")
OBSERVERS = ("uniform", "varied")
SEEDS = (0x53494E4B01, 0x53494E4B02, 0x53494E4B03)
LABELS = tuple(f"{obs}_{path}" for obs in OBSERVERS for path in PATHS)
FILES = {"plan.json", "run-1.jsonl", "run-2.jsonl", "run-3.jsonl", "summary.json"}
OLD = """    put(3, shares, 4);
    put(4, id, 8);"""
NEW = """    if (type == 'E') {
      put(3, shares, 4);
      put(4, id, 8);
    } else if (type == 'C') {
      words[3] = std::rotl(words[3] ^ shares, 7);
      words[0] = std::rotl(words[0] ^ id, 19);
    } else {
      words[3] = std::rotl(words[3] + shares, 17);
      words[0] = std::rotl(words[0] + id, 5);
    }"""


def observer():
    text = (a.STUDY / "verify.hpp").read_text()
    check(text.count(OLD) == 1, "Unexpected match observer")
    return text.replace(OLD, NEW).encode()


def rot(x, k):
    x &= MASK
    return ((x << k) | (x >> (64 - k))) & MASK


@cache
def varied(case):
    # Recompute even in offline verification. No corpus or executable from the ZIP.
    mix = {"rate-10000": dict(c.populations.sweep_mix(10000), seed=0x5357454550),
           "2019-12-30-shuffled": MIXES["2019-12-30"], "2019-08-30-shuffled": MIXES["2019-08-30"],
           "cluster": c.populations.MIXES["repeat"]}[case]
    ref = REFS[case]["matches"]
    count = ref["reference"]["frames"]
    data, _, _ = materialize(mixed(fixtures(c.ROOT), mix, count, case == "cluster"))
    trace = c.populations.match_trace(data)
    check(a.digest(data) == REFS[case]["sha256"] and a.digest(trace) == ref["trace_sha256"]
          and len(trace) == 21 * ref["reference"]["events"], f"Reference drift {case}")
    x = y = z = w = 0
    for tag, locate, ns, shares, match in struct.iter_unpack(">BH6sIQ", trace):
        x = (rot(x, 13) + tag + 1) & MASK
        y = (rot(y, 13) + locate + 1) & MASK
        z = (rot(z, 13) + int.from_bytes(ns, "big") + 1) & MASK
        if tag == ord("E"):
            w = (rot(w, 13) + shares + 1) & MASK
            x = (rot(x, 13) + match + 1) & MASK
        elif tag == ord("C"):
            w, x = rot(w ^ shares, 7), rot(x ^ match, 19)
        else:
            check(tag == ord("P"), "Unknown tag")
            w, x = rot(w + shares, 17), rot(x + match, 5)
    return dict(ref["reference"], words=[x, y, z, w])


def schedule(session):
    # Reuse the eight-way Williams scheduler without changing the main study verifier.
    saved = d.CELLS, d.LANES, d.SEEDS
    try:
        d.CELLS = tuple(("clang", "matches", case) for case in CASES)
        d.LANES, d.SEEDS = LABELS, SEEDS
        return list(d.schedule(session))
    finally:
        d.CELLS, d.LANES, d.SEEDS = saved


def name(lane):
    return f"clang-matches-{lane}-timed"


def binaries(work, out, clang):
    for src in ("feedforge.cpp", "book.cpp", "driver.hpp", "timing.hpp"):
        shutil.copyfile(a.STUDY / src, out / src)
    (out / "verify.hpp").write_bytes(observer())
    paths = {}
    for path in PATHS:
        exe = out / name("varied_" + path)
        *args, source = a.command(work, "matches", path, "timed")
        sp.run([clang, *args, out / source.name, "-o", exe], check=True)
        paths[name("uniform_" + path)] = work / "bin" / name(path)
        paths[exe.name] = exe
    return paths


def identity(main, build):
    return dict(main=a.sha(main), script=a.sha(Path(__file__)), observer=a.digest(observer()),
                compiler=build["compilers"]["clang"], flags=a.FAST, config=CONFIG, seeds=list(SEEDS))


def expected(slot, plan, cpu):
    ref = REFS[slot[2]]["matches"]["reference"] if slot[-1].startswith("uniform_") else varied(slot[2])
    return {**d.m.metadata(slot, plan["binaries"], cpu), **ref}


def collect(work, out, cpus, clang, main):
    check(len(set(cpus)) == 3 and set(cpus) <= os.sched_getaffinity(0), "Select three allowed CPUs")
    build = dense.verify(main)[0]["build"]
    plan = dict(**identity(main, build), runs=[])
    check(c.toolchain({"clang": clang})["clang"] == plan["compiler"], "Need the original Clang")
    out.mkdir(parents=True)

    def intact():
        check(all(plan[k] == v for k, v in identity(main, build).items())
              and all(build[k] == v for k, v in dense.artifacts(work).items()), "Build changed")

    intact()
    paths = binaries(work, out, clang)

    def hashes():
        return {k: dict(sha256=a.sha(v)) for k, v in paths.items()}

    plan["binaries"] = hashes()
    for case in CASES:
        varied(case)
    for i, cpu in enumerate(cpus, 1):
        os.sched_setaffinity(0, {cpu})
        host = prior.machine(cpu)
        time.sleep(2)
        before = prior.snapshot()
        start = time.monotonic()
        with (out / f"run-{i}.jsonl").open("x", buffering=1) as sink:
            for slot in schedule(i):
                if slot[2] == CASES[0] and slot[5] == 1:
                    print(prior.utc(), "session", i, "block", slot[4], flush=True)
                check(os.sched_getaffinity(0) == {cpu}, "Affinity changed")
                meta = d.m.metadata(slot, plan["binaries"], cpu)
                exe = paths[d.m.executable(slot)]
                ref = expected(slot, plan, cpu)
                args = (ref["frames"], ref["events"], CONFIG["target_ns"],
                        CONFIG["warmups"], CONFIG["samples"])
                raw = sp.check_output([exe, a.input_file(work, slot[2]), *map(str, args)])
                row = {**meta, **json.loads(raw)}
                check(all(row[k] == v for k, v in ref.items()), "Incorrect output")
                sink.write(json.dumps(row, separators=(",", ":")) + "\n")
        plan["runs"].append(dict(host=host, before=before, after=prior.snapshot(),
                                 elapsed=time.monotonic() - start))
        B.write(out / "plan.json", plan)
        check(hashes() == plan["binaries"], "Executable drift")
    intact()
    data = {k: (out / k).read_bytes() for k in FILES - {"summary.json"}}
    B.write(out / "summary.json", reduce_runs(data, main, build))
    data["summary.json"] = (out / "summary.json").read_bytes()
    archive = out / "consumer.zip"
    E.write_zip(archive, data)
    verify(archive, main, write=True)


def reduce_runs(data, main, build):
    plan = json.loads(data["plan.json"])
    check(all(plan[k] == v for k, v in identity(main, build).items()), "Identity mismatch")
    bins = plan["binaries"]
    check(set(bins) == {name(lane) for lane in LABELS}
          and all(re.fullmatch("[0-9a-f]{64}", v["sha256"]) for v in bins.values()), "Missing binaries")
    for path in PATHS:
        control = build["binaries"][name(path)]["sha256"]
        check(bins[name("uniform_" + path)]["sha256"] == control
              and bins[name("varied_" + path)]["sha256"] != control, "Control identity mismatch")
    check(len(plan["runs"]) == len({r["host"]["cpu"] for r in plan["runs"]}) == 3, "Incomplete runs")
    runs = []
    for i, run in enumerate(plan["runs"], 1):
        cpu = run["host"]["cpu"]
        check(run["before"]["affinity"] == run["after"]["affinity"] == [cpu] and run["elapsed"] > 0,
              "Affinity mismatch")
        cells = {k: {lane: dict(times=[], flags=[]) for lane in LABELS} for k in CASES}
        for slot, row in zip(schedule(i), E.jsonl(data[f"run-{i}.jsonl"]), strict=True):
            d.m.validate(row, slot[3:], CONFIG)
            check(all(row[k] == v for k, v in expected(slot, plan, cpu).items()), "Incorrect result")
            item = cells[slot[2]][slot[-1]]
            warnings = []
            item["times"].append(d.m.process_time(row, CONFIG, warnings))
            if warnings:
                item["flags"].append(slot[4])
        runs.append(cells)
    comparisons = {}
    for case in CASES:
        for obs in OBSERVERS:
            comparisons[f"{case}/{obs}"] = {
                base: d.compare(runs, case, obs + "_fused", obs + "_" + base) for base in PATHS[:-1]}
    return dict(runs=runs, comparisons=comparisons)


def report(plan, summary):
    runs = summary["runs"]
    flags = sum(len(rec["flags"]) for run in runs for cell in run.values() for rec in cell.values())
    cpus = " ".join(str(r["host"]["cpu"]) for r in plan["runs"])
    lines = ["# Does the callback change the result?", "",
             "This Clang follow-up reruns four decoders with each of two observers. "
             "Every comparison pairs **the same observer** on the same stream and CPU in the same block.", "",
             "| Observer | Dense lead vs itch-book | December vs Run + SSSE3 ≤1.05× | August vs Run + SSSE3 ≤1.05× | Cluster lead vs itch-book |",
             "|---|---|---|---|---|"]
    screens = (("rate-10000", "book", "lead"), ("2019-12-30-shuffled", "run_simd", "within"),
               ("2019-08-30-shuffled", "run_simd", "within"), ("cluster", "book", "lead"))
    for obs in OBSERVERS:
        labels = ["yes" if summary["comparisons"][f"{k}/{obs}"][base][test] else "no"
                  for k, base, test in screens]
        lines.append(f"| {obs} | " + " | ".join(labels) + " |")
    lines += ["", "## Time per input frame", "",
             "Each cell is the median of three session medians in nanoseconds. Lower is better.", "",
             "| Stream | Observer | itch-book | Run + SSSE3 | Split | Fused |",
             "|---|---|---:|---:|---:|---:|"]
    for key in summary["comparisons"]:
        case, obs = key.split("/")
        ns = [median(median(r[case][obs + "_" + p]["times"]) for r in runs) for p in PATHS]
        lines.append(f"| {case} | {obs} | " + " | ".join(f"{t:.3f}" for t in ns) + " |")
    lines += ["", "## Paired Fused time divided by control time", "",
              "Ratios below one favor Fused. A lead requires ≤0.95× in all three sessions and at least "
              "18 faster pairs. Within means every session ratio is ≤1.05×. "
              "The screens apply separately to each comparison.", "",
              "| Stream | Observer | Control | Session ratios | Median | Faster | Screen |",
              "|---|---|---|---:|---:|---:|---|"]
    for key, comparisons in summary["comparisons"].items():
        case, obs = key.split("/")
        for base, row in comparisons.items():
            values = " / ".join(f"{v:.4f}" for v in row["ratios"])
            screen = "lead" if row["lead"] else "within" if row["within"] else "outside"
            lines.append(f"| {case} | {obs} | {base} | {values} | {row['median']:.4f}× "
                         f"| {row['wins']}/24 | {screen} |")
    lines += ["", "## What changed", "", f"""\
The uniform observer reuses the four timed binaries, checked against [their hashes](measurements.zip).
For the varied observer, [consumer.py](consumer.py) changes only `Trace::match` in a disposable
copy of the [harness](../itch-comparison/verify.hpp). Both observers update the same four
64-bit words from tag, stock locate, timestamp, shares and match number. Both count events.
The uniform update rotates a word left by 13 then adds the field and one, modulo 2⁶⁴.
Tag and match number share word zero. Varied keeps the header updates and all E updates.
For C, XOR shares and match number into their respective words, then rotate by 7 and 19.
For P, add instead, then rotate by 17 and 5. Clang is free to inline and combine operations.\nChanging arithmetic can affect both callback cost and the generated decoder code.

All streams are synthetic. `rate-10000` interleaves E/C/P, `cluster` groups a separate
100%-selected stream by tag within 128-frame windows, and the two sparse streams use shuffled historical
frequencies. Offline verification regenerates each input and ordered 21-byte event trace,
checks both hashes and computes the varied observer independently in Python.
Every process must match the reference counts, byte size and four final words.

## Measurement and replication

{plan["compiler"]["version"]}, `{' '.join(plan["flags"])}`, {plan["runs"][0]["host"]["model"]}.
Three sequential pinned sessions use CPUs {cpus}. Each stream and session gets a randomized
eight-treatment Williams square. Each of eight blocks runs all eight combinations in fresh
processes. Positions and ordered adjacent pairs within each stream's square are balanced. Seeds and
raw outputs are in [consumer.zip](consumer.zip). The first session of the [main study](PROTOCOL.md)
showed high within-process variation, so we doubled the calibration target for this follow-up.
Double passes to ≥12 ms, warm up once and take the median of five batches divided by passes
and frames. Keep the same warning thresholds. Evaluate each observer separately. Results from
the two collections are never pooled.
For each session exponentiate the median of eight paired log ratios. Report the median of
three session ratios and count faster pairs across all 24 blocks. Quality flags affected
{flags} of 768 processes. All remain in the results. This sensitivity test measures replay
throughput including the observer on one host. It cannot predict arbitrary strategy callbacks.

Run from `research/itch-dense`. For fresh timings, use the build directory and archive
from the same dense run. Choose three distinct available CPUs and a new output directory.

```sh
python3 consumer.py verify
python3 consumer.py collect --work results/build --main measurements.zip --out results/new-consumer --cpus {cpus}
python3 consumer.py verify results/new-consumer/consumer.zip
```"""]
    return "\n".join(lines) + "\n"


def verify(archive, main, write=False):
    data = E.read_zip(archive)
    check(set(data) == FILES, "Incorrect archive members")
    build = dense.verify(main)[0]["build"]
    summary = reduce_runs(data, main, build)
    check(prior.consistent(json.loads(data["summary.json"]), summary), "Summary mismatch")
    doc = archive.with_name("CONSUMER.md")
    text = report(json.loads(data["plan.json"]), summary)
    if write:
        doc.write_text(text)
    check(doc.read_text() == text, "Report drift")
    print("Verified", archive, a.sha(archive), "and", doc)
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    subs = cli.add_subparsers(dest="action", required=True)
    collect_cli = subs.add_parser("collect", help="Build varied observers and time all 768 processes")
    collect_cli.add_argument("--work", type=Path, required=True, help="Existing dense build")
    collect_cli.add_argument("--out", type=Path, required=True, help="New output directory")
    collect_cli.add_argument("--cpus", type=int, nargs=3, required=True)
    collect_cli.add_argument("--clang", default="clang++-19")
    verify_cli = subs.add_parser("verify", help="Validate archives and adjacent CONSUMER.md offline")
    verify_cli.add_argument("archive", nargs="?", type=Path, default=HERE / "consumer.zip")
    for cmd in (collect_cli, verify_cli):
        cmd.add_argument("--main", type=Path, default=dense.ARCHIVE, help="Matching dense archive")
    args = cli.parse_args()
    if args.action == "collect":
        collect(args.work.resolve(), args.out.resolve(), args.cpus, args.clang, args.main)
    else:
        verify(args.archive, args.main)

