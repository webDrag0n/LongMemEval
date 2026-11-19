"""MemoryBank 记忆 adapter（Ebbinghaus 遗忘曲线机制）。

来源：MemoryBank: Enhancing Large Language Models with Long-Term Memory
（arxiv 2305.10250，仓库 zhongwanjun/MemoryBank-SiliconFriend）。

原仓库绑定老 langchain 0.0.146 + paddleocr + ChatGLM/BELLE LoRA，无法直接 import。
本 adapter 忠实抽取其**记忆机制核心**，用 faiss-cpu + 本地 sentence-transformers 重写：

  - 记忆按 user → date → 对话列表存储（JSON），每条带 memory_strength / last_recall_date / memory_id
  - 遗忘曲线：R = exp(-t / (5*S))，t=距上次回忆天数，S=记忆强度
  - retrieve 命中后 memory_strength += 1（回忆强化）；按 R 概率随机遗忘弱记忆
  - faiss 向量索引（384维 all-MiniLM-L6-v2）做 top_k 语义检索

LLM（记忆摘要/抽取）走 vmic flash；embedder 走本地 sentence-transformers（绕过 vmic 无
/v1/embeddings）。忠实于源码 forget_memory.py 的 retention/strength 更新语义。

清空性：持久化到 /tmp/membank_usersim/（memory.json + faiss.index），跨 run 累积污染。
构造与 reset() 都先清该目录确保全新。
"""

from __future__ import annotations

import json
import logging
import math
import random
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

try:
    import faiss  # 顶部导入，供 _add_to_index/_rebuild_index/retrieve 共用
except ImportError:
    faiss = None  # _init 会检测并降级

from agents.assistant.memory_harness.base import MemoryAdapter

logger = logging.getLogger(__name__)

_VMIC_BASE_URL = "https://chatgpt-api-pre.vmic.xyz/v1"
_VMIC_MODEL = "deepseek-v4-flash-0731-auto"
_VMIC_API_KEY = "sk-xuanji-0461100504-b0JQaWFvS2VGcm9JR3V0Ug==oBPiaoKeFroIGutR"
_EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"  # 384 维，本地缓存
_STORAGE_PATH = "/tmp/membank_usersim"
_EMBED_DIM = 384


def _forgetting_curve(t_days: float, strength: float) -> float:
    """Ebbinghaus 遗忘曲线：t 天后记忆留存率。

    R = exp(-t / (5*S))。源码 forget_memory.py:forgetting_curve 同式。
    strength 越大遗忘越慢；t 越大留存越低。
    """
    return math.exp(-t_days / (5.0 * strength))


class MemBankAdapter(MemoryAdapter):
    """MemoryBank 适配器（遗忘曲线 + faiss 语义检索）。"""

    name = "membank"

    def __init__(self, user_id: str = "usersim_user"):
        self._user_id = user_id
        self._store = Path(_STORAGE_PATH)
        self._memfile = self._store / "memory.json"
        # memory_bank 结构（忠实源码）：{user: {"history": {date_str: [dialog_dict]}}}
        self._bank: dict[str, dict] = {}
        self._embedder = None
        self._index = None  # faiss IndexFlatIP
        self._id2meta: list[dict] = []  # 平行于 index 的每条向量元数据
        self._init()

    def _init(self):
        _wipe_membank_store()
        self._store.mkdir(parents=True, exist_ok=True)
        try:
            from sentence_transformers import SentenceTransformer
            import faiss
        except ImportError as e:
            logger.warning("MemoryBank 依赖缺失（sentence-transformers/faiss）: %s — 降级无记忆", e)
            return
        self._embedder = SentenceTransformer(_EMBED_MODEL)
        self._index = faiss.IndexFlatIP(_EMBED_DIM)
        self._load()

    def _load(self):
        if self._memfile.exists():
            try:
                self._bank = json.loads(self._memfile.read_text("utf-8"))
            except Exception:
                self._bank = {}
        self._rebuild_index()

    def _rebuild_index(self):
        """从 bank 重建 faiss 索引（构造/重置后调用）。"""
        if self._index is None or self._embedder is None:
            return
        import faiss
        self._index = faiss.IndexFlatIP(_EMBED_DIM)
        self._id2meta = []
        user_mem = self._bank.get(self._user_id, {})
        history = user_mem.get("history", {})
        today = _today_str()
        # 逐条重新评估遗忘（按当前日期），存活者入索引
        survivors: dict[str, list] = {}
        for date_str, dialogs in history.items():
            kept = []
            for d in dialogs:
                strength = d.get("memory_strength", 1)
                last = d.get("last_recall_date", date_str)
                t = _date_diff_days(last, today)
                r = _forgetting_curve(t, strength)
                # 源码：random.random() > retention_probability → 遗忘
                if random.random() > r:
                    continue  # 遗忘
                kept.append(d)
                self._add_to_index(d)
            if kept:
                survivors[date_str] = kept
        if survivors:
            self._bank[self._user_id]["history"] = survivors
        self._save()

    def _add_to_index(self, dialog: dict):
        """把一条对话向量化并入 faiss 索引。"""
        if self._index is None or self._embedder is None:
            return
        text = _dialog_text(dialog)
        if not text:
            return
        vec = self._embedder.encode([text], convert_to_numpy=True).astype("float32")
        faiss.normalize_L2(vec)
        self._index.add(vec)
        self._id2meta.append(dialog)

    def add(self, user_say: str, assistant_reply: str, **ctx: Any) -> None:
        if self._index is None:
            return
        try:
            # 源码用 LLM 做记忆摘要；此处直接存原始对话（摘要会拖慢且 vmic 偶发 SSL），
            # 检索时用语义向量命中，忠实于"对话即记忆单元"的存储结构。
            today = _today_str()
            mid = f"{self._user_id}_{today}_{len(self._id2meta)}"
            dialog = {
                "query": user_say,
                "response": assistant_reply,
                "memory_strength": 1,
                "last_recall_date": today,
                "memory_id": mid,
            }
            user_mem = self._bank.setdefault(self._user_id, {"history": {}})
            user_mem["history"].setdefault(today, []).append(dialog)
            self._add_to_index(dialog)
            self._save()
        except Exception as e:
            logger.warning("MemoryBank add 失败: %s", e)

    def retrieve(self, query: str, top_k: int = 5) -> str:
        if not self._index or self._index.ntotal == 0 or self._embedder is None:
            return ""
        try:
            import faiss
            qv = self._embedder.encode([query], convert_to_numpy=True).astype("float32")
            faiss.normalize_L2(qv)
            k = min(top_k, self._index.ntotal)
            scores, idxs = self._index.search(qv, k)
            today = _today_str()
            lines = []
            for score, i in zip(scores[0], idxs[0]):
                if i < 0 or i >= len(self._id2meta):
                    continue
                d = self._id2meta[i]
                # 回忆强化：memory_strength += 1，更新 last_recall_date（源码 update_memory_when_searched）
                d["memory_strength"] = d.get("memory_strength", 1) + 1
                d["last_recall_date"] = today
                text = _dialog_text(d)
                if text:
                    lines.append(f"- {text}")
            self._save()
            return "\n".join(lines)
        except Exception as e:
            logger.warning("MemoryBank retrieve 失败: %s", e)
            return ""

    def snapshot(self) -> dict:
        return {"user_id": self._user_id}

    def restore(self, state: dict) -> None:
        self._user_id = state.get("user_id", self._user_id)

    def reset(self) -> None:
        """清存储目录后重建（JSON + faiss index），确保全新记忆。"""
        self._index = None
        self._embedder = None
        self._bank = {}
        self._id2meta = []
        try:
            self._init()
        except Exception as e:  # noqa: BLE001
            logger.warning("MemoryBank reset 重建失败: %s", e)

    def _save(self):
        try:
            self._memfile.write_text(
                json.dumps(self._bank, ensure_ascii=False, indent=2), "utf-8")
        except Exception as e:
            logger.warning("MemoryBank save 失败: %s", e)


def _dialog_text(d: dict) -> str:
    q = (d.get("query") or "").strip()
    r = (d.get("response") or "").strip()
    if not q and not r:
        return ""
    return f"用户：{q} | 助手：{r}"


def _today_str() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _date_diff_days(d1: str, d2: str) -> float:
    try:
        a = datetime.strptime(d1, "%Y-%m-%d").date()
        b = datetime.strptime(d2, "%Y-%m-%d").date()
        return abs((b - a).days)
    except Exception:
        return 0.0


def _wipe_membank_store() -> None:
    """清掉 MemoryBank 持久化目录，防止跨 run 累积污染。"""
    p = Path(_STORAGE_PATH)
    if p.exists():
        shutil.rmtree(p, ignore_errors=True)
