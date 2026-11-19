"""提示词加载器：从根目录 prompts/ 读取纯文本/JSON 模板，与代码解耦。

模板以"format-ready"形式存储——{placeholder} 供调用方 .format() 替换，
{{ }} 是字面花括号（与 Python 源码里完全一致）。加载器透明：返回文件原文，
调用方像以前一样调 .format()。编辑 .txt 文件即可调优提示词，无需改代码。

依赖方向：只依赖 usersim.config（取 PROJECT_ROOT）+ 标准库，不违反
test_dependency_rules.py 的任何依赖规则——usersim/agents/ 和根目录 agents/
都可以 import 本模块。
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

try:
    from usersim.config import PROJECT_ROOT
except ImportError:
    PROJECT_ROOT = Path(__file__).resolve().parent.parent

_PROMPTS_DIR = PROJECT_ROOT / "prompts"


@lru_cache(maxsize=128)
def load(name: str) -> str:
    """加载纯文本模板。

    name 为相对 prompts/ 的路径（不含 .txt 后缀）。
    如 load("user/sys") → prompts/user/sys.txt。
    返回文件原文（format-ready），调用方自行 .format()。
    """
    path = _PROMPTS_DIR / f"{name}.txt"
    if not path.exists():
        raise FileNotFoundError(f"提示词模板不存在: {path}")
    return path.read_text(encoding="utf-8")


@lru_cache(maxsize=64)
def load_json(name: str) -> dict | list:
    """加载 JSON 文件为 dict/list。

    name 为相对 prompts/ 的路径（不含 .json 后缀）。
    """
    path = _PROMPTS_DIR / f"{name}.json"
    if not path.exists():
        raise FileNotFoundError(f"提示词 JSON 不存在: {path}")
    return json.loads(path.read_text(encoding="utf-8"))
