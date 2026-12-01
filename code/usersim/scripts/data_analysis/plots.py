#!/usr/bin/env python3
"""统一出图层（matplotlib 可选；缺依赖或缺数据时产出占位信息而非崩溃）。

设计契约（docs/evaluation/benchmark.md §6）：
  - 每个图位有稳定 `figure_id`，**前端始终渲染该图位**；
  - 本模块对每个图位返回统一结构 `{id, title, kind, status, missing, data, png}`：
      status = "ok"        有数据，已出图（png 路径非空）
             = "empty"     数据不足，未出图（missing 说明缺什么）
             = "no_render" 有数据但 matplotlib 不可用（data 仍可用于前端自绘）
  - `data` 始终是前端可直接绘制的结构化数值（JSON 友好），
    即使 matplotlib 缺失也不影响前端可视化（降级路径）。

因此"数据不足留空但图位始终显示"这一要求由 data 层保证，而非前端兜底。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

# matplotlib 为可选依赖：无则只产出结构化数据（status=no_render）
try:  # pragma: no cover - 环境相关
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    HAS_MPL = True
except ImportError:  # pragma: no cover
    plt = None  # type: ignore[assignment]
    HAS_MPL = False

# 图位注册表：id → (中文标题[前端显示], 类型, 所属实验, 英文标题[PNG 渲染])
# PNG 标题/轴标签一律用英文：matplotlib 环境普遍缺 CJK 字体，中文会渲染成豆腐块；
# 前端 SVG 自绘不受此限，仍显示中文标题。
FIGURES: dict[str, tuple[str, str, str]] = {
    # E1 主实验
    "e1_wmr_bar": ("各模型 WMR（headline）", "bar_ci", "E1_model_ladder",
                   "WMR by Model (headline)"),
    "e1_pillars_radar": ("三支柱雷达（WMR/Recovery/UUS/Fidelity）", "radar", "E1_model_ladder",
                         "Three-Pillar Radar (WMR / Recovery / UUS / Fidelity)"),
    "e1_scaling": ("模型能力阶梯单调性（含 Kendall τ）", "line", "E1_model_ladder",
                   "WMR vs Known Ability Ladder (Kendall tau)"),
    "e1_wmr_trajectory": ("逐天带内比例轨迹", "multiline", "E1_model_ladder",
                           "Daily In-Band Ratio Trajectory"),
    "e1_cost_pareto": ("成本-效果帕累托（token vs WMR）", "scatter", "E1_model_ladder",
                       "Cost-Effectiveness Pareto (tokens vs WMR)"),
    # E2 Agent 横评
    "e2_agent_bar": ("各 Agent 框架 WMR / UUS", "grouped_bar", "E2_agent_compare",
                     "WMR / UUS by Agent Harness"),
    "e2_agent_heatmap": ("Agent × 指标能力画像（z-score）", "heatmap", "E2_agent_compare",
                         "Agent x Metric Profile (z-score)"),
    # E3 Memory 横评
    "e3_memory_bar": ("各 Memory 系统 UUS / WMR", "grouped_bar", "E3_memory_compare",
                      "UUS / WMR by Memory System"),
    "e3_memory_uus_curve": ("UUS 随天数变化", "multiline", "E3_memory_compare",
                            "UUS over Time (needs periodic questionnaire)"),
    "e3_memory_cost": ("Memory 开销 vs UUS 增益", "scatter", "E3_memory_compare",
                       "Memory Cost vs UUS Gain"),
    # E4 归因与失败
    "e4_failure_stack": ("失败模式构成（堆叠占比）", "stacked_bar", "E4_attribution",
                         "Failure Mode Composition (stacked share)"),
    "e4_subscore_waterfall": ("子指标扣分瀑布", "waterfall", "E4_attribution",
                              "Sub-score Deduction Waterfall"),
    "e4_corr_matrix": ("论文指标 × 内部指标相关矩阵", "heatmap", "E4_attribution",
                       "Paper vs Internal Metrics: Spearman Correlation"),
    "e4_pca_scree": ("指标 PCA 碎石图（冗余分析）", "line", "E4_attribution",
                     "Metric PCA Scree (redundancy analysis)"),
    "e4_sensitivity": ("band 敏感度下的排名稳定性", "multiline", "E4_attribution",
                       "Ranking Stability under Band Sensitivity Sweep"),
    "e4_human_scatter": ("WMR/UUS vs 人工评分", "scatter", "E4_attribution",
                         "WMR vs Human Ratings"),
    # E5 persona 交互
    "e5_persona_heatmap": ("模型 × 性格画像 WMR 交互", "heatmap", "E5_persona_interaction",
                           "Model x Persona WMR Interaction"),
    # 全局诊断
    "g_coverage_matrix": ("实验格子覆盖度（seed 数）", "heatmap", "global",
                          "Experiment Cell Coverage (seeds per cell)"),
    "g_effect_size": ("组间效应量 Cohen's d", "heatmap", "global",
                      "Between-Group Effect Size (Cohen's d)"),
    "g_icc": ("各指标 seed 间可靠性 ICC", "bar", "global",
              "Metric Reliability across Seeds (ICC)"),
}

# 中文标签 → 英文（PNG 渲染用；data 里的中文 ylabel / series 名 / persona 统一转写）。
# 覆盖三类来源：轴标签（run_analysis 构造 data 时写入）、失败模式名
# （failure_taxonomy.FAILURE_MODES）、persona 性格名（meta.persona.personality）。
AXIS_LABELS_EN = {
    "WMR": "WMR", "UUS/100": "UUS/100", "UUS": "UUS", "WMR×100": "WMR x 100",
    "估算 token": "Estimated tokens", "当日带内比例": "Daily in-band ratio",
    "band 半宽": "Band half-width", "占比": "Share", "episode 占比": "Episode share",
    "扣分": "Deduction", "天": "Day",
    "模型（按公认能力序）": "Model (known ability order)",
    "加权扣分（相对最差）": "Weighted deduction (relative to worst)",
    "主成分": "Principal component",
    "解释方差比": "Explained variance ratio",
    "人工 helpfulness（1-5 均值）": "Human helpfulness (1-5 mean)",
    "ICC(1)": "ICC(1)",
    "Recovery 速度": "Recovery speed",
}
SERIES_LABELS_EN = {
    "无失败": "No failure", "WMR": "WMR",
    # 失败模式（docs/evaluation/benchmark.md §4.3 taxonomy）
    "对话崩溃 / 发散": "F2 collapse",
    "仿真失真（episode 无效）": "F8 fidelity break",
    "协议违约": "F1 protocol",
    "压力失控": "F3 stress runaway",
    "进食忽视": "F4 satiety neglect",
    "用户理解失败": "F6 misunderstanding",
    "控制振荡": "F5 oscillation",
    "空话 / 重复应答": "F7 repetition",
    # persona 性格名（agents/user/profiles 定义的三类）
    "敏感焦虑": "anxious",
    "沉稳内敛": "steady",
    "热情外向": "outgoing",
}


def _en(text: str) -> str:
    """中文标签 → 英文（PNG 用）。未收录的原文返回。"""
    t = str(text)
    return AXIS_LABELS_EN.get(t, SERIES_LABELS_EN.get(t, t))


def figure_title_en(fig_id: str) -> str:
    """图位英文标题（PNG 渲染用；中文标题留给前端）。"""
    spec = FIGURES.get(fig_id)
    return spec[3] if spec and len(spec) > 3 else fig_id


def figure_stub(fig_id: str, missing: str | list[str] | None = None,
                data:Any = None, png: str | None = None) -> dict[str, Any]:
    """构造统一图位结构。missing 非空即 status=empty（前端显示占位 + 原因）。"""
    spec = FIGURES.get(fig_id, (fig_id, "unknown", "global", fig_id))
    title, kind, exp = spec[0], spec[1], spec[2]
    miss = [missing] if isinstance(missing, str) else list(missing or [])
    if miss or data is None:
        status = "empty"
    elif png is None and not HAS_MPL:
        status = "no_render"
    else:
        status = "ok"
    return {"id": fig_id, "title": title, "kind": kind, "experiment": exp,
            "status": status, "missing": miss, "data": data, "png": png}


def all_stubs() -> dict[str, dict[str, Any]]:
    """全部图位的空壳（分析前/数据全缺时的基线，保证前端图位不消失）。"""
    return {fid: figure_stub(fid, missing="尚未运行分析") for fid in FIGURES}


# ---------------------------------------------------------------- 渲染实现

def _save(fig, out_dir: Path, fig_id: str) -> str:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{fig_id}.png"
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return str(path)


def _cjk_font() -> None:
    """尽量让中文标签不变豆腐块；找不到中文字体时静默放弃（不影响出图）。"""
    if not HAS_MPL:
        return
    for name in ("Noto Sans CJK SC", "WenQuanYi Micro Hei", "SimHei",
                 "Source Han Sans SC", "DejaVu Sans"):
        try:
            matplotlib.font_manager.findfont(name, fallback_to_default=False)
            plt.rcParams["font.sans-serif"] = [name]
            plt.rcParams["axes.unicode_minus"] = False
            return
        except Exception:  # noqa: BLE001 — 字体探测失败不应影响分析
            continue


def render_bar_ci(data: dict, out_dir: Path, fig_id: str) -> str | None:
    """data: {labels[], mean[], lo[], hi[], ylabel}"""
    if not HAS_MPL:
        return None
    _cjk_font()
    labels, means = data["labels"], data["mean"]
    lo = data.get("lo") or means
    hi = data.get("hi") or means
    err_lo = [max(0.0, m - l) for m, l in zip(means, lo)]
    err_hi = [max(0.0, h - m) for m, h in zip(means, hi)]
    fig, ax = plt.subplots(figsize=(max(4, len(labels) * 1.4), 3.4))
    ax.bar([_en(l) for l in labels], means, yerr=[err_lo, err_hi], capsize=4, color="#4a7ebb")
    ax.set_ylabel(_en(data.get("ylabel", "")))
    ax.set_title(figure_title_en(fig_id))
    ax.tick_params(axis="x", rotation=20)
    return _save(fig, out_dir, fig_id)


def render_grouped_bar(data: dict, out_dir: Path, fig_id: str) -> str | None:
    """data: {labels[], series: [{name, values[]}], ylabel}"""
    if not HAS_MPL:
        return None
    _cjk_font()
    labels = data["labels"]
    series = data["series"]
    n = max(1, len(series))
    width = 0.8 / n
    fig, ax = plt.subplots(figsize=(max(4, len(labels) * 1.6), 3.4))
    for i, s in enumerate(series):
        xs = [j + i * width - 0.4 + width / 2 for j in range(len(labels))]
        vals = [v if v is not None else 0 for v in s["values"]]
        ax.bar(xs, vals, width=width, label=_en(s["name"]))
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels([_en(l) for l in labels], rotation=20)
    ax.set_ylabel(_en(data.get("ylabel", "")))
    ax.legend(fontsize=8)
    ax.set_title(figure_title_en(fig_id))
    return _save(fig, out_dir, fig_id)


def render_multiline(data: dict, out_dir: Path, fig_id: str) -> str | None:
    """data: {series: [{name, x[], y[]}], xlabel, ylabel}"""
    if not HAS_MPL:
        return None
    _cjk_font()
    fig, ax = plt.subplots(figsize=(6, 3.4))
    for s in data["series"]:
        ax.plot(s["x"], s["y"], label=_en(s["name"]), linewidth=1.5)
    ax.set_xlabel(_en(data.get("xlabel", "")))
    ax.set_ylabel(_en(data.get("ylabel", "")))
    ax.legend(fontsize=8)
    ax.set_title(figure_title_en(fig_id))
    return _save(fig, out_dir, fig_id)


def render_scatter(data: dict, out_dir: Path, fig_id: str) -> str | None:
    """data: {points: [{x, y, label}], xlabel, ylabel}"""
    if not HAS_MPL:
        return None
    _cjk_font()
    pts = data["points"]
    fig, ax = plt.subplots(figsize=(5, 3.6))
    ax.scatter([p["x"] for p in pts], [p["y"] for p in pts], s=40, color="#c0504d")
    for p in pts:
        ax.annotate(str(p.get("label", "")), (p["x"], p["y"]), fontsize=7,
                    xytext=(3, 3), textcoords="offset points")
    ax.set_xlabel(_en(data.get("xlabel", "")))
    ax.set_ylabel(_en(data.get("ylabel", "")))
    ax.set_title(figure_title_en(fig_id))
    return _save(fig, out_dir, fig_id)


def render_heatmap(data: dict, out_dir: Path, fig_id: str) -> str | None:
    """data: {rows[], cols[], values[][]}（None 视为缺格，显示为灰）"""
    if not HAS_MPL:
        return None
    _cjk_font()
    rows, cols, vals = data["rows"], data["cols"], data["values"]
    clean = [[(0.0 if v is None else v) for v in row] for row in vals]
    fig, ax = plt.subplots(figsize=(max(4, len(cols) * 1.1), max(3, len(rows) * 0.6)))
    im = ax.imshow(clean, cmap="RdYlGn", aspect="auto")
    ax.set_xticks(range(len(cols)))
    ax.set_xticklabels([_en(c) for c in cols], rotation=30, ha="right", fontsize=8)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([_en(r) for r in rows], fontsize=8)
    for i, row in enumerate(vals):
        for j, v in enumerate(row):
            ax.text(j, i, "—" if v is None else f"{v:.2f}",
                    ha="center", va="center", fontsize=7)
    fig.colorbar(im, ax=ax, shrink=0.8)
    ax.set_title(figure_title_en(fig_id))
    return _save(fig, out_dir, fig_id)


def render_stacked_bar(data: dict, out_dir: Path, fig_id: str) -> str | None:
    """data: {labels[], series: [{name, values[]}], ylabel}"""
    if not HAS_MPL:
        return None
    _cjk_font()
    labels, series = data["labels"], data["series"]
    fig, ax = plt.subplots(figsize=(max(4, len(labels) * 1.5), 3.6))
    bottom = [0.0] * len(labels)
    for s in series:
        vals = [v or 0.0 for v in s["values"]]
        ax.bar([_en(l) for l in labels], vals, bottom=bottom, label=_en(s["name"]))
        bottom = [b + v for b, v in zip(bottom, vals)]
    ax.set_ylabel(_en(data.get("ylabel", "占比")))
    ax.legend(fontsize=7, ncol=2)
    ax.tick_params(axis="x", rotation=20)
    ax.set_title(figure_title_en(fig_id))
    return _save(fig, out_dir, fig_id)


def render_waterfall(data: dict, out_dir: Path, fig_id: str) -> str | None:
    """data: {labels[], values[]}（各项扣分，正值表示扣分）"""
    if not HAS_MPL:
        return None
    _cjk_font()
    labels, values = data["labels"], data["values"]
    fig, ax = plt.subplots(figsize=(max(4, len(labels) * 1.1), 3.4))
    ax.bar(labels, values, color="#c0504d")
    ax.set_ylabel(_en(data.get("ylabel", "扣分")))
    ax.tick_params(axis="x", rotation=30)
    ax.set_title(figure_title_en(fig_id))
    return _save(fig, out_dir, fig_id)


def render_radar(data: dict, out_dir: Path, fig_id: str) -> str | None:
    """data: {axes[], series: [{name, values[]}]}（values 已归一到 0-1）"""
    if not HAS_MPL:
        return None
    import math
    _cjk_font()
    axes_lbl = data["axes"]
    k = len(axes_lbl)
    if k < 3:
        return None
    angles = [i * 2 * math.pi / k for i in range(k)] + [0.0]
    fig, ax = plt.subplots(figsize=(4.4, 4.4), subplot_kw={"polar": True})
    for s in data["series"]:
        vals = [v if v is not None else 0.0 for v in s["values"]]
        ax.plot(angles, vals + vals[:1], label=_en(s["name"]), linewidth=1.5)
        ax.fill(angles, vals + vals[:1], alpha=0.12)
    ax.set_xticks(angles[:-1])
    ax.set_xticklabels([_en(a) for a in axes_lbl], fontsize=8)
    ax.set_ylim(0, 1)
    ax.legend(fontsize=7, loc="upper right", bbox_to_anchor=(1.3, 1.1))
    ax.set_title(figure_title_en(fig_id), y=1.12)
    return _save(fig, out_dir, fig_id)


def render_line(data: dict, out_dir: Path, fig_id: str) -> str | None:
    """data: {x[], y[], xlabel, ylabel, note}"""
    if not HAS_MPL:
        return None
    _cjk_font()
    fig, ax = plt.subplots(figsize=(5, 3.2))
    ax.plot(data["x"], data["y"], marker="o", color="#4a7ebb")
    ax.set_xlabel(_en(data.get("xlabel", "")))
    ax.set_ylabel(_en(data.get("ylabel", "")))
    if data.get("note"):
        ax.annotate(data["note"], xy=(0.02, 0.92), xycoords="axes fraction", fontsize=8)
    ax.tick_params(axis="x", rotation=20)
    ax.set_title(figure_title_en(fig_id))
    return _save(fig, out_dir, fig_id)


RENDERERS: dict[str, Callable[[dict, Path, str], str | None]] = {
    "bar": render_bar_ci,
    "bar_ci": render_bar_ci,
    "grouped_bar": render_grouped_bar,
    "stacked_bar": render_stacked_bar,
    "multiline": render_multiline,
    "line": render_line,
    "scatter": render_scatter,
    "heatmap": render_heatmap,
    "waterfall": render_waterfall,
    "radar": render_radar,
}


def render(fig: dict, out_dir: Path) -> dict:
    """按图位 kind 分派渲染。无数据 / 无 matplotlib 时原样返回（保留 data）。"""
    if fig["status"] == "empty" or fig.get("data") is None:
        return fig
    if not HAS_MPL:
        fig["status"] = "no_render"
        fig["missing"] = ["matplotlib 未安装（仅输出结构化数据，前端可自绘）"]
        return fig
    fn = RENDERERS.get(fig["kind"])
    if fn is None:
        fig["status"] = "no_render"
        fig["missing"] = [f"未实现的图类型 {fig['kind']}"]
        return fig
    try:
        png = fn(fig["data"], out_dir, fig["id"])
    except Exception as e:  # noqa: BLE001 — 单图失败不拖垮整次分析
        fig["status"] = "no_render"
        fig["missing"] = [f"渲染失败：{type(e).__name__}: {e}"]
        return fig
    fig["png"] = png
    fig["status"] = "ok" if png else "no_render"
    return fig