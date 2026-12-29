"""Prepare four frozen BinaryFILE streams and the two FeedForge baselines."""
import argparse
import json
from pathlib import Path
import sys

HOME = Path(__file__).resolve().parent
ROOT = HOME.parents[1]
STUDY = HOME.parent / "itch-comparison"
sys.path.insert(0, str(STUDY / "dispatch"))
from variants import generate
sys.path.insert(0, str(STUDY))
from corpus import cases, check, fixtures
from reference import reference, match_trace
from preflight import PINS, sources, digest
from codegen import COMPILER_PINS

PINS = {**{name: PINS[name] for name in ("book", "decimal", "jump", "cpp")}, **COMPILER_PINS}
REFS = json.loads((HOME / "packed/references.json").read_text())


def prepare(work, cxx):
    work.mkdir(parents=True)
    deps = work / "deps"
    deps.mkdir()
    src = sources(deps, PINS)
    generate(work / "headers", ROOT, src["toml"], cxx)
    bank = work / "inputs"
    bank.mkdir()
    for name, (data, orders, types) in cases(fixtures(ROOT), 1 << 20):
        frozen = REFS[name]
        check(frozen["sha256"] == digest(data) and frozen["types"] == types, "corpus drift")
        for proj, trace in (("orders", orders), ("matches", match_trace(data))):
            check(digest(trace) == frozen[proj]["trace_sha256"]
                  and reference(data, proj) == frozen[proj]["reference"], "independent reader drift")
        (bank / (name+".bin")).write_bytes(data)
        print("Verified wire bytes and both projections", name, flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--work", type=Path, required=True)
    cli.add_argument("--gcc", default="g++")
    args = cli.parse_args()
    prepare(args.work.resolve(), args.gcc)
