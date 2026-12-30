"""Rebuild the fixed-rate ITCH tapes with paired Stock Locate locality."""
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
# Load the original generator without changing the harness's module search path.
corpus = runpy.run_path(str(HERE.parent / "itch-comparison/corpus.py"))
check = corpus["check"]
ORIGINAL = json.loads((HERE.parent / "itch-sparse/references.json").read_bytes())
REFS = json.loads((HERE / "tapes.json").read_bytes())
RATES = {"dense": 10000, "mixed": 5000, "sparse": 262}
CASES = tuple(RATES)
LOCALITIES = ("hot", "wide")
FRAMES = 1 << 17
SEED = 0x4C4F43415445  # LOCATE


@cache
def original(case: str) -> bytes:
    check(case in CASES, "Unknown selection rate")
    previous = ORIGINAL[f"rate-{RATES[case]}"]
    mix = dict(messages=FRAMES, types=previous["types"], seed=0x5357454550)
    records = corpus["mixed"](corpus["fixtures"](ROOT), mix, FRAMES, False)
    data, _, hist = corpus["materialize"](records)
    check(hist == mix["types"] and sha256(data).hexdigest() == previous["sha256"],
          f"Original tape changed for {case}")
    return data


def _make(case: str, locality: str):
    check(locality in LOCALITIES, "Unknown locality")
    source = original(case)
    data = bytearray(source)
    mask = 63 if locality == "hot" else 65535
    rng = corpus["splitmix64"](SEED)
    pos = events = 0
    touched = set()
    for _ in range(FRAMES):
        value = next(rng) & mask  # Advance once per frame, including skips.
        n = int.from_bytes(source[pos:pos + 2], "big")
        if source[pos + 2] in b"ECP":
            data[pos + 3:pos + 5] = value.to_bytes(2, "big")
            events += 1
            touched.add(value)
        pos += n + 2
    check(pos == len(data) == FRAMES * 36, "Tape geometry changed")
    check(events == (FRAMES * RATES[case] + 5000) // 10000, "Selection count changed")
    ref = dict(sha256=sha256(data).hexdigest(), events=events, bytes=len(data), frames=FRAMES,
               touched=len(touched), original_sha256=sha256(source).hexdigest())
    return bytes(data), ref


def generate(case: str, locality: str) -> bytes:
    data, ref = _make(case, locality)
    name = f"{case}-{locality}"
    check(ref == REFS[name], f"Unexpected tape or working set for {name}")
    return data


def prepare(work: Path):
    bank = work / "inputs"
    bank.mkdir(parents=True, exist_ok=True)
    for case in CASES:
        for locality in LOCALITIES:
            name = f"{case}-{locality}"
            dest = bank / f"{name}.bin"
            dest.write_bytes(generate(case, locality))
            check(sha256(dest.read_bytes()).hexdigest() == REFS[name]["sha256"],
                  f"Tape write mismatch for {name}")
