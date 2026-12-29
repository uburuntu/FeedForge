"""Build the replay-only experiment alongside pinned adaptive controls."""
from concurrent.futures import ThreadPoolExecutor
from itertools import product
import json
from pathlib import Path
import shutil
import subprocess as sp
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
AD = HERE.parent / "itch-adaptive"
sys.path.insert(0, str(AD))
import compilers as control
from compilers import a, B, prior, check, ROOT, STUDY, PINS, variants, policy, tree_hashes, toolchain
import populations

POLICIES = ("split", "shared", "fused")
CONTROLS = ("switch", "book", "cursor", "run", "run_simd")
LANES = (*CONTROLS, *POLICIES)
REFS = a.REFS
EXTRA = {"transition": (AD / "transition.cpp", control.TRANSITIONS),
         "fields": (HERE / "fields.cpp", "255744 field checks passed\n"),
         "sink": (HERE / "sink.cpp", "4 sink checks passed\n")}
BUILDS = [*product(a.CC, ["matches"], LANES, a.KINDS),
          *product(a.CC, ["matches"], POLICIES, (*a.CHECKS, *EXTRA))]


def generate(work, gcc):
    base = ROOT / variants.EMITTER
    check(a.sha(base) == variants.PIN, "Unexpected emitter")
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        source = root / variants.EMITTER
        shutil.copytree(base.parent, source.parent)
        for patch in (HERE / "dense.patch", STUDY / "probe/lookup.patch"):
            sp.run(["git", "apply", "--no-index", "--unidiff-zero", patch], cwd=root, check=True)
        flags = [gcc, "-std=c++23", "-I", ROOT / "include", "-I", HERE,
                 "-I", work / "deps/toml/include", "-DTOML_EXCEPTIONS=0", "-DTOML_MAX_NESTED_VALUES=32"]
        common = sorted(p for p in source.parent.glob("*.cpp") if p != source)
        sp.run([*flags, "-c", *common], cwd=root, check=True)
        for style, lane in enumerate(POLICIES, 1):
            compiler = work / ("feedforgec-" + lane)
            sp.run([*flags, f"-DFF_DENSE_STYLE={style}", source,
                    *sorted(root.glob("*.o")), "-o", compiler], cwd=root, check=True)
            for proj, rel in a.HEADERS.items():
                header = work / "headers" / lane / rel
                header.parent.mkdir(parents=True, exist_ok=True)
                pipeline = STUDY / "narrow.toml" if proj == "matches" else ROOT / "pipelines/order_events.toml"
                sp.run([compiler, "compile", "--schema", policy.SCHEMA, "--pipeline", pipeline,
                        "--output", header], check=True)
                text = header.read_text()
                old = (work / "headers/table" / rel).read_text()
                if proj != "matches":
                    check(text == old, "Ineligible projection changed")
                    continue
                check(text.count("static constexpr auto skip_lengths") == 1
                      and text.split("replay_binary_file(")[0] == old.split("replay_binary_file(")[0]
                      and text.split("class chunked_replayer")[1] == old.split("class chunked_replayer")[1],
                      "Unexpected generated header change")


def setup(work, gcc, cache=None):
    if cache:
        work.mkdir(parents=True)
        for name in ("inputs", "deps", "headers"):
            shutil.copytree(cache / name, work / name)
    else:
        # Only register the extra streams after building the adaptive control set.
        for name in populations.REFS:
            REFS.pop(name, None)
        control.setup(work, gcc)
    pins = json.loads((AD / "headers.json").read_bytes())
    check(tree_hashes(work / "headers") == pins["headers"], "Control header drift")
    REFS.update(populations.REFS)
    populations.prepare(work)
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
        if kind in EXTRA:
            args = [*a.command(work, proj, lane, "guard")[:-1], EXTRA[kind][0]]
        else:
            args = a.command(work, proj, lane, kind)
        sp.run([compilers[cc], *args, "-o", exe], check=True)
        if kind in EXTRA:
            result = sp.check_output([exe], text=True)
            check(result == EXTRA[kind][1], "Incomplete " + kind + " coverage")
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
