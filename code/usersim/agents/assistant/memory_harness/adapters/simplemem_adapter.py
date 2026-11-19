"""SimpleMem 记忆 adapter。

simplemem（MIT）：3 阶段语义无损压缩管线。LanceDB 嵌入式 + 本地 sentence-transformers
（默认，不调 /v1/embeddings）。LLM 走 vmic 端点（base_url 可配）。

SimpleMemSystem(api_key, model, base_url) 构造。
"""

from __future__ import annotations

import logging
from typing import Any

from agents.assistant.memory_harness.base import MemoryAdapter

logger = logging.getLogger(__name__)

_VMIC_BASE_URL = "https://chatgpt-api-pre.vmic.xyz/v1"
_VMIC_MODEL = "deepseek-v4-flash-0731-auto"
_VMIC_API_KEY = "sk-xuanji-0461100504-b0JQaWFvS2VGcm9JR3V0Ug==oBPiaoKeFroIGutR"


class SimpleMemAdapter(MemoryAdapter):
    """SimpleMem 适配器。"""

    name = "simplemem"

    def __init__(self):
        self._sys = None
        self._init()

    def _init(self):
        from simplemem import SimpleMemSystem
        # 真嵌入：HF 模型已缓存（+ HF_HUB_OFFLINE=1），无需 patch
        self._sys = SimpleMemSystem(
            api_key=_VMIC_API_KEY,
            model=_VMIC_MODEL,
            base_url=_VMIC_BASE_URL,
            clear_db=True,
        )

    def add(self, user_say: str, assistant_reply: str, **ctx: Any) -> None:
        try:
            self._sys.add_dialogue("user", user_say, _now())
            self._sys.add_dialogue("assistant", assistant_reply, _now())
        except Exception as e:
            logger.warning("SimpleMem add_dialogue 失败: %s", e)

    def retrieve(self, query: str, top_k: int = 5) -> str:
        try:
            # SimpleMem 的 ask() 基于 retrieve + 生成；这里我们要原始记忆而非生成答案。
            # get_all_memories() 返回 MemoryEntry（pydantic 模型，非 dict），用属性访问。
            mems = self._sys.get_all_memories()
            if not mems:
                return ""
            # 用 query 关键词做简单过滤（SimpleMem 内部 retrieve 非公开/耦合生成），
            # 优先返回包含 query 词的记忆，不足再补全最近的。
            ql = query.lower()
            scored: list[tuple[int, str]] = []
            for m in mems:
                content = getattr(m, "lossless_restatement", None) or getattr(m, "content", None) or str(m)
                if not content:
                    continue
                # 简单关键词命中计分
                hit = sum(1 for w in ql.split() if w and w in content.lower())
                scored.append((hit, content))
            scored.sort(key=lambda x: x[0], reverse=True)
            lines = [f"- {c}" for _, c in scored[:top_k] if c]
            return "\n".join(lines)
        except Exception as e:
            logger.warning("SimpleMem retrieve 失败: %s", e)
            return ""

    def snapshot(self) -> dict:
        return {}

    def restore(self, state: dict) -> None:
        pass

    def reset(self) -> None:
        """重建 SimpleMemSystem（clear_db=True 清 LanceDB），确保全新记忆。"""
        self._sys = None
        try:
            self._init()
        except Exception as e:  # noqa: BLE001
            logger.warning("SimpleMem reset 重建失败: %s", e)


def _now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()
