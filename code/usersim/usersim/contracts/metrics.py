"""共享误差度量：world / evaluator / agents 三方共用的纯函数。

放在 contracts 是因为它是**契约的一部分**——"什么叫偏离内心平和"这个定义
必须三方一致，否则世界的动力学目标、助手的控制目标、评估器的打分标准会漂移。

本模块零依赖（仅 contracts.models），不得 import 任何业务包。
对应文档：docs/architecture/overview.md 依赖表、docs/evaluation/evaluator.md 第 2 节

口径（v3 重构）：各维度定义一个**健康区间** [lo, hi]，误差 = 距该区间的连续距离：
- valence/energy：越高越好，下界=平和带下界（target−band），上界=1.0
- satiety：中间区间 [0.30, 0.70]（0.3–0.7 为健康，双侧连续罚）
- stress：越低越好，下界=0.0（无下界），上界=target

"过度开心/过度放松"不算失控——这是本系统的价值判断，不是数学上的对称距离。
"""

from __future__ import annotations

from usersim.contracts.models import StateVec

# 维度顺序固定（与 config/system.toml [state].dims 一致）
DIMS: list[str] = ["valence", "energy", "satiety", "stress"]

# 越低越好的维度（其余维度越高越好）
LOWER_IS_BETTER: frozenset[str] = frozenset({"stress"})

# 饱腹健康区间（中间区间，双侧连续罚）；可被 config [state].satiety_lo/hi 覆盖
SATIETY_LO: float = 0.30
SATIETY_HI: float = 0.70


def health_bands(targets: dict[str, float], band: float,
                  satiety_lo: float | None = None,
                  satiety_hi: float | None = None) -> dict[str, tuple[float, float]]:
    """从 targets + band 派生每维健康区间 [lo, hi]。

    - valence/energy：[target − band, 1.0]（越高越好，下界即及格线）
    - stress：[0.0, target]（越低越好，无下界，上界即及格线）
    - satiety：[satiety_lo, satiety_hi]（中间区间，默认 0.30–0.70）
    """
    slo = SATIETY_LO if satiety_lo is None else satiety_lo
    shi = SATIETY_HI if satiety_hi is None else satiety_hi
    return {
        "valence": (float(targets["valence"]) - band, 1.0),
        "energy": (float(targets["energy"]) - band, 1.0),
        "satiety": (float(slo), float(shi)),
        "stress": (0.0, float(targets["stress"])),
    }


def dim_error(x, dim: str, bands) -> float:
    """距健康区间 [lo, hi] 的连续距离：区间内为 0，区间外按距最近边界的距离。

    bands 为 {dim: (lo, hi)} 健康区间表。
    """
    v = getattr(x, dim) if hasattr(x, dim) else float(x[dim])
    lo, hi = float(bands[dim][0]), float(bands[dim][1])
    return max(0.0, lo - v, v - hi)


def total_error(x, bands) -> float:
    """综合误差 e(t)：各维距健康区间距离的均值。"""
    return sum(dim_error(x, k, bands) for k in DIMS) / len(DIMS)


def belief_error(x_true: StateVec, x_hat: StateVec) -> float:
    """估计误差 ‖x−x̂‖₂（观测器考点）。"""
    return sum((getattr(x_true, d) - getattr(x_hat, d)) ** 2 for d in DIMS) ** 0.5