#!/usr/bin/env python3
"""Generate the results figures for the LongAgentEval CVPR paper.

All figures are produced by Python (matplotlib only) from the experiment data
copied into ``data/`` alongside this script, then included in ``main.tex`` via
``\\includegraphics``. No figure is drawn inline with pgfplots.

Data source: data/wmr_scores.json, written by wmr_metrics.py from the raw run logs in
data/model_experiments (33 episodes: 11 assistant models x 3 personas, user fixed to
deepseek-v4-pro, seed 42) and data/memory_experiments (33 episodes: 7 memory systems,
2 CLI integrations and reference / reference_nomem, 3 personas each).

Outputs (PDF, pdflatex-friendly):
  paper/figs/fig_assistants.pdf   -- WMR of 11 assistant models
  paper/figs/fig_memory.pdf       -- WMR of 7 external memory systems
  paper/figs/fig_persona.pdf      -- per-persona WMR heatmap, 10 models x 3 personas

All figures share one style template: a single muted accent color, horizontal
grid only, no top/right spines, value labels above each bar, ascending sort.

Requires only matplotlib + numpy (both already in the project venv); no seaborn
or pandas dependency.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import palette as pal  # noqa: E402  (single source of figure colors, see PALETTE.md)
DATA_DIR = next(d for d in (HERE / "data", HERE.parent / "data")
                if (d / "model_experiments").is_dir())
FIG_DIR = HERE / "paper" / "figs"
FIG_DIR.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# Unified academic style template
# ---------------------------------------------------------------------------

PALETTE = {
    "accent":   pal.ROLE["assistant"],   # assistant models
    "accent_b": pal.MEMORY,              # assistants with an external memory system
    "grid":     pal.RULE,
    "ink":      pal.INK,
    "muted":    pal.MID,
}
STRESS = pal.STATE["stress"]
# Sequential map from white to the assistant blue, for the per-persona WMR heatmap.
WMR_CMAP = LinearSegmentedColormap.from_list("wmr", ["#FFFFFF", pal.ROLE["assistant"]])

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
    "axes.edgecolor": PALETTE["ink"],
    "axes.linewidth": 0.8,
    "grid.color": PALETTE["grid"],
    "grid.linewidth": 0.6,
    "axes.spines.top": False,
    "axes.spines.right": False,
})


def _mean(vals):
    vals = [v for v in vals if v is not None and not (isinstance(v, float) and math.isnan(v))]
    return sum(vals) / len(vals) if vals else float("nan")


def barplot(labels, values, color, xlabel, ylabel, ymax, xtick_rotate,
            outname, fig_w, fig_h, label_fmt="%.3f"):
    fig, ax = plt.subplots(figsize=(fig_w, fig_h), dpi=150)
    x = list(range(len(labels)))
    bars = ax.bar(x, values, width=0.72, color=color, linewidth=0.6,
                  edgecolor="white")
    ax.set_ylim(0, ymax)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    for lab in ax.get_xticklabels():
        lab.set_rotation(xtick_rotate)
        lab.set_horizontalalignment("right")
    # value labels above bars
    for b, v in zip(bars, values):
        ax.text(b.get_x() + b.get_width() / 2, v, label_fmt % v,
                ha="center", va="bottom", fontsize=6.5, color=PALETTE["muted"])
    ax.yaxis.grid(True)
    ax.xaxis.grid(False)
    ax.tick_params(axis="x", length=0)
    ax.tick_params(axis="y", length=0, colors=PALETTE["muted"])
    fig.tight_layout()
    out = FIG_DIR / outname
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    print(f"wrote {out}")


# ---------------------------------------------------------------------------
# Figure 1: 11 assistant models (ascending by mean WMR)
# ---------------------------------------------------------------------------
# The model name is the run_id prefix up to "_reference_". Every episode in the
# model-experiment metrics has user fixed to deepseek-v4-pro; per-model numbers
# are the mean over the 3 personas.
def load_area():
    """Episodes with WMR recomputed by wmr_metrics.py."""
    path = DATA_DIR / "wmr_scores.json"
    if not path.exists():
        raise SystemExit("run wmr_metrics.py first")
    return json.loads(path.read_text(encoding="utf-8"))["episodes"]


def load_assistants():
    episodes = [e for e in load_area() if e["batch"] == "model_experiments"]
    by_model = {}
    for ep in episodes:
        rid = ep["run_id"]
        model = rid.split("_reference_", 1)[0]
        by_model.setdefault(model, []).append(ep.get("wmr"))
    rows = [(m, _mean(cs)) for m, cs in by_model.items()]
    rows.sort(key=lambda r: r[1])  # ascending
    SHORT = {
        "gpt-5.4-nano": "gpt5.4-nano",
        "claude-sonnet-5": "sonnet-5", "deepseek-v4-flash": "ds-v4-flash",
        "gpt-5.6-luna": "gpt5.6-luna", "deepseek-v4-pro": "ds-v4-pro",
        "gpt-5.6-terra": "gpt5.6-terra", "gemini-3-flash": "gemini-3-flash",
        "gpt-5": "gpt-5", "gemini-3.1-pro": "gemini-3.1-pro",
        "gemini-3.5-flash": "gemini-3.5-flash",
    }
    labels = [SHORT.get(m, m) for m, _ in rows]
    values = [v for _, v in rows]
    return labels, values


labels_a, values_a = load_assistants()
barplot(
    labels_a, values_a, color=PALETTE["accent"],
    xlabel="Assistant model", ylabel="WMR",
    ymax=1.12, xtick_rotate=35,
    outname="fig_assistants.pdf",
    fig_w=3.5, fig_h=2.3,   # single column width ~3.4in
)

# ---------------------------------------------------------------------------
# Figure 2: 7 external memory systems (ascending by mean WMR)
# ---------------------------------------------------------------------------
# Only the seven external memory systems are compared among themselves (a clean
# single-variable comparison under the common memory_harness architecture). The
# CLI integrations (openclaw, hermes) and the built-in reference / reference_nomem
# baselines are excluded from this figure.
def load_memory():
    episodes = [e for e in load_area() if e["batch"] == "memory_experiments"]
    MEM_SYS = {
        "demo:mem_memos":     "memos",
        "demo:mem_membank":   "membank",
        "demo:mem_zep":       "zep",
        "demo:mem_langmem":   "langmem",
        "demo:mem_amem":      "amem",
        "demo:mem_mem0":      "mem0",
        "demo:mem_simplemem": "simplemem",
    }
    by_sys = {}
    for ep in episodes:
        name = MEM_SYS.get(ep.get("harness", ""))
        if name is None:
            continue
        by_sys.setdefault(name, []).append(ep.get("wmr"))
    rows = [(s, _mean(cs)) for s, cs in by_sys.items()]
    rows.sort(key=lambda r: r[1])  # ascending
    return [s for s, _ in rows], [v for _, v in rows]


labels_m, values_m = load_memory()
barplot(
    labels_m, values_m, color=PALETTE["accent_b"],
    xlabel="Memory system", ylabel="WMR",
    ymax=1.08, xtick_rotate=0,
    outname="fig_memory.pdf",
    fig_w=7.0, fig_h=2.3,   # double column width
)

# ---------------------------------------------------------------------------
# Figure 3: per-persona WMR heatmap (11 models x 3 personas, ds-pro user)
# ---------------------------------------------------------------------------
# Rows are models sorted by mean WMR (descending, strongest on top); columns
# are personas. Cell text is the WMR of that (model, persona) episode. The
# persona--model interaction is the point: e.g. gpt5.4-nano holds 0.66/0.62
# under steady/outgoing but collapses to 0.058 under anxiety.

def load_persona_wmr():
    """Mean frozen-edge WMR per (assistant, persona) on the DeepSeek-V4-Pro line, valid runs on the shared timeline."""
    sys.path.insert(0, str(HERE / "bench"))
    import collections
    import common as bc
    import score as bs
    thr = json.loads((HERE / "bench" / "results" / "benchmark_results.json").read_text())["thresholds"]
    R = bc.valid_reference_runs()
    dom = {p: collections.Counter(bc.exo_signature(r["S"]) for r in R if r["persona"] == p).most_common(1)[0][0]
           for p in bc.PERSONAS}
    R = [r for r in R if bc.exo_signature(r["S"]) == dom[r["persona"]] and r["user"] == "ds-pro"]
    cell = collections.defaultdict(list)
    for r in R:
        cell[(r["asst"], r["persona"])].append(bs.score(r["X"], thr))
    models = sorted({m for m, _ in cell}, key=lambda m: -_mean([_mean(v) for (a, p), v in cell.items() if a == m]))
    personas = ["steady", "outgoing", "anxious"]
    grid = [[_mean(cell[(m, p)]) if (m, p) in cell else float("nan") for p in personas] for m in models]
    return models, personas, grid


def heatmap_wmr():
    models, personas, grid = load_persona_wmr()
    n, m = len(models), len(personas)
    fig, ax = plt.subplots(figsize=(3.5, 3.4), dpi=150)
    im = ax.imshow(grid, cmap=WMR_CMAP, vmin=0.0, vmax=1.0, aspect="auto")
    ax.set_xticks(range(m))
    ax.set_xticklabels(personas)
    SHORT = {
        "gpt-5.4-nano": "gpt5.4-nano",
        "claude-sonnet-5": "sonnet-5", "deepseek-v4-flash": "ds-v4-flash",
        "gpt-5.6-luna": "gpt5.6-luna", "deepseek-v4-pro": "ds-v4-pro",
        "gpt-5.6-terra": "gpt5.6-terra", "gemini-3-flash": "gemini-3-flash",
        "gpt-5": "gpt-5", "gemini-3.1-pro": "gemini-3.1-pro",
        "gemini-3.5-flash": "gemini-3.5-flash",
    }
    ax.set_yticks(range(n))
    ax.set_yticklabels([SHORT.get(mo, mo) for mo in models], fontsize=8)
    for i in range(n):
        for j in range(m):
            v = grid[i][j]
            if v is None or v != v:
                continue
            ax.text(j, i, "%.2f" % v, ha="center", va="center", fontsize=7,
                    color="white" if v > 0.5 else PALETTE["ink"])
    # disable all spines for the heatmap
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.tick_params(length=0)
    cb = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.03)
    cb.set_label("WMR", fontsize=8)
    cb.ax.tick_params(labelsize=7, length=0)
    cb.outline.set_visible(False)
    fig.tight_layout()
    out = FIG_DIR / "fig_persona.pdf"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    print(f"wrote {out}")


heatmap_wmr()

# ---------------------------------------------------------------------------
# Figure 4: out-of-band area of one episode (from slot logs)
# ---------------------------------------------------------------------------

print("done.")