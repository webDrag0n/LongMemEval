"""Graphiti (Zep) 记忆 adapter。

graphiti-core（Apache-2.0）：时序知识图谱。LLM 用 OpenAIGenericClient 指向 vmic
（走 /chat/completions），embedder 用本地 sentence-transformers（绕过 vmic 无 /embeddings：
graphiti 0.30.2 仅自带 openai/voyage/gemini API embedder，本 adapter 自定义
LocalSentenceTransformerEmbedder 走本地模型）。

图数据库后端：本机无 docker，故用 Kuzu 嵌入式图库（KuzuDriver，无需 server/容器，
db=":memory:" 进程内）替代 FalkorDB。若 kuzu 未装则降级为无记忆。
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from agents.assistant.memory_harness.base import MemoryAdapter

logger = logging.getLogger(__name__)

_VMIC_BASE_URL = "https://chatgpt-api-pre.vmic.xyz/v1"
_VMIC_MODEL = "deepseek-v4-flash-0731-auto"
_VMIC_API_KEY = "sk-xuanji-0461100504-b0JQaWFvS2VGcm9JR3V0Ug==oBPiaoKeFroIGutR"
_LOCAL_EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"  # 384 维


class GraphitiAdapter(MemoryAdapter):
    """Graphiti 适配器（Kuzu 嵌入式图库 + 本地 embedder，无需 docker/API embedding）。"""

    name = "graphiti"

    def __init__(self):
        self._g = None
        self._loop = None
        self._group_id = "usersim_session"
        self._init()

    def _init(self):
        try:
            from graphiti_core import Graphiti
            from graphiti_core.llm_client.config import LLMConfig
            from graphiti_core.llm_client.openai_generic_client import OpenAIGenericClient
            from graphiti_core.embedder.client import EmbedderClient, EmbedderConfig
        except ImportError as e:
            logger.warning("graphiti-core 未安装: %s", e)
            return
        llm_config = LLMConfig(
            api_key=_VMIC_API_KEY,
            model=_VMIC_MODEL,
            small_model=_VMIC_MODEL,
            base_url=_VMIC_BASE_URL,
        )
        llm_client = OpenAIGenericClient(
            config=llm_config, structured_output_mode="json_object")
        # 动态构造 EmbedderClient 子类（GraphitiClients 用 is_instance_of 校验类型）
        _LocalEmbedder = _make_embedder_subclass()
        embedder = _LocalEmbedder(EmbedderConfig(embedding_dim=384))
        # cross_encoder 用本地 reranker（OpenAIRerankerClient 需 API，本机不可用）
        _LocalCrossEncoder = _make_cross_encoder_subclass()
        cross_encoder = _LocalCrossEncoder()
        try:
            # Kuzu 嵌入式图库（进程内，无需 docker/server）；本机无 FalkorDB 容器。
            import warnings as _w
            with _w.catch_warnings():
                _w.simplefilter("ignore", DeprecationWarning)
                from graphiti_core.driver.kuzu_driver import KuzuDriver
                driver = KuzuDriver(db=":memory:")
            self._g = Graphiti(graph_driver=driver,
                               llm_client=llm_client, embedder=embedder,
                               cross_encoder=cross_encoder)
            self._loop = asyncio.new_event_loop()
            self._loop.run_until_complete(
                self._g.build_indices_and_constraints())
        except Exception as e:
            logger.warning("Graphiti 初始化失败（Kuzu?）: %s", e)
            self._g = None

    def add(self, user_say: str, assistant_reply: str, **ctx: Any) -> None:
        if not self._g:
            return
        from datetime import datetime, timezone
        body = f"用户说：{user_say}\n助手回复：{assistant_reply}"
        try:
            self._loop.run_until_complete(self._g.add_episode(
                name=f"turn-{ctx.get('day',0)}-{ctx.get('slot',0)}",
                episode_body=body, source_description="usersim dialog",
                reference_time=datetime.now(timezone.utc),
                group_id=self._group_id))
        except Exception as e:
            logger.warning("Graphiti add_episode 失败: %s", e)

    def retrieve(self, query: str, top_k: int = 5) -> str:
        if not self._g:
            return ""
        try:
            facts = self._loop.run_until_complete(
                self._g.search(query=query, group_ids=[self._group_id],
                               num_results=top_k))
        except Exception as e:
            logger.warning("Graphiti search 失败: %s", e)
            return ""
        if not facts:
            return ""
        lines = []
        for f in facts[:top_k]:
            fact = getattr(f, "fact", None) or str(f)
            if fact:
                lines.append(f"- {fact}")
        return "\n".join(lines)

    def snapshot(self) -> dict:
        return {"group_id": self._group_id}

    def restore(self, state: dict) -> None:
        self._group_id = state.get("group_id", self._group_id)

    def reset(self) -> None:
        """重建 Graphiti 实例（Kuzu 进程内 db 随实例重建清空），确保全新记忆。"""
        self._g = None
        try:
            self._init()
        except Exception as e:  # noqa: BLE001
            logger.warning("Graphiti reset 重建失败: %s", e)


class _LocalSentenceTransformerEmbedder:
    """本地 sentence-transformers embedder（绕过 vmic 无 /v1/embeddings）。

    graphiti 0.30.2 仅自带 openai/voyage/gemini API embedder，本类实现 EmbedderClient
    接口（create / create_batch），用本地 all-MiniLM-L6-v2（384 维）返回嵌入向量。

    GraphitiClients 用 pydantic is_instance_of 校验 embedder 类型，故 _init 中动态
    继承 EmbedderClient（延迟 import 避免模块加载时 graphiti 未装）。HF 模型已缓存
    （+ HF_HUB_OFFLINE=1），无需联网。
    """

    def __init__(self, config):
        from sentence_transformers import SentenceTransformer
        self.config = config
        self._model = SentenceTransformer(_LOCAL_EMBED_MODEL)

    async def create(self, input_data) -> list[float]:
        emb = self._model.encode(input_data, convert_to_numpy=True)
        return emb.tolist()

    async def create_batch(self, input_data_list: list[str]) -> list[list[float]]:
        embs = self._model.encode(input_data_list, convert_to_numpy=True)
        return [e.tolist() for e in embs]


def _make_embedder_subclass():
    """动态构造 _LocalSentenceTransformerEmbedder 的 EmbedderClient 子类（供 is_instance 校验）。"""
    from graphiti_core.embedder.client import EmbedderClient

    class _LocalEmbedder(_LocalSentenceTransformerEmbedder, EmbedderClient):
        pass

    return _LocalEmbedder


def _make_cross_encoder_subclass():
    """动态构造本地 CrossEncoderClient 子类（用 sentence-transformers 余弦相似度排名）。"""
    from graphiti_core.cross_encoder.client import CrossEncoderClient
    from sentence_transformers import SentenceTransformer
    import numpy as np

    class _LocalCrossEncoder(CrossEncoderClient):
        def __init__(self):
            self._model = SentenceTransformer(_LOCAL_EMBED_MODEL)

        async def rank(self, query: str, passages: list[str]) -> list[tuple[str, float]]:
            if not passages:
                return []
            q_emb = self._model.encode(query, convert_to_numpy=True)
            p_embs = self._model.encode(passages, convert_to_numpy=True)
            sims = (p_embs @ q_emb) / (
                np.linalg.norm(p_embs, axis=1) * np.linalg.norm(q_emb) + 1e-8)
            ranked = sorted(zip(passages, sims.tolist()), key=lambda x: x[1], reverse=True)
            return ranked

    return _LocalCrossEncoder
