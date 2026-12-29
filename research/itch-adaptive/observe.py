"""Count decisions in separate untimed, instrumented replays. Inspect timed symbols separately."""
from itertools import product
import re
import subprocess as sp
from tempfile import TemporaryDirectory
from pathlib import Path

from compilers import a, LANES, REFS, ADAPTIVE, check, regimes
import behavior


def inject(text, lane):
    def replace(key, value):
        nonlocal text
        check(text.count(key) == 1, "Instrumentation anchor changed")
        text = text.replace(key, value)
    replace("  decoder message_decoder{};", """  decoder message_decoder{};
  std::size_t observed_probes{}, observed_skips{};""")
    replace("summary.frames_seen += skipped;", """summary.frames_seen += skipped;
          ++observed_probes;
          observed_skips += skipped;""")
    if lane == "window":
        replace("sparse = summary.events_emitted", """std::fprintf(stderr, "%zu %zu %d\\n", first,
                 summary.frames_seen - first, int(sparse));
    sparse = summary.events_emitted""")
    replace("if (available == 0U) {", """if (available == 0U) {
        std::fprintf(stderr, "%zu %zu\\n", observed_probes, observed_skips);""")
    return "#include <cstdio>\n" + text


def counters(raw, case, n, window):
    lines = [list(map(int, line.split())) for line in raw.splitlines()]
    probes, skipped = lines.pop()
    mode = start = changes = frames = wrong = blocks = 0
    for first, size, sparse in lines:
        check(first == start and size > 0 and sparse in (0, 1), "Broken block trace")
        changes += sparse != mode
        mode = sparse
        frames += size * sparse
        blocks += sparse
        if case in regimes.PHASE:
            width = regimes.PHASE[case]
            wrong += sum(int((i // width) % 2 == (case == "fall")) != mode
                         for i in range(start, start + size))
        start += size
    check(start == (n if window else 0), "Incomplete block trace")
    return dict(probes=probes, skipped=skipped, windows=len(lines), sparse_windows=blocks,
                changes=changes, sparse_frames=frames, wrong_phase_frames=wrong)


def instrument(work, gcc):
    report = {}
    with TemporaryDirectory() as d:
        root = Path(d)
        exe = root / "trace"
        for proj, lane in product(a.PROJ, ADAPTIVE):
            origin = work / "headers" / lane
            rel = a.HEADERS[proj]
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(inject((origin / rel).read_text(), lane))
            args = a.command(work, proj, lane, "trace")
            args[args.index(origin)] = root
            sp.run([gcc, *args, "-o", exe], check=True)
            for projection, case in behavior.cases():
                if projection != proj:
                    continue
                ref = REFS[case][proj]
                n = ref["reference"]["frames"]
                with a.input_file(work, case).open("rb") as src:
                    row = sp.run([exe, str(n), str(ref["reference"]["events"])],
                                 stdin=src, capture_output=True, check=True)
                check(a.digest(row.stdout) == ref["trace_sha256"], "Instrumented trace mismatch")
                report.setdefault(proj+"/"+case, {})[lane] = counters(
                    row.stderr, case, n, lane == "window")
    return report


def validate(report):
    check(set(report) == {p+"/"+c for p, c in behavior.cases()}, "Incomplete counter inputs")
    for key, observed in report.items():
        expected = behavior.model(*key.split("/"))
        check(observed == dict(**expected, run_simd=expected["run"]),
              f"Policy counters disagree for {key}: {observed} vs {expected}")


def symbols(work):
    # Restrict the comparison to identifiable replay bodies and block specializations.
    rows = {}
    for cc, proj, lane in product(a.CC, a.PROJ, LANES):
        name = f"{cc}-{proj}-{lane}-timed"
        pattern = "itch::parse<" if lane == "book" else "replay_binary_file<"
        listing = sp.check_output(["nm", "-S", "-C", "--defined-only", work / "bin" / name], text=True)
        rows[name] = [line for line in listing.splitlines()
                      if pattern in line and re.fullmatch(r"[0-9a-f]+ [0-9a-f]+ [TtWw] .+", line)]
    return rows


def code_bytes(symbols):
    # GCC can emit two demangled names at the same address for a generic lambda.
    ranges = {(int(line.split()[0], 16), int(line.split()[1], 16)) for line in symbols}
    return sum(size for address, size in ranges)
