#!/usr/bin/env python3
"""Check the dispatch experiment, run a native M5 pilot or review the evidence offline."""
import argparse
import json
from pathlib import Path
import platform
import subprocess as sp
import sys
from tempfile import TemporaryDirectory
import time
from zipfile import BadZipFile

import apple
import build as B
import compare
import evidence as E
import report as figures
import study as S
import run
from corpus import check

BASELINE = B.HERE / "baseline/linux-x86_64.zip"
ZIP_NAME = "FeedForge-M5-evidence.zip"


def verify_charts(result):
    with TemporaryDirectory() as tmp:
        for render, published in [(figures.sweep, B.FF / "assets/selectivity.svg"),
                                  (figures.grid, B.HERE / "strategies.svg")]:
            output = Path(tmp) / published.name
            render(result, output, ["GCC 14.2", "Clang 19.1"])
            check(output.read_bytes() == published.read_bytes(),
                  f"{published.name} differs from reconstructed figure")
    print("Both published SVGs match the raw observations byte for byte")


def revision():
    git = ["git", "-C", B.FF]
    check(not apple.cmd(*git, "status", "--porcelain"), "Use a clean checkout")
    return apple.cmd(*git, "rev-parse", "HEAD")


def private_paths(files):
    roots = ("/Users/", "/home/", "/var/folders/", str(Path.home()) + "/")
    return [name for name, data in files.items() if any(root.encode() in data for root in roots)]


def overview(files, key):
    rows = list(E.jsonl(files[key + "/environment.jsonl"]))
    ac = sum("AC Power" in (r.get("batt") or "") for r in rows)
    thermal = sum(bool(r.get("therm")) for r in rows)
    summary = json.loads(files[key + "/summary.json"])
    warnings = sum(len(group["warnings"]) for group in summary.values())
    count = len(files[key + "/raw.jsonl"].splitlines())
    return (f"- {key.capitalize()} recorded {count:,} processes across {len(summary)} workloads "
            f"with {warnings} quality warnings. {ac}/{len(rows)} snapshots confirmed AC power "
            f"and {thermal}/{len(rows)} contained thermal or performance information.")


def peer_payload(work, tool, rev):
    root = work / "peers"
    run.validate(root)
    files = {name: (root / name).read_bytes() for name in run.CONTENTS}
    # Redact only the export. Keep the original local run and verify both copies.
    env = (json.dumps(apple.clean_snapshot(r), separators=(",", ":")) + "\n"
           for r in E.jsonl(files["environment.jsonl"]))
    files["environment.jsonl"] = "".join(env).encode()
    files["SHA256SUMS"] = E.checksums(files)
    payload = {"peers/"+k: v for k, v in files.items()}
    E.check_peers(payload, tool, rev)
    return payload


def export(work, peers, field_order, notes):
    root = work / "dispatch"
    plan = json.loads((root / "plan.json").read_bytes())
    build = plan["build"]
    tool = build["toolchain"]
    files = {"dispatch/"+n: (root / n).read_bytes()
             for n in (*S.FILES, "SHA256SUMS", "environment.jsonl")}
    for item in build["mach_o"].values():
        for name in item["reports"]:
            files["assembly/"+name] = (work / "build/assembly" / name).read_bytes()
    if peers:
        try:
            extra = peer_payload(work, tool, plan["revision"])
            check(not private_paths(extra), "Local paths in peer output")
            files.update(extra)
        except (ValueError, KeyError, OSError) as exc:
            print(f"Peer export failed. {exc}", file=sys.stderr)
            notes.append("Peer export failed validation. See local log.")
            peers = False
    if field_order:
        try:
            paths = ("codegen.json", "narrow/observer.s", "wide/observer.s", "reordered/observer.s")
            extra = {"field-order/"+name: (work / "field-order" / name).read_bytes() for name in paths}
            check(not private_paths(extra), "Local paths in field-order assembly")
            E.check_field_order(extra, tool)
            files.update(extra)
        except (ValueError, KeyError, OSError) as exc:
            print(f"Field-order export failed. {exc}", file=sys.stderr)
            notes.append("Field-order output omitted after validation. See local log.")
    details = ["# FeedForge M5 pilot", "", f"Collected from {plan['revision']} starting {plan['start']}.",
               f"{tool['host']['chip']} · {tool['compiler']} · {tool['target']}", "",
               "All dispatch builds passed conformance, trace, allocation and observer checks.",
               "Each timed suite followed a five-minute idle period. macOS scheduled the cores.",
               "Power records omit device identifiers and unrelated settings.",
               "Missing readings are unknown. Check all warnings and snapshots before interpretation.",
               "", overview(files, "dispatch")]
    if peers:
        details.append(overview(files, "peers"))
    details += ["", *notes, ""]
    files["NOTES.md"] = "\n".join(details).encode()
    check(not private_paths(files), f"Local paths found in {private_paths(files)}")
    archive = work / ZIP_NAME
    E.write_zip(archive, files)
    E.verify_archive(archive, require_peers=peers)
    print("\n".join(details))
    print(f"Verified {archive} ({archive.stat().st_size:,} bytes)\nSHA-256 {B.sha(archive)}")
    return peers


def cool():
    print(run.utc(), "Cooling for 300 seconds", flush=True)
    time.sleep(300)
    apple.require_ac()


def measure(work, jobs, dispatch_only):
    apple.configure()
    check("M5" in (run.host_info().get("chip") or ""), "This pilot targets Apple M5")
    apple.require_ac()
    rev = revision()
    check(not work.is_relative_to(B.FF) or work.is_relative_to(B.STUDY / "results"),
          "Choose a fresh path outside the repo or under research/itch-comparison/results/")
    work.mkdir(parents=True)
    notes = []

    def stage(name, script, *args):
        print(run.utc(), name, flush=True)
        result = sp.run([sys.executable, B.STUDY / script, *args])
        if result.returncode:
            notes.append(f"{name} failed with exit code {result.returncode}. See local log.")
        return result.returncode == 0

    build = apple.prepare(work / "build", jobs)
    peers = field_order = False
    if dispatch_only:
        notes.append("Dispatch-only collection requested. Peer and field-order checks omitted.")
    else:
        peers = stage("Peer build", "prepare.py", "--out", work / "peer-build", "--jobs", str(jobs))
        field_order = stage("Field order", "codegen.py", "--out", work / "field-order")
    check(rev == revision(), "Checkout changed during preparation")
    cool()
    apple.collect(work / "build", work / "dispatch", build, rev)
    if peers:
        try:
            cool()
            peers = stage("Peer pilot", "run.py", "collect", "--build", work / "peer-build",
                          "--out", work / "peers", "--mode", "pilot", "--suite", "matrix",
                          "--projection", "both")
        except ValueError as exc:
            notes.append(f"Peer pilot blocked. {exc}")
            peers = False
    check(rev == revision(), "Checkout changed during collection")
    peers = export(work, peers, field_order, notes)
    return 0 if peers or dispatch_only else 2


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    for name, description in [("check", "build and validate one toolchain without a pilot"),
                              ("m5", "collect the native Apple M5 pilot")]:
        parser = sub.add_parser(name, help=description)
        parser.add_argument("--work", type=Path, required=True, help="new work directory")
        parser.add_argument("--jobs", type=int, choices=range(1, 9), default=2)
        if name == "m5":
            parser.add_argument("--dispatch-only", action="store_true")
    verify = sub.add_parser("verify", help="rebuild estimates from a ZIP, defaulting to the Linux pilot")
    verify.add_argument("archive", nargs="?", default=BASELINE, type=Path)
    verify.add_argument("--require-peers", action="store_true")
    report = sub.add_parser("compare", help="compare verified within-host effects")
    report.add_argument("--linux", type=Path, default=BASELINE)
    report.add_argument("--apple", required=True, type=Path)
    report.add_argument("--out", required=True, type=Path)
    args = cli.parse_args()
    if args.command == "check":
        if platform.system() == "Darwin":
            apple.configure()
        else:
            check(platform.system() == "Linux", "Use Linux or native Apple silicon")
        apple.prepare(args.work.resolve(), args.jobs)
    elif args.command == "m5":
        return measure(args.work.resolve(), args.jobs, args.dispatch_only)
    elif args.command == "verify":
        host, result = E.verify_archive(args.archive, require_peers=args.require_peers)
        if args.archive.resolve() == BASELINE.resolve():
            verify_charts(result)
        print(f"Verified {host} dispatch pilot with {len(result)} workloads, "
              f"{len(result)*50:,} processes and {len(result)*5} estimates")
        print("Workload                                  Switch ns/frame   Table/switch    Lower pairs")
        for case, group in sorted(result.items()):
            if "/sweep-" in case:
                continue
            lanes = group["lanes"]
            print(f"{case:42} {lanes['switch']['ns_per_frame']:>13.3f} "
                  f"{lanes['table']['paired_ratio']:>14.3f} {lanes['table']['faster_pairs']:>11}/10")
    else:
        first, linux = E.verify_archive(args.linux)
        second, mac = E.verify_archive(args.apple)
        check((first, second) == ("linux", "apple"), "Expected Linux and M5 evidence in that order")
        compare.write_report(linux, mac, args.out)
        print(f"Wrote {args.out / 'report.md'} and {args.out / 'comparison.csv'}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError, BadZipFile, sp.CalledProcessError) as exc:
        sys.exit(f"Study stopped. {exc}")
