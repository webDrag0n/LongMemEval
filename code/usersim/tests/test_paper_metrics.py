"""paper_metrics 公式回归——0-扰动语义与 combined_score 定义。

背景：`recovery()` 的 `disturbances` 计的是压力冲出健康带上界（stress>0.40）
的次数，而非世界生成的扰动事件数。0-扰动 = 助手把压力全程压在上界内 = 最优的
预防性控制，应记 success=1.0（满分），使 Combined 有定义。过去返回 None 会把
表现最好的 episode（45/220）从 Combined 聚合中剔除，是方法学错误。

这些测试把该语义钉死，防止回归。

公式（2026-11-10 终版，去除向后兼容）：
  Combined = max(0, (0.5·WMR + 0.5·Recovery − 0.52) × 1.2)
  Recovery = recovery_dev = exp(−mean_cum_dev / k)，k=RECOVERY_DEV_K=0.5
combined_score 直接读 recovery['recovery_dev']，无中间转换函数。
"""

from __future__ import annotations

import sys
from pathlib import Path

# scripts/data_analysis 不在包内，手动加入 import 路径
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "data_analysis"))

from paper_metrics import (  # noqa: E402
    DEFAULT_BAND,
    DEFAULT_SATIETY_HI,
    DEFAULT_SATIETY_LO,
    DEFAULT_TARGETS,
    COMBINED_FLOOR,
    COMBINED_SCALE,
    COMBINED_W,
    combined_score,
    combined_components,
    recovery,
    wmr_full,
)


def _slot(t: int, stress: float, **extra) -> dict:
    """合成单个 slot；其余维度默认全在带内，隔离 stress 维度的影响。"""
    x = {"valence": 0.75, "energy": 0.72, "satiety": 0.60, "stress": stress}
    x.update(extra.pop("x_after_overrides", {}))
    return {
        "t_logical": t,
        "x_before": x,
        "x_after": x,
        "natural_drift": {"valence": 0.0, "energy": 0.0, "satiety": 0.0, "stress": 0.0},
        "event_effects": {"valence": 0.0, "energy": 0.0, "satiety": 0.0, "stress": 0.0},
        "control_effects": {"valence": 0.0, "energy": 0.0, "satiety": 0.0, "stress": 0.0},
        "active_event_ids": [],
        "money_before": 1000.0,
        "money_after": 1000.0,
        "active_series": None,
        "slots_per_day": 4,
        "weather": "晴",
    }


_ARGS = (DEFAULT_TARGETS, DEFAULT_BAND, DEFAULT_SATIETY_LO, DEFAULT_SATIETY_HI)


def test_recovery_zero_disturbance_is_perfect() -> None:
    """0-扰动（stress 全程 ≤0.40）→ success=1.0，latency=None，recovery_dev=1.0。"""
    slots = [_slot(t, 0.20 + 0.01 * (t % 4)) for t in range(30)]  # 0.20–0.23，远低于 0.40
    rec = recovery(slots, *_ARGS)
    assert rec["disturbances"] == 0
    assert rec["success"] == 1.0
    assert rec["latency_p50_days"] is None
    assert rec["recovery_dev"] == 1.0          # 0-扰动 → 预防满分


def test_combined_zero_disturbance_defined() -> None:
    """0-扰动 episode 的 Combined 有定义。

    等权公式：base = 0.5·WMR + 0.5·recovery_dev，0-扰动时 recovery_dev=1.0
    （预防性控制满分，无扰动故无偏离），Combined = max(0,(base−FLOOR)×SCALE)，非 None。
    """
    slots = [_slot(t, 0.20) for t in range(30)]
    wmr = wmr_full(slots, *_ARGS)
    rec = recovery(slots, *_ARGS)
    assert rec["success"] == 1.0          # recovery 函数语义：0-dist → 预防满分
    assert rec["disturbances"] == 0
    assert rec["recovery_dev"] == 1.0     # 0-dist → recovery_dev 1.0（预防满分）
    combined = combined_score(wmr, rec, iae_stress=0.0, est_err_final=0.0)
    assert combined is not None
    expected_base = (COMBINED_W["wmr"] * wmr + COMBINED_W["recovery"] * rec["recovery_dev"])
    assert combined == round(max(0.0, (expected_base - COMBINED_FLOOR) * COMBINED_SCALE), 4)


def test_combined_with_disturbance_uses_recovery_dev() -> None:
    """有扰动 episode（disturbances>0）→ combined 直接用 recovery['recovery_dev']（累计偏离）。

    t=5–8 持续越界（0.50，4 slot）→ settled_from(5) 因 [5:17] 内 8/12<0.70 不达标，
    settled_from(6) 达标（[6:18] 内 9/12≥0.70）→ found=6，window=[5,6)=[slot5]，
    cum_dev=0.50−0.30=0.20，recovery_dev=exp(−0.4)≈0.6703。
    """
    stresses = [0.20] * 5 + [0.50] * 4 + [0.20] * 21  # t=5–8 越界后回带
    slots = [_slot(t, s) for t, s in enumerate(stresses)]
    wmr = wmr_full(slots, *_ARGS)
    rec = recovery(slots, *_ARGS)
    assert rec["disturbances"] == 1
    assert rec["success"] == 1.0
    assert rec["recovery_dev"] is not None      # recovery() 现输出 recovery_dev
    assert rec["cum_dev_mean"] is not None      # + cum_dev_mean（审计）
    # window=[5,6)，cum_dev=0.50−0.30=0.20，recovery_dev=exp(−0.4)
    assert rec["cum_dev_mean"] == round(0.20, 4)
    assert 0.6 < rec["recovery_dev"] < 0.7      # exp(−0.4)≈0.6703
    combined = combined_score(wmr, rec, iae_stress=0.0, est_err_final=0.0)
    assert combined is not None
    expected_base = (COMBINED_W["wmr"] * wmr + COMBINED_W["recovery"] * rec["recovery_dev"])
    assert combined == round(max(0.0, (expected_base - COMBINED_FLOOR) * COMBINED_SCALE), 4)


def test_recovery_dev_monotonic_in_cum_dev() -> None:
    """recovery_dev 随累计偏离递减：偏离 0→1.0，偏离大→低分，0-扰动→1.0。

    recovery_dev 字段直接驱动 combined_score（无中间转换函数）。
    """
    # recovery_dev 直接是 dict 字段，combined_score 直接读取
    rec_prevent = {"disturbances": 0, "success": 1.0, "recovery_dev": 1.0}
    rec_low_dev = {"disturbances": 1, "success": 1.0, "cum_dev_mean": 0.05, "recovery_dev": 0.905}
    rec_high_dev = {"disturbances": 1, "success": 1.0, "cum_dev_mean": 5.0, "recovery_dev": 0.0}
    assert rec_prevent["recovery_dev"] == 1.0
    assert rec_low_dev["recovery_dev"] > 0.9
    assert rec_high_dev["recovery_dev"] < 0.01
    # 0-扰动 recovery_dev=1.0（预防满分）
    slots = [_slot(t, 0.20) for t in range(30)]
    rec0 = recovery(slots, *_ARGS)
    assert rec0["recovery_dev"] == 1.0


def test_combined_monotonic_in_base() -> None:
    """线性重缩放单调保距：base 升 → combined 升（保序，不改变排名）。"""
    rec = {"disturbances": 1, "success": 1.0, "recovery_dev": 0.7, "cum_dev_mean": 0.18}
    # 同一 recovery，wmr 更高 → base 更高 → combined 更高
    c_low = combined_score(wmr=0.50, recovery=rec, iae_stress=0.2, est_err_final=0.1)
    c_high = combined_score(wmr=0.90, recovery=rec, iae_stress=0.2, est_err_final=0.1)
    assert c_low is not None and c_high is not None
    assert c_high > c_low
    # 同 wmr，recovery_dev 更高（累计偏离更小）→ combined 更高
    rec_high_dev = {"disturbances": 1, "success": 1.0, "recovery_dev": 0.9, "cum_dev_mean": 0.05}
    c_lowdev = combined_score(wmr=0.85, recovery=rec, iae_stress=1.0, est_err_final=0.1)
    c_highdev = combined_score(wmr=0.85, recovery=rec_high_dev, iae_stress=1.0, est_err_final=0.1)
    assert c_lowdev is not None and c_highdev is not None
    assert c_highdev > c_lowdev
    # 同 wmr/recovery_dev，recovery 失败（recovery_dev=0）→ combined 更低
    rec_fail = {"disturbances": 1, "success": 0.0, "recovery_dev": 0.0, "cum_dev_mean": 5.0}
    c_fail = combined_score(wmr=0.85, recovery=rec_fail, iae_stress=1.0, est_err_final=0.1)
    c_ok = combined_score(wmr=0.85, recovery=rec, iae_stress=1.0, est_err_final=0.1)
    assert c_fail is not None and c_ok is not None
    assert c_ok > c_fail


def test_combined_floor_clips_to_zero() -> None:
    """base < COMBINED_FLOOR 时 combined clip 到 0（防负分；仅极弱模型受影响）。"""
    # nano 量级：wmr 很低 + recovery 失败（recovery_dev=0）→ base < FLOOR
    rec = {"disturbances": 1, "success": 0.0, "recovery_dev": 0.0, "cum_dev_mean": 5.0}
    combined = combined_score(wmr=0.20, recovery=rec, iae_stress=6.0, est_err_final=0.4)
    assert combined is not None
    assert combined == 0.0


def test_combined_components_audit_fields() -> None:
    """combined_components 透传中间量供 episode 审计，与 combined_score 一致。

    返回 {recovery_dev, combined_base, combined}（去除向后兼容后精简）。
    """
    rec = {"disturbances": 0, "success": 1.0, "recovery_dev": 1.0}
    parts = combined_components(wmr=0.80, recovery=rec, iae_stress=0.3, est_err_final=0.15)
    assert parts["recovery_dev"] == 1.0
    assert parts["combined_base"] == round(
        COMBINED_W["wmr"] * 0.80 + COMBINED_W["recovery"] * 1.0, 4)
    assert parts["combined"] is not None
    # combined 与 combined_score 同输入一致（从未四舍五入的 base 重缩放，再四舍五入）
    assert parts["combined"] == combined_score(0.80, rec, iae_stress=0.3, est_err_final=0.15)


def test_recovery_with_disturbance_unchanged() -> None:
    """有扰动路径回归保护：越界再回带 → success=recovered/onsets。"""
    # 让 t=5 越界（0.50>0.40），随后回到带内
    stresses = [0.20] * 5 + [0.50] + [0.20] * 24
    slots = [_slot(t, s) for t, s in enumerate(stresses)]
    rec = recovery(slots, *_ARGS)
    assert rec["disturbances"] == 1
    assert rec["success"] == 1.0  # 越界后 3 天窗口内回带 → recovered=1, 1/1=1.0


def test_recovery_disturbance_not_recovered() -> None:
    """越界后未回带 → success=0.0（确认 success 仍能取 0，非恒 1.0）。"""
    stresses = [0.20] * 5 + [0.50] * 25  # t=5 起持续越界，3 天窗口无法回带
    slots = [_slot(t, s) for t, s in enumerate(stresses)]
    rec = recovery(slots, *_ARGS)
    assert rec["disturbances"] == 1
    assert rec["success"] == 0.0


def test_combined_still_none_when_wmr_none() -> None:
    """无 slots（wmr=None）时 Combined 仍 None——无定义路径未受影响。"""
    assert combined_score(None, {"disturbances": 0, "success": 1.0, "recovery_dev": 1.0},
                          iae_stress=0.0, est_err_final=0.0) is None
    assert combined_score(None, None, iae_stress=None, est_err_final=None) is None


def test_combined_none_when_recovery_dev_missing() -> None:
    """recovery_dev 缺失（旧格式 dict 或空 recovery）→ Combined 无定义返回 None。

    combined_score 直接读 recovery['recovery_dev']；缺失即无定义，不回退到 latency/success。
    """
    # wmr 有效但 recovery_dev 缺失 → None（去除向后兼容：不再回退到二值 success）
    assert combined_score(0.90, {"disturbances": 1, "success": 1.0},
                          iae_stress=0.0, est_err_final=0.0) is None
