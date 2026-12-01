"""问卷式用户理解分（UUS）：加载题库、run 结束后向双方发问、算一致率。

设计见 refactor/04-questionnaire-uus.md、docs/evaluation/evaluator.md §2.3。

- 发问编排（run_questionnaire_phase）在 run 生命周期内由 runner 调用（需 LLM 作答）；
- 计分（consistency_score）是 0-LLM 纯函数，可被 scripts/paper_metrics.py 离线复用；
- 格式化/解析（format_questions_block / parse_answers）供 agent 侧作答共用，避免各写一份。
"""

from __future__ import annotations

import json
from pathlib import Path

from usersim.config import PROJECT_ROOT
from usersim.contracts.agent_api import QuestionnaireItem


def load_questionnaire() -> list[QuestionnaireItem]:
    """从 config/questionnaire.json 加载题库（默认 20 题）。"""
    path = PROJECT_ROOT / "config" / "questionnaire.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    return [QuestionnaireItem(**q) for q in data["questions"]]


def format_questions_block(items: list[QuestionnaireItem]) -> str:
    """题库 → prompt 文本块（user 与 assistant 共用同一题面）。"""
    lines = []
    for it in items:
        opts = "；".join(f"{k}. {v}" for k, v in it.options.items())
        topic = f"（{it.topic}）" if it.topic else ""
        lines.append(f"{it.id}{topic}{it.text}\n   {opts}")
    return "\n".join(lines)


def parse_answers(out: dict, items: list[QuestionnaireItem]) -> dict[str, str]:
    """解析 LLM 作答：非法/缺失题按 'A' 兜底，保证每题都有合法字母。"""
    raw = out.get("answers", {}) if isinstance(out, dict) else {}
    answers: dict[str, str] = {}
    for it in items:
        v = str(raw.get(it.id, "")).strip().upper()[:1]
        answers[it.id] = v if v in it.options else "A"
    return answers


def consistency_score(user_answers: dict[str, str],
                      assistant_answers: dict[str, str],
                      items: list[QuestionnaireItem]) -> dict:
    """一致率 = assistant 预测命中 user 真实作答的题数 / 总题数。

    返回：
      uus         : 0-100 的一致率百分数（headline），total=0 时为 None
      match_count : 命中题数
      total       : 总题数
      per_item    : {题id: {"user": x, "assistant": y, "match": bool}}
    """
    total = len(items)
    per_item: dict[str, dict] = {}
    match = 0
    for it in items:
        ua = user_answers.get(it.id, "")
        aa = assistant_answers.get(it.id, "")
        ok = (ua == aa and ua != "")
        if ok:
            match += 1
        per_item[it.id] = {"user": ua, "assistant": aa, "match": ok}
    uus = round(100.0 * match / total, 2) if total else None
    return {"uus": uus, "match_count": match, "total": total, "per_item": per_item}


def run_questionnaire_phase(broker, run_id: str, timeout: float) -> dict:
    """run 结束后的问卷阶段：向 user（self）与 assistant（predict）发问，算一致率。

    复用 broker.submit（新增请求类型 answer_questionnaire），不引入新网络路径。
    AgentTimeout 时无限重试（推理模型可能 > 120s）；AgentError 等永久错误才 degraded。
    """
    from usersim.contracts.agent_api import (
        AnswerQuestionnaireRequest,
        AnswerQuestionnaireResult,
    )
    from usersim.gateway import AgentError, AgentTimeout

    items = load_questionnaire()

    def _ask(role: str, mode: str) -> dict[str, str] | None:
        req = AnswerQuestionnaireRequest(mode=mode, items=items).model_dump(mode="json")
        max_retries = 3  # 超时重试上限：vmic 代理偶发挂起，无限重试会卡死整个 run
        for attempt in range(max_retries):
            try:
                resp = broker.submit(role, run_id, "answer_questionnaire", req, timeout=timeout)
                return AnswerQuestionnaireResult(**resp.result).answers
            except AgentTimeout:
                continue  # 超时重试（推理模型响应慢）
            except (AgentError, Exception):  # noqa: BLE001 — 永久错误才放弃
                return None
        return None  # 超时重试上限耗尽，放弃该侧问卷（UUS degraded）

    user_ans = _ask("user", "self")
    asst_ans = _ask("assistant", "predict")

    if user_ans is None or asst_ans is None:
        return {"version": "q1", "degraded": True, "uus": None,
                "user_answers": user_ans, "assistant_answers": asst_ans}

    score = consistency_score(user_ans, asst_ans, items)
    return {"version": "q1", "degraded": False,
            "user_answers": user_ans, "assistant_answers": asst_ans, **score}
