#!/usr/bin/env python3
"""Generate isolated, checked ITCH dispatch variants from the pinned FeedForge emitter."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess as sp
import tempfile

HERE = Path(__file__).resolve().parent
EMITTER = Path("src/feedforgec/emit_cpp.cpp")
PIN = "90936fb75b502601ef5edff0f59dcbbf4be4194e0dceb96a6fe619a9ea65d7d0"
ORDERS = Path("feedforge/generated/nasdaq/itch50_order_events.hpp")
MATCHES = Path("itch50_matches.hpp")
VARIANTS = ("switch", "table", "unified", "hot")


def generate(out, ff, toml, cxx):
    """Compile the frontend once. Only the emitter translation unit varies."""
    if hashlib.sha256((ff / EMITTER).read_bytes()).hexdigest() != PIN:
        raise ValueError("unexpected FeedForge emitter revision")
    out.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        emitter = work / EMITTER
        shutil.copytree(ff / EMITTER.parent, emitter.parent)
        compiler = work / "feedforgec"
        flags = [cxx, "-std=c++23", "-I", ff / "include", "-I", toml / "include",
                 "-DTOML_EXCEPTIONS=0", "-DTOML_MAX_NESTED_VALUES=32"]
        common = sorted(p for p in emitter.parent.glob("*.cpp") if p != emitter)
        sp.run([*flags, "-c", *common], cwd=work, check=True)
        objects = [work / f"{p.stem}.o" for p in common]

        for variant in VARIANTS:
            shutil.copyfile(ff / EMITTER, emitter)
            extra = []
            if variant != "switch":
                if variant == "table":
                    patch = HERE.parent / "probe/lookup.patch"
                else:
                    patch = HERE / "generator/dispatch.patch"
                    extra = ["-I", patch.parent, f"-DSTUDY_{variant.upper()}"]
                sp.run(["git", "apply", "--no-index", "--unidiff-zero", patch],
                       cwd=work, check=True)
            sp.run([*flags, *extra, emitter, *objects, "-o", compiler], check=True)
            for path, pipeline in ((ORDERS, ff / "pipelines/order_events.toml"),
                                   (MATCHES, HERE.parent / "narrow.toml")):
                header = out / variant / path
                header.parent.mkdir(parents=True, exist_ok=True)
                sp.run([compiler, "compile", "--schema", ff / "schemas/nasdaq/totalview_itch_5_0.toml",
                        "--pipeline", pipeline, "--output", header], check=True)
                if variant == "switch" and path == ORDERS:
                    if header.read_bytes() != (ff / "generated/include" / ORDERS).read_bytes():
                        raise ValueError("stock order header differs from committed bytes")
                print(variant, path, hashlib.sha256(header.read_bytes()).hexdigest(), flush=True)

        for path in (ORDERS, MATCHES):
            if len({(out / variant / path).read_bytes() for variant in VARIANTS}) != len(VARIANTS):
                raise ValueError(f"duplicate dispatch output for {path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("out", "ff", "toml"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--cxx", default=os.environ.get("CXX", "c++"))
    args = parser.parse_args()
    generate(args.out.resolve(), args.ff.resolve(), args.toml.resolve(), args.cxx)
