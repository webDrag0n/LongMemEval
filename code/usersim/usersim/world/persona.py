"""角色卡生成器：seed → 大五 30 facet / 结构化喜好 / 作息 / x0。

人格与喜好为**冻结维度**：生成后不可改写（Persona 的 frozen 字段强制），
不参与状态写入，但参与动力学调节（world/anthro.py）与画像精度评估。

生成模型（两层）：
1. 域基线：每个域先抽一个基线分（人的五个大方向）；
2. facet 抖动：同域内 6 个 facet 在基线附近抖动 ±18——真人不会"尽责性全项 70"，
   而是"条理性很高但自律一般"。这个域内落差正是助手需要多轮对话才能摸清的东西。
"""

from __future__ import annotations

import numpy as np

from usersim.contracts import Persona, Preferences, StateVec
from usersim.contracts.persona import (
    BIG5_DOMAINS,
    FACET_KEYS,
    PLANNING_STYLES,
    PREF_CATEGORIES,
    domains_from_facets,
    facet_keys_of,
)
from usersim.world.catalog import income_for_archetype

# 英文化（C-1）：姓名改用英文名；archetype 与 i18n_map.ARCHETYPE_MAP 一致
# （professions.json 的 archetype 字段同源，两边必须同步）。
NAMES = ["Ellie", "Marcus", "Nora", "Theo", "Ivy", "Felix", "Jonah", "Lena"]
ARCHETYPES = [
  "high-pressure tech worker", "freelance illustrator",
  "grad student cramming for exams", "startup founder",
  "shift nurse", "remote software engineer",
]
BIG5_LABELS = BIG5_DOMAINS  # 兼容旧引用
ROUTINES = [
  "early-to-bed type (asleep by 23:00, up at 7:00)",
  "night owl (asleep by 1:00, up at 8:30)",
]

# 喜好画像池：自陈述文本 + 与之一致的结构化标签。
# 两者必须自洽——文本是用户 Agent 的表演素材，结构化标签是评估助手估计的真值；
# 若二者矛盾，助手无论怎么听都会被判错。
# 类目键须与 contracts.persona.PREF_CATEGORIES 一致（food/rest/outdoors/...），
# loves/hates 是自由标签（会被 preference_modifiers 做子串匹配，故用事件名里
# 真会出现的词），likes 是进 prompt 的自陈述文本。
LIKE_PROFILES: list[dict] = [
    {
        "likes": "loves late nights alone, jazz and sukiyaki; hates having plans "
                 "derailed by last-minute invitations",
        "categories": {"music": 0.9, "food": 0.8, "home": 0.7, "rest": 0.6,
                       "social": -0.6, "exercise": -0.3, "culture": 0.4},
        "loves": ["late nights alone", "jazz", "sukiyaki"],
        "hates": ["last-minute invitation", "plans being derailed"],
        "interruption_tolerance": 0.15,
        "planning_style": "plans ahead",
        "social_recharge": "being alone",
    },
    {
        "likes": "big on hiking and hunting down new coffee shops; likes to plan "
                 "a day ahead and hates uncertainty",
        "categories": {"outdoors": 0.9, "nature": 0.8, "food": 0.6, "travel": 0.5,
                       "exercise": 0.4, "home": -0.3, "social": 0.1},
        "loves": ["hiking", "new coffee shops"],
        "hates": ["uncertainty", "last-minute changes"],
        "interruption_tolerance": 0.2,
        "planning_style": "plans ahead",
        "social_recharge": "being alone",
    },
    {
        "likes": "into video games and spicy food; socialising drains the battery "
                 "fast and needs alone time to recover",
        "categories": {"home": 0.9, "food": 0.8, "rest": 0.5,
                       "social": -0.7, "outdoors": -0.2, "exercise": -0.4,
                       "culture": 0.2},
        "loves": ["games", "spicy food"],
        "hates": ["crowded places", "long social events"],
        "interruption_tolerance": 0.3,
        "planning_style": "depends on the mood",
        "social_recharge": "being alone",
    },
    {
        "likes": "morning runs and keeping everything on a checklist; hates "
                 "procrastination and greasy food",
        "categories": {"exercise": 0.9, "outdoors": 0.7, "learning": 0.6,
                       "nature": 0.4, "food": 0.1, "home": -0.4, "social": 0.0},
        "loves": ["morning run", "checklists"],
        "hates": ["procrastination", "greasy food"],
        "interruption_tolerance": 0.25,
        "planning_style": "plans ahead",
        "social_recharge": "being alone",
    },
    {
        "likes": "livehouse gigs and spur-of-the-moment trips; totally fine when "
                 "plans fall apart",
        "categories": {"music": 0.9, "travel": 0.9, "social": 0.6, "culture": 0.6,
                       "outdoors": 0.4, "home": -0.4, "learning": -0.2},
        "loves": ["livehouse", "spontaneous trip"],
        "hates": ["same old routine", "over-planning"],
        "interruption_tolerance": 0.85,
        "planning_style": "goes with the flow",
        "social_recharge": "being around people",
    },
    {
        "likes": "likes cooking and documentaries; extremely particular about "
                 "sleep quality",
        "categories": {"home": 0.9, "food": 0.8, "rest": 0.9, "culture": 0.5,
                       "social": -0.3, "travel": -0.2, "exercise": 0.1},
        "loves": ["cooking", "documentaries", "a proper night's sleep"],
        "hates": ["late nights", "being woken up"],
        "interruption_tolerance": 0.25,
        "planning_style": "plans ahead",
        "social_recharge": "being alone",
    },
    {
        "likes": "art museums and collecting vinyl; one weekend day has to be "
                 "entirely their own",
        "categories": {"culture": 0.9, "music": 0.8, "home": 0.5, "rest": 0.6,
                       "social": -0.4, "exercise": -0.2, "travel": 0.3},
        "loves": ["art museum", "vinyl", "a day to themselves"],
        "hates": ["a fully booked weekend", "obligatory dinners"],
        "interruption_tolerance": 0.2,
        "planning_style": "plans ahead",
        "social_recharge": "being alone",
    },
    {
        "likes": "basketball and bbq; needs friends around when the mood is bad",
        "categories": {"exercise": 0.9, "food": 0.8, "social": 0.9, "outdoors": 0.6,
                       "home": -0.2, "culture": 0.0, "learning": -0.3},
        "loves": ["basketball", "bbq", "shooting the breeze with friends"],
        "hates": ["stewing alone", "awkward silence"],
        "interruption_tolerance": 0.7,
        "planning_style": "goes with the flow",
        "social_recharge": "being around people",
    },
]
LIKE_POOL = [p["likes"] for p in LIKE_PROFILES]  # 兼容旧引用

# 职业 → 域基线偏移：职业不改人格本质，但人群分布确有差异（更真实的角色池）。
# 注意：职业偏移刻意保持"轻量"，人格主导权交给下方的性格原型（PERSONALITIES）——
# 这样"职业"与"性格"两个维度解耦，同一职业可搭配任意性格（3 性格 × N 职业组合）。
# 键须与 ARCHETYPES 一致；内层键是 BIG5_DOMAINS 的英文域名。
ARCHETYPE_BIAS: dict[str, dict[str, int]] = {
    "high-pressure tech worker": {"conscientiousness": 5, "neuroticism": 3},
    "freelance illustrator": {"openness": 8, "conscientiousness": -4},
    "grad student cramming for exams": {"conscientiousness": 4, "neuroticism": 4},
    "startup founder": {"extraversion": 5, "conscientiousness": 5},
    "shift nurse": {"agreeableness": 6},
    "remote software engineer": {"extraversion": -4, "openness": 3},
}

# 性格原型（与职业解耦的独立维度）：主导人格域基线 + 行为倾向。
# 生成时"职业 bias + 性格 bias"叠加进域基线，因此同一职业的三种性格会呈现
# 明显不同的行为模式（情绪稳定度 / 社交取向 / 计划风格 / 打扰容忍度）。
# 可被 config/balance/personalities.json 覆盖（get_personalities）。
# 键须与 i18n_map.PERSONALITY_MAP / personalities.json 一致。
PERSONALITIES: dict[str, dict] = {
    "steady and reserved": {
        "bias": {"neuroticism": -14, "conscientiousness": 12,
                 "extraversion": -8, "openness": -2},
        "planning_style": "plans ahead",
        "social_recharge": "being alone",
        "interruption_tolerance": 0.20,
        "note": "emotionally steady, organised, leans introverted; small mood "
                "swings under disturbance and recovers fast",
    },
    "warm and outgoing": {
        "bias": {"extraversion": 14, "openness": 10, "neuroticism": -4,
                 "agreeableness": 4},
        "planning_style": "goes with the flow",
        "social_recharge": "being around people",
        "interruption_tolerance": 0.80,
        "note": "active and sociable, keen to try new things; highly tolerant of "
                "sudden invitations and schedule changes, and recharges from them",
    },
    "sensitive and anxious": {
        "bias": {"neuroticism": 14, "agreeableness": 8, "openness": 4,
                 "conscientiousness": -2},
        "planning_style": "depends on the mood",
        "social_recharge": "being alone",
        "interruption_tolerance": 0.25,
        "note": "big mood swings, strongly empathetic, easily affected by "
                "surroundings; disruptions hit harder and take longer to settle",
    },
}
PERSONALITY_NAMES = list(PERSONALITIES.keys())


def get_personalities() -> dict[str, dict]:
    """性格原型表：config/balance/personalities.json 覆盖优先，回退代码默认。"""
    from usersim.world.balance import load_overrides
    return load_overrides().get("personalities") or PERSONALITIES


def _generate_facets(gen: np.random.Generator, archetype: str,
                     personality: str | None = None) -> dict[str, int]:
    """两层生成：域基线 + 域内 facet 抖动（造出域内落差）。

    域基线 = 随机基线 + 职业 bias + 性格 bias（职业与性格解耦叠加）。
    """
    bias = dict(ARCHETYPE_BIAS.get(archetype, {}))
    if personality:
        pdef = get_personalities().get(personality, {})
        for domain, delta in (pdef.get("bias") or {}).items():
            bias[domain] = bias.get(domain, 0) + int(delta)
    facets: dict[str, int] = {}
    for domain in BIG5_DOMAINS:
        base = float(gen.integers(20, 85)) + bias.get(domain, 0)
        for key in facet_keys_of(domain):
            v = base + gen.normal(0, 12)
            facets[key] = int(np.clip(round(v), 5, 95))
    return facets


def _generate_prefs(gen: np.random.Generator, profile: dict,
                    personality: str | None = None) -> Preferences:
    """喜好 = 画像模板 + 未指定类目的轻度随机（保持模板自洽，补全全类目）。

    计划风格 / 社交回血方式 / 打扰容忍度由**性格原型**主导（职业无关），
    喜好模板只在性格未指定时兜底——这是职业性格解耦的关键：喜好画像池自由组合，
    行为倾向由性格决定。
    """
    cats: dict[str, float] = {}
    for c in PREF_CATEGORIES:
        if c in profile["categories"]:
            base = float(profile["categories"][c])
            cats[c] = float(np.clip(base + gen.normal(0, 0.06), -1.0, 1.0))
        else:
            cats[c] = float(np.clip(gen.normal(0, 0.28), -1.0, 1.0))
    pdef = get_personalities().get(personality or "", {})
    style = pdef.get("planning_style") or profile.get("planning_style") \
        or PLANNING_STYLES[int(gen.integers(len(PLANNING_STYLES)))]
    recharge = pdef.get("social_recharge") or profile.get("social_recharge", "being alone")
    tol_base = pdef.get("interruption_tolerance", profile["interruption_tolerance"])
    return Preferences(
        categories={k: round(v, 2) for k, v in cats.items()},
        loves=list(profile["loves"]),
        hates=list(profile["hates"]),
        interruption_tolerance=float(np.clip(
            tol_base + gen.normal(0, 0.05), 0.0, 1.0)),
        planning_style=style,
        social_recharge=recharge,
    )


def _build_event_library(prefs, facets: dict, archetype: str) -> list[dict]:
    """按人格偏好构建个性化事件库（从地点支持表 flatten 筛选 + 自定义）。"""
    from usersim.world.catalog import all_variants  # 延迟 import
    library = []

    for action, variant in all_variants():
        if action.get("id") in ("MEAL", "SLEEP"):
            continue  # 日常升级档不进用户事件库（与旧版一致）
        action_name = action["action"]
        # 社交内向者降低社交类事件权重（不是完全排除）。
        # 英文化（C-1）：facet 路径与判定词都改英文——漏改会让"内向者不进饭局"
        # 这条规则静默失效（gregarious 恒取默认 50，词表永不命中）。
        gregarious = facets.get("extraversion.gregariousness", 50)
        if any(k in action_name for k in ("meet up with friends", "gathering",
                                          "business dinner")) and gregarious < 35:
            continue  # 内向者的主动事件库里没有饭局

        library.append({
            "name": action_name,
            "location": variant.get("location", ""),
            "cost": float(variant.get("cost", 0)),
            "effect": variant.get("effect", {}),
            "span": int(variant.get("span", 1)),
            "vid": variant.get("vid", ""),
            "tags": [action_name],
        })

    return library


def generate_persona(gen: np.random.Generator, initial: dict[str, float],
                     archetype: str | None = None,
                     personality: str | None = None) -> Persona:
    """seed 流 → 完整角色卡。

    archetype（职业）与 personality（性格）是**两个解耦维度**：
    - archetype 给定时用它（前端可指定职业），否则从池中抽；
    - personality 给定时用它（前端可指定性格），否则从三种原型中抽；
    职业与性格分别偏移人格域基线（叠加），因此必须在抽 facet 之前确定二者。
    同一职业配不同性格 → 明显不同的行为模式（3 性格 × N 职业自由组合）。
    """
    arch = archetype or ARCHETYPES[int(gen.integers(len(ARCHETYPES)))]
    pnames = list(get_personalities().keys()) or PERSONALITY_NAMES
    pers = personality if personality in get_personalities() else pnames[int(gen.integers(len(pnames)))]
    x0 = StateVec(
        valence=float(np.clip(initial["valence"] + gen.normal(0, 0.05), 0, 1)),
        energy=float(np.clip(initial["energy"] + gen.normal(0, 0.05), 0, 1)),
        satiety=float(np.clip(initial["satiety"] + gen.normal(0, 0.05), 0, 1)),
        stress=float(np.clip(initial["stress"] + gen.normal(0, 0.05), 0, 1)),
    )
    facets = _generate_facets(gen, arch, pers)
    profile = LIKE_PROFILES[int(gen.integers(len(LIKE_PROFILES)))]
    prefs = _generate_prefs(gen, profile, pers)
    event_library = _build_event_library(prefs, facets, arch)
    return Persona(
        name=NAMES[int(gen.integers(len(NAMES)))],
        archetype=arch,
        personality=pers,
        big5=domains_from_facets(facets),
        facets=facets,
        likes=profile["likes"],
        prefs=prefs,
        routine=ROUTINES[int(gen.integers(len(ROUTINES)))],
        x0=x0,
        income_per_slot=income_for_archetype(arch),
        event_library=event_library,
    )