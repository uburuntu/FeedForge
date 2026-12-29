"""Exact-width timestamp probes and a one-alias intervention in the generated orders decoder."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import itertools
import json
from math import exp, log
from pathlib import Path
import re
from statistics import median
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
STUDY = ROOT / "research/itch-comparison"
sys.path.insert(0, str(STUDY))
from analyze import process_time, validate
from corpus import MIXES, check, fixtures, mixed, materialize, splitmix64
from reference import reference

HEADER = Path("feedforge/generated/nasdaq/itch50_order_events.hpp")
HEADER_PIN = "5f00a272f1841fb229939dd07d30751287e87c561ecfbaa75664be463a759f00"
READERS = ("stock", "split42", "split24", "overlap44")
FAMILIES = ("gcc", "clang")
OFFSETS = (0, 1, 56, 58, 59, 60, 61, 62, 63)
CASES = tuple(f"offset-{n:02}" for n in OFFSETS) + ("shuffled", "grouped")
FLAGS = ["-std=c++23", "-O3", "-DNDEBUG", "-fno-lto", "-DITCH_TIMED"]
SERIES = dict(target_ns=2_500_000, warmups=2, samples=5, floor_ns=1_250_000)
ROUNDS = 8


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, obj):
    path.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n")


def sources():
    files = [HERE / n for n in ("experiment.py", "probe.cpp", "readers.hpp", "bounds.cpp")]
    files.extend(STUDY / n for n in ("feedforge.cpp", "timing.hpp", "escape.cpp", "driver.hpp",
                                    "verify.hpp", "corpus.py", "reference.py", "analyze.py", "mixes.json"))
    files.append(ROOT / "generated/include" / HEADER)
    for tree in ("include/feedforge", "tests/fixtures/itch50"):
        files.extend(f for f in (ROOT / tree).rglob("*") if f.is_file())
    return {str(f.relative_to(ROOT)): sha(f) for f in sorted(files)}


def inputs():
    rng = splitmix64(0x54494D45)
    values = [next(rng) & ((1 << 48) - 1) for _ in range(256)]
    for offset in OFFSETS:
        data = bytearray(257 * 64)
        for i, val in enumerate(values):
            p = i*64 + offset
            data[p:p+6] = val.to_bytes(6, "big")
        data[-1] = offset
        yield f"offset-{offset:02}", data, dict(frames=256, events=256, bytes=len(data),
                                               words=[sum(values), 0, 0, 0])
    for order in ("shuffled", "grouped"):
        data, _, _ = materialize(mixed(fixtures(ROOT), MIXES["2019-12-30"], 1 << 17, order == "grouped"))
        yield order, data, reference(data, "orders")


def materialize_inputs(work):
    refs = {}
    for case, data, ref in inputs():
        path = work / case
        path.write_bytes(data)
        refs[case] = dict(sha256=sha(path), reference=ref)
    return refs


def flags(cc, kind, lane):
    args = [*FLAGS, "-DREADER=" + lane]
    return args


def binary(cc, case, lane):
    return "-".join((cc, "probe" if case.startswith("offset-") else "orders", lane))


def listing(exe):
    if "-probe-" in exe.name:
        symbols = ["timestamp_once", "timestamp_walk"]
    else:
        symbols = [s.split()[-1] for s in sp.check_output(["nm", exe], text=True).splitlines()
                   if "18replay_binary_fileI" in s and re.search(r" [tTwW] ", s)]
        if not symbols:  # Inlined in some compiler versions.
            return "replay inlined or symbol unavailable\n"
    blocks = []
    for symbol in symbols:
        text = sp.check_output(["objdump", "-Mintel", "--disassemble="+symbol, exe], text=True)
        check("<"+symbol+">:" in text, f"missing symbol {symbol}")
        blocks.append(text[text.index("<"+symbol+">:"):].split("\n\n", 1)[0].strip())
    return "\n\n".join(blocks) + "\n"


def build(work, compilers):
    refs = materialize_inputs(work)
    original = ROOT / "generated/include" / HEADER
    check(sha(original) == HEADER_PIN, "unexpected stock header")
    text = original.read_text()
    alias = "using decoder = basic_decoder<feedforge::profile::portable_checked>;"
    check(text.count(alias) == 1, "unexpected decoder alias")
    patched = work / HEADER
    patched.parent.mkdir(parents=True)
    patched.write_text(text.replace(alias, "using decoder = basic_decoder<tick::Implementation>;"))
    sanitizer = ["-std=c++23", "-O1", "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                 "-fno-omit-frame-pointer", "-no-pie"]
    for cc in FAMILIES:
        exe = work / (cc + "-bounds")
        sp.run([compilers[cc], *sanitizer, "-I", ROOT / "include", HERE / "bounds.cpp",
                "-o", exe], check=True)
        sp.run([exe], check=True)

    def compile_one(task):
        cc, kind, lane = task
        name = "-".join(task)
        exe = work / name
        opts = flags(cc, kind, lane)
        headers = ROOT / "generated/include" if lane == "stock" else work
        src = HERE / "probe.cpp" if kind == "probe" else STUDY / "feedforge.cpp"
        sp.run([compilers[cc], *opts, "-I", headers, "-I", ROOT / "include", "-I", STUDY,
                "-include", HERE / "readers.hpp", src, STUDY / "escape.cpp", "-o", exe], check=True)
        asm = work / (name + ".asm")
        asm.write_text(listing(exe))
        return name, dict(sha256=sha(exe), assembly=sha(asm), flags=opts)

    with ThreadPoolExecutor(max_workers=2) as pool:
        binaries = dict(pool.map(compile_one, itertools.product(FAMILIES, ("probe", "orders"), READERS)))
    for cc, case, lane in itertools.product(FAMILIES, CASES, READERS):
        ref = refs[case]["reference"]
        row = run(work, binary(cc, case, lane), case, ref, 1, 0, 1)
        check(all(row[k] == v for k, v in ref.items()), f"{cc} {case} {lane} observer mismatch")
    write(work / "plan.json", dict(inputs=refs, sources=sources(), binaries=binaries,
                                   config=SERIES, sanitizer=sanitizer, bounds_passed=list(FAMILIES),
                                   stock=sha(original), patched=sha(patched)))


def run(work, name, case, ref, *args):
    return json.loads(sp.check_output([work / name, work / case, str(ref["frames"]),
                                       str(ref["events"]), *map(str, args)]))


def schedule():
    """Two balanced squares per workload with independently shuffled labels and rows."""
    rng = splitmix64(0x49544348)

    def permute(values):
        seq = list(values)
        for i in range(len(seq)-1, 0, -1):
            j = next(rng) % (i+1)
            seq[i], seq[j] = seq[j], seq[i]
        return seq

    cases = list(itertools.product(FAMILIES, CASES))
    for half in (0, 4):
        order = {}
        for key in cases:
            lanes = permute(READERS)
            order[key] = permute([[lanes[(i+j) % 4] for j in (0, 1, 3, 2)] for i in range(4)])
        for k in range(4):
            for key in permute(cases):
                for pos, lane in enumerate(order[key][k], 1):
                    yield (*key, half+k+1, pos, lane)


def identity(plan, slot):
    cc, case, block, pos, lane = slot
    return dict(compiler=cc, case=case, session=1, block=block, position=pos, lane=lane,
                executable=plan["binaries"][binary(cc, case, lane)]["sha256"],
                input=plan["inputs"][case]["sha256"])


def check_plan(plan, folder):
    check(plan["sources"] == sources() and plan["config"] == SERIES, "source or timing drift")
    check(hashlib.sha256(json.dumps(plan["inputs"], sort_keys=True).encode()).hexdigest() ==
          "d72c3dc4d3feed2e7f45d378de351b6475b1631788bba9c1a0ebe4b472cfdace",
          "fixture or independent reference drift")
    check(plan["bounds_passed"] == list(FAMILIES) and plan["stock"] == HEADER_PIN
          and plan["patched"] == "37219b7fa7f7d4b37022efdcba8de60e58c3e2c48a02987d1530d44876860e74",
          "decoder or bounds gate drift")
    check(len(plan["binaries"]) == 16, "binary count")
    for cc, kind, lane in itertools.product(FAMILIES, ("probe", "orders"), READERS):
        name = "-".join((cc, kind, lane))
        desc = plan["binaries"][name]
        check(re.fullmatch("[a-f0-9]{64}", desc["sha256"])
              and desc["flags"] == flags(cc, kind, lane)
              and sha(folder / (name + ".asm")) == desc["assembly"], f"build drift for {name}")


def check_row(plan, row, slot):
    info = identity(plan, slot)
    ref = plan["inputs"][slot[1]]["reference"]
    check(all(row[k] == v for k, v in {**info, **ref}.items()), f"identity or observer drift {slot}")
    validate(row, (1, *slot[2:]), SERIES)


def collect(work, out):
    plan = json.loads((work / "plan.json").read_text())
    check_plan(plan, work)
    for case in CASES:
        check(sha(work / case) == plan["inputs"][case]["sha256"], "fixture changed")
    for name in plan["binaries"]:
        asm = name + ".asm"
        (out / asm).write_bytes((work / asm).read_bytes())
    write(out / "plan.json", plan)
    with (out / "raw.jsonl").open("x") as f:
        for slot in schedule():
            cc, case, block, pos, lane = slot
            exe = binary(cc, case, lane)
            check(sha(work / exe) == plan["binaries"][exe]["sha256"], "executable changed")
            ref = plan["inputs"][case]["reference"]
            row = run(work, exe, case, ref, SERIES["target_ns"], SERIES["warmups"], SERIES["samples"])
            row.update(identity(plan, slot))
            print(json.dumps(row, separators=(",", ":")), file=f, flush=True)
            check_row(plan, row, slot)
    for case in CASES:
        check(sha(work / case) == plan["inputs"][case]["sha256"], "fixture changed")


def verify(out):
    plan = json.loads((out / "plan.json").read_text())
    check_plan(plan, out)
    times = defaultdict(lambda: defaultdict(list))
    flags, warnings = defaultdict(int), defaultdict(list)
    with (out / "raw.jsonl").open() as f:
        for slot, row in zip(schedule(), map(json.loads, f), strict=True):
            check_row(plan, row, slot)
            cc, case, block, _, lane = slot
            key = f"{cc}/{case}"
            group = times[key][lane]
            check(block == len(group)+1, "missing or duplicate block")
            status = []
            group.append(process_time(row, SERIES, status))
            flags[key, lane] += bool(status)
            warnings[key].extend(status)
    result = {}
    for key, lanes in sorted(times.items()):
        estimates = {}
        for lane, values in lanes.items():
            check(len(values) == ROUNDS, "incomplete series")
            pairs = [a/b for a, b in zip(values, lanes["stock"], strict=True)]
            t = median(values)
            estimates[lane] = dict(ns_per_frame=t, relative_mad=median(abs(x-t) for x in values)/t,
                                   paired_ratio=exp(median(map(log, pairs))), pairs=pairs,
                                   faster_pairs=sum(r < 1 for r in pairs), flagged=flags[key, lane])
        ref = plan["inputs"][key.split("/")[1]]["reference"]
        result[key] = dict(lanes=estimates, warnings=warnings[key], frames=ref["frames"],
                           events=ref["events"])
    return result
