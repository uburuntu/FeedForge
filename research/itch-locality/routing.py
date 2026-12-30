"""Independent wire-level reference for causal, burst-local prefetch decisions."""
import struct

_LENGTH = struct.Struct(">H")
_PREFIX = struct.Struct(">HBH")  # Payload length, type and stock locate.
_SLOTS = 512
_WIDTH = 64


def route(window, table, policy: str, previous: bool = False) -> bool:
    """Return True to defer writes. Start with table = [None] * 512.

    Keep the table across calls, passing the last decision as previous. Only
    inspected keys enter the table. The decoder still validates the full span.
    """
    if policy not in ("sample", "guard") or len(table) != _SLOTS:
        raise ValueError("Invalid routing policy or table size")
    # Once deferred, Guard needs two hits to switch back. All three probes
    # update the table, even if the first two already agree.
    majority = policy == "guard" and previous
    hits = 0
    budget = 16 if policy == "guard" and not previous else 3
    offset = 0
    for _ in range(budget):
        if len(window) - offset < _PREFIX.size:
            return False
        length, tag, locate = _PREFIX.unpack_from(window, offset)
        offset += _LENGTH.size + length
        if length < 3 or offset > len(window) or tag not in b"ECP":
            return False

        slot = locate % _SLOTS
        old, table[slot] = table[slot], locate
        if old == locate:
            if not majority:
                return False
            hits += 1
    return hits < 2


def _windows(data):
    """Index complete BinaryFILE frames once. Never expose a successor to route."""
    view = memoryview(data)
    pos = 0
    while pos < len(view):
        start = pos
        for _ in range(_WIDTH):
            if len(view) - pos < _LENGTH.size:
                raise ValueError("Missing length in 64-frame window")
            length, = _LENGTH.unpack_from(view, pos)
            pos += _LENGTH.size + length
            if not length or pos > len(view):
                raise ValueError("End marker or truncated frame")
        yield view[start:pos]


def choices(data: bytes, passes: int, policy: str) -> list[bool]:
    """Return all decisions in order, retaining history across pass boundaries."""
    if type(passes) is not int or passes < 1 or policy not in ("sample", "guard"):
        raise ValueError("Invalid pass count or routing policy")
    windows = list(_windows(data))
    table = [None] * _SLOTS
    previous = False
    result = []
    for _ in range(passes):
        for window in windows:
            previous = route(window, table, policy, previous)
            result.append(previous)
    return result
