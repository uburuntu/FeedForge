"""Follow-up on state locality. Compare bounded FIFO policies on the same Fused decoder."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import time

import latency as lab
from latency import HERE, ROOT, CC, B, E, a, b, prior, check, key, paired, estimate, REFS

LANES = ("direct", "queue8", "hint8", "hint16")
CASES = ("dense-wide", "dense-hot", "mixed-wide", "sparse-wide")
CELLS = tuple((cc, tape, "activity", 64) for cc in CC for tape in CASES)
SEEDS = (0x4649464F01, 0x4649464F02, 0x4649464F03)
STUDY = HERE / "lookahead.zip"
POLICIES = dict(queue8=(8, 0), hint8=(8, 1), hint16=(16, 1))


def schedule(i):
    saved = lab.LANES, lab.CELLS, lab.SEEDS
    try:
        lab.LANES, lab.CELLS, lab.SEEDS = LANES, CELLS, SEEDS
        return list(lab.schedule(i))
    finally:
        lab.LANES, lab.CELLS, lab.SEEDS = saved


def sources():
    return {name: a.sha(HERE/name) for name in ("lookahead.py", "pending.hpp", "test_pending.cpp")}


def transform():
    header = (HERE/"activity.hpp").read_text()
    probe = (HERE/"probe.cpp").read_text()
    check(header.count("public:") == probe.count("  const auto r = ff::replay_binary_file(w.bytes, receiver);") == 1,
          "Unexpected study layout")
    header = header.replace("public:", """public:
  void hint(std::uint16_t locate) const noexcept {
    __builtin_prefetch(&rows_[locate], 1, 3);
  }
""")
    probe = probe.replace('#include "activity.hpp"', '#include "pending.hpp"')
    probe = probe[:probe.index("struct Consumer :")] + "using Consumer = Pending;\n" + probe[probe.index("#else\nusing Consumer"):]
    probe = probe.replace("ff::replay_binary_file(w.bytes, receiver);",
                          "ff::replay_binary_file(w.bytes, receiver);\n  state.finish();")
    return {"probe.cpp": probe, "activity.hpp": header}


def setup(work, out, tools, main):
    b.validate_inputs(work)
    check(b.dense.c.toolchain(tools) == main["tools"], "Require matching compilers")
    out.mkdir(parents=True)
    bank = out / "bin"
    bank.mkdir()
    for name, text in transform().items():
        (out/name).write_text(text)
    for name in ("pending.hpp", "test_pending.cpp"):
        shutil.copyfile(HERE/name, out/name)
    cpus = sorted(os.sched_getaffinity(0))

    def compile_one(job):
        cc, policy = job
        os.sched_setaffinity(0, {cpus[jobs.index(job) % len(cpus)]})
        name = f"{cc}-{policy}-activity-release"
        exe = bank/name
        if policy == "direct":
            old = f"{cc}-fused-activity-release"
            shutil.copyfile(work/"bin"/old, exe)
            exe.chmod(0o700)
            check(a.sha(exe) == main["binaries"][old]["sha256"], "Control drift")
        else:
            depth, hint = POLICIES[policy]
            args = [f"-DFF_DEPTH={depth}", f"-DFF_HINT={hint}", "-DSTATEFUL", "-I", out, "-I", a.STUDY,
                    "-I", work/"headers/fused", "-I", ROOT/"include"]
            test = out / (name+"-test")
            sp.run([tools[cc], "-std=c++23", *a.SAN, *args, out/"test_pending.cpp", "-o", test], check=True)
            sp.run([test], check=True)
            sp.run([tools[cc], *a.FAST, *args, out/"probe.cpp", "-o", exe], check=True)
        return name, {"sha256": a.sha(exe)}
    jobs = [(cc, lane) for cc in CC for lane in LANES]
    with ThreadPoolExecutor(max_workers=3) as pool:
        return dict(pool.map(compile_one, jobs))


def metadata(plan, i, cpu, slot):
    # No pressure scan here. All jobs are matched 64-frame activity scans.
    return dict(lab.metadata(plan, i, cpu, slot), compete=False)


def reduce_runs(main, files):
    plan = json.loads(files["plan.json"])
    check(plan["sources"] == sources() and plan["seeds"] == list(SEEDS) and plan["flags"] == a.FAST
          and plan["policies"] == {k: list(v) for k, v in POLICIES.items()}, "Protocol drift")
    bins = plan["binaries"]
    check(set(bins) == {f"{cc}-{l}-activity-release" for cc in CC for l in LANES}
          and all(re.fullmatch("[0-9a-f]{64}", r["sha256"]) for r in bins.values()), "Missing executable")
    for cc in CC:
        check(bins[f"{cc}-direct-activity-release"]["sha256"] ==
              main["binaries"][f"{cc}-fused-activity-release"]["sha256"], "Direct control mismatch")
    sessions = plan["sessions"]
    check(len(sessions) == len({r["host"]["cpu"] for r in sessions}) == 3, "Missing CPU")
    runs = []
    for i, record in enumerate(sessions, 1):
        cpu = record["host"]["cpu"]
        check(record["before"]["affinity"] == record["after"]["affinity"] == [cpu]
              and record["elapsed"] > 0, "Affinity drift")
        cells, aux = {}, set()
        for slot, row in zip(schedule(i), E.jsonl(files[f"run-{i}.jsonl"]), strict=True):
            aux.add(row["aux"])
            rec = lab.process(row, metadata(plan, i, cpu, slot))
            cells.setdefault(key(slot[0]), {}).setdefault(slot[-1], []).append(rec)
        check(len(aux) == 1, "TSC_AUX drift")
        runs.append(cells)
    return runs


def collect(work, out, archive, cpus, tools):
    check(len(set(cpus)) == 3 and set(cpus) <= os.sched_getaffinity(0), "Select three CPUs")
    main = lab.verify(archive)[0]["build"]
    plan = dict(main=a.sha(archive), sources=sources(), policies=POLICIES, seeds=list(SEEDS), flags=a.FAST,
                sessions=[], binaries=setup(work, out, tools, main))

    def intact():
        check(plan["sources"] == sources() and plan["main"] == a.sha(archive) and
              b.dense.tree_hashes(out/"bin") == {k: v["sha256"] for k, v in plan["binaries"].items()},
              "Evidence changed")
        b.validate_inputs(work)

    intact()
    for i, cpu in enumerate(cpus, 1):
        os.sched_setaffinity(0, {cpu})
        host = prior.machine(cpu)
        time.sleep(2)
        before = prior.snapshot()
        start = time.monotonic()
        with (out/f"run-{i}.jsonl").open("x", buffering=1) as f:
            for j, slot in enumerate(schedule(i)):
                m = metadata(plan, i, cpu, slot)
                if j % 32 == 0:
                    print(prior.utc(), "session", i, "block", m["block"], flush=True)
                check(os.sched_getaffinity(0) == {cpu}, "Affinity changed")
                row = b.execute(out/"bin"/m["exe"], work, m["tape"], 64, m["phase"], False)
                row.update(m)
                lab.process(row, m)
                f.write(json.dumps(row, separators=(",", ":"))+"\n")
        plan["sessions"].append(dict(host=host, before=before, after=prior.snapshot(),
                                     elapsed=time.monotonic()-start))
        B.write(out/"plan.json", plan)
    intact()
    files = {name: (out/name).read_bytes() for name in ("plan.json", "run-1.jsonl", "run-2.jsonl", "run-3.jsonl")}
    B.write(out/"summary.json", reduce_runs(main, files))
    files["summary.json"] = (out/"summary.json").read_bytes()
    E.write_zip(out/"lookahead.zip", files)
    verify(out/"lookahead.zip", archive)


def verify(path=STUDY, archive=lab.ARCHIVE, build=None):
    files = E.read_zip(path)
    check(set(files) == {"plan.json", "run-1.jsonl", "run-2.jsonl", "run-3.jsonl", "summary.json"}
          and json.loads(files["plan.json"])["main"] == a.sha(archive), "Mismatched evidence")
    runs = reduce_runs(build or lab.verify(archive)[0]["build"], files)
    check(prior.consistent(json.loads(files["summary.json"]), runs), "Inconsistent callback study")
    return runs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--main", type=Path, default=lab.ARCHIVE)
    sub = parser.add_subparsers(dest="action", required=True)
    run = sub.add_parser("collect")
    run.add_argument("--work", type=Path, required=True)
    run.add_argument("--out", type=Path, required=True)
    run.add_argument("--cpus", nargs=3, type=int, required=True)
    run.add_argument("--gcc", default="g++")
    run.add_argument("--clang", default="clang++-19")
    sub.add_parser("verify").add_argument("archive", type=Path, nargs="?", default=STUDY)
    args = parser.parse_args()
    if args.action == "collect":
        collect(args.work.resolve(), args.out.resolve(), args.main, args.cpus, dict(clang=args.clang, gcc=args.gcc))
    else:
        verify(args.archive, args.main)
        print("Verified 384 bounded update trials")
