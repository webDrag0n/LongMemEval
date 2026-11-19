"""memU 记忆 adapter。

memu-py（Apache-2.0）：memory-as-filesystem。需 Python 3.13+ + Rust 扩展。
若 memu-py 不可用（py3.12 环境），本 adapter 降级为无记忆。

memu-cli 有原生 memu-openclaw 适配器，但本 harness 用路径 A（统一外部记忆），
故用 memu-py SDK 直接调用。若 SDK 不可装，记忆系统标记为不可用。
"""

from __future__ import annotations

import logging
from typing import Any

from agents.assistant.memory_harness.base import MemoryAdapter

logger = logging.getLogger(__name__)

_VMIC_BASE_URL = "https://chatgpt-api-pre.vmic.xyz/v1"
_VMIC_MODEL = "deepseek-v4-flash-0731-auto"
_VMIC_API_KEY = "sk-xuanji-0461100504-b0JQaWFvS2VGcm9JR3V0Ug==oBPiaoKeFroIGutR"


class MemUAdapter(MemoryAdapter):
    """memU 适配器（需 memu-py，py3.13+）。"""

    name = "memu"

    def __init__(self):
        self._svc = None
        self._user = {"user_id": "usersim_user"}
        self._init()

    def _init(self):
        try:
            from memu import MemUService
        except ImportError as e:
            logger.warning("memu-py 未安装（需 py3.13+）: %s — 降级为无记忆", e)
            return
        try:
            import asyncio
            self._svc = MemUService(llm_profiles={
                "default": {
                    "base_url": _VMIC_BASE_URL,
                    "api_key": _VMIC_API_KEY,
                    "chat_model": _VMIC_MODEL,
                    "client_backend": "sdk",
                },
            }, database_config={
                "metadata_store": {"provider": "inmemory"},
            })
            self._loop = asyncio.new_event_loop()
        except Exception as e:
            logger.warning("memU 初始化失败: %s", e)
            self._svc = None

    def add(self, user_say: str, assistant_reply: str, **ctx: Any) -> None:
        if not self._svc:
            return
        import json, tempfile, os
        conv = [{"role": "user", "content": user_say},
                {"role": "assistant", "content": assistant_reply}]
        # memu memorize 需 resource_url（文件）；写临时文件
        try:
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
                json.dump(conv, f, ensure_ascii=False)
                path = f.name
            self._loop.run_until_complete(self._svc.memorize(
                resource_url=f"file://{path}", modality="conversation", user=self._user))
            os.unlink(path)
        except Exception as e:
            logger.warning("memU memorize 失败: %s", e)

    def retrieve(self, query: str, top_k: int = 5) -> str:
        if not self._svc:
            return ""
        try:
            result = self._loop.run_until_complete(self._svc.retrieve(
                queries=[{"role": "user", "content": {"text": query}}],
                where={"user_id": self._user["user_id"]}))
            items = (result or {}).get("items", [])
            if not items:
                return ""
            lines = []
            for it in items[:top_k]:
                mem = it.get("summary") or it.get("content") or str(it)
                if mem:
                    lines.append(f"- {mem}")
            return "\n".join(lines)
        except Exception as e:
            logger.warning("memU retrieve 失败: %s", e)
            return ""

    def snapshot(self) -> dict:
        return {"user": self._user}

    def restore(self, state: dict) -> None:
        self._user = state.get("user", self._user)

    def reset(self) -> None:
        """重建 MemUService（metadata_store=inmemory 进程内），确保全新记忆。"""
        self._svc = None
        try:
            self._init()
        except Exception as e:  # noqa: BLE001
            logger.warning("memU reset 重建失败: %s", e)
