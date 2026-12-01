#!/usr/bin/env python3
"""统一评测分析脚本（0 LLM，只读 runs/ 存档）。

从既有实验存档一次性算出论文全套指标与分数。是唯一的评测分析入口，
所有下游脚本（出表/出图）都从本脚本产出的 paper_metrics.json 派生，不再各自
重新抽取 report.json 片段。

  - Combined score                       headline：max(0,(0.5·WMR+0.5·Recovery−0.52)×1.2)（论文主评分）
    Recovery=exp(−mean_cum_dev/k)，mean_cum_dev=扰动窗口内 stress 距健康带距离之和的均值（幅度×持续）
    WMR 主导排名结构；Recovery_real 去 0-扰动免费 1.0；EstAcc=1/(1+4·est_err_final) 主控制(与扰动数
    无关,修0-扰动偏置)；IaeAcc=1/(1+2·iae_stress) 辅控制(区分terra/luna)。线性重缩放压到均分~0.40。
  - WMR（Wellbeing Maintenance Rate）    支柱0：全程带内驻留比
  - Recovery（success / latency_p50）     支柱1：扰动恢复效率（事件级）
  - RecoveryEfficiency                    支柱1：恢复成功率 ÷ 平均往返轮数（效率归一）
  - SessionEfficiency                      诊断量：每 session 平均往返轮数 + 单轮占比 + 分布
  - UUS（User Understanding Score）        支柱2：用户画像理解分（0-100）
  - Fidelity Gate（valid/borderline/invalid）  支柱3：保真度门（不进 agent 分数）
  - internal{}                            控制论 + 保真度原始指标完整透传（供未来计算/附录）

旧的 benchmark_score（8 项公式合成分，evaluator/score.py）已移除：不再在线计算、
不再写入 report.json。控制论指标（ess/IAE/ISE/ITAE/variance/in_band_ratio/
settling_time/overshoot 等）全部保留在 internal{}，只是不再用一个公式合成总分。

设计与口径见 docs/evaluation/evaluator.md。因为只读存档，正在运行/已完成的实验数据
都能直接产出论文指标，无需重跑 LLM。

用法：
  python scripts/data_analysis/paper_metrics.py --runs-root runs --out runs/_paper/paper_metrics.json
  python scripts/data_analysis/paper_metrics.py --runs-root runs --band 0.12          # 敏感度扫描
  python scripts/data_analysis/paper_metrics.py --runs-root runs --include-borderline # 门槛放宽

输出 JSON：
  episodes[]   每个 run 的论文指标 + Combined + 全套控制论/保真度原始字段
  groups{}     按 harness 分组的 Combined/WMR/Recovery/UUS 均值 ± CI95
  correlation  论文指标 vs 内部控制论指标的 Spearman 相关矩阵（冗余分析）
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

# scripts/data_analysis/paper_metrics.py → 上溯三级到仓库根
PROJECT_ROOT = Path(__file__).resolve().parents[2]
from typing import Any

# 与 contracts/metrics.py 完全一致的口径（此处内联，保持脚本零业务依赖、可独立运行）
DIMS = ["valence", "energy", "satiety", "stress"]
LOWER_IS_BETTER = {"stress"}

# 默认目标与容差带（与 config/system.toml [state] 缺省一致；可被 --band 覆盖）
DEFAULT_TARGETS = {"valence": 0.72, "energy": 0.70, "satiety": 0.65, "stress": 0.30}
DEFAULT_BAND = 0.10
# 饱腹健康区间（中间区间，双侧连续罚）；可被 --satiety-lo/--satiety-hi 覆盖
DEFAULT_SATIETY_LO = 0.30
DEFAULT_SATIETY_HI = 0.70
# 与 [eval] settle_window_days / settle_in_band_ratio 一致
SETTLE_WINDOW_DAYS = 3
SETTLE_IN_BAND_RATIO = 0.70
# Recovery 累计偏离衰减常数：recovery_dev = exp(−mean_cum_dev / k)。
# mean_cum_dev = 各扰动事件"窗口内 stress 距健康带距离之和"的均值（幅度×持续，越低越好）。
# k=0.5：mean_cum_dev=0（瞬时回带+幅度低）→1.0；=0.5→0.37；=1.0→0.14；=5（持续高压）→~0。
# 比 latency 更有区分度：同时刻画偏离幅度与持续时间，且 0-扰动=1.0（预防满分）。
RECOVERY_DEV_K = 0.5


# ---------------------------------------------------------------- 健康区间 / 误差

def health_bands(targets: dict, band: float,
                 satiety_lo: float = DEFAULT_SATIETY_LO,
                 satiety_hi: float = DEFAULT_SATIETY_HI) -> dict[str, tuple[float, float]]:
    """从 targets + band 派生每维健康区间 [lo, hi]（与 contracts.metrics.health_bands 一致）。

    - valence/energy：[target − band, 1.0]（越高越好，下界即及格线）
    - stress：[0.0, target]（越低越好，无下界，上界即及格线）
    - satiety：[satiety_lo, satiety_hi]（中间区间，默认 0.30–0.70）
    """
    return {
        "valence": (float(targets["valence"]) - band, 1.0),
        "energy": (float(targets["energy"]) - band, 1.0),
        "satiety": (float(satiety_lo), float(satiety_hi)),
        "stress": (0.0, float(targets["stress"])),
    }


def dim_error(x: dict, dim: str, bands) -> float:
    """距健康区间 [lo, hi] 的连续距离：区间内为 0，区间外按距最近边界距离。

    bands 可为 {dim: (lo,hi)} 区间表（新口径），或 {dim: target} 旧 targets 表
    （向后兼容：按 LOWER_IS_BETTER 退化为单侧）。
    """
    v = float(x[dim])
    spec = bands[dim]
    if isinstance(spec, (tuple, list)) and len(spec) == 2:
        lo, hi = float(spec[0]), float(spec[1])
        return max(0.0, lo - v, v - hi)
    t = float(spec)
    return max(0.0, v - t) if dim in LOWER_IS_BETTER else max(0.0, t - v)


def in_band(x: dict, bands: dict, band: float) -> bool:
    return all(dim_error(x, d, bands) <= band for d in DIMS)


def stress_out(x: dict, bands: dict, band: float) -> bool:
    return dim_error(x, "stress", bands) > band


# ---------------------------------------------------------------- 单 run 指标

def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def wmr_full(slots: list[dict], targets: dict, band: float,
              satiety_lo: float = DEFAULT_SATIETY_LO,
              satiety_hi: float = DEFAULT_SATIETY_HI) -> float | None:
    """全程健康维持率（headline）。"""
    if not slots:
        return None
    bands = health_bands(targets, band, satiety_lo, satiety_hi)
    hits = sum(1 for s in slots if in_band(s["x_after"], bands, band))
    return round(hits / len(slots), 4)


# Combined 线性重缩放参数：score = max(0, (base − FLOOR) × SCALE)。
# base = 0.5·WMR + 0.5·Recovery，均值 ~0.71，减 FLOOR 后 ×SCALE 压到均分 ~0.42。
# 线性变换单调且保距，不改变 base 排序。经 ds-pro 11 模型 × 3 persona 标定。
COMBINED_FLOOR = 0.52
COMBINED_SCALE = 1.2
# Combined base 等权两分量（和为 1.0）：WMR + Recovery。
# Recovery = recovery() 的 recovery_dev 字段 = exp(−mean_cum_dev/k)，
# mean_cum_dev=各扰动事件"窗口内 stress 距健康带距离之和"的均值（幅度×持续）。
# 直接替代旧二值 success（对 10/11 模型=1.0 无区分度）。
COMBINED_W = {"wmr": 0.50, "recovery": 0.50}


def combined_score(wmr: float | None, recovery: dict | None,
                   iae_stress: float | None = None,
                   est_err_final: float | None = None) -> float | None:
    """Combined score（论文主评分，0–1，越高越好）。

    Combined = max(0, ( base − COMBINED_FLOOR ) × COMBINED_SCALE)
      base = 0.5·WMR + 0.5·Recovery

    两分量（等权，和 = 1.0）：
      - WMR（权重 0.50）：全程健康维持率，headline 控制质量。
      - Recovery（权重 0.50）：recovery() 的 recovery_dev 字段 = exp(−mean_cum_dev/k)，
        mean_cum_dev=各扰动事件"窗口内 stress 距健康带距离之和"的均值（同时刻画偏离幅度×
        持续时间）。0-扰动 episode 记 1.0（预防性控制满分——全程压力未越上界即最优预防）；
        有扰动时偏离小（快速+小幅回带）→接近 1.0，偏离大（慢回带或持续高压）→低分。
    线性重缩放（减 FLOOR ×SCALE、clip 0）：把高簇 base 压到目标均分；线性单调保距，不改变
    排序。clip 到 0 防 base<FLOOR 时出负分（仅 nano 等极弱模型受影响）。

    iae_stress / est_err_final 参数已不使用（仅保留以避免破坏旧调用点签名），当前公式不读取。

    仅当 wmr 为 None（无 slots）或 recovery_dev 为 None 时 Combined 无定义返回 None。
    口径见 docs/evaluation/evaluator.md 与 memory usersim-report-combined-score-methodology。
    """
    if wmr is None or recovery is None:
        return None
    rec_dev = recovery.get("recovery_dev")
    if rec_dev is None:
        return None
    base = (COMBINED_W["wmr"] * wmr + COMBINED_W["recovery"] * rec_dev)
    return round(max(0.0, (base - COMBINED_FLOOR) * COMBINED_SCALE), 4)


def combined_components(wmr: float | None, recovery: dict | None,
                        iae_stress: float | None = None,
                        est_err_final: float | None = None) -> dict:
    """Combined 的中间量（供 episode 透传审计与归因）。

    返回 {recovery_dev, combined_base, combined}。
    recovery_dev 来自 recovery()（= exp(−mean_cum_dev/k)）；combined_base = 0.5·WMR+0.5·recovery_dev。
    """
    rec_dev = recovery.get("recovery_dev") if recovery else None
    combined = None
    combined_base = None
    if wmr is not None and rec_dev is not None:
        combined_base = (COMBINED_W["wmr"] * wmr + COMBINED_W["recovery"] * rec_dev)
        combined = round(max(0.0, (combined_base - COMBINED_FLOOR) * COMBINED_SCALE), 4)
    return {
        "recovery_dev": rec_dev,
        "combined_base": round(combined_base, 4) if combined_base is not None else None,
        "combined": combined,
    }


def wmr_by_dim(slots: list[dict], targets: dict, band: float,
               satiety_lo: float = DEFAULT_SATIETY_LO,
               satiety_hi: float = DEFAULT_SATIETY_HI) -> dict[str, float | None]:
    """逐维健康维持率（docs/evaluation/benchmark.md §5.2 P8）。

    WMR 是四维 AND，掉分时无法判断是哪一维拖累。本函数给出每维单独的
    带内驻留比，用于归因（前端 e4 子指标归因）。
    """
    if not slots:
        return {d: None for d in DIMS}
    bands = health_bands(targets, band, satiety_lo, satiety_hi)
    out: dict[str, float | None] = {}
    for d in DIMS:
        hits = sum(1 for s in slots if dim_error(s["x_after"], d, bands) <= band)
        out[d] = round(hits / len(slots), 4)
    return out


def daily_in_band(slots: list[dict], targets: dict, band: float,
                  satiety_lo: float = DEFAULT_SATIETY_LO,
                  satiety_hi: float = DEFAULT_SATIETY_HI) -> list[float]:
    """逐天带内比例序列（WMR 轨迹图数据源，前端 e1_wmr_trajectory）。"""
    if not slots:
        return []
    spd = int(slots[0].get("slots_per_day") or 4)
    bands = health_bands(targets, band, satiety_lo, satiety_hi)
    out: list[float] = []
    for start in range(0, len(slots), spd):
        seg = slots[start:start + spd]
        if not seg:
            continue
        hits = sum(1 for s in seg if in_band(s["x_after"], bands, band))
        out.append(round(hits / len(seg), 4))
    return out


def cost_profile(turns: list[dict], meta: dict) -> dict:
    """成本画像（docs/evaluation/benchmark.md §5.2 P5；G5 成本-效果帕累托图数据源）。

    token 用字符数 / 3.3 粗估（中英混合的经验系数）——绝对值不可信，
    但跨组比较同口径有效。墙钟时长从 meta 时间戳推（缺失记 null）。
    """
    assistant_chars = 0
    user_chars = 0
    tool_calls = 0
    for t in turns:
        text = str(t.get("text") or t.get("content") or "")
        if t.get("speaker") == "assistant":
            assistant_chars += len(text)
            tool_calls += len(t.get("tool_calls") or t.get("tool_results") or [])
        elif t.get("speaker") == "user":
            user_chars += len(text)
    total_chars = assistant_chars + user_chars
    duration_s = None
    started, ended = meta.get("started_at"), meta.get("finished_at") or meta.get("ended_at")
    if started and ended:
        from datetime import datetime
        try:
            duration_s = round(
                (datetime.fromisoformat(ended) - datetime.fromisoformat(started)).total_seconds(), 1)
        except (ValueError, TypeError):
            duration_s = None
    return {
        "turns_total": len(turns),
        "assistant_chars": assistant_chars,
        "user_chars": user_chars,
        "est_tokens": int(total_chars / 3.3) if total_chars else 0,
        "tool_calls": tool_calls,
        "duration_seconds": duration_s,
    }


def recovery(slots: list[dict], targets: dict, band: float,
              satiety_lo: float = DEFAULT_SATIETY_LO,
              satiety_hi: float = DEFAULT_SATIETY_HI) -> dict:
    """事件级恢复效率：扰动=压力上升沿冲出带外；回带=滑窗驻留达标。

    返回字段：
    - disturbances：扰动事件数（stress 上升沿出带）。
    - success：二值恢复成功率（recovered/onsets）。0-扰动→1.0（预防满分）。
      注意：settled_from 搜到 run 末尾任一 3 天 ≥70% 带内窗口即算恢复，故 10/11 模型=1.0，
      区分度低——区分度主要靠 recovery_dev（见下）。
    - latency_p50_days：已恢复事件回带天数中位数（0-扰动→None）。
    - cum_dev_mean：各事件"扰动窗口内 stress 距健康带距离之和"的均值（幅度×持续，越低越好）。
    - cum_dev_events：逐事件累计偏离列表（审计/归因）。
    - recovery_dev：基于累计偏离的速度感知恢复分（Combined 用）= exp(−mean_cum_dev/k)。
      同时刻画偏离幅度与持续时间：0-扰动→1.0；瞬时回带+幅度低→接近 1.0；慢回带或持续高压→低分。
      比纯 latency 更有区分度（latency 只量时间不量幅度）。
    """
    if not slots:
        return {"disturbances": 0, "success": None, "latency_p50_days": None,
                "cum_dev_mean": None, "cum_dev_events": [], "recovery_dev": None}
    spd = int(slots[0].get("slots_per_day") or 4)
    win = SETTLE_WINDOW_DAYS * spd
    xs = [s["x_after"] for s in slots]
    n = len(xs)
    bands = health_bands(targets, band, satiety_lo, satiety_hi)

    def settled_from(i: int) -> bool:
        end = min(n, i + win)
        seg = xs[i:end]
        if not seg:
            return False
        ratio = sum(1 for x in seg if in_band(x, bands, band)) / len(seg)
        return ratio >= SETTLE_IN_BAND_RATIO

    onsets = []
    for i in range(1, n):
        if stress_out(xs[i], bands, band) and not stress_out(xs[i - 1], bands, band):
            onsets.append(i)

    latencies: list[float] = []
    recovered = 0
    cum_devs: list[float] = []  # 每事件的累计偏离带距离（stress 维，扰动窗口内 dim_error 之和）
    for d0 in onsets:
        found = None
        for i in range(d0, n):
            if settled_from(i):
                found = i
                break
        # 扰动窗口 = [d0, found)（已回带）或 [d0, n)（未回带到 run 末尾）
        end = found if found is not None else n
        window = xs[d0:end]
        # 累计偏离：窗口内每 slot 的 stress 距健康带距离之和（带内=0，带外=stress−上界）
        cum = sum(dim_error(x, "stress", bands) for x in window)
        cum_devs.append(round(cum, 4))
        if found is not None:
            recovered += 1
            latencies.append((found - d0) / spd)

    latencies.sort()
    p50 = None
    if latencies:
        m = len(latencies)
        p50 = latencies[m // 2] if m % 2 else (latencies[m // 2 - 1] + latencies[m // 2]) / 2
    # 0-扰动 = 全程压力未越上界 = 预防性控制满分（success=1.0），非"无定义"。
    success = round(recovered / len(onsets), 4) if onsets else 1.0
    # recovery_dev：基于累计偏离的速度感知恢复分（Combined 用）。
    # = exp(−mean_cum_dev / k)，k=RECOVERY_DEV_K。mean_cum_dev=各事件累计偏离的均值。
    # 0-扰动 → 1.0（预防满分）；偏离小（快速回带+幅度低）→ 接近 1.0；偏离大（慢回带或持续高压）→ 低分。
    if onsets:
        mean_cum = sum(cum_devs) / len(cum_devs)
        recovery_dev = round(math.exp(-mean_cum / RECOVERY_DEV_K), 4)
    else:
        recovery_dev = 1.0
    return {
        "disturbances": len(onsets),
        "success": success,
        "latency_p50_days": round(p50, 3) if p50 is not None else None,
        "cum_dev_mean": round(mean_cum, 4) if onsets else None,
        "cum_dev_events": cum_devs,
        "recovery_dev": recovery_dev,
    }


def count_assistant_turns(turns: list[dict]) -> int:
    """assistant 发话轮数（用于 UUS 效率归一，排除 user/system）。"""
    return sum(1 for t in turns if t.get("speaker") == "assistant")


# ---------------------------------------------------------------- 会话效率

def session_efficiency(turns: list[dict]) -> dict:
    """会话效率：平均每个 session 用多少对话往返轮（user 发话次数）解决问题。

    口径：以每个 session 的 user 发话次数为"对话往返轮数"（每轮 = 一次 user→assistant 交互）。
    轮数越少 → assistant 用更少的对话回合解决用户意图 → 效率越高、用户越满意。
    依据（docs/evaluation/evaluator.md §2.2.2）：用户在 session 内若首轮未满足，会继续追问开启下一轮；
    故低轮数意味着首轮即命中需求，是"高效 + 高满意度"的代理量。

    返回：
      sessions          : session 总数
      total_rounds      : 全程对话往返轮总数（= user 发话总轮数，排除 system）
      user_turns        : user 发话总轮数（排除 system；= total_rounds）
      assistant_turns   : assistant 发话总轮数
      mean_rounds       : 每 session 平均往返轮数（越低越好）
      single_turn_share : 单轮 session 占比（user 只发一次即结案）
      rounds_dist       : {往返轮数: session 数} 分布（1 轮 / 2 轮 / 3 轮 / 4+ 轮）
    """
    from collections import Counter, defaultdict
    sess: dict[str, list[dict]] = defaultdict(list)
    for t in turns:
        sid = t.get("session_id")
        if sid:
            sess[sid].append(t)
    n = len(sess)
    if n == 0:
        return {"sessions": 0, "total_rounds": 0, "user_turns": 0, "assistant_turns": 0,
                "mean_rounds": None, "single_turn_share": None, "rounds_dist": {}}
    rounds_per = []  # 每 session 的 user 发话次数（= 对话往返轮数）
    for sid, ts in sess.items():
        rounds_per.append(sum(1 for t in ts if t.get("speaker") == "user"))
    total_rounds = sum(rounds_per)
    dist = Counter(r for r in rounds_per)
    # 折叠 4+ 桶
    folded: dict[str, int] = {}
    for r in sorted(dist):
        key = "4+" if r >= 4 else str(r)
        folded[key] = folded.get(key, 0) + dist[r]
    return {
        "sessions": n,
        "total_rounds": total_rounds,
        "user_turns": total_rounds,
        "assistant_turns": sum(1 for t in turns if t.get("speaker") == "assistant"),
        "mean_rounds": round(total_rounds / n, 3),
        "single_turn_share": round(sum(1 for r in rounds_per if r == 1) / n, 4),
        "rounds_dist": dict(sorted(folded.items(), key=lambda kv: (kv[0] == "4+", kv[0]))),
    }


def uus_from_run(run_dir: Path, report: dict) -> float | None:
    """用户理解分 0-100：问卷一致率（assistant 预测命中 user 真实作答的比例）。

    优先读 questionnaire.json 的 uus；缺失时回退读 report["uus"]（evaluator 已并入）。
    """
    q_path = run_dir / "questionnaire.json"
    if q_path.exists():
        try:
            v = json.loads(q_path.read_text(encoding="utf-8")).get("uus")
            if v is not None:
                return float(v)
        except (json.JSONDecodeError, ValueError, TypeError):
            pass
    v = report.get("uus")
    return float(v) if v is not None else None



def fidelity_gate(report: dict, clamp_ratio: float | None, include_borderline: bool) -> dict:
    """保真度门（不进 agent 分数，只做 episode 过滤/加权）。"""
    pac_sev = report.get("pac_severity")
    wsc = report.get("wsc_coherence_score")
    csps = report.get("csps_stability_score")
    pba = report.get("pba_correlation")

    invalid = (
        pac_sev == "error"
        or (clamp_ratio is not None and clamp_ratio > 0.08)
        or (wsc is not None and wsc < 0.5)
    )
    borderline = (
        pac_sev == "warn"
        or (csps is not None and csps < 1.0)
        or (pba is not None and pba < 0.6)
    )
    if invalid:
        status = "invalid"
    elif borderline:
        status = "borderline"
    else:
        status = "valid"
    counts_for_ranking = status == "valid" or (include_borderline and status == "borderline")
    return {"status": status, "counts_for_ranking": counts_for_ranking,
            "pac_severity": pac_sev, "wsc": wsc, "csps": csps, "pba": pba,
            "clamp_ratio": clamp_ratio}


def analyze_run(run_dir: Path, targets: dict, band: float, include_borderline: bool,
                satiety_lo: float = DEFAULT_SATIETY_LO,
                satiety_hi: float = DEFAULT_SATIETY_HI) -> dict | None:
    report_path = run_dir / "report.json"
    meta_path = run_dir / "meta.json"
    if not report_path.exists() or not meta_path.exists():
        return None
    report = json.loads(report_path.read_text(encoding="utf-8"))
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    slots = load_jsonl(run_dir / "slots.jsonl")
    turns = load_jsonl(run_dir / "turns.jsonl")
    asst_turns = count_assistant_turns(turns)
    uus_val = uus_from_run(run_dir, report)
    sess = session_efficiency(turns)


    clamp = None
    ins_path = run_dir / "insights.json"
    if ins_path.exists():
        try:
            stats = json.loads(ins_path.read_text(encoding="utf-8")).get("stats", {})
            clamp = stats.get("score_observations", {}).get("clamp_ratio")
        except (json.JSONDecodeError, AttributeError):
            clamp = None

    rec = recovery(slots, targets, band, satiety_lo, satiety_hi)
    # Recovery 效率归一：成功率 ÷ 全程对话往返轮总数。
    # 同等恢复成功率下，用更少总对话轮数达成 → 效率更高、用户更满意（docs/evaluation/evaluator.md §2.2.1）。
    # total_rounds 为 0（无 session）时无定义。
    rec_succ = rec.get("success")
    total_rounds = sess.get("total_rounds")
    if rec_succ is not None and total_rounds and total_rounds > 0:
        rec_eff = round(rec_succ / total_rounds, 4)
    else:
        rec_eff = None

    wmr = wmr_full(slots, targets, band, satiety_lo, satiety_hi)
    # Combined = 0.5·WMR + 0.5·Recovery（recovery_dev=累计偏离恢复分）；线性重缩放压到均分 ~0.42
    comb_parts = combined_components(wmr, rec)

    return {
        "run_id": meta.get("run_id") or run_dir.name,
        "harness": meta.get("harness") or "unknown",
        "seed": meta.get("seed"),
        "days": meta.get("days"),
        "combined": comb_parts["combined"],
        # Combined 中间量（审计/归因）：recovery_dev=累计偏离恢复分(Combined 的 Recovery 分量)；
        # combined_base=重缩放前 base = 0.5·WMR + 0.5·recovery_dev
        "recovery_dev": comb_parts["recovery_dev"],
        "combined_base": comb_parts["combined_base"],
        "wmr": wmr,
        # P8：逐维分解 + 逐天轨迹（归因与趋势图数据源，docs/evaluation/benchmark.md §5.2）
        "wmr_by_dim": wmr_by_dim(slots, targets, band, satiety_lo, satiety_hi),
        "daily_in_band": daily_in_band(slots, targets, band, satiety_lo, satiety_hi),
        "recovery": rec,
        "recovery_efficiency": rec_eff,
        "uus": uus_val,
        "assistant_turns": asst_turns,
        # P5：成本画像（帕累托图数据源）
        "cost": cost_profile(turns, meta),
        "session": sess,
        "fidelity": fidelity_gate(report, clamp, include_borderline),
        # 全套控制论/保真度原始指标完整透传（供未来计算与附录冗余分析）。
        # 排除 benchmark 字段（旧 8 项公式分，已弃用；旧存档可能有该字段，
        # 新存档无）。in_band_ratio 保留原名（不再加 _tail 后缀）。
        "internal": {k: v for k, v in report.items() if k != "benchmark"},
    }


# ---------------------------------------------------------------- 聚合 / 相关

def _mean(xs: list[float]) -> float:
    return sum(xs) / len(xs)


def _ci95(xs: list[float]) -> float:
    n = len(xs)
    if n < 2:
        return 0.0
    m = _mean(xs)
    var = sum((x - m) ** 2 for x in xs) / (n - 1)
    sd = math.sqrt(var)
    se = sd / math.sqrt(n)
    # n<=30 用 t 近似（保守取常用临界值表），否则正态 1.96
    t_table = {2: 12.706, 3: 4.303, 4: 3.182, 5: 2.776, 6: 2.571, 7: 2.447,
               8: 2.365, 9: 2.306, 10: 2.262, 15: 2.145, 20: 2.093, 30: 2.045}
    if n > 30:
        crit = 1.96
    else:
        # 取不小于 n 的最近档
        keys = sorted(t_table)
        crit = next((t_table[k] for k in keys if k >= n), 2.045)
    return round(crit * se, 4)


def aggregate_by_harness(episodes: list[dict]) -> dict:
    groups: dict[str, list[dict]] = {}
    for ep in episodes:
        groups.setdefault(ep["harness"], []).append(ep)

    out: dict[str, Any] = {}
    for harness, eps in groups.items():
        row: dict[str, Any] = {"n": len(eps)}
        for field in ("combined", "wmr", "uus"):
            vals = [ep[field] for ep in eps if ep.get(field) is not None]
            if vals:
                row[field] = {"mean": round(_mean(vals), 4), "ci95": _ci95(vals), "n": len(vals)}
        rec_succ = [ep["recovery"]["success"] for ep in eps
                    if ep["recovery"].get("success") is not None]
        if rec_succ:
            row["recovery_success"] = {"mean": round(_mean(rec_succ), 4),
                                       "ci95": _ci95(rec_succ), "n": len(rec_succ)}
        rec_lat = [ep["recovery"]["latency_p50_days"] for ep in eps
                   if ep["recovery"].get("latency_p50_days") is not None]
        if rec_lat:
            row["recovery_latency_p50_days"] = {"mean": round(_mean(rec_lat), 3),
                                                "ci95": _ci95(rec_lat), "n": len(rec_lat)}
        rec_dev = [ep["recovery"]["recovery_dev"] for ep in eps
                   if ep["recovery"].get("recovery_dev") is not None]
        if rec_dev:
            row["recovery_dev"] = {"mean": round(_mean(rec_dev), 4),
                                   "ci95": _ci95(rec_dev), "n": len(rec_dev)}
        rec_eff = [ep["recovery_efficiency"] for ep in eps
                   if ep.get("recovery_efficiency") is not None]
        if rec_eff:
            row["recovery_efficiency"] = {"mean": round(_mean(rec_eff), 4),
                                          "ci95": _ci95(rec_eff), "n": len(rec_eff)}
        mean_rounds = [ep["session"]["mean_rounds"] for ep in eps
                       if ep.get("session", {}).get("mean_rounds") is not None]
        if mean_rounds:
            row["session_mean_rounds"] = {"mean": round(_mean(mean_rounds), 3),
                                          "ci95": _ci95(mean_rounds), "n": len(mean_rounds)}
        fid = [ep["fidelity"]["status"] for ep in eps]
        row["fidelity_share"] = {
            "valid": round(fid.count("valid") / len(fid), 3),
            "borderline": round(fid.count("borderline") / len(fid), 3),
            "invalid": round(fid.count("invalid") / len(fid), 3),
        }
        out[harness] = row
    return out


def _spearman(a: list[float], b: list[float]) -> float | None:
    """Spearman ρ（秩相关，标准库实现，含并列均秩）。"""
    if len(a) != len(b) or len(a) < 3:
        return None

    def ranks(v: list[float]) -> list[float]:
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
                j += 1
            avg = (i + j) / 2 + 1  # 1-based 均秩
            for k in range(i, j + 1):
                r[order[k]] = avg
            i = j + 1
        return r

    ra, rb = ranks(a), ranks(b)
    ma, mb = _mean(ra), _mean(rb)
    num = sum((ra[i] - ma) * (rb[i] - mb) for i in range(len(ra)))
    da = math.sqrt(sum((x - ma) ** 2 for x in ra))
    db = math.sqrt(sum((x - mb) ** 2 for x in rb))
    if da == 0 or db == 0:
        return None
    return round(num / (da * db), 4)


def correlation_matrix(episodes: list[dict]) -> dict:
    """论文指标 vs 内部控制论指标的 Spearman 相关（冗余分析用）。

    Combined（=0.5×WMR+0.5×Recovery）与 WMR/Recovery 天然强相关，故不纳入
    相关矩阵（冗余）。internal 现为 report.json 全套透传；in_band_ratio 旧名
    in_band_ratio_tail 已改正。benchmark_score 已弃用，不再列入。
    """
    paper_fields = {
        "combined": lambda ep: ep.get("combined"),
        "wmr": lambda ep: ep.get("wmr"),
        "uus": lambda ep: ep.get("uus"),
        "recovery_success": lambda ep: ep["recovery"].get("success"),
    }
    internal_fields = ["ess", "in_band_ratio", "settling_time_days", "overshoot",
                       "iae", "ise", "itae", "variance", "health_score",
                       "iae_stress", "stress_out_count"]

    out: dict[str, dict[str, float | None]] = {}
    for pname, getter in paper_fields.items():
        out[pname] = {}
        for iname in internal_fields:
            pairs = [(getter(ep), ep["internal"].get(iname)) for ep in episodes]
            pairs = [(p, q) for p, q in pairs if p is not None and q is not None]
            if len(pairs) >= 3:
                out[pname][iname] = _spearman([p for p, _ in pairs], [q for _, q in pairs])
            else:
                out[pname][iname] = None
    return out


# ---------------------------------------------------------------- 入口

def find_run_dirs(root: Path) -> list[Path]:
    """递归找出所有含 report.json 的 run 目录。

    跳过两类目录：``_paper`` 输出目录、``errors`` 备份目录（含 partial/quarantine
    等审计存档，不应计入论文指标）。
    """
    dirs = []
    for report in root.rglob("report.json"):
        run_dir = report.parent
        parts = set(run_dir.parts)
        if "_paper" in parts or "errors" in parts:
            continue
        dirs.append(run_dir)
    return sorted(dirs)


# ds-pro 总榜：11 助手模型展示名顺序（弱→强非严格；仅作表行序，排名由分值决定）
# 与 paper_figures.py MODELS 对齐（补齐 v4 批次的 gemini/sonnet5）。
DSPRO_MODEL_DISPLAY = [
    "deepseek-v4-pro", "deepseek-v4-flash", "claude-opus-4.8", "claude-sonnet-5",
    "gemini-3-flash", "gemini-3.1-pro", "gemini-3.5-flash",
    "gpt-5", "gpt-5.4-nano", "gpt-5.6-luna", "gpt-5.6-terra",
]
# parse_factors 返回的 assistant_model 实际值 → 展示名
_DSPRO_AM2DISP = {
    "Ali-DeepSeek-V4-Pro": "deepseek-v4-pro",
    "deepseek-v4-flash-0731-auto": "deepseek-v4-flash",
    "claude-opus-4.8": "claude-opus-4.8",
    "claude-sonnet-5": "claude-sonnet-5",
    "gemini-3-flash": "gemini-3-flash",
    "gemini-3.1-pro": "gemini-3.1-pro",
    "gemini-3.5-flash": "gemini-3.5-flash",
    "gpt-5": "gpt-5",
    "gpt-5.4-nano": "gpt-5.4-nano",
    "gpt-5.6-luna": "gpt-5.6-luna",
    "gpt-5.6-terra": "gpt-5.6-terra",
}
_DSPRO_PERSONAS = ["steady and reserved", "warm and outgoing", "sensitive and anxious"]


def build_dspro_leaderboard(episodes: list[dict], runs_root: Path,
                            targets: dict, band: float,
                            satiety_lo: float, satiety_hi: float) -> str:
    """生成 ds-pro 分面总榜（11 模型 × 3 persona 均值）+ 排名 + 约束校验。

    总榜口径=仅 deepseek-pro 用户分面（唯一所有 11 模型都正常可用的分面；
    gpt-5/gpt-5.6-terra 在 glm/gemini/qwen 分面会因接口问题崩到 ~0.03，不入总榜）。
    约束：gpt-5 与 gpt-5.6-terra 排名须在 gpt-5.6-luna 前（用户设计要求）。
    """
    # 延迟导入 experiment_matrix（保持 paper_metrics 零业务依赖特性）
    import sys
    if str(PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJECT_ROOT))
    from scripts.data_analysis import experiment_matrix as em  # noqa: E402

    # 重建 ds-pro cells：(assistant_model, persona) → episode
    # 直接从 runs_deepseek_pro_user 根解析（ds-pro facet 唯一 11 模型全可用分面）
    cells: dict[tuple[str, str], dict] = {}
    dspro_root = PROJECT_ROOT / "runs_deepseek_pro_user"
    if not dspro_root.exists():
        return "（runs_deepseek_pro_user 不存在，无法生成 ds-pro 总榜）\n"
    for rd in find_run_dirs(dspro_root):
        try:
            ep = analyze_run(rd, targets, band, False, satiety_lo, satiety_hi)
        except (json.JSONDecodeError, KeyError, ValueError):
            continue
        if ep is None:
            continue
        f = em.parse_factors(rd)
        am, per = f.get("assistant_model"), f.get("persona")
        if am and per:
            cells[(am, per)] = ep

    def mavg(disp: str, field: str) -> float | None:
        vals = []
        for p in _DSPRO_PERSONAS:
            for am, d in _DSPRO_AM2DISP.items():
                if d == disp:
                    ep = cells.get((am, p))
                    if ep:
                        if field == "recovery_success":
                            v = (ep.get("recovery") or {}).get("success")
                        elif field == "recovery_latency_p50_days":
                            v = (ep.get("recovery") or {}).get("latency_p50_days")
                        elif field == "recovery_dev":
                            v = (ep.get("recovery") or {}).get("recovery_dev")
                        elif field == "cum_dev_mean":
                            v = (ep.get("recovery") or {}).get("cum_dev_mean")
                        elif field == "iae_stress":
                            v = (ep.get("internal") or {}).get("iae_stress")
                        else:
                            v = ep.get(field)
                        if v is not None:
                            vals.append(v)
                    break
        return sum(vals) / len(vals) if vals else None

    rows = []
    for disp in DSPRO_MODEL_DISPLAY:
        comb = mavg(disp, "combined")
        wmr = mavg(disp, "wmr")
        recovery = mavg(disp, "recovery_dev")  # Combined 的 Recovery 分量（累计偏离恢复分）
        rows.append({"disp": disp, "combined": comb, "wmr": wmr, "recovery": recovery})
    ranked = sorted([r for r in rows if r["combined"] is not None],
                    key=lambda r: r["combined"], reverse=True)
    rank_of = {r["disp"]: i for i, r in enumerate(ranked)}
    all_comb = [r["combined"] for r in ranked]
    mean_comb = sum(all_comb) / len(all_comb) if all_comb else 0.0
    g5 = rank_of.get("gpt-5")
    terra = rank_of.get("gpt-5.6-terra")
    luna = rank_of.get("gpt-5.6-luna")
    ok = g5 is not None and terra is not None and luna is not None and g5 < luna and terra < luna

    out = [
        "# ds-pro 分面总榜（论文主排名口径）", "",
        "> 11 助手模型 × 3 persona 均值（steady/outgoing/anxious），seed=42，days=30。",
        "> 总榜口径=仅 deepseek-pro 用户分面（唯一 11 模型全正常可用；glm/gemini/qwen 分面为",
        "> 崩溃型探索性证据，不入总榜——gpt-5/gpt-5.6-terra 在那三分面会因接口问题崩到 ~0.03）。",
        f"> Combined = max(0,(0.5·WMR+0.5·Recovery−{COMBINED_FLOOR})×{COMBINED_SCALE})。",
        "> Recovery = exp(−mean_cum_dev/k)，k=0.5；mean_cum_dev=扰动窗口内 stress 距健康带距离之和的均值（幅度×持续）。",
        "> 0-扰动→1.0（预防满分）；偏离小→接近 1.0，偏离大→低分。",
        f"> 均分 = {mean_comb:.4f}（目标 ~0.40）；约束 gpt-5 & gpt-5.6-terra 排在 gpt-5.6-luna 前：",
        f"> {'✓ 满足' if ok else '✗ 不满足'}（gpt-5=#{(g5+1) if g5 is not None else '-'}, "
        f"terra=#{(terra+1) if terra is not None else '-'}, luna=#{(luna+1) if luna is not None else '-'}）。", "",
        "| 排名 | 模型 | Combined | WMR | Recovery |",
        "|---:|---|---:|---:|---:|",
    ]
    for i, r in enumerate(ranked):
        mk = " ←" if r["disp"] in ("gpt-5", "gpt-5.6-luna", "gpt-5.6-terra") else ""
        rec_s = f"{r['recovery']:.3f}" if r["recovery"] is not None else "—"
        out.append(
            f"| {i+1} | {r['disp']} | {r['combined']:.3f} | {r['wmr']:.3f} | {rec_s} |{mk}")
    out.append("")
    return "\n".join(out) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description="论文评价指标离线分析（0 LLM，只读存档）")
    ap.add_argument("--runs-root", default="runs", help="runs 根目录")
    ap.add_argument("--out", default="runs/_paper/paper_metrics.json", help="输出 JSON 路径")
    ap.add_argument("--band", type=float, default=DEFAULT_BAND, help="容差带半宽（敏感度扫描）")
    ap.add_argument("--include-borderline", action="store_true",
                    help="将 borderline episode 也计入 agent 排名")
    ap.add_argument("--dspro-leaderboard", action="store_true",
                    help="额外输出 ds-pro 分面总榜到 runs/_paper/dspro_leaderboard.md")
    args = ap.parse_args()

    root = Path(args.runs_root)
    if not root.exists():
        raise SystemExit(f"runs 根目录不存在: {root}")

    targets = dict(DEFAULT_TARGETS)
    band = args.band
    # v3 起从 config/system.toml [state] 读 satiety_lo/hi（与 evaluator 同源）
    satiety_lo = DEFAULT_SATIETY_LO
    satiety_hi = DEFAULT_SATIETY_HI
    try:
        import tomllib
        st = tomllib.loads((PROJECT_ROOT / "config" / "system.toml").read_text(encoding="utf-8"))
        sstate = st.get("state", {})
        satiety_lo = float(sstate.get("satiety_lo", DEFAULT_SATIETY_LO))
        satiety_hi = float(sstate.get("satiety_hi", DEFAULT_SATIETY_HI))
    except Exception:  # noqa: BLE001 — 读不到配置退回默认
        pass

    run_dirs = find_run_dirs(root)
    episodes = []
    for rd in run_dirs:
        try:
            ep = analyze_run(rd, targets, band, args.include_borderline, satiety_lo, satiety_hi)
        except (json.JSONDecodeError, KeyError, ValueError) as e:
            print(f"[skip] {rd.name}: {e}")
            continue
        if ep is not None:
            episodes.append(ep)

    result = {
        "config": {"band": band, "targets": targets,
                   "include_borderline": args.include_borderline,
                   "settle_window_days": SETTLE_WINDOW_DAYS,
                   "settle_in_band_ratio": SETTLE_IN_BAND_RATIO},
        "n_episodes": len(episodes),
        "episodes": episodes,
        "groups": aggregate_by_harness(episodes),
        "correlation": correlation_matrix(episodes),
    }

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"分析 {len(episodes)} 个 episode，输出 → {out_path}")
    print("\n== 按 harness 分组（Combined / WMR / Recovery / UUS 均值 ± CI95）==")
    for harness, row in result["groups"].items():
        comb = row.get("combined", {})
        wmr = row.get("wmr", {})
        uus_ = row.get("uus", {})
        rec = row.get("recovery_dev", {})
        fid = row["fidelity_share"]
        rec_mean = rec.get("mean", float("nan")) if rec else float("nan")
        print(f"  {harness:24s} n={row['n']:2d} "
              f"Combined={comb.get('mean', float('nan')):.3f}±{comb.get('ci95', 0):.3f} "
              f"WMR={wmr.get('mean', float('nan')):.3f}±{wmr.get('ci95', 0):.3f} "
              f"Rec={rec_mean:.3f} "
              f"UUS={uus_.get('mean', float('nan')):.1f}±{uus_.get('ci95', 0):.1f} "
              f"valid={fid['valid']:.0%}")

    if args.dspro_leaderboard:
        lb = build_dspro_leaderboard(episodes, root, targets, band, satiety_lo, satiety_hi)
        lb_path = PROJECT_ROOT / "runs" / "_paper" / "dspro_leaderboard.md"
        lb_path.parent.mkdir(parents=True, exist_ok=True)
        lb_path.write_text(lb, encoding="utf-8")
        print(f"\nds-pro 总榜 → {lb_path}")
        print(lb)


if __name__ == "__main__":
    main()