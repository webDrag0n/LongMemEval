#!/usr/bin/env python3
"""Driver-analysis figures for the benchmark paper, read from bench/results/depth.json only
(no recomputation; every number comes from the JSON written by bench/depth.py).

Outputs (PDF, pdflatex-friendly):
  paper/figs/fig_drivers.pdf     -- single column: (a) bookings dose-response, (b) user-line level
  paper/figs/fig_supp_checks.pdf -- single-column supplement: (a) time profile,
                                    (b) null distribution of the cross-line Spearman

Colors come from palette.py (see PALETTE.md); the rcParams block matches make_figures.py.
Requires only matplotlib + numpy.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import palette as pal  # noqa: E402  (single source of figure colors, see PALETTE.md)

FIG_DIR = HERE / "paper" / "figs"
FIG_DIR.mkdir(parents=True, exist_ok=True)
PREVIEW = Path("/tmp/ana")
PREVIEW.mkdir(parents=True, exist_ok=True)

D = json.loads((HERE / "bench" / "results" / "depth.json").read_text())

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Times", "STIXGeneral"],
    "mathtext.fontset": "stix",
    "pdf.fonttype": 42,
    "font.size": 9,
    "axes.titlesize": 9.5,
    "axes.labelsize": 9,
    "xtick.labelsize": 8,
    "ytick.labelsize": 8,
    "axes.edgecolor": pal.INK,
    "axes.linewidth": 0.8,
    "grid.color": pal.RULE,
    "grid.linewidth": 0.6,
    "axes.spines.top": False,
    "axes.spines.right": False,
})

# Short assistant names, copied from make_figures.py (that script executes figures at
# import time, so the dict is duplicated here rather than imported).
SHORT = {
    "gpt-5.4-nano": "gpt5.4-nano",
    "claude-sonnet-5": "sonnet-5", "deepseek-v4-flash": "ds-v4-flash",
    "gpt-5.6-luna": "gpt5.6-luna", "deepseek-v4-pro": "ds-v4-pro",
    "gpt-5.6-terra": "gpt5.6-terra", "gemini-3-flash": "gemini-3-flash",
    "gpt-5": "gpt-5", "gemini-3.1-pro": "gemini-3.1-pro",
    "gemini-3.5-flash": "gemini-3.5-flash",
}
COMP = set(D["user_line_level"]["comparable"])


def panel_letter(ax, letter):
    ax.text(0.02, 0.98, f"({letter})", transform=ax.transAxes,
            fontsize=8, fontweight="bold", va="top", ha="left", color=pal.INK)


# ---------------------------------------------------------------------------
# fig_drivers.pdf
# ---------------------------------------------------------------------------
def fig_drivers():
    """Single-column, two panels: (a) WMR against executed bookings, (b) user-line level against sessions."""
    fig, axes = plt.subplots(1, 2, figsize=(3.4, 1.75), dpi=150,
                             gridspec_kw={"width_ratios": [1.0, 0.9], "wspace": 0.42})

    # ---- (a) dose-response --------------------------------------------------
    ax = axes[0]
    pts = D["dose_response_points"]
    cur = D["dose_response_curve"]
    xs = [p["executed"] for p in pts]
    ys_w = [p["wmr"] for p in pts]
    ax.plot(xs, ys_w, "o", ms=1.8, color=pal.MEMORY, alpha=0.45, lw=0, zorder=2)
    ax.plot(cur["grid_n"], cur["grid_wmr"], lw=1.3, color=pal.ROLE["execution"], zorder=4)
    for val, lab in ((cur["floor"], "floor"), (cur["oracle_wmr"], "oracle")):
        ax.axhline(val, ls="--", lw=0.8, color=pal.MID)
        ax.text(109, val, lab, fontsize=6.0, color=pal.MID, ha="right", va="bottom")
    # assistant means of the marked models, from the points
    marks = ["gpt-5.4-nano", "gpt-5"]
    off = {"gpt-5.4-nano": (4, -0.085, "left"), "gpt-5": (-4, -0.07, "right")}
    bbox_lab = dict(fc="white", ec="none", alpha=0.75, pad=0.4)
    for a in marks:
        px = [p["executed"] for p in pts if p["assistant"] == a]
        py = [p["wmr"] for p in pts if p["assistant"] == a]
        mx, my = sum(px) / len(px), sum(py) / len(py)
        ax.plot(mx, my, "o", ms=5, color=pal.ROLE["assistant"], zorder=5)
        dx, dy, ha = off[a]
        ax.text(mx + dx, my + dy, SHORT[a], fontsize=6.0, color=pal.ROLE["assistant"],
                ha=ha, va="center", bbox=bbox_lab, zorder=6)
    ax.text(30, 0.90, f"$R^2$ = {cur['r2']:.2f}", fontsize=6.5, color=pal.ROLE["execution"])
    ax.plot(cur["oracle_bookings"], cur["oracle_wmr"], "*", ms=6, color=pal.MID, zorder=5)
    ax.set_xlim(-3, 110)
    ax.set_ylim(0, 1.05)
    ax.set_xlabel("executed bookings per run", fontsize=7.5)
    ax.set_ylabel("WMR", fontsize=7.5)
    ax.yaxis.grid(True)
    ax.xaxis.grid(False)
    ax.tick_params(axis="x", length=0, colors=pal.MID, labelsize=7)
    ax.tick_params(axis="y", length=0, colors=pal.MID, labelsize=7)
    panel_letter(ax, "a")

    # ---- (b) user-line level ------------------------------------------------
    ax = axes[1]
    all_l = D["user_line_level"]["all"]
    comp_l = {r["user"]: r for r in D["user_line_level"]["comparable_only"]}
    # short names; the reference (vs. mean of the five comparable assistants)
    # is explained in the figure caption
    uname = {"ds-pro": "DS-Pro", "gemini-3-flash": "Gemini", "glm-5.2": "GLM",
             "qwen3.5-flash": "Qwen", "gpt-5.6-luna": "Luna", "gpt-5": "GPT-5"}
    # hand-placed label offsets (dx, dy, ha) so no label touches a marker or
    # another label; DS-Pro sits lower-left of its pair, GLM upper-right
    off_c = {"qwen3.5-flash": (6, -0.06, "left"), "ds-pro": (-6, -0.07, "right"),
             "glm-5.2": (-5, 0.075, "right"), "gpt-5.6-luna": (8, -0.045, "left"),
             "gemini-3-flash": (0, 0.075, "center"), "gpt-5": (-4, 0.07, "center")}
    for r in all_l:
        u = r["user"]
        x, y = r["sessions_per_run"], r["mean_wmr"]
        c = comp_l.get(u)
        if c is not None:
            # the same six points over the five comparable assistants only; every
            # line happens to have at least one of the five in this data, but a line
            # with none would simply show the filled point alone
            ax.plot([c["sessions_per_run"], x], [c["mean_wmr"], y], lw=0.6, color=pal.CONTROL, zorder=2)
            ax.plot(c["sessions_per_run"], c["mean_wmr"], "o", ms=5.5, mfc="white", mec=pal.CONTROL,
                    mew=0.8, zorder=3)
        ax.plot(x, y, "o", ms=4, color=pal.ROLE["user"], zorder=4)
        dx, dy, ha = off_c[u]
        ax.text(x + dx, y + dy, uname[u], fontsize=6.0, color=pal.INK, ha=ha, va="center")
    ax.set_xlim(0, 235)
    ax.set_ylim(0, 1.0)
    ax.set_xlabel("sessions per run", fontsize=7.5)
    ax.yaxis.grid(True)
    ax.xaxis.grid(False)
    ax.tick_params(axis="x", length=0, colors=pal.MID, labelsize=7)
    ax.tick_params(axis="y", length=0, colors=pal.MID, labelsize=7)
    panel_letter(ax, "b")

    out = FIG_DIR / "fig_drivers.pdf"
    fig.savefig(out, bbox_inches="tight", pad_inches=0.04)
    fig.savefig(PREVIEW / "fig_drivers_preview.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"wrote {out}")


# ---------------------------------------------------------------------------
# fig_supp_checks.pdf
# ---------------------------------------------------------------------------
def fig_supp_checks():
    fig, axes = plt.subplots(1, 1, figsize=(3.4, 2.4), dpi=150)
    axes = [axes]

    # ---- (a) time profile ---------------------------------------------------
    ax = axes[0]
    tp = D["time_profile_curves"]
    xb = list(range(4))
    for a, v in tp["by_assistant"].items():
        ax.plot(xb, v, lw=0.6, color=pal.CONTROL, zorder=2)
    ax.plot(xb, tp["all_runs"], lw=1.8, color=pal.ROLE["assistant"], zorder=4)
    ax.plot(xb, tp["oracle"], lw=1.2, ls="--", color=pal.MID, zorder=3)
    # labels sit at the right end of their own line (x = 3), spaced so that none touches another line or label
    ends = {"gpt-5": (0.870, "gpt-5", pal.INK), "gpt-5.4-nano": (0.555, "gpt5.4-nano", pal.INK)}
    for a_, (y_end, lab, col) in ends.items():
        ax.text(3.06, y_end, lab, fontsize=6, color=col, ha="left", va="center")
    ax.text(3.06, tp["oracle"][3], "oracle", fontsize=6, color=pal.MID, ha="left", va="center")
    ax.text(3.06, tp["all_runs"][3] - 0.012, "all runs", fontsize=6, color=pal.ROLE["assistant"], ha="left", va="center")
    ax.set_xticks(xb)
    ax.set_xticklabels(["days\n1\u20137.5", "days\n8\u201315", "days\n16\u201322.5", "days\n23\u201330"], fontsize=7)
    ax.set_ylim(0.35, 1.05)
    ax.set_xlim(-0.15, 3.95)
    ax.set_ylabel("share of the floor's\nweighted shortfall removed", fontsize=8)
    ax.yaxis.grid(True)
    ax.xaxis.grid(False)
    ax.tick_params(axis="x", length=0, colors=pal.MID)
    ax.tick_params(axis="y", length=0, colors=pal.MID)

    fig.tight_layout()
    out = FIG_DIR / "fig_supp_checks.pdf"
    fig.savefig(out, bbox_inches="tight")
    fig.savefig(PREVIEW / "fig_supp_checks_preview.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"wrote {out}")


# ---------------------------------------------------------------------------
# fig_behavior.pdf
# ---------------------------------------------------------------------------
def fig_behavior():
    rows = D["behaviour"]  # sorted by the three-channel effect, largest first
    n = len(rows)
    ys = list(range(n - 1, -1, -1))  # largest effect on top
    c_exec = pal.ROLE["assistant"]             # executed
    c_nosuch = pal.tint(pal.ROLE["assistant"], 0.45)   # rejected: no such activity
    c_past = pal.CONTROL                    # accepted but dated in the past
    c_never = pal.tint(pal.CONTROL, 0.45)      # accepted, never ran, other reason

    fig, ax = plt.subplots(1, 1, figsize=(3.4, 2.3), dpi=150)
    for y, t in zip(ys, rows):
        e = t["exec_share"] * 100
        ns = t["nosuch_share"] * 100
        pa = t["past_share"] * 100
        nv = max(0.0, 100.0 - e - ns - pa)
        ax.barh(y, e, height=0.72, color=c_exec, lw=0)
        ax.barh(y, ns, left=e, height=0.72, color=c_nosuch, lw=0)
        ax.barh(y, pa, left=e + ns, height=0.72, color=c_past, lw=0)
        ax.barh(y, nv, left=e + ns + pa, height=0.72, color=c_never, lw=0)
    ax.set_xlim(0, 100)
    ax.set_xticks([0, 20, 40, 60, 80, 100])
    ax.set_ylim(-0.6, n - 0.4)
    ax.set_yticks(ys)
    ax.set_yticklabels([SHORT[t["assistant"]] for t in rows], fontsize=7)
    ax.set_xlabel("share of booking calls (%)", fontsize=8)
    ax.xaxis.grid(True)
    ax.yaxis.grid(False)
    ax.tick_params(axis="x", length=0, colors=pal.MID, labelsize=7)
    ax.tick_params(axis="y", length=0)

    handles = [matplotlib.patches.Patch(fc=c_exec, lw=0, label="executed"),
               matplotlib.patches.Patch(fc=c_nosuch, lw=0, label="no such activity"),
               matplotlib.patches.Patch(fc=c_past, lw=0, label="dated in the past"),
               matplotlib.patches.Patch(fc=c_never, lw=0, label="never ran (other)")]
    fig.legend(handles=handles, loc="upper center", ncol=4, frameon=False,
               fontsize=5.8, handlelength=1.0, columnspacing=0.8, bbox_to_anchor=(0.5, 1.0))
    fig.subplots_adjust(left=0.20, right=0.97, bottom=0.15, top=0.88)
    out = FIG_DIR / "fig_behavior.pdf"
    fig.savefig(out, bbox_inches="tight", pad_inches=0.10)
    fig.savefig(PREVIEW / "fig_behavior_preview.png", dpi=150, bbox_inches="tight", pad_inches=0.10)
    plt.close(fig)
    print(f"wrote {out}")


# ---------------------------------------------------------------------------
# fig_overall.pdf: WMR of the 11 assistants, one bar each, sorted from high to low
# ---------------------------------------------------------------------------
def fig_overall():
    O = json.loads((HERE / "bench" / "results" / "overall.json").read_text())
    B = json.loads((HERE / "bench" / "results" / "benchmark_results.json").read_text())
    rows = sorted(O["assistants"], key=lambda x: -x["adjusted"])
    fig, ax = plt.subplots(figsize=(3.4, 2.45), dpi=150)
    xs = list(range(len(rows)))
    ax.bar(xs, [r["adjusted"] for r in rows], width=0.72, color=pal.ROLE["assistant"], lw=0, zorder=2)
    for x, r in zip(xs, rows):
        ax.text(x, r["adjusted"] + 0.012, f"{r['adjusted']:.2f}", ha="center", va="bottom", fontsize=6.5, color=pal.INK)
    # floor and oracle are drawn as dashed lines behind the bars and labelled at the right margin, outside the bars
    for v, name in ((B["oracle"], "oracle"), (B["floor"], "floor")):
        ax.plot([-0.6, len(rows) - 0.4], [v, v], ls="--", lw=0.8, color=pal.CONTROL, zorder=1, clip_on=False)
        ax.text(len(rows) - 0.25, v, f"{name}\n{v:.2f}", ha="left", va="center", fontsize=6.5, color=pal.MID, linespacing=0.95)
    ax.set_xticks(xs)
    ax.set_xticklabels([SHORT[r["assistant"]] for r in rows], rotation=40, ha="right", rotation_mode="anchor", fontsize=6.8)
    ax.set_xlim(-0.6, len(rows) - 0.4)
    ax.set_ylim(0, 0.95)
    ax.set_yticks([0, 0.2, 0.4, 0.6, 0.8])
    ax.set_ylabel("WMR")
    ax.yaxis.grid(True)
    ax.xaxis.grid(False)
    ax.tick_params(axis="x", length=0)
    ax.tick_params(axis="y", length=0, colors=pal.MID)
    fig.subplots_adjust(left=0.13, right=0.88, bottom=0.30, top=0.98)
    out = FIG_DIR / "fig_overall.pdf"
    fig.savefig(out, bbox_inches="tight", pad_inches=0.05)
    fig.savefig(PREVIEW / "fig_overall_preview.png", dpi=150, bbox_inches="tight", pad_inches=0.05)
    plt.close(fig)
    print(f"wrote {out}")


# ---------------------------------------------------------------------------
# fig_uus.pdf: questionnaire agreement against the dialogue-free controls, and UUS against WMR
# ---------------------------------------------------------------------------
def fig_uus():
    U = json.loads((HERE / "bench" / "results" / "uus.json").read_text())["all_valid"]
    ub = D["uus_by_assistant"]
    fig, axes = plt.subplots(1, 2, figsize=(7.0, 1.85), dpi=150,
                             gridspec_kw={"width_ratios": [1.2, 1.0], "wspace": 0.55})

    # ---- (a) agreement of the assistants and of the controls ----------------
    ax = axes[0]
    rows = [("random guess", 25.0, pal.tint(pal.CONTROL, 0.5)),
            ("assistants", 100 * U["assistant"], pal.ROLE["assistant"]),
            ("always answer A", 100 * U["always_a"], pal.CONTROL),
            ("item prior, other user models", 100 * U["prior_any"], pal.CONTROL),
            ("item prior, same persona", 100 * U["prior_persona"], pal.CONTROL)]
    ys = list(range(len(rows) - 1, -1, -1))
    for y, (lab, v, col) in zip(ys, rows):
        ax.barh(y, v, height=0.62, color=col, lw=0, zorder=2)
        ax.text(v + 1.2, y, f"{v:.1f}", va="center", ha="left", fontsize=6.8, color=pal.INK)
    ax.set_yticks(ys)
    ax.set_yticklabels([r[0] for r in rows], fontsize=7)
    ax.set_xlim(0, 100)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_ylim(-0.6, len(rows) - 0.4)
    ax.set_xlabel("questionnaire agreement (%)", fontsize=7.5)
    ax.xaxis.grid(True)
    ax.yaxis.grid(False)
    ax.tick_params(axis="x", length=0, colors=pal.MID, labelsize=7)
    ax.tick_params(axis="y", length=0)
    panel_letter(ax, "a")

    # ---- (b) UUS against WMR for the assistants with at least five questionnaires
    ax = axes[1]
    # label offsets (dx in WMR units, dy in UUS points, ha) so that no label touches a marker or another label
    off = {"gpt-5.6-terra": (0.008, 0.9, "left"), "deepseek-v4-flash": (-0.008, 0.3, "right"),
           "gpt-5": (0.008, -0.6, "left"), "gpt-5.6-luna": (0.008, 0.0, "left"),
           "claude-sonnet-5": (-0.008, 1.7, "right"), "deepseek-v4-pro": (-0.008, -0.6, "right"),
           "gemini-3-flash": (0.008, -1.3, "left"), "gpt-5.4-nano": (0.008, 0.0, "left")}
    ax.axhline(100 * U["always_a"], ls="--", lw=0.8, color=pal.CONTROL, zorder=1)
    ax.text(0.365, 100 * U["always_a"] + 0.5, "always answer A", fontsize=6.0, color=pal.MID, ha="left", va="bottom")
    for t in ub["assistants"]:
        ax.plot(t["wmr"], t["uus"], "o", ms=4.5, color=pal.ROLE["assistant"], zorder=3)
        dx, dy, ha = off[t["assistant"]]
        ax.text(t["wmr"] + dx, t["uus"] + dy, SHORT[t["assistant"]], fontsize=6.0, color=pal.INK, ha=ha, va="center")
    ax.text(0.745, 37.0, f"Spearman {ub['spearman_uus_wmr']:+.2f}", fontsize=6.8, color=pal.ROLE["assistant"], ha="right")
    ax.set_xlim(0.36, 0.75)
    ax.set_ylim(35.5, 63)
    ax.set_xlabel("mean WMR", fontsize=7.5)
    ax.set_ylabel("mean UUS (%)", fontsize=7.5)
    ax.yaxis.grid(True)
    ax.xaxis.grid(False)
    ax.tick_params(axis="x", length=0, colors=pal.MID, labelsize=7)
    ax.tick_params(axis="y", length=0, colors=pal.MID, labelsize=7)
    panel_letter(ax, "b")

    out = FIG_DIR / "fig_uus.pdf"
    fig.savefig(out, bbox_inches="tight", pad_inches=0.04)
    fig.savefig(PREVIEW / "fig_uus_preview.png", dpi=150, bbox_inches="tight", pad_inches=0.04)
    plt.close(fig)
    print(f"wrote {out}")


# ---------------------------------------------------------------------------
# fig_harness.pdf: WMR of the harness and memory conditions
# ---------------------------------------------------------------------------
def fig_harness():
    """WMR of the memory systems and of the two external agents run as they are. The memory systems share one
    harness, so their bars are compared with each other; they are not compared with the main experiment."""
    Hm = json.loads((HERE / "bench" / "results" / "harness_memory.json").read_text())
    B = json.loads((HERE / "bench" / "results" / "benchmark_results.json").read_text())
    cond = Hm["conditions"]
    names = {"mem_zep": "Zep", "mem_simplemem": "SimpleMem", "mem_amem": "A-Mem", "mem_memos": "MemOS",
             "mem_mem0": "Mem0", "mem_langmem": "LangMem", "mem_membank": "MemBank"}
    mems = sorted(names, key=lambda k: -cond[k]["score"])
    items = [(names[k], cond[k]["score"]) for k in mems]
    n_mem = len(items)
    items += [("OpenClaw", cond["openclaw_pro"]["score"]), ("Hermes", cond["hermes_pro"]["score"])]

    fig, ax = plt.subplots(figsize=(3.4, 2.1), dpi=150)
    xs = list(range(len(items)))
    ax.bar(xs, [v for _, v in items], width=0.72, color=pal.ROLE["assistant"], lw=0, zorder=2)
    for x, (_, v) in zip(xs, items):
        ax.text(x, v + 0.012, f"{v:.2f}", ha="center", va="bottom", fontsize=6.3, color=pal.INK)
    # the no-booking floor is the only level drawn; it is the same for every condition
    ax.plot([-0.6, len(items) - 0.4], [B["floor"]] * 2, ls="--", lw=0.8, color=pal.CONTROL, zorder=1, clip_on=False)
    ax.text(len(items) - 0.25, B["floor"], f"floor\n{B['floor']:.2f}", ha="left", va="center", fontsize=6.0,
            color=pal.MID, linespacing=0.95, clip_on=False)
    ax.axvline(n_mem - 0.5, ymax=0.97, lw=0.6, color=pal.RULE, zorder=0)
    ax.text((n_mem - 1) / 2, 0.77, "memory systems (shared harness)", ha="center", va="center", fontsize=6.3, color=pal.MID)
    ax.text(n_mem + 0.5, 0.77, "agents as is", ha="center", va="center", fontsize=6.3, color=pal.MID)
    ax.set_xticks(xs)
    ax.set_xticklabels([n for n, _ in items], rotation=40, ha="right", rotation_mode="anchor", fontsize=6.6)
    ax.set_xlim(-0.6, len(items) - 0.4)
    ax.set_ylim(0, 0.8)
    ax.set_yticks([0, 0.2, 0.4, 0.6, 0.8])
    ax.set_ylabel("WMR")
    ax.yaxis.grid(True)
    ax.xaxis.grid(False)
    ax.tick_params(axis="x", length=0)
    ax.tick_params(axis="y", length=0, colors=pal.MID)
    fig.subplots_adjust(left=0.13, right=0.86, bottom=0.27, top=0.98)
    out = FIG_DIR / "fig_harness.pdf"
    fig.savefig(out, bbox_inches="tight", pad_inches=0.05)
    fig.savefig(PREVIEW / "fig_harness_preview.png", dpi=150, bbox_inches="tight", pad_inches=0.05)
    plt.close(fig)
    print(f"wrote {out}")


if __name__ == "__main__":
    fig_drivers()
    fig_supp_checks()
    fig_behavior()
    fig_overall()
    fig_uus()
    fig_harness()
    print("done.")
