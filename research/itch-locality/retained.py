"""Independent wire reference for the follow-up policies. True means stage."""
import struct

from routing import _windows

_FRAME = struct.Struct(">HcH")


def route(window, recent, promoted, previous=False):
    """Tables hold full locates or None. Pass promoted=None to omit protection."""
    pos = hits = misses = 0
    for probe in range(5 if previous else 16):
        if pos + _FRAME.size > len(window):
            return False
        length, code, key = _FRAME.unpack_from(window, pos)
        pos += length + 2
        if length < 3 or pos > len(window) or code not in (b"E", b"C", b"P"):
            return False

        slot = key % 512
        repeat = recent[slot] == key
        remembered = promoted is not None and promoted[slot] == key
        recent[slot] = key
        if promoted is not None and repeat:
            promoted[slot] = key

        if repeat or (previous and remembered):
            hits += 1
            if (not previous and probe == 0) or hits == 2:
                return False
        else:
            misses += 1
            if previous and misses == 4:
                return True
    return True


def choices(data: bytes, passes: int, protect: bool) -> list[bool]:
    """Return decisions for all passes with both tables retained across passes."""
    if type(passes) is not int or passes < 1 or type(protect) is not bool:
        raise ValueError("Invalid pass count or protection flag")
    windows = list(_windows(data))
    recent = [None] * 512
    promoted = [None] * 512 if protect else None
    previous = False
    result = []
    for _ in range(passes):
        for window in windows:
            previous = route(window, recent, promoted, previous)
            result.append(previous)
    return result
