#!/usr/bin/env python3
"""Build the pinned FeedForge compiler. Compare three generated E/C/P decoders."""
import argparse
import json
import os
import platform
import re
import subprocess as sp
import tempfile
from pathlib import Path

from corpus import HERE, MASK, MIXES, check, fixtures, mixed
from preflight import FLAGS, PINS, digest, sources


def rot(value, shift):
    return ((value << shift) & MASK) | (value >> (64 - shift))


def reference(templates):
    total, count, data = 0, 0, bytearray()
    for p in mixed(templates, MIXES["2019-12-30"], 65536, False):
        data.extend(len(p).to_bytes(2, "big"))
        data.extend(p)
        if p[0] not in b"ECP":
            continue
        count += 1
        q, m = (20, 36) if p[0] == ord("P") else (19, 23)
        qty = int.from_bytes(p[q:q+4], "big")
        match = int.from_bytes(p[m:m+8], "big")
        ts, loc = int.from_bytes(p[5:11], "big"), int.from_bytes(p[1:3], "big")
        total = (rot(total, 7) + ts + loc) & MASK
        total ^= rot(match, 11) ^ (qty << 8) ^ p[0]
    return bytes(data), [count, total]


COMPILER_PINS = {"toml": ["marzer/tomlplusplus", "30172438cee64926dc41fdd9c11fb3ba5b2ba9de"]}


def build_compiler(src, cxx, compiler):
    ff = src["ff"]
    cli = sorted((ff / "src/feedforgec").glob("*.cpp"))
    sp.run([cxx, "-std=c++23", "-I", ff / "include", "-I", src["toml"] / "include",
            "-DTOML_EXCEPTIONS=0", "-DTOML_MAX_NESTED_VALUES=32", *cli, "-o", compiler], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new output directory")
    out = parser.parse_args().out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    cxx = os.environ.get("CXX", "c++")
    pins = {"ff": PINS["ff"], **COMPILER_PINS}
    info = dict(compiler=sp.check_output([cxx, "--version"], text=True).splitlines()[0],
                target=sp.check_output([cxx, "-dumpmachine"], text=True).strip(),
                flags=FLAGS, sources=pins, results={})
    if platform.system() == "Darwin":
        check(platform.machine() == "arm64" and info["target"].startswith(("arm64", "aarch64")),
              "use native arm64 tools")
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        work = Path(tmp)
        src = sources(work, pins)
        ff = src["ff"]
        compiler = work / "feedforgec"
        build_compiler(src, cxx, compiler)
        data, expected = reference(fixtures(ff))
        check(expected[0] > 0, "empty match projection")
        info.update(input_sha256=digest(data), frames=65536, events=expected[0], checksum=expected[1])
        narrow = (HERE / "narrow.toml").read_text()
        variants = {
            "narrow": narrow,
            "wide": re.sub(r"^fields = .*", 'fields = ["*"]', narrow, flags=re.MULTILINE),
            "reordered": re.sub(r'"(executed_shares|shares)", "match_number"',
                                r'"match_number", "\1"', narrow),
        }
        check(len(set(variants.values())) == 3, "expected three different field lists")
        for name, text in variants.items():
            dest = out / name
            dest.mkdir()
            toml = dest / "input.toml"
            toml.write_text(text)
            header = dest / "itch50_matches.hpp"
            sp.run([compiler, "compile", "--schema", ff / "schemas/nasdaq/totalview_itch_5_0.toml",
                    "--pipeline", toml, "--output", header], check=True)
            asm = dest / "observer.s"
            flags = [cxx, *FLAGS, "-I", dest, "-I", ff / "include"]
            sp.run([*flags, "-S", HERE / "field_probe.cpp", "-o", asm], check=True)
            # Link exactly the generated assembly that is compared below.
            exe = work / name
            sp.run([cxx, *FLAGS, asm, HERE / "field_main.cpp", "-o", exe], check=True)
            actual = list(map(int, sp.check_output([exe], input=data).split()))
            check(actual == expected, f"{name}: observer mismatch")
            info["results"][name] = dict(header_bytes=header.stat().st_size,
                                           header_sha256=digest(header.read_bytes()),
                                           asm_sha256=digest(asm.read_bytes()))
        check(len({v["header_sha256"] for v in info["results"].values()}) == 3,
              "field lists produced duplicate headers")
    identical = (out / "narrow/observer.s").read_bytes() == (out / "wide/observer.s").read_bytes()
    info["narrow_wide_assembly_identical"] = identical
    (out / "codegen.json").write_text(json.dumps(info, indent=2) + "\n")
    print(f"All observers agree. Narrow and wide assembly byte-identical: {identical}")


if __name__ == "__main__":
    main()
