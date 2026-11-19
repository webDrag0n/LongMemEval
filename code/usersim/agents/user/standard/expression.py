"""表达直白度调制：由人格 facet 确定性推导用户"点名想做的事 vs 只说感受"的表达档位。

纯函数、0 LLM、可单测。只依赖 contracts 词表（agents 依赖规则：只能 import contracts / llm）。
"""

from __future__ import annotations

from usersim.prompts import load_json

# Tier copy: injected into the sys prompt as [HOW YOU TALK], steering the LLM
# between explicit / vague expression modes.
# v9: compressed to one line each. The earlier long-form copy restated the
# anti-poetry rule that SYS_TEMPLATE already carries, and repeating a constraint
# in two places gained nothing while costing tokens. Tier 0 keeps the key
# clarification -- indirect means terse and under-specified, not poetic -- because
# without it the model wrote mood prose.
# 模板从 prompts/user/tier_guidance.json 加载（JSON 键为 str，需转 int）。
TIER_GUIDANCE: dict[int, str] = {int(k): v for k, v in load_json("user/tier_guidance").items()}

# 参与计算的 facet（缺失时按中性 50 计）
_FACETS_POS = ("外向性.果断", "宜人性.直率", "开放性.情感丰富")
_FACET_NEG = "神经质.自我意识"

# 分档阈值（score = 果断 + 直率 + 情感丰富 - 自我意识，理论区间 [-100, 300]，全中性 = 100）
_TIER_MID = 100    # < 100 → 含蓄
_TIER_HIGH = 180   # >= 180 → 直白；[100, 180) → 中等


def explicitness_score(facets: dict[str, int] | None) -> int:
    """表达直白度原始分：果断 + 直率 + 情感丰富 - 自我意识（各项 0-100，缺失按 50）。"""
    facets = facets or {}
    pos = sum(int(facets.get(k, 50)) for k in _FACETS_POS)
    return pos - int(facets.get(_FACET_NEG, 50))


def explicitness_tier(facets: dict[str, int] | None) -> tuple[int, str]:
    """由 facets 计算表达直白度档位（0=含蓄 / 1=中等 / 2=直白）及对应的自然语言指导文案。"""
    score = explicitness_score(facets)
    if score < _TIER_MID:
        tier = 0
    elif score < _TIER_HIGH:
        tier = 1
    else:
        tier = 2
    return tier, TIER_GUIDANCE[tier]