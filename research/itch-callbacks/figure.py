"""Plot paired Clang wall times from the verified callback trials."""
import argparse
from math import ceil, floor
from pathlib import Path
import sys

from compare import ALT, DENSE, s, verify

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from dashboard import BLUE, CARD, DIM, GOLD, GREEN, RULE, TEXT, Chart, compiler_labels

OUTPUT = HERE / "figures" / "callbacks.svg"
ROWS = (
    ("Varied arithmetic", "varied", DENSE),
    ("Activity table", "activity", DENSE),
    ("Uniform arithmetic", "matches", DENSE),
    ("December · 2.62%", "matches", s.PRIMARY[0]),
    ("August · 2.63%", "matches", s.PRIMARY[1]),
    ("Varied arithmetic", "varied", ALT),
    ("Activity table", "activity", ALT),
)
GROUPS = {0: "100%  ·  EXECUTION-HEAVY", 3: "SPARSE  ·  UNIFORM", 5: "100%  ·  TRADE-HEAVY"}
CONTROLS = (("replay", "Inline vs v1.1 Replay"), ("book", "Inline vs itch-book"))


def axis(values):
    # Common linear scale, with room on both sides of the tie.
    lo = floor(min(0.90, min(values)) * 20) / 20
    hi = ceil(max(1.10, max(values)) * 10) / 10
    step = next(t for t in (0.05, 0.10, 0.20, 0.25, 0.50, 1.0, 2.0) if t * 4.5 >= hi - lo)
    first = ceil((lo - 1) / step - 1e-9)
    last = floor((hi - 1) / step + 1e-9)
    return lo, hi, [1 + i * step for i in range(first, last + 1)]


def draw(plan, summary):
    cells = [summary["clang", obs, case]["inline"] for _, obs, case in ROWS]
    lo, hi, ticks = axis([v for cell in cells for control, _ in CONTROLS for v in cell[control]["ratios"]])
    compiler = compiler_labels(plan["build"]["tools"])["clang"]
    chart = Chart(1, 866, f"Callback sensitivity under {compiler}",
                  "Inline wall time per frame divided by each baseline. Lower is faster. Each comparison uses 24 paired runs.",
                  study="CALLBACKS", host=plan["sessions"][0]["machine"])
    ys = [315, 368, 421, 513, 566, 658, 711]
    chart.txt(44, 204, "MATCHES", 17, DIM, bold=True)
    chart.txt(44, 245, "Callback and selection", 20, TEXT, bold=True)
    for i, label in GROUPS.items():
        chart.line(44, ys[i]-56, 1276, ys[i]-56)
        chart.txt(44, ys[i]-29, label, 17, BLUE, bold=True)
    for y, row in zip(ys, ROWS, strict=True):
        chart.txt(44, y+7, row[0], 22, TEXT, bold=True)

    for j, (control, label) in enumerate(CONTROLS):
        left = 305 + j * 494
        median_x, wins_x = left+348, left+439

        def x(value):
            return left + 20 + 254 * (value - lo) / (hi - lo)

        chart.rect(left, 174, 477, 44, CARD, 8)
        chart.txt(left+147, 204, label, 22, TEXT, "middle", bold=True)
        chart.txt(median_x, 204, "Median", 18, DIM, "middle", bold=True)
        chart.txt(wins_x, 204, "Wins", 18, DIM, "middle", bold=True)
        chart.rect(x(0.95), 260, x(1.05)-x(0.95), 478, "#223952")
        for t in ticks:
            chart.txt(x(t), 246, f"{t:.2f}×", 17, TEXT if t == 1 else DIM, "middle", bold=t == 1)
            chart.line(x(t), 260, x(t), 738, DIM if t == 1 else RULE, 1.5 if t == 1 else 1)
        for y, cell in zip(ys, cells, strict=True):
            result = cell[control]
            ratio = result["median"]
            low, high = min(result["ratios"]), max(result["ratios"])
            color = GREEN if high <= 0.95 else GOLD if high > 1.05 else TEXT
            chart.line(x(low), y, x(high), y, color, 4)
            for end in (x(low), x(high)):
                chart.line(end, y-8, end, y+8, color, 3)
            chart.dot(x(ratio), y, color, 7)
            chart.txt(median_x, y, f"{ratio:.3f}×", 21, color, "middle", bold=True, mono=True)
            chart.txt(median_x, y+19, f"{low:.3f}–{high:.3f}", 15, DIM, "middle", mono=True)
            chart.txt(wins_x, y+7, f'{result["wins"]}/24', 19, TEXT, "middle", mono=True)

    chart.line(44, 749, 1276, 749)
    chart.line(48, 775, 88, 775, GREEN, 4)
    for end in (48, 88):
        chart.line(end, 767, end, 783, GREEN, 3)
    chart.dot(68, 775, GREEN, 7)
    chart.txt(103, 782, "Median and range of three sessions", 19, TEXT)
    chart.rect(454, 764, 36, 22, "#223952")
    chart.line(472, 764, 472, 786, DIM, 1.5)
    chart.txt(506, 782, "Within 5% of parity", 19, TEXT)
    chart.dot(725, 775, GREEN, 7)
    chart.txt(742, 782, "All sessions ≤ 0.95×", 19, GREEN, bold=True)
    chart.dot(999, 775, GOLD, 7)
    chart.txt(1016, 782, "Any session > 1.05×", 19, GOLD, bold=True)
    chart.foot("Synthetic ITCH replay on a shared VM. Wins count paired runs where Inline used less wall time. All trials retained.")
    return chart.finish()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    svg = draw(*verify()).encode()
    if args.write:
        OUTPUT.parent.mkdir(exist_ok=True)
        OUTPUT.write_bytes(svg)
    elif OUTPUT.read_bytes() != svg:
        raise ValueError("The published callback chart differs from the verified results")
    else:
        print("Verified the callback chart byte for byte.")
