"""Shared SVG primitives and self-contained HTML for the ITCH reports."""
from html import escape
import json
from math import log
from pathlib import Path
import re

NAVY = "#0c192a"
CARD = "#112338"
RULE = "#30435a"
TEXT = "#f4f7fc"
DIM = "#b1c2d8"
GREEN = "#66ecd0"
BLUE = "#92b7ff"
GOLD = "#ffbe7b"
GREY = "#adbbd0"
W = 1320


def compiler_labels(tools, order=None):
    names = {}
    for cc in (tools if order is None else order):
        versions = re.findall(r"\b(\d+\.\d+)(?:\.\d+)?\b", tools[cc]["version"])
        names[cc] = ("Clang" if cc == "clang" else "GCC") + (" " + versions[-1] if versions else "")
    return names


def render_html(directory, data, **fragments):
    """Inline styles, figures and JSON so a downloaded report works offline."""
    page = (directory / "view.html.in").read_text(encoding="utf-8")
    if "@@style@@" in page:
        css = Path(__file__).with_suffix(".css").read_text(encoding="utf-8")
        page = page.replace("@@style@@", css.rstrip("\n"))
    for name, body in fragments.items():
        page = page.replace(f"@@{name}@@", body)
    # A literal '<' in an assembly dump or other data could terminate the script.
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    if "@@data@@" not in page or "@@" in page.replace("@@data@@", ""):
        raise ValueError(f"Unexpanded placeholder in {directory}/view.html.in")
    return page.replace("@@data@@", payload)


def replay_shade(v):
    f = min(abs(log(v))/.45, 1)**.7
    dest = (5, 108, 96) if v < 1 else (134, 69, 42)
    return "#" + "".join(f"{round(x+(y-x)*f):02x}" for x, y in zip((30, 50, 72), dest))


class Chart:
    def __init__(self, num, h, title, desc, *, study=None, host=None):
        self.name = "panel" + str(num)
        self.height = h
        self.items = [f'<svg xmlns="http://www.w3.org/2000/svg" role="img" width="{W}" height="{h}" '
                      f'viewBox="0 0 {W} {h}" aria-labelledby="{self.name}-t {self.name}-d">',
                      f'<title id="{self.name}-t">{escape(title)}</title>',
                      f'<desc id="{self.name}-d">{escape(desc)}</desc>']
        self.rect(0, 0, W, h, NAVY, 22)
        tag = f"EXPERIMENT   0{num}" if num else "THREE  COLLECTIONS"
        if study:
            tag = f"{study}   /   0{num}"
        platform = "LINUX   /   x86-64   /   KVM"
        if host is not None:
            platform = "LINUX   /   x86-64" + ("   /   VM" if host["hypervisor"] else "")
        self.txt(44, 48, f"FEEDFORGE    /    ITCH  5.0      +      {tag}", 18, GREEN, bold=True)
        self.txt(W-44, 48, platform, 17, DIM, "end", mono=True)
        self.txt(42, 106, title, 42, bold=True)
        self.txt(44, 149, desc, 22, DIM)

    def txt(self, x, y, text, size=19, color=TEXT, align="start", *, bold=False, mono=False):
        font = "DejaVu Sans Mono,monospace" if mono else "Liberation Sans,Arial,sans-serif"
        self.items.append(f'<text x="{x:.2f}" y="{y:.2f}" fill="{color}" text-anchor="{align}" '
                          f'font-family="{font}" font-size="{size}" font-weight="{700 if bold else 400}">'
                          f'{escape(str(text))}</text>')

    def rect(self, x, y, w, h, color, r=0):
        self.items.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" '
                          f'rx="{r}" fill="{color}"/>')

    def line(self, x, y, u, v, color=RULE, width=1, dash=""):
        self.path([(x, y), (u, v)], color, width, dash)

    def path(self, points, color, width=3.6, dash=""):
        coords = " ".join(f"{x:.2f},{y:.2f}" for x, y in points)
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.items.append(f'<polyline points="{coords}" stroke="{color}" stroke-width="{width}" '
                          f'fill="none" stroke-linejoin="round" stroke-linecap="round"{d}/>')

    def dot(self, x, y, color, r=5):
        self.items.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}" fill="{color}" '
                          f'stroke="{CARD}" stroke-width="1.5"/>')

    def key(self, x, y, label, color, dash=""):
        self.line(x, y-6, x+36, y-6, color, 3.6, dash)
        if not dash:
            self.dot(x+18, y-6, color)
        self.txt(x+48, y, label, 19, TEXT, bold=True)

    def foot(self, note):
        self.line(44, self.height-68, W-44, self.height-68)
        self.txt(44, self.height-28, note, 18, DIM)

    def finish(self):
        return "\n".join(self.items + ["</svg>\n"])
