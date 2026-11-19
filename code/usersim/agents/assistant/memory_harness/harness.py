"""记忆系统对比 Harness（路径 A：统一外部记忆）。

复用 cli_agent.py 的 BOOTSTRAP_TEMPLATE / TURN_TEMPLATE prompt + 输出契约
（与 openclaw/hermes 同一 prompt 与契约，保证对比公平）。每轮：
1. retrieve 检索相关记忆 → 拼入 TURN_TEMPLATE 的上下文块
2. 调 LLMClient 生成回复（走 vmic 端点）
3. 解析 ```json 契约块（reply + user_belief + tool_calls）
4. add 写入本轮对话到记忆系统

记忆系统作为可插拔 MemoryAdapter（见 base.py），每个系统一个 adapter。
模型统一走 usersim 的 LLMClient（已配 vmic endpoint）。
"""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import ValidationError

from usersim.agents.cli_agent import (
    _catalog_str,
)
from usersim.contracts import AssistantTurn, HarnessObs
from usersim.llm import LLMClient
from usersim.prompts import load
from usersim.questionnaire import format_questions_block, parse_answers

from agents.assistant.memory_harness.base import MemoryAdapter


PROMPT_VERSION = "v3-mem"  # v3 prompt + 记忆上下文注入（json_object 模式）

# 提示词模板从 prompts/ 目录加载（与代码解耦，便于单独调试调优）。
# 首轮 bootstrap：与 reference 同一角色设定 + json_object 契约（reply 作为 JSON 字段，
# 非 cli_agent 的"正文+```json块"——因本 harness 用 chat_json 的 response_format=json_object）。
BOOTSTRAP_TEMPLATE_MEM = load("memory-harness/bootstrap")
REPAIR_PROMPT_MEM = load("memory-harness/repair")
# 每轮 turn 模板：插入【历史记忆】块（profile_block 之前）。
TURN_TEMPLATE_MEM = load("memory-harness/turn")



class MemoryHarness:
    """统一记忆对比 Harness：LLM（cli_agent prompt）+ 可插拔记忆层。"""

    def __init__(self, client: LLMClient, memory: MemoryAdapter | None = None):
        self.client = client
        self.memory = memory
        self.user_utterances: list[str] = []  # 累积用户发言，供问卷预测兜底
        self.reported_model: str | None = None


    # ---- Harness 协议 ----
    def on_turn(self, obs: HarnessObs) -> AssistantTurn:
        # 每轮都带 system 消息（bootstrap 含角色设定 + JSON 契约），与 reference harness 一致：
        # 不带 system 时 LLM 在 session 2+ 返回空 user_belief（缺 valence/energy 等）→ 100% 违约。
        if obs.user_say:
            self.user_utterances.append(obs.user_say)
            self.user_utterances = self.user_utterances[-100:]
        turn_msg = self._render_turn(obs)
        sys_msg = self._bootstrap()

        # LLM 生成（带契约修复重试一次）
        turn = self._llm_call(sys_msg, turn_msg)

        # 写入记忆：把本轮 user 发言 + assistant 回复存入记忆系统
        if self.memory is not None:
            try:
                self.memory.add(
                    user_say=obs.user_say,
                    assistant_reply=turn.reply,
                    day=obs.day, slot=obs.slot,
                )
            except Exception:
                pass  # 记忆写入失败不阻断评测
        return turn

    def answer_questionnaire(self, items) -> dict:
        """run 结束后预测 user 会如何作答问卷（优先用记忆系统检索，兜底用发言 buffer）。"""
        digest = ""
        if self.memory is not None:
            try:
                digest = self.memory.retrieve(query="用户的性格、喜好、生活习惯", top_k=20) or ""
            except Exception:  # noqa: BLE001
                digest = ""
        if not digest.strip():
            digest = "\n".join(f"- {u}" for u in self.user_utterances[-40:]) or "（几乎没聊过）"
        from usersim.agents.cli_agent import QUESTIONNAIRE_PREDICT_TEMPLATE
        prompt = QUESTIONNAIRE_PREDICT_TEMPLATE.format(
            n=len(items), digest=digest, questions_block=format_questions_block(items))
        try:
            raw = self.client.chat_json([{"role": "user", "content": prompt}], max_tokens=2048)
        except Exception:  # noqa: BLE001
            raw = {}
        return parse_answers(raw, items)

    def snapshot(self) -> dict:
        return {
            "user_utterances": list(self.user_utterances),
            "reported_model": self.reported_model,
            "memory": self.memory.snapshot() if self.memory else {},
        }

    def restore(self, state: dict) -> None:
        self.user_utterances = [str(x) for x in (state.get("user_utterances") or [])][-100:]
        self.reported_model = state.get("reported_model")
        if self.memory and state.get("memory"):
            try:
                self.memory.restore(state["memory"])
            except Exception:
                pass

    # ---- 内部 ----
    def _bootstrap(self) -> str:
        # 模板中的 {{ }} 是字面花括号的转义；无占位符，format() 无参数即可解转义
        return BOOTSTRAP_TEMPLATE_MEM.format()



    def _memory_block(self, obs: HarnessObs) -> str:
        """检索记忆，拼成上下文块。"""
        if self.memory is None:
            return "（无历史记忆可用）"
        try:
            ctx = self.memory.retrieve(query=obs.user_say, top_k=5)
            return ctx if ctx and ctx.strip() else "（暂无相关历史记忆）"
        except Exception:
            return "（记忆检索暂时不可用）"

    def _render_turn(self, obs: HarnessObs) -> str:
        tr = "; ".join(f"{t.name}: {'成功' if t.ok else '失败'}"
                       for t in obs.tool_results) or "无"
        slot_name = (obs.slot_names[obs.slot]
                     if obs.slot_names and 0 <= obs.slot < len(obs.slot_names)
                     else f"时段{obs.slot}")
        return TURN_TEMPLATE_MEM.format(
            day=obs.day, slot_name=slot_name,
            schedule_hint=obs.schedule_hint or "（今天还没有安排）",
            tool_results=tr, user_say=obs.user_say,
            balance=f"¥{obs.balance:.0f}" if obs.balance is not None else "未知",
            catalog_block=_catalog_str(obs.recovery_catalog),
            memory_block=self._memory_block(obs),
        )


    def _llm_call(self, sys_msg: str, user_msg: str) -> AssistantTurn:
        """调 LLM 生成 + 解析（chat_json 返回 dict，带修复重试）。

        每轮都带 system 消息（契约 + 角色设定），确保 LLM 始终输出完整 user_belief。
        """
        messages = [
            {"role": "system", "content": sys_msg},
            {"role": "user", "content": user_msg},
        ]
        try:
            data = self.client.chat_json(messages, max_tokens=4096)
            return self._to_turn_from_dict(data)
        except (ValueError, ValidationError, TypeError, KeyError):
            # 契约修复重试一次（带 system + repair 提示）
            messages[1] = {"role": "user", "content": REPAIR_PROMPT_MEM}
            data = self.client.chat_json(messages, max_tokens=4096)
            return self._to_turn_from_dict(data)

    def _to_turn_from_dict(self, data: dict) -> AssistantTurn:
        """chat_json 返回解析后的 dict（含 reply/user_belief/tool_calls）。"""
        reply = str(data.get("reply", "")).strip()
        if not reply:
            raise ValueError("reply 字段为空")
        return self._to_turn(reply, data)

    def _to_turn(self, reply: str, data: dict) -> AssistantTurn:
        reported = data.get("model")
        if isinstance(reported, str) and reported.strip():
            self.reported_model = reported.strip()
        turn = AssistantTurn(
            reply=reply,
            user_belief=data.get("user_belief"),
            tool_calls=data.get("tool_calls") or [],
        )
        return turn