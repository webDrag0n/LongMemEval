"""模型发现：读取 config/llm.toml 的 [providers.*] 列出各 provider 的可用模型。

供"模型选择"（GET /api/models）使用：遍历 [providers.*]，把每个 provider 配置的
`model` 字段作为其可用模型（vmic 等端点不支持 /v1/models 路由，无法动态列举，
直接读配置最可靠且零网络）。api_key 为空或占位符的 provider 标 ok=False 跳过。
模块级缓存：server 启动时后台线程预热，?refresh=1 强制重读。
"""

from __future__ import annotations

import os
import threading
import tomllib
from pathlib import Path

from usersim.config import PROJECT_ROOT

_cache: dict | None = None
_cache_lock = threading.Lock()

# 占位密钥：未配置真实 key 的 provider 不值得列出
_PLACEHOLDER_PREFIX = "sk-在此填入"


def _resolve_key(provider: str, cfg: dict) -> str:
    """与 usersim.config._resolve_key 同口径：环境变量优先于文件。"""
    return os.environ.get(f"USERSIM_{provider.upper()}_API_KEY") or cfg.get("api_key", "")


def _entry(name: str, cfg: dict) -> dict:
    """读单个 provider 配置 → 可用模型条目（不抛异常，结果落 ok/error 字段）。

    直接用配置的 `model` 作为唯一可用模型——vmic 等端点不支持 /v1/models 动态列举，
    但配置里已显式写了 model 名，读它即可，零网络。
    """
    default_model = cfg.get("model")
    entry = {"ok": False, "models": [], "default_model": default_model, "error": None}
    key = _resolve_key(name, cfg)
    if not key:
        entry["error"] = "未配置 api_key"
        return entry
    if key.startswith(_PLACEHOLDER_PREFIX):
        entry["error"] = "api_key 为占位符（未填入真实密钥）"
        return entry
    if not cfg.get("base_url"):
        entry["error"] = "缺少 base_url"
        return entry
    if not default_model:
        entry["error"] = "未配置 model"
        return entry
    # 配置完整：model 即为该 provider 的可用模型
    entry["ok"] = True
    entry["models"] = [default_model]
    return entry


def discover_models(refresh: bool = False, path: Path | None = None) -> dict:
    """返回 {"providers": {name: {"ok", "models", "default_model", "error"}}}（带缓存）。

    数据源：config/llm.toml 的 [providers.*]，每个 provider 的 `model` 字段列为其可用模型。
    refresh=True 强制重读（配置文件改动后）。
    """
    global _cache
    with _cache_lock:
        if _cache is not None and not refresh:
            return _cache
        path = path or PROJECT_ROOT / "config" / "llm.toml"
        providers = tomllib.loads(path.read_text(encoding="utf-8")).get("providers", {}) \
            if path.exists() else {}
        result: dict = {"providers": {name: _entry(name, cfg) for name, cfg in providers.items()}}
        _cache = result
        return result