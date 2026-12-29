"""Footprint sweep. One row holds three successive paths on the same allocation."""
import hashlib
import itertools
import json
import math
from pathlib import Path
from statistics import median
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "research/itch-comparison"))
from corpus import MASK, check, fixtures, splitmix64, vary

KIB = (16, 32, 64, 256, 512, 1024, 2048, 8192, 16384, 32768, 65536, 131072)
FAMILIES = ("gcc", "clang")
LAYOUTS = ("linear", "random")
PATHS = dict(s="switch", t="table", r="touch")
FLAGS = ["-std=c++23", "-O3", "-DNDEBUG", "-fno-lto"]
HEADERS = {"switch": "5b6d6ffab3b9c9b39df7abf69f441fb88e7ac0169ff556a983e75e79fcd06361",
           "table": "1217f04c0e42751e0309a8035fd8961311daaac859ca025aa6de7bd654704078"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def shuffle(values, rng):
    values = list(values)
    for i in range(len(values)-1, 0, -1):
        j = next(rng) % (i+1)
        values[i], values[j] = values[j], values[i]
    return values


def tiles():
    rng = splitmix64(0xD15C0)
    templates = fixtures(ROOT)
    tags = "A"*132 + "D"*45 + "F"*26 + "X"*23 + "U"*23 + "EEEECCP"
    check(len(tags) == 256, "tile size")
    result = []
    for block in range(6):
        tile = []
        for i, tag in enumerate(shuffle(tags, rng)):
            data = vary(tag, templates[tag], block*256+i, next(rng))
            tile.append((bytes([len(data)]) + data).ljust(64, b"\0"))
        result.append(b"".join(tile))
    return result


def oracle(tile, kib):
    """Read field positions directly and compose repeated tile hashes in log time."""
    word = events = access = 0
    for i in range(0, len(tile), 64):
        b = tile[i+1:i+1+tile[i]]
        access += b[0] + len(b)
        if b[0] not in b"ECP":
            continue
        q, m = (20, 36) if b[0] == ord("P") else (19, 23)
        token = (int.from_bytes(b[m:m+8], "big") ^ int.from_bytes(b[5:11], "big")
                 ^ int.from_bytes(b[1:3], "big") << 48 ^ int.from_bytes(b[q:q+4], "big") << 8
                 ^ b[0])
        word = (257 * word + token) & MASK
        events += 1
    check(events == 7 and kib in KIB, "invalid tile or size")
    # Every size is an integer power of two times 16 KiB.
    factor = pow(257, events, 1 << 64)
    for _ in range((kib//16).bit_length()-1):
        word = (word * (1+factor)) & MASK
        factor = (factor * factor) & MASK
    return word, events*(kib//16), access*(kib//16)


def schedule():
    rng = splitmix64(0x50C0DE)
    cases = list(itertools.product(FAMILIES, LAYOUTS, KIB))
    orders = {key: shuffle(map("".join, itertools.permutations(PATHS)), rng)
              for key in cases}
    for block in range(6):
        for cc, layout, kib in shuffle(cases, rng):
            seed = 0 if layout == "linear" else 0xF00D + block*1000000 + kib
            yield dict(block=block+1, compiler=cc, order=layout, kib=kib, seed=seed,
                       paths=orders[cc, layout, kib][block])


def build(work: Path, compilers: dict[str, str]):
    headers = work.parent / "headers"
    for name, expected in HEADERS.items():
        check(digest((headers/name/"itch50_matches.hpp").read_bytes()) == expected,
              "generated header drift")
    inputs = tiles()
    (work/"tiles.bin").write_bytes(b"".join(inputs))
    metadata = dict(headers=HEADERS, flags=FLAGS, tiles=[digest(t) for t in inputs], binaries={})
    for cc in FAMILIES:
        for kind in ("checked", "timed"):
            flags = [compilers[cc], *FLAGS]
            if kind == "checked":
                flags += ["-O1", "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                          "-fno-omit-frame-pointer"]
            objects = []
            for variant in HEADERS:
                obj = work / f"{cc}-{variant}-{kind}.o"
                subprocess.run([*flags, "-I", ROOT/"include", "-I", headers/variant,
                                f"-Dstudy=study_{variant}", f"-DSCAN_NAME=scan_{variant}",
                                "-c", HERE/"scan.cpp", "-o", obj], check=True)
                objects.append(obj)
            exe = work / f"{cc}-{kind}"
            if kind == "checked":
                flags.append("-no-pie")
            subprocess.run([*flags, HERE/"main.cpp", *objects, "-o", exe], check=True)
            # Both layouts and all six tiles against an independent observer before timing.
            for i, tile in enumerate(inputs):
                req = dict(block=i+1, kib=16, seed=i if i%2 else 0, paths="str")
                execute(exe, work/"tiles.bin", req, tile)
            metadata["binaries"][exe.name] = digest(exe.read_bytes())
    (work/"build.json").write_text(json.dumps(metadata, indent=2)+"\n")


def execute(exe, path, req, tile):
    kib, seed, codes = req["kib"], req["seed"], req["paths"]
    expected = oracle(tile, kib)
    command = " ".join(map(str, (req["block"]-1, kib, seed, codes, *expected))) + "\n"
    row = subprocess.run([exe, path], input=command, text=True, capture_output=True, check=True)
    check(not row.stderr, row.stderr)
    fields = row.stdout.split()
    check(len(fields) == 23 and fields[:3] == [str(kib), str(seed), codes], "trial drift")
    runs = {}
    for pos, code in enumerate(codes):
        word, events, warm, *samples = map(int, fields[5+6*pos:11+6*pos])
        runs[PATHS[code]] = dict(word=word, events=events, warm=warm, samples=samples)
    result = dict(**req, mapping=int(fields[3]), repeats=int(fields[4]), runs=runs)
    validate(req, result, expected)
    return result


def validate(req, row, expected):
    check(all(row[k] == v for k, v in req.items()), "unexpected footprint trial")
    check(row["repeats"] == max(1, 32768 // req["kib"]), "pass-count drift")
    check(type(row["mapping"]) is int and 0 <= row["mapping"] <= MASK, "invalid permutation")
    check(set(row["runs"]) == set(PATHS.values()), "missing path")
    word, events, access = expected
    for name, run in row["runs"].items():
        check((run["word"], run["events"]) ==
              ((access, 0) if name == "touch" else (word, events)), "observer drift")
        check(len(run["samples"]) == 3 and all(type(t) is int and 0 < t <= MASK
              for t in [run["warm"], *run["samples"]]), "invalid durations")


def collect(work: Path, out: Path):
    meta = (work/"build.json").read_bytes()
    binaries = json.loads(meta)["binaries"]
    inputs = tiles()
    path = work/"tiles.bin"
    check(path.read_bytes() == b"".join(inputs), "input drift")
    (out/"plan.json").write_bytes(meta)
    with (out/"raw.jsonl").open("x") as f:
        for req in schedule():
            exe = work / (req["compiler"]+"-timed")
            sha = digest(exe.read_bytes())
            check(sha == binaries[exe.name], "executable drift")
            row = execute(exe, path, req, inputs[req["block"]-1])
            print(json.dumps(dict(**row, executable=sha), separators=(",", ":")), file=f, flush=True)
    check(path.read_bytes() == b"".join(inputs), "input changed")


def verify(out: Path):
    plan = json.loads((out/"plan.json").read_bytes())
    inputs = tiles()
    check(plan["tiles"] == [digest(t) for t in inputs] and plan["flags"] == FLAGS
          and plan["headers"] == HEADERS, "invalid footprint manifest")
    cases = list(itertools.product(FAMILIES, LAYOUTS, KIB))
    values = {case: {name: [] for name in PATHS.values()} for case in cases}
    maps = {}
    raw = (out/"raw.jsonl").read_text().splitlines()
    for req, row in zip(schedule(), map(json.loads, raw), strict=True):
        cc, order, kib, b = (req[k] for k in ("compiler", "order", "kib", "block"))
        check(row["executable"] == plan["binaries"][cc+"-timed"], "binary mismatch")
        validate(req, row, oracle(inputs[b-1], kib))
        check(maps.setdefault((kib, req["seed"]), row["mapping"]) == row["mapping"],
              "permutation changed between compilers")
        for name, run in row["runs"].items():
            values[cc, order, kib][name].append(median(run["samples"]) / (kib*16*row["repeats"]))
    for kib in KIB:
        check(len({v for (size, _), v in maps.items() if size == kib}) == 7,
              "expected six distinct permutations and linear access")
    rows = []
    for (cc, order, kib), lanes in values.items():
        ratios = [t/s for t, s in zip(lanes["table"], lanes["switch"], strict=True)]
        result = dict(compiler=cc, order=order, kib=kib, pairs=ratios,
                      ratio=math.exp(median(map(math.log, ratios))), wins=sum(t < 1 for t in ratios))
        for name, times in lanes.items():
            center = median(times)
            result[name] = center
            result[name+"_mad"] = median(abs(t-center) for t in times)/center
        rows.append(result)
    return dict(rows=rows)
