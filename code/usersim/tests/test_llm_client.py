"""LLMClient.chat_json 重试行为回归测试（0 token）。

覆盖三类失败：
- 空响应（推理预算耗尽）→ 预算翻倍重试到成功；
- 瞬时错误（429 限流）→ 无限重试到成功；
- 永久错误（401 鉴权失败）→ 立即抛 LLMError、不重试、不退避。
"""

from __future__ import annotations

import httpx
import openai
import pytest
from types import SimpleNamespace

from usersim.config import LLMRole, Namespace
from usersim.llm.client import LLMClient, LLMError


class _StubCompletions:
    """第一次返回空 content（模拟推理模型耗尽预算），第二次返回合法 JSON。"""

    def __init__(self) -> None:
        self.budgets: list[int] = []

    def create(self, model, messages, temperature, max_tokens, response_format):
        self.budgets.append(max_tokens)
        content = "" if len(self.budgets) == 1 else '{"say": "好"}'
        msg = SimpleNamespace(content=content)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg, finish_reason="stop")],
                               model=model, system_fingerprint=None)


def _client(stub: _StubCompletions) -> LLMClient:
    role = LLMRole({"provider": "stub", "base_url": "http://127.0.0.1:9", "api_key": "k",
                    "model": "stub-model", "temperature": 0.5, "max_tokens": 4096})
    c = LLMClient(role, Namespace({"timeout_s": 1, "max_retries": 3, "log_prompts": False}))
    c.client = SimpleNamespace(chat=SimpleNamespace(completions=stub))
    return c


def test_empty_content_retries_with_doubled_budget(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)  # 退避不等
    stub = _StubCompletions()
    out = _client(stub).chat_json([{"role": "user", "content": "hi"}])
    assert out == {"say": "好"}
    assert stub.budgets == [4096, 8192], "空响应应触发预算翻倍重试"


class _RateLimitThenOK:
    """前 N 次抛 RateLimitError（429 限流），之后返回合法 JSON。"""

    def __init__(self, fail_times: int) -> None:
        self.fail_times = fail_times
        self.calls = 0

    def create(self, model, messages, temperature, max_tokens, response_format):
        self.calls += 1
        if self.calls <= self.fail_times:
            # 构造带 status_code=429 的限流错误（瞬时，应被无限重试）
            req = httpx.Request("POST", "http://127.0.0.1/v1/chat/completions")
            resp = httpx.Response(status_code=429, request=req)
            raise openai.RateLimitError("rate limited", response=resp, body=None)
        msg = SimpleNamespace(content='{"say": "好"}')
        return SimpleNamespace(choices=[SimpleNamespace(message=msg, finish_reason="stop")],
                               model=model, system_fingerprint=None)


def test_transient_error_retries_until_success(monkeypatch):
    """429 限流属瞬时错误，应无限重试直到成功（不落到降级路径）。"""
    sleeps: list[float] = []
    monkeypatch.setattr("time.sleep", lambda s: sleeps.append(s))  # 记录退避而非真睡
    stub = _RateLimitThenOK(fail_times=3)
    out = _client(stub).chat_json([{"role": "user", "content": "hi"}])
    assert out == {"say": "好"}
    assert stub.calls == 4, "3 次 429 + 1 次成功 = 4 次调用"
    assert len(sleeps) == 3, "每次瞬时失败应退避一次"


class _PermanentError:
    """恒抛 AuthenticationError（401，永久错误）。"""

    def __init__(self) -> None:
        self.calls = 0

    def create(self, model, messages, temperature, max_tokens, response_format):
        self.calls += 1
        req = httpx.Request("POST", "http://127.0.0.1/v1/chat/completions")
        resp = httpx.Response(status_code=401, request=req)
        raise openai.AuthenticationError("bad key", response=resp, body=None)


def test_permanent_error_raises_immediately(monkeypatch):
    """401 鉴权失败属永久错误，应立即抛 LLMError、不重试、不退避。"""
    sleeps: list[float] = []
    monkeypatch.setattr("time.sleep", lambda s: sleeps.append(s))
    stub = _PermanentError()
    with pytest.raises(LLMError, match="永久错误"):
        _client(stub).chat_json([{"role": "user", "content": "hi"}])
    assert stub.calls == 1, "永久错误不应重试"
    assert sleeps == [], "永久错误不应退避"
