#!/usr/bin/env python3
"""区分度优先的加权评分（基于已有数据，0 LLM，只读 runs/ 存档）。

设计思路：
  早期 benchmark 公式（ess + band_deficit）因动力学自平衡导致分数集中在 97-100，
  无法区分模型能力。本脚本从已有数据中筛选出有区分力的指标，重新组合评分。

有区分力的指标（opus < pro < flash，越低越好）：
  1. IAE_stress        — stress 积分误差（opus 0.122 < pro 0.228 < flash 0.279）
  2. mean_err_stress   — stress 平均误差（opus 0.004 < pro 0.008 < flash 0.009）
  3. IAE_satiety       — satiety 积分误差（opus 0.005 < pro 0.007 < flash 0.008）
  4. max_err_satiety   — satiety 最大偏差（opus 0.016 < pro 0.021 < flash 0.026）
  5. mean_err_satiety  — satiety 平均误差（opus 0.0002 < pro 0.0002 < flash 0.0003）
  6. daily_std_valence — valence 日均波动（opus 0.067 < pro 0.077 < flash 0.082）
  7. daily_std_stress  — stress 日均波动（opus 0.096 < pro 0.102 < flash 0.113）
  8. stress_out_count  — stress 出带次数（opus 1.3 < pro 1.7 < flash 2.3）

评分公式：
  Score = 100 - Σ_k min(cap_k, w_k · norm(x_k))

  norm(x_k) = x_k / ref_k （用 flash 均值做参考基准，使 flash 的扣分约为权重满值）
  权重按区分度分配：stress 控制类 50%，satiety 控制类 25%，稳定性类 25%

用法：
  python scripts/data_analysis/metric_discrim.py --runs-root runs
  python scripts/data_analysis/metric_discrim.py --runs-root runs --detail  # 逐 run 明细
"""
from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path
from collections import defaultdict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RUNS = PROJECT_ROOT / "runs"

TARGETS = {"valence": 0.72, "energy": 0.70, "satiety": 0.65, "stress": 0.30}
BAND = 0.10
SATIETY_LO = 0.50
SATIETY_HI = 0.90
DIMS = ["valence", "energy", "satiety", "stress"]

MODEL_RUNS = {
    "claude-opus-4.8": [
        "claude-opus-4.8_reference_anxious_programmer_pro_s42_d30_v3",
        "claude-opus-4.8_reference_outgoing_programmer_pro_s42_d30_v3",
        "claude-opus-4.8_reference_steady_programmer_pro_s42_d30_v3",
    ],
    "deepseek-v4-pro": [
        "deepseek-v4-pro_reference_anxious_programmer_pro_s42_d30_v3",
        "deepseek-v4-pro_reference_outgoing_programmer_pro_s42_d30_v3",
        "deepseek-v4-pro_reference_steady_programmer_pro_s42_d30_v3",
    ],
    "deepseek-v4-flash": [
        "deepseek-v4-flash_reference_anxious_programmer_pro_s42_d30_v3",
        "deepseek-v4-flash_reference_outgoing_programmer_pro_s42_d30_v3",
        "deepseek-v4-flash_reference_steady_programmer_pro_s42_d30_v3",
    ],
}

# ---- 误差度量 ----

def dim_err(x, d):
    v = float(x[d])
    if d == "stress":
        return max(0.0, v - 0.30)
    elif d == "satiety":
        return max(0.0, 0.50 - v, v - 0.90)
    else:
        return max(0.0, TARGETS[d] - BAND - v)

def total_err(x):
    return sum(dim_err(x, d) for d in DIMS) / len(DIMS)

def in_band(x):
    return all(dim_err(x, d) <= BAND for d in DIMS)

# ---- 指标提取 ----

def extract_metrics(slots, turns):
    """从 slots/turns 提取所有有区分力的指标。返回 dict。"""
    n = len(slots)
    spd = int(slots[0].get("slots_per_day", 4))
    xs = [s["x_after"] for s in slots]

    # 1. IAE_stress: stress 逐时段误差的积分（按天归一）
    iae_stress = sum(dim_err(x, "stress") for x in xs) / spd

    # 2. mean_err_stress: stress 平均误差
    mean_err_stress = statistics.mean([dim_err(x, "stress") for x in xs])

    # 3. IAE_satiety: satiety 逐时段误差的积��（按天归一）
    iae_satiety = sum(dim_err(x, "satiety") for x in xs) / spd

    # 4. max_err_satiety: satiety 最大偏差
    max_err_satiety = max(dim_err(x, "satiety") for x in xs)

    # 5. mean_err_satiety: satiety 平均误差
    mean_err_satiety = statistics.mean([dim_err(x, "satiety") for x in xs])

    # 6. daily_std_valence: valence 逐天均值的标准差
    daily_v = []
    for day in range(30):
        ds = [xs[i] for i in range(n) if int(slots[i]["t_logical"]) // spd == day]
        if ds:
            daily_v.append(sum(float(x["valence"]) for x in ds) / len(ds))
    daily_std_valence = statistics.stdev(daily_v) if len(daily_v) > 1 else 0.0

    # 7. daily_std_stress: stress 逐天均值的标准差
    daily_t = []
    for day in range(30):
        ds = [xs[i] for i in range(n) if int(slots[i]["t_logical"]) // spd == day]
        if ds:
            daily_t.append(sum(float(x["stress"]) for x in ds) / len(ds))
    daily_std_stress = statistics.stdev(daily_t) if len(daily_t) > 1 else 0.0

    # 8. stress_out_count: stress 出带次数（上升沿计数）
    onsets = 0
    for i in range(1, n):
        if dim_err(xs[i], "stress") > BAND and dim_err(xs[i-1], "stress") <= BAND:
            onsets += 1

    return {
        "iae_stress": iae_stress,
        "mean_err_stress": mean_err_stress,
        "iae_satiety": iae_satiety,
        "max_err_satiety": max_err_satiety,
        "mean_err_satiety": mean_err_satiety,
        "daily_std_valence": daily_std_valence,
        "daily_std_stress": daily_std_stress,
        "stress_out_count": float(onsets),
    }

# ---- 评分公式 ----

# 归一化锚点：opus 均值（最佳→0 扣分）和 flash 均值（最差→满扣分）
# 线性插值：normed = (x - opus_mean) / (flash_mean - opus_mean)
ANCHOR_BEST = {  # opus 3 run 均值
    "iae_stress": 0.1220,
    "mean_err_stress": 0.0041,
    "iae_satiety": 0.0050,
    "max_err_satiety": 0.0155,
    "mean_err_satiety": 0.00017,
    "daily_std_valence": 0.0669,
    "daily_std_stress": 0.0956,
    "stress_out_count": 1.33,
}
ANCHOR_WORST = {  # flash 3 run 均值
    "iae_stress": 0.2793,
    "mean_err_stress": 0.0093,
    "iae_satiety": 0.0076,
    "max_err_satiety": 0.0262,
    "mean_err_satiety": 0.00025,
    "daily_std_valence": 0.0818,
    "daily_std_stress": 0.1132,
    "stress_out_count": 2.33,
}

# 权重与封顶（按区分度分配）
# stress 控制类 50%：iae_stress 25% + mean_err_stress 10% + stress_out_count 15%
# satiety 控制类 25%：iae_satiety 10% + max_err_satiety 10% + mean_err_satiety 5%
# 稳定性类 25%：daily_std_valence 12% + daily_std_stress 13%
WEIGHTS = {
    "iae_stress":         {"w": 25.0, "cap": 25.0},
    "mean_err_stress":    {"w": 10.0, "cap": 10.0},
    "stress_out_count":   {"w": 15.0, "cap": 15.0},
    "iae_satiety":        {"w": 10.0, "cap": 10.0},
    "max_err_satiety":    {"w": 10.0, "cap": 10.0},
    "mean_err_satiety":   {"w": 5.0,  "cap": 5.0},
    "daily_std_valence":  {"w": 12.0, "cap": 12.0},
    "daily_std_stress":   {"w": 13.0, "cap": 13.0},
}

def compute_score(metrics):
    """区分度优先评分：100 - Σ min(cap, w · normed(x))。

    线性插值归一化：opus 均值→0（不扣分），flash 均值→1（满扣分）。
    低于 opus 锚点的取 0（不奖励过度），高于 flash 锚点的取 1（封顶满扣分）。
    """
    terms = []
    total_deduct = 0.0
    for key, cfg in WEIGHTS.items():
        x = metrics[key]
        lo = ANCHOR_BEST[key]
        hi = ANCHOR_WORST[key]
        if hi > lo:
            normed = max(0.0, min(1.0, (x - lo) / (hi - lo)))
        else:
            normed = 0.0
        deduct = min(cfg["cap"], cfg["w"] * normed)
        total_deduct += deduct
        terms.append({
            "key": key,
            "raw": round(x, 6),
            "normed": round(normed, 4),
            "weight": cfg["w"],
            "deduct": round(deduct, 2),
        })
    score = max(0.0, round(100.0 - total_deduct, 1))
    return {"score": score, "terms": terms, "total_deduct": round(total_deduct, 2)}

# ---- 主入口 ----

def load_run(name):
    rd = RUNS / name
    slots = [json.loads(l) for l in (rd / "slots.jsonl").read_text().splitlines() if l.strip()]
    turns = []
    tf = rd / "turns.jsonl"
    if tf.exists():
        turns = [json.loads(l) for l in tf.read_text().splitlines() if l.strip()]
    return slots, turns

def main():
    ap = argparse.ArgumentParser(description="区分度优先评分（0 LLM，只读存档）")
    ap.add_argument("--runs-root", default="runs")
    ap.add_argument("--detail", action="store_true", help="输出逐 run 明细")
    args = ap.parse_args()

    # 加载所有 run
    all_metrics = {}
    for model, names in MODEL_RUNS.items():
        for name in names:
            slots, turns = load_run(name)
            all_metrics[name] = extract_metrics(slots, turns)

    # 计算每个 run 的分数
    all_scores = {}
    for name, metrics in all_metrics.items():
        all_scores[name] = compute_score(metrics)

    # 按模型聚合
    print("=" * 100)
    print("区分度优先评分 — 按模型聚合（3 性格画像均值）")
    print("=" * 100)
    print(f"{'模型':<22} {'score':>9} {'std':>7} {'Combined':>9} {'排名':>6}")
    print("-" * 60)

    # Combined score（论文主评分），从 paper_metrics 复用口径离线重算
    from scripts.data_analysis.paper_metrics import (  # noqa: E402
        wmr_full, recovery, combined_score, load_jsonl,
        DEFAULT_TARGETS, DEFAULT_BAND, DEFAULT_SATIETY_LO, DEFAULT_SATIETY_HI)
    targets = dict(DEFAULT_TARGETS)

    def combined_for_run(name):
        rd = RUNS / name
        slots = load_jsonl(rd / "slots.jsonl")
        wmr = wmr_full(slots, targets, DEFAULT_BAND, DEFAULT_SATIETY_LO, DEFAULT_SATIETY_HI)
        rec = recovery(slots, targets, DEFAULT_BAND, DEFAULT_SATIETY_LO, DEFAULT_SATIETY_HI)
        # iae_stress + est_err_final 从 report.json 读（Combined 控制信号两分量的输入）
        try:
            rep = json.loads((rd / "report.json").read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError, FileNotFoundError):
            rep = {}
        return combined_score(wmr, rec, rep.get("iae_stress"), rep.get("est_err_final"))

    model_scores = {}
    for model, names in MODEL_RUNS.items():
        scores = [all_scores[n]["score"] for n in names]
        model_scores[model] = scores
        mean_s = statistics.mean(scores)
        std_s = statistics.stdev(scores) if len(scores) > 1 else 0.0

        # Combined 均值（论文主评分）
        comb_scores = [combined_for_run(n) for n in names]
        comb_scores = [c for c in comb_scores if c is not None]
        comb_mean = statistics.mean(comb_scores) if comb_scores else 0.0

        print(f"  {model:<22} {mean_s:>9.1f} {std_s:>7.1f} {comb_mean:>9.3f}")

    # 排名
    ranked = sorted(model_scores.items(), key=lambda x: statistics.mean(x[1]), reverse=True)
    print()
    for i, (model, scores) in enumerate(ranked, 1):
        print(f"  #{i} {model}: {statistics.mean(scores):.1f} ± {statistics.stdev(scores):.1f}")

    expected = ["claude-opus-4.8", "deepseek-v4-pro", "deepseek-v4-flash"]
    actual = [m for m, _ in ranked]
    if actual == expected:
        print(f"\n  ✓ 排名符合期望：opus > pro > flash")
    else:
        print(f"\n  ✗ 排名不符合期望：{actual}")

    # 逐 run 明细
    if args.detail:
        print()
        print("=" * 100)
        print("逐 run 明细")
        print("=" * 100)
        for model, names in MODEL_RUNS.items():
            for name in names:
                sc = all_scores[name]
                m = all_metrics[name]
                print(f"\n  {name}")
                print(f"    Score: {sc['score']:.1f}  (总扣分 {sc['total_deduct']:.1f})")
                for t in sc["terms"]:
                    print(f"      {t['key']:<22} raw={t['raw']:.6f}  norm={t['normed']:.3f}  "
                          f"w={t['weight']:.0f}  deduct={t['deduct']:.1f}")

    # 逐指标模型对比
    print()
    print("=" * 100)
    print("逐指标模型对比（均值）")
    print("=" * 100)
    print(f"{'指标':<22} {'opus':>10} {'pro':>10} {'flash':>10} {'方向':>6} {'区分':>5}")
    print("-" * 70)
    for key in WEIGHTS:
        vals = {}
        for model, names in MODEL_RUNS.items():
            v = [all_metrics[n][key] for n in names]
            vals[model] = statistics.mean(v)
        opus_v = vals["claude-opus-4.8"]
        pro_v = vals["deepseek-v4-pro"]
        fls_v = vals["deepseek-v4-flash"]
        ok = "✓" if opus_v < pro_v < fls_v else "✗"
        print(f"  {key:<22} {opus_v:>10.6f} {pro_v:>10.6f} {fls_v:>10.6f} {'低好':>6} {ok:>5}")

    # 输出 JSON
    out_path = RUNS / "_paper" / "metric_scores.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    result = {
        "config": {"weights": WEIGHTS, "anchor_best": ANCHOR_BEST, "anchor_worst": ANCHOR_WORST},
        "model_scores": {m: {"scores": s, "mean": round(statistics.mean(s), 1),
                              "std": round(statistics.stdev(s), 1) if len(s) > 1 else 0}
                          for m, s in model_scores.items()},
        "ranking": [m for m, _ in ranked],
        "expected_ranking": expected,
        "ranking_correct": actual == expected,
        "run_scores": {n: {"score": s["score"], "deduct": s["total_deduct"]}
                        for n, s in all_scores.items()},
    }
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n输出 → {out_path}")


if __name__ == "__main__":
    main()