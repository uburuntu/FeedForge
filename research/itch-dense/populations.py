"""Secondary 100%-selected matches streams for checking tag mix and order."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "itch-sparse"))
from cases import FRAMES, ROOT, check, digest, fixtures, match_trace, materialize, mixed, projected, sweep_mix

REFS = json.loads((HERE / "populations.json").read_bytes())
# cluster reuses every record in repeat, including its non-tag fields.
MIXES = {
    "repeat": dict(sweep_mix(10000), seed=0x44454E534552),
    "equal": dict(messages=FRAMES, types=dict(E=43691, C=43691, P=43690), seed=0x44454E534545),
    "trades": dict(messages=FRAMES, types=dict(P=FRAMES), seed=0x44454E534550),
}


def records():
    templates = fixtures(ROOT)
    for name, mix in MIXES.items():
        frames = list(mixed(templates, mix, FRAMES, False))
        yield name, mix, frames
        if name == "repeat":
            frames = frames.copy()
            for start in range(0, FRAMES, 128):
                frames[start:start+128] = sorted(frames[start:start+128], key=lambda p: p[0])
            yield "cluster", mix, frames


def generate():
    for name, mix, frames in records():
        data, _, hist = materialize(frames)
        check(hist == mix["types"], f"Unexpected type counts for {name}")
        if name in ("repeat", "cluster"):
            check(len(data) == 36 * FRAMES, "Sweep byte budget changed")
        matches = projected(data, hist, "matches", match_trace(data))
        check(matches["reference"]["events"] == FRAMES, "Expected every message to be selected")
        yield name, data, dict(sha256=digest(data), types=hist, matches=matches)


def prepare(work):
    bank = work / "inputs"
    bank.mkdir(parents=True, exist_ok=True)
    check(set(REFS) == {*MIXES, "cluster"}, "Incomplete dense references")
    for name, data, reference in generate():
        check(reference == REFS[name], f"Dense input drift for {name}")
        (bank / f"{name}.bin").write_bytes(data)
