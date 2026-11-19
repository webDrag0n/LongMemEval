"""世界语料中→英映射表（C-1 全量替换的唯一词源）。

这张表是把世界从中文键切换到英文键的**唯一定稿**：所有替换脚本、配表迁移、
代码里的子串匹配表都从这里取词，避免同一个概念在不同文件里译法漂移
（漂移 = 匹配链失配 = 习惯化/满足曲线/人格调节静默失效）。

选词原则：
1. **动作名**用用户会真的说出口的短语（"go for a walk" 而非 "outdoor walking"）
   —— 它们会直接出现在对话与论文样例里；
2. **类目/facet/需求名**用学术惯用词（Big Five facet 采用 NEO-PI-R 的标准英文
   facet 名），保证论文可对照文献；
3. **子串匹配词**（SOCIAL/STIM/ACHIEVE、饥饿判定）必须给出**同义词集合**而非
   单个词：中文"吃"一个字能覆盖"吃好吃的/加餐/夜市小吃"，英文必须枚举
   eat/meal/dinner/food... 否则判定会漏。这是本次最易出错处。

命名空间说明：facet 键从「开放性.想象力」改为「openness.imagination」，
点号结构保持不变（trait() 的路径解析逻辑因此无需改动）。
"""

from __future__ import annotations

# ---------------------------------------------------------------
# 1. 大五域名与 30 facet（NEO-PI-R 标准英文 facet 名）
# ---------------------------------------------------------------

BIG5_DOMAIN_MAP: dict[str, str] = {
    "开放性": "openness",
    "尽责性": "conscientiousness",
    "外向性": "extraversion",
    "宜人性": "agreeableness",
    "神经质": "neuroticism",
}

FACET_MAP: dict[str, str] = {
    # openness
    "开放性.想象力": "openness.fantasy",
    "开放性.审美": "openness.aesthetics",
    "开放性.情感丰富": "openness.feelings",
    "开放性.尝新": "openness.actions",
    "开放性.思辨": "openness.ideas",
    "开放性.价值开放": "openness.values",
    # conscientiousness
    "尽责性.胜任感": "conscientiousness.competence",
    "尽责性.条理性": "conscientiousness.order",
    "尽责性.尽职": "conscientiousness.dutifulness",
    "尽责性.成就追求": "conscientiousness.achievement_striving",
    "尽责性.自律": "conscientiousness.self_discipline",
    "尽责性.审慎": "conscientiousness.deliberation",
    # extraversion
    "外向性.热情": "extraversion.warmth",
    "外向性.群居性": "extraversion.gregariousness",
    "外向性.果断": "extraversion.assertiveness",
    "外向性.活跃": "extraversion.activity",
    "外向性.寻求刺激": "extraversion.excitement_seeking",
    "外向性.积极情绪": "extraversion.positive_emotions",
    # agreeableness
    "宜人性.信任": "agreeableness.trust",
    "宜人性.直率": "agreeableness.straightforwardness",
    "宜人性.利他": "agreeableness.altruism",
    "宜人性.顺从": "agreeableness.compliance",
    "宜人性.谦逊": "agreeableness.modesty",
    "宜人性.同理心": "agreeableness.tender_mindedness",
    # neuroticism
    "神经质.焦虑": "neuroticism.anxiety",
    "神经质.愤怒敌意": "neuroticism.angry_hostility",
    "神经质.抑郁": "neuroticism.depression",
    "神经质.自我意识": "neuroticism.self_consciousness",
    "神经质.冲动性": "neuroticism.impulsiveness",
    "神经质.脆弱": "neuroticism.vulnerability",
}

# ---------------------------------------------------------------
# 2. 偏好类目 / 需求名
# ---------------------------------------------------------------

PREF_CATEGORY_MAP: dict[str, str] = {
    "饮食": "food",
    "休息": "rest",
    "户外": "outdoors",
    "旅行": "travel",
    "运动": "exercise",
    "居家": "home",
    "社交": "social",
    "文化": "culture",
    "音乐": "music",
    "学习": "learning",
    "自然": "nature",
}

NEED_NAME_MAP: dict[str, str] = {
    "饥饿": "hunger",
    "社交": "social",
    "刺激": "stimulation",
    "成就": "achievement",
}

# ---------------------------------------------------------------
# 3. 规范动作名（习惯化主键 + 目录 action）
# ---------------------------------------------------------------

ACTION_MAP: dict[str, str] = {
    "吃好吃的": "eat something good",
    "好好休息": "get some proper rest",
    "出门走走": "go for a walk",
    "短途旅行": "take a short trip",
    "运动健身": "work out",
    "宅家回血": "recharge at home",
    "文化看展": "see an exhibition",
    "咖啡小憩": "coffee break",
    "音乐放松": "unwind with music",
    "朋友小聚": "meet up with friends",
    "自然放空": "get out into nature",
    "自定义活动": "custom activity",
    "升级一餐": "upgrade a meal",
    "学习充电": "study session",
    "高质量睡眠": "high-quality sleep",
    # 习惯化配表里的模板类键
    "三餐": "daily meals",
    "睡眠": "sleep",
}

# ---------------------------------------------------------------
# 4. 菜系 / 场所名
# ---------------------------------------------------------------

CUISINE_MAP: dict[str, str] = {
    "火锅": "hotpot",
    "寿喜烧": "sukiyaki",
    "寿司": "sushi",
    "日料": "japanese",
    "烧烤": "bbq skewers",
    "川菜": "sichuan",
    "粤菜": "cantonese",
    "西餐": "western",
    "面馆": "noodles",
    "饺子": "dumplings",
    "素食": "vegetarian",
    "海鲜": "seafood",
    "咖啡甜品": "coffee and dessert",
    "居酒屋": "izakaya",
    "大排档": "street food stall",
    "私房菜": "private kitchen",
    "自助餐": "buffet",
    "泰餐": "thai",
    "韩料": "korean",
    "麻辣烫": "malatang",
    "轻食": "light bites",
    "日式拉面": "ramen",
    "快餐": "fast food",
}

VENUE_MAP: dict[str, str] = {
    "川渝老火锅（巷子里店）": "Old Sichuan Hotpot (back-alley branch)",
    "精品鲜货火锅（商场旗舰店）": "Premium Hotpot (mall flagship)",
    "寿喜烧专门店（和牛放题）": "Sukiyaki House (wagyu all-you-can-eat)",
    "回转寿司（商场店）": "Conveyor Sushi (mall branch)",
    "鮨·omakase（主厨发办）": "Sushi Omakase (chef's choice)",
    "深夜烧烤摊（街角炭火）": "Late-night Skewer Stall (corner charcoal grill)",
    "川香小馆（水煮鱼招牌）": "Sichuan Diner (boiled fish specialty)",
    "粤式茶餐厅（虾饺必点）": "Cantonese Tea House (must-order shrimp dumplings)",
    "牛排馆（纪念日之选）": "Steakhouse (for special occasions)",
    "兰州牛肉面馆（街角老店）": "Lanzhou Beef Noodles (old corner shop)",
    "东北饺子馆（手工现包）": "Northeastern Dumplings (hand-folded)",
    "素食斋（清淡养身）": "Vegetarian Kitchen (light and wholesome)",
    "海鲜大酒楼（宴请规格）": "Seafood Grand Restaurant (banquet grade)",
    "咖啡甜品店（街角落地窗）": "Coffee and Dessert Shop (corner window seats)",
    "深夜居酒屋（巷子深处）": "Late-night Izakaya (deep in the alley)",
    "路边大排档（夏夜小龙虾）": "Roadside Food Stall (summer crayfish)",
    "私房菜馆（预约制）": "Private Kitchen (reservation only)",
    "自助餐厅（烤肉火锅双拼）": "Buffet (grill and hotpot combo)",
    "泰餐厅（冬阴功招牌）": "Thai Restaurant (tom yum specialty)",
    "韩式烤肉（五花肉必点）": "Korean BBQ (must-order pork belly)",
    "麻辣烫小店（夜宵据点）": "Malatang Shop (late-night staple)",
    "轻食沙拉（健身搭子）": "Salad Bar (post-workout spot)",
    "日式拉面馆（一人食吧台）": "Ramen Shop (solo counter seating)",
    "汉堡快餐（出餐飞快）": "Burger Joint (fast service)",
    "地下 livehouse（周末场）": "Underground Livehouse (weekend show)",
    "市美术馆（常设展）": "City Art Museum (permanent collection)",
    "羽毛球馆（晚场两小时）": "Badminton Courts (two-hour evening slot)",
    "桌游店（拼桌友好）": "Board Game Cafe (open tables)",
    "滨江步道（落日机位）": "Riverside Boardwalk (sunset spot)",
    "独立书店（咖啡角）": "Indie Bookshop (coffee corner)",
    "楼下快餐": "fast food downstairs",
    "商场餐厅": "mall restaurant",
    "收藏多年的小店": "a little place you've loved for years",
    "家": "home",
    "按摩 SPA": "massage and spa",
    "周边温泉酒店": "hot spring hotel nearby",
    "楼下公园": "the park downstairs",
    "江边步道": "the riverside path",
    "近郊徒步": "a hike just outside town",
    "邻市一日": "a day trip to the next city",
    "海边小镇": "a seaside town",
    "远方城市": "a far-away city",
    "小区跑步": "a run around the block",
    "健身房": "the gym",
    "私教课": "a personal training session",
}

# 习惯化配表里用的是场所名**去掉括号后的前缀**（habit_resolve 会切掉"（…）"），
# 因此这些短键必须与 VENUE_MAP 的译名前缀保持一致。
VENUE_SHORT_MAP: dict[str, str] = {
    "川渝老火锅": "Old Sichuan Hotpot",
    "寿喜烧专门店": "Sukiyaki House",
    "深夜烧烤摊": "Late-night Skewer Stall",
    "回转寿司": "Conveyor Sushi",
    "粤式茶餐厅": "Cantonese Tea House",
    "咖啡甜品店": "Coffee and Dessert Shop",
}

# custom_activities.json 里的自定义活动地点名——它们也会作为变体 location
# 出现（覆盖率检查发现的遗漏），故并入场所命名空间。
CUSTOM_LOCATION_MAP: dict[str, str] = {
    "做顿好的": "cook something good",
    "家里补觉": "catching up on sleep at home",
    "看电影打游戏": "movies and games at home",
}

# ---------------------------------------------------------------
# 5. 子串匹配表：必须是**同义词集合**
# ---------------------------------------------------------------
# 中文单字/短词的覆盖面远大于英文单词（"吃"能命中"吃好吃的/夜市小吃/加餐"），
# 因此英文侧必须枚举同义词。漏词 = 该分支静默失效，故此处宁滥勿缺。

SOCIAL_EVENT_WORDS: tuple[str, ...] = (
    "meet up with friends", "friends", "invitation", "business dinner",
    "gathering", "party", "board game", "livehouse",
)

STIM_EVENT_WORDS: tuple[str, ...] = (
    "exhibition", "music", "nature", "custom activity",
    "mountains", "lake", "historic", "market", "theme park",
    "seaside", "hot spring", "night market", "day trip", "short trip",
    "museum", "bookshop", "livehouse",
)

ACHIEVE_EVENT_WORDS: tuple[str, ...] = (
    "practice problems", "online course", "work", "exam", "study",
    "deadline", "project",
)

# satisfaction() 的饥饿分支判定词（原中文："吃","餐","美食","火锅","寿喜烧"）
FOOD_WORDS: tuple[str, ...] = (
    "eat", "meal", "meals", "food", "dinner", "lunch", "breakfast",
    "hotpot", "sukiyaki", "sushi", "ramen", "noodles", "dumplings",
    "bbq", "buffet", "salad", "burger", "snack", "izakaya", "malatang",
    "seafood", "steak", "dessert", "coffee",
)

# persona_modifiers() 的工作/成就判定词（原中文："工作","刷题","网课","大考","项目","截止"）
WORK_ACHIEVE_WORDS: tuple[str, ...] = (
    "work", "practice problems", "online course", "exam", "project",
    "deadline", "study", "overtime",
)

# contracts/persona.py 的 PREF_KEYWORDS：事件名 → 偏好类目的关键词表。
# 同样必须是同义词集合：中文「吃」「餐」两字覆盖所有餐饮事件名，英文需枚举。
# 覆盖面要对齐 VENUE_MAP / ACTION_MAP 的实际译名（否则归类失败 → 偏好调节失效）。
PREF_KEYWORDS_EN: dict[str, tuple[str, ...]] = {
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

# catalog.category → 偏好类目的精确映射（原 CATEGORY_TO_PREF 的英文版；
# 两侧都用 PREF_CATEGORY_MAP 的值，故这里是恒等映射的子集）
CATEGORY_TO_PREF_EN: dict[str, str] = {
    "food": "food", "rest": "rest", "outdoors": "outdoors",
    "travel": "travel", "exercise": "exercise", "home": "home",
}

# 计划风格枚举（冻结特质：影响用户对"临时安排"的接受度）
PLANNING_STYLE_MAP: dict[str, str] = {
    "提前规划": "plans ahead",
    "随遇而安": "goes with the flow",
    "看心情": "depends on the mood",
}

# 社交回血方式（persona.prefs.social_recharge）。
# 实际只有两个取值（contracts/models.py 注释："独处 | 找人"），
# 不要凭想象扩充枚举——多余的键会掩盖真正的漏项。
SOCIAL_RECHARGE_MAP: dict[str, str] = {
    "独处": "being alone",
    "找人": "being around people",
}

# ---------------------------------------------------------------
# 6. 别名表（LLM 自由措辞 → 配表变体）
# ---------------------------------------------------------------
# 原表是中文口语别名，assistant 改说英文后已基本失效（本次顺带修复）。
# 值（vid / 场所 id）保持不变，只换键。

VARIANT_ALIAS_MAP: dict[str, str] = {
    # sleep / rest
    "early night": "A2@V034", "catch up on sleep": "A2@V034",
    "sleep": "A2@V034", "rest": "A2@V034", "nap": "A2@V034",
    # walk
    "walk": "A3@V037", "stroll": "A3@V037", "park": "A3@V037",
    "get outside": "A3@V037",
    # exercise
    "run": "A5@V043", "running": "A5@V043", "jog": "A5@V043",
    "exercise": "A5@V043", "gym": "A5@V044", "workout": "A5@V044",
    # food
    "big meal": "A1@V032", "nice meal": "A1@V032", "good food": "A1@V032",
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
    # sleep / meal tiers
    "wind-down routine": "S2", "high-quality sleep": "S2",
    "extra food": "M2", "takeout": "M2", "delivery": "M2",
}

# ---------------------------------------------------------------
# 7. 天气 / 职业 / 性格原型 / 作息
# ---------------------------------------------------------------

WEATHER_MAP: dict[str, str] = {
    "晴": "clear",
    "多云": "cloudy",
    "阴": "overcast",
    "小雨": "light rain",
    "大雨": "heavy rain",
    "暴雨": "downpour",
    "雪": "snow",
    "雾": "fog",
    "大风": "windy",
    "闷热": "muggy",
    "降温": "cold snap",
    "回暖": "warming up",
}

PROFESSION_MAP: dict[str, str] = {
    "程序员": "software engineer",
    "设计师": "designer",
    "教师": "teacher",
    "倒班护士": "shift nurse",
    "销售": "sales rep",
    "自由职业": "freelancer",
    "研究生": "grad student",
    "创业者": "founder",
    "财务": "accountant",
    "记者": "journalist",
}

# professions.json 的 archetype 字段：比 name 更具体的人物设定描述，
# 会作为 persona.archetype 直接进 prompt（"You are {name}, {archetype}"）。
ARCHETYPE_MAP: dict[str, str] = {
    "高压互联网从业者": "high-pressure tech worker",
    "自由插画师": "freelance illustrator",
    "备考研究生": "grad student cramming for exams",
    "初创公司创始人": "startup founder",
    "倒班护士": "shift nurse",
    "远程程序员": "remote software engineer",
}

# template_events.json：每日模板事件的名称与地点
TEMPLATE_EVENT_MAP: dict[str, str] = {
    "上午工作": "morning work",
    "下午工作": "afternoon work",
    "晚间休整": "evening wind-down",
    "周末休闲": "weekend downtime",
}

TEMPLATE_LOCATION_MAP: dict[str, str] = {
    "公司": "the office",
    "家": "home",
    "外面": "out and about",
}

PERSONALITY_MAP: dict[str, str] = {
    "沉稳内敛": "steady and reserved",
    "热情外向": "warm and outgoing",
    "敏感焦虑": "sensitive and anxious",
}


# 餐食/睡眠档位（meal_tiers.json / sleep_tiers.json 的 name 与 tier）。
# tier 是档位标识（被 state_tracker 的剂量表按名引用），name 是展示名。
MEAL_TIER_MAP: dict[str, str] = {
    "随便对付一口": "grab whatever",
    "日常家常": "ordinary home cooking",
    "品质外卖": "decent takeout",
}

SLEEP_TIER_MAP: dict[str, str] = {
    "熬夜后浅睡": "short sleep after a late night",
    "正常睡眠": "normal sleep",
    "高质量睡眠（助眠仪式）": "high-quality sleep (wind-down routine)",
}

TIER_LEVEL_MAP: dict[str, str] = {
    "应付": "minimal",
    "日常": "ordinary",
    "品质": "quality",
    "劣质": "poor",
}

# custom_activities.json 的 keywords：LLM 自由措辞 → 自定义活动的匹配池。
# 按活动分组给出英文同义词（原中文每项 5-8 个词，英文同等覆盖）。
CUSTOM_KEYWORDS_EN: dict[str, tuple[str, ...]] = {
    "see an exhibition": ("art museum", "exhibition", "see an exhibition",
                          "museum", "art show", "gallery"),
    "cook something good": ("cook", "cooking", "home-cooked", "make dinner",
                            "kitchen"),
    "coffee break": ("afternoon tea", "pastry", "milk tea", "dessert",
                     "coffee"),
    "unwind with music": ("vinyl", "music", "listen to music", "records",
                          "concert", "gig"),
    "meet up with friends": ("friends", "gathering", "group dinner",
                             "catch up", "grab food together"),
    "study session": ("study", "reading", "read", "course", "revision",
                      "maths", "thesis", "proposal"),
    "get out into nature": ("zone out", "stare into space", "fresh air",
                            "see the sea", "hiking"),
}


def all_maps() -> dict[str, dict[str, str]]:
    """供迁移脚本遍历的全部"键→键"映射（不含词集合类）。"""
    return {
        "big5_domain": BIG5_DOMAIN_MAP,
        "facet": FACET_MAP,
        "pref_category": PREF_CATEGORY_MAP,
        "need": NEED_NAME_MAP,
        "action": ACTION_MAP,
        "cuisine": CUISINE_MAP,
        "venue": VENUE_MAP,
        "venue_short": VENUE_SHORT_MAP,
        "custom_location": CUSTOM_LOCATION_MAP,
        "weather": WEATHER_MAP,
        "profession": PROFESSION_MAP,
        "personality": PERSONALITY_MAP,
        "planning_style": PLANNING_STYLE_MAP,
        "social_recharge": SOCIAL_RECHARGE_MAP,
        "meal_tier": MEAL_TIER_MAP,
        "sleep_tier": SLEEP_TIER_MAP,
        "tier_level": TIER_LEVEL_MAP,
        "archetype": ARCHETYPE_MAP,
        "template_event": TEMPLATE_EVENT_MAP,
        "template_location": TEMPLATE_LOCATION_MAP,
    }


def check_collisions() -> list[str]:
    """同一张表内不得有两个中文键映射到同一英文值（会导致键合并、数值错配）。"""
    issues = []
    for name, m in all_maps().items():
        seen: dict[str, str] = {}
        for cn, en in m.items():
            if en in seen:
                issues.append(f"{name}: {cn!r} 与 {seen[en]!r} 都映射到 {en!r}")
            seen[en] = cn
    return issues