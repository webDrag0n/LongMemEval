
"""search_activities / category_fallback / out-of-catalogue booking 测试。"""

import pytest

from usersim.config import load_system_config
from usersim.contracts.persona import PREF_CATEGORIES
from usersim.world import World
from usersim.world.catalog import (
    all_variants,
    category_fallback,
    find_variant,
    search_activities,
)


def _world(seed=1, days=3):
    return World(seed=seed, days=days, cfg=load_system_config())


# ---- search_activities ----

def test_search_hit_sushi():
    r = search_activities("sushi")
    assert len(r["matches"]) >= 1
    m = r["matches"][0]
    assert m["action"] == "eat something good"
    assert "Sushi" in m["location"]
    assert m["cost"] > 0


def test_search_hit_hotpot():
    r = search_activities("hotpot")
    assert len(r["matches"]) >= 1
    assert any("Hotpot" in m["location"] for m in r["matches"])


def test_search_miss_bowling_no_category():
    r = search_activities("bowling")
    assert len(r["matches"]) == 0
    assert len(r["nearest"]) > 0
    # nearest 应包含各类目的最便宜选项
    cats = {m["category"] for m in r["nearest"]}
    assert len(cats) >= 3


def test_search_miss_bowling_with_category():
    r = search_activities("bowling", category="exercise")
    assert len(r["matches"]) == 0
    assert len(r["nearest"]) > 0
    # nearest 应全部属于 exercise 类目
    assert all(m["category"] == "exercise" for m in r["nearest"])


def test_search_category_filter():
    r = search_activities("", category="food")
    # 空 query + category 应返回该类目所有变体
    assert len(r["matches"]) > 0
    assert all(m["category"] == "food" for m in r["matches"])


def test_search_returns_categories_overview():
    r = search_activities("anything")
    assert "categories" in r
    cats = {c["category"] for c in r["categories"]}
    assert len(cats) >= 5
    for c in r["categories"]:
        assert c["count"] > 0


def test_search_money_filter():
    """money 参数应过滤掉超出预算的选项。"""
    r_all = search_activities("eat something good")
    r_poor = search_activities("eat something good", money=20)
    # 穷时匹配数应 <= 富时
    assert len(r_poor["matches"]) <= len(r_all["matches"])
    # 穷时所有匹配 cost 应 <= 20
    for m in r_poor["matches"]:
        assert m["cost"] <= 20


def test_search_word_fallback_no_false_positive():
    """'go bowling' 不应误匹配 'go for a walk'（短词过滤）。"""
    r = search_activities("go bowling")
    assert len(r["matches"]) == 0


# ---- category_fallback ----

def test_category_fallback_all_categories():
    """有变体的类目必须有 fallback；无变体的类目返回 None。"""
    cats_with_variants = {a.get("category") for a, _ in all_variants()}
    for cat in PREF_CATEGORIES:
        fb = category_fallback(cat)
        if cat in cats_with_variants:
            assert fb is not None, f"category {cat} 有变体但无 fallback"
            assert fb["cost"] >= 0
            assert fb["span"] >= 1
            assert fb["ref_vid"]
            assert "effect" in fb
        else:
            assert fb is None, f"category {cat} 无变体，fallback 应为 None"


def test_category_fallback_cost_is_median():
    """fallback cost 应接近该类目变体的中位数。"""
    import statistics
    for cat in ["food", "exercise", "rest"]:
        variants = [(a, v) for a, v in all_variants() if a.get("category") == cat]
        if not variants:
            continue
        costs = [v["cost"] for _, v in variants]
        median = statistics.median(costs)
        fb = category_fallback(cat)
        # fallback cost 应在中位数附近（允许一定偏差，因为取的是中位变体）
        assert abs(fb["cost"] - median) <= max(median * 0.5, 50)


# ---- add_event_todo with category (out-of-catalogue) ----

def test_add_event_todo_out_of_catalogue_with_category():
    w = _world()
    r = w.add_event_todo("go bowling", 0, 1, "fun", {}, category="exercise")
    assert r.ok
    e = r.payload["event"]
    assert "go bowling" in e["name"]
    assert e["cost"] > 0  # 按类目中位裁定，exercise 有付费项


def test_add_event_todo_out_of_catalogue_without_category():
    w = _world()
    r = w.add_event_todo("go bowling", 0, 1, "fun", {})
    assert not r.ok
    assert "nearest" in r.payload
    assert len(r.payload["nearest"]) > 0
    assert "error" in r.payload


def test_add_event_todo_out_of_catalogue_invalid_category():
    w = _world()
    r = w.add_event_todo("unicorn riding", 0, 1, "fun", {}, category="nonexistent")
    assert not r.ok
    assert "error" in r.payload


def test_add_event_todo_in_catalogue_still_works():
    """目录内活动不受 category 参数影响。"""
    w = _world()
    r = w.add_event_todo("go for a walk", 0, 2, "stroll", {})
    assert r.ok
    e = r.payload["event"]
    assert e["cost"] == 0


def test_add_event_todo_category_food():
    w = _world()
    r = w.add_event_todo("try a new restaurant", 0, 2, "dinner", {}, category="food")
    assert r.ok
    e = r.payload["event"]
    assert e["cost"] > 0
