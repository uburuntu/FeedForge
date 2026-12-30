"""Measure and independently reduce one-shot generated ITCH replay."""
import argparse
from functools import cache
from itertools import product
import json
import os
from pathlib import Path
import re
from statistics import median
import subprocess as sp
import time

from adapters_v11 import (a, prior, consumer, check, identity, generate_controls, check_inputs,
                          generate, build_binaries, projection, name, LANES, DENSE_CASE, CELLS,
                          HERE, ROOT, PRIMARY, TARGETS, WORKLOADS, PINS)
from analyze import validate, process_time
from corpus import fixtures, materialize, mixed, splitmix64
from inputs import sweep_mix, FRAMES
from measure import ratio
import oracle

CONFIG = dict(target_ns=6_000_000, warmups=1, samples=5, floor_ns=3_000_000)
PILOT = dict(target_ns=3_000_000, warmups=1, samples=3, floor_ns=1_500_000)
ARCHIVE = HERE / "measurements.zip"


def schedule(session):
    # Session 0 is reserved for exploratory runs. Each complete square
    # balances positions as well as all 12 ordered adjacent pairs.
    rng = splitmix64(0xFEE11000 + session)
    for cycle in range(2 if session else 1):
        orders = {}
        for cell in CELLS:
            lanes = sorted(LANES, key=lambda _: next(rng))
            square = [[lanes[(j + i) % 4] for j in (0, 1, 3, 2)] for i in range(4)]
            orders[cell] = sorted(square, key=lambda _: next(rng))
        for i in range(4):
            for cell in sorted(CELLS, key=lambda _: next(rng)):
                for pos, lane in enumerate(orders[cell][i], 1):
                    yield *cell, session, cycle * 4 + i + 1, pos, lane


def metadata(slot, bins, cpu):
    cc, obs, case, session, block, position, lane = slot
    return dict(cc=cc, observer=obs, case=case, session=session, block=block, position=position,
                cpu=cpu, lane=lane, binary=bins[name((cc, obs, lane))]["sha256"],
                sha256=a.REFS[case]["sha256"])


def run(work, bins, session, cpu, destination):
    config = CONFIG if session else PILOT
    with destination.open("x", buffering=1) as out:
        for slot in schedule(session):
            cc, obs, case, _, block, pos, lane = slot
            if pos == 1 and slot[:3] == CELLS[0]:
                print(prior.utc(), "session", session, "block", block, flush=True)
            check(os.sched_getaffinity(0) == {cpu}, "Affinity changed")
            ref = a.REFS[case][projection(obs)]["reference"]
            args = (ref["frames"], ref["events"], config["target_ns"],
                    config["warmups"], config["samples"])
            exe = work / "bin" / name((cc, obs, lane))
            raw = sp.check_output([exe, a.input_file(work, case), *map(str, args)])
            row = {**metadata(slot, bins, cpu), **json.loads(raw)}
            out.write(json.dumps(row, separators=(",", ":")) + "\n")


@cache
def dense_bytes():
    mix = dict(sweep_mix(10000), seed=0x5357454550)
    data, _, _ = materialize(mixed(fixtures(ROOT), mix, FRAMES, False))
    check(a.digest(data) == a.REFS[DENSE_CASE]["sha256"], "Dense input changed")
    return data


@cache
def digest(passes):
    return oracle.expected(dense_bytes(), passes)["digest"]


def check_row(row, slot, bins, cpu):
    _, obs, case, session, *_ = slot
    config = CONFIG if session else PILOT
    validate(row if session else dict(row, session=4), (session or 4, *slot[4:]), config, allow_zero_events=True)
    ref = consumer.varied(case) if obs == "varied" else a.REFS[case][projection(obs)]["reference"]
    expected = {**metadata(slot, bins, cpu), **ref}
    if obs == "activity":
        # One untimed reference pass, all calibration passes and all batches.
        count = 1 + sum(n for n, _ in row["calibration"]) + row["passes"] * (
            config["samples"] + config["warmups"])
        expected["digest"] = digest(count)
    check(all(row[key] == value for key, value in expected.items()), f"Observer or identity drift {slot}")
    warnings = []
    value = process_time(row, config, warnings)
    times = row["cpu_samples"]
    check(len(times) == config["samples"] and all(type(t) is int and t > 0 for t in times),
          "Invalid thread CPU samples")
    return value, median(times) / (row["passes"] * row["frames"]), warnings


def reduce_session(raw, bins, session, cpu):
    results = {}
    for slot, row in zip(schedule(session), prior.E.jsonl(raw), strict=True):
        key = "/".join(slot[:3])
        elapsed, cpu_ns, warnings = check_row(row, slot, bins, cpu)
        lane = results.setdefault(key, {}).setdefault(slot[-1], dict(ns=[], cpu=[], flagged=[]))
        lane["ns"].append(elapsed)
        lane["cpu"].append(cpu_ns)
        if warnings:
            lane["flagged"].append(slot[4])
    return results


def aggregate(runs, clock="ns"):
    result = {}
    for key in runs[0]:
        measurements = [run[key] for run in runs]
        estimates = {lane: median(median(r[lane][clock]) for r in measurements) for lane in LANES}
        comparisons = {}
        for control in ("default", "research", "book"):
            pairs = [ratio(r["replay"][clock], r[control][clock]) for r in measurements]
            ratios = [p["ratio"] for p in pairs]
            wins = sum(p["faster"] for p in pairs)
            comparisons[control] = dict(ratios=ratios, median=median(ratios), wins=wins,
                                        lead=max(ratios) <= .95 and wins >= 18,
                                        preserved=max(ratios) <= 1.05)
        result[key] = dict(ns=estimates, vs=comparisons)
    return result


def snapshot():
    files = [ROOT / "pipelines/order_events.toml", ROOT / "schemas/nasdaq/totalview_itch_5_0.toml"]
    for folder in ("src/feedforgec", "include/feedforge"):
        files.extend(p for p in (ROOT / folder).rglob("*") if p.is_file())
    return {str(path.relative_to(ROOT)): a.sha(path) for path in sorted(files)}


def build(work, compiler, compilers, jobs, cache_dir, pilot):
    work.mkdir(parents=True)
    controls = generate_controls(work, compilers["gcc"], cache_dir)
    check_inputs(work)
    record = dict(design=identity(), snapshot=snapshot(), host_binary=a.sha(compiler),
                  tools=prior.toolchain(compilers), pilot=pilot)
    record["headers"] = generate(work, compiler, controls)
    record["bins"] = build_binaries(work, compilers, pilot, jobs)
    check(record["host_binary"] == a.sha(compiler), "Compiler drift")
    check_build(work, record)
    (work / "build.json").write_text(json.dumps(record, indent=2) + "\n")


def check_build(work, record):
    check_inputs(work)
    check(record["design"] == identity() and record["snapshot"] == snapshot(), "Source changed")
    for key, meta in record["headers"].items():
        proj, lane = key.split("/")
        path = work / "headers" / lane / a.HEADERS[proj]
        check(a.sha(path) == meta["sha256"], f"Header drift: {key}")
    for exe, meta in record["bins"].items():
        check(a.sha(work / "bin" / exe) == meta["sha256"], f"Binary drift: {exe}")


def ticks(cpu):
    fields = next(line.split() for line in Path("/proc/stat").read_text().splitlines()
                  if line.startswith(f"cpu{cpu} "))
    return list(map(int, fields[1:9]))


def delta(cpu, before):
    return [end - start for start, end in zip(before, ticks(cpu), strict=True)]


def stolen(interval):
    check(len(interval) == 8 and all(type(x) is int for x in interval)
          and sum(interval) > 0 and 0 <= interval[7] <= sum(interval), "Invalid /proc/stat")
    return interval[7] / sum(interval)


def choose(samples):
    def score(entry):
        first, second = map(stolen, entry["ticks"])
        return max(first, second), first + second, entry["cpu"]
    return min(samples, key=score)["cpu"]


def probe(cpus):
    # Idle vCPUs can show little steal until scheduled. Keep the pinned
    # candidate busy without reading a single test frame or executable.
    samples = []
    for cpu in cpus:
        os.sched_setaffinity(0, {cpu})
        spans = []
        for _ in range(2):
            before = ticks(cpu)
            until = time.monotonic() + 1
            while time.monotonic() < until:
                pass
            spans.append(delta(cpu, before))
        samples.append(dict(cpu=cpu, ticks=spans))
    return samples


def collect(work, out, cpus, pilot):
    record = json.loads((work / "build.json").read_bytes())
    check(record["pilot"] == pilot, "Pilot/reporting build mismatch")
    check_build(work, record)
    check(cpus and len(cpus) == len(set(cpus)) and set(cpus) <= os.sched_getaffinity(0),
          "Specify distinct allowed CPU candidates")
    out.mkdir(parents=True)
    files = {}
    git = ["git", "-C", ROOT]
    revision = sp.check_output([*git, "rev-parse", "HEAD"], text=True).strip()
    if not pilot:
        check(not sp.check_output([*git, "status", "--porcelain"]), "Collect from a clean checkout")
    plan = dict(build=record, config=PILOT if pilot else CONFIG, revision=revision,
                candidates=cpus, sessions=[], collector=a.sha(HERE / 'study.py'))
    for i in ([0] if pilot else [1, 2, 3]):
        samples = probe(cpus)
        cpu = choose(samples)
        print("CPU", cpu, "probe", [(e["cpu"], *map(stolen, e["ticks"])) for e in samples], flush=True)
        os.sched_setaffinity(0, {cpu})
        host = prior.machine(cpu)
        time.sleep(1)
        start = prior.snapshot()
        ticks_before = ticks(cpu)
        path = out / f"session-{i}.jsonl"
        run(work, record["bins"], i, cpu, path)
        plan["sessions"].append(dict(probe=samples, machine=host, start=start,
                                     end=prior.snapshot(), ticks=delta(cpu, ticks_before)))
        files[path.name] = path.read_bytes()
    check_build(work, record)
    if pilot:
        result = reduce_session(files["session-0.jsonl"], record["bins"], 0, cpu)
        for key in ("ns", "cpu"):
            print(table(aggregate([result], key)))
        return
    files["plan.json"] = json.dumps(plan, indent=2).encode()
    archive = out / ARCHIVE.name
    prior.E.write_zip(archive, files)
    verify(archive, out / "RESULTS.md")


def validate_build(record):
    def sha(value):
        return bool(re.fullmatch("[0-9a-f]{64}", value))
    check(record["design"] == identity() and not record["pilot"] and sha(record["host_binary"]),
          "Wrong benchmark design")
    check("src/feedforgec/emit_cpp.cpp" in record["snapshot"]
          and all(sha(x) for x in record["snapshot"].values()), "Missing source fingerprint")
    check(set(record["tools"]) == set(a.CC) and "clang" in record["tools"]["clang"]["version"].lower()
          and "clang" not in record["tools"]["gcc"]["version"].lower(), "Compiler families changed")
    for proj, name_ in a.HEADERS.items():
        for lane in ("default", "research", "replay"):
            header = record["headers"][f"{proj}/{lane}"]
            check(sha(header["sha256"]) and header["bytes"] > 0, "Missing header")
        control = "fused" if proj == "matches" else "table"
        check(record["headers"][f"{proj}/research"]["sha256"] == PINS[f"{control}/{name_}"],
              "Historical control identity changed")
    bins = record["bins"]
    check(set(bins) == {name(t) for t in TARGETS}, "Incomplete build")
    for target in TARGETS:
        obs = target[1]
        meta = bins[name(target)]
        exact = obs in ("matches", "orders")
        check(sha(meta["sha256"]) and meta["sections"][".text"] > 0 and meta["sections"][".rodata"] > 0
              and len(meta["cpu_ms"]) == (3 if exact else 1) and min(meta["cpu_ms"]) > 0,
              "Missing compiler metrics")
        if exact:
            check(meta["traces"] == {k: a.REFS[k][obs]["trace_sha256"] for k in WORKLOADS[obs]},
                  "Bad ordered traces")


def table(result):
    lines = ["| Compiler / observer / stream | Default | Replay | Research | itch-book | vs default | vs research | vs itch-book |",
             "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for key, entry in sorted(result.items()):
        cells = [key.replace("/", " / ")] + [f'{entry["ns"][lane]:.3f}' for lane in LANES]
        cells.extend(f'{c["median"]:.3f}×' for c in entry["vs"].values())
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def report(plan, runs):
    wall = aggregate(runs)
    build_info = plan["build"]
    parts = ["# Replay profile results", "[Study design](PROTOCOL.md) · [Measured revision]"
             f"(https://github.com/uburuntu/FeedForge/tree/{plan['revision']}) · [Raw observations](measurements.zip)",
             "## Wall time", "Median nanoseconds per input frame. Each ratio is Replay divided "
             "by its control in matched blocks. Lower is better. Research uses Fused for matches "
             "and Table for orders. The activity and varied observers use the matches projection.",
             table(wall), "## Running time", "Thread CPU nanoseconds per frame. Diagnostic only. "
             "The wall-time screens above take precedence.", table(aggregate(runs, "cpu")),
             "## All wall-time comparisons", "Each entry gives the three session ratios, then the "
             "number of faster pairs out of 24. **L** clears the lead screen, **P** clears only "
             "the preservation screen, **M** misses both. These are descriptive outside the "
             "comparisons specified in the protocol."]
    detail = ["| Compiler / observer / stream | vs default | vs research | vs itch-book |",
              "|---|---|---|---|"]
    for key, entry in sorted(wall.items()):
        cells = [key.replace("/", " / ")]
        for c in entry["vs"].values():
            status = "L" if c["lead"] else "P" if c["preserved"] else "M"
            cells.append(" · ".join(f"{v:.3f}" for v in c["ratios"]) + f' ({c["wins"]}) **{status}**')
        detail.append("| " + " | ".join(cells) + " |")
    parts += ["\n".join(detail), "## Host and timing quality", plan["sessions"][0]["machine"]["model"]]
    parts.extend(f'`{tool["version"]}`' for tool in build_info["tools"].values())
    for i, (meta, run_data) in enumerate(zip(plan["sessions"], runs), 1):
        flags = sum(len(v["flagged"]) for cell in run_data.values() for v in cell.values())
        parts.append(f'Session {i} ran on CPU {meta["machine"]["cpu"]}. The guest reported '
                     f'{stolen(meta["ticks"]):.1%} stolen ticks and {flags}/512 processes triggered '
                     f'at least one timing warning. All observations were kept.')
    parts += ["## Build costs", "CPU milliseconds for the consumer translation unit (median of three), "
              "plus linked executable section sizes in bytes. The peer is header-only. "
              "The generated header size column counts FeedForge output only."]
    rows = ["| Compiler | Projection | Path | Compile ms | .text | .rodata | Header |",
            "|---|---|---|---:|---:|---:|---:|"]
    for cc, obs, lane in product(a.CC, ("matches", "orders"), LANES):
        item = build_info["bins"][name((cc, obs, lane))]
        header = build_info["headers"].get(f"{obs}/{lane}", {}).get("bytes", "—")
        rows.append(f'| {cc} | {obs} | {lane} | {median(item["cpu_ms"]):.1f} | '
                    f'{item["sections"][".text"]} | {item["sections"][".rodata"]} | {header} |')
    return "\n\n".join([*parts, "\n".join(rows)]) + "\n"


def verify(archive, output=None):
    files = prior.E.read_zip(archive)
    check(set(files) == {"plan.json", *(f"session-{i}.jsonl" for i in (1, 2, 3))}, "File list changed")
    plan = json.loads(files["plan.json"])
    check(plan["config"] == CONFIG and len(plan["sessions"]) == 3
          and plan["collector"] == a.sha(HERE / "study.py")
          and re.fullmatch("[0-9a-f]{40}", plan["revision"]), "Study metadata changed")
    validate_build(plan["build"])
    runs = []
    for i, session in enumerate(plan["sessions"], 1):
        cpu = session["machine"]["cpu"]
        check([row["cpu"] for row in session["probe"]] == plan["candidates"]
              and choose(session["probe"]) == cpu
              and session["start"]["affinity"] == session["end"]["affinity"] == [cpu], "CPU mismatch")
        runs.append(reduce_session(files[f"session-{i}.jsonl"], plan["build"]["bins"], i, cpu))
    text = report(plan, runs)
    if output:
        output.write_text(text)
    else:
        check((HERE / "RESULTS.md").read_text() == text, "Published tables changed")
    print("Verified 1,536 process records, clock samples, observers and paired tables.")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    compile_cmd = commands.add_parser("build")
    compile_cmd.add_argument("--compiler", required=True, type=Path)
    compile_cmd.add_argument("--gcc", default="g++")
    compile_cmd.add_argument("--clang", default="clang++")
    compile_cmd.add_argument("--jobs", type=int, default=3)
    compile_cmd.add_argument("--cache", type=Path)
    collect_cmd = commands.add_parser("collect")
    for cmd in (compile_cmd, collect_cmd):
        cmd.add_argument("--work", type=Path, required=True)
        cmd.add_argument("--pilot", action="store_true")
    collect_cmd.add_argument("--out", type=Path, required=True)
    collect_cmd.add_argument("--cpus", type=int, nargs="+", required=True)
    verify_cmd = commands.add_parser("verify")
    verify_cmd.add_argument("archive", type=Path, nargs="?", default=ARCHIVE)
    verify_cmd.add_argument("--write", type=Path)
    args = cli.parse_args()
    if args.command == "build":
        build(args.work.resolve(), args.compiler.resolve(), dict(gcc=args.gcc, clang=args.clang),
              args.jobs, args.cache.resolve() if args.cache else None, args.pilot)
    elif args.command == "collect":
        collect(args.work.resolve(), args.out.resolve(), args.cpus, args.pilot)
    else:
        verify(args.archive, args.write)


if __name__ == "__main__":
    main()
