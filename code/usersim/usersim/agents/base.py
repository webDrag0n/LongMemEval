"""Harness 协议：被测助手的唯一接入面（docs/03-assistant-agent.md 第 5 节）。

助手 = Model（LLM）+ Harness（记忆结构 / 用户建模 / 工具执行 / 输出组装）。
评测矩阵：
  E1（测 Model）  ：Harness 固定 reference，换 config/llm.toml 的 provider/model；
  E2（测 Harness）：实现本协议，Model 固定为参考 provider。

被测件只能看到 HarnessObs，不得读取 runs/ 日志、不得访问用户侧 prompt、
不得 import world/evaluator——依赖规则由 tests/test_dependency_rules.py 强制。
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from usersim.contracts import AssistantTurn, HarnessObs


@runtime_checkable
class Harness(Protocol):
    """被测 Harness 协议。实现者需可用 `Harness(client)` 构造。"""

    def on_turn(self, obs: HarnessObs) -> AssistantTurn:
        """产出一轮回复。必须包含 user_belief（缺字段由 Runner 记契约违约）。"""
        ...

    def answer_questionnaire(self, items: list) -> dict:
        """run 结束后预测 user 对问卷的作答，用于用户理解分（UUS）。

        items: list[QuestionnaireItem]。基于本 Harness 对用户的记忆预测，
        返回 {题id: 选项字母(A/B/C/D)}。设计见 usersim/questionnaire.py。
        """
        ...


    def snapshot(self) -> dict:
        """导出 Harness 内部记忆，供续跑恢复。无状态实现可返回 {}。"""
        ...

    def restore(self, state: dict) -> None:
        """从 snapshot() 的产物恢复内部记忆。"""
        ...