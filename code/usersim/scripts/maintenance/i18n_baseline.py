"""世界语料英文化（C-1）的数值回归工具。

用途：在把中文键（动作名/场所名/类目/facet/职业/需求名…）替换为英文之前，先把
世界的**数值行为**抓成指纹快照；替换之后再抓一次，逐项比对。

为什么必须有它：这些中文串同时是 LLM 的显示名与代码的匹配主键，耦合点有三类：
  1. 字典键     —— habituation.json / needs.json / persona_modulation.json
  2. 子串匹配   —— SOCIAL_EVENTS / STIM_EVENTS / ACHIEVE_EVENTS、satisfaction()
                   里的 ("吃","餐","美食"...)、persona_modifiers 里的 ("工作","刷题"...)
  3. 点号路径   —— trait(big5, facets, "外向性.群居性")
漏改任一侧都不会抛异常，只会静默失配：习惯化不再衰减、满足曲线恒为 1.0、
人格调节倍率恒为默认。这类回归单测覆盖不到，必须靠"翻译前后数值一致"来守。

v2 修复（v1 是假保险，故意破坏 habituation.json 的键它却报 OK）：
  - 习惯化遍历 **JSON 配表键 + Python 默认键** 的并集，并直连 habit_params(…, overrides)
  - 动力学轨迹改为**带真实落单事件**，让 _effective_events 的习惯化/剂量/偏好全部跑到
  - 新增匹配链覆盖率探针：子串表命中率、别名解析率、facet 路径取值率
    —— 失配时这些比率会掉，是比数值更灵敏的前哨

用法：
    python scripts/maintenance/i18n_baseline.py before.json
    python scripts/maintenance/i18n_baseline.py after.json
    python scripts/maintenance/i18n_baseline.py --diff before.json after.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from usersim.config import load_system_config  # noqa: E402
from usersim.world import anthro  # noqa: E402
from usersim.world.anthro import (  # noqa: E402
    HABITUATION_DEFAULTS,
    Needs,
    hab_weight,
    habit_params,
    habit_resolve,
    persona_modifiers,
    preference_modifiers,
)
from usersim.world.balance import load_overrides  # noqa: E402
from usersim.world.catalog import VARIANT_ALIASES, all_variants, find_variant  # noqa: E402
from usersim.world.world import World  # noqa: E402

_SEEDS = (42, 101, 303, 505)
_SLOTS = 24
_DT_SAMPLES = (0, 1, 2, 4, 8, 16, 32, 999)

# 固定的效果向量：探测调节函数的倍率，与具体事件无关
_PROBE_EFFECT = {"valence": 0.10, "energy": -0.05, "satiety": 0.15, "stress": -0.08}


def _overrides() -> dict:
    """运行期生效的配表（config/balance/*.json）。

    与 World.__init__ 取的是同一份（self._balance = load_overrides()），
    因此这里探测到的习惯化/需求/人格公式就是世界实际使用的那份。
    """
    try:
        return load_overrides() or {}
    except Exception:
        return {}


# ---------------------------------------------------------------
# 1. 习惯化：遍历 JSON 配表键 ∪ Python 默认键
# ---------------------------------------------------------------

def _habituation_fingerprint() -> dict:
    ov = _overrides()
    table = (ov.get("habituation") or {})
    keys = sorted(set(table) | set(HABITUATION_DEFAULTS))
    rows = []
    for key in keys:
        w_min, tau, curve = habit_params(key, ov)
        rows.append({
            "params": [round(float(w_min), 6), round(float(tau), 6), str(curve)],
            "weights": [round(hab_weight(dt, w_min, tau, curve), 6) for dt in _DT_SAMPLES],
            # 关键：该键能否被 habit_resolve 以"动作 · 地点"形式命中
            "resolves_as_location": habit_resolve(f"某动作 · {key}", ov) == key,
            "from_json": key in table,
        })
    rows.sort(key=lambda r: (r["params"][0], r["params"][1], r["params"][2],
                             r["resolves_as_location"], r["from_json"]))
    return {
        "key_count": len(keys),
        "json_key_count": len(table),
        # 非默认参数的键数：若配表失配，这些键会退回 HAB_DEFAULT，数量就变了
        "non_default_param_count": sum(
            1 for r in rows if tuple(r["params"]) != (
                round(anthro.HAB_DEFAULT[0], 6), round(anthro.HAB_DEFAULT[1], 6),
                anthro.HAB_DEFAULT[2])
        ),
        "rows": rows,
    }


# ---------------------------------------------------------------
# 2. 子串匹配链覆盖率：失配的最灵敏前哨
# ---------------------------------------------------------------

def _match_coverage_fingerprint() -> dict:
    """用目录里的**真实事件名**去打子串匹配表，记录命中数。

    翻译后若 SOCIAL_EVENTS / STIM_EVENTS / satisfaction 的词表没同步，
    命中数会掉——这比等数值漂移更早暴露问题。
    """
    ov = _overrides()
    names = sorted({v.get("name", "") for _a, v in all_variants()} |
                   {v.get("location", "") for _a, v in all_variants()})
    names = [n for n in names if n]

    needs = Needs()
    social = sum(1 for n in names if any(k in n for k in anthro.SOCIAL_EVENTS))
    stim = sum(1 for n in names if any(k in n for k in anthro.STIM_EVENTS))
    achieve = sum(1 for n in names if any(k in n for k in anthro.ACHIEVE_EVENTS))

    # satisfaction 分支命中：返回值 != 1.0 说明走进了某个需求分支
    satisfied = sum(1 for n in names if abs(needs.satisfaction(n, ov) - 1.0) > 1e-9)

    # 别名解析率：VARIANT_ALIASES 的每个键都应能解析到有效变体。
    # 这是现存 bug 的观测点——assistant 已改说英文，中文别名表当前几乎命不中，
    # 翻译后该比率应当回升。
    alias_keys = sorted(VARIANT_ALIASES)
    alias_hit = 0
    for a in alias_keys:
        try:
            if find_variant(a):
                alias_hit += 1
        except Exception:
            pass

    return {
        "name_pool_size": len(names),
        "social_hits": social,
        "stim_hits": stim,
        "achieve_hits": achieve,
        "satisfaction_branch_hits": satisfied,
        "alias_total": len(alias_keys),
        "alias_resolved": alias_hit,
    }


# ---------------------------------------------------------------
# 3. 人格 / 偏好调节倍率：探测 facet 路径与公式键
# ---------------------------------------------------------------

def _modifier_fingerprint() -> dict:
    """对固定 effect 施加 persona/preference 调节，记录结果向量。

    facet 路径（"外向性.群居性"）或公式键（"神经质"）失配时，倍率会塌回默认，
    这里的数值随即改变。
    """
    ov = _overrides()
    out = {}
    for seed in _SEEDS:
        w = World(seed=seed, days=2, cfg=load_system_config())
        p = w.persona
        names = [v.get("name", "") for _a, v in all_variants()][:12]
        rows = []
        for nm in names:
            eff = persona_modifiers(p.big5, nm, dict(_PROBE_EFFECT),
                                    facets=getattr(p, "facets", None), overrides=ov)
            eff = preference_modifiers(getattr(p, "prefs", None), nm, eff)
            rows.append({k: round(float(v), 6) for k, v in sorted(eff.items())
                         if isinstance(v, (int, float))})
        # 按数值排序，与事件名无关
        rows.sort(key=lambda r: json.dumps(r, sort_keys=True))
        out[str(seed)] = rows
    return out


# ---------------------------------------------------------------
# 4. 动力学：带真实落单事件的轨迹（让习惯化/剂量真正执行）
# ---------------------------------------------------------------

def _dynamics_fingerprint() -> dict:
    """固定 seed 推进世界，**每隔两个 slot 落一单恢复事件**。

    v1 的教训：空世界只跑自然漂移，习惯化代码路径压根不执行，故对配表失配无感。
    这里用目录里的真实动作轮转落单，把 _effective_events 的全链路带起来。

    v3 修复：v2 把所有单都投向 `(w.slot + 1) % 4`，于是除首单外**全部因同槽
    冲突失败**（实测 6 个探针仅 1 个 ok）。落单数取决于冲突情况而非键是否匹配，
    指纹因此既不稳定又无法区分"失配"与"撞槽"。改为显式轮转 day_offset 与 slot，
    让每单落在互不冲突的位置，并记录成功/失败计数——落单成功率本身成为断言项。
    """
    actions = [(a.get("action", ""), v.get("location", ""))
               for a, v in all_variants()]
    out = {}
    for seed in _SEEDS:
        w = World(seed=seed, days=10, cfg=load_system_config())
        traj = []
        ok_n = fail_n = 0
        for i in range(_SLOTS):
            if i % 2 == 0 and actions:
                act, loc = actions[(i // 2) % len(actions)]
                # 轮转到未来不同天/不同槽，避开彼此与模板事件的占用
                day_off = 1 + (i // 8)
                slot = (i // 2) % 4
                try:
                    res = w.add_event_todo(act, day_off, slot, "regression probe",
                                           {}, location=loc or None)
                    if getattr(res, "ok", False):
                        ok_n += 1
                    else:
                        fail_n += 1
                except Exception:
                    fail_n += 1
            w.step_slot()
            traj.append([round(w.x.valence, 6), round(w.x.energy, 6),
                         round(w.x.satiety, 6), round(w.x.stress, 6),
                         round(w.money, 4)])
        out[str(seed)] = {
            "traj": traj,
            # 落单成功率：键失配会让 find_variant 查不到变体 → 失败数上升
            "book_ok": ok_n,
            "book_fail": fail_n,
            # 习惯化跟踪字典的规模：落单生效才会增长，失配时会偏小
            "last_done_size": len(w._last_done),
            "last_variants_size": sum(len(v) for v in w._last_variants.values()),
        }
    return out


# ---------------------------------------------------------------
# 5. 目录经济 / persona 数值骨架 / 效用档位
# ---------------------------------------------------------------

def _norm_effect(eff) -> dict:
    out: dict[str, float] = {}

    def walk(node, prefix: str = "") -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                walk(v, f"{prefix}.{k}" if prefix else str(k))
        elif isinstance(node, (list, tuple)):
            for i, v in enumerate(node):
                walk(v, f"{prefix}[{i}]")
        elif isinstance(node, (int, float)):
            out[prefix] = round(float(node), 6)

    walk(eff or {})
    return dict(sorted(out.items()))


def _catalog_fingerprint() -> dict:
    rows = []
    for _action, variant in all_variants():
        rows.append({
            "cost": round(float(variant.get("cost", 0) or 0), 4),
            "span": int(variant.get("span", 1) or 1),
            "effect": _norm_effect(variant.get("effect")),
            "replaces_meal": bool(variant.get("replaces_meal", False)),
        })
    rows.sort(key=lambda r: (r["cost"], r["span"], json.dumps(r["effect"], sort_keys=True)))
    return {"count": len(rows), "rows": rows}


def _persona_fingerprint() -> dict:
    out = {}
    for seed in _SEEDS:
        w = World(seed=seed, days=2, cfg=load_system_config())
        p = w.persona
        prefs = getattr(p, "prefs", None)
        facets = getattr(p, "facets", {}) or {}
        # trait() 取值探针：facet 路径失配时会退回域分，命中数随之改变
        probe_paths = ["外向性.群居性", "外向性.热情", "神经质.焦虑", "神经质.脆弱",
                       "开放性.尝新", "开放性.审美", "尽责性.自律", "宜人性.同理心"]
        trait_vals = sorted(round(float(anthro.trait(p.big5, facets, k)), 6)
                            for k in probe_paths)
        out[str(seed)] = {
            "facets_sorted": sorted(int(v) for v in facets.values()),
            "big5_sorted": sorted(int(v) for v in (p.big5 or {}).values()),
            "x0": [round(p.x0.valence, 6), round(p.x0.energy, 6),
                   round(p.x0.satiety, 6), round(p.x0.stress, 6)],
            "pref_categories_sorted": sorted(
                round(float(v), 6) for v in (getattr(prefs, "categories", {}) or {}).values()),
            "trait_probe_sorted": trait_vals,
            "interruption_tolerance": round(
                float(getattr(prefs, "interruption_tolerance", 0) or 0), 6),
        }
    return out


def _utility_tier_fingerprint() -> dict:
    ov = _overrides()
    table = (ov.get("habituation") or {})
    keys = sorted(set(table) | set(HABITUATION_DEFAULTS))[:3]
    out = {}
    for seed in _SEEDS:
        w = World(seed=seed, days=4, cfg=load_system_config())
        for i, k in enumerate(keys):
            w._last_done[k] = w.t - i * 10
        menu = w.utility_menu()
        done = [l for l in menu if " -- " in l]
        return_fresh = [l for l in menu if l.startswith("Not tried yet")]
        out[str(seed)] = {
            "done_count": len(done),
            "fresh_count": len(return_fresh),
            "distinct_tiers": len({l.split(" -- ", 1)[1] for l in done}),
        }
    return out


def snapshot() -> dict:
    return {
        "habituation": _habituation_fingerprint(),
        "match_coverage": _match_coverage_fingerprint(),
        "modifiers": _modifier_fingerprint(),
        "dynamics": _dynamics_fingerprint(),
        "catalog": _catalog_fingerprint(),
        "persona": _persona_fingerprint(),
        "utility_tiers": _utility_tier_fingerprint(),
    }


def _diff(a, b, path: str = "") -> list[str]:
    issues = []
    if type(a) is not type(b):
        return [f"{path}: type {type(a).__name__} != {type(b).__name__}"]
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a:
                issues.append(f"{path}.{k}: missing in BEFORE")
            elif k not in b:
                issues.append(f"{path}.{k}: missing in AFTER")
            else:
                issues += _diff(a[k], b[k], f"{path}.{k}")
    elif isinstance(a, list):
        if len(a) != len(b):
            issues.append(f"{path}: length {len(a)} != {len(b)}")
        else:
            for i, (x, y) in enumerate(zip(a, b)):
                issues += _diff(x, y, f"{path}[{i}]")
    elif a != b:
        issues.append(f"{path}: {a!r} != {b!r}")
    return issues


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", nargs="?")
    ap.add_argument("--diff", nargs=2, metavar=("BEFORE", "AFTER"))
    args = ap.parse_args()

    if args.diff:
        before = json.loads(Path(args.diff[0]).read_text(encoding="utf-8"))
        after = json.loads(Path(args.diff[1]).read_text(encoding="utf-8"))
        issues = _diff(before, after)
        if not issues:
            print("OK: 两份快照数值完全一致")
            return 0
        print(f"FAIL: {len(issues)} 处不一致")
        for s in issues[:60]:
            print(" ", s)
        if len(issues) > 60:
            print(f"  ... 另有 {len(issues) - 60} 处")
        return 1

    if not args.out:
        ap.error("需要给出快照输出路径，或使用 --diff")
    snap = snapshot()
    Path(args.out).write_text(json.dumps(snap, ensure_ascii=False, indent=1),
                              encoding="utf-8")
    hab = snap["habituation"]
    mc = snap["match_coverage"]
    print(f"快照已写入 {args.out}")
    print(f"  habituation: {hab['key_count']} keys "
          f"(json={hab['json_key_count']}, non-default-params={hab['non_default_param_count']})")
    print(f"  match coverage: social={mc['social_hits']} stim={mc['stim_hits']} "
          f"achieve={mc['achieve_hits']} satisfy={mc['satisfaction_branch_hits']} "
          f"alias={mc['alias_resolved']}/{mc['alias_total']}")
    print(f"  catalog variants: {snap['catalog']['count']}")
    print(f"  dynamics seeds: {len(snap['dynamics'])} "
          f"(last_done={snap['dynamics'][str(_SEEDS[0])]['last_done_size']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())