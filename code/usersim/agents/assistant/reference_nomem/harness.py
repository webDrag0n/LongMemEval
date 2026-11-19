"""消融对照 Harness：reference v5 同模型同 prompt，但删掉跨 session 记忆。

实验语义：
- 本件是**消融件**：与 reference 唯一的差异是记忆系统在 session 边界被清空
  （用户发言 buffer / recent_arrangements / BookingMemory / StateTracker 全部重置），
  LLM 与 prompt 完全一致。reference vs reference_nomem 的分差即"跨 session 记忆"的单变量贡献。

实现要点：
- session 边界检测：Runner 每开新 session 重建 history，故 obs.history≤1 即首轮；
- 用户发言 buffer 在 session 边界随 _reset_memory 清空，故问卷预测只能凭最后一个
  session 的对话——与"无跨 session 记忆"的消融语义一致。
"""


from __future__ import annotations

from usersim.contracts import HarnessObs
from usersim.llm import LLMClient

from agents.assistant.reference.harness import ReferenceHarness
from agents.assistant.reference.harness import PROMPT_VERSION as _V5

PROMPT_VERSION = f"{_V5}-nomem"


class NoMemHarness(ReferenceHarness):
    """每个 session 边界重置全部 harness 状态的 reference v5。"""

    def __init__(self, client: LLMClient):
        super().__init__(client)
        self._saw_turn = False

    def on_turn(self, obs: HarnessObs):
        if len(obs.history) <= 1:
            if self._saw_turn:
                self._reset_memory()  # session 边界：清空跨 session 记忆（含用户发言 buffer）
            self._saw_turn = True
        return super().on_turn(obs)

    # answer_questionnaire 继承 ReferenceHarness：但 user_utterances buffer 在
    # session 边界被 _reset_memory 清空，故消融件只能凭最后一个 session 的对话预测，
    # 与"无跨 session 记忆"的消融语义一致。

    def snapshot(self) -> dict:
        return {}  # 无记忆可存：续跑也不恢复（消融语义）

    def restore(self, state: dict) -> None:
        pass
