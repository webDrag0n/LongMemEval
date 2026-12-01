#!/usr/bin/env python3
"""一键论文级分析入口（0 LLM，只读 runs/）。

把四类实验（E1 模型横评 / E2 Agent 横评 / E3 Memory 横评 / E4 归因与失败分析，
外加 E5 persona 交互）的指标计算、统计检验、失败打标与出图串成一条流水线。

核心约定（docs/evaluation/benchmark.md §6）：**所有图位始终出现在输出里**。数据不足的图位
status="empty" 并带 missing 原因，前端据此渲染占位卡——绝不隐藏图位。

用法：
  python scripts/data_analysis/run_analysis.py --runs-root runs --plots
  python scripts/data_analysis/run_analysis.py --band-sweep 0.08,0.10,0.12
  python scripts/data_analysis/run_analysis.py --out runs/_paper/analysis.json

输出：
  runs/_paper/analysis.json        完整结构化结果（含 figures 清单）
  runs/_paper/plots/<fig_id>.png   各图位 PNG（--plots 且 matplotlib 可用时）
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
from scripts.data_analysis import failure_taxonomy as ft  # noqa: E402
from scripts.data_analysis import plots as pl  # noqa: E402
from scripts.data_analysis import stats as st  # noqa: E402
from scripts.data_analysis.paper_metrics import (  # noqa: E402
    DEFAULT_BAND, DEFAULT_SATIETY_HI, DEFAULT_SATIETY_LO, DEFAULT_TARGETS,
    analyze_run, correlation_matrix, find_run_dirs,
)

# 公认能力序（Kendall τ 的参考排名；短名子串匹配，未命中的模型不参与 τ）
KNOWN_ABILITY_ORDER = [
    "stub", "flash", "mini", "air", "turbo", "pro", "plus", "max", "opus", "sonnet",
]

# 三支柱雷达轴（归一到 0-1）
RADAR_AXES = ["WMR", "Recovery", "Recovery 速度", "UUS", "Fidelity"]

# E4 子指标归因用的八项子指标
SUBSCORE_TERMS = ["iae_stress", "stress_out_count", "mean_err_stress",
            "iae_satiety", "max_err_satiety", "mean_err_satiety",
            "daily_std_valence", "daily_std_stress"]

PAPER_METRIC_FIELDS = ["combined", "wmr", "uus", "recovery_success", "recovery_latency_p50_days",
                       "session_mean_rounds", "est_tokens"]


# ---------------------------------------------------------------- 取值辅助

def _get(ep: dict, field: str) -> float | None:
    """统一取指标值（打平嵌套结构，供分组聚合与相关分析复用）。"""
    if field == "wmr":
        return ep.get("wmr")
    if field == "uus":
        return ep.get("uus")
    if field == "recovery_success":
        return (ep.get("recovery") or {}).get("success")
    if field == "recovery_latency_p50_days":
        return (ep.get("recovery") or {}).get("latency_p50_days")
    if field == "recovery_efficiency":
        return ep.get("recovery_efficiency")
    if field == "session_mean_rounds":
        return (ep.get("session") or {}).get("mean_rounds")
    if field == "est_tokens":
        return (ep.get("cost") or {}).get("est_tokens")
    if field == "fidelity_valid":
        return 1.0 if (ep.get("fidelity") or {}).get("status") == "valid" else 0.0
    if field in SUBSCORE_TERMS or field in ("health_score", "ess", "iae"):
        return (ep.get("internal") or {}).get(field)
    return ep.get(field)


def _group_by(episodes: list[dict], field: str) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for ep in episodes:
        key = (ep.get("factors") or {}).get(field)
        out.setdefault(str(key) if key is not None else "未知", []).append(ep)
    return out


def _vals(eps: list[dict], field: str) -> list[float]:
    return [v for v in (_get(e, field) for e in eps) if isinstance(v, (int, float))]


def _ability_rank(label: str) -> int | None:
    """模型短名 → 公认能力序位（子串匹配，取最后命中的档位）。"""
    low = label.lower()
    hit = None
    for i, token in enumerate(KNOWN_ABILITY_ORDER):
        if token in low:
            hit = i
    return hit


# ---------------------------------------------------------------- 分组汇总

def summarize_groups(episodes: list[dict], field: str,
                     n_boot: int = 2000) -> dict[str, Any]:
    """按某因子分组汇总所有论文指标（bootstrap CI + 效应量矩阵）。"""
    groups = _group_by(episodes, field)
    rows: dict[str, Any] = {}
    for g, eps in sorted(groups.items()):
        row: dict[str, Any] = {"n": len(eps),
                               "run_ids": [e["run_id"] for e in eps]}
        for m in PAPER_METRIC_FIELDS + ["recovery_efficiency", "fidelity_valid",
                                        "health_score"]:
            vs = _vals(eps, m)
            row[m] = st.bootstrap_ci(vs, n_boot=n_boot) if vs else {
                "mean": None, "lo": None, "hi": None, "n": 0, "degenerate": True}
        fid = [(e.get("fidelity") or {}).get("status") for e in eps]
        row["fidelity_share"] = {
            s: round(fid.count(s) / len(fid), 3) for s in ("valid", "borderline", "invalid")
        }
        rows[g] = row

    # 两两效应量（仅对 WMR / UUS，n≥2 的组）
    names = sorted(rows)
    pairs = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            ea, eb = groups[a], groups[b]
            entry: dict[str, Any] = {"a": a, "b": b}
            for m in ("wmr", "uus"):
                va, vb = _vals(ea, m), _vals(eb, m)
                entry[m] = {"cohens_d": st.cohens_d(va, vb),
                            "cliffs_delta": st.cliffs_delta(va, vb),
                            "p_mannwhitney": st.mannwhitney_p(va, vb)}
            pairs.append(entry)

    # 指标可靠性 ICC（组间方差占比）
    icc = {}
    for m in ("combined", "wmr", "uus"):
        icc[m] = st.icc1([_vals(eps, m) for eps in groups.values()])

    return {"group_field": field, "groups": rows, "pairs": pairs, "icc": icc}


# ---------------------------------------------------------------- 图位构造

def _bar_ci_data(summary: dict, metric: str, ylabel: str) -> tuple[dict | None, list[str]]:
    rows = summary["groups"]
    items = [(g, r[metric]) for g, r in rows.items()
             if r.get(metric, {}).get("mean") is not None]
    if len(items) < 2:
        return None, [f"可比分组仅 {len(items)} 个（需 ≥2），指标 {metric}"]
    items.sort(key=lambda kv: kv[1]["mean"], reverse=True)
    return ({"labels": [g for g, _ in items],
             "mean": [s["mean"] for _, s in items],
             "lo": [s["lo"] for _, s in items],
             "hi": [s["hi"] for _, s in items],
             "ylabel": ylabel,
             "n": [s["n"] for _, s in items]}, [])


def _grouped_bar_data(summary: dict, metrics: list[tuple[str, str]]) -> tuple[dict | None, list[str]]:
    rows = summary["groups"]
    labels = sorted(rows)
    if len(labels) < 2:
        return None, [f"可比分组仅 {len(labels)} 个（需 ≥2）"]
    series = []
    for m, name in metrics:
        vals = [rows[g].get(m, {}).get("mean") for g in labels]
        if all(v is None for v in vals):
            continue
        series.append({"name": name, "values": vals})
    if not series:
        return None, ["所选指标在全部分组均缺失"]
    return {"labels": labels, "series": series, "ylabel": ""}, []


def _normalize(v: float | None, lo: float, hi: float, invert: bool = False) -> float | None:
    if v is None:
        return None
    if hi <= lo:
        return 0.0
    x = max(0.0, min(1.0, (v - lo) / (hi - lo)))
    return 1.0 - x if invert else x


def build_e1(episodes: list[dict], summary_model: dict) -> dict[str, dict]:
    """E1：固定 harness 横评模型。"""
    figs: dict[str, dict] = {}

    data, miss = _bar_ci_data(summary_model, "wmr", "WMR")
    figs["e1_wmr_bar"] = pl.figure_stub("e1_wmr_bar", miss, data)

    # 三支柱雷达
    rows = summary_model["groups"]
    series = []
    for g, r in sorted(rows.items()):
        vals = [
            _normalize(r["wmr"]["mean"], 0.0, 1.0),
            _normalize(r["recovery_success"]["mean"], 0.0, 1.0),
            _normalize(r["recovery_latency_p50_days"]["mean"], 0.0, 7.0, invert=True),
            _normalize(r["uus"]["mean"], 25.0, 100.0),
            _normalize(r["fidelity_valid"]["mean"], 0.0, 1.0),
        ]
        if any(v is not None for v in vals):
            series.append({"name": g, "values": vals})
    figs["e1_pillars_radar"] = pl.figure_stub(
        "e1_pillars_radar",
        [] if len(series) >= 2 else [f"可比模型仅 {len(series)} 个（需 ≥2）"],
        {"axes": RADAR_AXES, "series": series} if len(series) >= 2 else None)

    # 能力阶梯单调性 + Kendall τ
    pts = [(g, r["wmr"]["mean"], _ability_rank(g)) for g, r in rows.items()
           if r["wmr"]["mean"] is not None]
    ranked = [(g, w, a) for g, w, a in pts if a is not None]
    if len(ranked) >= 3:
        ranked.sort(key=lambda t: t[2])
        tau = st.kendall_tau([t[2] for t in ranked], [t[1] for t in ranked])
        figs["e1_scaling"] = pl.figure_stub("e1_scaling", [], {
            "x": [t[0] for t in ranked], "y": [t[1] for t in ranked],
            "xlabel": "模型（按公认能力序）", "ylabel": "WMR",
            "note": f"Kendall τ = {tau}" if tau is not None else "τ 不可用",
            "kendall_tau": tau})
    else:
        figs["e1_scaling"] = pl.figure_stub(
            "e1_scaling",
            [f"可匹配公认能力序的模型仅 {len(ranked)} 个（需 ≥3 才能算 Kendall τ）"], None)

    # 逐天带内比例轨迹（按模型取各 seed 平均）
    by_model = _group_by(episodes, "assistant_model")
    traj = []
    for g, eps in sorted(by_model.items()):
        series_days = [e.get("daily_in_band") or [] for e in eps]
        series_days = [s for s in series_days if s]
        if not series_days:
            continue
        n_days = min(len(s) for s in series_days)
        if n_days < 2:
            continue
        avg = [sum(s[i] for s in series_days) / len(series_days) for i in range(n_days)]
        traj.append({"name": g, "x": list(range(1, n_days + 1)), "y": [round(v, 4) for v in avg]})
    figs["e1_wmr_trajectory"] = pl.figure_stub(
        "e1_wmr_trajectory",
        [] if traj else ["无逐天带内序列（slots.jsonl 缺失或 episode 不足 2 天）"],
        {"series": traj, "xlabel": "天", "ylabel": "当日带内比例"} if traj else None)

    # 成本-效果帕累托
    pareto = []
    for g, r in sorted(rows.items()):
        tok, wmr = r["est_tokens"]["mean"], r["wmr"]["mean"]
        if tok and wmr is not None:
            pareto.append({"x": round(tok), "y": wmr, "label": g})
    figs["e1_cost_pareto"] = pl.figure_stub(
        "e1_cost_pareto",
        [] if len(pareto) >= 2 else ["成本数据不足（需 ≥2 个分组有 est_tokens 与 WMR）"],
        {"points": pareto, "xlabel": "估算 token", "ylabel": "WMR"} if len(pareto) >= 2 else None)
    return figs


def build_e2(summary_harness: dict, classification: dict) -> dict[str, dict]:
    """E2：固定模型横评 Agent 框架。"""
    figs: dict[str, dict] = {}
    cls = classification.get(em.E2_AGENT) or {}
    base_miss = cls.get("missing") or []

    data, miss = _grouped_bar_data(summary_harness, [("wmr", "WMR"), ("uus", "UUS/100")])
    if data:
        # UUS 量纲 0-100，缩放到 0-1 与 WMR 同轴可读
        for s in data["series"]:
            if s["name"].startswith("UUS"):
                s["values"] = [None if v is None else round(v / 100, 4) for v in s["values"]]
    figs["e2_agent_bar"] = pl.figure_stub("e2_agent_bar", base_miss + miss, data)

    # Agent × 指标 z-score 热力图
    rows = summary_harness["groups"]
    labels = sorted(rows)
    metrics = ["wmr", "uus", "recovery_success", "session_mean_rounds", "fidelity_valid"]
    if len(labels) >= 2:
        raw = [[rows[g].get(m, {}).get("mean") for m in metrics] for g in labels]
        values: list[list[float | None]] = []
        # 按列做 z-score（跨 agent 比较同一指标）
        for i in range(len(labels)):
            values.append([None] * len(metrics))
        for j in range(len(metrics)):
            col = [raw[i][j] for i in range(len(labels)) if raw[i][j] is not None]
            m = st.mean(col)
            sd = st.stdev(col)
            for i in range(len(labels)):
                v = raw[i][j]
                if v is None or m is None:
                    values[i][j] = None
                elif not sd:
                    values[i][j] = 0.0
                else:
                    values[i][j] = round((v - m) / sd, 3)
        figs["e2_agent_heatmap"] = pl.figure_stub("e2_agent_heatmap", base_miss, {
            "rows": labels, "cols": metrics, "values": values})
    else:
        figs["e2_agent_heatmap"] = pl.figure_stub(
            "e2_agent_heatmap", base_miss + [f"harness 分组仅 {len(labels)} 个（需 ≥2）"], None)
    return figs


def build_e3(episodes: list[dict], summary_mem: dict, classification: dict) -> dict[str, dict]:
    """E3：固定模型+Agent 横评 Memory 系统。"""
    figs: dict[str, dict] = {}
    cls = classification.get(em.E3_MEMORY) or {}
    base_miss = cls.get("missing") or []

    data, miss = _grouped_bar_data(summary_mem, [("uus", "UUS"), ("wmr", "WMR×100")])
    if data:
        for s in data["series"]:
            if s["name"].startswith("WMR"):
                s["values"] = [None if v is None else round(v * 100, 2) for v in s["values"]]
    figs["e3_memory_bar"] = pl.figure_stub("e3_memory_bar", base_miss + miss, data)

    # UUS 随天数曲线：当前每 run 仅 run 末一次问卷，无法成曲线
    figs["e3_memory_uus_curve"] = pl.figure_stub(
        "e3_memory_uus_curve",
        base_miss + ["当前问卷仅在 run 结束时作答一次，无中途采样 → 无法画 UUS 时间曲线。"
                     "需 runner 支持周期性问卷（docs/evaluation/benchmark.md §5.2 P7）"], None)

    # Memory 开销 vs UUS
    rows = summary_mem["groups"]
    pts = []
    for g, r in sorted(rows.items()):
        tok, uus = r["est_tokens"]["mean"], r["uus"]["mean"]
        if tok and uus is not None:
            pts.append({"x": round(tok), "y": uus, "label": g})
    figs["e3_memory_cost"] = pl.figure_stub(
        "e3_memory_cost",
        base_miss + ([] if len(pts) >= 2 else ["需 ≥2 个记忆系统分组的成本与 UUS 数据"]),
        {"points": pts, "xlabel": "估算 token", "ylabel": "UUS"} if len(pts) >= 2 else None)
    return figs


def build_e4(episodes: list[dict], group_field: str, band_sweep: dict | None,
             human: dict | None) -> dict[str, dict]:
    """E4：子指标归因与失败分析。"""
    figs: dict[str, dict] = {}

    # 失败模式堆叠
    agg = ft.aggregate_failures(episodes, group_field)
    labels = sorted(agg["shares"])
    if labels:
        series = [{"name": "无失败", "values": [agg["shares"][g].get("_clean", 0) for g in labels]}]
        for m in agg["modes"]:
            vals = [agg["shares"][g].get(m, 0) for g in labels]
            if any(vals):
                series.append({"name": agg["labels"][m], "values": vals})
        figs["e4_failure_stack"] = pl.figure_stub("e4_failure_stack", [], {
            "labels": labels, "series": series, "ylabel": "episode 占比",
            "n": agg["n"]})
    else:
        figs["e4_failure_stack"] = pl.figure_stub("e4_failure_stack", ["无 episode 可打标"], None)

    # 控制论子指标瀑布（跨 episode 均值，按全体最差归一；旧的 benchmark 加权扣分已弃用）
    terms, vals = [], []
    for t in SUBSCORE_TERMS:
        xs = _vals(episodes, t)
        if not xs:
            continue
        hi = max(xs)
        m = st.mean(xs)
        if hi <= 0 or m is None:
            terms.append(t)
            vals.append(0.0)
            continue
        terms.append(t)
        vals.append(round(m / hi, 3))
    figs["e4_subscore_waterfall"] = pl.figure_stub(
        "e4_subscore_waterfall",
        [] if terms else ["report.json 缺控制论子指标（旧存档需重评估）"],
        {"labels": terms, "values": vals, "ylabel": "归一均值（相对最差）"} if terms else None)

    # 论文指标 × 内部指标相关矩阵
    corr = correlation_matrix(episodes)
    prows = sorted(corr)
    pcols = sorted({c for r in corr.values() for c in r})
    has = any(v is not None for r in corr.values() for v in r.values())
    figs["e4_corr_matrix"] = pl.figure_stub(
        "e4_corr_matrix",
        [] if has else ["样本 <3 或指标缺失，Spearman 不可计算"],
        {"rows": prows, "cols": pcols,
         "values": [[corr[r].get(c) for c in pcols] for r in prows]} if has else None)

    # PCA 碎石
    pca_fields = ["combined", "wmr", "uus", "recovery_success", "session_mean_rounds",
                  "iae_stress", "daily_std_stress"]
    matrix = []
    for ep in episodes:
        row = [_get(ep, f) for f in pca_fields]
        if all(isinstance(v, (int, float)) for v in row):
            matrix.append([float(v) for v in row])  # type: ignore[arg-type]
    pca = st.pca_scree(matrix, pca_fields)
    figs["e4_pca_scree"] = pl.figure_stub(
        "e4_pca_scree",
        [] if pca else [f"完整样本仅 {len(matrix)} 条（需 > 指标数 {len(pca_fields)}），"
                        "或 numpy 不可用"],
        {"x": [f"PC{i + 1}" for i in range(len(pca["explained_ratio"]))],
         "y": pca["explained_ratio"], "xlabel": "主成分", "ylabel": "解释方差比",
         "cumulative": pca["cumulative"], "loadings": pca["loadings"]} if pca else None)

    # band 敏感度
    if band_sweep and len(band_sweep) >= 2:
        series = []
        for g in sorted({g for v in band_sweep.values() for g in v}):
            xs, ys = [], []
            for b in sorted(band_sweep, key=float):
                v = band_sweep[b].get(g)
                if v is not None:
                    xs.append(float(b))
                    ys.append(v)
            if len(xs) >= 2:
                series.append({"name": g, "x": xs, "y": ys})
        figs["e4_sensitivity"] = pl.figure_stub(
            "e4_sensitivity",
            [] if series else ["band 扫描未产出可比分组"],
            {"series": series, "xlabel": "band 半宽", "ylabel": "WMR"} if series else None)
    else:
        figs["e4_sensitivity"] = pl.figure_stub(
            "e4_sensitivity", ["未启用 --band-sweep（需 ≥2 个 band 值）"], None)

    # 人工锚定
    if human and human.get("points"):
        figs["e4_human_scatter"] = pl.figure_stub("e4_human_scatter", [], human)
    else:
        figs["e4_human_scatter"] = pl.figure_stub(
            "e4_human_scatter",
            ["缺人工标注文件 runs/_paper/human_ratings.csv"
             "（列：run_id,rater,helpfulness,understanding）"], None)
    return figs


def build_e5(episodes: list[dict]) -> dict[str, dict]:
    """E5：模型 × 性格画像交互热力图。"""
    by_model = em._distinct([(e.get("factors") or {}).get("assistant_model") for e in episodes])
    by_persona = em._distinct([(e.get("factors") or {}).get("persona") for e in episodes])
    if len(by_model) < 2 or len(by_persona) < 2:
        return {"e5_persona_heatmap": pl.figure_stub(
            "e5_persona_heatmap",
            [f"模型 {len(by_model)} 个 / 性格 {len(by_persona)} 个，交互分析需各 ≥2"], None)}
    values: list[list[float | None]] = []
    for m in by_model:
        row: list[float | None] = []
        for p in by_persona:
            cell = [e for e in episodes
                    if (e.get("factors") or {}).get("assistant_model") == m
                    and (e.get("factors") or {}).get("persona") == p]
            vs = _vals(cell, "wmr")
            row.append(round(st.mean(vs), 4) if vs else None)
        values.append(row)
    return {"e5_persona_heatmap": pl.figure_stub("e5_persona_heatmap", [], {
        "rows": [str(m) for m in by_model], "cols": [str(p) for p in by_persona],
        "values": values})}


def build_global(episodes: list[dict], summary_model: dict) -> dict[str, dict]:
    """全局诊断图：覆盖矩阵 / 效应量 / ICC。"""
    figs: dict[str, dict] = {}
    cov = em.coverage_matrix(episodes, "assistant_model", "harness")
    ok = bool(cov["rows"]) and bool(cov["cols"])
    figs["g_coverage_matrix"] = pl.figure_stub(
        "g_coverage_matrix",
        [] if ok else ["无法解析任何实验因子（meta.json 缺失或字段不全）"],
        {"rows": cov["rows"], "cols": cov["cols"],
         "values": [[float(c) for c in row] for row in cov["counts"]]} if ok else None)

    pairs = summary_model.get("pairs") or []
    names = sorted(summary_model["groups"])
    d_ok = any(p["wmr"]["cohens_d"] is not None for p in pairs)
    if d_ok:
        vals: list[list[float | None]] = [[None] * len(names) for _ in names]
        for p in pairs:
            i, j = names.index(p["a"]), names.index(p["b"])
            d = p["wmr"]["cohens_d"]
            vals[i][j] = d
            vals[j][i] = None if d is None else -d
        figs["g_effect_size"] = pl.figure_stub("g_effect_size", [], {
            "rows": names, "cols": names, "values": vals})
    else:
        figs["g_effect_size"] = pl.figure_stub(
            "g_effect_size", ["各组 n<2，无法计算 Cohen's d（每组至少 2 个 seed）"], None)

    icc = summary_model.get("icc") or {}
    items = [(k, v) for k, v in icc.items() if v is not None]
    figs["g_icc"] = pl.figure_stub(
        "g_icc",
        [] if items else ["ICC 需 ≥2 个分组且至少一组 n≥2"],
        {"labels": [k for k, _ in items], "mean": [v for _, v in items],
         "ylabel": "ICC(1)"} if items else None)
    return figs


# ---------------------------------------------------------------- 人工标注

def load_human_ratings(path: Path, episodes: list[dict]) -> dict | None:
    """读取人工标注 CSV 并与 WMR join（docs/evaluation/benchmark.md G1）。

    CSV 列：run_id,rater,helpfulness,understanding（1-5 点）。
    同一 run 多个 rater 取均值；同时给 Spearman 相关。
    """
    if not path.exists():
        return None
    import csv
    from collections import defaultdict
    acc: dict[str, list[float]] = defaultdict(list)
    with path.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            rid = (row.get("run_id") or "").strip()
            try:
                h = float(row.get("helpfulness") or 0)
            except ValueError:
                continue
            if rid:
                acc[rid].append(h)
    by_id = {e["run_id"]: e for e in episodes}
    pts, xs, ys = [], [], []
    for rid, hs in acc.items():
        ep = by_id.get(rid)
        wmr = ep.get("wmr") if ep else None
        if wmr is None:
            continue
        hm = sum(hs) / len(hs)
        pts.append({"x": round(hm, 3), "y": wmr, "label": rid[:16]})
        xs.append(hm)
        ys.append(wmr)
    if not pts:
        return None
    return {"points": pts, "xlabel": "人工 helpfulness（1-5 均值）", "ylabel": "WMR",
            "spearman": st.spearman(xs, ys), "n": len(pts)}


# ---------------------------------------------------------------- 主流程

def analyze(runs_root: Path, band: float = DEFAULT_BAND,
            include_borderline: bool = False,
            band_sweep_values: list[float] | None = None,
            n_boot: int = 2000) -> dict[str, Any]:
    """全量分析（不出图；figures 的 data 已就绪）。"""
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
    except Exception:  # noqa: BLE001 — 读不到配置退回默认
        pass

    run_dirs = find_run_dirs(runs_root)
    episodes: list[dict] = []
    reports: list[dict] = []
    skipped: list[dict] = []
    for rd in run_dirs:
        try:
            ep = analyze_run(rd, targets, band, include_borderline, satiety_lo, satiety_hi)
        except (json.JSONDecodeError, KeyError, ValueError) as e:
            skipped.append({"run_dir": str(rd), "reason": f"{type(e).__name__}: {e}"})
            continue
        if ep is None:
            skipped.append({"run_dir": str(rd), "reason": "report.json / meta.json 缺失（可能仍在跑）"})
            continue
        ep["factors"] = em.parse_factors(rd)
        rep = ft.load_report(rd)
        if rep is not None:
            reports.append(rep)
            ep["_report"] = rep
        episodes.append(ep)

    # 失败打标（需要全体分布算相对阈值）
    cuts = ft.distribution_thresholds(reports)
    for ep in episodes:
        rep = ep.pop("_report", None) or {}
        ep["failure"] = ft.classify_run(
            rep, (ep.get("fidelity") or {}).get("status"), ep.get("days"), cuts, ep.get("uus"))

    classification = em.classify(episodes)

    summaries = {
        "assistant_model": summarize_groups(episodes, "assistant_model", n_boot),
        "harness": summarize_groups(episodes, "harness", n_boot),
        "memory_system": summarize_groups(episodes, "memory_system", n_boot),
        "persona": summarize_groups(episodes, "persona", n_boot),
        "user_model": summarize_groups(episodes, "user_model", n_boot),
    }

    # band 敏感度扫描：各 band 下按模型的 WMR 均值
    band_sweep: dict[str, dict[str, float]] = {}
    for b in (band_sweep_values or []):
        per_group: dict[str, list[float]] = {}
        for rd in run_dirs:
            try:
                ep = analyze_run(rd, targets, b, include_borderline, satiety_lo, satiety_hi)
            except (json.JSONDecodeError, KeyError, ValueError):
                continue
            if ep is None or ep.get("wmr") is None:
                continue
            f = em.parse_factors(rd)
            key = str(f.get("assistant_model") or "未知")
            per_group.setdefault(key, []).append(ep["wmr"])
        band_sweep[f"{b}"] = {g: round(sum(v) / len(v), 4) for g, v in per_group.items()}

    human = load_human_ratings(runs_root / "_paper" / "human_ratings.csv", episodes)

    figures = pl.all_stubs()
    figures.update(build_e1(episodes, summaries["assistant_model"]))
    figures.update(build_e2(summaries["harness"], classification))
    figures.update(build_e3(episodes, summaries["memory_system"], classification))
    figures.update(build_e4(episodes, "assistant_model", band_sweep, human))
    figures.update(build_e5(episodes))
    figures.update(build_global(episodes, summaries["assistant_model"]))

    ready = sum(1 for f in figures.values() if f["status"] != "empty")
    return {
        "config": {"band": band, "targets": targets,
                   "satiety_lo": satiety_lo, "satiety_hi": satiety_hi,
                   "include_borderline": include_borderline,
                   "band_sweep": band_sweep_values or [],
                   "n_boot": n_boot,
                   "has_matplotlib": pl.HAS_MPL},
        "n_episodes": len(episodes),
        "skipped": skipped,
        "experiments": classification,
        "summaries": summaries,
        "failures": ft.aggregate_failures(episodes, "assistant_model"),
        "failure_thresholds": {k: v for k, v in cuts.items() if k != "th"},
        "band_sweep": band_sweep,
        "episodes": episodes,
        "figures": figures,
        "figure_summary": {"total": len(figures), "ready": ready,
                           "empty": len(figures) - ready},
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="论文级一键分析 + 画图（0 LLM，只读存档）")
    ap.add_argument("--runs-root", default="runs", help="runs 根目录")
    ap.add_argument("--out", default="runs/_paper/analysis.json", help="输出 JSON")
    ap.add_argument("--plots-dir", default="runs/_paper/plots", help="PNG 输出目录")
    ap.add_argument("--band", type=float, default=DEFAULT_BAND, help="容差带半宽")
    ap.add_argument("--band-sweep", default="", help="敏感度扫描，如 0.08,0.10,0.12")
    ap.add_argument("--include-borderline", action="store_true",
                    help="borderline episode 也计入排名")
    ap.add_argument("--n-boot", type=int, default=2000, help="bootstrap 重采样次数")
    ap.add_argument("--plots", action="store_true", help="渲染 PNG（需 matplotlib）")
    args = ap.parse_args()

    root = Path(args.runs_root)
    if not root.is_absolute():
        root = PROJECT_ROOT / root
    if not root.exists():
        raise SystemExit(f"runs 根目录不存在: {root}")

    sweep = [float(x) for x in args.band_sweep.split(",") if x.strip()] if args.band_sweep else []
    result = analyze(root, args.band, args.include_borderline, sweep, args.n_boot)

    if args.plots:
        plots_dir = Path(args.plots_dir)
        if not plots_dir.is_absolute():
            plots_dir = PROJECT_ROOT / plots_dir
        for fid, fig in result["figures"].items():
            result["figures"][fid] = pl.render(fig, plots_dir)
        result["figure_summary"]["rendered"] = sum(
            1 for f in result["figures"].values() if f.get("png"))

    out_path = Path(args.out)
    if not out_path.is_absolute():
        out_path = PROJECT_ROOT / out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"分析 {result['n_episodes']} 个 episode → {out_path}")
    print(f"图位 {result['figure_summary']['total']} 个："
          f"可绘 {result['figure_summary']['ready']}，"
          f"数据不足 {result['figure_summary']['empty']}"
          + (f"，已出图 {result['figure_summary'].get('rendered', 0)}" if args.plots else ""))
    print("\n== 实验矩阵充分性 ==")
    for exp, info in result["experiments"].items():
        mark = "✓" if info["sufficient"] else "✗"
        print(f"  {mark} {info['label']:34s} n={info['n_runs']:3d} "
              f"档位={len(info['levels'])} "
              + ("; ".join(info["missing"]) if info["missing"] else ""))
    print("\n== 数据不足的图位 ==")
    for fid, fig in result["figures"].items():
        if fig["status"] == "empty":
            print(f"  [空] {fid:26s} {'; '.join(fig['missing'])}")


if __name__ == "__main__":
    main()
