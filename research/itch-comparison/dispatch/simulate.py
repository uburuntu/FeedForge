#!/usr/bin/env python3
"""Model branch and cache behavior over three complete replay calls per executable."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import subprocess


FLAGS = ["--tool=callgrind", "--collect-atstart=no", "--toggle-collect=*replay_binary_file*",
         "--branch-sim=yes", "--cache-sim=yes", "--compress-strings=no",
         "--I1=32768,8,64", "--D1=32768,8,64", "--LL=8388608,16,64"]
WORK = [("2019-12-30-shuffled", p) for p in ("orders", "matches")] + [
    (f"sweep-{bp}-{order}", "matches") for bp in ("00262", "05000")
    for order in ("shuffled", "grouped")]
COMPILERS = ("gcc", "clang")
VARIANTS = ("switch", "table", "unified", "hot", "nojt")
METRICS = ("Ir", "Bc", "Bi", "Bcm", "Bim", "I1mr")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_profile(text):
    """Verify event coverage and reconcile inclusive replay costs with file totals."""
    def field(key):
        found = re.findall(rf"^{key}:\s*(.+)$", text, re.M)
        if len(found) != 1:
            raise ValueError(f"expected a single Callgrind {key} record")
        return found[0].split()

    names = field("events")
    if len(names) != len(set(names)) or not set(METRICS).issubset(names):
        raise ValueError("missing or duplicate Callgrind events")

    def counts(values):
        # Callgrind suppresses trailing zeros, including Bi/Bim for direct dispatch.
        if not 0 < len(values) <= len(names) or not all(x.isdecimal() for x in values):
            raise ValueError("invalid Callgrind costs")
        return list(map(int, values)) + [0] * (len(names) - len(values))

    total = counts(field("totals"))
    if total != counts(field("summary")):
        raise ValueError("Callgrind summary and totals disagree")
    edges = re.findall(r"^cfn=(.*::replay_binary_file<.*)\ncalls=(\d+) .*\n(.+)$", text, re.M)
    if len({name for name, _, _ in edges}) != 1 or sum(int(n) for _, n, _ in edges) != 3:
        raise ValueError("expected three calls to a single named replay symbol")
    if field("positions") != ["line"]:
        raise ValueError("unexpected Callgrind cost layout")
    inclusive = [counts(cost.split()[1:]) for _, _, cost in edges]
    if [sum(column) for column in zip(*inclusive)] != total:
        raise ValueError("profile includes work outside the replay calls")
    stats = dict(zip(names, total))
    if not (stats["Ir"] > 0 and stats["Bc"] > 0 and stats["Bcm"] <= stats["Bc"]
            and stats["Bim"] <= stats["Bi"] and stats["I1mr"] <= stats["Ir"]):
        raise ValueError("missing or inconsistent event counts")
    return stats


def simulate_one(binary, data, ref, profile):
    args = [binary, data, str(ref["frames"]), str(ref["events"]), "1", "0", "1"]
    with profile.with_suffix(".log").open("x") as log:
        output = subprocess.check_output(
            ["valgrind", *FLAGS, f"--callgrind-out-file={profile}", *args], stderr=log)
    row = json.loads(output)
    if any(row[k] != ref[k] for k in ("frames", "events", "bytes", "words")):
        raise ValueError(f"{binary.name} disagrees with {data.name} reference")
    if not (row["passes"] == 1 and len(row["calibration"]) == 1
            and row["calibration"][0][0] == 1 and row["warmups"] == [] and len(row["samples"]) == 1):
        raise ValueError("expected one untimed, one calibration and one measured pass")
    return parse_profile(profile.read_text())


def run(build, out, jobs):
    if not 1 <= jobs <= 32:
        raise ValueError("choose 1 to 32 concurrent workers")
    version = subprocess.check_output(["valgrind", "--version"], text=True).strip()
    inputs = build / "inputs"
    manifest = json.loads((inputs / "inputs.json").read_text())
    for case in {c for c, _ in WORK}:
        if sha(inputs / f"{case}.bin") != manifest[case]["sha256"]:
            raise ValueError(f"unexpected bytes for {case}")
    out.mkdir(parents=True, exist_ok=False)
    (out / "raw").mkdir()

    def collect(item):
        case, p, compiler, variant = item
        binary = build / "bin" / f"{compiler}-{p}-{variant}"
        digest = sha(binary)
        data = inputs / f"{case}.bin"
        ref = manifest[case][p]["reference"]
        profile = out / "raw" / f"{binary.name}-{case}.out"
        totals = simulate_one(binary, data, ref, profile)
        if sha(binary) != digest or sha(data) != manifest[case]["sha256"]:
            raise ValueError(f"binary or input drift during {profile.name}")
        print(f"Verified {profile.name}", flush=True)
        return dict(compiler=compiler, projection=p, variant=variant, case=case,
                    frames=ref["frames"], events=ref["events"], replays=3,
                    binary_sha256=digest, input_sha256=manifest[case]["sha256"],
                    profile=str(profile.relative_to(out)), profile_sha256=sha(profile),
                    totals=totals, per_frame={k: totals[k] / (3 * ref["frames"]) for k in METRICS})

    tasks = [(c, p, compiler, v) for c, p in WORK for compiler in COMPILERS for v in VARIANTS]
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        rows = list(pool.map(collect, tasks))
    result = dict(kind="Callgrind simulation", tool=version, flags=FLAGS, rows=rows,
                  scope="Three replay calls per process, including the first pass. "
                        "Per-frame values divide event totals by three times the input frame count. "
                        "Conditional and indirect predictions and cache misses come from simulated "
                        "models. No hardware counters or native timing measurements.")
    (out / "simulation.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=1)
    opts = parser.parse_args()
    run(opts.build.resolve(), opts.out.resolve(), opts.jobs)
