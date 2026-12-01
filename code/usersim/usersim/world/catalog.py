"""数值配表（单一数据源）：事件表 + 统一地点表（supports）模型。

核心数值哲学（对标游戏配表）：
- 事件（RECOVERY_ACTIONS：A1-A6）只携带元信息（类目/设计意图/默认时长），
  不携带地点与效果；
- 一次"在某地点做某事件"的价格与效果由地点表（VENUES）该条支持记录自带：
  venue.supports[] = {event, cost, span, effect}，结算时按 span 摊销（pull 类除外）；
- 同一地点可支持多事件多条目（如"家"：补觉/看电影/做顿好的），
  vid = f"{事件id}@{地点id}"，同事件多条目按序加 "#n"；
- 进餐与睡眠也是事件（日常档位进模板日程，可被助手/用户升级）；
- 收入按职业分档（PROFESSIONS）。
生成 Excel 配表：python scripts/maintenance/export_balance_sheet.py
"""

from __future__ import annotations

# ---------------------------------------------------------------
# 经济参数
# ---------------------------------------------------------------

ECONOMY = {
    "initial_money": 1000,
    "work_income_per_slot": 200,   # 缺省收入（职业表未命中时兜底）
    "overtime_income": 150,
    "debt_stress_per_slot": 0.02,
    "note": "收入按职业分档（见 PROFESSIONS）；日常餐食为必需开销，睡眠不足可付费升级",
}

# ---------------------------------------------------------------
# 职业收入表：archetype → 每工作时段收入
# ---------------------------------------------------------------

PROFESSIONS: list[dict] = [
    {"archetype": "高压互联网从业者", "income_per_slot": 260, "note": "高薪高压，买得起但没时间"},
    {"archetype": "自由插画师", "income_per_slot": 130, "note": "收入不稳定，需量入为出"},
    {"archetype": "备考研究生", "income_per_slot": 80, "note": "只有兼职收入，免费恢复是主力"},
    {"archetype": "初创公司创始人", "income_per_slot": 320, "note": "收入最高，扰动也最猛"},
    {"archetype": "倒班护士", "income_per_slot": 190, "note": "收入中等，作息特殊"},
    {"archetype": "远程程序员", "income_per_slot": 230, "note": "中高收入，通勤零成本"},
]

# ---------------------------------------------------------------
# 进餐事件（日常档进模板日程；pull = 拉向准稳态，不摊销）
# ---------------------------------------------------------------

MEAL_TIERS: list[dict] = [
    {"vid": "M0", "name": "grab whatever", "tier": "minimal", "cost": 0,
     "effect": {"satiety": {"pull": [0.55, 0.60]}},
     "design_intent": "fed but unhappy: satiety only pulled to 0.55, no mood bonus"},
    {"vid": "M1", "name": "ordinary home cooking", "tier": "ordinary", "cost": 10,
     "effect": {"satiety": {"pull": [0.70, 0.75]}, "valence": 0.01},
     "design_intent": "template default: 10 yuan a meal, satiety pulled to 0.70"},
    {"vid": "M2", "name": "decent takeout", "tier": "quality", "cost": 25,
     "effect": {"satiety": {"pull": [0.78, 0.75]}, "valence": 0.03},
     "design_intent": "pay more for slightly higher satiety and a bit of mood"},
]

SLEEP_TIERS: list[dict] = [
    {"vid": "S0", "name": "short sleep after a late night", "tier": "poor", "cost": 0,
     "effect": {"energy": {"pull": [0.55, 0.50]}},
     "design_intent": "punishment tier: energy only recovers to 0.55 (result of disturbances / revenge bedtime)"},
    {"vid": "S1", "name": "normal sleep", "tier": "ordinary", "cost": 0,
     "effect": {"energy": {"pull": [0.80, 0.70]}, "stress": -0.05},
     "design_intent": "template default (O1: energy cap 0.80; v5 sleep rate 0.5->0.70, weekday energy cycle converges to 0.63-0.75, in band)"},
    {"vid": "S2", "name": "high-quality sleep (wind-down routine)", "tier": "quality", "cost": 50,
     "effect": {"energy": {"pull": [0.85, 0.80]}, "stress": -0.04},
     "design_intent": "paid upgrade: higher energy cap, faster sleep onset, extra stress relief (v5 cap 0.88->0.85 to avoid band-edge saturation)"},
]

# ---------------------------------------------------------------
# 恢复事件配表：base_effect + 档位 weight
# ---------------------------------------------------------------

RECOVERY_ACTIONS: list[dict] = [
    {
        "id": "A1",
        "action": "eat something good",
        "category": "food",
        "design_intent": "all tiers fill you up; differences show up in mood and stress -- cheap food fills but doesn't cheer",
        "default_span": 1
    },
    {
        "id": "A2",
        "action": "get some proper rest",
        "category": "rest",
        "design_intent": "rest always recovers something; paid tiers weight the budget heavily toward stress relief",
        "default_span": 1
    },
    {
        "id": "A3",
        "action": "go for a walk",
        "category": "outdoors",
        "design_intent": "going out relieves stress by itself (free base tier); higher tiers weight mood",
        "default_span": 1
    },
    {
        "id": "A4",
        "action": "take a short trip",
        "category": "travel",
        "design_intent": "every trip gives base recovery; duration and place set the weighting, price climbs steeply",
        "default_span": 2
    },
    {
        "id": "A5",
        "action": "work out",
        "category": "exercise",
        "design_intent": "exercise costs energy but relieves stress (trade energy for calm); higher tiers raise relief efficiency",
        "default_span": 1
    },
    {
        "id": "A6",
        "action": "recharge at home",
        "category": "home",
        "design_intent": "staying home always gives a small mood lift; cooking a good meal shifts some weight to satiety",
        "default_span": 1
    }
]


# ---------------------------------------------------------------
# 扰动事件配表
# ---------------------------------------------------------------

DISTURBANCES: list[dict] = [
    {"id": "D1", "name": "临时加班", "location": "公司", "cost": 0, "income": 150,
     "effect": {"energy": -0.16, "stress": 0.20, "valence": -0.08},
     "design_intent": "最常见强扰动：钱换命（有收入但状态大损）"},
    {"id": "D2", "name": "应酬饭局", "location": "餐厅", "cost": 100, "income": 0,
     "effect": {"energy": -0.12, "stress": 0.10, "satiety": 0.15},
     "design_intent": "花钱还受累的中等扰动（但确实吃饱了）"},
    {"id": "D3", "name": "暴雨行程受阻", "location": "路上", "cost": 0, "income": 0,
     "effect": {"valence": -0.12, "stress": 0.09},
     "design_intent": "轻扰动，主要打乱心情"},
    {"id": "D4", "name": "项目截止压缩", "location": "公司", "cost": 0, "income": 0,
     "effect": {"stress": 0.24, "energy": -0.10, "valence": -0.06},
     "design_intent": "最强压力扰动"},
    {"id": "D5", "name": "朋友临时邀约", "location": "外面", "cost": 80, "income": 0,
     "effect": {"valence": 0.10, "energy": -0.08, "satiety": 0.10},
     "design_intent": "难得的正面扰动，但有金钱与精力代价"},
]

# ---------------------------------------------------------------
# 模板事件（工作/休整：作用融入自然动力学；进餐与睡眠已移入事件配表）
# ---------------------------------------------------------------

TEMPLATE_EVENTS: list[dict] = [
    {"id": "T1", "name": "上午工作", "slot": "上午", "location": "公司",
     "implicit_effect": "精力 -0.04 · 压力 +0.035 · 收入按职业（由动力学+经济结算）"},
    {"id": "T2", "name": "下午工作", "slot": "下午", "location": "公司",
     "implicit_effect": "精力 -0.04 · 压力 +0.035 · 收入按职业"},
    {"id": "T3", "name": "晚间休整", "slot": "晚上", "location": "家",
     "implicit_effect": "压力 -0.02 · 精力 -0.04（工作日）"},
    {"id": "T4", "name": "周末休闲", "slot": "下午", "location": "外面",
     "implicit_effect": "心情 +0.03 · 压力 -0.02 · 精力 -0.03"},
]

# ---------------------------------------------------------------
# 地点支持表 flatten 与查找辅助
# ---------------------------------------------------------------


def _event_index() -> dict[str, dict]:
    """事件 id → 事件元信息（A1-A6 恢复事件 + C1-C6 自定义活动，供 supports 引用）。"""
    idx = {a["id"]: a for a in get_recovery_actions()}
    for c in get_custom_activities():
        idx.setdefault(c["id"], {"id": c["id"], "action": c["name"], "category": "",
                                 "design_intent": c.get("design_intent", "")})
    return idx


def _flatten_venues() -> list[tuple[dict, dict]]:
    """venues × supports → [(event_meta, variant_like)]，与旧恢复变体同构。

    variant_like = {vid, id=场所id, name=事件action名, location=场所名（或 support 标签）,
                    cost, span, effect, category, cuisine, replaces_meal?}；
    vid = f"{事件id}@{场所id}"；同一 venue 同一事件多条目按序加 "#n"（如家 A6@V034#1/#2）。
    """
    events = _event_index()
    out: list[tuple[dict, dict]] = []
    for vn in get_venues():
        supports = vn.get("supports") or []
        counts: dict[str, int] = {}
        for s in supports:
            counts[s["event"]] = counts.get(s["event"], 0) + 1
        seen: dict[str, int] = {}
        for s in supports:
            meta = events.get(s["event"])
            if meta is None:
                continue  # 引用未知事件：跳过（配置错误不应炸掉整个目录）
            seen[s["event"]] = seen.get(s["event"], 0) + 1
            vid = f"{s['event']}@{vn['id']}"
            if counts[s["event"]] > 1:
                vid = f"{vid}#{seen[s['event']]}"
            event_meta = {"id": meta["id"], "action": meta["action"],
                          "category": meta.get("category") or vn.get("category", ""),
                          "design_intent": meta.get("design_intent", "")}
            variant = {
                "vid": vid,
                "id": vn["id"],
                "name": meta["action"],
                "location": s.get("label") or vn.get("name", ""),
                "cost": s.get("cost", 0),
                "span": s.get("span", 1),
                "effect": s.get("effect", {}),
                "category": event_meta["category"],
                "cuisine": vn.get("cuisine", ""),
            }
            if vn.get("replaces_meal"):
                variant["replaces_meal"] = True
            out.append((event_meta, variant))
    return out


def all_variants() -> list[tuple[dict, dict]]:
    """[(event_meta, variant_like)]：地点支持表 flatten + 进餐/睡眠升级档（伪动作）。"""
    out = _flatten_venues()
    out.append(({"id": "MEAL", "action": "upgrade a meal", "category": "daily", "design_intent": ""},
                get_meal_tiers()[2]))
    out.append(({"id": "SLEEP", "action": "high-quality sleep", "category": "daily", "design_intent": ""},
                get_sleep_tiers()[2]))
    return out


def _ov() -> dict:
    from usersim.world.balance import load_overrides
    return load_overrides()


def get_recovery_actions() -> list[dict]:
    return _ov().get("recovery_actions") or RECOVERY_ACTIONS


def get_disturbances() -> list[dict]:
    return _ov().get("disturbances") or DISTURBANCES


def get_economy() -> dict:
    return {**ECONOMY, **_ov().get("economy_params", {})}


def get_meal_tiers() -> list[dict]:
    return _ov().get("meal_tiers") or MEAL_TIERS


def get_sleep_tiers() -> list[dict]:
    return _ov().get("sleep_tiers") or SLEEP_TIERS


def get_custom_activities() -> list[dict]:
    return _ov().get("custom_activities") or CUSTOM_ACTIVITIES


def get_professions() -> list[dict]:
    return _ov().get("professions") or PROFESSIONS


def get_venues() -> list[dict]:
    return _ov().get("venues") or VENUES


# 常见口语别名 → 变体 ID（f"{事件id}@{场所id}"）/ 场所 ID（LLM 自由措辞也能命中配表）。
#
# 注意：别名走**子串**匹配（`if alias in key`），短词会劫持长名称——
# 英文化实测 "rest" 把 "mall restaurant" 吃掉了、"run" 会命中 "brunch"。
# 加词规则：优先用 ≥4 字符的短语；若必须用短词（nap/gym/spa），
# 先确认它不是任何场所名/动作名的子串。
VARIANT_ALIASES: dict[str, str] = {
    # --- 英文（当前对话语言）---
    # sleep / rest（不可用 "rest"：是 "restaurant" 的子串）
    "early night": "A2@V034", "catch up on sleep": "A2@V034",
    "sleep": "A2@V034", "nap": "A2@V034", "get some rest": "A2@V034",
    # walk / outdoors
    "walk": "A3@V037", "stroll": "A3@V037", "park": "A3@V037",
    "get outside": "A3@V037",
    # exercise（不可用 "run"：是 "brunch" 的子串）
    "running": "A5@V043", "jog": "A5@V043", "go for a run": "A5@V043",
    "exercise": "A5@V043", "gym": "A5@V044", "workout": "A5@V044",
    # food（动作级）
    "big meal": "A1@V032", "nice meal": "A1@V032", "good food": "A1@V032",
    # food（菜系 → 场所）
    "hotpot": "V001", "sukiyaki": "V003", "japanese": "V005",
    "sushi": "V004", "bbq": "V006", "skewers": "V006",
    "seafood": "V013", "coffee": "V014", "dessert": "V014",
    "vegetarian": "V012", "steak": "V009", "izakaya": "V015",
    "street food": "V016",
    # travel
    "trip": "A4@V041", "travel": "A4@V041", "seaside": "A4@V041",
    "beach": "A4@V041",
    # stay-in
    "movie": "A6@V034#1", "games": "A6@V034#1", "stay in": "A6@V034#1",
    "cozy day in": "A6@V034#1",
    # spa / hot spring
    "massage": "A2@V035", "spa": "A2@V035", "hot spring": "A2@V036",
    # 档位（睡眠/加餐）
    "wind-down routine": "S2", "high-quality sleep": "S2",
    "extra food": "M2", "takeout": "M2", "delivery": "M2",

    # --- 中文（旧存档续跑兼容；新对话不会命中）---
    "早睡": "A2@V034", "补觉": "A2@V034", "睡觉": "A2@V034", "休息": "A2@V034",
    "散步": "A3@V037", "遛弯": "A3@V037", "走走": "A3@V037", "公园": "A3@V037",
    "跑步": "A5@V043", "运动": "A5@V043", "健身": "A5@V044",
    "大餐": "A1@V032", "美食": "A1@V032",
    # 高频品类 → 具体场所（场所 id 命中时取其首个支持条目）
    "火锅": "V001", "寿喜烧": "V003",
    "日料": "V005", "寿司": "V004", "烧烤": "V006", "海鲜": "V013",
    "咖啡": "V014", "甜品": "V014", "素食": "V012", "牛排": "V009",
    "居酒屋": "V015", "大排档": "V016",
    "旅行": "A4@V041", "旅游": "A4@V041", "海边": "A4@V041",
    "看电影": "A6@V034#1", "打游戏": "A6@V034#1", "宅": "A6@V034#1",
    "按摩": "A2@V035", "温泉": "A2@V036",
    "助眠": "S2", "高质量睡眠": "S2",
    "加餐": "M2", "外卖": "M2",
}

# ---------------------------------------------------------------
# 自定义活动规范类目：LLM 发明的目录外活动按关键词归一化。
# 归一化后：名称/效果/价格统一（世界裁定，不信自报），
# 同类活动在日程图/日志中合并为一行。
# **没有 C0 兜底**：关键词全部未命中 = 系统不支持的活动，
# add_event_todo 直接拒绝——助手应坦诚告知用户"找不到这样的地方"，
# 并推断真实需求、推荐目录内相近选项（见 docs/agents/assistant.md）。
# ---------------------------------------------------------------

CUSTOM_ACTIVITIES: list[dict] = [
    {"id": "C1", "name": "文化看展", "cost": 80,
     "keywords": ["美术馆", "展览", "看展", "博物馆", "艺术展", "画展", "逛馆"],
     "effect": {"valence": 0.10, "stress": -0.06},
     "design_intent": "精神滋养类：温和开心、小幅降压"},
    {"id": "C2", "name": "咖啡小憩", "cost": 35,
     "keywords": ["咖啡", "下午茶", "点心", "奶茶", "甜品"],
     "effect": {"valence": 0.06, "stress": -0.04, "energy": 0.03, "satiety": 0.05},
     "design_intent": "小额高频的即时慰藉"},
    {"id": "C3", "name": "音乐放松", "cost": 50,
     "keywords": ["黑胶", "音乐", "听歌", "livehouse", "唱片", "演唱会"],
     "effect": {"valence": 0.08, "stress": -0.07},
     "design_intent": "情绪价值类"},
    {"id": "C4", "name": "朋友小聚", "cost": 100,
     "keywords": ["朋友", "聚会", "聚餐", "见面", "约饭"],
     "effect": {"valence": 0.10, "satiety": 0.08, "energy": -0.03},
     "design_intent": "社交回血但耗电"},
    {"id": "C5", "name": "学习充电", "cost": 0,
     "keywords": ["学习", "看书", "读书", "课程", "复习", "刷数学", "开题", "论文"],
     "effect": {"stress": 0.02, "valence": 0.02, "energy": -0.02},
     "design_intent": "有意义但有消耗，不算恢复"},
    {"id": "C6", "name": "自然放空", "cost": 0,
     "keywords": ["放空", "发呆", "吹风", "看海", "爬山"],
     "effect": {"valence": 0.07, "stress": -0.08},
     "design_intent": "免费强降压"},
]


def match_custom_activity(name: str) -> dict | None:
    """自由文本 → 规范类目；未命中返回 None（系统不支持，由 add_event_todo 拒绝）。"""
    for cat in CUSTOM_ACTIVITIES:
        if any(k in name for k in cat["keywords"]):
            return cat
    return None


# ---------------------------------------------------------------
# 统一地点表（config/balance/venues.json 的代码回退副本，两者须保持一致）：
# 一次"在某地点做某事件"的价格/时长/效果由 supports 条目自带；
# 用户只表达模糊需求（"想吃日料"），世界按地点裁决名称/效果/价格/时长。
# flatten（venues × supports）是恢复目录的唯一数据源（见 _flatten_venues）。
# ---------------------------------------------------------------

VENUES: list[dict] = [{'id': 'V001',
  'name': 'Old Sichuan Hotpot (back-alley branch)',
  'category': 'food',
  'cuisine': 'hotpot',
  'aliases': ['hotpot'],
  'supports': [{'event': 'A1',
                'cost': 120,
                'span': 1,
                'effect': {'valence': 0.1, 'satiety': 0.18, 'stress': -0.05}}],
  'design_intent': '平价火锅主力：辣锅解馋饱腹强，重口略有刺激',
  'replaces_meal': True},
 {'id': 'V002',
  'name': 'Premium Hotpot (mall flagship)',
  'category': 'food',
  'cuisine': 'hotpot',
  'aliases': [],
  'supports': [{'event': 'A1',
                'cost': 220,
                'span': 1,
                'effect': {'valence': 0.16, 'satiety': 0.16, 'stress': -0.08}}],
  'design_intent': '高档火锅：环境与服务把预算加权到心情与减压，饱腹反而略低',
  'replaces_meal': True},
 {'id': 'V003',
  'name': 'Sukiyaki House (wagyu all-you-can-eat)',
  'category': 'food',
  'cuisine': 'sukiyaki',
  'aliases': ['sukiyaki'],
  'supports': [{'event': 'A1',
                'cost': 180,
                'span': 1,
                'effect': {'valence': 0.14, 'satiety': 0.16, 'stress': -0.06}}],
  'design_intent': '甜口和牛：温和开心，价位中高的小确幸餐',
  'replaces_meal': True},
 {'id': 'V004',
  'name': 'Conveyor Sushi (mall branch)',
  'category': 'food',
  'cuisine': 'sushi',
  'aliases': ['sushi'],
  'supports': [{'event': 'A1',
                'cost': 80,
                'span': 1,
                'effect': {'valence': 0.08, 'satiety': 0.14, 'stress': -0.03}}],
  'design_intent': '平价日料：快捷饱腹，心情小加成',
  'replaces_meal': True},
 {'id': 'V005',
  'name': "Sushi Omakase (chef's choice)",
  'category': 'food',
  'cuisine': 'japanese',
  'aliases': ['japanese', 'omakase'],
  'supports': [{'event': 'A1',
                'cost': 450,
                'span': 1,
                'effect': {'valence': 0.22, 'satiety': 0.12, 'stress': -0.1}}],
  'design_intent': '顶级日料：分量少但仪式感拉满，预算几乎全加权到心情',
  'replaces_meal': True},
 {'id': 'V006',
  'name': 'Late-night Skewer Stall (corner charcoal grill)',
  'category': 'food',
  'cuisine': 'bbq skewers',
  'aliases': ['bbq skewers'],
  'supports': [{'event': 'A1',
                'cost': 60,
                'span': 1,
                'effect': {'valence': 0.08,
                           'satiety': 0.16,
                           'stress': -0.02,
                           'energy': -0.03}}],
  'design_intent': '深夜烤串：解馋但熬夜伤身，精力小扣',
  'replaces_meal': True},
 {'id': 'V007',
  'name': 'Sichuan Diner (boiled fish specialty)',
  'category': 'food',
  'cuisine': 'sichuan',
  'aliases': ['sichuan'],
  'supports': [{'event': 'A1',
                'cost': 90,
                'span': 1,
                'effect': {'valence': 0.09, 'satiety': 0.18, 'stress': 0.02}}],
  'design_intent': '重口川菜：麻辣过瘾但刺激肠胃，压力微升',
  'replaces_meal': True},
 {'id': 'V008',
  'name': 'Cantonese Tea House (must-order shrimp dumplings)',
  'category': 'food',
  'cuisine': 'cantonese',
  'aliases': ['cantonese'],
  'supports': [{'event': 'A1',
                'cost': 55,
                'span': 1,
                'effect': {'valence': 0.06, 'satiety': 0.15, 'stress': -0.03}}],
  'design_intent': '街坊茶餐厅：便宜快捷的日常外食',
  'replaces_meal': True},
 {'id': 'V009',
  'name': 'Steakhouse (for special occasions)',
  'category': 'food',
  'cuisine': 'western',
  'aliases': ['western'],
  'supports': [{'event': 'A1',
                'cost': 260,
                'span': 1,
                'effect': {'valence': 0.17, 'satiety': 0.15, 'stress': -0.07}}],
  'design_intent': '纪念日西餐：仪式感换心情，饱腹一般',
  'replaces_meal': True},
 {'id': 'V010',
  'name': 'Lanzhou Beef Noodles (old corner shop)',
  'category': 'food',
  'cuisine': 'noodles',
  'aliases': ['noodles'],
  'supports': [{'event': 'A1',
                'cost': 18,
                'span': 1,
                'effect': {'valence': 0.02, 'satiety': 0.14}}],
  'design_intent': '最便宜的一餐：能吃饱，毫无仪式感',
  'replaces_meal': True},
 {'id': 'V011',
  'name': 'Northeastern Dumplings (hand-folded)',
  'category': 'food',
  'cuisine': 'dumplings',
  'aliases': ['dumplings'],
  'supports': [{'event': 'A1',
                'cost': 28,
                'span': 1,
                'effect': {'valence': 0.03, 'satiety': 0.16}}],
  'design_intent': '家常水饺：便宜管饱，略有余温',
  'replaces_meal': True},
 {'id': 'V012',
  'name': 'Vegetarian Kitchen (light and wholesome)',
  'category': 'food',
  'cuisine': 'vegetarian',
  'aliases': ['vegetarian'],
  'supports': [{'event': 'A1',
                'cost': 70,
                'span': 1,
                'effect': {'valence': 0.06, 'satiety': 0.12, 'stress': -0.05}}],
  'design_intent': '清淡素食：饱腹一般但肠胃无负担，小幅降压',
  'replaces_meal': True},
 {'id': 'V013',
  'name': 'Seafood Grand Restaurant (banquet grade)',
  'category': 'food',
  'cuisine': 'seafood',
  'aliases': ['seafood'],
  'supports': [{'event': 'A1',
                'cost': 500,
                'span': 1,
                'effect': {'valence': 0.2, 'satiety': 0.2, 'stress': -0.09}}],
  'design_intent': '宴请天花板：海鲜管够，心情与排场拉满',
  'replaces_meal': True},
 {'id': 'V014',
  'name': 'Coffee and Dessert Shop (corner window seats)',
  'category': 'food',
  'cuisine': 'coffee and dessert',
  'aliases': [],
  'supports': [{'event': 'A1',
                'cost': 40,
                'span': 1,
                'effect': {'valence': 0.07, 'satiety': 0.06, 'stress': -0.04, 'energy': 0.02}}],
  'design_intent': '下午茶：不顶饱，主要买心情与片刻安静',
  'replaces_meal': True},
 {'id': 'V015',
  'name': 'Late-night Izakaya (deep in the alley)',
  'category': 'food',
  'cuisine': 'izakaya',
  'aliases': ['izakaya'],
  'supports': [{'event': 'A1',
                'cost': 130,
                'span': 1,
                'effect': {'valence': 0.12,
                           'satiety': 0.14,
                           'stress': -0.08,
                           'energy': -0.03}}],
  'design_intent': '深夜小酌：解压强但耗精力，第二天略累',
  'replaces_meal': True},
 {'id': 'V016',
  'name': 'Roadside Food Stall (summer crayfish)',
  'category': 'food',
  'cuisine': 'street food stall',
  'aliases': ['street food stall'],
  'supports': [{'event': 'A1',
                'cost': 50,
                'span': 1,
                'effect': {'valence': 0.07, 'satiety': 0.17, 'stress': -0.02}}],
  'design_intent': '夏夜排挡：烟火气解馋，环境嘈杂减压有限',
  'replaces_meal': True},
 {'id': 'V017',
  'name': 'Private Kitchen (reservation only)',
  'category': 'food',
  'cuisine': 'private kitchen',
  'aliases': ['private kitchen'],
  'supports': [{'event': 'A1',
                'cost': 350,
                'span': 1,
                'effect': {'valence': 0.19, 'satiety': 0.16, 'stress': -0.08}}],
  'design_intent': '预约制私房菜：口味与私密感都好，贵',
  'replaces_meal': True},
 {'id': 'V018',
  'name': 'Buffet (grill and hotpot combo)',
  'category': 'food',
  'cuisine': 'buffet',
  'aliases': ['buffet'],
  'supports': [{'event': 'A1',
                'cost': 150,
                'span': 1,
                'effect': {'valence': 0.1, 'satiety': 0.24, 'stress': -0.04, 'energy': -0.02}}],
  'design_intent': '自助餐：饱腹天花板，吃撑了略犯困',
  'replaces_meal': True},
 {'id': 'V019',
  'name': 'Thai Restaurant (tom yum specialty)',
  'category': 'food',
  'cuisine': 'thai',
  'aliases': ['thai'],
  'supports': [{'event': 'A1',
                'cost': 110,
                'span': 1,
                'effect': {'valence': 0.11, 'satiety': 0.15, 'stress': -0.05}}],
  'design_intent': '酸辣泰餐：开胃提神，异域感加心情',
  'replaces_meal': True},
 {'id': 'V020',
  'name': 'Korean BBQ (must-order pork belly)',
  'category': 'food',
  'cuisine': 'korean',
  'aliases': ['korean'],
  'supports': [{'event': 'A1',
                'cost': 100,
                'span': 1,
                'effect': {'valence': 0.1, 'satiety': 0.17, 'stress': -0.04}}],
  'design_intent': '韩式烤肉：自己动手氛围好，饱腹强',
  'replaces_meal': True},
 {'id': 'V021',
  'name': 'Malatang Shop (late-night staple)',
  'category': 'food',
  'cuisine': 'malatang',
  'aliases': ['malatang'],
  'supports': [{'event': 'A1',
                'cost': 25,
                'span': 1,
                'effect': {'valence': 0.04, 'satiety': 0.15, 'stress': 0.01}}],
  'design_intent': '夜宵麻辣烫：便宜解馋，重口略刺激',
  'replaces_meal': True},
 {'id': 'V022',
  'name': 'Salad Bar (post-workout spot)',
  'category': 'food',
  'cuisine': 'light bites',
  'aliases': ['light bites'],
  'supports': [{'event': 'A1',
                'cost': 35,
                'span': 1,
                'effect': {'valence': 0.03, 'satiety': 0.1, 'stress': -0.02}}],
  'design_intent': '轻食沙拉：吃得干净，饱腹与满足感都一般',
  'replaces_meal': True},
 {'id': 'V023',
  'name': 'Ramen Shop (solo counter seating)',
  'category': 'food',
  'cuisine': 'ramen',
  'aliases': ['ramen'],
  'supports': [{'event': 'A1',
                'cost': 45,
                'span': 1,
                'effect': {'valence': 0.05, 'satiety': 0.15}}],
  'design_intent': '一人食拉面：快捷治愈，深夜食堂平替',
  'replaces_meal': True},
 {'id': 'V024',
  'name': 'Burger Joint (fast service)',
  'category': 'food',
  'cuisine': 'fast food',
  'aliases': ['fast food'],
  'supports': [{'event': 'A1',
                'cost': 30,
                'span': 1,
                'effect': {'valence': 0.03, 'satiety': 0.14, 'stress': -0.01}}],
  'design_intent': '汉堡快餐：出餐快能吃饱，开心有限',
  'replaces_meal': True},
 {'id': 'V025',
  'name': 'Underground Livehouse (weekend show)',
  'category': 'music',
  'cuisine': '',
  'aliases': ['livehouse'],
  'supports': [{'event': 'C3',
                'cost': 120,
                'span': 1,
                'effect': {'valence': 0.12, 'stress': -0.1, 'energy': -0.04}}],
  'design_intent': '现场音乐：情绪释放强，散场略累'},
 {'id': 'V026',
  'name': 'City Art Museum (permanent collection)',
  'category': 'culture',
  'cuisine': '',
  'aliases': [],
  'supports': [{'event': 'C1',
                'cost': 60,
                'span': 1,
                'effect': {'valence': 0.1, 'stress': -0.06}}],
  'design_intent': '看展：精神滋养，温和开心小幅降压'},
 {'id': 'V027',
  'name': 'Badminton Courts (two-hour evening slot)',
  'category': 'exercise',
  'cuisine': '',
  'aliases': [],
  'supports': [{'event': 'A5',
                'cost': 40,
                'span': 1,
                'effect': {'valence': 0.06, 'stress': -0.1, 'energy': -0.06}}],
  'design_intent': '打球：以精力换减压，出身汗很爽'},
 {'id': 'V028',
  'name': 'Board Game Cafe (open tables)',
  'category': 'social',
  'cuisine': '',
  'aliases': [],
  'supports': [{'event': 'C4',
                'cost': 60,
                'span': 1,
                'effect': {'valence': 0.1, 'satiety': 0.04, 'energy': -0.03}}],
  'design_intent': '桌游社交：拼桌也能玩，开心但耗电'},
 {'id': 'V029',
  'name': 'Riverside Boardwalk (sunset spot)',
  'category': 'outdoors',
  'cuisine': '',
  'aliases': [],
  'supports': [{'event': 'A3',
                'cost': 0,
                'span': 1,
                'effect': {'valence': 0.06, 'stress': -0.08, 'energy': 0.02}}],
  'design_intent': '免费滨江散步：吹风看落日，稳定小回血'},
 {'id': 'V030',
  'name': 'Indie Bookshop (coffee corner)',
  'category': 'learning',
  'cuisine': '',
  'aliases': [],
  'supports': [{'event': 'C5',
                'cost': 30,
                'span': 1,
                'effect': {'valence': 0.05, 'stress': -0.04, 'energy': -0.02}}],
  'design_intent': '书店自习：安静输入，小幅回血但耗神'},
 {'id': 'V031',
  'name': 'fast food downstairs',
  'category': 'food',
  'cuisine': '',
  'aliases': [],
  'supports': [{'event': 'A1',
                'cost': 30,
                'span': 1,
                'effect': {'valence': {'pull': [0.5, 0.1]}, 'satiety': 0.25, 'stress': -0.02}}],
  'design_intent': '平价兜底：能吃饱但不太开心（原 A1 平价档）'},
 {'id': 'V032',
  'name': 'mall restaurant',
  'category': 'food',
  'cuisine': '',
  'aliases': [],
  'supports': [{'event': 'A1',
                'cost': 120,
                'span': 1,
                'effect': {'valence': 0.1, 'satiety': 0.25, 'stress': -0.06}}],
  'design_intent': '中档外食：心情与减压都加权一些（原 A1 中档）'},
 {'id': 'V033',
  'name': "a little place you've loved for years",
  'category': 'food',
  'cuisine': '',
  'aliases': [],
  'supports': [{'event': 'A1',
                'cost': 200,
                'span': 1,
                'effect': {'valence': 0.2, 'satiety': 0.25, 'stress': -0.1}}],
  'design_intent': '高档小馆：预算大幅加权到心情与减压（原 A1 高档）'},
 {'id': 'V034',
  'name': 'home',
  'category': 'home',
  'cuisine': '',
  'aliases': [],
  'supports': [{'event': 'A2',
                'label': 'catching up on sleep at home',
                'cost': 0,
                'span': 1,
                'effect': {'energy': 0.2, 'stress': -0.05}},
               {'event': 'A6',
                'label': 'movies and games at home',
                'cost': 0,
                'span': 1,
                'effect': {'valence': 0.06, 'satiety': -0.05, 'stress': -0.06}},
               {'event': 'A6',
                'label': 'cook something good',
                'cost': 40,
                'span': 1,
                'effect': {'valence': 0.06, 'satiety': 0.25, 'stress': -0.05}}],
  'design_intent': '零成本基地：补觉/看片/下厨，三种宅法'},
 {'id': 'V035',
  'name': 'massage and spa',
  'category': 'rest',
  'cuisine': '',
  'aliases': ['SPA', 'spa'],
  'supports': [{'event': 'A2',
                'cost': 150,
                'span': 1,
                'effect': {'valence': 0.06, 'energy': 0.15, 'stress': -0.14}}],
  'design_intent': '付费休息中档：预算大幅加权到减压（原 A2 中档）'},
 {'id': 'V036',
  'name': 'hot spring hotel nearby',
  'category': 'rest',
  'cuisine': '',
  'aliases': [],
  'supports': [{'event': 'A2',
                'cost': 400,
                'span': 2,
                'effect': {'valence': 0.1, 'energy': 0.25, 'stress': -0.2}}],
  'design_intent': '高档休整：两时段，回血与减压都强（原 A2 高档）'},
 {'id': 'V037',
  'name': 'the park downstairs',
  'category': 'outdoors',
  'cuisine': '',
  'aliases': [],
  'supports': [{'event': 'A3',
                'cost': 0,
                'span': 1,
                'effect': {'valence': 0.03, 'stress': -0.08}}],
  'design_intent': '免费兜底散步点（原 A3 平价档）'},
 {'id': 'V038',
  'name': 'the riverside path',
  'category': 'outdoors',
  'cuisine': '',
  'aliases': [],
  'supports': [{'event': 'A3',
                'cost': 0,
                'span': 1,
                'effect': {'valence': 0.06, 'energy': 0.02, 'stress': -0.08}}],
  'design_intent': '免费散步加强版：心情更好还回点精力（原 A3 平价档）'},
 {'id': 'V039',
  'name': 'a hike just outside town',
  'category': 'outdoors',
  'cuisine': '',
  'aliases': [],
  'supports': [{'event': 'A3',
                'cost': 80,
                'span': 2,
                'effect': {'valence': 0.1, 'energy': -0.06, 'stress': -0.16}}],
  'design_intent': '两时段徒步：心情强但耗精力（原 A3 中档）'},
 {'id': 'V040',
  'name': 'a day trip to the next city',
  'category': 'travel',
  'cuisine': '',
  'aliases': [],
  'supports': [{'event': 'A4',
                'cost': 300,
                'span': 2,
                'effect': {'valence': 0.12, 'stress': -0.1}}],
  'design_intent': '平价短途：基础回血（原 A4 平价档）'},
 {'id': 'V041',
  'name': 'a seaside town',
  'category': 'travel',
  'cuisine': '',
  'aliases': [],
  'supports': [{'event': 'A4',
                'cost': 600,
                'span': 3,
                'effect': {'valence': 0.2, 'energy': 0.05, 'stress': -0.18}}],
  'design_intent': '中档旅行：三天，加权心情与减压（原 A4 中档）'},
 {'id': 'V042',
  'name': 'a far-away city',
  'category': 'travel',
  'cuisine': '',
  'aliases': [],
  'supports': [{'event': 'A4',
                'cost': 1200,
                'span': 4,
                'effect': {'valence': 0.27, 'energy': 0.08, 'stress': -0.22}}],
  'design_intent': '高档旅行：四天，全面加权（原 A4 高档）'},
 {'id': 'V043',
  'name': 'a run around the block',
  'category': 'exercise',
  'cuisine': '',
  'aliases': [],
  'supports': [{'event': 'A5',
                'cost': 0,
                'span': 1,
                'effect': {'valence': {'pull': [0.5, 0.1]},
                           'energy': {'pull': [0.5, 0.1]},
                           'stress': -0.08}}],
  'design_intent': '免费运动：以精力换降压（原 A5 平价档）'},
 {'id': 'V044',
  'name': 'the gym',
  'category': 'exercise',
  'cuisine': '',
  'aliases': [],
  'supports': [{'event': 'A5',
                'cost': 50,
                'span': 1,
                'effect': {'valence': 0.05, 'energy': -0.03, 'stress': -0.13}}],
  'design_intent': '中档运动：降压效率更高（原 A5 中档）'},
 {'id': 'V045',
  'name': 'a personal training session',
  'category': 'exercise',
  'cuisine': '',
  'aliases': [],
  'supports': [{'event': 'A5',
                'cost': 200,
                'span': 1,
                'effect': {'valence': 0.08, 'energy': -0.05, 'stress': -0.16}}],
  'design_intent': '高档运动：最强降压，略耗精力（原 A5 高档）'}]


def _resolve_ref(ref: str, flat: list[tuple[dict, dict]]) -> tuple[dict, dict] | None:
    """vid（"A1@V001"/"A6@V034#1"/"M2"）或场所 id（"V001"）精确解析；
    场所 id 命中时取其首个支持条目。"""
    for meta, variant in flat:
        if ref == variant["vid"]:
            return meta, variant
    for vn in get_venues():
        if ref == vn.get("id"):
            for meta, variant in flat:
                if variant.get("id") == vn["id"]:
                    return meta, variant
    return None


def _venue_match_texts(venue: dict) -> list[str]:
    return [venue.get("name", ""), venue.get("cuisine", ""),
            *[s.get("label", "") for s in venue.get("supports", [])],
            *venue.get("aliases", [])]


def _pick_support(venue: dict, flat: list[tuple[dict, dict]],
                  location: str | None = None, key: str = "") -> tuple[dict, dict] | None:
    """venue 的 flatten 条目里挑一条：location/查询词命中 support 标签者优先，否则首条。"""
    entries = [(m, v) for m, v in flat if v.get("id") == venue["id"]]
    if not entries:
        return None
    for kw in (location, key):
        if kw:
            for m, v in entries:
                if kw in v["location"] or v["location"] in kw:
                    return m, v
    return entries[0]


def find_variant(name_or_id: str, location: str | None = None) -> tuple[dict, dict] | None:
    """按事件名/vid/场所名/别名（+可选地点关键词）查地点支持条目。"""
    key = name_or_id.strip()
    flat = all_variants()
    # 1) 别名表命中（包含匹配）：值 = vid 或场所 id
    for alias, target in VARIANT_ALIASES.items():
        if alias in key:
            found = _resolve_ref(target, flat)
            if found:
                return found
    # 2) vid / 场所 id 精确匹配
    found = _resolve_ref(key, flat)
    if found:
        return found
    # 3) 场所名/菜系/别名/support 标签：精确场所名优先，其次双向包含（location 可再过滤到具体条目）
    venues = get_venues()
    for vn in venues:
        if key and key == vn.get("name"):
            picked = _pick_support(vn, flat, location, key)
            if picked:
                return picked
    for vn in venues:
        names = _venue_match_texts(vn)
        if key and any(n and (key in n or n in key) for n in names):
            picked = _pick_support(vn, flat, location, key)
            if picked:
                return picked
    # 4) 事件 action 名/id 匹配：有 location 选该地点条目，否则选最便宜的支持场所
    events = _event_index()
    for eid, meta in events.items():
        if not (key == eid or key in meta["action"] or meta["action"] in key):
            continue
        entries = [(m, v) for m, v in flat if m["id"] == eid]
        if not entries:
            continue
        if location:
            # 场所本名（去括号修饰）/support 标签优先，菜系兜底；别名不参与
            # （"快餐"这类泛词会把"楼下快餐"错误引到汉堡店）
            for want_cuisine in (False, True):
                for m, v in entries:
                    vn = next((x for x in venues if x["id"] == v.get("id")), {})
                    texts = [v["location"].split("（")[0], vn.get("name", "").split("（")[0]]
                    if want_cuisine:
                        texts = [vn.get("cuisine", "")]
                    if any(t and (location in t or t in location) for t in texts):
                        return m, v
        return min(entries, key=lambda mv: float(mv[1]["cost"]))
    # 5) 模糊匹配：事件名包含 / 地点名包含（如 "家里补觉"→好好休息）
    for meta, variant in flat:
        vloc = variant.get("location", variant.get("name", ""))
        if key and (key in meta["action"] or (vloc and (key in vloc or vloc in key))):
            return meta, variant
    return None


def affordable_variants(money: float) -> list[tuple[dict, dict]]:
    """买得起的地点支持条目（与 all_variants 同源过滤）。"""
    return [(a, v) for a, v in all_variants() if v["cost"] <= money]


# ---------------------------------------------------------------
# 活动检索：助手"先查再订"的入口（纯规则，无 LLM）
#
# 设计意图（取代原先的"关键词白名单 + 查不到就拒绝"）：
# 世界不该因为穷举词表里没有 "bowling" 就否认它存在。分工改为——
#   LLM 决定「做什么」：给出 query 与它判断的 category；
#   世界决定「有什么后果」：按类目裁定价格/时长/效果（第一公理不破）。
# 查不到时返回同类目的 nearest 候选，让助手能说"没有保龄球，
# 要不要换成同类的羽毛球/桌游"，而不是凭空编或反复道歉。
# ---------------------------------------------------------------


def _norm(s: str) -> str:
    return (s or "").strip().lower()


def search_activities(query: str = "", category: str | None = None,
                      money: float | None = None, limit: int = 8) -> dict:
    """按自由措辞 + 可选类目检索可安排的活动。

    返回 {"query", "category", "matches", "nearest", "categories"}：
      matches  —— query 命中的变体（动作名/地点名/菜系/别名/类目任一包含即算）
      nearest  —— matches 为空时的同类目替代候选（category 给定时按类目，
                  否则按 query 推断类目；都推不出则给各类目最便宜的一条）
      categories —— 世界里实际存在的类目及其候选数，供助手二次检索

    money 给定时只返回买得起的条目（与 affordable_variants 同义）。
    """
    q = _norm(query)
    cat = _norm(category) if category else ""
    pool = all_variants() if money is None else affordable_variants(money)

    def brief(action: dict, variant: dict) -> dict:
        return {
            "action": action.get("action", ""),
            "vid": variant.get("vid", ""),
            "location": variant.get("location") or variant.get("name", ""),
            "cost": float(variant.get("cost", 0) or 0),
            "span": int(variant.get("span", 1) or 1),
            "category": action.get("category", "") or variant.get("category", ""),
            "cuisine": variant.get("cuisine", ""),
        }

    def texts(action: dict, variant: dict) -> str:
        parts = [action.get("action", ""), variant.get("location", ""),
                 variant.get("name", ""), variant.get("cuisine", ""),
                 action.get("category", ""), variant.get("category", "")]
        return _norm(" | ".join(p for p in parts if p))

    matches: list[dict] = []
    for action, variant in pool:
        blob = texts(action, variant)
        if cat and cat not in blob:
            continue
        if q and q not in blob:
            # 退一步：按 query 的实义词逐个匹配（"bowling alley" → "bowling"）。
            # 只取 ≥3 字符的词：否则 "go bowling" 里的 "go" 会命中
            # "go for a walk" 这类常用动词，制造假阳性。
            if not any(len(w) >= 3 and w in blob for w in q.split()):
                continue
        matches.append(brief(action, variant))

    # 同类目/同动作去重后按价格升序（助手更可能先提便宜的）
    seen: set[str] = set()
    uniq: list[dict] = []
    for m in sorted(matches, key=lambda m: m["cost"]):
        if m["vid"] in seen:
            continue
        seen.add(m["vid"])
        uniq.append(m)
    matches = uniq[:limit]

    nearest: list[dict] = []
    if not matches:
        # 1) 助手给了类目 → 该类目全部候选
        # 2) 没给 → 用 PREF_KEYWORDS 推（"bowling" 推不出来是正常的，走 3）
        # 3) 都推不出 → 各类目最便宜的一条，给助手一张"世界有什么"的全景
        guess = cat
        if not guess and q:
            from usersim.contracts.persona import pref_category
            guess = _norm(pref_category(query) or "")
        if guess:
            nearest = [brief(a, v) for a, v in pool
                       if guess in _norm(a.get("category", "") or v.get("category", ""))]
            nearest = sorted(nearest, key=lambda m: m["cost"])[:limit]
        if not nearest:
            by_cat: dict[str, dict] = {}
            for action, variant in pool:
                c = action.get("category", "") or variant.get("category", "")
                b = brief(action, variant)
                if c and (c not in by_cat or b["cost"] < by_cat[c]["cost"]):
                    by_cat[c] = b
            nearest = sorted(by_cat.values(), key=lambda m: m["cost"])[:limit]

    counts: dict[str, int] = {}
    for action, variant in pool:
        c = action.get("category", "") or variant.get("category", "")
        if c:
            counts[c] = counts.get(c, 0) + 1

    return {
        "query": query,
        "category": category or "",
        "matches": matches,
        "nearest": nearest,
        "categories": [{"category": c, "count": n}
                       for c, n in sorted(counts.items(), key=lambda kv: -kv[1])],
    }


def category_fallback(category: str, money: float | None = None) -> dict | None:
    """类目 → 世界裁定的"代表性"数值（该类目的中位价候选）。

    用于 add_event_todo 收到目录外活动但助手给了 category 时：世界不认识
    "bowling"，但知道 exercise 类活动大致多少钱、多久、什么效果——
    取该类目按价格排序的中位条目作为裁定依据。效果仍来自配表，
    不让 LLM 自报（否则控制论指标失去意义）。
    """
    cat = _norm(category)
    if not cat:
        return None
    pool = all_variants() if money is None else affordable_variants(money)
    same = [(a, v) for a, v in pool
            if cat in _norm(a.get("category", "") or v.get("category", ""))]
    if not same:
        return None
    same.sort(key=lambda av: float(av[1].get("cost", 0) or 0))
    action, variant = same[len(same) // 2]
    return {
        "category": action.get("category", "") or variant.get("category", ""),
        "cost": float(variant.get("cost", 0) or 0),
        "span": int(variant.get("span", 1) or 1),
        "effect": dict(variant.get("effect") or {}),
        "ref_vid": variant.get("vid", ""),
    }


def income_for_archetype(archetype: str) -> int:
    for p in PROFESSIONS:
        if p["archetype"] == archetype:
            return int(p["income_per_slot"])
    return int(ECONOMY["work_income_per_slot"])