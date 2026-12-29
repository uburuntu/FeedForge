"""Synthetic ITCH replays with the same records and different phase lengths."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "itch-sparse"))
from cases import FRAMES, ROOT, check, digest, fixtures, match_trace, materialize, mixed, projected
from corpus import MATCHES, tag_order

REFS = json.loads((HERE / "regimes.json").read_bytes())
HALF = FRAMES // 2
# Integer tag counts from the dispatch sweep design, rounded for 65,536 frames.
# The two halves invert the counts of selected and skipped frames.
SPARSE = dict(messages=HALF, seed=0x53504152534531,
              types=dict(E=1146, C=284, P=287, A=29452, D=9818, F=9818, I=4909, U=4913, X=4909))
DENSE = dict(messages=HALF, seed=0x44454E534531,
             types=dict(E=42542, C=10643, P=10634, A=791, D=264, F=264, I=132, U=134, X=132))
PHASE = dict(rise=HALF, fall=HALF, burst=4096, churn=64)


def arrange(case, sparse, dense):
    """Interleave whole chunks, preserving the order inside each source."""
    width = PHASE[case]
    check(len(sparse) == len(dense) == HALF and HALF % width == 0, "Bad phase size")
    first, second = (dense, sparse) if case == "fall" else (sparse, dense)
    for lo in range(0, HALF, width):
        yield from first[lo:lo + width]
        yield from second[lo:lo + width]


def selected(case):
    """Return the exact sequence of E/C/P flags without loading binary files."""
    tags = arrange(case, tag_order(SPARSE, HALF), tag_order(DENSE, HALF))
    return [tag in MATCHES for tag in tags]


def prepare(work):
    bank = work / "inputs"
    bank.mkdir(parents=True, exist_ok=True)
    templates = fixtures(ROOT)
    halves = []
    for mix, events in ((SPARSE, 1717), (DENSE, HALF - 1717)):
        rows = list(mixed(templates, mix, HALF, False))
        data, _, hist = materialize(rows)
        check(hist == mix["types"] and len(data) == HALF * 36
              and sum(hist[t] for t in MATCHES) == events, "Incorrect regime composition")
        halves.append(rows)
    check(set(REFS) == set(PHASE), "Missing regime reference")
    for case in PHASE:
        frames = list(arrange(case, *halves))
        check([p[0] in b"ECP" for p in frames] == selected(case), "Incorrect selection sequence")
        data, _, hist = materialize(frames)
        ref = dict(sha256=digest(data), types=hist,
                   matches=projected(data, hist, "matches", match_trace(data)))
        check(ref == REFS[case], f"Regime input drift for {case}")
        (bank / f"{case}.bin").write_bytes(data)
