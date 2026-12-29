"""Attribute simulated branch events to the linked matches replay and verify its instruction sites."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
import subprocess as sp
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "itch-comparison/dispatch"))
from inspect_code import _summary, _tool

REFS = json.loads((HERE.parent / "itch-acceleration/packed/references.json").read_bytes())
CASES = ("2019-12-30-shuffled", "2019-12-30-grouped")
CC = ("gcc", "clang")
FLAGS = ["--tool=callgrind", "--collect-atstart=no", "--branch-sim=yes", "--compress-strings=no",
         "--compress-pos=no", "--dump-instr=yes", "--collect-jumps=yes"]
METRICS = ("Ir", "Bc", "Bcm", "Bi", "Bim")
PATTERN = "{cc}-matches-{lane}-timed"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def replay(lane):
    return "itch::parse" if lane == "book" else "replay_binary_file"


def disassemble(binary, lane, path):
    symbols = []
    for line in _tool("nm", "-n", "-S", "-C", "--defined-only", binary).splitlines():
        m = re.fullmatch(r"([a-f0-9]+) ([a-f0-9]+) [TtWw] (.*)", line)
        if m and replay(lane) + "<" in m[3] and "[clone" not in m[3]:
            symbols.append((int(m[1], 16), int(m[2], 16), m[3]))
    if len(symbols) != 1:
        # Never substitute an enclosing harness function for the replay loop.
        return False
    start, size, name = symbols[0]
    text = _tool("objdump", "-d", "-w", "-j", ".text", f"--start-address={start}",
                 f"--stop-address={start+size}", binary)
    path.write_text(f"{start:#x} {size} {name}\n" + text.split("Disassembly of section .text:\n")[1])
    return True


def inspect(path, lane):
    header, asm = path.read_text().split("\n", 1)
    address, size, function = header.split(" ", 2)
    start = int(address, 16)
    check(replay(lane)+"<" in function, "Unexpected symbol")
    code = {}
    for line in asm.splitlines():
        m = re.match(r"^\s*([0-9a-f]+):\t([0-9a-f ]+)\t(.+)", line)
        if m:
            code[int(m[1], 16)] = len(m[2].split()), m[3]
    stats = _summary(start, int(size), code, range(0))
    return dict(address=address, bytes=int(size), indirect_jumps=stats["indirect_jumps"],
                jump_sites=stats["indirect_sites"], asm_sha256=digest(path))


def profile(text, lane, address, size):
    """Check inclusive costs against the exact entry, then map indirect sites to linked addresses."""
    def field(key):
        rows = re.findall(rf"^{key}: (.*)$", text, re.M)
        check(len(rows) == 1, f"Missing or repeated {key}")
        return rows[0].split()

    check(field("positions") == ["instr", "line"] and field("events") == list(METRICS),
          "Unexpected profile schema")

    def counts(parts):
        check(0 < len(parts) <= len(METRICS) and all(s.isdecimal() for s in parts), "Invalid cost")
        return list(map(int, parts)) + [0] * (len(METRICS) - len(parts))

    totals = counts(field("totals"))
    check(totals == counts(field("summary")), "Callgrind totals disagree")
    calls, inclusive = 0, []
    sites = Counter()
    misses = Counter()
    fn, callee = "", ""
    cost = None
    for line in text.splitlines():
        if line.startswith("fn="):
            fn = line[3:]
        elif line.startswith("cfn="):
            callee = line[4:]
        elif line.startswith("calls="):
            count, target, _ = line[6:].split()
            cost = target == address and replay(lane)+"<" in callee
            if cost:
                calls += int(count)
        elif line.startswith("0x"):
            pc, _, *events = line.split()
            if cost:
                inclusive.append(counts(events))
            elif cost is None and events and replay(lane)+"<" in fn:
                check(int(address, 16) <= int(pc, 16) < int(address, 16)+size, "Site outside replay")
                _, _, _, jumps, wrong = counts(events)
                if jumps:
                    sites[pc] += jumps
                    misses[pc] += wrong
            cost = None
    check(calls == 3 and [sum(vals) for vals in zip(*inclusive)] == totals,
          "Expected three complete replay calls matching all recorded events")
    ir, bc, bcm, bi, bim = totals
    check(ir > 0 and bc > 0 and bcm <= bc and bim <= bi and sum(sites.values()) <= bi
          and sum(misses.values()) <= bim, "Inconsistent branch counts")
    return dict(zip(METRICS, totals)), [
        dict(address=pc, Bi=sites[pc], Bim=misses[pc]) for pc in sorted(sites)]


def simulate(binary, data, ref, lane, dest):
    with TemporaryDirectory() as tmp:
        raw = Path(tmp) / "callgrind.out"
        args = [binary, data, str(ref["frames"]), str(ref["events"]), "1", "0", "1"]
        output = sp.check_output(["valgrind", "--quiet", *FLAGS, f"--toggle-collect=*{replay(lane)}*",
                                  f"--callgrind-out-file={raw}", *args])
        row = json.loads(output)
        check(all(row[k] == v for k, v in ref.items()) and row["passes"] == 1 and
              [r[0] for r in row["calibration"]] == [1] and not row["warmups"]
              and len(row["samples"]) == 1, "Observer or pass-count mismatch")
        # Exclude local paths, process IDs and simulated timer values.
        lines = [s for s in raw.read_text().splitlines() if not s.startswith(("cmd:", "pid:"))]
        dest.write_text("\n".join(re.sub(r"^(c?ob=).*/", r"\1", s) for s in lines) + "\n")


def reduce_case(out, cc, lane, case, binary_sha256, available):
    ref = REFS[case]
    check(re.fullmatch("[a-f0-9]{64}", binary_sha256), "Invalid executable digest")
    base = dict(compiler=cc, lane=lane, case=case, binary_sha256=binary_sha256,
                available=available, input_sha256=ref["sha256"])
    asm = out / f"{cc}-{lane}.asm"
    path = out / f"{cc}-{lane}-{case}.out"
    if not available:
        check(not asm.exists() and not path.exists(), "Unexpected profile")
        return base
    code = inspect(asm, lane)
    totals, sites = profile(path.read_text(), lane, code["address"], code["bytes"])
    frames = ref["matches"]["reference"]["frames"]
    return dict(**base, **code, sites=sites, totals=totals, profile_sha256=digest(path),
                frames=frames, replays=3, per_frame={k: n/(3*frames) for k, n in totals.items()})


def lanes_ok(lanes):
    check(len(lanes) == len(set(lanes)) and {"switch", "table", "book"} <= set(lanes)
          and all(re.fullmatch(r"[a-z0-9_-]+", lane) for lane in lanes), "Invalid lanes")


def verify(out):
    result = json.loads((out / "mechanism.json").read_bytes())
    lanes = result["lanes"]
    lanes_ok(lanes)
    check(result["flags"] == FLAGS, "Unexpected Callgrind flags")
    slots = product(CC, lanes, CASES)
    seen = {}
    for (cc, lane, case), row in zip(slots, result["rows"], strict=True):
        identity = row["binary_sha256"], row["available"]
        check(seen.setdefault((cc, lane), identity) == identity and type(identity[1]) is bool,
              "Binary identity changed")
        check(row == reduce_case(out, cc, lane, case, *identity), "Profile reduction mismatch")
    return result


def collect(bindir, inputs, out, lanes, jobs=1, pattern=PATTERN):
    lanes_ok(lanes)
    out.mkdir(parents=True)
    version = _tool("valgrind", "--version").strip()

    def collect_lane(task):
        cc, lane = task
        binary = bindir / pattern.format(cc=cc, lane=lane)
        checksum = digest(binary)
        available = disassemble(binary, lane, out / f"{cc}-{lane}.asm")
        rows = []
        for case in CASES:
            data = inputs / (case+".bin")
            check(digest(data) == REFS[case]["sha256"], "Input drift")
            if available:
                simulate(binary, data, REFS[case]["matches"]["reference"], lane,
                         out / f"{cc}-{lane}-{case}.out")
            rows.append(reduce_case(out, cc, lane, case, checksum, available))
        check(digest(binary) == checksum, "Binary drift")
        print(cc, lane, "verified" if available else "no isolated symbol", flush=True)
        return rows

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        rows = [r for pair in pool.map(collect_lane, product(CC, lanes)) for r in pair]
    result = dict(tool=version, flags=FLAGS, lanes=lanes, rows=rows)
    (out / "mechanism.json").write_text(json.dumps(result, indent=2) + "\n")
    return verify(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin", required=True, type=Path)
    parser.add_argument("--inputs", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--lanes", nargs="+", default=["switch", "table", "book"])
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--pattern", default=PATTERN)
    args = parser.parse_args()
    collect(args.bin.resolve(), args.inputs.resolve(), args.out.resolve(), args.lanes,
            args.jobs, args.pattern)
