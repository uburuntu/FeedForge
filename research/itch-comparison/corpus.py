"""Deterministic structural ITCH fixtures. No trading-day semantics or licensed data."""
import json
import tomllib
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
MIXES = json.loads((HERE / "mixes.json").read_text())
ORDERS = "AFECXDUP"
MATCHES = "ECP"
TYPES = "SRHYLVWKJhAFECXDUPQBINO"
MASK = (1 << 64) - 1


def check(ok, message):
    if not ok:
        raise ValueError(message)


def fixtures(feedforge):
    payloads = {}
    for path in sorted((feedforge / "tests/fixtures/itch50").glob("*.toml")):
        item = tomllib.loads(path.read_text())
        data = bytes.fromhex(item["raw_hex"])
        tag = item["message_type"]
        check(item["review_status"] == "approved", path)
        check(len(data) == item["raw_size"] and chr(data[0]) == tag, path)
        payloads[tag] = data
    check("".join(payloads) == TYPES, "unexpected ITCH fixture inventory")
    for mix in MIXES.values():
        counts = mix["types"]
        check(sum(counts.values()) == mix["messages"], "source count drift")
        size = sum((2 + len(payloads[k])) * n for k, n in counts.items())
        check(size == mix["bytes"], "source byte count drift")
    return payloads


def splitmix64(seed):
    while True:
        seed = (seed + 0x9E3779B97F4A7C15) & MASK
        x = seed
        x = ((x ^ (x >> 30)) * 0xBF58476D1CE4E5B9) & MASK
        x = ((x ^ (x >> 27)) * 0x94D049BB133111EB) & MASK
        yield x ^ (x >> 31)


def tag_order(mix, size):
    """Largest remainders, ASCII tie break, then deterministic Fisher–Yates."""
    counts, n = mix["types"], mix["messages"]
    freq = {t: size * c // n for t, c in counts.items()}
    by_remainder = sorted(counts, key=lambda t: (-(size * counts[t] % n), t))
    for tag in by_remainder[:size - sum(freq.values())]:
        freq[tag] += 1
    tags = [t for t in sorted(freq) for _ in range(freq[t])]
    rng = splitmix64(mix["seed"])
    for i in range(size - 1, 0, -1):
        j = next(rng) % (i + 1)
        tags[i], tags[j] = tags[j], tags[i]
    return tags


def vary(tag, template, index, value):
    """Vary multi-byte fields and flags, preserving the fixed layout."""
    b = bytearray(template)
    b[3:5] = (1 + index % 65535).to_bytes(2, "big")
    b[5:11] = (34_200_000_000_000 + 997 * index).to_bytes(6, "big")
    if tag not in ORDERS:
        return bytes(b)
    b[1:3] = (1 + value % 8000).to_bytes(2, "big")
    if tag != "P":
        b[11:19] = (value | 1).to_bytes(8, "big")
    qty = (1 + value % 99991).to_bytes(4, "big")
    price = (10000 + (value >> 16) % 100_000_000).to_bytes(4, "big")
    match = (value ^ 0x76543210FEDCBA98).to_bytes(8, "big")
    if tag in "AFP":
        b[19] = ord("B" if tag == "P" or value & 2 else "S")
        b[20:24] = qty
        b[24:32] = (b"TE      ", b"ABCDEFGH", b"HELLO   ", b"DEMOTEST")[value & 3]
        b[32:36] = price
        if tag == "F":
            b[36:40] = b"XYZ " if value & 1 else b"MPID"
        if tag == "P":
            b[36:44] = match
    elif tag in "ECX":
        b[19:23] = qty
        if tag in "EC":
            b[23:31] = match
        if tag == "C":
            b[31] = ord("Y" if value & 1 else "N")
            b[32:36] = price
    elif tag == "U":
        b[19:27] = match
        b[27:31] = qty
        b[31:35] = price
    check(len(b) == len(template), "field width changed")
    return bytes(b)


def mixed(templates, mix, size, grouped):
    rng = splitmix64(mix["seed"] ^ 0xA52D94BC)
    tags = tag_order(mix, size)
    for lo in range(0, size, 128):
        block = [vary(t, templates[t], lo + k, next(rng))
                 for k, t in enumerate(tags[lo:lo + 128])]
        if grouped:
            block.sort(key=lambda p: p[0])
        yield from block


def materialize(payloads):
    """Order events have precisely the original fields except tracking number."""
    data, trace, hist = bytearray(), bytearray(), Counter()
    for p in payloads:
        tag = chr(p[0])
        hist[tag] += 1
        data.extend(len(p).to_bytes(2, "big"))
        data.extend(p)
        if tag in ORDERS:
            trace.extend(p[:3])
            trace.extend(p[5:])
    return bytes(data), bytes(trace), dict(sorted(hist.items()))


def cases(templates, size):
    for label, tags in [("order8", ORDERS), ("shared22", TYPES[:-1]), ("coverage23", TYPES)]:
        yield label, materialize(templates[t] for t in tags)
    for date, mix in MIXES.items():
        for order in ("shuffled", "grouped"):
            yield f"{date}-{order}", materialize(mixed(templates, mix, size, order == "grouped"))
