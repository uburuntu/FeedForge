"""Regenerate the historical controls and new, deliberately different matches streams."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OLD = HERE.parent / "itch-acceleration"
STUDY = HERE.parent / "itch-comparison"
sys.path.insert(0, str(STUDY / "dispatch"))
import variants
from inputs import FRAMES, sweep_mix, projected
from corpus import TYPES, cases, check, fixtures, materialize, mixed
from reference import match_trace
from preflight import digest, sources, PINS
from codegen import COMPILER_PINS

PINS = {**{k: PINS[k] for k in ("book", "decimal")}, **COMPILER_PINS}
OLD_REFS = json.loads((OLD / "packed/references.json").read_bytes())
DATES = tuple(case for case in OLD_REFS if case.startswith("2019"))
RATES = (0, 262, 1000, 5000, 10000)


def inputs(bank):
    templates = fixtures(ROOT)
    bank.mkdir(parents=True)
    refs = {}

    def save(name, item, projs):
        data, orders, hist = item
        obj = dict(sha256=digest(data), types=hist)
        for proj in projs:
            trace = match_trace(data) if proj == "matches" else orders
            obj[proj] = projected(data, hist, proj, trace)
        if name in OLD_REFS:
            check(obj == OLD_REFS[name], "Historical input drift")
        refs[name] = obj
        (bank / (name + ".bin")).write_bytes(data)
        print("Verified", name, flush=True)

    for name, item in cases(templates, 1 << 20):
        save(name, item, ("matches", "orders"))

    # Every known skipped tag appears equally often to within one count.
    # New seed, unrelated to the two frequency profiles or the previous sweep.
    counts = {tag: 51055 for tag in TYPES if tag not in "ECP"}
    counts.update(A=51056, D=51056, E=18000, C=5000, P=4474)
    check(sum(counts.values()) == 1 << 20, "Flat mix count")
    flat = dict(messages=1 << 20, types=counts, seed=0x535041525345)
    save("flat", materialize(mixed(templates, flat, 1 << 20, False)), ("matches",))
    for bp in RATES:
        mix = {**sweep_mix(bp), "seed": 0x5357454550}
        item = materialize(mixed(templates, mix, FRAMES, False))
        check(len(item[0]) == FRAMES*36, "Drift in bytes per frame")
        save(f"rate-{bp}", item, ("matches",))
    return refs


def prepare(work, gcc):
    work.mkdir(parents=True)
    deps = work / "deps"
    deps.mkdir()
    src = sources(deps, PINS)
    variants.generate(work / "headers", ROOT, src["toml"], gcc)
    refs = inputs(work / "inputs")
    check(refs == json.loads((HERE / "references.json").read_bytes()), "Input drift")
