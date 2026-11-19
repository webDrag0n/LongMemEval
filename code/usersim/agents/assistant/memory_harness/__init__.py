"""记忆系统对比 Harness 包（路径 A：统一外部记忆）。

框架（usersim.agents.registry）按 profiles/mem_<sys>.toml（type=package）导入本包，
调用 create(client) 构造 MemoryHarness。profile 的 [mem] system 字段选记忆 adapter。

adapter 实现：
- mem0_adapter.MemoryAdapter0（mem0ai）
- amem_adapter.AMemAdapter（a-mem）
- simplemem_adapter.SimpleMemAdapter（simplemem）
- memos_adapter.MemOSAdapter（MemoryOS）
- graphiti_adapter.GraphitiAdapter（graphiti-core）
- memu_adapter.MemUAdapter（memu，需 py3.13+ 或 memu-cli sidecar）
- langmem_adapter.LangMemAdapter（langmem，langgraph BaseStore）
- membank_adapter.MemBankAdapter（MemoryBank 遗忘曲线，faiss 重写）
- zep_adapter.ZepAdapter（zep-cloud，需 Zep server）
- letta_adapter.LettaAdapter（Letta/MemGPT，需 Letta server）
"""

from agents.assistant.memory_harness.harness import MemoryHarness, PROMPT_VERSION

__all__ = ["PROMPT_VERSION", "MemoryHarness", "create"]


def create(client=None, system: str | None = None, spec: dict | None = None) -> MemoryHarness:
    """按记忆系统名构造 MemoryHarness。system 优先取参数，其次取 spec[mem].system。"""
    if system is None and spec is not None:
        mem_cfg = spec.get("mem") or {}
        system = mem_cfg.get("system")
    mem = _build_adapter(system or "none")
    return MemoryHarness(client, memory=mem)


def _build_adapter(system: str):
    """惰性导入记忆 adapter（缺失依赖时降级为无记忆）。"""
    if system in ("none", "", "nomem"):
        return None
    try:
        if system == "mem0":
            from agents.assistant.memory_harness.adapters.mem0_adapter import MemoryAdapter0
            return MemoryAdapter0()
        if system == "amem":
            from agents.assistant.memory_harness.adapters.amem_adapter import AMemAdapter
            return AMemAdapter()
        if system == "simplemem":
            from agents.assistant.memory_harness.adapters.simplemem_adapter import SimpleMemAdapter
            return SimpleMemAdapter()
        if system == "memos":
            from agents.assistant.memory_harness.adapters.memos_adapter import MemOSAdapter
            return MemOSAdapter()
        if system == "graphiti":
            from agents.assistant.memory_harness.adapters.graphiti_adapter import GraphitiAdapter
            return GraphitiAdapter()
        if system == "memu":
            from agents.assistant.memory_harness.adapters.memu_adapter import MemUAdapter
            return MemUAdapter()
        if system == "langmem":
            from agents.assistant.memory_harness.adapters.langmem_adapter import LangMemAdapter
            return LangMemAdapter()
        if system == "membank":
            from agents.assistant.memory_harness.adapters.membank_adapter import MemBankAdapter
            return MemBankAdapter()
        if system == "zep":
            from agents.assistant.memory_harness.adapters.zep_adapter import ZepAdapter
            return ZepAdapter()
        if system == "letta":
            from agents.assistant.memory_harness.adapters.letta_adapter import LettaAdapter
            return LettaAdapter()
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning(
            "记忆系统 %r adapter 初始化失败，降级为无记忆: %s", system, e)
        return None
    raise ValueError(f"未知记忆系统 {system!r}")
