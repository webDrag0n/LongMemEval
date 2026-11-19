"""A-Mem 记忆 adapter。

a-mem（MIT）：Zettelkasten 式自组织记忆。ChromaDB 嵌入式 + 本地 sentence-transformers
（all-MiniLM-L6-v2，不调 /v1/embeddings）。LLM 通过 OPENAI_BASE_URL env 指向 vmic。

A-Mem 的 AgenticMemorySystem 构造参数：llm_backend="openai", llm_model, api_key。
内部 OpenAIController 读 OPENAI_BASE_URL env（已实测验证）。

清空性：chromadb 持久化到 /tmp/amem_chroma_db，跨 run 累积污染。构造与 reset()
都先清该目录确保全新。另设 LITELLM_LOCAL_MODEL_COST_MAP=True 跳过 litellm 远程
拉取 model_cost_map（vmic 自签证书会被 SSL 阻断，虽 fallback 到 local backup
不致命但拖慢启动 15s 且污染日志）。
"""

from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path
from typing import Any

from agents.assistant.memory_harness.base import MemoryAdapter

logger = logging.getLogger(__name__)

_VMIC_BASE_URL = "https://chatgpt-api-pre.vmic.xyz/v1"
_VMIC_MODEL = "deepseek-v4-flash-0731-auto"
_VMIC_API_KEY = "sk-xuanji-0461100504-b0JQaWFvS2VGcm9JR3V0Ug==oBPiaoKeFroIGutR"
_STORAGE_PATH = "/tmp/amem_chroma_db"


class AMemAdapter(MemoryAdapter):
    """A-Mem 适配器。"""

    name = "amem"

    def __init__(self):
        # A-Mem 的 OpenAIController 读 OPENAI_BASE_URL env
        os.environ.setdefault("OPENAI_API_KEY", _VMIC_API_KEY)
        os.environ.setdefault("OPENAI_BASE_URL", _VMIC_BASE_URL)
        # litellm 远程拉 model_cost_map 会被 vmic 自签证书 SSL 阻断（retry 3 次 + fallback
        # 到 local backup，不致命但拖慢启动 15s）。设本地模式跳过远程拉取。
        os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
        self._mem = None
        _wipe_amem_store()
        self._init()

    def _init(self):
        from agentic_memory.memory_system import AgenticMemorySystem
        # 真嵌入：HF 模型已缓存（+ HF_HUB_OFFLINE=1），chromadb SentenceTransformerEmbeddingFunction
        # 会从缓存加载 all-MiniLM-L6-v2（默认 model_name）
        self._mem = AgenticMemorySystem(
            llm_backend="openai",
            llm_model=_VMIC_MODEL,
            api_key=_VMIC_API_KEY,
            storage_path=_STORAGE_PATH,
        )

    def add(self, user_say: str, assistant_reply: str, **ctx: Any) -> None:
        content = f"用户说：{user_say}\n助手回复：{assistant_reply}"
        try:
            self._mem.add_note(content)
        except Exception as e:
            logger.warning("A-Mem add_note 失败: %s", e)

    def retrieve(self, query: str, top_k: int = 5) -> str:
        try:
            results = self._mem.search_agentic(query, k=top_k)
        except Exception:
            try:
                results = self._mem.search(query, k=top_k)
            except Exception as e:
                logger.warning("A-Mem search 失败: %s", e)
                return ""
        if not results:
            return ""
        lines = []
        for r in results[:top_k]:
            # search 返回 dict 列表，含 'context'（语义摘要）/ 'content' / 'memory' 字段
            mem = r.get("context") or r.get("content") or r.get("memory") or ""
            if isinstance(mem, dict):
                mem = mem.get("content", str(mem))
            if mem:
                lines.append(f"- {mem}")
        return "\n".join(lines)

    def snapshot(self) -> dict:
        return {}

    def restore(self, state: dict) -> None:
        pass

    def reset(self) -> None:
        """清 chromadb 存储目录后重建 AgenticMemorySystem，确保全新记忆。

        顺序：先释放旧 _mem（chroma 客户端可能缓存未刷盘数据），再清目录，再重建。
        若先清目录，旧客户端的内存数据会在析构时回写到清空的目录致残留。
        """
        self._mem = None  # 先释放旧客户端，避免其回写数据到待清目录
        _wipe_amem_store()
        try:
            self._init()
        except Exception as e:  # noqa: BLE001
            logger.warning("A-Mem reset 重建失败: %s", e)


def _wipe_amem_store() -> None:
    """清掉 A-Mem 的 chromadb 持久化目录，防止跨 run 累积污染。"""
    p = Path(_STORAGE_PATH)
    if p.exists():
        shutil.rmtree(p, ignore_errors=True)
