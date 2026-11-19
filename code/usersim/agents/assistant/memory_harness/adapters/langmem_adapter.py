"""LangMem 记忆 adapter。

langmem（MIT，LangChain 官方）：基于 langgraph BaseStore 的语义记忆 + LLM 反思抽取。
create_memory_store_manager(model, store) 返回 MemoryStoreManager：分析对话消息，
自动抽取事实/偏好/程式记忆，去重/更新/版本化存入 store；store.search(query) 做语义检索。

LLM 用 langchain_openai.ChatOpenAI 指向 vmic（flash），需注入 verify=False 的 httpx
client 绕过 vmic 自签证书（_vmic_ssl_patch.pth 只 patch openai.OpenAI，不覆盖
ChatOpenAI 自带的 httpx client）。embedder：InMemoryStore 自带语义检索（langgraph
内置 embedding，走 langchain_openai 同一 client）。

清空性：InMemoryStore 纯进程内，每个 usersim run 子进程构造即全新。reset() 重建实例。
"""

from __future__ import annotations

import logging
from typing import Any

from agents.assistant.memory_harness.base import MemoryAdapter

logger = logging.getLogger(__name__)

_VMIC_BASE_URL = "https://chatgpt-api-pre.vmic.xyz/v1"
_VMIC_MODEL = "deepseek-v4-flash-0731-auto"
_VMIC_API_KEY = "sk-xuanji-0461100504-b0JQaWFvS2VGcm9JR3V0Ug==oBPiaoKeFroIGutR"
_NAMESPACE = ("memories", "usersim_user")  # 固定 namespace（{langgraph_user_id} 占位符用固定串）


class LangMemAdapter(MemoryAdapter):
    """LangMem 适配器（MemoryStoreManager + InMemoryStore）。"""

    name = "langmem"

    def __init__(self, user_id: str = "usersim_user"):
        self._user_id = user_id
        self._ns = (_NAMESPACE[0], self._user_id)
        self._store = None
        self._mgr = None
        self._init()

    def _init(self):
        try:
            import httpx
            from langchain_openai import ChatOpenAI
            from langgraph.store.memory import InMemoryStore
            import langmem
        except ImportError as e:
            logger.warning("langmem 依赖缺失: %s — 降级无记忆", e)
            return
        # verify=False httpx client 绕过 vmic 自签证书（ChatOpenAI 不被全局 SSL patch 覆盖）
        hc = httpx.Client(verify=False, timeout=60)
        llm = ChatOpenAI(
            model=_VMIC_MODEL, api_key=_VMIC_API_KEY, base_url=_VMIC_BASE_URL,
            temperature=0.7, max_tokens=512, http_client=hc,
        )
        self._store = InMemoryStore()
        # model 必须位置传（positional-only）
        self._mgr = langmem.create_memory_store_manager(
            llm, store=self._store, query_limit=5)

    def add(self, user_say: str, assistant_reply: str, **ctx: Any) -> None:
        if not self._mgr:
            return
        messages = [
            {"role": "user", "content": user_say},
            {"role": "assistant", "content": assistant_reply},
        ]
        try:
            self._mgr.invoke(
                {"messages": messages},
                config={"configurable": {"langgraph_user_id": self._user_id}},
            )
        except Exception as e:
            logger.warning("LangMem add 失败: %s", e)

    def retrieve(self, query: str, top_k: int = 5) -> str:
        if not self._store:
            return ""
        try:
            items = list(self._store.search(self._ns, query=query, limit=top_k))
        except Exception as e:
            logger.warning("LangMem retrieve 失败: %s", e)
            return ""
        if not items:
            return ""
        lines = []
        for it in items[:top_k]:
            v = it.value if hasattr(it, "value") else it
            # langmem 存的是 {'kind':'Memory','content':{'content': '...'}}
            if isinstance(v, dict):
                c = v.get("content", v)
                if isinstance(c, dict):
                    c = c.get("content", "") or c.get("text", "") or str(c)
                text = str(c)
            else:
                text = str(v)
            if text:
                lines.append(f"- {text}")
        return "\n".join(lines)

    def snapshot(self) -> dict:
        return {"user_id": self._user_id}

    def restore(self, state: dict) -> None:
        self._user_id = state.get("user_id", self._user_id)
        self._ns = (_NAMESPACE[0], self._user_id)

    def reset(self) -> None:
        """重建 InMemoryStore + manager（进程内存储随重建清空），确保全新记忆。"""
        self._store = None
        self._mgr = None
        try:
            self._init()
        except Exception as e:  # noqa: BLE001
            logger.warning("LangMem reset 重建失败: %s", e)
