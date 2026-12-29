"""Read benchmark ZIPs as data. Never import or execute files from a received archive."""
from collections import defaultdict
from copy import deepcopy
import json
import math
from pathlib import Path, PurePosixPath
import re
import stat
from statistics import median
from tempfile import TemporaryDirectory
import zipfile

import build as B
import study as S
import run
from codegen import COMPILER_PINS
from corpus import check
from preflight import digest

# Canonical JSON SHA-256s of the checked 2b69524 dispatch run and 2fa7621 peer inputs.
# Pin semantics, not wall times, CPU names or host-dependent executable bytes.
PINS = {
    "sources": "e78d09a51c462c69c057ee6fa7392bcea5f8b6b9fc1a0999788b9806195b8041",
    "headers": "92be09c1af07a73936415c1b41b9b2fee371cf42f0b3f9dc2f622303104a788c",
    "inputs": "1643244acd7494c00dfab85105ea1a2d47aa4ebb21324d5ec329861379e46c11",
}
CLANG_ORDER = "c3f6023f9df5d6c068f5a0589e128b6a4158a348f83e136df7ab5eed62e287b0"
PEER_CASES = "60e8e05f36bbe82bdbbeb25c487b7050dcfab71fcd5c28b70fa94ec4790216bd"
FORMAT = "FeedForge Apple dispatch 1"
LEGACY_ADAPTER = "dfbf7bd00de27b4ed26e58e727cf31c1a9b26627e3093cb970f0da6dc4737e02"


def fingerprint(value):
    return digest(json.dumps(value, sort_keys=True, separators=(",", ":")).encode())


def pin_inputs(build):
    for name, expected in PINS.items():
        check(fingerprint(build[name]) == expected, f"Reference mismatch for {name}")
    check(build["sources"] == B.sources(), "Run from the study checkout")


def clang_slots():
    # Randomize BOTH families before selecting Clang. Otherwise the seed gives a different order.
    slots = [slot for slot in S.schedule() if slot[0] == "clang"]
    check(fingerprint(slots) == CLANG_ORDER, "Clang schedule drift")
    return slots


def check_conformance(build):
    expected = json.loads((B.HERE / "baseline/conformance.json").read_bytes())
    check(build["conformance"] == expected, "Replay transcript differs from GCC and Clang")


def check_field_order(files, tool):
    info = json.loads(files["field-order/codegen.json"])
    ref = json.loads((B.STUDY / "evidence/codegen-linux.json").read_bytes())
    check(all(info[k] == ref[k] for k in ("flags", "sources", "input_sha256", "frames",
                                         "events", "checksum"))
          and all(info[k] == tool[k] for k in ("compiler", "target")), "Field-order plan drift")
    for case, expected in ref["results"].items():
        item = info["results"][case]
        check(item["header_sha256"] == expected["header_sha256"] and
              digest(files[f"field-order/{case}/observer.s"]) == item["asm_sha256"],
              "Field-order header or assembly drift")
    same = files["field-order/narrow/observer.s"] == files["field-order/wide/observer.s"]
    check(same is info["narrow_wide_assembly_identical"], "Inconsistent field-order result")


def check_build(build, families):
    pin_inputs(build)
    bins = build["binaries"]
    names = {f"{cc}-{p}-{v}" for cc in families for p in B.PROJECTIONS for v in B.LANES}
    check(set(build["checks"]) == names, "Unexpected set of validated binaries")
    for cc in families:
        for p in B.PROJECTIONS:
            oracle = dict(outcomes=digest(B.outcome_trace(p)), operator_new_calls=0,
                          traces={case: item[p]["trace_sha256"] for case, item in build["inputs"].items()
                                  if p in item})
            for lane in B.LANES:
                name = f"{cc}-{p}-{lane}"
                check(build["checks"][name] == oracle, f"Missing or incorrect checks for {name}")
                args = bins[name]["cmd"]
                flags = list(B.FLAGS)
                if lane == "nojt":
                    flags.append("-fno-jump-tables")
                if p == "matches":
                    flags.append("-DITCH_MATCHES")
                variant = "switch" if lane == "nojt" else lane
                expected = [*flags, "-DITCH_TIMED", "$ROOT/research/itch-comparison/escape.cpp",
                            "-I", f"$BUILD/headers/{variant}", "-I", "$ROOT/include",
                            "$ROOT/research/itch-comparison/feedforge.cpp", "-o", f"$BUILD/bin/{name}"]
                check(args[1:] == expected and re.fullmatch("[0-9a-f]{64}", bins[name]["sha256"]),
                      f"Unexpected build identity for {name}")


def reconstruct(plan, rows, slots):
    """Independent reduction for filtered schedules. Recheck every slot against the fixed observer."""
    check(plan["config"] == S.CONFIG and plan["seed"] == S.SEED and plan["scripts"] == S.scripts(),
          "Different harness, calibration or seed")
    series = defaultdict(lambda: defaultdict(list))
    flags = defaultdict(list)
    for slot, row in zip(slots, rows, strict=True):
        S.verify_row(plan, row, slot)
        cc, case, p, block, _, variant = slot
        key = f"{cc}/{p}/{case}"
        values = series[key][variant]
        check(block == len(values)+1, "Missing, duplicate or unordered pair")
        values.append(S.process_time(row, S.CONFIG, flags[key]))
    results = {}
    for key, lanes in sorted(series.items()):
        result = {}
        for variant in B.LANES:
            times = lanes[variant]
            check(len(times) == 10, "Incomplete comparison")
            middle = median(times)
            ratios = [t/base for t, base in zip(times, lanes["switch"], strict=True)]
            result[variant] = dict(ns_per_frame=middle,
                                   relative_mad=median(abs(t-middle) for t in times)/middle,
                                   paired_ratio=math.exp(median(map(math.log, ratios))),
                                   faster_pairs=sum(r < 1 for r in ratios), pairs=ratios)
        results[key] = dict(lanes=result, warnings=flags[key])
    return results


def check_summary(got, expected):
    """Only the derived exp(median(log(...))) ratio can vary by a few libm ulps."""
    got = deepcopy(got)
    check(got.keys() == expected.keys(), "Different workload keys")
    for key, ref in expected.items():
        for lane, values in ref["lanes"].items():
            observed = got[key]["lanes"][lane]
            ratio = values["paired_ratio"]
            check(math.isclose(observed["paired_ratio"], ratio, rel_tol=1e-14, abs_tol=0),
                  f"Different paired time in {key} {lane}")
            observed["paired_ratio"] = ratio
        check(got[key] == ref, f"Summary disagrees with raw observations for {key}")


def check_snapshots(records, slots):
    expected = [(case, p, block, "before" if pos == 1 else "after")
                for _, case, p, block, pos, _ in slots if pos in (1, 5)]
    for item, key in zip(records, expected, strict=True):
        check(tuple(item[k] for k in ("case", "projection", "block", "phase")) == key
              and item["session"] == 1 and item["utc"], "Missing or reordered power snapshot")


def checksums(files):
    return "".join(f"{digest(data)}  {name}\n" for name, data in files.items()).encode()


def write_zip(path, files):
    payload = {**files, "SHA256SUMS": checksums(files)}
    with zipfile.ZipFile(path, "x", compression=zipfile.ZIP_DEFLATED) as z:
        for name, data in payload.items():
            z.writestr(name, data)


def read_zip(path):
    # Bound memory, reject ambiguous member identities and never extract paths supplied by a ZIP.
    with zipfile.ZipFile(path) as z:
        entries = z.infolist()
        check(len(entries) <= 2048 and sum(f.file_size for f in entries) <= 128*1024**2,
              "Archive exceeds study size limit")
        names = set()
        data = {}
        for f in entries:
            name = f.filename
            member = PurePosixPath(name)
            check(not member.is_absolute() and ".." not in member.parts and "\\" not in name
                  and str(member) == name and name.casefold() not in names and name.isprintable()
                  and not f.is_dir() and not stat.S_ISLNK(f.external_attr >> 16), "Unsafe ZIP member")
            names.add(name.casefold())
            data[name] = z.read(f)
    check("SHA256SUMS" in data, "No evidence manifest")
    lines = data.pop("SHA256SUMS").decode().splitlines()
    check(sorted(lines) == sorted(checksums(data).decode().splitlines()), "Evidence manifest mismatch")
    return data


def jsonl(data):
    return map(json.loads, data.splitlines())


def check_peers(files, tool, revision):
    """Only known file names are written to a temporary directory for the original validator."""
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name in (*run.CONTENTS, "SHA256SUMS"):
            (root/name).write_bytes(files["peers/"+name])
        plan = json.loads(files["peers/plan.json"])
        check((plan["mode"], plan["suite"], plan["projection"]) == ("pilot", "matrix", "both"),
              "Incomplete peer experiment")
        check(fingerprint(plan["build"]["cases"]) == PEER_CASES, "Peer reference mismatch")
        check(plan["revision"] == revision and all(plan["build"][k] == tool[k]
              for k in ("compiler", "target")) and all(plan["host"][k] == tool["host"][k]
              for k in ("system", "machine", "chip", "os", "sdk")),
              "Peer checkout, compiler or host differs from dispatch")
        run.validate(root)


def verify_archive(path, *, require_peers=False):
    files = read_zip(path)
    apple = "dispatch/plan.json" in files
    folder = "dispatch/" if apple else "native/"
    check(apple != ("native/plan.json" in files), "Expected exactly one dispatch experiment")
    core = {name: files[folder+name] for name in S.FILES}
    check(files[folder+"SHA256SUMS"] == checksums(core), "Dispatch checksums differ")
    plan = json.loads(core["plan.json"])
    build = plan["build"]
    check_build(build, ("clang",) if apple else B.COMPILERS)
    slots = clang_slots() if apple else list(S.schedule())
    result = reconstruct(plan, jsonl(core["raw.jsonl"]), slots)
    check_summary(json.loads(core["summary.json"]), result)
    if not apple:
        check(not require_peers and plan["host"]["system"] == "Linux"
              and plan["host"]["machine"] == "x86_64", "Expected Linux x86-64 dispatch pilot")
        return "linux", result
    tool = build["toolchain"]
    host = tool["host"]
    check(host["system"] == "Darwin" and host["machine"] == "arm64" and host.get("translated") != "1"
          and "M5" in (host.get("chip") or "") and re.fullmatch(r"[a-f0-9]{40}", plan["revision"])
          and "Apple clang" in tool["compiler"] and tool["target"].startswith(("arm64", "aarch64"))
          and build["toml"] == COMPILER_PINS and plan["schedule_sha256"] == CLANG_ORDER,
          "Expected native AppleClang and the pinned schedule")
    check_snapshots(jsonl(files["dispatch/environment.jsonl"]), slots)
    if plan.get("format") == FORMAT:
        check(plan["collector"] == B.sha(B.HERE/"apple.py"), "Collector source mismatch")
        check_conformance(build)
        if any(name.startswith("field-order/") for name in files):
            check_field_order(files, tool)
        check(set(build["mach_o"]) == set(build["checks"]), "Incomplete Mach-O evidence")
        for name, item in build["mach_o"].items():
            reports = {f"{name}.{tool_name}.txt" for tool_name in ("lipo", "otool", "size", "nm")}
            check(item["sha256"] == build["binaries"][name]["sha256"] and item["arch"] == "arm64"
                  and set(item["reports"]) == reports and item["format"] == "mach-o-arm64"
                  and re.fullmatch(r"[0-9a-f]{64}", item["text_sha256"])
                  and 0 < item["text_bytes"] < item["file_bytes"]
                  and files[f"assembly/{name}.lipo.txt"].strip() == b"arm64",
                  f"Static report identity mismatch for {name}")
            for file, expected in item["reports"].items():
                check(digest(files["assembly/"+file]) == expected, "Static report drift")
    else:
        # The original standalone prompt embedded its own adapter. Treat it only as bytes.
        check(plan["revision"] == "6fa6cdc8ab9b75be755586ffce4faba226d97456"
              and digest(files["m5.py"]) == plan["adapter"] == LEGACY_ADAPTER,
              "Unknown standalone adapter")
    if require_peers or any(name.startswith("peers/") for name in files):
        check_peers(files, tool, plan["revision"])
    return "apple", result
