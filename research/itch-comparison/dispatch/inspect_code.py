#!/usr/bin/env python3
"""Static inspection of an unstripped Linux x86-64 replay binary with GNU binutils.

Count instruction sites within exact ELF symbol extents, including error paths
and padding inside the symbol. Neither execution frequencies nor branch misses
can be read from these counts. The input binary is never executed.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess


def _tool(*args):
    return subprocess.check_output(args, text=True, env={**os.environ, "LC_ALL": "C"})


def _role(name):
    if "::replay_binary_file<" in name or "18replay_binary_fileI" in name or " itch::parse<" in name:
        return "replay"
    if re.search(r"10decode_oneI|::(decode_one|dispatch_body|decode_bulk|basic_decoder|binary_file_cursor|"
                 r"parse_impl|decode_typed|for_each_message)\b", name):
        return "decoder"
    if re.search(r"\b(Receiver|Trace)::|::_M_invoke\(", name):
        return "handler"
    if name.startswith(("measurement::run(", "prepare(Trace&)::")):
        return "enclosing"
    return None


def _summary(start, size, code, rodata):
    """GNU objdump in AT&T syntax prefixes indirect call/jump operands with '*'."""
    result = dict(instructions=0, conditional_jumps=0, direct_jumps=0, indirect_jumps=0,
                  direct_calls=0, indirect_calls=0, returns=0, compares=0, byte_swaps=0,
                  left_shifts=0, bitwise_or=0, rsp_address_sites=0)
    refs, indirect = set(), []
    addr = start
    while addr < start + size:
        if addr not in code:
            raise ValueError(f"missing disassembly at {addr:#x}")
        length, asm = code[addr]
        result["instructions"] += 1
        parts = asm.split()
        while parts[0] in ("notrack", "bnd", "rep", "repz", "repnz", "data16", "addr32",
                            "cs", "ds", "es", "fs", "gs", "ss"):
            parts.pop(0)
        op = parts[0]
        if op in ("jmp", "jmpq", "call", "callq"):
            kind = "jumps" if op.startswith("j") else "calls"
            if parts[1].startswith("*"):
                indirect.append(hex(addr))
                result["indirect_" + kind] += 1
            else:
                result["direct_" + kind] += 1
        elif op.startswith(("j", "loop")):
            result["conditional_jumps"] += 1
        elif op.startswith("ret"):
            result["returns"] += 1
        elif op in ("cmp", "cmpb", "cmpw", "cmpl", "cmpq"):
            result["compares"] += 1
        elif op.startswith(("bswap", "movbe")):
            result["byte_swaps"] += 1
        elif op in ("shl", "sal"):
            result["left_shifts"] += 1
        elif op == "or":
            result["bitwise_or"] += 1
        if "(%rsp" in asm:
            result["rsp_address_sites"] += 1
        ref = re.search(r"#\s*([0-9a-f]+)\s", asm)
        if ref and int(ref[1], 16) in rodata:
            refs.add(int(ref[1], 16))
        addr += length
    if addr != start + size:
        raise ValueError(f"instruction crosses symbol end at {start+size:#x}")
    return dict(result, indirect_sites=indirect, rodata_targets=list(map(hex, sorted(refs))))


def inspect_binary(path: Path) -> dict:
    path = path.resolve(strict=True)
    if "file format elf64-x86-64" not in _tool("objdump", "-f", path):
        raise ValueError("expected an x86-64 ELF binary")
    segments = {name: range(int(addr), int(addr) + int(size))
                for name, size, addr in re.findall(r"^(\.\S+)\s+(\d+)\s+(\d+)\s*$",
                                                  _tool("size", "-A", "-d", path), re.M)}
    code = {}
    for line in _tool("objdump", "-d", "-w", "-j", ".text", path).splitlines():
        match = re.match(r"^\s*([0-9a-f]+):\t([0-9a-f ]+)\t(.+)", line)
        if match:
            code[int(match[1], 16)] = (len(match[2].split()), match[3])

    functions, tables = [], []
    for line in _tool("nm", "-n", "-S", "-C", "--defined-only", path).splitlines():
        m = re.match(r"^([0-9a-f]+) ([0-9a-f]+) (\S) (.*)", line)
        if not m:
            continue
        addr, size, kind, name = int(m[1], 16), int(m[2], 16), m[3], m[4]
        symbol = dict(name=name, address=hex(addr), bytes=size)
        if kind in "TtWw" and size and addr in segments[".text"]:
            role = _role(name)
            if role:
                stats = _summary(addr, size, code, segments.get(".rodata", range(0)))
                functions.append(dict(symbol, role=role, **stats))
        # Some binutils releases leave Clang's constrained-template local
        # statics mangled. Match the Itanium local-name suffixes as well.
        elif kind in "rRuVvDd" and re.search(
                r"E(?:5sizes|6routes)$|CSWTCH|switch\.table|::(?:sizes|routes|table|lookup|SIZE_TABLE|kBodyLength|"
                r"kDenseIndex|known_messages)\b", name):
            tables.append(symbol)

    if not functions:
        raise ValueError("no recognized benchmark symbols, use an unstripped timed executable")
    # A lambda may include checks, setup or a full batch. Never label it as
    # isolated replay code, even if this compiler inlined the whole decoder.
    replay = [f for f in functions if f["role"] == "replay"]
    data = path.read_bytes()
    return dict(format="elf64-x86-64", sha256=hashlib.sha256(data).hexdigest(),
                file_bytes=len(data), sections={k: len(v) for k, v in segments.items()},
                replay_bytes=replay[0]["bytes"] if len(replay) == 1 else None,
                functions=functions, tables=tables,
                scope="Static ELF symbol extents and instruction sites. Enclosing functions "
                      "include harness work. Conditional jumps are separate from unconditional "
                      "direct and indirect jumps. Byte swaps count bswap and movbe. RSP address "
                      "sites count explicit (%rsp...) operands, not spill events. Tables list "
                      "named candidates only. Read-only targets may include constants. "
                      "No execution or misprediction counts.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    print(json.dumps(inspect_binary(parser.parse_args().binary), indent=2))
