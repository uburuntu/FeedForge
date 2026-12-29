"""A matched prefetch-distance sweep over the prior indexed ITCH layout."""
from collections import defaultdict
import itertools
import json
import math
from pathlib import Path
import re
from statistics import median
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "research/itch-performance"))
from footprint import experiment as fp
from corpus import MASK, check, splitmix64

KIB = (16, 1024, 16384, 131072)
LANES = ("none", "addr16", "t0_1", "t0_4", "t0_16", "t0_32", "t0_64", "nta_16")
PATHS = dict(zip("abcdefghijklmnop", itertools.product(fp.HEADERS, LANES), strict=True))
CASES = list(itertools.product(fp.FAMILIES, fp.LAYOUTS, KIB))
CHECK_FLAGS = ["-O1", "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
               "-fno-omit-frame-pointer", "-DCHECK_LAYOUT"]


def square(labels, rng):
    # Within each decoder each path occupies every position once, and follows
    # each other path once. Randomize the labels and row order separately.
    ids = fp.shuffle(labels, rng)
    return ["".join(ids[(j+shift) % 8] for j in (0, 1, 7, 2, 6, 3, 5, 4))
            for shift in fp.shuffle(range(8), rng)]


def schedule():
    rng = splitmix64(0xFEEF012)
    orders = {}
    for key in CASES:
        stock = square("abcdefgh", rng)
        table = square("ijklmnop", rng)
        orders[key] = [s+t if first else t+s for s, t, first in
                       zip(stock, table, fp.shuffle([True, False]*4, rng), strict=True)]
    for block in range(8):
        for cc, layout, kib in fp.shuffle(CASES, rng):
            seed = 0 if layout == "linear" else 0xF00D + block*1000000 + kib
            yield dict(block=block+1, tile=block % 6, compiler=cc, order=layout, kib=kib,
                       seed=seed, paths=orders[cc, layout, kib][block])


def inspect(assembly):
    """Require a symbol per timed scan, and check hints in the final ELF."""
    bodies = {}
    for section in assembly.split("\n\n"):
        symbol = re.match(r"^[0-9a-f]+ <(scan_\w+)\(.*\)>:", section)
        if symbol:
            check(symbol[1] not in bodies, "duplicate scan symbol")
            bodies[symbol[1]] = section
    sites = {}
    for decoder, lane in PATHS.values():
        name = "scan_" + decoder + ("" if lane == "none" else "_" + lane)
        check(name in bodies, f"no code for {name}")
        hints = re.findall(r"\bprefetch\w+\b", bodies[name])
        expected = [] if lane in ("none", "addr16") else (
            ["prefetchnta"] if lane.startswith("nta") else ["prefetcht0"])
        check(sorted(set(hints)) == expected, f"unexpected hints in {name}")
        sites[name] = hints
    return sites


def assembly(exe):
    text = subprocess.check_output(["objdump", "-d", "-C", "-Mintel", "--no-show-raw-insn",
                                    exe.name], cwd=exe.parent, text=True)
    # Record the linked scan bodies, omitting CRT, iostream and harness code.
    return "\n\n".join(s for s in text.split("\n\n") if re.match(
        r"^[0-9a-f]+ <scan_\w+\(", s)) + "\n"


def manifest(inputs):
    return dict(headers=fp.HEADERS, flags=fp.FLAGS, checked=CHECK_FLAGS+["-no-pie"],
                tiles=[fp.digest(t) for t in inputs], lanes=list(LANES))


def build(work: Path, compilers: dict[str, str]):
    headers = work.parent / "headers"
    for name, expected in fp.HEADERS.items():
        check(fp.digest((headers/name/"itch50_matches.hpp").read_bytes()) == expected,
              "generated header drift")
    inputs = fp.tiles()
    (work/"tiles.bin").write_bytes(b"".join(inputs))
    meta = dict(**manifest(inputs), binaries={}, scans={})
    for cc in fp.FAMILIES:
        for kind in ("checked", "timed"):
            checked = kind == "checked"
            flags = [compilers[cc], *fp.FLAGS, *(CHECK_FLAGS if checked else [])]
            objects = []
            for decoder in fp.HEADERS:
                obj = work / f"{cc}-{decoder}-{kind}.o"
                subprocess.run([*flags, "-I", ROOT/"include", "-I", headers/decoder,
                                f"-Dstudy=study_{decoder}", f"-DSCAN_NAME=scan_{decoder}",
                                "-c", HERE/"variants.cpp", "-o", obj], check=True)
                objects.append(obj)
            exe = work / f"{cc}-{kind}"
            if checked:
                flags.append("-no-pie")
            subprocess.run([*flags, HERE/"main.cpp", *objects, "-o", exe], check=True)
            meta["binaries"][exe.name] = fp.digest(exe.read_bytes())
            if not checked:
                text = assembly(exe)
                meta["scans"][cc] = dict(sha256=fp.digest(text.encode()), sites=inspect(text))
                (work/f"{cc}.asm").write_text(text)
            for tile in range(len(inputs) if checked else 2):
                req = dict(tile=tile, kib=16, seed=tile if tile%2 else 0, paths="".join(PATHS))
                execute(exe, work/"tiles.bin", req, inputs[tile], checked)
    (work/"build.json").write_text(json.dumps(meta, indent=2)+"\n")


def validate(req, row, expected, checked=False):
    check(all(row[k] == v for k, v in req.items()), "unexpected prefetch trial")
    repeats = 1 if checked else max(1, 32768 // req["kib"])
    check(row["repeats"] == repeats, "pass-count drift")
    check(type(row["mapping"]) is int and 0 <= row["mapping"] <= MASK, "invalid permutation")
    check("".join(row["runs"]) == req["paths"], "missing or reordered scan")
    for run in row["runs"].values():
        check((run["word"], run["events"]) == expected[:2], "observer drift")
        check(len(run["samples"]) == (1 if req["kib"] == 131072 else 3)
              and all(type(t) is int and 0 < t <= MASK for t in [run["warm"], *run["samples"]]),
              "invalid durations")


def execute(exe, path, req, tile, checked=False):
    kib, seed, codes = req["kib"], req["seed"], req["paths"]
    expected = fp.oracle(tile, kib)
    command = " ".join(map(str, (req["tile"], kib, seed, codes, *expected[:2]))) + "\n"
    row = subprocess.run([exe, path], input=command, text=True, capture_output=True)
    check(row.returncode == 0 and not row.stderr, row.stderr or "trial failed")
    fields = row.stdout.split()
    width = 4 if kib == 131072 else 6
    check(len(fields) == 5+16*width and fields[:3] == [str(kib), str(seed), codes], "trial drift")
    runs = {}
    for pos, code in enumerate(codes):
        start = 5+pos*width
        word, events, warm, *samples = map(int, fields[start:start+width])
        runs[code] = dict(word=word, events=events, warm=warm, samples=samples)
    result = dict(**req, mapping=int(fields[3]), repeats=int(fields[4]), runs=runs)
    validate(req, result, expected, checked)
    return result


def collect(work: Path, out: Path):
    meta = (work/"build.json").read_bytes()
    binaries = json.loads(meta)["binaries"]
    inputs = fp.tiles()
    path = work/"tiles.bin"
    check(path.read_bytes() == b"".join(inputs), "input drift")
    (out/"plan.json").write_bytes(meta)
    for cc in fp.FAMILIES:
        (out/f"{cc}.asm").write_bytes((work/f"{cc}.asm").read_bytes())
    with (out/"raw.jsonl").open("x") as f:
        for req in schedule():
            exe = work / (req["compiler"]+"-timed")
            sha = fp.digest(exe.read_bytes())
            check(sha == binaries[exe.name], "executable drift")
            row = execute(exe, path, req, inputs[req["tile"]])
            print(json.dumps(dict(**row, executable=sha), separators=(",", ":")), file=f, flush=True)
    check(path.read_bytes() == b"".join(inputs), "input changed")


def verify(out: Path):
    plan = json.loads((out/"plan.json").read_bytes())
    inputs = fp.tiles()
    check(all(plan[k] == v for k, v in manifest(inputs).items()), "invalid prefetch manifest")
    for cc in fp.FAMILIES:
        code = (out/f"{cc}.asm").read_bytes()
        check(plan["scans"][cc] == dict(sha256=fp.digest(code), sites=inspect(code.decode())),
              "assembly mismatch")
    values = defaultdict(list)
    maps = {}
    raw = (out/"raw.jsonl").read_text().splitlines()
    for req, row in zip(schedule(), map(json.loads, raw), strict=True):
        cc, order, kib = (req[k] for k in ("compiler", "order", "kib"))
        check(row["executable"] == plan["binaries"][cc+"-timed"], "binary mismatch")
        validate(req, row, fp.oracle(inputs[req["tile"]], kib))
        check(maps.setdefault((kib, req["seed"]), row["mapping"]) == row["mapping"],
              "permutation changed between compilers")
        for code, run in row["runs"].items():
            decoder, lane = PATHS[code]
            values[cc, order, kib, decoder, lane].append(
                median(run["samples"]) / (kib*16*row["repeats"]))
    for kib in KIB:
        check(len({v for (size, _), v in maps.items() if size == kib}) == 9,
              "expected eight distinct permutations and linear access")
    rows = []
    for cc, order, kib in CASES:
        for decoder, lane in PATHS.values():
            times = values[cc, order, kib, decoder, lane]
            baseline = values[cc, order, kib, decoder, "none"]
            check(len(times) == 8, "incomplete blocks")
            pairs = [t/b for t, b in zip(times, baseline, strict=True)]
            center = median(times)
            rows.append(dict(compiler=cc, order=order, kib=kib, decoder=decoder, lane=lane,
                             ns=center, mad=median(abs(t-center) for t in times)/center,
                             times=times, pairs=pairs, ratio=math.exp(median(map(math.log, pairs))),
                             wins=sum(t < 1 for t in pairs)))
    return dict(rows=rows)
