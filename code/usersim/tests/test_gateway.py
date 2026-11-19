"""AgentBroker 测试（HTTP 接入端点已随 server 下线，只测进程内直连语义）。"""

from __future__ import annotations

import threading

import pytest

from usersim.contracts.agent_api import AgentRequest, AgentResponse
from usersim.gateway import AgentBroker, AgentError, AgentTimeout


def _submit_async(broker: AgentBroker, out: dict, **kw) -> threading.Thread:
    def _go() -> None:
        try:
            out["resp"] = broker.submit(**kw)
        except Exception as e:  # noqa: BLE001
            out["err"] = e

    t = threading.Thread(target=_go, daemon=True)
    t.start()
    return t


def test_submit_poll_respond_roundtrip() -> None:
    broker = AgentBroker()
    out: dict = {}
    t = _submit_async(broker, out, role="user", run_id="r1", rtype="speak",
                      payload={"a": 1}, timeout=5)
    req = broker.poll("user", timeout=2)
    assert req is not None
    assert req.type == "speak" and req.payload == {"a": 1} and req.run_id == "r1"
    assert broker.respond(AgentResponse(request_id=req.request_id, result={"say": "hi"}))
    t.join(5)
    assert out["resp"].result == {"say": "hi"}
    # 已交付的 request_id 不能重复响应
    assert not broker.respond(AgentResponse(request_id=req.request_id, result={}))


def test_submit_timeout_and_zombie_cleanup() -> None:
    broker = AgentBroker()
    with pytest.raises(AgentTimeout):
        broker.submit("user", "r1", "speak", {}, timeout=0.2)
    # 超时时未被取走的请求已作废，后续 poll 拿不到僵尸请求
    assert broker.poll("user", timeout=0.1) is None


def test_poll_run_id_filter() -> None:
    broker = AgentBroker()
    out: dict = {}
    t = _submit_async(broker, out, role="user", run_id="runA", rtype="speak",
                      payload={}, timeout=5)
    # 过滤到其他 run_id 时拿不到
    assert broker.poll("user", timeout=0.2, run_id="runB") is None
    req = broker.poll("user", timeout=2, run_id="runA")
    assert req is not None and req.run_id == "runA"
    broker.respond(AgentResponse(request_id=req.request_id, result={}))
    t.join(5)


def test_local_responder_and_agent_state() -> None:
    broker = AgentBroker()

    def echo(req: AgentRequest) -> AgentResponse:
        n = req.agent_state.get("n", 0) + 1
        return AgentResponse(request_id=req.request_id, result={"n": n},
                             agent_state={"n": n})

    broker.register_local("assistant", echo)
    r1 = broker.submit("assistant", "r1", "on_turn", {}, timeout=1)
    assert r1.result == {"n": 1}
    assert broker.get_state("r1", "assistant") == {"n": 1}
    # 下一次请求自动携带最新 agent_state
    r2 = broker.submit("assistant", "r1", "on_turn", {}, timeout=1)
    assert r2.result == {"n": 2}


def test_local_responder_exception_becomes_agent_error() -> None:
    broker = AgentBroker()

    def boom(req: AgentRequest) -> AgentResponse:
        raise ValueError("炸了")

    broker.register_local("user", boom)
    with pytest.raises(AgentError, match="ValueError: 炸了"):
        broker.submit("user", "r1", "speak", {}, timeout=1)


def test_error_response_raises_agent_error() -> None:
    broker = AgentBroker()
    broker.register_local("user", lambda req: AgentResponse(
        request_id=req.request_id, error="LLMError: 限流"))
    with pytest.raises(AgentError, match="LLMError"):
        broker.submit("user", "r1", "speak", {}, timeout=1)
