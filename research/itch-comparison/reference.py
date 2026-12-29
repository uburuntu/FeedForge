"""Untimed ITCH 5.0 observer. Independent of the C++ adapters and corpus generator."""
from struct import Struct


# Nasdaq TotalView-ITCH 5.0 payload lengths, including the tag, excluding the prefix.
_SIZES = {
    ord("S"): 12, ord("R"): 39, ord("H"): 25, ord("Y"): 20, ord("L"): 26,
    ord("V"): 35, ord("W"): 12, ord("K"): 28, ord("J"): 35, ord("h"): 21,
    ord("A"): 36, ord("F"): 40, ord("E"): 31, ord("C"): 36, ord("X"): 23,
    ord("D"): 19, ord("U"): 35, ord("P"): 44, ord("Q"): 40, ord("B"): 19,
    ord("I"): 50, ord("N"): 20, ord("O"): 48,
}

# B,H,2x,6s = tag, locate, omitted tracking number, timestamp. Q and I also
# preserve all stock and attribution bytes as single big-endian words.
_ORDERS = {
    "A": "QBIQI", "F": "QBIQII", "E": "QIQ", "C": "QIQBI",
    "X": "QI", "D": "Q", "U": "QQII", "P": "QBIQIQ",
}
_MATCHES = {"E": "8xIQ", "C": "8xIQ5x", "P": "9xI12xQ"}
_READERS = {
    name: {ord(tag): Struct(">BH2x6s" + fmt).unpack_from for tag, fmt in fields.items()}
    for name, fields in (("orders", _ORDERS), ("matches", _MATCHES))
}
_MASK = (1 << 64) - 1


def _frames(data: bytes):
    """Yield (tag, payload offset) for a marker-free fragment, including skips."""
    pos = 0
    end = len(data)
    while pos < end:
        if end - pos < 2:
            raise ValueError(f"short length prefix at byte {pos}")
        n = (data[pos] << 8) | data[pos + 1]
        start = pos + 2
        if n == 0:
            raise ValueError(f"unexpected end marker at byte {pos}")
        if start + n > end:
            raise ValueError(f"short payload at byte {pos}")
        tag = data[start]
        expected = _SIZES.get(tag)
        if expected is None:
            raise ValueError(f"unknown ITCH type 0x{tag:02x} at byte {start}")
        if n != expected:
            raise ValueError(f"wrong size at byte {pos}: expected {expected}, got {n}")
        yield tag, start
        pos = start + n


def reference(data: bytes, projection: str) -> dict:
    """Compute expected counts and four unsigned observer words for one pass."""
    if projection not in _READERS:
        raise ValueError(f"unknown projection {projection!r}")
    readers = _READERS[projection]
    frames = events = 0
    words = [0, 0, 0, 0]
    for tag, start in _frames(data):
        frames += 1
        read = readers.get(tag)
        if read is None:
            continue
        events += 1
        fields = read(data, start)
        # Restart the field index at each event, retaining all four lanes.
        for j, word in enumerate(fields):
            if j == 2:
                word = int.from_bytes(word, "big")
            lane = j % 4
            old = words[lane]
            words[lane] = (((old << 13) | (old >> 51)) + word + 1) & _MASK
    return {"frames": frames, "bytes": len(data), "events": events, "words": words}


def match_trace(data: bytes) -> bytes:
    """Concatenate 21 bytes per E/C/P using wire offsets independent of the digest."""
    trace = bytearray()
    for tag, p in _frames(data):
        if tag not in b"ECP":
            continue
        trace.extend(data[p:p + 3])       # tag and locate
        trace.extend(data[p + 5:p + 11])  # timestamp
        if tag == ord("P"):
            trace.extend(data[p + 20:p + 24])
            trace.extend(data[p + 36:p + 44])
        else:
            trace.extend(data[p + 19:p + 31])  # executed shares and match
    return bytes(trace)
