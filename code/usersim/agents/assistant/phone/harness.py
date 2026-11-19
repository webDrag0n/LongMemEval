"""PhoneHarness：把手机端 Agent（BlueClaw）包装成标准 Harness 被测对象。

与 openclaw（type=cli 整机接入）对称——本实现是 type=package 路径下的
"手机端整机接入"：底层复用 usersim.phone_bench.adapter.BlueClawAdapter，
经 ADB 端口转发 + BlueClaw /api/chat 接入真实手机端 agent。

关键点：
- 无法把 SKILL.md 预装进手机端 agent，因此**每一轮**发给手机端的消息头都
  内联注入 skills/usersim-assistant/SKILL.md 原文（由 adapter._build_prompt 完成）。
- 实现 Harness 协议（on_turn / persona_belief / snapshot / restore），
  因此可像 reference / reference_nomem 一样经 --harness phone 走标准评测方案。
- 首次 on_turn 前惰性建立连接（ensure_connected）。
"""

from __future__ import annotations

import logging

from usersim.contracts import AssistantTurn, HarnessObs
from usersim.phone_bench.adapter import BlueClawAdapter


logger = logging.getLogger(__name__)


class PhoneHarness:
    """手机端 Agent 标准 Harness 包装。

    构造参数从 profile spec 的 [phone] 段读取（host / port / timeout / skip_adb）；
    profile 由 create() 传入。
    """

    def __init__(self, client=None, *, host: str = "localhost", port: int = 18080,
                 timeout: float = 30.0, skip_adb: bool = False):
        self.client = client
        self._adapter = BlueClawAdapter(
            host=host, port=port, timeout=timeout, skip_adb=skip_adb)
        self._connected = False

    # ------------------------------------------------------------------
    # Harness 协议
    # ------------------------------------------------------------------

    def on_turn(self, obs: HarnessObs) -> AssistantTurn:
        self._ensure_connected()
        return self._adapter.on_turn(obs)

    def answer_questionnaire(self, items) -> dict:
        return self._adapter.answer_questionnaire(items)


    def snapshot(self) -> dict:
        return self._adapter.snapshot()

    def restore(self, state: dict) -> None:
        self._adapter.restore(state)

    # ------------------------------------------------------------------
    # 连接管理
    # ------------------------------------------------------------------

    def _ensure_connected(self) -> None:
        if self._connected:
            return
        if not self._adapter.ensure_connected():
            raise RuntimeError(
                "手机端 Agent（BlueClaw）连接失败：请确认 ADB 设备已连接、"
                "BlueClaw WebServer 已启动（或用 skip_adb=false 自动拉起）。")
        self._connected = True
        logger.info("PhoneHarness 已连接手机端 Agent")