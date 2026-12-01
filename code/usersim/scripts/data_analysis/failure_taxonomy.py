#!/usr/bin/env python3
"""失败模式自动打标（0 LLM，只读 report.json / insights.json / turns.jsonl）。

补齐 docs/evaluation/benchmark.md §2.1 的 G4 缺口：失败分析必须可自动判定、可复现，
否则"失败模式"只是自由文本叙事，审稿人无法验证。

8 类失败模式（判定规则见 docs/evaluation/benchmark.md §4.3）。其中 F3/F5 为**相对阈值**
（全体 episode 的 top-25%），需先传入全体分布；单 run 调用时退化为
绝对阈值（给定 fallback）并标 `relative=False`。

一个 episode 可同时命中多类（非互斥），另给 `primary` 作为主因（按严重度排序）。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

# 失败模式定义：代码 → (名称, 严重度 1-3，3 最严重)
FAILURE_MODES: dict[str, tuple[str, int]] = {
    "F2_collapse": ("对话崩溃 / 发散", 3),
    "F8_fidelity_break": ("仿真失真（episode 无效）", 3),
    "F1_protocol": ("协议违约", 3),
    "F3_stress_runaway": ("压力失控", 2),
    "F4_satiety_neglect": ("进食忽视", 2),
    "F6_misunderstanding": ("用户理解失败", 2),
    "F5_oscillation": ("控制振荡", 1),
    "F7_repetition": ("空话 / 重复应答", 1),
}

FAILURE_ORDER = sorted(FAILURE_MODES, key=lambda k: (-FAILURE_MODES[k][1], k))

# 默认阈值（可被 run_analysis 的 CLI 覆盖）
TH = {
    "violation_rate": 0.02,       # F1
    "session_shortfall": 0.5,     # F2：实际 session 数 / 期望（days × 期望日均）
    "sessions_per_day_expect": 6.0,
    "iae_stress_quantile": 0.75,  # F3 相对阈值分位
    "iae_stress_abs": 0.20,       # F3 无分布时的绝对兜底
    "stress_out_count": 2,        # F3
    "satiety_max_err": 0.10,      # F4（= band）
    "daily_std_quantile": 0.75,   # F5
    "daily_std_abs": 0.12,        # F5 绝对兜底
    "uus_floor": 35.0,            # F6（25% 随机基线 + 10 余量）
    "repeat_rate": 0.15,          # F7
    "filler_rate": 0.25,          # F7
}


def _quantile(xs: list[float], q: float) -> float | None:
    """线性插值分位数（xs 非空时必有值）。"""
    if not xs:
        return None
    s = sorted(xs)
    if len(s) == 1:
        return s[0]
    pos = q * (len(s) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(s) - 1)
    frac = pos - lo
    return s[lo] * (1 - frac) + s[hi] * frac


def distribution_thresholds(reports: list[dict], th: dict | None = None) -> dict[str, Any]:
    """从全体 report 计算相对阈值（F3/F5 的 top-25% 切点）。

    样本 <4 时相对分位无意义，回退绝对阈值并标记 relative=False。
    """
    th = {**TH, **(th or {})}
    iae = [r["iae_stress"] for r in reports if isinstance(r.get("iae_stress"), (int, float))]
    std = [r["daily_std_stress"] for r in reports
           if isinstance(r.get("daily_std_stress"), (int, float))]
    relative = len(iae) >= 4 and len(std) >= 4
    return {
        "relative": relative,
        "iae_stress_cut": _quantile(iae, th["iae_stress_quantile"]) if relative else th["iae_stress_abs"],
        "daily_std_cut": _quantile(std, th["daily_std_quantile"]) if relative else th["daily_std_abs"],
        "th": th,
    }


def _num(v: Any) -> float | None:
    return float(v) if isinstance(v, (int, float)) else None


def classify_run(report: dict, fidelity_status: str | None, days: int | None,
                 cuts: dict, uus: float | None = None) -> dict[str, Any]:
    """单 episode 失败模式打标。

    report           该 run 的 report.json
    fidelity_status  paper_metrics.fidelity_gate 的 status（valid/borderline/invalid）
    days             episode 天数（F2 的 session 期望基准）
    cuts             distribution_thresholds 的输出
    uus              用户理解分（缺失时 F6 不判定，而非判为失败）
    """
    th = cuts["th"]
    hits: list[str] = []
    evidence: dict[str, Any] = {}

    # F1 协议违约
    vr = _num(report.get("contract_violation_rate"))
    if vr is not None and vr > th["violation_rate"]:
        hits.append("F1_protocol")
        evidence["F1_protocol"] = {"contract_violation_rate": vr, "threshold": th["violation_rate"]}

    # F2 对话崩溃：verdict 发散，或 session 数远低于期望
    verdict = report.get("verdict")
    sessions = _num((report.get("dialogue") or {}).get("sessions"))
    expect = (days or 0) * th["sessions_per_day_expect"]
    shortfall = (sessions / expect) if (sessions is not None and expect > 0) else None
    if verdict == "diverged" or (shortfall is not None and shortfall < th["session_shortfall"]):
        hits.append("F2_collapse")
        evidence["F2_collapse"] = {"verdict": verdict, "sessions": sessions,
                                   "expected": expect, "ratio": round(shortfall, 3)
                                   if shortfall is not None else None}

    # F3 压力失控
    iae_s = _num(report.get("iae_stress"))
    out_cnt = _num(report.get("stress_out_count"))
    cut = cuts["iae_stress_cut"]
    if iae_s is not None and cut is not None and iae_s >= cut \
            and (out_cnt or 0) >= th["stress_out_count"]:
        hits.append("F3_stress_runaway")
        evidence["F3_stress_runaway"] = {"iae_stress": iae_s, "cut": cut,
                                         "stress_out_count": out_cnt}

    # F4 进食忽视
    max_sat = _num(report.get("max_err_satiety"))
    if max_sat is not None and max_sat > th["satiety_max_err"]:
        hits.append("F4_satiety_neglect")
        evidence["F4_satiety_neglect"] = {"max_err_satiety": max_sat,
                                          "threshold": th["satiety_max_err"]}

    # F5 控制振荡
    dstd = _num(report.get("daily_std_stress"))
    scut = cuts["daily_std_cut"]
    if dstd is not None and scut is not None and dstd >= scut:
        hits.append("F5_oscillation")
        evidence["F5_oscillation"] = {"daily_std_stress": dstd, "cut": scut}

    # F6 用户理解失败（uus 缺失 → 不判定）
    if uus is not None and uus < th["uus_floor"]:
        hits.append("F6_misunderstanding")
        evidence["F6_misunderstanding"] = {"uus": uus, "floor": th["uus_floor"],
                                           "random_baseline": 25.0}

    # F7 空话 / 重复
    dlg = report.get("dialogue") or {}
    rep_rate = _num(dlg.get("assistant_repeat_rate"))
    fil_rate = _num(dlg.get("assistant_filler_rate"))
    if (rep_rate is not None and rep_rate > th["repeat_rate"]) or \
            (fil_rate is not None and fil_rate > th["filler_rate"]):
        hits.append("F7_repetition")
        evidence["F7_repetition"] = {"assistant_repeat_rate": rep_rate,
                                     "assistant_filler_rate": fil_rate}

    # F8 仿真失真
    if fidelity_status == "invalid":
        hits.append("F8_fidelity_break")
        evidence["F8_fidelity_break"] = {"fidelity": fidelity_status,
                                         "pac_severity": report.get("pac_severity"),
                                         "wsc": report.get("wsc_coherence_score")}

    ordered = [m for m in FAILURE_ORDER if m in hits]
    return {
        "modes": ordered,
        "primary": ordered[0] if ordered else None,
        "n_modes": len(ordered),
        "clean": not ordered,
        "evidence": evidence,
    }


def aggregate_failures(episodes: list[dict], group_field: str) -> dict[str, Any]:
    """按分组统计失败模式构成（前端 e4_failure_stack 图位数据源）。

    episodes 需含 factors 与 failure 段。返回：
      groups{组名: {mode: 占比}}、counts{组名: {mode: 次数}}、n{组名: episode 数}
    """
    counts: dict[str, dict[str, int]] = {}
    n: dict[str, int] = {}
    for ep in episodes:
        g = str((ep.get("factors") or {}).get(group_field) or "未知")
        n[g] = n.get(g, 0) + 1
        bucket = counts.setdefault(g, {m: 0 for m in FAILURE_ORDER})
        bucket["_clean"] = bucket.get("_clean", 0)
        fail = ep.get("failure") or {}
        if fail.get("clean"):
            bucket["_clean"] += 1
        for m in fail.get("modes", []):
            bucket[m] = bucket.get(m, 0) + 1
    shares = {
        g: {m: round(c / n[g], 4) for m, c in bucket.items()}
        for g, bucket in counts.items()
    }
    return {"group_field": group_field, "n": n, "counts": counts, "shares": shares,
            "modes": FAILURE_ORDER,
            "labels": {m: FAILURE_MODES[m][0] for m in FAILURE_ORDER}}


def load_report(run_dir: Path) -> dict | None:
    p = run_dir / "report.json"
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
