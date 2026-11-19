#!/usr/bin/env python3
"""Hermes output sanitizer wrapper.

hermes (v0.9.0) 在 -Q quiet single-query 模式下，run_conversation 的流式回调仍向
stdout 打印：① `╭─ ⚕ Hermes ──╮` banner 框；② response 内容被打印两次（流式增量
+ 末尾 print(response)）。这让 usersim cli_agent 的 split_reply_json 解析失败。

本 wrapper：调用真实 hermes → 清洗 stdout → 输出干净文本。session_id 行原样保留
在 stdout（usersim profile 已配 id_stream=stdout）。

用法（profile 的 command 替代 "hermes"）：
  command = "/abs/path/hermes_wrap.py"
argv 与原 hermes 一致（透传所有参数）。
"""
from __future__ import annotations
import os
import re
import subprocess
import sys

_PROXY_VARS = {"http_proxy", "https_proxy", "all_proxy",
               "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"}

_BANNER_RE = re.compile(r"^╭[─━┄].*?[─━┄]╮\s*$", re.M)
_BANNER_BOTTOM_RE = re.compile(r"^╰[─━┄].*?[─━┄]╯\s*$", re.M)


def _clean_env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if k not in _PROXY_VARS}


def _strip_json_objects(text: str) -> str:
    """剥离文本里所有顶层 {...} JSON 对象（hermes 第一次重复的契约块残骸）。"""
    out = []
    i = 0
    n = len(text)
    while i < n:
        j = text.find("{", i)
        if j < 0:
            out.append(text[i:])
            break
        out.append(text[i:j])
        # 找匹配的 }
        depth = 0
        in_str = False
        esc = False
        k = j
        while k < n:
            ch = text[k]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        k += 1
                        break
            k += 1
        i = k
    return "".join(out)


def _dedup_reply(text: str) -> str:
    """hermes 把 response 打印两次：检测并去重。

    多策略：① 整段两半相同；② 按行前 N==后 N；③ 行级去重——若某行在文中重复出现
    且原文是"逐行打印两次"的模式，保留首次出现顺序去重。
    """
    text = text.strip()
    if not text:
        return text
    # 情况1：整段重复两半
    n = len(text)
    half = n // 2
    if n % 2 == 0 and text[:half] == text[half:]:
        return text[:half].strip()
    # 情况2：按行前 N == 后 N
    lines = text.splitlines()
    if len(lines) >= 4:
        h = len(lines) // 2
        if lines[:h] == lines[h:h * 2]:
            return "\n".join(lines[:h]).strip()
    # 情况3：行级去重——逐行重复时保留首次出现（hermes 逐行打印两次）
    # 检测：去空行后前半 == 后半
    nonempty = [ln for ln in lines if ln.strip()]
    if len(nonempty) >= 2:
        h = len(nonempty) // 2
        if h >= 1 and nonempty[:h] == nonempty[h:h * 2]:
            return "\n".join(nonempty[:h]).strip()
    return text


def _extract_last_json_obj(text: str) -> tuple[str, int] | None:
    """从文本中找最后一个平衡的顶层 JSON 对象 {...}，返回 (json_str, start_idx)。

    用大括号深度匹配（处理嵌套、字符串内的括号）。hermes 输出里契约块是
    {\"user_belief\":...,\"tool_calls\":...} 这样的对象，可能带或不带 ``` 围栏。
    """
    last = None
    i = 0
    while i < len(text):
        # 找下一个 '{'
        j = text.find("{", i)
        if j < 0:
            break
        depth = 0
        in_str = False
        esc = False
        k = j
        while k < len(text):
            ch = text[k]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        obj = text[j:k + 1]
                        # 必须含 user_belief 或 tool_calls 才算契约块
                        if '"user_belief"' in obj or '"tool_calls"' in obj:
                            last = (obj, j)
                        break
            k += 1
        i = k + 1
    return last


def _sanitize(text: str) -> str:
    """去 banner 框 + 去重复，保留最后一个 JSON 契约块 + 其前正文 + session_id。

    hermes 重复结构：response 打印两次（第一次 ```json 不闭合，第二次闭合）。
    策略：归一化换行、去 banner、提取 session_id；用大括号深度匹配找最后一个
    含 user_belief/tool_calls 的 JSON 对象作为契约块；reply = 该对象之前的文本，
    剥离所有 ``` 围栏标记后去重。
    """
    # 0. 归一化换行
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # 1. 去 banner 上下边框
    text = _BANNER_RE.sub("", text)
    text = _BANNER_BOTTOM_RE.sub("", text)

    # 2. 提取 session_id 行
    sid_line = ""
    m = re.search(r"^(session_id:\s*\S+)\s*$", text, re.M)
    if m:
        sid_line = m.group(0)
        text = text.replace(sid_line, "")

    # 3. 找最后一个契约 JSON 对象
    found = _extract_last_json_obj(text)
    if found:
        obj, start = found
        # reply = JSON 对象之前的文本，剥离 ``` 围栏标记 + 剥离任何更早的 JSON 对象
        before = text[:start]
        before = re.sub(r"```(?:json)?", "", before)
        # 剥离 before 里更早出现的 {...} JSON 对象（第一次重复的契约块）
        before = _strip_json_objects(before)
        reply_text = _dedup_reply(before)
        block_text = "```json\n" + obj + "\n```"
        out = reply_text + "\n\n" + block_text
    else:
        out = _dedup_reply(text.strip())

    out = out.rstrip()
    if sid_line:
        out += "\n\n" + sid_line
    return out + "\n"


def main() -> int:
    args = sys.argv[1:]
    env = _clean_env()
    try:
        proc = subprocess.run(
            ["hermes", *args], capture_output=True, text=True,
            timeout=115, env=env,
        )
    except FileNotFoundError:
        print("hermes_wrap: 'hermes' not found in PATH", file=sys.stderr)
        return 127
    except subprocess.TimeoutExpired:
        print("hermes_wrap: hermes timed out", file=sys.stderr)
        return 124

    sys.stderr.write(proc.stderr or "")
    sys.stdout.write(_sanitize(proc.stdout or ""))
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
