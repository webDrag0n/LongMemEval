"""demo 助手 Agent：把 registry 里的 Harness（reference / reference_nomem）经统一 agent 接口接入。

它是"被测助手如何接入 benchmark"的第一方参考实现：
- on_turn：输入 `HarnessObs`，输出 `AssistantTurn`（四维状态估计 + 工具调用）；
- answer_questionnaire：run 结束后预测 user 对问卷的作答（用户理解分 UUS）；
- harness 的 snapshot()/restore() 经 agent_state 对接 run 存档与续跑。

人格/喜好估计链路已移除（见 refactor/02）；用户理解改由 run 后问卷一致率衡量。
"""


from __future__ import annotations

from usersim.agents.base import Harness
from usersim.contracts import HarnessObs
from usersim.contracts.agent_api import (
  AgentRequest,
  AgentResponse,
  AnswerQuestionnaireRequest,
  AnswerQuestionnaireResult,
)



class DemoAssistantAgent:
    """demo 助手 Agent（包装一个 Harness 协议实现）。"""

    def __init__(self, harness: Harness):
        self.harness = harness
        self._loaded_run: str | None = None

    def _maybe_restore(self, req: AgentRequest) -> None:
        """新 run / 进程重启后的首个请求：从 agent_state 恢复 harness 记忆。"""
        if self._loaded_run == req.run_id:
            return
        self._loaded_run = req.run_id
        if req.agent_state:
            self.harness.restore(req.agent_state)

    def handle(self, req: AgentRequest) -> AgentResponse:
        self._maybe_restore(req)
        if req.type == "on_turn":
            obs = HarnessObs(**req.payload)
            turn = self.harness.on_turn(obs)  # 抛错由 client 包装为 error 响应，runner 记违约
            return AgentResponse(
                request_id=req.request_id,
                result=turn.model_dump(),
                agent_state=self.harness.snapshot(),
            )
        if req.type == "answer_questionnaire":
            p = AnswerQuestionnaireRequest(**req.payload)
            answers = self.harness.answer_questionnaire(p.items)
            return AgentResponse(
                request_id=req.request_id,
                result=AnswerQuestionnaireResult(answers=answers).model_dump(),
                agent_state=self.harness.snapshot(),
            )
        raise ValueError(f"demo assistant 未知请求类型 {req.type!r}")
