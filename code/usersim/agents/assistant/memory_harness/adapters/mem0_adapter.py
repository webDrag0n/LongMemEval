"""mem0 记忆 adapter。

mem0ai（Apache-2.0）：向量记忆 + LLM 事实抽取。
配置：LLM 走 vmic 端点（OpenAI 兼容），embedder 用本地 huggingface（绕过 vmic 无 /embeddings）。
vector_store 用 Qdrant 嵌入式（本地文件，无 server）。

关键：embedding_model_dims 必须与嵌入模型维度一致（multi-qa-MiniLM-L6-cos-v1 = 384 维）。

清空性：Qdrant 持久化到 /tmp/mem0_usersim_qdrant，跨 run 累积污染（同 user_id=usersim_user）。
构造与 reset() 都先清该目录确保全新。
"""

from __future__ import annotations

import logging
import shutil
from pathlib import Path
from typing import Any

from agents.assistant.memory_harness.base import MemoryAdapter

logger = logging.getLogger(__name__)

# vmic 端点配置（与 config/llm.toml ds-v4-flash provider 一致）
_VMIC_BASE_URL = "https://chatgpt-api-pre.vmic.xyz/v1"
_VMIC_MODEL = "deepseek-v4-flash-0731-auto"
_VMIC_API_KEY = "sk-xuanji-0461100504-b0JQaWFvS2VGcm9JR3V0Ug==oBPiaoKeFroIGutR"
_EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"  # 真嵌入（384维，本地缓存 + HF_HUB_OFFLINE=1）
_QDRANT_PATH = "/tmp/mem0_usersim_qdrant"


class MemoryAdapter0(MemoryAdapter):
    """mem0 适配器。"""

    name = "mem0"

    def __init__(self, user_id: str = "usersim_user"):
        self._user_id = user_id
        self._m = None
        _wipe_mem0_store()
        self._init()

    def _init(self):
        from mem0 import Memory
        # 真嵌入：HF 模型已缓存到 ~/.cache/huggingface（+ HF_HUB_OFFLINE=1）
        config = {
            "llm": {
                "provider": "openai",
                "config": {
                    "model": _VMIC_MODEL,
                    "api_key": _VMIC_API_KEY,
                    "openai_base_url": _VMIC_BASE_URL,
                },
            },
            "embedder": {
                "provider": "huggingface",
                "config": {"model": _EMBED_MODEL},
            },
            "vector_store": {
                "provider": "qdrant",
                "config": {
                    "path": _QDRANT_PATH,
                    "embedding_model_dims": 384,
                },
            },
        }
        self._m = Memory.from_config(config)

    def add(self, user_say: str, assistant_reply: str, **ctx: Any) -> None:
        messages = [
            {"role": "user", "content": user_say},
            {"role": "assistant", "content": assistant_reply},
        ]
        self._m.add(messages, user_id=self._user_id)

    def retrieve(self, query: str, top_k: int = 5) -> str:
        results = self._m.search(query=query, filters={"user_id": self._user_id},
                                top_k=top_k)
        items = (results or {}).get("results", [])
        if not items:
            return ""
        lines = []
        for it in items[:top_k]:
            mem = it.get("memory", "")
            if mem:
                lines.append(f"- {mem}")
        return "\n".join(lines)

    def snapshot(self) -> dict:
        return {"user_id": self._user_id}

    def restore(self, state: dict) -> None:
        self._user_id = state.get("user_id", self._user_id)

    def reset(self) -> None:
        """清 Qdrant 存储目录后重建 Memory 实例，确保全新记忆。

        顺序：先释放旧 _m（Qdrant 客户端可能缓存未刷盘数据），再清目录，再重建。
        若先清目录，旧客户端的内存数据会在析构时回写到清空的目录致残留。
        """
        self._m = None  # 先释放旧客户端，避免其回写数据到待清目录
        _wipe_mem0_store()
        try:
            self._init()
        except Exception as e:  # noqa: BLE001
            logger.warning("mem0 reset 重建失败: %s", e)


def _wipe_mem0_store() -> None:
    """清掉 mem0 的 Qdrant 持久化目录，防止跨 run 累积污染。"""
    p = Path(_QDRANT_PATH)
    if p.exists():
        shutil.rmtree(p, ignore_errors=True)
