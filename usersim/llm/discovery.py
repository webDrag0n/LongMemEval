"""模型发现：并发探测 config/llm.toml 各 provider 的可用模型列表。

供"模型选择"（GET /api/models）使用：
- 遍历 [providers.*]；api_key 为空或以 "sk-在此填入" 开头的占位 provider 直接跳过
  （标记 ok=False，不打网络）；"not-needed"（本地 provider）探测时直接用作 key；
- ThreadPoolExecutor 并发调 OpenAI 兼容的 models.list()（单 provider timeout=8s），
  单个失败不影响其他（error 字段记录原因）；
- 模块级缓存：server 启动时后台线程预热，?refresh=1 强制重探。
"""

from __future__ import annotations

import os
import threading
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from usersim.config import PROJECT_ROOT

_cache: dict | None = None
_cache_lock = threading.Lock()

# 占位密钥：未配置真实 key 的 provider 不值得探测
_PLACEHOLDER_PREFIX = "sk-在此填入"


def _resolve_key(provider: str, cfg: dict) -> str:
    """与 usersim.config._resolve_key 同口径：环境变量优先于文件。"""
    return os.environ.get(f"USERSIM_{provider.upper()}_API_KEY") or cfg.get("api_key", "")


def _probe(name: str, cfg: dict) -> dict:
    """探测单个 provider 的模型列表（不抛异常，结果落 ok/error 字段）。"""
    entry = {"ok": False, "models": [], "default_model": cfg.get("model"), "error": None}
    key = _resolve_key(name, cfg)
    if not key:
        entry["error"] = "未配置 api_key"
        return entry
    if key.startswith(_PLACEHOLDER_PREFIX):
        entry["error"] = "api_key 为占位符（未填入真实密钥）"
        return entry
    base_url = cfg.get("base_url")
    if not base_url:
        entry["error"] = "缺少 base_url"
        return entry
    try:
        from openai import OpenAI

        client = OpenAI(base_url=base_url, api_key=key, timeout=8)
        entry["models"] = sorted(m.id for m in client.models.list())
        entry["ok"] = True
    except Exception as e:  # noqa: BLE001 — 单 provider 探测失败不拖垮整体
        entry["error"] = f"{type(e).__name__}: {e}"
    return entry


def discover_models(refresh: bool = False, path: Path | None = None) -> dict:
    """返回 {"providers": {name: {"ok", "models", "default_model", "error"}}}（带缓存）。"""
    global _cache
    with _cache_lock:
        if _cache is not None and not refresh:
            return _cache
        path = path or PROJECT_ROOT / "config" / "llm.toml"
        providers = tomllib.loads(path.read_text(encoding="utf-8")).get("providers", {}) \
            if path.exists() else {}
        result: dict = {"providers": {}}
        with ThreadPoolExecutor(max_workers=max(1, len(providers))) as pool:
            for name, entry in zip(providers, pool.map(_probe, providers.keys(), providers.values())):
                result["providers"][name] = entry
        _cache = result
        return result
