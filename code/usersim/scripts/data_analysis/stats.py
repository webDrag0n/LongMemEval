#!/usr/bin/env python3
"""统计工具（纯标准库，0 依赖；numpy 可选仅用于 PCA）。

提供论文级统计量，补齐 paper_metrics.py 的 P3/P4 缺口（docs/evaluation/benchmark.md §5.2）：

  bootstrap_ci     非参数 bootstrap 置信区间（小 n 比 t 近似更可信）
  cohens_d         组间标准化效应量（审稿人要求的 effect size）
  cliffs_delta     非参数效应量（不假设正态，小样本更稳）
  kendall_tau      排名一致性（指标排名 vs 公认能力序）
  spearman         秩相关
  icc1             seed 间可靠性（组内相关系数 ICC(1)）
  mannwhitney_p    两组差异的非参数 p 值（正态近似）
  pca_scree        主成分解释率 + 载荷（指标冗余分析；需 numpy）
"""

from __future__ import annotations

import math
import random
from typing import Any

__all__ = ["mean", "stdev", "bootstrap_ci", "cohens_d", "cliffs_delta", "kendall_tau",
           "spearman", "icc1", "mannwhitney_p", "pca_scree", "ranks"]


def mean(xs: list[float]) -> float | None:
    return sum(xs) / len(xs) if xs else None


def stdev(xs: list[float]) -> float | None:
    """样本标准差（n-1）。"""
    n = len(xs)
    if n < 2:
        return None
    m = sum(xs) / n
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))


def bootstrap_ci(xs: list[float], n_boot: int = 2000, alpha: float = 0.05,
                 seed: int = 20260101) -> dict[str, float | None]:
    """百分位 bootstrap 均值 CI。

    n<2 时退化为点估计（lo=hi=mean），并标 degenerate=True——
    前端据此显示"n 不足，CI 不可用"而非画一条假的误差棒。
    """
    if not xs:
        return {"mean": None, "lo": None, "hi": None, "n": 0, "degenerate": True}
    m = sum(xs) / len(xs)
    if len(xs) < 2:
        return {"mean": round(m, 6), "lo": round(m, 6), "hi": round(m, 6),
                "n": len(xs), "degenerate": True}
    rng = random.Random(seed)
    n = len(xs)
    boots = []
    for _ in range(n_boot):
        boots.append(sum(xs[rng.randrange(n)] for _ in range(n)) / n)
    boots.sort()
    lo = boots[int((alpha / 2) * n_boot)]
    hi = boots[min(n_boot - 1, int((1 - alpha / 2) * n_boot))]
    return {"mean": round(m, 6), "lo": round(lo, 6), "hi": round(hi, 6),
            "n": n, "degenerate": False}


def cohens_d(a: list[float], b: list[float]) -> float | None:
    """合并方差版 Cohen's d（a 相对 b）。任一组 n<2 或合并 sd=0 时返回 None。"""
    if len(a) < 2 or len(b) < 2:
        return None
    sa, sb = stdev(a), stdev(b)
    if sa is None or sb is None:
        return None
    na, nb = len(a), len(b)
    pooled_var = ((na - 1) * sa ** 2 + (nb - 1) * sb ** 2) / (na + nb - 2)
    if pooled_var <= 0:
        return None
    return round((sum(a) / na - sum(b) / nb) / math.sqrt(pooled_var), 4)


def cliffs_delta(a: list[float], b: list[float]) -> float | None:
    """Cliff's δ ∈ [-1,1]：P(a>b) − P(a<b)。非参数，小样本更稳健。"""
    if not a or not b:
        return None
    gt = lt = 0
    for x in a:
        for y in b:
            if x > y:
                gt += 1
            elif x < y:
                lt += 1
    return round((gt - lt) / (len(a) * len(b)), 4)


def ranks(v: list[float]) -> list[float]:
    """1-based 均秩（并列取平均）。"""
    order = sorted(range(len(v)), key=lambda i: v[i])
    r = [0.0] * len(v)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
            j += 1
        avg = (i + j) / 2 + 1
        for k in range(i, j + 1):
            r[order[k]] = avg
        i = j + 1
    return r


def spearman(a: list[float], b: list[float]) -> float | None:
    """Spearman ρ（含并列均秩）。"""
    if len(a) != len(b) or len(a) < 3:
        return None
    ra, rb = ranks(a), ranks(b)
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    num = sum((ra[i] - ma) * (rb[i] - mb) for i in range(len(ra)))
    da = math.sqrt(sum((x - ma) ** 2 for x in ra))
    db = math.sqrt(sum((x - mb) ** 2 for x in rb))
    if da == 0 or db == 0:
        return None
    return round(num / (da * db), 4)


def kendall_tau(a: list[float], b: list[float]) -> float | None:
    """Kendall τ-b（含并列修正）。用于"指标排名 vs 公认能力序"一致性。"""
    n = len(a)
    if n != len(b) or n < 3:
        return None
    conc = disc = tie_a = tie_b = 0
    for i in range(n):
        for j in range(i + 1, n):
            da, db = a[i] - a[j], b[i] - b[j]
            if da == 0 and db == 0:
                tie_a += 1
                tie_b += 1
            elif da == 0:
                tie_a += 1
            elif db == 0:
                tie_b += 1
            elif (da > 0) == (db > 0):
                conc += 1
            else:
                disc += 1
    n0 = n * (n - 1) / 2
    denom = math.sqrt((n0 - tie_a) * (n0 - tie_b))
    if denom == 0:
        return None
    return round((conc - disc) / denom, 4)


def icc1(groups: list[list[float]]) -> float | None:
    """ICC(1)：组（如模型/harness）间方差占比，衡量指标的 seed 间可靠性。

    >0.7 视为可接受（同一配置重复 seed 结果一致，指标不是噪声）。
    需 ≥2 组且至少一组 n≥2。
    """
    groups = [g for g in groups if g]
    if len(groups) < 2:
        return None
    k_sizes = [len(g) for g in groups]
    if max(k_sizes) < 2:
        return None
    all_vals = [x for g in groups for x in g]
    n_total = len(all_vals)
    grand = sum(all_vals) / n_total
    k = len(groups)
    ms_between = sum(len(g) * (sum(g) / len(g) - grand) ** 2 for g in groups) / (k - 1)
    within_df = n_total - k
    if within_df <= 0:
        return None
    ms_within = sum((x - sum(g) / len(g)) ** 2 for g in groups for x in g) / within_df
    k_bar = n_total / k
    denom = ms_between + (k_bar - 1) * ms_within
    if denom <= 0:
        return None
    return round((ms_between - ms_within) / denom, 4)


def _norm_sf(z: float) -> float:
    """标准正态上尾概率（erfc 实现）。"""
    return 0.5 * math.erfc(z / math.sqrt(2))


def mannwhitney_p(a: list[float], b: list[float]) -> float | None:
    """Mann-Whitney U 的双侧 p（正态近似 + 连续性校正）。

    小样本（任一组 n<3）下近似不可靠，返回 None 而不是给一个假的 p。
    """
    if len(a) < 3 or len(b) < 3:
        return None
    combined = a + b
    r = ranks(combined)
    r_a = sum(r[:len(a)])
    na, nb = len(a), len(b)
    u_a = r_a - na * (na + 1) / 2
    mu = na * nb / 2
    sigma = math.sqrt(na * nb * (na + nb + 1) / 12)
    if sigma == 0:
        return None
    z = (abs(u_a - mu) - 0.5) / sigma
    return round(min(1.0, 2 * _norm_sf(max(0.0, z))), 4)


def pca_scree(matrix: list[list[float]], labels: list[str]) -> dict[str, Any] | None:
    """指标矩阵（行=episode，列=指标）的 PCA 解释率 + PC1-3 载荷。

    需 numpy（已在 pyproject 依赖中）。行数 < 列数+1 时返回 None（不足以估协方差）。
    """
    try:
        import numpy as np
    except ImportError:
        return None
    if not matrix or len(matrix) < len(labels) + 1:
        return None
    x = np.asarray(matrix, dtype=float)
    # z-score 标准化（列方差为 0 的列置 0，避免除零）
    mu = x.mean(axis=0)
    sd = x.std(axis=0, ddof=1)
    sd_safe = np.where(sd > 0, sd, 1.0)
    z = (x - mu) / sd_safe
    z[:, sd == 0] = 0.0
    cov = np.cov(z, rowvar=False)
    vals, vecs = np.linalg.eigh(cov)
    idx = np.argsort(vals)[::-1]
    vals, vecs = vals[idx], vecs[:, idx]
    total = float(vals.sum())
    if total <= 0:
        return None
    return {
        "labels": labels,
        "explained_ratio": [round(float(v) / total, 4) for v in vals],
        "cumulative": [round(float(vals[:i + 1].sum()) / total, 4) for i in range(len(vals))],
        "loadings": {
            f"PC{i + 1}": [round(float(vecs[j, i]), 4) for j in range(len(labels))]
            for i in range(min(3, len(labels)))
        },
        "n_samples": int(x.shape[0]),
    }
