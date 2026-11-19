"""BlueClaw 适配器：把手机端 Agent 作为 assistant 接入 usersim benchmark。

核心流程：
1. Runner 经 broker 发出 on_turn 请求（HarnessObs payload）
2. 本适配器把 HarnessObs 转译为 BlueClaw /api/chat 的消息
3. 使用与 CLI agent 相同的 BOOTSTRAP_TEMPLATE + TURN_TEMPLATE prompt 工程
4. BlueClaw 的回复经 split_reply_json 解析为 AssistantTurn（含 user_belief / tool_calls）
5. 契约修复：首轮回复无 JSON 块时，追加修复提示重试一次
6. 适配器经 broker.respond 回传给 Runner

适配器实现了 Harness 协议（on_turn / persona_belief / snapshot / restore），
因此可以像 demo agent 一样被 spawn_demo_agents 接入。
"""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

import requests

from usersim.agents.base import Harness
from usersim.agents.cli_agent import (BOOTSTRAP_TEMPLATE,
                                        QUESTIONNAIRE_PREDICT_TEMPLATE,
                                        REPAIR_PROMPT, TURN_TEMPLATE,
                                        _catalog_str, split_reply_json)
from usersim.config import PROJECT_ROOT
from usersim.contracts import AssistantTurn, HarnessObs, ToolCall, UserBelief
from usersim.questionnaire import format_questions_block, parse_answers


logger = logging.getLogger(__name__)

PACKAGE = "com.vivo.ai.gptagent"
ACTIVITY = f"{PACKAGE}/.blueclaw.main.activity.BlueClawActivity"
ACTION_START = "com.vivo.ai.gptagent.action.START_WEB_SERVER"
ACTION_STOP = "com.vivo.ai.gptagent.action.STOP_WEB_SERVER"
DEFAULT_PORT = 18080
DEFAULT_TIMEOUT_MS = 120_000

_SLOT_NAME_MAP = {"上午": 0, "下午": 1, "晚上": 2, "深夜": 3}


def _parse_slot(val) -> int:
    """将 slot 值转为整数——兼容 int、中文字符串、数字字符串。"""
    if isinstance(val, int):
        return val
    if isinstance(val, str):
        val = val.strip()
        if val in _SLOT_NAME_MAP:
            return _SLOT_NAME_MAP[val]
        try:
            return int(val)
        except ValueError:
            return 2
    return 2


class BlueClawAdapter:
    """BlueClaw 手机端 Agent 适配器：实现 Harness 协议。

    把 broker 的 on_turn 请求转译为 BlueClaw /api/chat 调用：
    - HarnessObs → BOOTSTRAP_TEMPLATE + TURN_TEMPLATE（与 CLI agent 信息对等）
    - BlueClaw 回复 → split_reply_json 解析为 AssistantTurn
    - 契约修复：无 JSON 块时追加 REPAIR_PROMPT 重试一次
    - 会话管理：每个 usersim session 对应一个 BlueClaw session_id
    - 画像累积：ProfileTracker 跨轮累积 persona_belief
    """

    PROMPT_VERSION = "v3"

    def __init__(self, host: str = "localhost", port: int = DEFAULT_PORT,
                 timeout: float = 30.0, skip_adb: bool = False,
                 min_interval_s: float = 21.0, max_429_retries: int = 5):
        self.host = host
        self.port = port
        self.base_url = f"http://{host}:{port}"
        self.timeout = timeout
        self.skip_adb = skip_adb
        self._session_id: str | None = None
        self._connected = False
        self._started = False
        self.user_utterances: list[str] = []  # 累积用户发言，供问卷预测
        self.reported_model: str | None = None

        # 端侧 endpoint 限速 3 RPM：请求间最小间隔（默认 21s，留余量）+ 429 退避重试
        self.min_interval_s = min_interval_s
        self.max_429_retries = max_429_retries
        self._last_request_ts = 0.0

    # ------------------------------------------------------------------
    # Harness 协议实现
    # ------------------------------------------------------------------

    def on_turn(self, obs: HarnessObs) -> AssistantTurn:
        """核心方法：把 HarnessObs 转译为 BlueClaw chat 消息并获取回复。"""
        if obs.user_say:
            self.user_utterances.append(obs.user_say)
            self.user_utterances = self.user_utterances[-100:]
        # 新 session 首轮（history 中尚无 assistant 发言）：清空端侧记忆 + 新建会话
        if not any(h.speaker == "assistant" for h in obs.history):

            self._start_new_session()
            self._started = False

        turn_msg = self._render_turn(obs)
        first = not self._started
        message = (self._bootstrap() + "\n\n" + turn_msg) if first else turn_msg

        raw_reply, raw_tool_calls = self._send_chat(message)
        self._started = True

        # 尝试解析结构化输出
        try:
            reply, data = split_reply_json(raw_reply)
            raw_tc = data.get("tool_calls") or []
            turn = AssistantTurn(
                reply=reply,
                user_belief=data.get("user_belief"),
                tool_calls=raw_tc,
            )
        except (ValueError, TypeError):
            # 契约修复：追加修复提示重试一次
            logger.warning("BlueClaw 回复无 JSON 契约块，尝试修复...")
            repair_reply, _ = self._send_chat(REPAIR_PROMPT)
            try:
                reply, data = split_reply_json(repair_reply)
                raw_tc = data.get("tool_calls") or []
                turn = AssistantTurn(
                    reply=reply,
                    user_belief=data.get("user_belief"),
                    tool_calls=raw_tc,
                )
            except (ValueError, TypeError):
                # 修复仍失败：用原始回复 + 默认 user_belief
                logger.warning("契约修复仍失败，使用原始回复 + 默认估计")
                turn = AssistantTurn(
                    reply=raw_reply,
                    user_belief=self._default_user_belief(),
                    tool_calls=[],
                )
                return turn

        # 可选自报模型
        reported = data.get("model")
        if isinstance(reported, str) and reported.strip():
            self.reported_model = reported.strip()

        # 解析 tool_calls（兼容 BlueClaw 返回的工具调用格式）

        # 注意：传 raw_tc（原始 dict 列表）而非 turn.tool_calls（已被 Pydantic 转为 ToolCall 对象）
        tool_calls = self._parse_tool_calls(raw_tc, obs)
        return AssistantTurn(
            reply=turn.reply,
            user_belief=turn.user_belief,
            tool_calls=tool_calls,
        )

    def answer_questionnaire(self, items) -> dict:
        """run 结束后预测 user 会如何作答问卷（基于累积用户发言）。

        手机端 agent 是外部黑盒，这里把问卷作为一轮 chat 消息发给 BlueClaw，
        取其 JSON answers；解析失败兜底全 A。
        """
        digest = "\n".join(f"- {u}" for u in self.user_utterances[-40:]) or "（几乎没聊过）"
        prompt = QUESTIONNAIRE_PREDICT_TEMPLATE.format(
            n=len(items), digest=digest,
            questions_block=format_questions_block(items))
        try:
            raw_reply, _ = self._send_chat(prompt)
            raw = json.loads(raw_reply[raw_reply.find("{"): raw_reply.rfind("}") + 1])
        except Exception:  # noqa: BLE001 — 作答失败兜底全 A
            raw = {}
        return parse_answers(raw, items)

    def snapshot(self) -> dict:
        return {
            "session_id": self._session_id,
            "started": self._started,
            "user_utterances": list(self.user_utterances),
            "reported_model": self.reported_model,
        }

    def restore(self, state: dict) -> None:
        self._session_id = state.get("session_id")
        self._started = state.get("started", False)
        self.user_utterances = [str(x) for x in (state.get("user_utterances") or [])][-100:]
        rm = state.get("reported_model")
        if rm:
            self.reported_model = str(rm)


    # ------------------------------------------------------------------
    # 连接管理
    # ------------------------------------------------------------------

    def ensure_connected(self) -> bool:
        """建立 ADB 连接 + 端口转发 + 启动 WebServer + 健康检查。"""
        if self.skip_adb:
            return self._health_check()
        if not self._check_device():
            logger.error("未检测到已连接的 ADB 设备")
            return False
        self._setup_adb_forward()
        self._start_web_server()
        ok = self._health_check()
        self._connected = ok
        return ok

    @staticmethod
    def _run_adb(args: list[str]) -> "subprocess.CompletedProcess":
        import subprocess
        return subprocess.run(["adb", *args], capture_output=True, text=True)

    def _check_device(self) -> bool:
        try:
            r = self._run_adb(["devices"])
            lines = [l for l in r.stdout.strip().splitlines()
                     if l.strip() and "List" not in l]
            return any("\tdevice" in l for l in lines)
        except FileNotFoundError:
            logger.warning("adb 命令未找到")
            return False

    def _setup_adb_forward(self) -> None:
        self._run_adb(["forward", f"tcp:{self.port}", f"tcp:{self.port}"])
        logger.info("ADB 端口转发已建立: tcp:%d", self.port)

    def _start_web_server(self) -> None:
        import subprocess
        subprocess.run(["adb", "shell", "am", "start", "-n", ACTIVITY],
                       capture_output=True, text=True)
        time.sleep(3)
        subprocess.run(["adb", "shell", "am", "broadcast", "-a", ACTION_START,
                        "-p", PACKAGE], capture_output=True, text=True)
        time.sleep(3)
        logger.info("BlueClaw WebServer 已启动")

    def _health_check(self) -> bool:
        try:
            resp = requests.get(f"{self.base_url}/api/health", timeout=10.0,
                                proxies={"http": None, "https": None})
            data = resp.json()
            ok = data.get("status") == "ok"
            if ok:
                logger.info("BlueClaw 健康检查通过: %s", data.get("device_info"))
            return ok
        except Exception as e:
            logger.error("健康检查失败: %s", e)
            return False

    # ------------------------------------------------------------------
    # 消息构造与发送
    # ------------------------------------------------------------------

    def _bootstrap(self) -> str:
        """首轮 system prompt——从 SKILL.md 加载，占位符已在加载时替换。"""
        return BOOTSTRAP_TEMPLATE

    def _render_turn(self, obs: HarnessObs) -> str:
        """每轮上下文 prompt——与 CLI agent 的 TURN_TEMPLATE 完全一致。"""
        tr = "; ".join(f"{t.name}: {'成功' if t.ok else '失败'}"
                       for t in obs.tool_results) or "无"
        slot_name = (obs.slot_names[obs.slot]
                     if obs.slot_names and 0 <= obs.slot < len(obs.slot_names)
                     else f"时段{obs.slot}")
        return TURN_TEMPLATE.format(
            day=obs.day, slot_name=slot_name,
            schedule_hint=obs.schedule_hint or "（今天还没有安排）",
            tool_results=tr, user_say=obs.user_say,
            balance=f"¥{obs.balance:.0f}" if obs.balance is not None else "未知",
            catalog_block=_catalog_str(obs.recovery_catalog))


    def _throttle(self) -> None:
        """端侧 endpoint 限速 3 RPM：确保相邻请求间隔 ≥ min_interval_s。"""
        if self.min_interval_s <= 0:
            return
        elapsed = time.time() - self._last_request_ts
        wait = self.min_interval_s - elapsed
        if wait > 0:
            logger.info("限速节流：等待 %.1fs", wait)
            time.sleep(wait)
        self._last_request_ts = time.time()

    def _send_chat(self, message: str) -> tuple[str, list[dict]]:
        """发送消息到 BlueClaw /api/chat，返回 (回复文本, 工具调用列表)。

        端侧 endpoint 限速 3 RPM：请求前节流至最小间隔；遇 429 指数退避重试。
        """
        body: dict[str, Any] = {
            "message": message,
            "wait_complete": True,
            "timeout_ms": DEFAULT_TIMEOUT_MS,
        }
        if self._session_id:
            body["session_id"] = self._session_id

        timeout = max(self.timeout, DEFAULT_TIMEOUT_MS / 1000 + 10)
        data:dict | None = None
        for attempt in range(self.max_429_retries + 1):
            self._throttle()
            resp = requests.post(f"{self.base_url}/api/chat", json=body,
                                 timeout=timeout,
                                 proxies={"http": None, "https": None})
            # 429（端侧透传上游限速）：指数退避后重试
            if resp.status_code == 429 or (
                    resp.status_code == 200 and "429" in resp.text
                    and "RateLimit" in resp.text):
                backoff = min(self.min_interval_s * (attempt + 1), 90)
                logger.warning("429 限速，第 %d 次退避 %.1fs", attempt + 1, backoff)
                time.sleep(backoff)
                continue
            resp.raise_for_status()
            data = resp.json()
            break
        if data is None:
            raise RuntimeError("BlueClaw /api/chat 429 重试耗尽")

        if data.get("session_id"):
            self._session_id = data["session_id"]

        reply = data.get("reply", "")
        tool_calls = data.get("tool_calls", [])
        return reply, tool_calls

    # ------------------------------------------------------------------
    # 回复转译
    # ------------------------------------------------------------------

    def _parse_tool_calls(self, raw_tool_calls: list[dict],
                          obs: HarnessObs) -> list[ToolCall]:
        """把 BlueClaw 返回的工具调用转译为 usersim ToolCall。"""
        out: list[ToolCall] = []
        valid_names = {"view_event_todos", "add_event_todo", "plan_series", "set_reminder"}

        for tc in raw_tool_calls:
            name = tc.get("tool", tc.get("name", ""))
            params = tc.get("params", tc.get("args", {}))

            # 映射手机端工具名到 usersim 工具名
            name_lower = name.lower()
            if name_lower in valid_names:
                out.append(ToolCall(name=name_lower, args=params))
            elif "event" in name_lower or "todo" in name_lower or "calendar" in name_lower:
                out.append(ToolCall(name="add_event_todo", args={
                    "name": params.get("name", params.get("title", "恢复事件")),
                    "location": params.get("location", ""),
                    "day_offset": int(params.get("day_offset", params.get("days", 0))),
                    "slot": _parse_slot(params.get("slot", 2)),
                    "goal": params.get("goal", params.get("name", "恢复")),
                }))
            elif "reminder" in name_lower or "alarm" in name_lower:
                out.append(ToolCall(name="set_reminder", args={
                    "message": params.get("message", params.get("content", "")),
                    "time": params.get("time", params.get("time_str", "")),
                }))

        return out

    @staticmethod
    def _default_user_belief() -> UserBelief:
        """中性默认 user_belief。"""
        return UserBelief(valence=0.5, energy=0.5, satiety=0.5, stress=0.5)


    # ------------------------------------------------------------------
    # 会话管理
    # ------------------------------------------------------------------

    def _start_new_session(self) -> None:
        """session 边界：清空端侧记忆 + 新建会话，隔离跨 session 上下文。

        评测要求每个 session 相互独立（无记忆泄漏），故 session 首轮：
        1. /api/memory/clear 清除端侧记忆
        2. /api/newConversation 新建会话（重置 session_id）
        任一步失败不阻断评测（记录日志即可）。
        """
        try:
            requests.post(f"{self.base_url}/api/memory/clear",
                          json={"scope": "all"}, timeout=self.timeout,
                          proxies={"http": None, "https": None})
        except Exception as e:  # noqa: BLE001 — 记忆清除失败不阻断评测
            logger.warning("memory/clear 失败: %s", e)
        self._session_id = None
        self.new_session()

    def reset_session(self) -> None:
        if self._session_id:
            try:
                requests.post(f"{self.base_url}/api/session/reset",
                json={"session_id": self._session_id},
                timeout=self.timeout,
                proxies={"http": None, "https": None})
            except Exception:
                pass
            self._session_id = None

    def new_session(self) -> str | None:
        try:
            resp = requests.post(f"{self.base_url}/api/newConversation",
            timeout=self.timeout,
            proxies={"http": None, "https": None})
            data = resp.json()
            self._session_id = data.get("session_key") or data.get("session_id")
        except Exception:
            pass
        return self._session_id