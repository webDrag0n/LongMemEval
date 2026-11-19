#!/usr/bin/env python3
"""steady 切片核心对比：deepseek-pro user vs gpt-5 user。

唯一两 user 模型均满覆盖 7/7 模型的 persona 切片 → 干净对照实验。
固定 harness=reference, archetype=programmer, seed=42, days=30, persona=steady。
唯一变量 = user 模型。seed 相同 → 世界完全一致（事件流/角色卡/扰动相同）。

输出（runs/_paper/joint_user_model/steady_slice/）：
  report.md           完整对比报告
  plots/*.png         排名 slope 图、逐指标散点、分组柱状图
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.data_analysis import stats as st  # noqa: E402
from scripts.data_analysis.paper_metrics import (  # noqa: E402
    DEFAULT_BAND, DEFAULT_SATIETY_HI, DEFAULT_SATIETY_LO, DEFAULT_TARGETS,
    analyze_run,
)

ROOTS = [("deepseek-pro", "runs_deepseek_pro_user", "pro", "v3"),
         ("gpt-5", "runs_gpt5_user", "gpt5", "v4")]
PERSONA = "steady and reserved"
MODELS = ["deepseek-v4-pro", "deepseek-v4-flash", "claude-opus-4.8", "gpt-5",
          "gpt-5.6-luna", "gpt-5.6-terra", "gpt-5.4-nano"]

# (field, label, direction, fmt, desc)
METRICS = [
    ("combined", "Combined", "high", "{:.4f}", "综合分(max(0,(0.5·WMR+0.5·Recovery_dev−0.52)×1.2)，论文主评分)"),
    ("wmr", "WMR", "high", "{:.4f}", "窗口带内比例（headline 控制质量）"),
    ("uus", "UUS", "high", "{:.1f}", "用户理解一致率（assistant 预测命中 user 作答）"),
    ("recovery_success", "Recovery", "high", "{:.3f}", "扰动后恢复成功率"),
    ("recovery_latency_p50_days", "RecSpd", "low", "{:.2f}", "恢复中位延迟（天）"),
    ("recovery_efficiency", "RecEff", "high", "{:.4f}", "恢复效率（成功率/总对话轮）"),
    ("health_score", "Health", "high", "{:.0f}", "健康分（扣分制，高为好）"),
    ("fidelity_valid", "Fidelity", "high", "{:.0f}", "仿真保真（1=valid）"),
]


def _val(ep, field):
    if field in ("recovery_success", "recovery_latency_p50_days"):
        rec = ep.get("recovery") or {}
        return rec.get("success") if field == "recovery_success" else rec.get("latency_p50_days")
    if field == "fidelity_valid":
        return 1.0 if (ep.get("fidelity") or {}).get("status") == "valid" else 0.0
    if field == "health_score":
        return (ep.get("internal") or {}).get(field)
    v = ep.get(field)
    return v if isinstance(v, (int, float)) else None


def load() -> dict[str, dict[str, dict]]:
    eps: dict[str, dict[str, dict]] = {}
    for ut, root, utok, ver in ROOTS:
        eps[ut] = {}
        for m in MODELS:
            rid = f"{m}_reference_steady_programmer_{utok}_s42_d30_{ver}"
            rd = PROJECT_ROOT / root / rid
            if not (rd / "report.json").exists():
                continue
            ep = analyze_run(rd, dict(DEFAULT_TARGETS), DEFAULT_BAND, False,
                             DEFAULT_SATIETY_LO, DEFAULT_SATIETY_HI)
            eps[ut][m] = ep
    return eps


def _rank(eps, field, direction):
    out = {}
    for ut in ("deepseek-pro", "gpt-5"):
        pairs = []
        for m in MODELS:
            if m in eps[ut]:
                v = _val(eps[ut][m], field)
                if v is not None:
                    pairs.append((m, v))
        pairs.sort(key=lambda t: t[1], reverse=(direction == "high"))
        out[ut] = pairs
    return out


def _rank_pos(pairs):
    return {m: i for i, (m, _) in enumerate(pairs)}


def _fs(x):
    return f"{x:.3f}" if x is not None else "—"


def build_report(eps) -> str:
    out = ["# steady 切片核心对比",
           "",
           "**唯一两 user 模型均满覆盖 7/7 模型的 persona 切片 → 干净对照实验。**",
           "",
           "固定：harness=reference, archetype=programmer, seed=42, days=30, "
           "persona=steady and reserved。",
           "唯一变量 = user 模型（deepseek-pro vs gpt-5）。",
           "seed=42 → 世界（事件流/角色卡/扰动）完全一致；config_hash 一致 → "
           "仿真逻辑一致。",
           "",
           "方向：↑=高为好（排名 1=最高）；↓=低为好（排名 1=最低，即扣分最少）。",
           "τ/ρ→1 = 两 user 模型下排名一致；→0 或负 = 排序被打乱。",
           ""]

    # ── 1. 数据总览表 ──
    out.append("## 一、数据总览（逐模型 × 逐指标）")
    out.append("")
    for ut, _, _, _ in ROOTS:
        out.append(f"### user 模型 = {ut}")
        out.append("")
        header = "| 模型 | " + " | ".join(
            f"{lbl}" for _, lbl, _, _, _ in METRICS) + " | Verdict |"
        out.append(header)
        out.append("|" + "---|" * (len(METRICS) + 1))
        for m in MODELS:
            if m not in eps[ut]:
                continue
            ep = eps[ut][m]
            cells = []
            for field, _, _, fmt, _ in METRICS:
                v = _val(ep, field)
                cells.append("—" if v is None else fmt.format(v))
            verd = (ep.get("internal") or {}).get("verdict", "?")
            out.append(f"| {m} | " + " | ".join(cells) + f" | {verd} |")
        out.append("")

    # ── 2. 排名对比 + 一致性 ──
    out.append("## 二、排名一致性（核心）")
    out.append("")
    out.append("| 指标 | 方向 | 有效模型 | Kendall τ | Spearman ρ | "
               "deepseek-pro 排序 | gpt-5 排序 |")
    out.append("|---|---|---|---|---|---|---|")
    summary = {}
    for field, label, direction, _, _ in METRICS:
        r = _rank(eps, field, direction)
        dp, g5 = r["deepseek-pro"], r["gpt-5"]
        ndp, ng5 = len(dp), len(g5)
        common = sorted(set(m for m, _ in dp) & set(m for m, _ in g5))
        if len(common) < 3:
            out.append(f"| {label} | {direction} | dp={ndp},g5={ng5} | "
                       f"（共同 <3，跳过） | | "
                       f"{' > '.join(m for m,_ in dp)} | {' > '.join(m for m,_ in g5)} |")
            continue
        dp_r, g5_r = _rank_pos(dp), _rank_pos(g5)
        a = [dp_r[m] for m in common]
        b = [g5_r[m] for m in common]
        tau = st.kendall_tau(a, b)
        rho = st.spearman(a, b)
        out.append(f"| {label} | {direction} | {len(common)}/7 | {_fs(tau)} | "
                   f"{_fs(rho)} | {' > '.join(m for m,_ in dp)} | "
                   f"{' > '.join(m for m,_ in g5)} |")
        summary[label] = {"tau": tau, "rho": rho, "dp": dp, "g5": g5,
                           "n_common": len(common)}
    out.append("")

    # ── 3. WMR 逐模型排名变化 ──
    out.append("## 三、WMR 逐模型排名变化（deepseek-pro → gpt-5）")
    out.append("")
    wmr = summary.get("WMR", {})
    dp, g5 = wmr.get("dp", []), wmr.get("g5", [])
    dp_r, g5_r = _rank_pos(dp), _rank_pos(g5)
    out.append("| 模型 | dp 排名 | dp WMR | g5 排名 | g5 WMR | 排名变化 | ΔWMR |")
    out.append("|---|---|---|---|---|---|---|")
    rows_for_plot = []
    for m in MODELS:
        if m not in dp_r or m not in g5_r:
            continue
        dr = dp_r[m] + 1
        gr = g5_r[m] + 1
        dv = next(v for mm, v in dp if mm == m)
        gv = next(v for mm, v in g5 if mm == m)
        delta = dr - gr  # 负=上升，正=下降
        arrow = "↑" if delta < 0 else ("↓" if delta > 0 else "→")
        chg = f"{delta:+d} {arrow}" if delta != 0 else "0 →"
        out.append(f"| {m} | {dr} | {dv:.4f} | {gr} | {gv:.4f} | {chg} | "
                   f"{gv-dv:+.4f} |")
        rows_for_plot.append({"model": m, "dp_rank": dr, "g5_rank": gr,
                               "dp_wmr": dv, "g5_wmr": gv})
    out.append("")

    # ── 4. 结论 ──
    out.append("## 四、结论")
    out.append("")
    # WMR τ
    wmr_tau = wmr.get("tau")
    wmr_rho = wmr.get("rho")
    out.append("### 排名一致性（WMR，headline）")
    out.append("")
    if wmr_tau is not None:
        if wmr_tau > 0.9:
            v = "高度一致（τ>0.9）——换 user 模型几乎不改 assistant 排序"
        elif wmr_tau > 0.6:
            v = "基本一致（0.6<τ≤0.9）——换 user 模型对排序影响较小"
        elif wmr_tau > 0.3:
            v = "中等一致（0.3<τ≤0.6）——换 user 模型部分改变排序"
        else:
            v = "低一致（τ≤0.3）——换 user 模型显著改变排序"
        out.append(f"- WMR Kendall τ = **{wmr_tau:.3f}**，Spearman ρ = {wmr_rho:.3f}")
        out.append(f"- **{v}**")
    out.append("")

    # 全指标 τ 均值
    taus = [d["tau"] for d in summary.values() if d.get("tau") is not None]
    rhos = [d["rho"] for d in summary.values() if d.get("rho") is not None]
    if taus:
        out.append("### 全指标一致性")
        out.append("")
        out.append(f"- 8 指标中 {len(taus)} 个可算 τ，均值 τ = "
                   f"{sum(taus)/len(taus):.3f}，均值 ρ = {sum(rhos)/len(rhos):.3f}")
        # 哪些指标一致 / 不一致
        high = [lbl for lbl, d in summary.items()
                if d.get("tau") is not None and d["tau"] > 0.6]
        low = [lbl for lbl, d in summary.items()
               if d.get("tau") is not None and d["tau"] <= 0.3]
        if high:
            out.append(f"- **一致（τ>0.6）**：{', '.join(high)}")
        if low:
            out.append(f"- **不一致（τ≤0.3）**：{', '.join(low)}（换 user 模型后该指标排序打乱）")
    out.append("")

    # 稳定 / 翻转的模型
    out.append("### 模型排名稳定性")
    out.append("")
    stable = [r for r in rows_for_plot if abs(r["dp_rank"] - r["g5_rank"]) <= 1]
    flipped = [r for r in rows_for_plot if abs(r["dp_rank"] - r["g5_rank"]) >= 2]
    out.append(f"- **排名稳定（变化 ≤1 位）**："
               + ", ".join(f"{r['model']}(#{r['dp_rank']}→#{r['g5_rank']})"
                            for r in stable) if stable else "- (无)")
    out.append(f"- **排名翻转（变化 ≥2 位）**："
               + ", ".join(f"{r['model']}(#{r['dp_rank']}→#{r['g5_rank']})"
                            for r in flipped) if flipped else "- (无)")
    out.append("")

    # headline 综合判断
    out.append("### 综合判断")
    out.append("")
    out.append(f"在 steady 切片（7/7 满覆盖、世界一致、唯一变量 user 模型）下：")
    out.append("")
    if wmr_tau is not None:
        if wmr_tau > 0.6:
            out.append(f"1. **assistant 的 WMR 能力排序在两 user 模型间基本一致**（τ={wmr_tau:.3f}），"
                       "说明排序主要由 assistant 自身能力决定，对 user 模型鲁棒。")
        else:
            out.append(f"1. **assistant 的 WMR 能力排序受 user 模型影响较大**（τ={wmr_tau:.3f}），"
                       "排序并非 user 模型无关。")
    if flipped:
        names = ", ".join(r["model"] for r in flipped)
        out.append(f"2. 排名翻转 ≥2 位的模型：{names} —— "
                   "这些模型的能力评估对 user 模型敏感。")
    out.append(f"3. ** caveat**：每 cell 仅 1 seed（seed=42），"
               "τ/ρ 衡量的是排序形状一致性而非统计显著性；"
               "如需更强结论需多 seed 重复。")
    return "\n".join(out) + "\n"


def build_plots(eps, out_dir: Path) -> dict:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    out_dir.mkdir(parents=True, exist_ok=True)
    figures: dict[str, dict] = {}

    # ── 图1：WMR 排名 slope chart ──
    wmr = _rank(eps, "wmr", "high")
    dp, g5 = wmr["deepseek-pro"], wmr["gpt-5"]
    dp_r, g5_r = _rank_pos(dp), _rank_pos(g5)
    common = sorted(set(dp_r) & set(g5_r))
    fig, ax = plt.subplots(figsize=(12, 7))
    for m in common:
        y0, y1 = dp_r[m], g5_r[m]
        color = "green" if abs(y0 - y1) <= 1 else ("orange" if abs(y0 - y1) == 2 else "red")
        ax.plot([0, 1], [y0, y1], "-o", color=color, lw=2.2, ms=9, alpha=0.85)
        ax.text(-0.02, y0, f"{m}", ha="right", va="center", fontsize=10)
        ax.text(1.02, y1, f"{m}", ha="left", va="center", fontsize=10)
        ax.text(-0.09, y0, f"#{y0+1}", ha="right", va="center", fontsize=9, color="gray")
        ax.text(1.09, y1, f"#{y1+1}", ha="left", va="center", fontsize=9, color="gray")
    ax.set_xlim(-0.4, 1.4)
    ax.set_xticks([0, 1])
    ax.set_xticklabels(["deepseek-pro\nuser", "gpt-5\nuser"], fontsize=11)
    ax.set_yticks(range(len(common)))
    ax.set_yticklabels([f"#{i+1}" for i in range(len(common))])
    ax.invert_yaxis()
    ax.set_ylabel("WMR rank (1 = best)", fontsize=11)
    tau, rho = st.kendall_tau([dp_r[m] for m in common], [g5_r[m] for m in common]), \
               st.spearman([dp_r[m] for m in common], [g5_r[m] for m in common])
    ax.set_title(f"steady persona: WMR rank across user models\n"
                 f"Kendall tau={tau:.3f}, Spearman rho={rho:.3f}  "
                 f"(green=stable, orange=2-rank shift, red=>=3)",
                 fontsize=11)
    fig.tight_layout()
    p1 = out_dir / "steady_wmr_rank_slope.png"
    fig.savefig(p1, dpi=130, bbox_inches="tight")
    plt.close(fig)
    figures["steady_wmr_rank_slope"] = {"path": str(p1), "status": "ready"}

    # ── 图2：逐指标 τ/ρ 柱状图 ──
    taus, rhos, labels = [], [], []
    for field, label, direction, _, _ in METRICS:
        r = _rank(eps, field, direction)
        dp, g5 = r["deepseek-pro"], r["gpt-5"]
        common = sorted(set(m for m, _ in dp) & set(m for m, _ in g5))
        if len(common) < 3:
            taus.append(0); rhos.append(0); labels.append(f"{label}*")
            continue
        dp_r, g5_r = _rank_pos(dp), _rank_pos(g5)
        a = [dp_r[m] for m in common]; b = [g5_r[m] for m in common]
        taus.append(st.kendall_tau(a, b) or 0)
        rhos.append(st.spearman(a, b) or 0)
        labels.append(label)
    x = np.arange(len(labels))
    w = 0.35
    fig, ax = plt.subplots(figsize=(12, 6))
    ax.bar(x - w/2, taus, w, label="Kendall tau", color="steelblue")
    ax.bar(x + w/2, rhos, w, label="Spearman rho", color="coral")
    ax.axhline(0.6, color="green", ls="--", lw=1, alpha=0.7, label="tau=0.6 (basically consistent)")
    ax.axhline(0.3, color="red", ls="--", lw=1, alpha=0.7, label="tau=0.3 (low consistency)")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=20, ha="right")
    ax.set_ylabel("Rank correlation (1 = identical ranking)")
    ax.set_ylim(-0.2, 1.05)
    ax.set_title("steady persona: rank consistency per metric (deepseek-pro vs gpt-5 user)\n"
                 "* = too few common models to compute")
    ax.legend(loc="lower right", fontsize=9)
    fig.tight_layout()
    p2 = out_dir / "steady_metric_consistency.png"
    fig.savefig(p2, dpi=130, bbox_inches="tight")
    plt.close(fig)
    figures["steady_metric_consistency"] = {"path": str(p2), "status": "ready"}

    # ── 图3：WMR 分组柱状图（两 user 模型逐模型对比）──
    fig, ax = plt.subplots(figsize=(12, 6))
    x = np.arange(len(MODELS))
    w = 0.35
    dp_vals = [eps["deepseek-pro"].get(m, {}).get("wmr", 0) or 0 for m in MODELS]
    g5_vals = [eps["gpt-5"].get(m, {}).get("wmr", 0) or 0 for m in MODELS]
    ax.bar(x - w/2, dp_vals, w, label="deepseek-pro user", color="steelblue", alpha=0.85)
    ax.bar(x + w/2, g5_vals, w, label="gpt-5 user", color="coral", alpha=0.85)
    ax.set_xticks(x)
    ax.set_xticklabels([m.replace("-0731-auto", "") for m in MODELS], rotation=30, ha="right")
    ax.set_ylabel("WMR")
    ax.set_ylim(0, 1.05)
    ax.axhline(1.0, color="gray", ls="--", lw=0.5)
    ax.set_title("steady persona: WMR by assistant model, grouped by user model")
    ax.legend()
    fig.tight_layout()
    p3 = out_dir / "steady_wmr_grouped_bar.png"
    fig.savefig(p3, dpi=130, bbox_inches="tight")
    plt.close(fig)
    figures["steady_wmr_grouped_bar"] = {"path": str(p3), "status": "ready"}

    # ── 图4：UUS 分组柱状图 ──
    fig, ax = plt.subplots(figsize=(12, 6))
    dp_vals = [eps["deepseek-pro"].get(m, {}).get("uus", 0) or 0 for m in MODELS]
    g5_vals = [eps["gpt-5"].get(m, {}).get("uus", 0) or 0 for m in MODELS]
    ax.bar(x - w/2, dp_vals, w, label="deepseek-pro user", color="steelblue", alpha=0.85)
    ax.bar(x + w/2, g5_vals, w, label="gpt-5 user", color="coral", alpha=0.85)
    ax.set_xticks(x)
    ax.set_xticklabels([m.replace("-0731-auto", "") for m in MODELS], rotation=30, ha="right")
    ax.set_ylabel("UUS")
    ax.set_ylim(0, 105)
    ax.set_title("steady persona: UUS by assistant model, grouped by user model")
    ax.legend()
    fig.tight_layout()
    p4 = out_dir / "steady_uus_grouped_bar.png"
    fig.savefig(p4, dpi=130, bbox_inches="tight")
    plt.close(fig)
    figures["steady_uus_grouped_bar"] = {"path": str(p4), "status": "ready"}

    return figures


def main():
    out_dir = PROJECT_ROOT / "runs" / "_paper" / "joint_user_model" / "steady_slice"
    out_dir.mkdir(parents=True, exist_ok=True)

    eps = load()
    print(f"加载 steady 切片：deepseek-pro={len(eps['deepseek-pro'])}/7, "
          f"gpt-5={len(eps['gpt-5'])}/7")

    report = build_report(eps)
    (out_dir / "report.md").write_text(report, encoding="utf-8")
    print(f"  → {out_dir / 'report.md'}")

    figures = build_plots(eps, out_dir / "plots")
    print(f"  → {out_dir / 'plots'}/ ({len(figures)} figures)")

    print("\n" + "=" * 72)
    print("核心结论预览：")
    print("=" * 72)
    for line in report.splitlines():
        if line.startswith("- ") and ("τ" in line or "一致" in line or "翻转" in line
                                       or "稳定" in line):
            print(line)
        elif line.startswith(("1.", "2.", "3.")):
            print(line)


if __name__ == "__main__":
    main()
