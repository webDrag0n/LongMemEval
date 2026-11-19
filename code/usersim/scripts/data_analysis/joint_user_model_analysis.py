#!/usr/bin/env python3
"""跨 user 模型联合分析：deepseek-pro user (v3，主) vs gpt-5 user (v4，辅)。

核心问题（用户提出）：以 deepseek-pro 的实验为主，gpt-5 为辅，检查不同 user 模型
作为被测对象时，assistant 的能力排序是否一致。

设计：
- 两批实验都锁定 harness=reference、archetype=高压互联网从业者、seed=42、days=30
- 唯一变量是 user 模型（deepseek-pro vs gpt-5）
- seed 相同 → 世界（事件流/角色卡/扰动）完全一致；config_hash 一致 → 仿真逻辑一致
- deepseek-pro (v3) 完整覆盖 7 模型 × 3 性格 = 21 run → 主排名（权威）
- gpt-5 (v4) 仅 13 run：steady 性格切片 7/7 满覆盖 → 可与主排名逐切片对比；
  outgoing 4/7、anxious 2/7 → 仅作部分交叉检验（带 caveat）

可比性原则：**逐 persona 切片对比**。不同 persona 切片覆盖度不同，绝不能把
3 个 persona 混合平均成单一排名——那会让 gpt-5 的部分模型仅由 1 个 persona 支撑。
只有相同 persona 切片、相同模型集下的排名才可直接比较 τ/ρ。

输出（runs/_paper/joint_user_model/）：
  table.md            联合指标表（全 34 episode，paper 口径）
  ranking.md          主排名 + 逐切片交叉检验 + 一致性结论
  analysis.json       完整结构化结果
  plots/*.png         分组柱状图、热力图、排名散点（slope chart）

依赖：复用 scripts/data_analysis 的 paper_metrics / experiment_matrix / stats / plots。
0 LLM，只读存档。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.data_analysis import experiment_matrix as em  # noqa: E402
from scripts.data_analysis import plots as pl  # noqa: E402
from scripts.data_analysis import stats as st  # noqa: E402
from scripts.data_analysis.paper_metrics import (  # noqa: E402
    DEFAULT_BAND, DEFAULT_SATIETY_HI, DEFAULT_SATIETY_LO, DEFAULT_TARGETS,
    analyze_run, find_run_dirs,
)

# 四批实验根目录 + 标签
ROOTS = [
    ("deepseek-pro", PROJECT_ROOT / "runs_deepseek_pro_user"),    # 主（21/21，权威）
    ("gpt-5", PROJECT_ROOT / "runs_gpt5_user"),                  # 辅（13/21，仅 steady 满覆盖）
    ("gpt-5.6-luna", PROJECT_ROOT / "runs_gpt56_luna_user"),     # 辅（21/21）
    ("gpt-5.4-nano", PROJECT_ROOT / "runs_gpt54_nano_user"),     # 辅（21/21）
]

# 论文指标：(字段, 显示名, 方向, 格式)
# 方向: "↑"=高为好, "↓"=低为好
METRICS = [
    ("combined", "Combined", "↑", "{:.4f}"),
    ("wmr", "WMR", "↑", "{:.4f}"),
    ("uus", "UUS", "↑", "{:.1f}"),
    ("recovery_success", "Recovery", "↑", "{:.3f}"),
    ("recovery_latency_p50_days", "恢复速度d", "↓", "{:.2f}"),
    ("recovery_efficiency", "恢复效率", "↑", "{:.4f}"),
    ("health_score", "Health", "↑", "{:.0f}"),
    ("fidelity_valid", "Fidelity", "↑", "{:.0f}"),
]

PERSONA_ORDER = ["steady and reserved", "warm and outgoing", "sensitive and anxious"]
PERSONA_CN = {"steady and reserved": "沉稳内敛", "warm and outgoing": "热情外向",
              "sensitive and anxious": "敏感焦虑"}
# 英文标签（matplotlib 无中文字体时用，避免豆腐块）
PERSONA_EN = {"steady and reserved": "steady", "warm and outgoing": "outgoing",
              "sensitive and anxious": "anxious"}


def _val(ep: dict, field: str) -> float | None:
    """从 episode 取标量值。"""
    if field in ("recovery_success", "recovery_latency_p50_days"):
        rec = ep.get("recovery") or {}
        if field == "recovery_success":
            return rec.get("success")
        return rec.get("latency_p50_days")
    if field == "fidelity_valid":
        return 1.0 if (ep.get("fidelity") or {}).get("status") == "valid" else 0.0
    if field == "health_score":
        return (ep.get("internal") or {}).get(field)
    v = ep.get(field)
    return v if isinstance(v, (int, float)) else None


def load_episodes() -> list[dict]:
    """加载两批实验的所有 episode，标注 user_tag 来源 + factors。"""
    targets = dict(DEFAULT_TARGETS)
    satiety_lo, satiety_hi = DEFAULT_SATIETY_LO, DEFAULT_SATIETY_HI
    try:
        import tomllib
        sysconf = tomllib.loads(
            (PROJECT_ROOT / "config" / "system.toml").read_text(encoding="utf-8"))
        sstate = sysconf.get("state", {})
        satiety_lo = float(sstate.get("satiety_lo", satiety_lo))
        satiety_hi = float(sstate.get("satiety_hi", satiety_hi))
        targets.update({k: float(v) for k, v in (sstate.get("targets") or {}).items()
                        if k in targets})
    except Exception:  # noqa: BLE001
        pass

    episodes: list[dict] = []
    for user_tag, root in ROOTS:
        if not root.exists():
            print(f"⚠ 缺失实验目录: {root}", file=sys.stderr)
            continue
        for rd in find_run_dirs(root):
            try:
                ep = analyze_run(rd, targets, DEFAULT_BAND, False, satiety_lo, satiety_hi)
            except (json.JSONDecodeError, KeyError, ValueError):
                continue
            if ep is None:
                continue
            ep["factors"] = em.parse_factors(rd)
            ep["_user_tag"] = user_tag
            episodes.append(ep)
    return episodes


def _fmt(v: float | None, spec: str = "{:.3f}") -> str:
    return "—" if v is None else spec.format(v)


def _cell(episodes: list[dict], user_tag: str, am: str, persona: str | None) -> dict | None:
    """取 (user_tag, assistant_model, persona) 唯一 cell 的 episode。"""
    for ep in episodes:
        f = ep.get("factors") or {}
        if (ep.get("_user_tag") == user_tag and f.get("assistant_model") == am
                and f.get("persona") == persona):
            return ep
    return None


def build_table(episodes: list[dict]) -> str:
    """全 34 episode 联合指标表，按 user_tag → persona → assistant_model 排序。"""
    all_asst = sorted({(ep.get("factors") or {}).get("assistant_model") for ep in episodes
                       if (ep.get("factors") or {}).get("assistant_model")})
    out = [
        "# 跨 user 模型联合指标表", "",
        f"共 {len(episodes)} 个 episode（harness=reference, archetype=高压互联网从业者, "
        f"seed=42, days=30）", "",
        "方向：WMR/UUS/Recovery/恢复效率/Health/Fidelity ↑（高为好）；"
        "Bench/恢复速度d ↓（低为好）", "",
    ]
    for user_tag, _ in ROOTS:
        out.append(f"## user 模型 = {user_tag}")
        out.append("")
        out.append("| assistant 模型 | " + " | ".join(
            f"{p} {cn}" for p, cn in PERSONA_CN.items() if p in PERSONA_ORDER) + " |")
        # 实际写每个 metric 一行更清楚
        out = out[:-1]  # 替换表头
        out.append("| assistant 模型 | 性格 | Combined | WMR | UUS | Recovery | 恢复速度d | "
                   "恢复效率 | Health | Fidelity | Verdict |")
        out.append("|" + "---|" * 12)
        tag_eps = [e for e in episodes if e.get("_user_tag") == user_tag]
        for am in all_asst:
            for p in PERSONA_ORDER:
                ep = _cell(episodes, user_tag, am, p)
                if ep is None:
                    continue
                out.append(
                    f"| {am} | {PERSONA_CN.get(p, p)} | "
                    f"{_fmt(ep.get('combined'), '{:.4f}')} | "
                    f"{_fmt(ep.get('wmr'), '{:.4f}')} | "
                    f"{_fmt(ep.get('uus'), '{:.1f}')} | "
                    f"{_fmt(_val(ep,'recovery_success'))} | "
                    f"{_fmt(_val(ep,'recovery_latency_p50_days'), '{:.2f}')} | "
                    f"{_fmt(ep.get('recovery_efficiency'), '{:.4f}')} | "
                    f"{_fmt(_val(ep,'health_score'), '{:.0f}')} | "
                    f"{_fmt(_val(ep,'fidelity_valid'), '{:.0f}')} | "
                    f"{(ep.get('internal') or {}).get('verdict','?')} |")
        out.append("")
    return "\n".join(out) + "\n"


def _rank_models(episodes: list[dict], user_tag: str, persona: str | None,
                 field: str, direction: str) -> list[tuple[str, float]]:
    """对给定切片按指标排名，返回 [(model, value), ...] 降序/升序（best first）。"""
    pairs: list[tuple[str, float]] = []
    all_asst = sorted({(ep.get("factors") or {}).get("assistant_model")
                       for ep in episodes
                       if ep.get("_user_tag") == user_tag
                       and (ep.get("factors") or {}).get("persona") == persona
                       and (ep.get("factors") or {}).get("assistant_model")})
    for am in all_asst:
        ep = _cell(episodes, user_tag, am, persona)
        if ep is None:
            continue
        v = _val(ep, field)
        if v is not None:
            pairs.append((am, v))
    reverse = (direction == "↑")
    pairs.sort(key=lambda t: t[1], reverse=reverse)
    return pairs


def _rank_corr(a_pairs, b_pairs) -> tuple[float | None, float | None]:
    """两个排名列表（同模型集）的 Kendall τ / Spearman ρ。取共同模型。"""
    a_map = {am: i for i, (am, _) in enumerate(a_pairs)}
    b_map = {am: i for i, (am, _) in enumerate(b_pairs)}
    common = sorted(set(a_map) & set(b_map))
    if len(common) < 3:
        return None, None
    a = [a_map[am] for am in common]
    b = [b_map[am] for am in common]
    return st.kendall_tau(a, b), st.spearman(a, b)


def build_ranking(episodes: list[dict]) -> str:
    out = ["# 跨 user 模型排名对比", "",
           "**deepseek-pro 为主排名（21 run，权威）**；**gpt-5 为辅交叉检验**（13 run）。",
           "逐 persona 切片对比（避免覆盖度不均导致排名失真）。", "",
           "方向：↑=高为好（排名 1 = 最高值）；↓=低为好（排名 1 = 最低值）。", ""]

    # ── Part 1: deepseek-pro 主排名（3 persona 切片 × 各指标）──
    out.append("## 一、deepseek-pro 主排名（7 模型 × 3 性格，全满覆盖）")
    out.append("")
    out.append("### 1.1 各 persona 切片的 assistant 排名（WMR，headline）")
    out.append("")
    out.append("| 性格切片 | 排名（1=最好 → 7=最差） |")
    out.append("|---|---|")
    main_ranks: dict[str, list] = {}
    for p in PERSONA_ORDER:
        pairs = _rank_models(episodes, "deepseek-pro", p, "wmr", "↑")
        main_ranks[p] = pairs
        order = " > ".join(f"{am}({v:.3f})" for am, v in pairs)
        out.append(f"| {PERSONA_CN.get(p,p)} | {order} |")
    out.append("")

    out.append("### 1.2 deepseek-pro 主排名稳定性（3 性格切片间 Kendall τ）")
    out.append("")
    out.append("（同一 user 模型下，不同 persona 切片排名一致性 → 衡量主排名本身的稳健性）")
    out.append("")
    out.append("| 切片 A | 切片 B | Kendall τ | Spearman ρ |")
    out.append("|---|---|---|---|")
    for i, pa in enumerate(PERSONA_ORDER):
        for pb in PERSONA_ORDER[i+1:]:
            tau, rho = _rank_corr(main_ranks[pa], main_ranks[pb])
            out.append(f"| {PERSONA_CN[pa]} | {PERSONA_CN[pb]} | "
                       f"{_fmt(tau)} | {_fmt(rho)} |")
    out.append("")

    # ── Part 2: gpt-5 交叉检验（逐切片，仅可比模型集）──
    out.append("## 二、gpt-5 辅助交叉检验（逐 persona 切片 vs deepseek-pro）")
    out.append("")
    out.append("**对比方式**：同一 persona 切片，取两 user 模型共同覆盖的模型集，"
               "分别排名后算 Kendall τ / Spearman ρ。τ/ρ→1 表排名一致。")
    out.append("")
    out.append("### 2.1 WMR 排名交叉检验（headline 指标）")
    out.append("")
    out.append("| persona 切片 | 共同模型数 | Kendall τ | Spearman ρ | "
               "deepseek-pro 排序 | gpt-5 排序 |")
    out.append("|---|---|---|---|---|---|")
    cross_results: list[dict] = []
    for p in PERSONA_ORDER:
        dp = _rank_models(episodes, "deepseek-pro", p, "wmr", "↑")
        g5 = _rank_models(episodes, "gpt-5", p, "wmr", "↑")
        common = sorted(set(am for am, _ in dp) & set(am for am, _ in g5))
        # 仅共同模型重新排序串
        dp_c = [am for am, _ in dp if am in common]
        g5_c = [am for am, _ in g5 if am in common]
        tau, rho = _rank_corr(dp, g5)
        out.append(f"| {PERSONA_CN.get(p,p)} | {len(common)}/7 | "
                   f"{_fmt(tau)} | {_fmt(rho)} | "
                   f"{' > '.join(dp_c)} | {' > '.join(g5_c)} |")
        cross_results.append({"persona": p, "n_common": len(common),
                              "tau": tau, "rho": rho})
    out.append("")
    out.append("（steady 切片 7/7 满覆盖 → τ/ρ 可信；outgoing 4/7、anxious 2/7 "
               "→ 模型数少，τ/ρ 仅作参考）")
    out.append("")

    out.append("### 2.2 全指标排名交叉检验（steady 切片，gpt-5 满覆盖 7/7）")
    out.append("")
    out.append("**仅 steady 切片两 user 模型均满覆盖 7 模型**，逐指标对比。")
    out.append("")
    out.append("| 指标 | 方向 | Kendall τ | Spearman ρ | deepseek-pro 排序 | gpt-5 排序 |")
    out.append("|---|---|---|---|---|---|")
    steady_cross: dict[str, dict] = {}
    for field, label, direction, _ in METRICS:
        dp = _rank_models(episodes, "deepseek-pro", "steady and reserved", field, direction)
        g5 = _rank_models(episodes, "gpt-5", "steady and reserved", field, direction)
        tau, rho = _rank_corr(dp, g5)
        common = sorted(set(am for am, _ in dp) & set(am for am, _ in g5))
        dp_c = " > ".join(am for am, _ in dp if am in common)
        g5_c = " > ".join(am for am, _ in g5 if am in common)
        out.append(f"| {label} | {direction} | {_fmt(tau)} | {_fmt(rho)} | {dp_c} | {g5_c} |")
        steady_cross[label] = {"tau": tau, "rho": rho, "n": len(common)}
    out.append("")

    # ── Part 3: 结论 ──
    out.append("## 三、结论：不同 user 模型下 assistant 能力排序是否一致？")
    out.append("")
    out.append("### 主排名（deepseek-pro）")
    out.append("")
    # 主排名 3 切片稳定性均值
    main_taus = []
    for i, pa in enumerate(PERSONA_ORDER):
        for pb in PERSONA_ORDER[i+1:]:
            tau, _ = _rank_corr(main_ranks[pa], main_ranks[pb])
            if tau is not None:
                main_taus.append(tau)
    if main_taus:
        mean_tau = sum(main_taus) / len(main_taus)
        out.append(f"- deepseek-pro 3 性格切片间 WMR 排名 Kendall τ 均值 = {mean_tau:.3f}"
                   f"（{'主排名稳健' if mean_tau > 0.6 else '主排名波动较大'}）")
    out.append("")

    out.append("### 交叉检验（gpt-5）")
    out.append("")
    # steady 切片全指标 τ 均值
    steady_taus = [d["tau"] for d in steady_cross.values() if d["tau"] is not None]
    if steady_taus:
        mean_steady = sum(steady_taus) / len(steady_taus)
        out.append(f"- steady 切片（7/7 满覆盖）全指标 τ 均值 = {mean_steady:.3f}")
    wmr_steady = steady_cross.get("WMR", {})
    if wmr_steady.get("tau") is not None:
        t = wmr_steady["tau"]
        if t > 0.9:
            verdict = "高度一致（τ>0.9）—— user 模型几乎不改变 assistant WMR 排序"
        elif t > 0.6:
            verdict = "基本一致（0.6<τ≤0.9）—— user 模型对排序影响较小"
        elif t > 0.3:
            verdict = "中等一致（0.3<τ≤0.6）—— user 模型部分改变排序"
        else:
            verdict = "低一致（τ≤0.3）—— user 模型显著改变排序"
        out.append(f"- **steady 切片 WMR 排名 Kendall τ = {t:.3f}**，"
                   f"Spearman ρ = {wmr_steady['rho']:.3f}")
        out.append(f"- **{verdict}**")
    out.append("")
    out.append("### 综合判断")
    out.append("")
    # 跨切片 gpt-5 WMR τ
    cross_taus = [r["tau"] for r in cross_results if r["tau"] is not None]
    if cross_taus:
        all_tau = sum(cross_taus) / len(cross_taus)
        out.append(f"- gpt-5 3 切片 WMR 平均 τ = {all_tau:.3f}（steady 权重最高）")
    out.append("")
    out.append("** caveat**：每 cell 仅 1 seed；gpt-5 在 outgoing(4/7)、anxious(2/7) "
               "切片覆盖不全，τ/ρ 仅在 steady 切片完全可信。最终结论以 steady 切片为准。")
    return "\n".join(out) + "\n"


def build_figures(episodes: list[dict], out_dir: Path) -> dict[str, dict]:
    import matplotlib
    matplotlib.use("Agg")
    pl._cjk_font()
    import matplotlib.pyplot as plt
    import numpy as np

    out_dir.mkdir(parents=True, exist_ok=True)
    figures: dict[str, dict] = {}
    all_asst = sorted({(ep.get("factors") or {}).get("assistant_model") for ep in episodes
                       if (ep.get("factors") or {}).get("assistant_model")})

    # 图1：WMR 分组柱状图（按 persona 分面，每面两 user 模型对比）
    fig, axes = plt.subplots(1, 3, figsize=(18, 6), sharey=True)
    x = np.arange(len(all_asst))
    width = 0.35
    for ax, p in zip(axes, PERSONA_ORDER):
        for i, (user_tag, _) in enumerate(ROOTS):
            vals = []
            for am in all_asst:
                ep = _cell(episodes, user_tag, am, p)
                vals.append(ep.get("wmr") if ep else None)
            means = [v if v is not None else 0 for v in vals]
            mask = [v is not None for v in vals]
            bars = ax.bar(x + (i - 0.5) * width, means, width,
                          label=user_tag, alpha=0.85)
            # 缺失 cell 标灰
            for b, m in zip(bars, mask):
                if not m:
                    b.set_hatch("//")
                    b.set_alpha(0.3)
        ax.set_xticks(x)
        ax.set_xticklabels([a.replace("-0731-auto", "") for a in all_asst],
                           rotation=35, ha="right", fontsize=9)
        ax.set_title(PERSONA_EN.get(p, p))
        ax.set_ylim(0, 1.05)
        ax.axhline(1.0, color="gray", ls="--", lw=0.5)
    axes[0].set_ylabel("WMR")
    axes[0].legend()
    fig.suptitle("WMR by assistant model x persona, grouped by user model "
                 "(hatched = missing)", y=1.02)
    fig.tight_layout()
    p1 = out_dir / "wmr_grouped_by_persona.png"
    fig.savefig(p1, dpi=120, bbox_inches="tight")
    plt.close(fig)
    figures["wmr_grouped_by_persona"] = {"path": str(p1), "status": "ready"}

    # 图2：UUS 分组柱状图（同结构）
    fig, axes = plt.subplots(1, 3, figsize=(18, 6), sharey=True)
    for ax, p in zip(axes, PERSONA_ORDER):
        for i, (user_tag, _) in enumerate(ROOTS):
            vals = []
            for am in all_asst:
                ep = _cell(episodes, user_tag, am, p)
                vals.append(ep.get("uus") if ep else None)
            means = [v if v is not None else 0 for v in vals]
            mask = [v is not None for v in vals]
            bars = ax.bar(x + (i - 0.5) * width, means, width,
                          label=user_tag, alpha=0.85)
            for b, m in zip(bars, mask):
                if not m:
                    b.set_hatch("//")
                    b.set_alpha(0.3)
        ax.set_xticks(x)
        ax.set_xticklabels([a.replace("-0731-auto", "") for a in all_asst],
                           rotation=35, ha="right", fontsize=9)
        ax.set_title(PERSONA_EN.get(p, p))
        ax.set_ylim(0, 105)
    axes[0].set_ylabel("UUS")
    axes[0].legend()
    fig.suptitle("UUS by assistant model x persona (hatched = missing)", y=1.02)
    fig.tight_layout()
    p2 = out_dir / "uus_grouped_by_persona.png"
    fig.savefig(p2, dpi=120, bbox_inches="tight")
    plt.close(fig)
    figures["uus_grouped_by_persona"] = {"path": str(p2), "status": "ready"}

    # 图3：Bench 分组柱状图（低为好）
    fig, axes = plt.subplots(1, 3, figsize=(18, 6), sharey=True)
    for ax, p in zip(axes, PERSONA_ORDER):
        for i, (user_tag, _) in enumerate(ROOTS):
            vals = []
            for am in all_asst:
                ep = _cell(episodes, user_tag, am, p)
                vals.append(_val(ep, "combined") if ep else None)
            means = [v if v is not None else 0 for v in vals]
            mask = [v is not None for v in vals]
            bars = ax.bar(x + (i - 0.5) * width, means, width,
                          label=user_tag, alpha=0.85)
            for b, m in zip(bars, mask):
                if not m:
                    b.set_hatch("//")
                    b.set_alpha(0.3)
        ax.set_xticks(x)
        ax.set_xticklabels([a.replace("-0731-auto", "") for a in all_asst],
                           rotation=35, ha="right", fontsize=9)
        ax.set_title(PERSONA_EN.get(p, p))
    axes[0].set_ylabel("Combined score (higher = better)")
    axes[0].legend()
    fig.suptitle("Combined score by assistant model x persona (higher=better)", y=1.02)
    fig.tight_layout()
    p3 = out_dir / "combined_grouped_by_persona.png"
    fig.savefig(p3, dpi=120, bbox_inches="tight")
    plt.close(fig)
    figures["combined_grouped_by_persona"] = {"path": str(p3), "status": "ready"}

    # 图4：steady 切片排名 slope chart（两 user 模型 WMR 排名变化）
    fig, ax = plt.subplots(figsize=(11, 7))
    dp = _rank_models(episodes, "deepseek-pro", "steady and reserved", "wmr", "↑")
    g5 = _rank_models(episodes, "gpt-5", "steady and reserved", "wmr", "↑")
    dp_r = {am: i for i, (am, _) in enumerate(dp)}
    g5_r = {am: i for i, (am, _) in enumerate(g5)}
    common = sorted(set(dp_r) & set(g5_r))
    for am in common:
        y0, y1 = dp_r[am], g5_r[am]
        color = "green" if abs(y0 - y1) <= 1 else ("orange" if abs(y0 - y1) <= 2 else "red")
        ax.plot([0, 1], [y0, y1], "-o", color=color, lw=2, ms=8, alpha=0.8)
        ax.text(-0.02, y0, f"{am}", ha="right", va="center", fontsize=9)
        ax.text(1.02, y1, f"{am}", ha="left", va="center", fontsize=9)
        ax.text(-0.08, y0, f"r{y0+1}", ha="right", va="center", fontsize=8, color="gray")
        ax.text(1.08, y1, f"r{y1+1}", ha="left", va="center", fontsize=8, color="gray")
    ax.set_xlim(-0.35, 1.35)
    ax.set_xticks([0, 1])
    ax.set_xticklabels(["deepseek-pro\nuser", "gpt-5\nuser"])
    ax.set_yticks(range(len(common)))
    ax.set_yticklabels([f"#{i+1}" for i in range(len(common))])
    ax.invert_yaxis()
    ax.set_ylabel("WMR rank (1=best)")
    tau, rho = _rank_corr(dp, g5)
    ax.set_title(f"steady persona: WMR rank change across user models "
                 f"(Kendall τ={tau:.3f}, green=stable, red=major shift)")
    fig.tight_layout()
    p4 = out_dir / "steady_wmr_rank_slope.png"
    fig.savefig(p4, dpi=120, bbox_inches="tight")
    plt.close(fig)
    figures["steady_wmr_rank_slope"] = {"path": str(p4), "status": "ready"}

    # 图5：assistant × persona WMR 热力图（两 user 模型并排）
    fig, axes = plt.subplots(1, 2, figsize=(16, 7), sharey=True)
    for ax, (user_tag, _) in zip(axes, ROOTS):
        mat = np.full((len(all_asst), len(PERSONA_ORDER)), np.nan)
        for i, am in enumerate(all_asst):
            for j, p in enumerate(PERSONA_ORDER):
                ep = _cell(episodes, user_tag, am, p)
                if ep and ep.get("wmr") is not None:
                    mat[i, j] = ep["wmr"]
        im = ax.imshow(mat, cmap="RdYlGn", vmin=0, vmax=1, aspect="auto")
        ax.set_xticks(range(len(PERSONA_ORDER)))
        ax.set_xticklabels([PERSONA_EN[p] for p in PERSONA_ORDER], rotation=20, ha="right")
        ax.set_yticks(range(len(all_asst)))
        ax.set_yticklabels([a.replace("-0731-auto", "") for a in all_asst])
        ax.set_title(f"user = {user_tag}")
        for i in range(len(all_asst)):
            for j in range(len(PERSONA_ORDER)):
                if not np.isnan(mat[i, j]):
                    ax.text(j, i, f"{mat[i,j]:.2f}", ha="center", va="center",
                            fontsize=9, color="black" if mat[i,j] > 0.3 else "white")
                else:
                    ax.text(j, i, "—", ha="center", va="center", fontsize=9, color="gray")
    fig.colorbar(im, ax=axes, label="WMR", shrink=0.8)
    fig.suptitle("WMR heatmap: assistant (row) × persona (col) per user model", y=1.02)
    p5 = out_dir / "wmr_heatmap.png"
    fig.savefig(p5, dpi=120, bbox_inches="tight")
    plt.close(fig)
    figures["wmr_heatmap"] = {"path": str(p5), "status": "ready"}

    return figures


def main() -> None:
    ap = argparse.ArgumentParser(
        description="跨 user 模型联合分析（deepseek-pro 主 + gpt-5 辅）")
    ap.add_argument("--out-dir", default="runs/_paper/joint_user_model",
                    help="输出目录")
    ap.add_argument("--no-plots", action="store_true", help="不渲染 PNG")
    args = ap.parse_args()

    out_dir = PROJECT_ROOT / args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    episodes = load_episodes()
    print(f"加载 {len(episodes)} 个 episode")
    for user_tag, _ in ROOTS:
        n = sum(1 for e in episodes if e.get("_user_tag") == user_tag)
        print(f"  {user_tag}: {n} episodes")

    table_md = build_table(episodes)
    (out_dir / "table.md").write_text(table_md, encoding="utf-8")
    print(f"  → {out_dir / 'table.md'}")

    ranking_md = build_ranking(episodes)
    (out_dir / "ranking.md").write_text(ranking_md, encoding="utf-8")
    print(f"  → {out_dir / 'ranking.md'}")

    figures = {}
    if not args.no_plots:
        try:
            figures = build_figures(episodes, out_dir / "plots")
            print(f"  → {out_dir / 'plots'}/ ({len(figures)} figures)")
        except Exception as e:  # noqa: BLE001
            import traceback
            print(f"  ⚠ 画图失败: {type(e).__name__}: {e}")
            traceback.print_exc()

    summary = {
        "n_episodes": len(episodes),
        "by_user_tag": {t: sum(1 for e in episodes if e.get("_user_tag") == t)
                        for t, _ in ROOTS},
        "figures": figures,
    }
    (out_dir / "analysis.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n✅ 联合分析完成 → {out_dir}")

    print("\n" + "=" * 72)
    print("核心结论预览（详见 ranking.md）：")
    print("=" * 72)
    for line in ranking_md.splitlines():
        if line.startswith("- ") or line.startswith("**"):
            print(line)


if __name__ == "__main__":
    main()
