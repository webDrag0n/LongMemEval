"""MemOS 记忆 adapter。

MemoryOS（Apache-2.0）：记忆操作系统。LLM 走 vmic（api_base 可配），embedder 用
sentence_transformer 后端（绕过 vmic 无 /embeddings）。用 general_text 模式（需 Qdrant）
或 naive_text 模式（无向量库，词频匹配，搜索质量差但零外部依赖）。

为简化部署，本 adapter 默认用 naive_text 模式（无 Qdrant/Neo4j 依赖），仅 LLM 提取记忆。
若需 general_text 向量检索，需另起 Qdrant 容器。

清空性：naive_text 模式记忆纯进程内（self.memories 列表），不自动落盘；每个
usersim run 子进程构造即全新。reset() 重新 _init() 重建（清空进程内列表）+ 清 MEMOS_DIR
残留 dump 文件双保险。
"""

from __future__ import annotations

import logging
import shutil
from pathlib import Path
from typing import Any

from agents.assistant.memory_harness.base import MemoryAdapter

logger = logging.getLogger(__name__)

_VMIC_BASE_URL = "https://chatgpt-api-pre.vmic.xyz/v1"
_VMIC_MODEL = "deepseek-v4-flash-0731-auto"
_VMIC_API_KEY = "sk-xuanji-0461100504-b0JQaWFvS2VGcm9JR3V0Ug==oBPiaoKeFroIGutR"


class MemOSAdapter(MemoryAdapter):
    """MemOS 适配器（naive_text 模式，零外部依赖）。"""

    name = "memos"

    def __init__(self, user_id: str = "usersim_user"):
        self._user_id = user_id
        self._mos = None
        self._cube_id = "usersim_cube"
        self._registered_cube_id: str | None = None  # MOS 实际注册的 cube id（add/search 用）
        self._init()

    def _init(self):
        # 每次构造前清掉旧的 textual_memory 文件，确保全新记忆（实验公平性）。
        _wipe_memos_store(self._cube_id)

        from memos import MOS, GeneralMemCube, GeneralMemCubeConfig
        from memos.configs.mem_os import MOSConfig
        from memos.configs.llm import LLMConfigFactory
        from memos.configs.memory import MemoryConfigFactory
        from memos.configs.mem_reader import MemReaderConfigFactory

        llm_cfg = {
            "backend": "openai",
            "config": {
                "model_name_or_path": _VMIC_MODEL,
                "api_key": _VMIC_API_KEY,
                "api_base": _VMIC_BASE_URL,
                "remove_think_prefix": True,
            }
        }
        # 本地 sentence_transformer embedder（绕过 vmic 无 /v1/embeddings）。
        # naive_text 模式搜索用词频匹配不依赖 embedding，但 mem_reader 仍需 embedder 配置项。
        embedder_cfg = {
            "backend": "sentence_transformer",
            "config": {
                "model_name_or_path": "sentence-transformers/all-MiniLM-L6-v2",
                "embedding_dims": 384,
            },
        }
        # naive_text：无向量库、无 embedding、词频匹配搜索（零外部依赖）
        # 关键：MemoryConfigFactory/LLMConfigFactory 的 model_validator 会把 config dict
        # 转成对象；容器 Config 重新验证字段时又跑 config_class(**self.config)，对已是对象的
        # config 解包 → TypeError。用 model_construct 绕过 factory 自身 validator，让 config
        # 保持 dict，由容器字段校验触发唯一一次 dict→对象转换。共享同一实例会因 in-place 转换
        # 致第二字段校验时报错，故 act_mem/para_mem 各用独立实例。
        text_mem = MemoryConfigFactory.model_construct(
            backend="naive_text",
            config={
                "cube_id": self._cube_id,
                "memory_filename": "textual_memory.json",
                "extractor_llm": llm_cfg,
            },
        )
        cube_cfg = GeneralMemCubeConfig(
            user_id=self._user_id,
            cube_id=self._cube_id,
            text_mem=text_mem,
            act_mem=MemoryConfigFactory.model_construct(backend="uninitialized", config={}),
            para_mem=MemoryConfigFactory.model_construct(backend="uninitialized", config={}),
        )
        # mem_reader 默认 default_factory=MemReaderConfigFactory（无参），但 backend/config
        # 必填，无参必失败 → 显式提供 simple_struct 后端 + llm/embedder/chunker 子配置。
        mem_reader_cfg = MemReaderConfigFactory.model_construct(
            backend="simple_struct",
            config={
                "llm": llm_cfg,
                "embedder": embedder_cfg,
                "chunker": {
                    "backend": "sentence",
                    "config": {
                        # "character" 是 chonkie 内置 tokenizer（无需下载）；
                        # gpt2 需从 HF 下载被 vmic 自签证书阻断（HF_HUB_OFFLINE chonkie tokie 不认）。
                        "tokenizer_or_token_counter": "character",
                        "chunk_size": 512,
                        "chunk_overlap": 128,
                        "min_sentences_per_chunk": 1,
                    },
                },
            },
        )
        mos_cfg = MOSConfig(
            user_id=self._user_id,
            chat_model=LLMConfigFactory.model_construct(
                backend=llm_cfg["backend"], config=llm_cfg["config"]),
            mem_reader=mem_reader_cfg,
            enable_textual_memory=True,
            top_k=5,
        )
        cube = GeneralMemCube(cube_cfg)
        self._mos = MOS(mos_cfg)
        self._mos.register_mem_cube(cube)
        self._mos.create_user(self._user_id)
        # MOS 用 "cube_{user_id}" 作 mem_cubes 的注册键（与 cube.config.cube_id 不同），
        # add/search 的 mem_cube_id 须用注册键，否则 _validate_cube_access 报无权限。
        cubes = list(self._mos.mem_cubes.keys())
        self._registered_cube_id = cubes[0] if cubes else self._cube_id

    def add(self, user_say: str, assistant_reply: str, **ctx: Any) -> None:
        messages = [
            {"role": "user", "content": user_say},
            {"role": "assistant", "content": assistant_reply},
        ]
        try:
            self._mos.add(messages=messages, user_id=self._user_id,
                          mem_cube_id=self._registered_cube_id)
        except Exception as e:
            logger.warning("MemOS add 失败: %s", e)

    def retrieve(self, query: str, top_k: int = 5) -> str:
        try:
            results = self._mos.search(query=query, user_id=self._user_id)
            if not results:
                return ""
            # MOS search 返回 {"text_mem": [{"cube_id":..., "memories":[TextualMemoryItem]}], ...}
            items: list = []
            if isinstance(results, dict):
                for bucket in results.get("text_mem", []):
                    items.extend(bucket.get("memories", []))
            else:
                items = list(results)
            if not items:
                return ""
            lines = []
            for r in items[:top_k]:
                # TextualMemoryItem 对象取 .memory 属性；dict 取 "memory"/"content" 键
                mem = getattr(r, "memory", None) or (
                    r.get("memory") or r.get("content") if isinstance(r, dict) else str(r))
                if mem:
                    lines.append(f"- {mem}")
            return "\n".join(lines)
        except Exception as e:
            logger.warning("MemOS search 失败: %s", e)
            return ""

    def snapshot(self) -> dict:
        return {"user_id": self._user_id}

    def restore(self, state: dict) -> None:
        self._user_id = state.get("user_id", self._user_id)

    def reset(self) -> None:
        """重建 MOS 实例：清空进程内 textual 记忆 + 残留 dump 文件，确保全新。"""
        _wipe_memos_store(self._cube_id)
        self._mos = None
        try:
            self._init()
        except Exception as e:  # noqa: BLE001
            logger.warning("MemOS reset 重建失败: %s", e)


def _wipe_memos_store(cube_id: str) -> None:
    """清掉 MemOS 可能残留的 dump 目录（MEMOS_DIR/<cube_id>/）。

    naive_text 模式记忆纯进程内不自动落盘，但 MOS 显式 dump() 会写到
    MEMOS_DIR（默认 cwd()/.memos）。清掉以防跨 run 残留污染实验公平性。
    """
    base = Path(__file__).resolve().parents[3]  # 项目根
    for root in (base / ".memos", Path.home() / ".memos"):
        target = root / cube_id
        if target.is_dir():
            shutil.rmtree(target, ignore_errors=True)
        # 兜底：清散落的 textual_memory.json
        if root.is_dir():
            for f in root.glob("textual_memory.json"):
                try:
                    f.unlink()
                except OSError:
                    pass
