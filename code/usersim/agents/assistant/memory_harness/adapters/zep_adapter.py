"""Zep 记忆 adapter（需 Zep server，用 zep-cloud 1.0.9 旧版 API 适配自建 server）。

自建 Zep server 0.27（ghcr.io/getzep/zep）+ pgvector Postgres。
zep-cloud 1.0.9 的 API 与自建 0.27 server 匹配（sessions/memory 路径，非 threads）：
  - memory.add_session(session_id, user_id)：建会话
  - memory.add(session_id, messages=[Message])：加对话（Zep 异步摘要/实体提取）
  - memory.get(session_id)：取记忆上下文（含 summary + recent messages）

关键配置坑：
  - base_url 须带 /api/v1 后缀（SDK 拼 sessions/{sid}/memory 路径）
  - server config.yaml 用小写键（memory.message_window，非 PascalCase），否则 summarizer
    读到 message_window=0 报错重试
  - add() 调用 server 返回空响应致 SDK JSON 解析报错，但消息已持久化（非致命，adapter 吞掉）
  - vmic 端点无 /v1/embeddings → server config 禁用 embeddings → memory.search（向量检索）
    失效；retrieve 改用 memory.get（取 LLM 摘要 summary + recent messages，无向量检索）

LLM（摘要/实体提取）由 Zep server 内部配 vmic（gpt-4o-mini 名 + vmic endpoint）。
adapter 仅作 client。

清空性：每个 run 用独立 session_id（含 uid）；reset() 删旧 session 建新 session。
"""

from __future__ import annotations

import logging
import os
import uuid
from typing import Any

from agents.assistant.memory_harness.base import MemoryAdapter

logger = logging.getLogger(__name__)

# Zep server 地址（自建 docker；SDK 需 /api/v1 后缀）
_DEFAULT_ZEP_URL = "http://localhost:8000/api/v1"
_ZEP_API_KEY = os.environ.get("ZEP_API_KEY", "fake-local")  # 自建 server 用占位 key


class ZepAdapter(MemoryAdapter):
    """Zep 适配器（sessions 记忆，需自建 Zep server + pgvector）。"""

    name = "zep"

    def __init__(self, user_id: str = "usersim_user"):
        self._user_id = user_id
        self._client = None
        self._session_id: str | None = None
        self._init()

    def _init(self):
        base_url = os.environ.get("ZEP_SERVER_URL", _DEFAULT_ZEP_URL)
        # 健康探测：/healthz（Zep 0.27 健康端点，不依赖 SDK 响应解析）
        health_url = base_url.rsplit("/api/v1", 1)[0] + "/healthz"
        try:
            import urllib.request
            with urllib.request.urlopen(health_url, timeout=5) as r:
                if r.status != 200:
                    raise RuntimeError(f"healthz status {r.status}")
        except Exception as e:
            logger.warning("Zep server 不可达（%s）: %s — 降级无记忆", health_url, e)
            return
        try:
            from zep_cloud.client import Zep
            import zep_cloud
        except ImportError as e:
            logger.warning("zep-cloud 未安装: %s — 降级无记忆", e)
            return
        try:
            self._client = Zep(base_url=base_url, api_key=_ZEP_API_KEY)
            # 建 user（已存在则忽略）+ session。add_session 可能返回空响应致 SDK JSON err，
            # 但 session 实际已建（非致命）——用 session_id 而非返回值判断。
            self._session_id = f"usersim-{uuid.uuid4().hex[:10]}"
            try:
                self._client.user.create(user_id=self._user_id)
            except Exception:
                pass
            try:
                self._client.memory.add_session(
                    session_id=self._session_id, user_id=self._user_id)
            except Exception as e:
                # server 对 add_session 可能返回空响应致 SDK JSON 解析 err，
                # 但 session 实际已建（server 已过 healthz 检测）。记日志，继续用此 session_id。
                logger.debug("Zep add_session 响应解析（session 可能已建）: %s", e)
        except Exception as e:
            logger.warning("Zep 初始化失败（base_url=%s）: %s — 降级无记忆", base_url, e)
            self._client = None
            self._session_id = None

    def add(self, user_say: str, assistant_reply: str, **ctx: Any) -> None:
        if not self._client or not self._session_id:
            return
        try:
            import zep_cloud
            msgs = [
                zep_cloud.Message(role="user", content=user_say),
                zep_cloud.Message(role="assistant", content=assistant_reply),
            ]
            self._client.memory.add(self._session_id, messages=msgs)
        except Exception as e:
            # server 返回空响应致 SDK JSON 解析报错，但消息已持久化（非致命）
            logger.debug("Zep add 响应解析（消息已存）: %s", e)

    def retrieve(self, query: str, top_k: int = 5) -> str:
        if not self._client or not self._session_id:
            return ""
        try:
            mem = self._client.memory.get(self._session_id)
        except Exception as e:
            logger.warning("Zep memory.get 失败: %s", e)
            return ""
        if not mem:
            return ""
        parts = []
        # summary：LLM 生成的对话摘要（消息达 message_window 后触发）
        summary = getattr(mem, "summary", None)
        s_content = getattr(summary, "content", None) if summary else None
        if s_content:
            parts.append(s_content)
        # recent messages（无向量检索时回退取最近消息作上下文）
        messages = getattr(mem, "messages", []) or []
        for m in messages[-top_k:]:
            role = getattr(m, "role", "?")
            content = getattr(m, "content", "") or ""
            if content:
                parts.append(f"- [{role}] {content}")
        return "\n".join(parts) if parts else ""

    def snapshot(self) -> dict:
        return {"session_id": self._session_id, "user_id": self._user_id}

    def restore(self, state: dict) -> None:
        self._session_id = state.get("session_id", self._session_id)
        self._user_id = state.get("user_id", self._user_id)

    def reset(self) -> None:
        """删旧 session + 建新 session，确保全新记忆。"""
        if self._client and self._session_id:
            try:
                self._client.memory.delete(self._session_id)
            except Exception:
                pass
        self._session_id = None
        self._client = None
        try:
            self._init()
        except Exception as e:  # noqa: BLE001
            logger.warning("Zep reset 重建失败: %s", e)
