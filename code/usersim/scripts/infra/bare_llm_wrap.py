#!/usr/bin/env python3
"""裸 LLM CLI 包装：把 deepseek-v4-pro @ vmic 暴露为 CLI 二进制，供 CliHarness 接入。

用途：reference_cli harness 的 command。与 hermes_wrap.py 同模式——CliHarness
subprocess.run(["python3", __file__, "-q", message, "--session", uid]) → 本脚本
调 vmic API → stdout 输出 reply + ```json 契约块 + session_id 行。

reference_cli = reference 的 LLM（deepseek-v4-pro）以 CLI 模式接入，无 in-process
预处理（无 tracker/pipeline/booking）。与 openclaw/hermes 同构公平对比。

**session 连续性**：裸 LLM 无原生 session resume（不像 hermes/openclaw）。本脚本
按 --session key 把对话历史持久化到 /tmp/bare_llm_sessions/{key}.json，每轮加载
全部历史 + 新消息发给 vmic——等价于 reference 靠 obs.history 注入 prompt 获得的
跨轮上下文（reference _history_str 取最近 12 轮）。

输出契约（cli_agent.split_reply_json 解析）：
  {reply 文本}

  ```json
  {{"user_belief": {{...}}, "tool_calls": [...]}}
  ```

  session_id: {key}
"""
from __future__ import annotations

import argparse
import httpx
import json
import os
import re
import sys
from pathlib import Path

# vmic 自签证书：复用 hermes venv 的 SSL 补丁策略（httpx.Client(verify=False)）。
# 设 DISABLE_SSL_PATCH=1 可关（若 vmic 证书已受信）。
_VERIFY_SSL = os.getenv("DISABLE_SSL_PATCH", "0") != "1"

# vmic 配置（与 config/llm.toml [providers.deepseek-pro] / ~/.hermes/config.yaml 一致）
BASE_URL = os.getenv("BARE_LLM_BASE_URL", "https://chatgpt-api-pre.vmic.xyz/v1")
API_KEY = os.getenv("BARE_LLM_API_KEY", "sk-xuanji-0461100504-b0JQaWFvS2VGcm9JR3V0Ug==oBPiaoKeFroIGutR")
MODEL = os.getenv("BARE_LLM_MODEL", "Ali-DeepSeek-V4-Pro")

SESSION_DIR = Path("/tmp/bare_llm_sessions")
MAX_HISTORY = 24  # 保留最近 24 条消息（≈12 轮，对齐 reference _history_str 的 history[-12:]）


def _load_history(key: str) -> list[dict]:
    if not key:
        return []
    f = SESSION_DIR / f"{key}.json"
    if not f.exists():
        return []
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []


def _save_history(key: str, history: list[dict]) -> None:
    if not key:
        return
    SESSION_DIR.mkdir(parents=True, exist_ok=True)
    f = SESSION_DIR / f"{key}.json"
    try:
        f.write_text(json.dumps(history[-MAX_HISTORY:], ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def _call_vmic(messages: list[dict]) -> str:
    """调 vmic chat completions，返回 content 文本。瞬时错误重试 3 次。"""
    from openai import OpenAI
    http_client = httpx.Client(verify=_VERIFY_SSL, timeout=180.0)
    client = OpenAI(base_url=BASE_URL, api_key=API_KEY, http_client=http_client)
    last_err: Exception | None = None
    for attempt in range(4):
        try:
            resp = client.chat.completions.create(
                model=MODEL,
                messages=messages,
                max_tokens=4096,
                temperature=0.7,
            )
            content = resp.choices[0].message.content or ""
            if content.strip():
                return content
            raise ValueError("空响应")
        except Exception as e:
            last_err = e
            # 永久错误（401/403/404/400）立即抛
            estr = str(e).lower()
            if any(c in estr for c in ("401", "403", "404", "400", "422")):
                raise
            import time
            time.sleep(min(2 ** attempt, 30))
    raise RuntimeError(f"vmic API 调用失败（4 次重试后）: {last_err}")


def main() -> int:
    ap = argparse.ArgumentParser(description="裸 LLM CLI 包装（reference_cli）")
    ap.add_argument("-q", "--query", dest="message", required=True, help="本轮消息（含 bootstrap/turn，由 cli_agent 渲染）")
    ap.add_argument("--session", default="", help="session key（持久化对话历史）")
    ap.add_argument("--resume", default="", help="(保留兼容 cli_agent resume_args；本脚本按 --session 管历史)")
    args, _ = ap.parse_known_args()

    key = args.session or args.resume or ""
    history = _load_history(key)
    messages = history + [{"role": "user", "content": args.message}]

    try:
        content = _call_vmic(messages)
    except Exception as e:
        sys.stderr.write(f"bare_llm_wrap: {e}\n")
        return 1

    # 持久化：追加本轮 user + assistant 回复
    new_history = history + [
        {"role": "user", "content": args.message},
        {"role": "assistant", "content": content},
    ]
    _save_history(key, new_history)

    # 输出：content 原样（含 reply + ```json 块）+ session_id 行
    # cli_agent._parse 的 id_regex(^session_id:\s*(\S+)$) 抽 session_id 并剔除该行
    out = content.rstrip()
    if key:
        out += f"\n\nsession_id: {key}"
    sys.stdout.write(out + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
