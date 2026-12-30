"""Show the build-time choices and paired wall times for every visitor trial."""
from pathlib import Path
import sys

from build_visitor import c, s

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dashboard import BLUE, CARD, DIM, GOLD, GREEN, TEXT, Chart, compiler_labels, replay_shade

COMPILERS = (("clang", 414), ("gcc", 854))
BASELINES = (("replay", "vs v1.1"), ("book", "vs itch-book"))
COMMON = (("Execution-heavy", "100%", c.DENSE),
          ("December shuffle", "2.62%", s.PRIMARY[0]),
          ("August shuffle", "2.63%", s.PRIMARY[1]))
TRADE = ("Trade-heavy", "100%", c.ALT)
GROUPS = (
    ("Uniform arithmetic", "matches", (*COMMON, ("No matches", "0%", "rate-0"))),
    ("Varied arithmetic", "varied", (*COMMON, TRADE)),
    ("Activity table", "activity", (*COMMON, TRADE,
                                    ("Hot keys · 7 bits", "100%", c.HOT),
                                    ("Wide keys · 16 bits", "100%", c.WIDE))),
)


def render(plan, summary):
    build = plan["build"]
    names = compiler_labels(build["tools"])
    chart = Chart(1, 1060, "Where does adaptive visitor inlining pay off?",
                  "Adaptive wall time per input frame divided by each baseline. Median of three session ratios. Lower is faster.",
                  study="VISITOR 1.2", host=plan["sessions"][0]["machine"])
    chart.txt(44, 209, "Callback and input", 23, bold=True)
    chart.txt(385, 209, "Selected", 19, DIM, "end", bold=True)
    for cc, x in COMPILERS:
        chart.rect(x, 172, 422, 67, CARD, 10)
        chart.txt(x+211, 200, names[cc], 23, TEXT, "middle", bold=True)
        for i, (_, label) in enumerate(BASELINES):
            chart.txt(x+104+i*214, 226, label, 18, DIM, "middle", bold=True)

    y = 245
    for title, obs, inputs in GROUPS:
        chart.txt(44, y+35, title, 23, bold=True)
        for cc, x in COMPILERS:
            forced = build["choices"][f"{cc}-{obs}"]["selected"] == "inline"
            chart.line(x+4, y+28, x+418, y+28)
            chart.rect(x+130, y+11, 162, 34, "#243f64" if forced else CARD, 17)
            chart.txt(x+211, y+35, "Force inline" if forced else "Replay", 20,
                      BLUE if forced else DIM, "middle", bold=True)
        y += 52
        for label, rate, case in inputs:
            chart.txt(54, y+24, label, 20)
            chart.txt(385, y+24, rate, 19, DIM, "end", mono=True)
            for cc, x in COMPILERS:
                if cc == "gcc" and case in (c.HOT, c.WIDE):
                    if case == c.HOT:
                        chart.txt(x+211, y+42, "Key-width tests on Clang only", 18, DIM, "middle")
                    continue
                cell = summary[cc, obs, case]
                for i, (baseline, _) in enumerate(BASELINES):
                    result = cell[baseline]
                    ratio = result["median"]
                    left = x + i*214
                    chart.rect(left, y, 208, 34, replay_shade(ratio), 6)
                    chart.txt(left+104, y+24, f"{ratio:.3f}×", 21, TEXT, "middle", bold=True, mono=True)
                    if result["lead"]:
                        chart.dot(left+29, y+17, GREEN, 7)
                    elif not result["preserved"]:
                        chart.rect(left+23, y+11, 12, 12, GOLD, 1)
            y += 38

    chart.line(44, 947, 1276, 947)
    chart.dot(54, 971, GREEN, 7)
    chart.txt(72, 978, "All sessions ≤ 0.95× and ≥ 18 of 24 pairs faster", 19, GREEN, bold=True)
    chart.rect(536, 965, 12, 12, GOLD, 1)
    chart.txt(560, 978, "Any session > 1.05×", 19, GOLD, bold=True)
    chart.txt(1276, 978, "1.000× = equal time", 19, DIM, "end", bold=True)
    chart.foot("Synthetic ITCH on one host. Replay builds match v1.1 byte for byte, so any difference between those times reflects run variability.")
    return chart.finish()
