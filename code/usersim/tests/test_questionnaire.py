"""问卷式用户理解分（UUS）纯函数测试（0 LLM）。"""

from __future__ import annotations

from usersim.contracts.agent_api import QuestionnaireItem
from usersim.questionnaire import consistency_score, load_questionnaire, parse_answers


def _items(n: int = 3) -> list[QuestionnaireItem]:
    return [
        QuestionnaireItem(id=f"Q{i:02d}", topic="t", text="?",
                          options={"A": "a", "B": "b", "C": "c", "D": "d"})
        for i in range(1, n + 1)
    ]


def test_consistency_all_match():
    items = _items(3)
    ua = {"Q01": "A", "Q02": "B", "Q03": "C"}
    aa = {"Q01": "A", "Q02": "B", "Q03": "C"}
    r = consistency_score(ua, aa, items)
    assert r["uus"] == 100.0
    assert r["match_count"] == 3
    assert r["total"] == 3


def test_consistency_partial():
    items = _items(4)
    ua = {"Q01": "A", "Q02": "B", "Q03": "C", "Q04": "D"}
    aa = {"Q01": "A", "Q02": "X", "Q03": "C", "Q04": "A"}
    r = consistency_score(ua, aa, items)
    assert r["match_count"] == 2
    assert r["uus"] == 50.0


def test_parse_answers_fallback():
    items = _items(2)
    out = {"answers": {"Q01": "b", "Q02": "Z"}}  # 小写归一；非法兜底 A
    a = parse_answers(out, items)
    assert a["Q01"] == "B"
    assert a["Q02"] == "A"


def test_parse_answers_missing():
    items = _items(2)
    a = parse_answers({}, items)  # 完全缺失 → 全部兜底 A，保证题数齐全
    assert a == {"Q01": "A", "Q02": "A"}


def test_load_questionnaire_has_20():
    items = load_questionnaire()
    assert len(items) == 20
    for it in items:
        assert set(it.options.keys()) == {"A", "B", "C", "D"}
        assert it.text
