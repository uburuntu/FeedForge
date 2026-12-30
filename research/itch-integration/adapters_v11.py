"""Generate production headers and rebuild the original adapters against pinned controls."""
from itertools import product
import json
from pathlib import Path
import shutil
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
DENSE = HERE.parent / "itch-dense"
LATENCY = HERE.parent / "itch-latency"
sys.path[:0] = [str(DENSE), str(LATENCY)]

import consumer
from consumer import a, check, prior
from cases import inputs
from preflight import sources

ROOT, STUDY = a.ROOT, a.STUDY
PREVIOUS = "4e7e085da685c445cf75e65185516acc4af4a9ea"
PINS = json.loads((DENSE / "headers.json").read_bytes())["headers"]
LANES = ("default", "replay", "research", "book")
DENSE_CASE = "rate-10000"
DEC = "2019-12-30-shuffled"
PRIMARY = (DEC, "2019-08-30-shuffled", DENSE_CASE)
WORKLOADS = {"matches": (*PRIMARY, "rate-0"), "varied": (DENSE_CASE,),
             "activity": (DENSE_CASE,), "orders": (DEC, "2019-12-30-grouped")}
CELLS = [(cc, obs, case) for cc, obs in product(a.CC, WORKLOADS) for case in WORKLOADS[obs]]
TARGETS = list(product(a.CC, WORKLOADS, LANES))


def projection(observer):
    return "orders" if observer == "orders" else "matches"


def identity():
    # Keep the host compiler's source snapshot separately, so future edits to
    # feedforgec don't invalidate already published measurements.
    files = [HERE / n for n in ("adapters_v11.py", "PROTOCOL.md")]
    files.extend(STUDY / n for n in ("feedforge.cpp", "book.cpp", "driver.hpp", "timing.hpp",
                                    "verify.hpp", "escape.cpp", "corpus.py", "reference.py",
                                    "analyze.py", "mixes.json", "narrow.toml"))
    files.extend([LATENCY / "activity.hpp", LATENCY / "oracle.py", DENSE / "consumer.py",
                  DENSE / "headers.json", HERE.parent / "itch-sparse/references.json"])
    return dict(flags=a.FAST, pins=a.PINS, previous=PREVIOUS,
                sources={str(p.relative_to(ROOT)): a.sha(p) for p in files})


def generate_controls(work, gcc, cache):
    if cache:
        for folder in ("deps", "inputs"):
            (work / folder).symlink_to(cache / folder, target_is_directory=True)
        return cache / "headers"
    # Generate the historical controls in their original source tree. The
    # current compiler never sees the temporary emitter patches.
    deps = sources(work / "deps", {**a.PINS, "old": ["uburuntu/FeedForge", PREVIOUS]})
    inputs(work / "inputs")
    script = """
from pathlib import Path
import sys, emit
work, gcc = Path(sys.argv[1]), sys.argv[2]
emit.variants.generate(work / 'headers', emit.ROOT, work / 'deps/toml', gcc)
emit.generate(work, gcc)
"""
    sp.run([sys.executable, "-c", script, work, gcc], cwd=deps["old"] / "research/itch-dense", check=True)
    return work / "headers"


def check_inputs(work):
    for name, (_, revision) in a.PINS.items():
        dep = work / "deps" / name
        check(sp.check_output(["git", "rev-parse", "HEAD"], cwd=dep, text=True).strip() == revision
              and not sp.check_output(["git", "status", "--porcelain"], cwd=dep), "Dependency drift")
    for case in {c for _, _, c in CELLS}:
        check(a.sha(a.input_file(work, case)) == a.REFS[case]["sha256"], f"Input changed: {case}")


def generate(work, compiler, controls):
    headers = work / "headers"
    result = {}
    schema = ROOT / "schemas/nasdaq/totalview_itch_5_0.toml"
    for proj, name in a.HEADERS.items():
        source = STUDY / "narrow.toml" if proj == "matches" else ROOT / "pipelines/order_events.toml"
        replay = work / f"{proj}.toml"
        replay.write_text(source.read_text().replace('"portable_checked"', '"replay_checked"'))
        for lane, pipeline in (("default", source), ("replay", replay), ("research", None)):
            header = headers / lane / name
            header.parent.mkdir(parents=True, exist_ok=True)
            if pipeline:
                sp.run([compiler, "compile", "--schema", schema, "--pipeline", pipeline,
                        "--output", header], check=True)
            else:
                path = ("fused" if proj == "matches" else "table") / name
                shutil.copyfile(controls / path, header)
                check(a.sha(header) == PINS[str(path)], "Historical header mismatch")
            if lane == "default":
                normalized = header.read_bytes().replace(b"1.1.0", b"1.0.0")
                check(a.digest(normalized) == PINS[f"switch/{name}"], "Default changed beyond version")
            result[f"{proj}/{lane}"] = dict(sha256=a.sha(header), bytes=header.stat().st_size)
        check(result[f"{proj}/default"] != result[f"{proj}/replay"], "No new profile")
    return result


def timed_driver():
    # Bracket only the measured loops. No thread-clock syscall runs between
    # steady-clock samples. The existing input checks remain outside both.
    text = (STUDY / "timing.hpp").read_text()
    text = text.replace("const auto batch = ", """const auto thread_ns = [] {
    timespec ts{};
    if (clock_gettime(CLOCK_THREAD_CPUTIME_ID, &ts))
      throw std::runtime_error("thread clock unavailable");
    return 1000000000ULL * ts.tv_sec + ts.tv_nsec;
  };
  std::vector<std::uint64_t> cpu;
  cpu.reserve(samples);
  const auto batch = """)
    text = text.replace("std::size_t passes) {", "std::size_t passes, bool record = false) {")
    text = text.replace("const auto start = steady_clock::now();",
                        "auto before = thread_ns();\n    const auto start = steady_clock::now();")
    text = text.replace("    check_input();\n    if (elapsed",
                        "    if (record) cpu.push_back(thread_ns() - before);\n    check_input();\n    if (elapsed")
    text = text.replace("elapsed : measured)\n    elapsed = batch(passes);",
                        "elapsed : measured)\n    elapsed = batch(passes, true);")
    text = text.replace("  numbers(measured);", r'''  numbers(measured);
  std::cout << ",\"cpu_samples\":";
  numbers(cpu);''')
    return "#include <time.h>\n" + text


def observer_sources(work):
    for observer in WORKLOADS:
        dest = work / observer
        dest.mkdir()
        for name in ("feedforge.cpp", "book.cpp", "driver.hpp", "verify.hpp"):
            shutil.copyfile(STUDY / name, dest / name)
        (dest / "timing.hpp").write_text(timed_driver())
        if observer == "varied":
            (dest / "verify.hpp").write_bytes(consumer.observer())
        if observer != "activity":
            continue
        # Preserve all four common observer words. The persistent table starts
        # zeroed before calibration. Hash all rows once after the last batch.
        shutil.copyfile(LATENCY / "activity.hpp", dest / "activity.hpp")
        text = (STUDY / "verify.hpp").read_text()
        hook = "    header(type, locate, ns);\n    put(3, shares, 4);"
        check(text.count(hook) == 1, "Match callback moved")
        text = text.replace(hook, hook + "\n    activity.match(type, locate, ns, shares, id);")
        (dest / "verify.hpp").write_text('#include "activity.hpp"\nActivity activity(65536);\n' + text)
        timer = dest / "timing.hpp"
        text = timer.read_text()
        hook = "  numbers(cpu);"
        check(text.count(hook) == 1, "Timer changed")
        timer.write_text(text.replace(hook, hook + '\n  std::cout << ",\\"digest\\":" << activity.digest();'))


def name(target):
    return "-".join(target)


def compile_one(work, cxx, target, kind):
    import resource
    _, observer, lane = target
    flags = a.command(work, projection(observer), lane, kind)
    source = work / observer / flags.pop().name
    # Time the consumer translation unit only. escape.cpp is shared and
    # separately compiled without LTO.
    if kind == "timed":
        flags.remove(STUDY / "escape.cpp")
    obj = work / (name(target) + (".o" if kind == "timed" else "-trace.o"))
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    sp.run([cxx, *flags, "-c", source, "-o", obj], check=True)
    end = resource.getrusage(resource.RUSAGE_CHILDREN)
    return round(1e3 * (end.ru_utime - usage.ru_utime + end.ru_stime - usage.ru_stime), 3)


def build_binaries(work, compilers, pilot, jobs):
    from concurrent.futures import ProcessPoolExecutor
    observer_sources(work)
    out = work / "bin"
    out.mkdir()
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        for cc, cxx in compilers.items():
            sp.run([cxx, *a.FAST, "-c", STUDY / "escape.cpp", "-o", work / f"escape-{cc}.o"],
                   check=True)
        targets = [(cc, observer, lane) for observer, cc, lane in product(WORKLOADS, a.CC, LANES)]
        costs = {t: [] for t in targets}
        for i in range(1 if pilot else 3):
            tasks = [(t, pool.submit(compile_one, work, compilers[t[0]], t, "timed"))
                    for t in targets[i:] + targets[:i] if not i or t[1] in ("matches", "orders")]
            for t, job in tasks:
                costs[t].append(job.result())
            print("Consumer compile pass", i+1, flush=True)
        trace_jobs = {t: pool.submit(compile_one, work, compilers[t[0]], t, "trace")
                      for t in targets if t[1] in ("matches", "orders") and not pilot}
        bins = {}
        for target in targets:
            cc, observer, lane = target
            cxx = compilers[cc]
            exe = out / name(target)
            obj = work / (exe.name + ".o")
            sp.run([cxx, *a.FAST, obj, work / f"escape-{cc}.o", "-o", exe], check=True)
            sections = sp.check_output(["size", "-A", exe], text=True).splitlines()
            sizes = {p[0]: int(p[1]) for line in sections
                     if (p := line.split()) and p[0] in (".text", ".rodata")}
            bins[exe.name] = dict(sha256=a.sha(exe), sections=sizes, cpu_ms=costs[target])
        for target, job in trace_jobs.items():
            job.result()
            cc, observer, lane = target
            obj = work / (name(target) + "-trace.o")
            trace = work / "trace"
            sp.run([compilers[cc], *a.FAST, obj, "-o", trace], check=True)
            hashes = {}
            for case in WORKLOADS[observer]:
                ref = a.REFS[case][observer]
                args = [str(ref["reference"][k]) for k in ("frames", "events")]
                with a.input_file(work, case).open("rb") as src:
                    hashes[case] = a.digest(sp.check_output([trace, *args], stdin=src))
                check(hashes[case] == ref["trace_sha256"], "Ordered trace drift")
            bins[name(target)]["traces"] = hashes
    return bins
