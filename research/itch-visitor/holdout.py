"""Probe four unseen translation units per compiler. Print Markdown, never run consumer code."""
import argparse
from pathlib import Path
import subprocess as sp

from build_visitor import TOOLS, a, check, header, s, v


COUNT = """
struct Count {
  std::uint64_t events[256]{};
  template<class Event> feedforge::flow operator()(const Event&) noexcept {
    ++events[static_cast<unsigned char>(Event::source_discriminator)];
    return feedforge::flow::continue_;
  }
};
auto count_entry = &ff::replay_binary_file<Count>;
"""

TICKER = """
struct Stats {
  std::uint64_t count{}, shares{}, last_ns{}, longest_gap{}, largest{}, largest_id{};
};
struct Row { Stats execution, priced, trade; };
struct Ticker {
  std::span<Row, 65536> rows;
  template<class Event> feedforge::flow operator()(const Event& e) noexcept {
    constexpr auto tag = static_cast<char>(Event::source_discriminator);
    auto& row = rows[e.stock_locate.value];
    auto& x = tag == 'E' ? row.execution : tag == 'C' ? row.priced : row.trade;
    std::uint64_t shares;
    if constexpr (tag == 'P') shares = e.shares.value;
    else shares = e.executed_shares.value;
    const auto ns = e.timestamp.value;
    if (x.count && ns >= x.last_ns && ns - x.last_ns > x.longest_gap)
      x.longest_gap = ns - x.last_ns;
    x.last_ns = ns;
    ++x.count;
    x.shares += shares;
    if (shares > x.largest) {
      x.largest = shares;
      x.largest_id = e.match_number.value;
    }
    return feedforge::flow::continue_;
  }
};
auto ticker_entry = &ff::replay_binary_file<Ticker>;
"""

CASES = {
    "count": COUNT,
    "noinline count": COUNT.replace("template<class Event>", "template<class Event> [[gnu::noinline]]"),
    "ticker": TICKER,
    "both": COUNT + TICKER,
}


def text_bytes(obj):
    sections = sp.check_output(["size", "-A", obj], text=True).splitlines()
    total = sum(int(row[1]) for line in sections if (row := line.split()) and
                (row[0] == ".text" or row[0].startswith(".text.")))
    check(total > 0, f"Missing text sections: {obj}")
    return total


def probe(work, compiler, cc, case):
    dest = work / cc / case.replace(" ", "-")
    dest.mkdir(parents=True)
    source = dest / "feedforge.cpp"
    source.write_text('#include <cstdint>\n#include <span>\n#include "itch50_matches.hpp"\n'
                      'namespace ff = study::itch50_matches;\n' + CASES[case])
    report = dest / "replay.nm"

    def build(lane, *options):
        out = header(dest, lane)
        out.parent.mkdir(parents=True)
        sp.run([compiler, "compile", "--schema", s.ROOT / "schemas/nasdaq/totalview_itch_5_0.toml",
                "--pipeline", work / "matches.toml", "--output", out, *options], check=True)
        flags = a.command(dest, "matches", lane, "timed")
        flags.remove(v.STUDY / "escape.cpp")
        flags.remove(v.STUDY / "feedforge.cpp")
        obj = dest / f"{lane}.o"
        sp.run([TOOLS[cc], *flags, "-c", source, "-o", obj], check=True)
        return obj

    def symbols(obj):
        return sp.check_output(["nm", "-S", "-C", "--defined-only", obj])

    ordinary = build("replay")
    report.write_bytes(symbols(ordinary))
    adaptive = build("auto", "--visitor-symbols", report)
    forced = build("inline", "--inline-visitor")
    selected, = [lane for lane in ("replay", "inline")
                 if header(dest, "auto").read_bytes() == header(dest, lane).read_bytes()]
    check(adaptive.read_bytes() == (dest / f"{selected}.o").read_bytes(), f"Object drift: {dest}")
    lines = report.read_text().splitlines()
    outer = sum("feedforge::replay_summary study::itch50_matches::replay_binary_file<" in x
                for x in lines)
    visitors = sum("::replay_binary_file<" in x and "::{lambda(" in x and "::operator()(" in x
                   for x in lines)
    callbacks = [data.count(b"::operator()<study::itch50_matches::")
                 for data in (report.read_bytes(), symbols(adaptive), symbols(forced))]
    if case == "both":
        check(outer == 2 and selected == "replay", "Expected two replay symbols and fallback")
    sizes = [text_bytes(obj) for obj in (ordinary, adaptive, forced)]
    return (f"| {cc} | {case} | {outer} | {visitors} | {' / '.join(map(str, callbacks))} | "
            f"{selected} | yes | {' / '.join(map(str, sizes))} |")


def study(work, compiler):
    work.mkdir(parents=True)
    (work / "matches.toml").write_text((v.STUDY / "narrow.toml").read_text().replace(
        '"portable_checked"', '"replay_checked"'))
    rows = [probe(work, compiler, cc, case) for cc in TOOLS for case in CASES]
    print("# Unseen consumers\n")
    print("Each consumer takes the address of replay to retain its definition. Count tracks "
          "events by type. Its second variant marks the sink operator `noinline`. Ticker tracks "
          "shares, gaps and largest matches per stock locate and type. The final case puts count "
          "and ticker in one translation unit.\n")
    for tool in (compiler, *TOOLS.values(), "nm", "size"):
        print("-", sp.check_output([tool, "--version"], text=True).splitlines()[0])
    print("\nCompiled with `" + " ".join(a.FAST) + " -DITCH_MATCHES -DITCH_TIMED`.\n")
    print("| Tool | Consumer | Replay symbols | Visitor symbols | Sink symbols | Choice | Exact object | Text bytes |")
    print("|---|---|---:|---:|---:|---|---|---:|")
    print(*rows, sep="\n")
    print("\nReplay and visitor counts come from the ordinary object. Triples are ordinary / "
          "adaptive / forced. Exact means byte equality with the selected control, including "
          "non-code sections. Text sums `.text` and `.text.*` before linking.\n")
    print("Multiple replay definitions force fallback. The selector looks for a generated "
          "visitor symbol. A user callback can remain out of line even with a forced visitor. "
          "Symbol counts do not measure call frequency or speed.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--work", type=Path, required=True, help="New directory for probes and nm reports")
    cli.add_argument("--compiler", type=Path, required=True, help="Path to feedforgec")
    args = cli.parse_args()
    study(args.work.resolve(), args.compiler.resolve())
