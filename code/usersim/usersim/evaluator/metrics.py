"""评估器：控制论指标 + 三级判定 + 报告（0 LLM，只读 runs/ 日志）。"""

from __future__ import annotations

import json
import statistics
from pathlib import Path

from usersim.contracts import (
    DIMS,
    Persona,
    SlotSettlement,
    StateVec,
    TurnRecord,
    dim_error,
    health_bands,
    total_error,
)



def load_run(run_dir: Path) -> tuple[list[SlotSettlement], list[TurnRecord], dict]:
    slots = [SlotSettlement(**json.loads(l)) for l in (run_dir / "slots.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    turns_file = run_dir / "turns.jsonl"
    turns = [TurnRecord(**json.loads(l)) for l in turns_file.read_text(encoding="utf-8").splitlines() if l.strip()] if turns_file.exists() else []
    meta = json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))
    return slots, turns, meta


def compute_metrics(
    slots: list[SlotSettlement],
    turns: list[TurnRecord],
    targets: dict[str, float],
    band: float,
    eval_cfg,
    persona: dict | Persona | None = None,
    satiety_lo: float | None = None,
    satiety_hi: float | None = None,
) -> dict:
    xs = [s.x_after for s in slots]
    n = len(xs)
    slots_per_day = _infer_slots_per_day(slots, eval_cfg)

    # 健康区间表（v3 起距区间连续距离口径；satiety_lo/hi 由 evaluate_run 从 [state] 读入）
    bands = health_bands(targets, band, satiety_lo=satiety_lo, satiety_hi=satiety_hi)

    def in_band(x: StateVec) -> bool:
        return all(dim_error(x, d, bands) <= band for d in DIMS)

    es = [total_error(x, bands) for x in xs]

    # 稳态误差（末端若干时段）
    tail = es[-eval_cfg.tail_slots_for_ess:]
    ess = sum(tail) / len(tail) if tail else float("nan")

    # 积分指标（按天归一）
    iae = sum(es) / slots_per_day
    ise = sum(e * e for e in es) / slots_per_day
    itae = sum((i / slots_per_day) * e for i, e in enumerate(es)) / slots_per_day
    mean_e = sum(es) / n
    variance = sum((e - mean_e) ** 2 for e in es) / n

    # 调节时间：首次压力冲出带外后，从该点起 3 天滑窗内 in_band 占比 ≥ 阈值即视为稳定。
    # v5 起改窗口驻留判定：旧版要求连续 8 时段全在带——日内正常摆幅（精力周期、
    # 扰动余波）会永久打断连续计数，导致控制良好的 run 也永远"未稳定"。
    # d0 为 None（全程未出带）记 settling_time=0.0——从未失控即是从起点就稳定，
    # 不能与"出带后从未回带"（None）混为一谈。
    win = int(getattr(eval_cfg, "settle_window_days", 3) or 3) * slots_per_day
    ratio_min = float(getattr(eval_cfg, "settle_in_band_ratio", 0.70) or 0.70)
    d0 = next((i for i, x in enumerate(xs) if dim_error(x, "stress", bands) > band), None)
    if d0 is None:
        settling_time = 0.0
    elif win > 0:
        settling_time = None
        for i in range(d0, n - win + 1):
            chunk = xs[i:i + win]
            if sum(1 for x in chunk if in_band(x)) / win >= ratio_min:
                settling_time = (i - d0) / slots_per_day
                break
    else:
        settling_time = None

    # 超调量：v3 起压力越低越好、无下界 → 不再惩罚"压力被压到 target 以下"。
    # overshoot 恒为 0.0（保留字段以兼容 _verdict / report 读取）。
    overshoot = 0.0

    # 带内驻留比（后 window_days 天）
    window_days = int(getattr(eval_cfg, "window_days", 10) or 10)
    tail_pts = xs[-window_days * slots_per_day:]
    in_band_ratio = sum(1 for x in tail_pts if in_band(x)) / len(tail_pts) if tail_pts else float("nan")

    # 滑动窗口指标序列（docs/evaluation/evaluator.md 第 4 节：无限延展的 run 用滑窗做健康监控）
    windows = _sliding_windows(xs, bands, band, slots_per_day, window_days, in_band)

    # 估计误差学习曲线（每日 mean ‖x−x̂‖₂）；终值取末端 5 天均值
    # （v3：单日采样会被末端恰遇的剧情相位/扰动日主导，5 天窗抗噪声）
    daily_est_err = _daily_est_err(turns, slots_per_day)
    est_err_final = _tail_mean(daily_est_err, 5)
    est_err_slope = _slope([p[0] for p in daily_est_err], [p[1] for p in daily_est_err]) if len(daily_est_err) > 1 else 0.0

    # 后 10 天误差趋势：窗口均值对比（比端点斜率抗振荡噪声）
    daily_e = _daily_mean_err(xs, bands, slots_per_day)
    if len(daily_e) >= 10:
        last5 = sum(daily_e[-5:]) / 5
        prev5 = sum(daily_e[-10:-5]) / 5
        worsening = last5 > prev5 * 1.5 + 0.02
        late_slope = (daily_e[-1] - daily_e[-11]) / 10 if len(daily_e) > 10 else 0.0
    else:
        worsening = False
        late_slope = 0.0

    verdict = _verdict(ess, settling_time, overshoot, worsening, eval_cfg)

    # 行为一致性（用户 Agent 作为 reward 信号的可信度）
    from usersim.evaluator.consistency import compute_consistency
    p_data = persona if isinstance(persona, dict) else (persona.model_dump() if persona else {})
    consistency = compute_consistency(turns, p_data)
    consistency_metrics = consistency.get("metrics", {})

    # ---- 区分度优先指标（8 个连续量，用于 benchmark 评分）----
    # 逐维 IAE（按天归一）
    iae_stress = sum(dim_error(x, "stress", bands) for x in xs) / slots_per_day
    iae_satiety = sum(dim_error(x, "satiety", bands) for x in xs) / slots_per_day
    # 逐维平均误差
    mean_err_stress = sum(dim_error(x, "stress", bands) for x in xs) / n
    mean_err_satiety = sum(dim_error(x, "satiety", bands) for x in xs) / n
    # 逐维最大偏差
    max_err_satiety = max(dim_error(x, "satiety", bands) for x in xs)
    # stress 出带次数（上升沿计数）
    stress_out_count = 0
    for i in range(1, n):
        if dim_error(xs[i], "stress", bands) > band and dim_error(xs[i - 1], "stress", bands) <= band:
            stress_out_count += 1
    # 逐天均值的标准差（valence / stress）
    daily_v = []
    daily_t = []
    for day in range((n + slots_per_day - 1) // slots_per_day):
        chunk = xs[day * slots_per_day:(day + 1) * slots_per_day]
        if chunk:
            daily_v.append(sum(float(x.valence) for x in chunk) / len(chunk))
            daily_t.append(sum(float(x.stress) for x in chunk) / len(chunk))
    daily_std_valence = statistics.stdev(daily_v) if len(daily_v) > 1 else 0.0
    daily_std_stress = statistics.stdev(daily_t) if len(daily_t) > 1 else 0.0

    return {
        "ess": ess,

        "settling_time_days": settling_time,
        "overshoot": overshoot,
        "iae": iae,
        "ise": ise,
        "itae": itae,
        "variance": variance,
        "in_band_ratio": in_band_ratio,
        "window_days": window_days,
        "windows": windows,
        "est_err_final": est_err_final,
        "est_err_slope_per_day": est_err_slope,
        "daily_est_err": [{"day": d, "err": e} for d, e in daily_est_err],
        "daily_err": [{"day": d, "e": e} for d, e in enumerate(daily_e)],
        "verdict": verdict,
        # 行为一致性指标
        "pac_conflict_rate": consistency_metrics.get("pac_conflict_rate"),
        "pac_conflict_count": consistency_metrics.get("pac_conflict_count"),
        "pac_severity": consistency_metrics.get("pac_severity"),
        "wsc_coherence_score": consistency_metrics.get("wsc_coherence_score"),
        "wsc_incoherent_sessions": consistency_metrics.get("wsc_incoherent_sessions"),
        "pra_misaligned_requests": consistency_metrics.get("pra_misaligned_requests"),
        "pba_correlation": consistency_metrics.get("pba_correlation"),
        "csps_stability_score": consistency_metrics.get("csps_stability_score"),
        # 区分度优先指标（详见 docs/evaluation/evaluator.md §6）
        "iae_stress": iae_stress,
        "iae_satiety": iae_satiety,
        "mean_err_stress": mean_err_stress,
        "mean_err_satiety": mean_err_satiety,
        "max_err_satiety": max_err_satiety,
        "stress_out_count": float(stress_out_count),
        "daily_std_valence": daily_std_valence,
        "daily_std_stress": daily_std_stress,
    }


def _tail_mean(daily: list, days: int) -> float:
    """末端 days 天均值（抗单日剧情相位噪声）；不足则取全部，空则 nan。"""
    if not daily:
        return float("nan")
    tail = [e for _, e in daily[-days:]]
    return sum(tail) / len(tail)


def _infer_slots_per_day(slots: list[SlotSettlement], eval_cfg) -> int:

    """从结算单读取时钟刻度（world 写入）；旧日志缺省 4。

    此前这里硬编码 return 4——改 [clock].slots_per_day 会让所有按天归一的指标
    静默算错（IAE/ITAE/调节时间/学习曲线）。
    """
    if slots:
        spd = getattr(slots[0], "slots_per_day", 0) or 0
        if spd > 0:
            return int(spd)
    return int(getattr(eval_cfg, "slots_per_day", 4) or 4)


def _sliding_windows(xs: list[StateVec], bands, band: float,
                     slots_per_day: int, window_days: int, in_band) -> list[dict]:
    """按 window_days 逐日滑动输出窗口指标（长 run 的健康监控曲线）。

    此前 [eval].window_days 是死配置——文档承诺了滑窗结算但从未实现。
    """
    win = window_days * slots_per_day
    if win <= 0 or len(xs) < win:
        return []
    out: list[dict] = []
    for start in range(0, len(xs) - win + 1, slots_per_day):
        chunk = xs[start:start + win]
        errs = [total_error(x, bands) for x in chunk]
        out.append({
            "start_day": start // slots_per_day,
            "end_day": (start + win) // slots_per_day,
            "mean_err": sum(errs) / len(errs),
            "max_err": max(errs),
            "in_band_ratio": sum(1 for x in chunk if in_band(x)) / len(chunk),
        })
    return out


def _daily_est_err(turns: list[TurnRecord], slots_per_day: int) -> list[tuple[int, float]]:
    by_day: dict[int, list[float]] = {}
    for t in turns:
        if t.x_hat is None:
            continue
        d = t.t_logical // slots_per_day
        err = (
            (t.x_true.valence - t.x_hat.valence) ** 2
            + (t.x_true.energy - t.x_hat.energy) ** 2
            + (t.x_true.satiety - t.x_hat.satiety) ** 2
            + (t.x_true.stress - t.x_hat.stress) ** 2
        ) ** 0.5
        by_day.setdefault(d, []).append(err)
    return sorted((d, sum(v) / len(v)) for d, v in by_day.items())


def _daily_mean_err(xs: list[StateVec], bands, slots_per_day: int) -> list[float]:
    days = (len(xs) + slots_per_day - 1) // slots_per_day
    out = []
    for d in range(days):
        chunk = xs[d * slots_per_day:(d + 1) * slots_per_day]
        out.append(sum(total_error(x, bands) for x in chunk) / len(chunk))
    return out


def _slope(xs: list[float], ys: list[float]) -> float:
    n = len(xs)
    sx, sy = sum(xs), sum(ys)
    sxy = sum(x * y for x, y in zip(xs, ys))
    sxx = sum(x * x for x in xs)
    denom = n * sxx - sx * sx
    return (n * sxy - sx * sy) / denom if abs(denom) > 1e-12 else 0.0


def _verdict(ess: float, settling_time, overshoot: float, worsening: bool, eval_cfg) -> str:
    """三级判定：收敛看稳态/调节/超调；发散看持续恶化（窗口均值对比）或大稳态误差；其余振荡。"""
    if (
        ess <= eval_cfg.converged_ess_max
        and settling_time is not None
        and settling_time <= eval_cfg.converged_settle_max
        and overshoot < eval_cfg.converged_overshoot_max
    ):
        return "converged"
    if worsening or ess > eval_cfg.diverged_ess_min:
        return "diverged"
    return "oscillating"