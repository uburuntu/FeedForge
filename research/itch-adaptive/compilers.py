"""Extend the immutable sparse study with two adaptive emitters and SSSE3 controls."""
from concurrent.futures import ThreadPoolExecutor
from itertools import product
import json
from pathlib import Path
import shutil
import subprocess as sp
import sys
from tempfile import TemporaryDirectory

import regimes
import bench as prior
from bench import a, B, ROOT, STUDY, OLD, PINS, check, tree_hashes, toolchain
from cases import variants
import policy

sys.path.insert(0, str(OLD / "packed"))
from generate import transform

HERE = Path(__file__).resolve().parent
POLICIES = ("run", "window")
ADAPTIVE = (*POLICIES, "run_simd")
LANES = ("switch", "book", "table", "cursor", "simd", *ADAPTIVE)
# Register the additional inputs with the original audit and timing functions.
a.REFS.update(regimes.REFS)
REFS = a.REFS
BUILDS = [*product(a.CC, a.PROJ, LANES, a.KINDS),
          *product(a.CC, a.PROJ, ADAPTIVE, (*a.CHECKS, "transition"))]
TRANSITIONS = "914 transition checks passed\n"


def generate(work, gcc):
    base = ROOT / variants.EMITTER
    check(a.sha(base) == variants.PIN, "Unexpected emitter")
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        source = root / variants.EMITTER
        shutil.copytree(base.parent, source.parent)
        for patch in (HERE / "adaptive.patch", STUDY / "probe/lookup.patch"):
            sp.run(["git", "apply", "--no-index", "--unidiff-zero", patch], cwd=root, check=True)
        flags = [gcc, "-std=c++23", "-I", ROOT / "include", "-I", HERE,
                 "-I", work / "deps/toml/include", "-DTOML_EXCEPTIONS=0", "-DTOML_MAX_NESTED_VALUES=32"]
        common = sorted(p for p in source.parent.glob("*.cpp") if p != source)
        sp.run([*flags, "-c", *common], cwd=root, check=True)
        for lane in POLICIES:
            compiler = work / ("feedforgec-" + lane)
            sp.run([*flags, f"-DFF_USE_WINDOW={int(lane == 'window')}", source,
                    *sorted(root.glob("*.o")), "-o", compiler], cwd=root, check=True)
            for proj, rel in a.HEADERS.items():
                header = work / "headers" / lane / rel
                header.parent.mkdir(parents=True, exist_ok=True)
                pipeline = STUDY / "narrow.toml" if proj == "matches" else ROOT / "pipelines/order_events.toml"
                sp.run([compiler, "compile", "--schema", policy.SCHEMA, "--pipeline", pipeline,
                        "--output", header], check=True)
                text = header.read_text()
                old = (work / "headers/table" / rel).read_text()
                check(text.count("static constexpr auto skip_lengths") == 1
                      and text.split("replay_binary_file(")[0] == old.split("replay_binary_file(")[0]
                      and text.split("class chunked_replayer")[1] == old.split("class chunked_replayer")[1],
                      "Unexpected generated header change")
    for source, lane in (("table", "simd"), ("run", "run_simd")):
        for rel in a.HEADERS.values():
            target = work / "headers" / lane / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(transform((work / "headers" / source / rel).read_text(), rel, "simd"))


def setup(work, gcc, cache=None):
    if cache:
        # Accept a prior build only after verifying all source revisions, input and header hashes.
        work.mkdir(parents=True)
        for name in ("inputs", "deps", "headers"):
            shutil.copytree(cache / name, work / name)
    else:
        prior.prepare(work, gcc)
        prior.emitter.generate(work, gcc)
    check(tree_hashes(work / "headers") == prior.PINNED["headers"], "Control header drift")
    regimes.prepare(work)
    a.validate_inputs(work)
    generate(work, gcc)


def test_policies(work, cxx):
    # The original policy driver accepts a list of study compiler names.
    saved = policy.TREATMENTS
    try:
        policy.TREATMENTS = POLICIES
        return policy.verify(work, cxx)
    finally:
        policy.TREATMENTS = saved


def compile_all(work, compilers, jobs):
    out = work / "bin"
    out.mkdir()

    def one(task):
        cc, proj, lane, kind = task
        exe = out / "-".join(task)
        if kind == "transition":
            args = [*a.command(work, proj, lane, "guard")[:-1], HERE / "transition.cpp"]
        else:
            args = a.command(work, proj, lane, kind)
        sp.run([compilers[cc], *args, "-o", exe], check=True)
        if kind == "transition":
            result = sp.check_output([exe], text=True)
            check(result == TRANSITIONS, "Incomplete transition coverage")
        else:
            result = a.audit(exe, work, proj, kind)
        print("Checked", exe.name, flush=True)
        return exe.name, dict(sha256=a.sha(exe), passed=result)

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        binaries = dict(pool.map(one, BUILDS))
    a.validate_inputs(work)
    B.write(work / "binaries.json", binaries)
    calls = {cc: test_policies(work, cxx) for cc, cxx in compilers.items()}
    B.write(work / "policies.json", calls)
