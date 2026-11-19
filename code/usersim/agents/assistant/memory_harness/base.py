"""可插拔记忆层抽象接口。

每个记忆系统实现一个 MemoryAdapter，统一接口供 MemoryHarness 调用：
- add(user_say, assistant_reply): 写入一轮对话
- retrieve(query, top_k): 检索相关记忆，返回拼入 prompt 的上下文文本
- snapshot()/restore(): 经 agent_state 存档续跑

LLM 端点统一走 usersim 的 LLMClient（已配 vmic endpoint）；
嵌入统一用本地 sentence-transformers（绕过 vmic 端点无 /v1/embeddings 的限制）。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class MemoryAdapter(ABC):
    """记忆系统适配器抽象基类。"""

    name: str = "base"

    @abstractmethod
    def add(self, user_say: str, assistant_reply: str, **ctx: Any) -> None:
        """写入一轮对话到记忆系统。ctx 可含 day/slot/session_id 等元数据。"""
        ...

    @abstractmethod
    def retrieve(self, query: str, top_k: int = 5) -> str:
        """检索相关记忆，返回拼入 prompt 的上下文文本（无记忆时返回空串）。"""
        ...

    @abstractmethod
    def snapshot(self) -> dict:
        """导出内部状态供续跑。"""
        ...

    @abstractmethod
    def restore(self, state: dict) -> None:
        """从 snapshot() 产物恢复。"""
        ...

    def reset(self) -> None:
        """清空记忆系统存储，确保下一个实验 run 从全新状态开始。

        实验公平性要求：每个 usersim run 开始时记忆必须为空，跨 run 零累积污染。
        各 adapter 在 __init__ 构造时即清一次（构造即全新），reset() 作为显式重置
        入口（编排层可在 run 前调用，或 harness 在 session 边界调用）。

        默认空实现；有持久化存储的 adapter（mem0/amem/simplemem/memos/graphiti）须覆写
        为"清存储目录 + 重建实例"。纯进程内 adapter（memu naive 模式）可不覆写
        （每进程构造即全新）。
        """
        return
