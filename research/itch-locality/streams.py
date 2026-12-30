"""Synthetic ITCH streams with stationary and changing stock-locate locality."""
from functools import cache
from pathlib import Path
import runpy

# Keep the previous generators and their input fingerprints without modifying sys.path.
_tapes = runpy.run_path(str(Path(__file__).resolve().parent.parent / "itch-latency/tapes.py"))
_splitmix64 = _tapes["corpus"]["splitmix64"]
FRAMES = _tapes["FRAMES"]
WIDTH = 64
WINDOWS = FRAMES // WIDTH
CASES = ("hot", "wide", "rotate", "slow", "fast", "skew", "mixed", "sparse")
_PERIOD = {"slow": 128, "fast": 4, "skew": 64, "mixed": 128, "sparse": 128}


def labels(name: str) -> list[bool]:
    """True for a wide target distribution. These labels are for offline analysis."""
    if name not in CASES:
        raise ValueError(f"Unknown locality stream {name}")
    if name in _PERIOD:
        return [bool((i // _PERIOD[name]) % 2) for i in range(WINDOWS)]
    return [name == "wide"] * WINDOWS


def _palettes():
    # Disjoint 64-row sets sampled without replacement across the full locate range.
    rng = _splitmix64(0x50414C45545445)  # PALETTE
    keys = {}
    while len(keys) < (WINDOWS // 128) * 64:
        keys[next(rng) & 65535] = None
    values = tuple(keys)
    return [values[i:i + 64] for i in range(0, len(values), 64)]


@cache
def _wide(rate):
    return _tapes["generate"](rate, "wide")


def make(name: str) -> bytes:
    """Keep the prior message sequence and rewrite only selected locate bytes."""
    regimes = labels(name)
    if name == "hot":
        return _tapes["generate"]("dense", "hot")
    source = _wide(name if name in ("mixed", "sparse") else "dense")
    if name == "wide":
        return source

    data = bytearray(source)
    palettes = _palettes()
    draws = _splitmix64(0x534B4557)  # SKEW, independent of keys and message order
    pos = 0
    for window, wide in enumerate(regimes):
        palette = palettes[window // 128 if name in ("rotate", "skew") else 0]
        for _ in range(WIDTH):
            use_wide = wide
            if name == "skew":
                use_wide = next(draws) % 100 < (80 if wide else 5)
            if not use_wide and source[pos + 2] in b"ECP":
                key = palette[source[pos + 4] & 63]
                data[pos + 3:pos + 5] = key.to_bytes(2, "big")
            pos += 2 + int.from_bytes(source[pos:pos + 2], "big")
    if pos != len(data):
        raise ValueError("Locality stream does not end on a window boundary")
    return bytes(data)
