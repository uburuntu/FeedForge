"""Aligned comparisons of packed execution batch decoding on Linux x86-64."""
from collections import defaultdict
import hashlib
import json
from math import exp, log
from pathlib import Path
import re
from statistics import median
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "research/itch-comparison"))
from corpus import check, splitmix64

COMPILERS = ("gcc", "clang")
LANES = ("generated", "scalar", "ssse3", "avx2")
FLAGS = ["-std=c++23", "-O3", "-DNDEBUG", "-fno-lto"]
SAN = ["-std=c++23", "-O1", "-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-no-pie"]
ROUNDS = 8
TARGET = 2_000_000
# Independent wire reader below reproduces all eight prefixes of one synthetic stream.
OBSERVERS = {
    1: 15435406593030147585, 2: 12321810177685323770,
    7: 15871526196072576994, 32: 5751477644460008564,
    256: 7186374445535371064, 8192: 2041613397711586495,
    131072: 14868904146869443660, 1048576: 15260325536774162532,
}


def reference(limit):
    rng = splitmix64(0xabc123)
    observed = 0
    for i in range(1, limit + 1):
        wire = b"E" + bytes(next(rng) & 255 for _ in range(30))
        for field in (wire[1:3], wire[5:11], wire[19:23], wire[23:31]):
            observed = ((observed << 17) & ((1 << 64) - 1) | observed >> 47) ^ int.from_bytes(field, "big")
        if i in OBSERVERS:
            check(observed == OBSERVERS[i], "field observer drift")


def schedule():
    rng = splitmix64(0xBA7C4)
    cases = [(cc, n) for cc in COMPILERS for n in OBSERVERS]
    for cycle in range(ROUNDS // 4):
        # A four-row Williams design independently relabeled per compiler and count.
        plans = {}
        for case in cases:
            labels = sorted(LANES, key=lambda _: next(rng))
            orders = [[labels[(i + offset) % 4] for offset in (0, 1, 3, 2)] for i in range(4)]
            plans[case] = sorted(orders, key=lambda _: next(rng))
        for step in range(4):
            for cc, n in sorted(cases, key=lambda _: next(rng)):
                yield cc, n, 4 * cycle + step + 1, plans[cc, n][step]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inspect(text, lane):
    check(text.startswith(f"<{lane}>:") and "ret" in text, "missing function")
    if lane == "avx2":
        check(re.search(r"\bvpshufb\s+ymm", text) and re.search(r"\bvperm2[if]128\b", text),
              "expected a two-record AVX2 shuffle and cross-lane permutation")
    if lane == "ssse3":
        check(re.search(r"\bpshufb\s+xmm", text), "expected a per-record byte shuffle")


def build(work, compilers):
    include = work.parent / "headers/switch"
    manifest = dict(flags=FLAGS, sanitizer=SAN, binaries={}, assembly={},
                    headers={"switch": digest(include / "itch50_matches.hpp")})
    for cc in COMPILERS:
        for suffix, flags in (("", FLAGS), ("-san", SAN)):
            exe = work / (cc + suffix)
            subprocess.run([compilers[cc], *flags, "-I", include, "-I", ROOT / "include",
                            HERE / "probe.cpp", "-o", exe], check=True)
            subprocess.run([exe], check=True)  # Empty, malformed, short buffers and all alignments.
            manifest["binaries"][exe.name] = digest(exe)
        for lane in LANES:
            text = subprocess.check_output(["objdump", "-d", "-Mintel", "--disassemble=" + lane, cc],
                                           cwd=work, text=True)
            body = text[text.index(f"<{lane}>:"):].split("\n\n")[0] + "\n"
            inspect(body, lane)
            path = work / f"{cc}-{lane}.asm"
            path.write_text(body)
            manifest["assembly"][path.name] = digest(path)
    (work / "build.json").write_text(json.dumps(manifest, indent=2) + "\n")


def collect(work, out):
    plan = json.loads((work / "build.json").read_bytes())
    for name in ("build.json", *plan["assembly"]):
        (out / name).write_bytes((work / name).read_bytes())
    with (out / "samples.jsonl").open("x") as stream:
        for cc, n, block, order in schedule():
            check(digest(work / cc) == plan["binaries"][cc], "binary drift")
            argument = "".join(str(LANES.index(lane)) for lane in order)
            data = subprocess.check_output([work / cc, str(n), argument])
            row = dict(compiler=cc, records=n, block=block, binary=plan["binaries"][cc],
                       runs=[json.loads(line) for line in data.splitlines()])
            print(json.dumps(row, separators=(",", ":")), file=stream, flush=True)
            validate(row, (cc, n, block, order), plan)


def validate(row, slot, plan):
    cc, n, block, order = slot
    check((row["compiler"], row["records"], row["block"]) == slot[:3]
          and row["binary"] == plan["binaries"][cc], "wrong batch, block or executable")
    result = {}
    for obs, lane in zip(row["runs"], order, strict=True):
        check(obs["lane"] == lane and obs["observer"] == OBSERVERS[n], "order or output mismatch")
        cal, times = obs["calibration"], obs["samples"]
        check(cal and len(cal) <= 64 and all(type(t) is int and 0 <= t < TARGET for t in cal[:-1])
              and type(cal[-1]) is int and cal[-1] >= TARGET
              and type(obs["passes"]) is int and obs["passes"] == 1 << (len(cal)-1), "bad calibration")
        check(len(times) == 3 and all(type(t) is int and t > 0 for t in times), "bad samples")
        center = median(times)
        noise = min(times) <= TARGET // 2 or 5 * (max(times) - min(times)) > center
        result[lane] = center / (n * obs["passes"]), noise
    return result


def reduce_case(blocks):
    check(len(blocks) == ROUNDS, "incomplete case")
    result = {}
    for lane in LANES:
        times = [b[lane][0] for b in blocks]
        center = median(times)
        pairs = [b[lane][0] / b["scalar"][0] for b in blocks]
        result[lane] = dict(ns_per_record=center, paired_ratio=exp(median(map(log, pairs))), pairs=pairs,
                            faster_pairs=sum(x < 1 for x in pairs), flagged=sum(b[lane][1] for b in blocks),
                            relative_mad=median(abs(t-center) for t in times) / center)
    return result


def verify(out):
    plan = json.loads((out / "build.json").read_bytes())
    check(plan["flags"] == FLAGS and plan["sanitizer"] == SAN, "flag drift")
    check(set(plan["binaries"]) == {cc+s for cc in COMPILERS for s in ("", "-san")}
          and all(re.fullmatch(r"[0-9a-f]{64}", x) for x in plan["binaries"].values())
          and set(plan["headers"]) == {"switch"} and re.fullmatch(r"[0-9a-f]{64}", plan["headers"]["switch"]),
          "invalid build identities")
    for cc in COMPILERS:
        for lane in LANES:
            path = out / f"{cc}-{lane}.asm"
            check(digest(path) == plan["assembly"][path.name], "assembly drift")
            inspect(path.read_text(), lane)
    cases = defaultdict(list)
    with (out / "samples.jsonl").open() as stream:
        for slot, row in zip(schedule(), map(json.loads, stream), strict=True):
            cases[f"{slot[0]}/{slot[1]}"].append(validate(row, slot, plan))
    return {key: reduce_case(group) for key, group in sorted(cases.items())}


if __name__ == "__main__":
    reference(max(OBSERVERS))
    print("All execution batch observers agree with Python wire bytes")
