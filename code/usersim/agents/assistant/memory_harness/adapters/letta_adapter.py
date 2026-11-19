"""Letta (MemGPT) 记忆 adapter（需 Letta server）。

letta-client 1.12.1：通过 Letta(base_url) 连 Letta server。
MemGPT 记忆模型：agent 自带 core memory（human/persona blocks，LLM 可读写）+ archival
memory（向量化长期记忆，自动从对话抽取归档）。
  - agents.create(...)：创建 agent（配 LLM + memory blocks）
  - agents.messages.create(agent_id, messages)：发消息（agent 自动更新 core memory + 归档）
  - agents.retrieve(...) 或 agents.blocks / agents.passages：检索记忆

Letta server 需 docker 起容器（letta/letta）。adapter 构造时连不上 server 降级 nomem。

LLM/embedding 由 Letta server 内部配置（server 侧配 vmic + embedder）。

清空性：每个 run 用独立 agent_id（含 uid）；reset() 删旧 agent 建新 agent。
"""

from __future__ import annotations

import logging
import os
import uuid
from typing import Any

from agents.assistant.memory_harness.base import MemoryAdapter

logger = logging.getLogger(__name__)

_DEFAULT_LETTA_URL = "http://localhost:8283"
# server 侧 LLM 配置名（Letta server 启动时配的 vmic 端点 model）；adapter 仅传模型名
_LETTA_LLM_MODEL = os.environ.get("LETTA_LLM_MODEL", "deepseek-v4-flash-0731-auto")
_LETTA_EMBED_MODEL = os.environ.get("LETTA_EMBED_MODEL", "all-MiniLM-L6-v2")


class LettaAdapter(MemoryAdapter):
    """Letta (MemGPT) 适配器（agent 内置记忆，需 Letta server）。"""

    name = "letta"

    def __init__(self, user_id: str = "usersim_user"):
        self._user_id = user_id
        self._client = None
        self._agent_id: str | None = None
        self._init()

    def _init(self):
        base_url = os.environ.get("LETTA_SERVER_URL", _DEFAULT_LETTA_URL)
        try:
            from letta_client import Letta
        except ImportError as e:
            logger.warning("letta-client 未安装: %s — 降级无记忆", e)
            return
        try:
            self._client = Letta(base_url=base_url)
            self._client.health()  # 健康探测（连不上抛异常）
            self._agent_id = self._create_agent()
        except Exception as e:
            logger.warning("Letta 初始化失败（server 未起? base_url=%s）: %s — 降级无记忆", base_url, e)
            self._client = None
            self._agent_id = None

    def _create_agent(self) -> str | None:
        """在 Letta server 上创建一个新 agent（配 vmic LLM + 记忆 blocks）。"""
        if not self._client:
            return None
        try:
            # Letta agent 创建：配 LLM config + 默认 persona/human blocks
            agent = self._client.agents.create(
                name=f"usersim-{uuid.uuid4().hex[:8]}",
                llm_config={
                    "model": _LETTA_LLM_MODEL,
                    "model_endpoint_type": "openai",
                    "model_endpoint": "https://chatgpt-api-pre.vmic.xyz/v1",
                    "context_window": 8192,
                },
                embedding_config={
                    "model": _LETTA_EMBED_MODEL,
                    "embedding_endpoint_type": "huggingface",
                },
                memory_blocks=[
                    {"label": "human", "value": f"用户：{self._user_id}"},
                    {"label": "persona", "value": "你是用户的长期记忆助手，忠实记录并回忆对话内容。"},
                ],
            )
            return getattr(agent, "id", None) or str(agent)
        except Exception as e:
            logger.warning("Letta agent 创建失败: %s", e)
            return None

    def add(self, user_say: str, assistant_reply: str, **ctx: Any) -> None:
        if not self._client or not self._agent_id:
            return
        try:
            # MemGPT：把本轮对话作为 user 消息送入 agent；agent 自动更新 core/archival memory。
            # assistant 回复也作为 system 上下文注入（让 agent 知道它之前说了什么）。
            self._client.agents.messages.create(
                agent_id=self._agent_id,
                messages=[
                    {"role": "user", "content": f"用户说：{user_say}\n你回复：{assistant_reply}\n（请更新你的记忆）"},
                ],
            )
        except Exception as e:
            logger.warning("Letta messages 失败: %s", e)

    def retrieve(self, query: str, top_k: int = 5) -> str:
        if not self._client or not self._agent_id:
            return ""
        try:
            # 优先：core memory blocks（human block 记用户事实）
            blocks = self._client.agents.blocks.list(agent_id=self._agent_id)
        except Exception:
            blocks = []
        parts = []
        for b in (blocks or [])[:top_k]:
            val = getattr(b, "value", None) or (b.get("value") if isinstance(b, dict) else str(b))
            if val and val.strip():
                parts.append(f"- [{getattr(b, 'label', '?')}] {val}")
        # archival 记忆检索（向量化长期记忆）：letta 1.x 用 agents.passages.search
        try:
            res = self._client.agents.passages.search(
                agent_id=self._agent_id, query=query, top_k=top_k)
            # PassageSearchResponse：含 passages 列表（或直接是列表）
            passages = (getattr(res, "passages", None) or
                        getattr(res, "results", None) or
                        (res if isinstance(res, list) else []))
            for p in (passages or [])[:top_k]:
                txt = getattr(p, "text", None) or (p.get("text") if isinstance(p, dict) else str(p))
                if txt:
                    parts.append(f"- {txt}")
        except Exception as e:
            logger.warning("Letta passages.search 失败: %s", e)
        return "\n".join(parts) if parts else ""

    def snapshot(self) -> dict:
        return {"agent_id": self._agent_id, "user_id": self._user_id}

    def restore(self, state: dict) -> None:
        self._agent_id = state.get("agent_id", self._agent_id)
        self._user_id = state.get("user_id", self._user_id)

    def reset(self) -> None:
        """删旧 agent + 建新 agent，确保全新记忆。"""
        if self._client and self._agent_id:
            try:
                self._client.agents.delete(self._agent_id)
            except Exception:
                pass
        self._agent_id = None
        self._client = None
        try:
            self._init()
        except Exception as e:  # noqa: BLE001
            logger.warning("Letta reset 重建失败: %s", e)
