"""Second experiment, after the primary run exposed a cost on fast switches."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import time

import experiment as lab
import retained
from experiment import HERE, CC, PASSES, n, streams, check, prior, a, B, E, sha256

ARCHIVE = HERE / "retention.zip"
SEEDS = (0x52454301, 0x52454302, 0x52454303)
CASES = streams.CASES[:6]
LANES = ("direct", "hint16", "stage", "guard", "five", "retain")
CELLS = tuple((cc, k) for cc in CC for k in CASES)


def sources():
    return {p: a.sha(HERE / p) for p in ("recheck.py", "retained.hpp", "retained.py", "FOLLOWUP.md")}


def change(text, old, new):
    check(text.count(old) == 1, "Probe source changed")
    return text.replace(old, new)


def emit(folder):
    """Keep the primary probe frozen. Extend its policy set in a temporary build."""
    n.includes(folder)
    for name in ("prefix.hpp", "retained.hpp"):
        shutil.copyfile(HERE / name, folder / name)
    state = (HERE / "updates.hpp").read_text()
    state = change(state, '#include "prefix.hpp"', '#include "prefix.hpp"\n#include "retained.hpp"')
    state = change(state, "sample, guard, batch", "sample, guard, batch, five, retain")
    state = change(
        state, "Prefix prefix;", "Prefix prefix;\n  Retained<false> five;\n  Retained<true> retain;"
    )
    (folder / "updates.hpp").write_text(state)
    probe = (HERE / "probe.cpp").read_text()
    probe = change(
        probe,
        "  if constexpr (P == Path::sample ||",
        """  if constexpr (P == Path::five || P == Path::retain) {
    bool buffered;
    if constexpr (P == Path::five)
      buffered = state.five.choose(w.bytes);
    else
      buffered = state.retain.choose(w.bytes);
    return buffered ? replay<Path::stage>(w,state) : replay<Path::direct>(w,state);
  } else if constexpr (P == Path::sample ||""",
    )
    probe = change(
        probe,
        "const bool route = P == Path::hint16",
        """const bool route = P == Path::five ? state.five.deferred :
                         P == Path::retain ? state.retain.deferred : P == Path::hint16""",
    )
    probe = change(
        probe,
        '  if (lane == "sample")',
        """  if (lane == "five")
    return run<Path::five>(argv[1],phase,argv[4]);
  if (lane == "retain")
    return run<Path::retain>(argv[1],phase,argv[4]);
  if (lane == "sample")""",
    )
    (folder / "probe.cpp").write_text(probe)


def schedule(session):
    rng = prior.measure.splitmix64(SEEDS[session - 1])
    squares = {}
    for cell in CELLS:
        names = sorted(LANES, key=lambda _: next(rng))
        rows = [[names[(i + j) % 6] for j in (0, 1, 5, 2, 4, 3)] for i in range(6)]
        squares[cell] = sorted(rows, key=lambda _: next(rng))
    for block in range(6):
        for cell in sorted(CELLS, key=lambda _: next(rng)):
            for pos, lane in enumerate(squares[cell][block]):
                yield cell, block, pos, lane


def oracle(data):
    return {
        k: n.pack(retained.choices(data, PASSES + 1, k == "retain")[streams.WINDOWS :]).hex()
        for k in ("five", "retain")
    }


def profile(build, case, policy):
    # All three adaptive paths implement the same direct/stage dispatch.
    # Reuse the primary Guard checks with each policy's own expected bits.
    ref = build["refs"][case]
    if policy in ("five", "retain"):
        return dict(ref, routes={"guard": ref["routes"][policy]}), "guard"
    return ref, policy


def trial(build, i, cpu, slot):
    (cc, case), block, pos, policy = slot
    ref, lane = profile(build, case, policy)
    meta = lab.metadata(build, i, cpu, ((cc, case), block, pos, lane))
    return dict(meta, policy=policy), ref


def setup(main, work, out, tools):
    n.intact(work, main)
    check(n.dense.c.toolchain(tools) == main["tools"], "Compiler drift")
    out.mkdir(parents=True)
    emit(out / "inc")
    (out / "bin").mkdir()
    (out / "inputs").mkdir()
    refs = {}
    for case in CASES:
        for ext in (".bin", ".groups"):
            name = case + ext
            shutil.copyfile(work / "inputs" / name, out / "inputs" / name)
        r = main["refs"][case]
        refs[case] = dict(
            r, routes={**r["routes"], **oracle((out / "inputs" / (case + ".bin")).read_bytes())}
        )
    build = dict(refs=refs, flags=n.FLAGS, tools=main["tools"])
    cpus = sorted(os.sched_getaffinity(0))
    jobs = [(cc, kind) for cc in CC for kind in n.b.KINDS]

    def make(job):
        cc, kind = job
        os.sched_setaffinity(0, {cpus[jobs.index(job) % len(cpus)]})
        name = f"{cc}-fused-{kind}"
        exe = out / "bin" / name
        sp.run(
            [
                tools[cc],
                *n.FLAGS[kind],
                "-I",
                work / "headers/fused",
                "-I",
                n.ROOT / "include",
                out / "inc/probe.cpp",
                "-o",
                exe,
            ],
            check=True,
        )
        cases = CASES if kind == "verify" else ("fast",)
        for policy in LANES:
            for case in cases:
                row = n.execute(out, name, policy, case, 0)
                ref, lane = profile(build, case, policy)
                check((row["output"], row["routes"]) == n.outcomes(ref, kind, lane), "Preflight failed")
        print("Checked", name, flush=True)
        return name, dict(sha=a.sha(exe), calls=len(cases) * len(LANES))

    with ThreadPoolExecutor(max_workers=4) as pool:
        build["bins"] = dict(pool.map(make, jobs))
    return build


def verify(path=ARCHIVE, main=lab.ARCHIVE, original=None, inputs=False):
    files = E.read_zip(path)
    check(
        set(files) == {"plan.json", "run-1.jsonl", "run-2.jsonl", "run-3.jsonl", "summary.json"},
        "Members",
    )
    plan = json.loads(files["plan.json"])
    check(
        plan["main"] == a.sha(main) and plan["sources"] == sources() and plan["seeds"] == list(SEEDS),
        "Study drift",
    )
    baseline = original or lab.verify(main)[0]["build"]
    build = plan["build"]
    check(
        build["tools"] == baseline["tools"]
        and build["flags"] == n.FLAGS
        and set(build["bins"]) == {f"{c}-fused-{k}" for c in CC for k in n.b.KINDS},
        "Build drift",
    )
    for name, entry in build["bins"].items():
        check(
            len(bytes.fromhex(entry["sha"])) == 32
            and entry["calls"] == len(LANES) * (len(CASES) if name.endswith("verify") else 1),
            "Preflight",
        )
    for case in CASES:
        r = build["refs"][case]
        base = baseline["refs"][case]
        check(
            dict(r, routes=base["routes"]) == base
            and all(r["routes"][p] == base["routes"][p] for p in ("sample", "guard")),
            "Control drift",
        )
        if inputs:
            check(r["routes"] == {**base["routes"], **oracle(streams.make(case))}, "Wrong route oracle")
    summary = reduce_runs(plan, files)
    check(prior.consistent(json.loads(files["summary.json"]), summary), "Summary mismatch")
    return plan, summary


def reduce_runs(plan, files):
    sessions = plan["sessions"]
    check(len(sessions) == len({s["host"]["cpu"] for s in sessions}) == 3, "Missing CPU")
    runs = []
    for i, s in enumerate(sessions, 1):
        cpu = s["host"]["cpu"]
        check(
            s["before"]["affinity"] == s["after"]["affinity"] == [cpu] and s["elapsed"] > 0,
            "Affinity drift",
        )
        cells, aux = {}, set()
        for slot, row in zip(schedule(i), E.jsonl(files[f"run-{i}.jsonl"]), strict=True):
            meta, ref = trial(plan["build"], i, cpu, slot)
            aux.add(row["aux"])
            rec = lab.process(row, meta, ref)
            cells.setdefault("/".join(slot[0]), {}).setdefault(meta["policy"], []).append(rec)
        check(len(aux) == 1, "Clock changed")
        runs.append(cells)
    return runs


def collect(main, work, out, tools, cpus):
    check(len(cpus) == len(set(cpus)) == 3 and set(cpus) <= os.sched_getaffinity(0), "Need three CPUs")
    revision = prior.checkout()
    baseline = lab.verify(main)[0]["build"]
    build = setup(baseline, work, out, tools)
    plan = dict(
        build=build,
        revision=revision,
        main=a.sha(main),
        sources=sources(),
        seeds=list(SEEDS),
        sessions=[],
    )

    def intact():
        check(
            prior.checkout() == revision
            and sources() == plan["sources"]
            and a.sha(main) == plan["main"]
            and n.dense.tree_hashes(out / "bin") == {k: v["sha"] for k, v in build["bins"].items()},
            "Drift",
        )
        for case in CASES:
            check(
                a.sha(out / "inputs" / (case + ".bin")) == build["refs"][case]["sha"]
                and (out / "inputs" / (case + ".groups")).read_bytes() == n.groups(case),
                "Input drift",
            )

    intact()
    for i, cpu in enumerate(cpus, 1):
        os.sched_setaffinity(0, {cpu})
        host = prior.machine(cpu)
        time.sleep(2)
        before = prior.snapshot()
        start = time.monotonic()
        with (out / f"run-{i}.jsonl").open("x", buffering=1) as f:
            for j, slot in enumerate(schedule(i)):
                meta, ref = trial(build, i, cpu, slot)
                if j % 72 == 0:
                    print(prior.utc(), "session", i, "block", meta["block"], flush=True)
                check(os.sched_getaffinity(0) == {cpu}, "Changed CPU")
                row = n.execute(out, meta["exe"], meta["policy"], meta["case"], meta["phase"])
                check(
                    set(row).isdisjoint(meta) and row["routes"] == n.decisions(ref, meta["lane"]),
                    "Bad routes or metadata",
                )
                row["routes"] = sha256(bytes.fromhex(row["routes"])).hexdigest()
                row.update(meta)
                lab.process(row, meta, ref)
                f.write(json.dumps(row, separators=(",", ":")) + "\n")
        plan["sessions"].append(
            dict(host=host, before=before, after=prior.snapshot(), elapsed=time.monotonic() - start)
        )
        B.write(out / "plan.json", plan)
        intact()
    files = {p.name: p.read_bytes() for p in sorted(out.iterdir()) if p.is_file()}
    files["summary.json"] = json.dumps(reduce_runs(plan, files), separators=(",", ":")).encode()
    (out / "summary.json").write_bytes(files["summary.json"])
    E.write_zip(out / "retention.zip", files)
    verify(out / "retention.zip", main, baseline, True)
    print("Verified", a.sha(out / "retention.zip"))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--main", type=Path, default=lab.ARCHIVE)
    sub = cli.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("collect")
    run.add_argument("--work", type=Path, required=True)
    run.add_argument("--out", type=Path, required=True)
    run.add_argument("--cpus", type=int, nargs=3, required=True)
    run.add_argument("--gcc", default="g++")
    run.add_argument("--clang", default="clang++-19")
    sub.add_parser("verify").add_argument("archive", type=Path, nargs="?", default=ARCHIVE)
    args = cli.parse_args()
    if args.cmd == "verify":
        verify(args.archive, args.main, inputs=True)
        print("Verified all 1,296 follow-up processes")
    else:
        collect(
            args.main,
            args.work.resolve(),
            args.out.resolve(),
            dict(gcc=args.gcc, clang=args.clang),
            args.cpus,
        )
