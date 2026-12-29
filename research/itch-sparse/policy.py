"""Check policy and size extremes with real generated C++20 headers."""
import argparse
import json
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory

from cases import ROOT, HERE, STUDY, check, digest
from emitter import TREATMENTS

SCHEMA = ROOT / "schemas/nasdaq/totalview_itch_5_0.toml"
ALL = ROOT / "generated/include/feedforge/generated/nasdaq/itch50_all.hpp"


def extra(tag, n):
    message = f"""
[[messages]]
name = "synthetic_{n}"
type = "{tag}"
size = {n}

[[messages.fields]]
name = "message_type"
type = "alpha"
offset = 0
width = 1
role = "discriminator"
value = "{tag}"
"""
    if n != 1:
        message += f"""
[[messages.fields]]
name = "padding"
type = "reserved"
offset = 1
width = {n-1}
"""
    return message


def verify(work: Path, cxx: str):
    cases = {}
    with TemporaryDirectory() as temp:
        tmp = Path(temp)
        narrow = (STUDY / "narrow.toml").read_text()
        skip = narrow.replace('unknown_messages = "error"', 'unknown_messages = "skip"')
        (tmp / "skip.toml").write_text(skip)
        (tmp / "wide.toml").write_text(skip.replace("itch50_matches", "wide_matches"))
        suffix = "".join(extra(tag, n) for tag, n in zip("abcde", (1, 255, 256, 292, 65535), strict=True))
        (tmp / "schema.toml").write_text(SCHEMA.read_text() + suffix)
        for lane in TREATMENTS:
            dest = tmp / lane
            dest.mkdir()
            compiler = work / ("feedforgec-" + lane)
            row = {}
            for name, schema, pipeline in (
                ("all", SCHEMA, ROOT / "pipelines/all_messages.toml"),
                ("skip", SCHEMA, tmp / "skip.toml"),
                ("wide", tmp / "schema.toml", tmp / "wide.toml"),
            ):
                header = dest / (name + ".hpp")
                sp.run([compiler, "compile", "--schema", schema, "--pipeline", pipeline,
                        "--output", header], check=True)
                if name == "all":
                    check(header.read_bytes() == ALL.read_bytes(), "All-selected header changed")
                row[name] = digest(header.read_bytes())
            exe = dest / "policy"
            sp.run([cxx, "-std=c++20", "-O1", "-fsanitize=address,undefined",
                    "-fno-sanitize-recover=all", "-fno-omit-frame-pointer", "-no-pie",
                    "-I", dest, "-I", ROOT / "include", HERE / "policy.cpp", "-o", exe], check=True)
            row["result"] = sp.check_output([exe], text=True).strip()
            check(row["result"] == "policy checks passed", "Unexpected policy check output")
            cases[lane] = row
    return cases


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("work", type=Path)
    cli.add_argument("--cxx", default="g++")
    args = cli.parse_args()
    print(json.dumps(verify(args.work.resolve(), args.cxx), indent=2))
