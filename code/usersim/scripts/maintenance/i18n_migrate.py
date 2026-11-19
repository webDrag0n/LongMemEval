"""config/balance/*.json 与 questionnaire.json 的中→英键迁移脚本（C-1）。

为什么用脚本而不是手改：venues.json 269 行、questionnaire.json 120 行，手改必漏；
而漏改不报错、只静默失配。脚本按 i18n_map 的定稿映射逐字段替换，并在最后打印
**未命中映射的残留中文值**，让漏项立刻可见。

替换范围（只动"值"，不动结构与数字）：
  habituation.json        键（动作名 / 场所短名）
  needs.json              键（饥饿/社交/刺激/成就）
  persona_modulation.json 键（五大域名）
  venues.json             name / category / cuisine / aliases
  recovery_actions.json   action / category
  custom_activities.json  name / location / category
  meal_tiers.json         name / label
  sleep_tiers.json        name / label
  template_events.json    name / slot / location
  disturbances.json       name
  professions.json        name
  personalities.json      键（性格原型名）
  weather.json            键（天气名）

用法：
    python scripts/maintenance/i18n_migrate.py --dry-run   # 只报告，不写盘
    python scripts/maintenance/i18n_migrate.py             # 实际写盘
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from usersim.world.i18n_map import (  # noqa: E402
    ACTION_MAP,
    ARCHETYPE_MAP,
    BIG5_DOMAIN_MAP,
    CUISINE_MAP,
    CUSTOM_KEYWORDS_EN,
    CUSTOM_LOCATION_MAP,
    MEAL_TIER_MAP,
    NEED_NAME_MAP,
    PERSONALITY_MAP,
    PLANNING_STYLE_MAP,
    PREF_CATEGORY_MAP,
    PROFESSION_MAP,
    SLEEP_TIER_MAP,
    SOCIAL_RECHARGE_MAP,
    TEMPLATE_EVENT_MAP,
    TEMPLATE_LOCATION_MAP,
    TIER_LEVEL_MAP,
    VENUE_MAP,
    VENUE_SHORT_MAP,
    WEATHER_MAP,
)

BALANCE_DIR = PROJECT_ROOT / "config" / "balance"
CN = re.compile(r"[\u4e00-\u9fff]")

# 场所命名空间：全名、短名与自定义活动地点共用
LOCATION_MAP = {**VENUE_MAP, **VENUE_SHORT_MAP, **CUSTOM_LOCATION_MAP}
# 动作命名空间：动作名 + 场所短名（habituation 的键混用两者）
ACTION_OR_VENUE = {**ACTION_MAP, **VENUE_SHORT_MAP}
# 时段名（template_events 的 slot 字段）
SLOT_MAP = {"上午": "morning", "下午": "afternoon", "晚上": "evening", "深夜": "late night"}


def _map_keys(obj: dict, mapping: dict[str, str]) -> dict:
    """按映射改写字典的**键**，未命中的键原样保留（留给残留检查发现）。"""
    return {mapping.get(k, k): v for k, v in obj.items()}


def _map_field(items: list[dict], field: str, mapping: dict[str, str]) -> None:
    """就地改写列表中每项的某个字符串字段。"""
    for it in items:
        v = it.get(field)
        if isinstance(v, str) and v in mapping:
            it[field] = mapping[v]


def _map_list_field(items: list[dict], field: str, mapping: dict[str, str]) -> None:
    """就地改写列表中每项的某个字符串列表字段（如 aliases）。"""
    for it in items:
        v = it.get(field)
        if isinstance(v, list):
            it[field] = [mapping.get(x, x) if isinstance(x, str) else x for x in v]


def _load(name: str):
    p = BALANCE_DIR / name
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def _save(name: str, data, dry: bool) -> None:
    if dry:
        return
    p = BALANCE_DIR / name
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                 encoding="utf-8")


def migrate(dry: bool) -> list[str]:
    """执行迁移，返回仍含中文的 (文件, 路径, 值) 报告行。"""
    touched: dict[str, object] = {}

    # --- 以"键"为中文的配表 ---
    for name, mapping in (
        ("habituation.json", ACTION_OR_VENUE),
        ("needs.json", NEED_NAME_MAP),
        ("persona_modulation.json", BIG5_DOMAIN_MAP),
        ("personalities.json", PERSONALITY_MAP),
    ):
        d = _load(name)
        if isinstance(d, dict):
            touched[name] = _map_keys(d, mapping)

    # personalities.json：bias 的**内层**键是大五域名，planning_style /
    # social_recharge 是枚举值——dry-run 的残留报告暴露了这三处嵌套。
    pers = touched.get("personalities.json")
    if isinstance(pers, dict):
        for row in pers.values():
            if not isinstance(row, dict):
                continue
            if isinstance(row.get("bias"), dict):
                row["bias"] = _map_keys(row["bias"], BIG5_DOMAIN_MAP)
            for field, m in (("planning_style", PLANNING_STYLE_MAP),
                             ("social_recharge", SOCIAL_RECHARGE_MAP)):
                v = row.get(field)
                if isinstance(v, str) and v in m:
                    row[field] = m[v]

    # weather.json：states 是中文天气名列表，state_effects /
    # outdoor_modifiers 以天气名为键——三处都要换，否则天气效果查不到。
    wx = _load("weather.json")
    if isinstance(wx, dict):
        if isinstance(wx.get("states"), list):
            wx["states"] = [WEATHER_MAP.get(s, s) for s in wx["states"]]
        for sect in ("state_effects", "outdoor_modifiers"):
            if isinstance(wx.get(sect), dict):
                wx[sect] = _map_keys(wx[sect], WEATHER_MAP)
        touched["weather.json"] = wx

    # --- 以"字段值"为中文的配表 ---
    venues = _load("venues.json")
    if isinstance(venues, list):
        _map_field(venues, "name", LOCATION_MAP)
        _map_field(venues, "category", PREF_CATEGORY_MAP)
        _map_field(venues, "cuisine", CUISINE_MAP)
        # aliases 旧值是中文口语词，整体丢弃并由 catalog.VARIANT_ALIASES 承担
        # 自由措辞匹配——保留中文别名只会让英文对话永远命不中。
        for v in venues:
            if isinstance(v.get("aliases"), list):
                v["aliases"] = [CUISINE_MAP.get(a, a) for a in v["aliases"]
                                if not CN.search(CUISINE_MAP.get(a, a))]
            # supports[].label 是"同一场所支持多个动作"时的分支名（如家 →
            # 补觉/看电影/做饭），参与 venue_aliases 匹配池，必须一并替换。
            for sup in v.get("supports") or []:
                lab = sup.get("label")
                if isinstance(lab, str):
                    sup["label"] = LOCATION_MAP.get(lab, ACTION_MAP.get(lab, lab))
        touched["venues.json"] = venues

    acts = _load("recovery_actions.json")
    if isinstance(acts, list):
        _map_field(acts, "action", ACTION_MAP)
        _map_field(acts, "category", PREF_CATEGORY_MAP)
        touched["recovery_actions.json"] = acts

    customs = _load("custom_activities.json")
    if isinstance(customs, list):
        _map_field(customs, "name", {**ACTION_MAP, **CUSTOM_LOCATION_MAP})
        _map_field(customs, "location", LOCATION_MAP)
        _map_field(customs, "category", PREF_CATEGORY_MAP)
        # keywords 是 LLM 自由措辞的匹配池，按**翻译后的 name** 取对应英文词集；
        # 原中文词在英文对话里永远命不中，必须整组替换而非逐词翻译。
        for it in customs:
            kw = CUSTOM_KEYWORDS_EN.get(str(it.get("name", "")))
            if kw and isinstance(it.get("keywords"), list):
                it["keywords"] = list(kw)
        touched["custom_activities.json"] = customs

    # meal/sleep 档位：name 是展示名，tier 是被剂量表引用的档位标识，
    # 两者都要换（dry-run 残留报告暴露了 tier 字段）。
    for name, tier_map in (("meal_tiers.json", MEAL_TIER_MAP),
                           ("sleep_tiers.json", SLEEP_TIER_MAP)):
        tiers = _load(name)
        if isinstance(tiers, list):
            _map_field(tiers, "name", {**tier_map, **ACTION_OR_VENUE})
            _map_field(tiers, "label", {**tier_map, **ACTION_OR_VENUE})
            _map_field(tiers, "tier", TIER_LEVEL_MAP)
            _map_field(tiers, "location", LOCATION_MAP)
            touched[name] = tiers

    tmpl = _load("template_events.json")
    if isinstance(tmpl, list):
        _map_field(tmpl, "slot", SLOT_MAP)
        _map_field(tmpl, "name", TEMPLATE_EVENT_MAP)
        _map_field(tmpl, "location", {**TEMPLATE_LOCATION_MAP, **LOCATION_MAP})
        touched["template_events.json"] = tmpl

    profs = _load("professions.json")
    if isinstance(profs, list):
        _map_field(profs, "name", PROFESSION_MAP)
        # archetype 直接进 prompt（"You are {name}, {archetype}"）
        _map_field(profs, "archetype", ARCHETYPE_MAP)
        touched["professions.json"] = profs

    for name, data in touched.items():
        _save(name, data, dry)

    # --- 残留中文检查 ---
    # 只报告**参与匹配**的字段。design_intent / note / rule / intent /
    # accumulate / satisfy_events 是给人看的配表注释，不进 prompt 也不做匹配，
    # 把它们算进残留会淹没真正的漏项（dry-run 实测 190 处里 187 处是注释）。
    DOC_FIELDS = {"design_intent", "note", "rule", "intent", "accumulate",
                  "satisfy_events", "desc", "description", "comment"}
    report: list[str] = []

    def walk(node, path: str, fname: str, field: str = "") -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                if CN.search(str(k)):
                    report.append(f"{fname}: KEY {path}.{k}")
                walk(v, f"{path}.{k}", fname, str(k))
            return
        if isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, f"{path}[{i}]", fname, field)
            return
        if isinstance(node, str) and CN.search(node) and field not in DOC_FIELDS:
            report.append(f"{fname}: {path} = {node[:48]}")

    for name, data in touched.items():
        walk(data, "", name)
    return report


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    report = migrate(args.dry_run)
    mode = "DRY-RUN（未写盘）" if args.dry_run else "已写盘"
    print(f"迁移完成（{mode}）")
    if report:
        print(f"\n仍含中文的残留项 {len(report)} 处（design_intent 等纯注释字段可忽略）：")
        for line in report[:50]:
            print("  ", line)
        if len(report) > 50:
            print(f"   ... 另有 {len(report) - 50} 处")
    else:
        print("无中文残留")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())