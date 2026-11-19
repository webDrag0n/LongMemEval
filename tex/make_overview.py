#!/usr/bin/env python3
"""Build Figure 1 from the archived run logs. Requires ReportLab and Arial.

The SVG keeps named groups and editable text. SVG and PDF use the same point
coordinates. Set ARIAL_FONT_DIR to a folder with the four Arial faces if needed.
"""

from __future__ import annotations

import json
import math
import os
import sys
from contextlib import contextmanager
from pathlib import Path
from xml.etree import ElementTree as ET

from reportlab.lib.colors import HexColor
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import palette as pal  # noqa: E402  (single source of figure colors, see PALETTE.md)
sys.path.insert(0, str(HERE / "bench"))
import score as bench_score  # noqa: E402

DATA = next(p for p in (HERE / "data", HERE.parent / "data") if (p / "model_experiments").is_dir())
RUNS = DATA / "model_experiments"
OUTPUT = HERE / "paper" / "figs" / "fig1_system_overview"
W, H = 178 * mm, 92 * mm
INK, MID = pal.INK, pal.MID
GRAY = pal.ARROW          # outlines and neutral lines
GRID = pal.RULE
PALE = pal.FAINT
WHITE = "#FFFFFF"
TEAL, TEAL_BG = pal.ROLE["user"], pal.ROLE_BG["user"]            # simulated user, persistent world
BLUE, BLUE_BG = pal.ROLE["assistant"], pal.ROLE_BG["assistant"]
AMBER, AMBER_BG = pal.ROLE["execution"], pal.ROLE_BG["execution"]
LOG = pal.ARROW
NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", NS)


def element(tag, parent=None, **attrs):
    values = {key.replace("_", "-"): str(value) for key, value in attrs.items()}
    if parent is None:
        return ET.Element(f"{{{NS}}}{tag}", values)
    return ET.SubElement(parent, f"{{{NS}}}{tag}", values)


def register_fonts():
    root = Path(os.environ.get("ARIAL_FONT_DIR", "/System/Library/Fonts/Supplemental"))
    faces = {"Narrow": "Times New Roman", "NarrowBold": "Times New Roman Bold",
             "Arial": "Times New Roman", "ArialBold": "Times New Roman Bold"}
    for key, name in faces.items():
        pdfmetrics.registerFont(TTFont(key, str(root / f"{name}.ttf")))


class Artwork:
    """A small set of shared SVG/PDF drawing primitives in top-down print points."""

    def __init__(self):
        self.svg = element("svg", width="178mm", height="92mm",
                           viewBox=f"0 0 {W:.6f} {H:.6f}", role="img",
                           aria_labelledby="title description")
        element("title", self.svg, id="title").text = "LongAgentEval overview"
        element("desc", self.svg, id="description").text = (
            "Two evaluation protocols, a conditional cross-session action loop, "
            "and the WMR of one assistant under three personas.")
        self.parent = self.svg
        self.pdf = Canvas(str(OUTPUT.with_suffix(".pdf")), pagesize=(W, H),
                          initialFontName="Narrow", invariant=True, pageCompression=1)
        self.pdf.setTitle("LongAgentEval overview")
        self.pdf.setAuthor("LongAgentEval")
        self.dx = 0

    @contextmanager
    def group(self, name, offset=0, **attributes):
        previous = self.parent
        self.parent = element("g", previous, id=name, **attributes)
        self.dx += offset
        try:
            yield
        finally:
            self.dx -= offset
            self.parent = previous

    def text(self, x, baseline, value, size=8.3, face="Narrow", color=INK, align="start"):
        x += self.dx
        family = "'Times New Roman', Times, serif"
        element("text", self.parent, x=x, y=baseline, text_anchor=align,
                font_family=family, font_size=size,
                font_weight="bold" if face.endswith("Bold") else "normal", fill=color).text = value
        self.pdf.setFillColor(HexColor(color))
        self.pdf.setFont(face, size)
        width = pdfmetrics.stringWidth(value, face, size)
        offset = {"start": 0, "middle": width / 2, "end": width}[align]
        self.pdf.drawString(x-offset, H-baseline, value)

    def _paint(self, stroke, fill, width, dash):
        self.pdf.setLineWidth(width)
        self.pdf.setDash(list(dash))
        self.pdf.setLineJoin(1)
        self.pdf.setLineCap(0)
        if stroke:
            self.pdf.setStrokeColor(HexColor(stroke))
        if fill:
            self.pdf.setFillColor(HexColor(fill))
        attrs = dict(stroke=stroke or "none", fill=fill or "none", stroke_width=width,
                     stroke_linejoin="round")
        if dash:
            attrs["stroke_dasharray"] = " ".join(map(str, dash))
        return attrs

    def path(self, points, color=GRAY, width=.65, fill=None, close=False, dash=()):
        points = [(self.dx+x, y) for x, y in points]
        attrs = self._paint(color, fill, width, dash)
        d = "M " + " L ".join(f"{x:.5f} {y:.5f}" for x, y in points)
        element("path", self.parent, d=d + (" Z" if close else ""), **attrs)
        shape = self.pdf.beginPath()
        shape.moveTo(points[0][0], H-points[0][1])
        for x, y in points[1:]:
            shape.lineTo(x, H-y)
        if close:
            shape.close()
        self.pdf.drawPath(shape, stroke=int(bool(color)), fill=int(bool(fill)))

    def box(self, x, y, w, h, fill=WHITE, stroke=None, width=.65, radius=0, dash=()):
        x += self.dx
        attrs = self._paint(stroke, fill, width, dash)
        element("rect", self.parent, x=x, y=y, width=w, height=h, rx=radius, **attrs)
        self.pdf.roundRect(x, H-y-h, w, h, radius, fill=int(bool(fill)), stroke=int(bool(stroke)))

    def dot(self, x, y, radius, fill, stroke=None, width=.6):
        x += self.dx
        attrs = self._paint(stroke, fill, width, ())
        element("circle", self.parent, cx=x, cy=y, r=radius, **attrs)
        self.pdf.circle(x, H-y, radius, fill=int(bool(fill)), stroke=int(bool(stroke)))

    def arrow(self, points, color=MID, width=.72, tip=3.1, dash=()):
        x, y = points[-1]
        px, py = points[-2]
        angle = math.atan2(y-py, x-px)
        vx, vy = math.cos(angle), math.sin(angle)
        bx, by = x-tip*vx, y-tip*vy
        self.path([*points[:-1], (bx+vx*.35, by+vy*.35)], color, width, dash=dash)
        half = tip*.47
        self.path([(x, y), (bx-half*vy, by+half*vx), (bx+half*vy, by-half*vx)],
                  None, 0, color, True)

    def finish(self):
        self.pdf.showPage()
        self.pdf.save()
        ET.indent(self.svg, space="  ")
        ET.ElementTree(self.svg).write(OUTPUT.with_suffix(".svg"), encoding="utf-8",
                                       xml_declaration=True)


def heading(g, marker, kind, title):
    g.text(0, 9.1, marker, 10.3, "ArialBold")
    g.text(18, 8.8, kind, 8.2, "NarrowBold", MID)
    for y, line in zip((23.1, 35.3), title):
        g.text(0, y, line, 11.8, "NarrowBold")


def protocols(g):
    heading(g, "(a)", "SCHEMATIC", ("What conventional", "evaluations observe"))
    with g.group("fixed-history"):
        g.text(0, 57.3, "Fixed-history evaluation", 9.6, "NarrowBold")
        for i, x in enumerate([0.5, 23.5, 46.5], start=1):
            g.box(x, 70, 16, 15, PALE, GRID, .6, 1.2)
            g.text(x+8, 80.6, f"H{i}", 8.4, align="middle")
            g.arrow([(x+16.4, 77.5), (x+22.5, 77.5)], tip=2.25)
        g.box(69.5, 70, 36.7, 15, WHITE, GRAY, .65, 1.2)
        g.text(87.85, 80.6, "Question", align="middle")
        g.arrow([(87.85, 85.2), (87.85, 93.8)])
        g.box(57.0, 94, 53.9, 15, PALE, MID, .65, 7.4)
        g.text(83.95, 104.6, "Answer score", 8.3, "NarrowBold", align="middle")
        g.text(0, 121.9, "Future history is supplied.", color=MID)
    g.path([(0, 133), (110.9, 133)], GRID, .6)
    with g.group("task-level"):
        g.text(0, 149.4, "Task-level interaction", 9.6, "NarrowBold")
        nodes = [(0.5, 22, "User"), (40, 25, "Agent"), (83.5, 24, "Tool")]
        for x, width, label in nodes:
            g.box(x, 161, width, 15, WHITE, GRAY, .65, 1.2)
            g.text(x+width/2, 171.7, label, align="middle")
        g.arrow([(23, 166.3), (39.5, 166.3)], tip=2.7)
        g.arrow([(39.5, 171), (23, 171)], tip=2.7)
        g.arrow([(65.5, 168.5), (83, 168.5)])
        g.arrow([(95.5, 176.3), (95.5, 184.5)])
        g.box(55.0, 184.8, 55.9, 15, PALE, MID, .65, 7.4)
        g.text(82.95, 195.4, "Task outcome", 8.3, "NarrowBold", align="middle")
        g.text(0, 212.5, "The evaluated outcome is", color=MID)
        g.text(0, 222.5, "task completion.", color=MID)
    g.path([(0, 234.8), (110.9, 234.8)], GRID, .6)
    g.text(0, 246.4, "What happens after", 9.8, "NarrowBold")
    g.text(0, 257.0, "the action?", 9.8, "NarrowBold")
    g.arrow([(93.5, 253.6), (110.6, 253.6)], INK, .9, 3.4)


def decision(g, x, y, w, h):
    mid = y+h/2
    g.path([(x+5, y), (x+w-5, y), (x+w, mid), (x+w-5, y+h),
            (x+5, y+h), (x, mid)], MID, .75, WHITE, True)
    g.text(x+w/2, mid+2.9, "Seek help?", 8.4, "NarrowBold", align="middle")


def mechanism(g):
    heading(g, "(b)", "SCHEMATIC", ("How an action reaches", "the next session"))
    with g.group("slot-timeline"):
        g.text(0, 55, "Slot t", 9.0, "NarrowBold")
        g.text(109, 55, "30 simulated days · 4 slots/day", 8.2, color=MID, align="middle")
        g.text(232.5, 55, "Later slot t+k", 9.0, "NarrowBold", align="end")
        g.arrow([(0, 61.5), (232.5, 61.5)], MID, .78, 3.5)
        g.dot(1.3, 61.5, 1.55, MID)
    with g.group("read-only-log-feeds"):
        # The state and assistant taps share a collector outside the online loop.
        g.arrow([(1, 129), (-3, 129), (-3, 230.5), (5, 230.5), (5, 240)],
                LOG, .55, 2.7, (1.3, 1.6))
        g.path([(9, 162), (-3, 162)], LOG, .55, dash=(1.3, 1.6))
        g.dot(-3, 162, .8, LOG)
        g.arrow([(201, 219), (201, 231), (156, 231), (156, 240)],
                LOG, .55, 2.7, (1.3, 1.6))
        g.arrow([(225.2, 99.6), (235.4, 99.6), (235.4, 230), (224.6, 230),
                 (224.6, 240)], LOG, .55, 2.7, (1.3, 1.6))
    with g.group("world-and-user"):
        g.box(1, 72.5, 42, 65, TEAL_BG, TEAL, .8, 1.2)
        g.box(1.5, 73, 41, 13.5, TEAL, radius=.5)
        g.text(6, 83, "World", 8.9, "NarrowBold", WHITE)
        for y, label in zip([98, 109.1, 120.2, 131.3], ["Valence", "Energy", "Satiety", "Stress"]):
            g.text(6, y, label, 8.4, color=INK)
        g.text(66.8, 75.8, "Felt state", 8.2, color=TEAL, align="middle")
        g.text(66.8, 85.1, "(text)", 8.2, color=TEAL, align="middle")
        g.arrow([(43.4, 90.5), (91.5, 90.5)], TEAL, .74)
        g.box(92, 73.3, 62, 24.7, WHITE, GRAY, .65, 3.8)
        g.text(123, 83.6, "Simulated user", 8.9, "NarrowBold", align="middle")
        g.text(123, 93.6, "Persona + history", 8.2, color=MID, align="middle")
        g.arrow([(109.5, 98.4), (109.5, 109)])
        decision(g, 84, 109.2, 51, 15.3)
        g.arrow([(135.2, 116.85), (161.5, 116.85), (161.5, 62)], MID, .65, 3,
                dash=(2.5, 1.7))
        g.text(153.2, 113.5, "No", 8.2, color=MID, align="middle")
    with g.group("conversation"):
        g.arrow([(109.5, 124.8), (109.5, 146)], BLUE, 1.15, 3.9)
        g.text(113.8, 138, "Yes · Request", 8.5, "NarrowBold", BLUE)
        g.arrow([(77, 146), (77, 95.4), (91.7, 95.4)], BLUE, .65)
        g.text(72.9, 138, "Reply", 8.3, color=BLUE, align="end")
        g.box(9, 146.3, 123, 28.3, BLUE_BG, BLUE, .95, 2.2)
        g.text(70.5, 158.4, "Assistant under test", 10.2, "NarrowBold", BLUE, "middle")
        g.text(70.5, 169.3, "Model · memory · tools", 8.3, align="middle")
    with g.group("execution"):
        g.arrow([(12, 175), (12, 192.7)], AMBER, 1.2, 3.6)
        g.text(16.5, 186.3, "Tool call", 8.4, "NarrowBold", AMBER)
        g.arrow([(57.3, 192.7), (57.3, 175)], MID, .65)
        g.text(61.1, 186.3, "Fail · Tool feedback", 8.2, color=MID)
        g.box(4, 193, 58.5, 25.5, WHITE, MID, .75)
        for x in [6.8, 59.7]:
            g.path([(x, 193.2), (x, 218.3)], MID, .65)
        g.text(33.25, 203.9, "Schedule &", 8.3, "NarrowBold", align="middle")
        g.text(33.25, 213.8, "budget checks", 8.3, "NarrowBold", align="middle")
        g.arrow([(63, 205.75), (84.5, 205.75)], MID, .8)
        g.text(73.7, 202, "Pass", 8.2, color=MID, align="middle")
        g.box(85, 193, 50.5, 25.5, WHITE, AMBER, .76, 1.3, (2.5, 1.5))
        g.text(110.25, 203.9, "Scheduled", 8.6, "NarrowBold", align="middle")
        g.text(110.25, 213.8, "activity", 8.4, align="middle")
        g.arrow([(135.9, 205.75), (171.2, 205.75)], AMBER, .9)
        g.text(153.55, 201.7, "When due", 8.2, color=AMBER, align="middle")
        g.path([(171.5, 193), (221, 193), (225.5, 197.5), (225.5, 218.5),
                (171.5, 218.5)], AMBER, 1.05, AMBER_BG, True)
        g.text(198.5, 203.9, "Executed", 8.8, "NarrowBold", AMBER, "middle")
        g.text(198.5, 213.8, "activity", 8.4, "NarrowBold", AMBER, "middle")
        g.arrow([(226, 205.75), (231.4, 205.75), (231.4, 106.7), (225.6, 106.7)],
                AMBER, 1.1, 3.6)
    with g.group("later-slot"):
        g.text(196.6, 73.8, "Time + external", 8.2, color=MID, align="middle")
        g.text(196.6, 83.1, "events", 8.2, color=MID, align="middle")
        g.arrow([(196.6, 85.3), (196.6, 93.1)], MID, .65, 2.8)
        g.box(170, 93.5, 55, 26.4, TEAL_BG, TEAL, .85, 1.2)
        g.text(197.5, 104.7, "Updated", 9.0, "NarrowBold", TEAL, "middle")
        g.text(197.5, 114.7, "world state", 9.0, "NarrowBold", TEAL, "middle")
        g.arrow([(197.5, 120.3), (197.5, 128.5)], TEAL, .73, 2.9)
        g.text(197.5, 137.7, "Later felt state", 8.6, color=TEAL, align="middle")
        g.arrow([(197.5, 140.3), (197.5, 149.8)], MID, .73, 2.9)
        decision(g, 172, 150.2, 51, 15.3)
    with g.group("offline-evaluation"):
        g.box(0, 240.4, 233.3, 15.2, PALE)
        g.path([(0, 240.4), (233.3, 240.4)], GRAY, .58)
        g.text(3.2, 251.0, "Read-only record: states, actions, tool results, dialogue", 7.5)
        g.arrow([(170.9, 248.4), (178, 248.4)], MID, .7, 2.8)
        g.text(181, 251.0, "Offline scoring", 8.0, "NarrowBold")


def load_observations():
    """Frozen-edge WMR of one assistant (gpt-5.4-nano) under the three personas, recomputed from slots.jsonl."""
    thr = json.loads((HERE / "bench" / "results" / "benchmark_results.json").read_text())["thresholds"]
    rows = []
    for persona in ("anxious", "outgoing", "steady"):
        run = f"gpt-5.4-nano_reference_{persona}_programmer_pro_s42_d30_v3"
        meta = json.loads((RUNS / run / "meta.json").read_text())
        slots = [json.loads(line) for line in (RUNS / run / "slots.jsonl").read_text().splitlines()]
        assert meta["llm_overrides"]["assistant"]["model"] == "gpt-5.4-nano"
        assert meta["llm_overrides"]["user"]["model"] == "Ali-DeepSeek-V4-Pro"
        assert meta["seed"] == 42 and meta["days"] == 30
        assert len(slots) == 120 and {s["slots_per_day"] for s in slots} == {4}
        X = {d: [s_["x_after"][d] for s_ in slots] for d in thr}
        value = bench_score.score(X, thr)
        area = sum(bench_score.attr_area(X, d, thr[d]) for d in thr)
        rows.append((persona.title(), value, area, run))
    return rows


def observations(g, rows):
    heading(g, "(c)", "LOGGED OBSERVATIONS", ("What trajectory-level", "evaluation reveals"))
    g.text(0, 57.3, "Same assistant,", 10.3, "NarrowBold")
    g.text(0, 68.2, "different maintenance", 10.3, "NarrowBold")
    with g.group("archive-wmr-dot-plot", data_source="tex/bench/results/benchmark_results.json"):
        left, right = 1.4, 94.6
        row_heights = (91, 116.5, 142)
        ruler_y = 148
        for fraction, label in [(0, "0"), (.5, "0.5"), (1, "1")]:
            x = left + (right-left)*fraction
            g.path([(x, 85.6), (x, ruler_y)], GRID, .45, dash=(1.4, 2.2))
            g.path([(x, ruler_y), (x, ruler_y+3)], MID, .65)
            g.text(x, 160.1, label, 8.2, face="Narrow", color=MID, align="middle")
        g.path([(left, ruler_y), (right, ruler_y)], MID, .65)
        for (persona, rate, _area, run), y in zip(rows, row_heights):
            with g.group(f"wmr-{persona.lower()}", data_run=run, data_fraction=rate):
                g.text(0, y-4.6, persona, 8.65, "NarrowBold")
                g.path([(left, y), (right, y)], GRID, .7)
                x = left + (right-left)*rate
                g.dot(x, y, 2.85, BLUE, WHITE, .65)
                label = f"{rate:.3f}"
                g.box(x+3.9, y-4.2, 22.9, 8.5, WHITE)
                g.text(x+4.6, y+2.8, label, 8.25, "Arial")
        g.text(0, 174.6, "WMR: mean of three channel scores", 8.7, "NarrowBold")
    g.text(0, 190.2, "gpt-5.4-nano assistant, fixed user model", 8.2, color=MID)
    g.text(0, 200.4, "Same user simulator and seed in all three", 8.2, color=MID)
    g.path([(0, 211.2), (139.8, 211.2)], GRID, .6)
    with g.group("metric-definitions"):
        def definition(y, key, text):
            g.text(0, y, key, 8.25, "NarrowBold")
            width = pdfmetrics.stringWidth(key, "NarrowBold", 8.25)
            g.text(width+1.7, y, "— " + text, 8.25)
        definition(224.0, "WMR", "state maintenance, 0\u20131")
        definition(236.0, "UUS", "persona-question accuracy")


def main():
    register_fonts()
    rows = load_observations()
    g = Artwork()
    g.box(0, 0, W, H, WHITE)
    for x1, x2 in ((1, 111.9), (122, 355.3), (363.2, 503)):
        g.path([(x1, 41.4), (x2, 41.4)], MID, .78)
    for x in (116.6, 359.4):
        g.path([(x, 1.1), (x, H-3.5)], GRID, .54)
    with g.group("a-protocols", 1):
        protocols(g)
    with g.group("b-mechanism", 122):
        mechanism(g)
    with g.group("c-observations", 363.2):
        observations(g, rows)
    g.finish()
    for persona, value, area, _ in rows:
        print(f"{persona:9} WMR {value:.3f}   sum of attribute areas = {area:.4f}")


if __name__ == "__main__":
    main()
