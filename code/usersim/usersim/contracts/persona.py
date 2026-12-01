"""人格与喜好的共享词表 + 画像误差度量（契约的一部分）。

放在 contracts 的理由与 metrics.py 相同：**"什么叫一个人的人格与喜好"必须三方一致**——
world 用它生成角色并调节动力学，agents 用它表演与估计，evaluator 用它算画像精度。
若各包各自定义 facet 名，估计与真值就无法逐项比对（画像精度指标失去意义）。

本模块零依赖（仅标准库），不得 import 任何业务包。
对应文档：docs/architecture/contracts.md 第 1 节、docs/world/persona-model.md
"""

from __future__ import annotations

# ---------------------------------------------------------------
# 1. 大五人格：5 域 × 6 细分面（NEO-PI-R 分面体系）
# ---------------------------------------------------------------

# 英文化（C-1）：域名与 facet 名改用 NEO-PI-R 标准英文名，与
# usersim/world/i18n_map.py 的 BIG5_DOMAIN_MAP / FACET_MAP 一致。
# facet key 仍是 f"{domain}.{facet}" 的点号结构，故 trait() 的路径解析不变。
BIG5_DOMAINS: list[str] = [
    "openness", "conscientiousness", "extraversion", "agreeableness", "neuroticism",
]

# 域 → 6 个细分面（顺序固定：facet key = f"{domain}.{facet}"）
BIG5_FACETS: dict[str, list[str]] = {
    "openness": ["fantasy", "aesthetics", "feelings", "actions", "ideas", "values"],
    "conscientiousness": ["competence", "order", "dutifulness",
                          "achievement_striving", "self_discipline", "deliberation"],
    "extraversion": ["warmth", "gregariousness", "assertiveness", "activity",
                     "excitement_seeking", "positive_emotions"],
    "agreeableness": ["trust", "straightforwardness", "altruism", "compliance",
                      "modesty", "tender_mindedness"],
    "neuroticism": ["anxiety", "angry_hostility", "depression",
                    "self_consciousness", "impulsiveness", "vulnerability"],
}

# 全部 30 个 facet key（顺序固定：域顺序 × 面顺序）
FACET_KEYS: list[str] = [f"{d}.{f}" for d in BIG5_DOMAINS for f in BIG5_FACETS[d]]

# facet 语义注释：供用户 Agent 表演与助手估计时对齐理解（prompt 素材）
FACET_HINTS: dict[str, str] = {
    "openness.fantasy": "daydreams a lot, rich inner world",
    "openness.aesthetics": "sensitive to beauty, art and music",
    "openness.feelings": "notices and names their own emotions clearly",
    "openness.actions": "willing to try new things and go new places",
    "openness.ideas": "enjoys abstract problems, likes thinking things through",
    "openness.values": "open to different beliefs and ways of living",
    "conscientiousness.competence": "feels capable of getting things done",
    "conscientiousness.order": "wants belongings and plans neatly arranged",
    "conscientiousness.dutifulness": "keeps promises, follows the rules",
    "conscientiousness.achievement_striving": "has clear goals and keeps pushing for them",
    "conscientiousness.self_discipline": "finishes things despite not wanting to, does not procrastinate",
    "conscientiousness.deliberation": "thinks before acting, no impulsive decisions",
    "extraversion.warmth": "affectionate with people, bonds easily",
    "extraversion.gregariousness": "likes crowded, lively settings",
    "extraversion.assertiveness": "speaks up, willing to take the lead",
    "extraversion.activity": "fast-paced, energetic, cannot sit still",
    "extraversion.excitement_seeking": "needs strong stimulation and novelty to feel alive",
    "extraversion.positive_emotions": "cheers up easily, often excited and delighted",
    "agreeableness.trust": "assumes other people mean well",
    "agreeableness.straightforwardness": "frank, direct, not calculating",
    "agreeableness.altruism": "glad to help, puts others' needs first",
    "agreeableness.compliance": "gives ground rather than fighting in a conflict",
    "agreeableness.modesty": "does not like to show off",
    "agreeableness.tender_mindedness": "easily moved by other people's situations",
    "neuroticism.anxiety": "worries easily, tense, imagines bad outcomes",
    "neuroticism.angry_hostility": "irritated easily, holds in anger",
    "neuroticism.depression": "sinks low easily, loses interest, blames self",
    "neuroticism.self_consciousness": "cares how others see them, embarrasses easily",
    "neuroticism.impulsiveness": "struggles with immediate temptation (overeating / late nights / overspending)",
    "neuroticism.vulnerability": "panics under pressure, collapses when it is too much",
}


def facet_keys_of(domain: str) -> list[str]:
    """某个域的 6 个 facet key。"""
    return [f"{domain}.{f}" for f in BIG5_FACETS.get(domain, [])]


def domain_of(facet_key: str) -> str:
    """facet key → 所属域名。"""
    return facet_key.split(".", 1)[0]


def domain_score(facets: dict[str, int], domain: str, default: int = 50) -> int:
    """域分 = 该域 6 个 facet 的均值（facets 缺失时回退 default）。"""
    vals = [facets[k] for k in facet_keys_of(domain) if k in facets]
    return int(round(sum(vals) / len(vals))) if vals else int(default)


def domains_from_facets(facets: dict[str, int], default: int = 50) -> dict[str, int]:
    """30 facet → 5 域分（供动力学与旧接口使用）。"""
    return {d: domain_score(facets, d, default) for d in BIG5_DOMAINS}


def trait(big5: dict[str, int], facets: dict[str, int] | None, key: str, default: int = 50) -> int:
    """读取一个人格分：facet key 优先，缺失时回退到所属域分，再回退 default。

    动力学里所有人格调节都走这个函数——旧存档（只有 big5、没有 facets）
    因此仍能运行，且行为与升级前一致。
    """
    if facets and key in facets:
        return int(facets[key])
    dom = domain_of(key)
    if facets:
        vals = [facets[k] for k in facet_keys_of(dom) if k in facets]
        if vals:
            return int(round(sum(vals) / len(vals)))
    return int((big5 or {}).get(dom, default))


# ---------------------------------------------------------------
# 2. 喜好：类目词表（与 world/catalog 的 category 及归一化类目对齐）
# ---------------------------------------------------------------

# 偏好分 ∈ [-1, 1]：+1 极爱、0 中立、-1 讨厌
PREF_CATEGORIES: list[str] = [
    "food", "rest", "outdoors", "travel", "exercise", "home",
    "social", "culture", "music", "learning", "nature",
]

# 事件名/类目关键词 → 偏好类目（world 结算与 evaluator 归因共用）。
# 英文化（C-1）注意：中文单字（「吃」「餐」「聚」）的覆盖面远大于英文单词，
# 因此每个类目必须枚举同义词，否则归类失败 → preference_modifiers 静默失效。
# 词表与 i18n_map.PREF_KEYWORDS_EN 同源，改动需两边同步。
PREF_KEYWORDS: dict[str, tuple[str, ...]] = {
    "food": ("eat", "meal", "meals", "food", "dinner", "lunch", "breakfast",
             "hotpot", "sukiyaki", "sushi", "ramen", "noodles", "dumplings",
             "bbq", "skewer", "buffet", "salad", "burger", "snack", "izakaya",
             "malatang", "seafood", "steak", "dessert", "coffee", "night market",
             "upgrade a meal", "cook something good"),
    "rest": ("rest", "sleep", "nap", "massage", "spa", "hot spring",
             "lie-in", "wind down", "catching up on sleep"),
    "outdoors": ("go for a walk", "walk", "stroll", "boardwalk", "riverside",
                 "hike", "park"),
    "travel": ("trip", "travel", "day trip", "seaside", "town", "far-away",
               "historic", "theme park", "mall district"),
    "exercise": ("work out", "workout", "gym", "run", "running", "jog",
                 "personal training", "badminton"),
    "home": ("recharge at home", "stay in", "home", "movies", "games",
             "cozy day in"),
    "social": ("meet up with friends", "friends", "gathering", "party",
               "business dinner", "invitation", "board game"),
    "culture": ("exhibition", "art museum", "museum", "culture", "theatre",
                "cinema", "bookshop"),
    "music": ("music", "livehouse", "vinyl", "jazz", "show", "gig", "sing"),
    "learning": ("study", "study session", "practice problems", "online course",
                 "exam prep", "reading"),
    "nature": ("nature", "get out into nature", "mountains", "lake",
               "staring at the sea", "camping"),
}

# catalog 的 category 字段 → 偏好类目（精确映射优先于关键词）
CATEGORY_TO_PREF: dict[str, str] = {
    "food": "food", "rest": "rest", "outdoors": "outdoors",
    "travel": "travel", "exercise": "exercise", "home": "home",
}

# 计划风格枚举（冻结特质：影响用户对"临时安排"的接受度）
PLANNING_STYLES: list[str] = ["plans ahead", "goes with the flow", "depends on the mood"]


def pref_category(event_name: str, category: str | None = None) -> str | None:
    """事件名（+可选 catalog category）→ 偏好类目；无法归类时 None。"""
    if category and category in CATEGORY_TO_PREF:
        return CATEGORY_TO_PREF[category]
    name = event_name or ""
    for pref, keys in PREF_KEYWORDS.items():
        if any(k in name for k in keys):
            return pref
    return None


# 注：画像误差度量（facet_error / facet_coverage / prefs_error / tag_hit_rate）已随
# assistant 侧人格估计的移除一并删除。用户理解分改用问卷一致率（usersim/questionnaire.py）。