"""Capture Apple tool output and exact __TEXT,__text bytes for thin arm64 builds."""
import hashlib
import os
from pathlib import Path
import re
from struct import Struct
import subprocess


HEADER = Struct("<8I")                     # mach_header_64
SEGMENT = Struct("<II16sQQQQiiII")         # segment_command_64
SECTION = Struct("<16s16sQQIIIIIIII")      # section_64
LOAD = Struct("<II")


def _text(data, *, object_file=False):
    """Locate one file-backed code section. Never hash otool's text formatting."""
    if len(data) < HEADER.size:
        raise ValueError("short Mach-O header")
    magic, cpu, _, kind, ncmds, size, _, _ = HEADER.unpack_from(data)
    if magic != 0xfeedfacf or cpu != 0x0100000c or kind != (1 if object_file else 2):
        raise ValueError("expected a thin arm64 Mach-O of the requested file type")
    pos, limit = HEADER.size, HEADER.size + size
    if limit > len(data):
        raise ValueError("truncated load commands")
    found = []
    for _ in range(ncmds):
        if pos + LOAD.size > limit:
            raise ValueError("truncated load command")
        cmd, length = LOAD.unpack_from(data, pos)
        if length < LOAD.size or length % 8 or pos + length > limit:
            raise ValueError("invalid load command size")
        if cmd == 0x19:  # LC_SEGMENT_64
            if length < SEGMENT.size:
                raise ValueError("short segment")
            _, _, name, vm, vsize, file, fsize, _, _, count, _ = SEGMENT.unpack_from(data, pos)
            if length != SEGMENT.size + count * SECTION.size or file + fsize > len(data):
                raise ValueError("invalid segment bounds")
            for i in range(count):
                start = pos + SEGMENT.size + i * SECTION.size
                sect, seg, addr, n, off, _, _, _, flags, *_ = SECTION.unpack_from(data, start)
                if sect.rstrip(b"\0") != b"__text" or seg.rstrip(b"\0") != b"__TEXT":
                    continue
                if not object_file and name != seg:
                    raise ValueError("wrong text segment")
                if (flags & 0xff or n == 0 or (addr | off | n) % 4
                        or not (max(file, limit) <= off and off + n <= file + fsize)
                        or addr - vm != off - file or addr + n > vm + vsize):
                    raise ValueError("invalid __TEXT,__text bounds")
                found.append((addr, data[off:off + n]))
        pos += length
    if pos != limit or len(found) != 1:
        raise ValueError("expected exactly one __TEXT,__text section")
    return found[0]


def _replay(base, code, symbols, asm):
    """Estimate the interval to the next text symbol. Mach-O nlist has no size field."""
    end = base + len(code)
    labels = [(int(a, 16), name) for a, name in re.findall(
        r"^\s*([0-9a-fA-F]+)\s+[tT]\s+(.+)$", symbols, re.M) if base <= int(a, 16) < end]
    hits = {a for a, name in labels if "18replay_binary_fileI" in name
            or "::replay_binary_file<" in name}
    if len(hits) != 1:
        return None
    start = hits.pop()
    stop = min((a for a, _ in labels if a > start), default=end)
    # Depending on the local otool, the mnemonic may follow a raw instruction word.
    sites = {}
    for address, op in re.findall(
            r"(?im)^[ \t]*([0-9a-f]{8,16}):?[ \t]+(?:[0-9a-f]{8}[ \t]+|"
            r"(?:[0-9a-f]{2}[ \t]+){4})?([a-z][a-z0-9.]*)\b", asm):
        addr = int(address, 16)
        if start <= addr < stop:
            sites[addr] = op.lower()
    if (stop - start) % 4 or sites.keys() != set(range(start, stop, 4)):
        return None
    return dict(address=hex(start), span_bytes=stop - start,
                span_sha256=hashlib.sha256(code[start-base:stop-base]).hexdigest(),
                conditional_jumps=sum(op.startswith("b.") or op in ("cbz", "cbnz", "tbz", "tbnz")
                                      for op in sites.values()),
                direct_jumps=sum(op == "b" for op in sites.values()),
                indirect_jumps=sum(op in ("br", "braa", "brab", "braaz", "brabz")
                                   for op in sites.values()),
                direct_calls=sum(op == "bl" for op in sites.values()),
                indirect_calls=sum(op.startswith("blr") for op in sites.values()))


def capture(binary: Path, out: Path) -> dict:
    """Write basename-only evidence, leaving the executable and source tree untouched."""
    data = binary.read_bytes()
    base, code = _text(data)
    commands = {"lipo": ["-archs"], "size": ["-arch", "arm64", "-m"],
                "nm": ["-arch", "arm64", "-n", "-s", "__TEXT", "__text"],
                "otool": ["-arch", "arm64", "-tv"]}
    outputs = {}
    for tool, args in commands.items():
        report = subprocess.check_output(
            ["xcrun", "--sdk", "macosx", tool, *args, "./" + binary.name],
            cwd=binary.parent, env={**os.environ, "LC_ALL": "C"}, text=True,
            stderr=subprocess.DEVNULL)
        if not report.strip() or any(s in report for s in
                                     ("/Users/", "/home/", "/var/folders/", str(Path.home()) + "/")):
            raise ValueError(f"empty or path-bearing {tool} report")
        if tool == "lipo" and report.strip() != "arm64":
            raise ValueError("lipo did not confirm a thin arm64 binary")
        outputs[tool] = report
    if data != binary.read_bytes():
        raise ValueError("binary changed during inspection")
    out.mkdir(parents=True, exist_ok=True)
    reports = {}
    for tool, report in outputs.items():
        name = f"{binary.name}.{tool}.txt"
        with (out / name).open("xb") as file:
            file.write(report.encode())
        reports[name] = hashlib.sha256(report.encode()).hexdigest()
    return dict(format="mach-o-arm64", arch="arm64", sha256=hashlib.sha256(data).hexdigest(),
                file_bytes=len(data), text_sha256=hashlib.sha256(code).hexdigest(),
                text_bytes=len(code), reports=reports,
                replay=_replay(base, code, outputs["nm"], outputs["otool"]),
                scope="SHA-256 covers exact __TEXT,__text bytes excluding file metadata. "
                      "Replay spans extend to the next text symbol or section end and can "
                      "include padding. Counts are static sites. Null means replay may be "
                      "inlined, ambiguous or incompletely disassembled.")
