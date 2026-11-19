#!/usr/bin/env python3
"""Single-column figure that explains how WMR and UUS are computed.

Both panels use the archived episode of the example figure (gpt-5.6-terra assistant, steady persona,
seed 42), so every value drawn is computed from the logs with the paper's scoring code:
  (a) WMR: the state of one attribute against its healthy side (depth), the four attribute scores
      q_d = exp(-A_d / tau), their weights, and the resulting WMR;
  (b) UUS: the simulated user's answers, the assistant's predictions, the matches, and the percentage.

Output: paper/figs/fig_metrics.pdf. Colors come from palette.py only.
Run: python3 make_metrics_figure.py (matplotlib only)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Rectangle  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "bench"))
import palette as pal  # noqa: E402
import score as bench_score  # noqa: E402

DATA = next(p for p in (HERE / "data", HERE.parent / "data") if (p / "model_experiments").is_dir())
RUN = DATA / "model_experiments" / "gpt-5.6-terra_reference_steady_programmer_pro_s42_d30_v3"
OUT = HERE / "paper" / "figs" / "fig_metrics.pdf"

plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman", "Times", "STIXGeneral"],
                     "mathtext.fontset": "stix", "pdf.fonttype": 42})

W, H = 86.0, 76.0          # mm; drawn at the width of one CVPR column
INK, MID = pal.INK, pal.MID
DIMS = pal.STATE_ORDER
NAME = {"valence": "valence", "energy": "energy", "satiety": "satiety", "stress": "stress"}
WEIGHT = bench_score.WEIGHT
FS, FS_S = 6.6, 5.8


def load():
    thr = json.loads((HERE / "bench" / "frozen_edges.json").read_text())
    slots = [json.loads(line) for line in (RUN / "slots.jsonl").read_text().splitlines()]
    assert len(slots) == 120
    X = {d: [s["x_after"][d] for s in slots] for d in DIMS}
    q = json.loads((RUN / "questionnaire.json").read_text())
    return thr, X, q


class Canvas:
    def __init__(self):
        self.fig = plt.figure(figsize=(W / 25.4, H / 25.4))
        self.ax = self.fig.add_axes((0, 0, 1, 1))
        self.ax.set_xlim(0, W)
        self.ax.set_ylim(H, 0)
        self.ax.axis("off")

    def text(self, x, y, s, size=FS, color=INK, weight="normal", ha="left", va="center", style="normal", z=5):
        self.ax.text(x, y, s, fontsize=size, color=color, fontweight=weight, ha=ha, va=va, fontstyle=style, zorder=z)

    def rect(self, x, y, w, h, fc, ec="none", lw=0.5, alpha=1.0, z=1):
        self.ax.add_patch(Rectangle((x, y), w, h, fc=fc, ec=ec, lw=lw, alpha=alpha, zorder=z))

    def box(self, x, y, w, h, fc, ec="none", lw=0.6, r=0.9, z=1):
        self.ax.add_patch(FancyBboxPatch((x, y), w, h, fc=fc, ec=ec, lw=lw,
                                         boxstyle=f"round,pad=0,rounding_size={r}", zorder=z))

    def line(self, xs, ys, color=INK, lw=0.6, ls="-", z=3):
        self.ax.plot(xs, ys, color=color, lw=lw, ls=ls, zorder=z, solid_capstyle="butt")

    def arrow(self, x0, y0, x1, y1, color=MID, lw=0.6):
        self.ax.annotate("", xy=(x1, y1), xytext=(x0, y0), zorder=4,
                         arrowprops=dict(arrowstyle="-|>", color=color, lw=lw, mutation_scale=5, shrinkA=0, shrinkB=0))


def panel_a(cv, thr, X):
    cv.text(0.3, 2.2, "(a)", 7.2, INK, "bold")
    cv.text(5.6, 2.2, "WMR: how far the state stays outside its healthy side", 7.0, INK, "bold")

    # ---- step 1: depth of one attribute ----------------------------------------------
    d = "energy"
    col = pal.STATE[d]
    x0, x1, yt, yb = 9.5, 55.0, 7.8, 17.8               # trajectory box (mm); values 0.40 .. 1.00
    lo, hi = 0.40, 1.00
    to_y = lambda v: yb - (v - lo) / (hi - lo) * (yb - yt)            # noqa: E731
    to_x = lambda i: x0 + i / 119 * (x1 - x0)                          # noqa: E731
    edge = thr[d]
    cv.rect(x0, to_y(1.0), x1 - x0, to_y(edge) - to_y(1.0), col, alpha=pal.BAND_ALPHA, z=0.5)
    cv.line([x0, x1], [to_y(edge)] * 2, col, 0.7, z=2)
    xs = [to_x(i) for i in range(120)]
    ys = [to_y(v) for v in X[d]]
    cv.ax.fill_between(xs, [to_y(edge)] * 120, ys, where=[y > to_y(edge) for y in ys], interpolate=True,
                       color=col, alpha=0.55, lw=0, zorder=2)
    cv.line(xs, ys, col, 0.5, z=3)
    cv.line([x0, x0], [yt, yb], MID, 0.5)
    cv.line([x0, x1], [yb, yb], MID, 0.5)
    cv.text(x0 - 0.9, to_y(edge), r"$\theta$", 7.0, col, "bold", ha="right")
    cv.text(x0, yt - 1.8, "healthy side", FS_S, col)
    cv.text(x0, yb + 2.2, "slot 1", FS_S, MID)
    cv.text(x1, yb + 2.2, "120", FS_S, MID, ha="right")
    cv.text((x0 + x1) / 2, yb + 2.2, f"energy after each slot", FS_S, col, ha="center")
    # call-out of the depth area
    i_min = min(range(120), key=lambda i: X[d][i])
    cv.text(to_x(i_min) + 2.4, to_y(X[d][i_min]) - 0.3, r"$\delta_i$", 6.4, col, "bold")

    # formulas, right of the trajectory
    fx = 59.0
    cv.text(fx, 8.6, r"depth  $\delta_i=\max(\theta-s_i,\,0)$", FS, INK)
    cv.text(fx, 13.2, r"area  $A=\frac{1}{n}\sum_i\delta_i$", FS, INK)
    cv.text(fx, 17.8, r"score  $q=e^{-A/\tau}$,  $\tau=0.10$", FS, INK)

    # ---- step 2: attribute scores, weights, WMR -------------------------------------------
    area = {k: bench_score.attr_area(X, k, thr[k]) for k in DIMS}
    q = {k: bench_score.attr_score(X, k, thr[k]) for k in DIMS}
    wmr = bench_score.score(X, thr)
    assert abs(wmr - sum(WEIGHT[k] * q[k] for k in DIMS)) < 1e-12
    y0, pitch = 29.6, 4.4
    bx, bw = 15.0, 24.0
    cv.line([bx, bx], [y0 - 2.3, y0 + 3 * pitch + 2.3], MID, 0.5)
    for j, k in enumerate(DIMS):
        y = y0 + j * pitch
        cv.text(bx - 1.2, y, NAME[k], FS_S + 0.2, pal.STATE[k], "bold", ha="right")
        cv.rect(bx, y - 1.6, bw * q[k], 3.2, pal.STATE[k], z=2)
        cv.text(bx + bw * q[k] + 1.0, y, f"{q[k]:.2f}", FS_S + 0.2, INK)
        cv.text(49.0, y, {"valence": "1/6", "energy": "1/3", "satiety": "1/3", "stress": "1/6"}[k], FS_S + 0.2, INK, ha="right")
    cv.text(bx + bw / 2, y0 - 4.6, r"attribute scores $q_d$", FS_S + 0.2, MID, ha="center")
    cv.text(49.0, y0 - 4.6, r"weight $w_d$", FS_S + 0.2, MID, ha="right")
    # result box
    cv.box(56.0, y0 + 1.6, 29.0, 11.4, pal.ROLE_BG["assistant"], pal.ROLE["assistant"], 0.7)
    cv.text(70.5, y0 + 5.0, r"$\mathrm{WMR}=\sum_d w_d\,q_d$", FS_S + 0.6, INK, ha="center")
    cv.text(70.5, y0 + 10.0, f"{wmr:.2f}", 8.6, pal.ROLE["assistant"], "bold", ha="center")
    cv.arrow(50.2, y0 + 1.5 * pitch, 55.6, y0 + 7.3, MID)
    return wmr, area, q


def panel_b(cv, qn):
    y = 49.0
    cv.line([0.3, W - 0.3], [y, y], pal.RULE, 0.6)
    cv.text(0.3, y + 3.4, "(b)", 7.2, INK, "bold")
    cv.text(5.6, y + 3.4, "UUS: how many questionnaire answers the assistant predicts", 7.0, INK, "bold")
    items = sorted(qn["per_item"])
    assert len(items) == 20 and qn["match_count"] == sum(qn["per_item"][i]["match"] for i in items)
    x0, cw = 15.5, 3.45
    ru, ra, rm = y + 9.2, y + 13.6, y + 18.0
    cv.text(x0 - 1.2, ru, "user", FS_S + 0.2, pal.ROLE["user"], "bold", ha="right")
    cv.text(x0 - 1.2, ra, "assistant", FS_S + 0.2, pal.ROLE["assistant"], "bold", ha="right")
    cv.text(x0 - 1.2, rm, "match", FS_S + 0.2, INK, "bold", ha="right")
    cv.text(x0 + 10 * cw, y + 6.2, "20 single-choice items, answers A to D", FS_S, MID, ha="center")
    for j, it in enumerate(items):
        cx = x0 + (j + 0.5) * cw
        r = qn["per_item"][it]
        cv.text(cx, ru, r["user"], FS_S, pal.ROLE["user"], ha="center")
        cv.text(cx, ra, r["assistant"], FS_S, pal.ROLE["assistant"], ha="center")
        if r["match"]:
            cv.rect(cx - 1.25, rm - 1.25, 2.5, 2.5, pal.ROLE["assistant"], z=2)
        else:
            cv.rect(cx - 1.25, rm - 1.25, 2.5, 2.5, "white", pal.CONTROL, 0.6, z=2)
    # UUS = percentage of matches, drawn on a 0-100 scale with the random-guess level
    n_match = qn["match_count"]
    uus = 100.0 * n_match / 20
    assert abs(uus - qn["uus"]) < 1e-9
    ys = y + 23.6
    bx0, bw = x0, 69.0
    cv.rect(bx0, ys - 1.6, bw, 3.2, pal.FAINT, z=1)
    cv.rect(bx0, ys - 1.6, bw * uus / 100, 3.2, pal.ROLE["assistant"], z=2)
    cv.line([bx0 + bw * 0.25] * 2, [ys - 2.6, ys + 2.6], MID, 0.6, z=4)
    cv.text(bx0 + bw * 0.25, ys + 4.3, "random 25", FS_S, MID, ha="center")
    cv.text(bx0 - 1.2, ys, "UUS", FS_S + 0.4, pal.ROLE["assistant"], "bold", ha="right")
    cv.text(bx0 + bw * uus / 100 + 1.0, ys, f"{uus:.0f}", 7.4, pal.ROLE["assistant"], "bold")
    cv.text(bx0 + bw, ys + 4.3, r"$\mathrm{UUS}=100\times\frac{\mathrm{matches}}{20}$", FS_S + 0.2, INK, ha="right")
    return uus


def main():
    thr, X, qn = load()
    cv = Canvas()
    wmr, area, q = panel_a(cv, thr, X)
    uus = panel_b(cv, qn)
    cv.fig.savefig(OUT, bbox_inches="tight", pad_inches=0.02)
    plt.close(cv.fig)
    print(f"wrote {OUT}: WMR {wmr:.3f} (q " + ", ".join(f"{k} {q[k]:.3f}" for k in DIMS) + f"), UUS {uus:.0f}")


if __name__ == "__main__":
    main()
