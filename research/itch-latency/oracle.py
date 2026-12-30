"""Expected ITCH observer words and per-locate activity after repeated full scans."""
from pathlib import Path
import runpy
import struct

_WIRE = runpy.run_path(str(Path(__file__).resolve().parent.parent / "itch-comparison/reference.py"))

_MASK = (1 << 64) - 1
_SLOTS = 1 << 16
_RECORD = struct.Struct(">BH6sIQ")


def expected(data: bytes, passes: int) -> dict:
    if type(passes) is not int or passes < 1:
        raise ValueError("Expected at least one complete scan")
    # The uniform observer uses a struct-based reader. For the activity state
    # use the independent ordered byte trace, then group it by stock locate.
    uniform = _WIRE["reference"](data, "matches")
    trace = _WIRE["match_trace"](data)
    if len(trace) != uniform["events"] * _RECORD.size:
        raise ValueError("Event count mismatch")
    rows = {}
    for tag, locate, timestamp, shares, match in _RECORD.iter_unpack(trace):
        row = rows.setdefault(locate, [0] * 8)
        i = 2 * b"ECP".index(tag)
        row[i] += 1
        row[i + 1] += shares
        row[6] = int.from_bytes(timestamp, "big")
        row[7] = match

    # Replaying the same records multiplies the additive counters only.
    digest = 0xcbf29ce484222325
    empty = [0] * 8
    for locate in range(_SLOTS):
        row = rows.get(locate, empty)
        for i, word in enumerate(row):
            if i < 6:
                word = (word * passes) & _MASK
            digest = ((digest ^ word) * 0x100000001b3) & _MASK
    return dict(events=uniform["events"], words=uniform["words"], digest=digest, touched=len(rows))
