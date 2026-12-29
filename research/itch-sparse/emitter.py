"""Build a study compiler in temporary storage. Never replace a shipped header."""
import argparse
from pathlib import Path
import shutil
import subprocess as sp
import tempfile

from cases import ROOT, HERE, STUDY, variants, check, digest

TREATMENTS = ("gate", "offset", "cursor")
HEADERS = {"orders": variants.ORDERS, "matches": variants.MATCHES}


def generate(work, cxx):
    base = ROOT / variants.EMITTER
    check(digest(base.read_bytes()) == variants.PIN, "Unexpected compiler revision")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        source = root / variants.EMITTER
        shutil.copytree(base.parent, source.parent)
        sp.run(["git", "apply", "--no-index", "--unidiff-zero", HERE / "emitter.patch"],
               cwd=root, check=True)
        flags = [cxx, "-std=c++23", "-I", ROOT / "include", "-I", HERE,
                 "-I", work / "deps/toml/include", "-DTOML_EXCEPTIONS=0", "-DTOML_MAX_NESTED_VALUES=32"]
        common = sorted(p for p in source.parent.glob("*.cpp") if p != source)
        sp.run([*flags, "-c", *common], cwd=root, check=True)
        for style, lane in enumerate(TREATMENTS, 1):
            compiler = work / ("feedforgec-" + lane)
            sp.run([*flags, f"-DFF_SKIP_STYLE={style}", source, *sorted(root.glob("*.o")),
                    "-o", compiler], cwd=root, check=True)
            for proj, rel in HEADERS.items():
                header = work / "headers" / lane / rel
                header.parent.mkdir(parents=True, exist_ok=True)
                pipeline = STUDY / "narrow.toml" if proj == "matches" else ROOT / "pipelines/order_events.toml"
                sp.run([compiler, "compile", "--schema", ROOT / "schemas/nasdaq/totalview_itch_5_0.toml",
                        "--pipeline", pipeline, "--output", header], check=True)
                # Restrict changes to the one-shot replay definition.
                text = header.read_text()
                old = (work / "headers/switch" / rel).read_text()
                check(text.count("static constexpr auto skip_lengths") == 1
                      and text.split("replay_binary_file(")[0] == old.split("replay_binary_file(")[0]
                      and text.split("class chunked_replayer")[1] == old.split("class chunked_replayer")[1],
                      "Unexpected generated header change")
                print(lane, rel, digest(header.read_bytes()), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("work", type=Path)
    cli.add_argument("--gcc", default="g++")
    args = cli.parse_args()
    generate(args.work.resolve(), args.gcc)
