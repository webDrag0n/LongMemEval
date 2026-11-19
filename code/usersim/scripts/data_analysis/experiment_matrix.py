#!/usr/bin/env python3
"""实验因子解析与矩阵归类（0 LLM，只读存档，纯标准库）。

把一个 run 目录解析成四个正交因子，供 run_analysis.py 做任意维度切片：

  assistant_model  被测助手基座模型（meta.llm_overrides.assistant.model，回退 run_id 推断）
  user_model       模拟用户基座模型（meta.llm_overrides.user.model）
  harness          被测 agent 实现（meta.harness 去掉 "demo:" 前缀；bench 的 group 可带 @mem@model）
  memory_system    外挂记忆系统（bench group 的 @mem 段，或 harness 名含 mem_/nomem 推断）
  persona          用户性格画像（meta.persona.personality / archetype）

并据此判定该 run 属于哪些实验（一个 run 可同时服务多个实验）：

  E1  固定 harness 横评模型     —— harness 固定、assistant_model 变化
  E2  固定模型横评 agent        —— assistant_model 固定、harness 变化
  E3  固定模型+agent 横评 memory —— memory_system 变化
  E4  子指标归因与失败分析      —— 全量 run 都参与
  E5  模型 × persona 交互        —— persona 变化

设计口径见 docs/18-experiment-design-audit.md。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

# 实验编号常量（前端图位 ID 前缀与此一致）
E1_MODEL = "E1_model_ladder"
E2_AGENT = "E2_agent_compare"
E3_MEMORY = "E3_memory_compare"
E4_ATTRIB = "E4_attribution"
E5_PERSONA = "E5_persona_interaction"

EXPERIMENTS = [E1_MODEL, E2_AGENT, E3_MEMORY, E4_ATTRIB, E5_PERSONA]

EXPERIMENT_LABELS = {
    E1_MODEL: "主实验 · 固定 Harness 横评模型",
    E2_AGENT: "固定模型横评 Agent 框架",
    E3_MEMORY: "固定模型+Agent 横评 Memory 系统",
    E4_ATTRIB: "子指标归因与失败分析",
    E5_PERSONA: "模型 × 性格画像交互",
}

# 已知记忆系统名（与 agents/assistant/memory_harness/__init__.py::_build_adapter 分支一致）
MEM_SYSTEMS = ["none", "mem0", "amem", "simplemem", "memos", "memu", "graphiti"]

# 记忆系统别名：旧 harness 命名（mem_xxx / xxx_nomem）→ 规范记忆系统名
_MEM_ALIASES = {"nomem": "none", "reference_nomem": "none"}


def _strip_demo(harness: str) -> str:
    """meta.harness 形如 "demo:reference" / "external" → 取实现名。"""
    return harness.split(":", 1)[1] if ":" in harness else harness


def _short_model(model: str | None) -> str | None:
    """"provider/model-id" → "model-id"（只取最后一段，便于分组显示）。"""
    if not model:
        return None
    return model.rsplit("/", 1)[-1]


def _from_llm_overrides(meta: dict, role: str) -> str | None:
    ov = (meta.get("llm_overrides") or {}).get(role) or {}
    m = ov.get("model")
    return _short_model(m) if m else None


def _parse_group_key(name: str) -> dict[str, str | None]:
    """bench 的 group 键（suite.py 编码）→ 各因子。

    编码规则：base[@mem][@assistant_model][@u-user_model]
    例："memory_harness@mem0@deepseek-v4-flash@u-Ali-DeepSeek-V4-Pro"
    """
    parts = name.split("@")
    base = parts[0]
    mem: str | None = None
    asst: str | None = None
    user: str | None = None
    for seg in parts[1:]:
        if seg.startswith("u-"):
            user = seg[2:]
        elif seg in MEM_SYSTEMS and mem is None:
            mem = seg
        else:
            asst = seg
    return {"harness": base, "memory_system": mem,
            "assistant_model": asst, "user_model": user}


def _infer_memory_from_harness(harness: str) -> str | None:
    """从 harness 名推断记忆系统（旧存档命名：reference_nomem / mem_graphiti）。"""
    h = harness.lower()
    if h in _MEM_ALIASES:
        return _MEM_ALIASES[h]
    if h.endswith("_nomem"):
        return "none"
    if h.startswith("mem_"):
        cand = h[4:]
        return cand if cand in MEM_SYSTEMS else None
    return None


def parse_factors(run_dir: Path, meta: dict | None = None) -> dict[str, Any]:
    """解析单个 run 的实验因子。

    优先级：meta.llm_overrides（最可靠，启动时写入） > bench group 键 > run_id 启发式。
    任何无法确定的因子返回 None（下游按"未知"分组，绝不猜测）。
    """
    if meta is None:
        meta_path = run_dir / "meta.json"
        if not meta_path.exists():
            return {"run_id": run_dir.name, "harness": None, "assistant_model": None,
                    "user_model": None, "memory_system": None, "persona": None,
                    "archetype": None, "seed": None, "days": None, "bench_id": None}
        meta = json.loads(meta_path.read_text(encoding="utf-8"))

    run_id = meta.get("run_id") or run_dir.name
    harness_raw = _strip_demo(str(meta.get("harness") or ""))

    # bench episode 的 run_id 形如 "<group>_<archetype>_<seed>"，group 里编码了维度；
    # 顶层 run 的 run_id 形如 "<model>_<harness>_<persona>_<usermodel>_s42_d30_v3"。
    group_parsed = _parse_group_key(harness_raw) if "@" in harness_raw else {}

    harness = group_parsed.get("harness") or harness_raw or None
    mem = group_parsed.get("memory_system")
    if mem is None and harness:
        mem = _infer_memory_from_harness(harness)
        if mem is not None:
            # 把记忆变体收敛到基础 harness 名，避免 E2 把 reference_nomem 当独立框架
            harness = "memory_harness" if harness.lower().startswith("mem_") else harness

    asst = _from_llm_overrides(meta, "assistant") or group_parsed.get("assistant_model")
    user = _from_llm_overrides(meta, "user") or group_parsed.get("user_model")

    persona_blk = meta.get("persona") or {}
    # bench_id：bench 嵌套存档路径为 runs/_bench/<bench_id>/runs/<run_id>
    bench_id = None
    parts = run_dir.resolve().parts
    if "_bench" in parts:
        i = parts.index("_bench")
        if i + 1 < len(parts):
            bench_id = parts[i + 1]

    return {
        "run_id": run_id,
        "harness": harness,
        "assistant_model": asst,
        "user_model": user,
        "memory_system": mem,
        "persona": persona_blk.get("personality"),
        "archetype": persona_blk.get("archetype"),
        "seed": meta.get("seed"),
        "days": meta.get("days"),
        "bench_id": bench_id,
        "started_at": meta.get("started_at"),
        "config_hash": meta.get("config_hash"),
        "prompt_versions": meta.get("prompt_versions"),
    }


# ---------------------------------------------------------------- 实验归类

def _distinct(values: list) -> list:
    """保序去重，剔除 None。"""
    out: list = []
    for v in values:
        if v is not None and v not in out:
            out.append(v)
    return out


def classify(episodes: list[dict]) -> dict[str, Any]:
    """把 episode 列表归类到 E1–E5，并给出每个实验的「对比维度 + 控制维度」。

    episode 需含 factors 段（parse_factors 的输出）。
    返回每个实验：
      vary        对比维度字段名
      control     控制维度字段名列表
      cells{}     控制组合 → {对比值: [run_id...]}，供覆盖矩阵热力图使用
      n_runs      参与该实验的 run 数
      sufficient  是否达到最低统计要求（≥2 个对比档 且 每档 ≥2 seeds）
      missing     人类可读的缺失说明（前端占位文案）
    """
    specs = [
        (E1_MODEL, "assistant_model", ["harness", "memory_system", "user_model", "persona"]),
        (E2_AGENT, "harness", ["assistant_model", "user_model", "persona"]),
        (E3_MEMORY, "memory_system", ["harness", "assistant_model", "user_model", "persona"]),
        (E5_PERSONA, "persona", ["harness", "assistant_model", "user_model"]),
    ]
    out: dict[str, Any] = {}
    for exp, vary, control in specs:
        cells: dict[str, dict[str, list[str]]] = {}
        for ep in episodes:
            f = ep.get("factors") or {}
            v = f.get(vary)
            if v is None:
                continue
            ckey = " | ".join(f"{c}={f.get(c) or '?'}" for c in control)
            cells.setdefault(ckey, {}).setdefault(str(v), []).append(ep["run_id"])
        # 有效格子：同一控制组合下至少 2 个对比档
        levels = _distinct([f.get(vary) for ep in episodes
                            for f in [ep.get("factors") or {}]])
        comparable = {k: v for k, v in cells.items() if len(v) >= 2}
        n_runs = sum(len(r) for v in cells.values() for r in v.values())
        min_seeds = min((len(r) for v in comparable.values() for r in v.values()),
                        default=0)
        missing = []
        if len(levels) < 2:
            missing.append(f"仅 {len(levels)} 个 {vary} 档位，需 ≥2 个才能横评")
        if not comparable:
            missing.append("无控制变量一致的可比格子（各 run 的控制维度两两不同）")
        if comparable and min_seeds < 2:
            missing.append(f"最薄格子仅 {min_seeds} 个 seed，统计功效不足（建议 ≥5）")
        out[exp] = {
            "label": EXPERIMENT_LABELS[exp],
            "vary": vary, "control": control,
            "levels": [str(x) for x in levels],
            "cells": cells, "comparable_cells": sorted(comparable),
            "n_runs": n_runs,
            "min_seeds_per_level": min_seeds,
            "sufficient": bool(comparable) and min_seeds >= 2,
            "missing": missing,
        }
    # E4 全量参与，无对比维度
    out[E4_ATTRIB] = {
        "label": EXPERIMENT_LABELS[E4_ATTRIB],
        "vary": None, "control": [], "levels": [],
        "cells": {}, "comparable_cells": [],
        "n_runs": len(episodes),
        "min_seeds_per_level": len(episodes),
        "sufficient": len(episodes) >= 3,
        "missing": [] if len(episodes) >= 3 else [f"仅 {len(episodes)} 个 episode，归因分析需 ≥3"],
    }
    return out


def coverage_matrix(episodes: list[dict],
                    row_field: str = "assistant_model",
                    col_field: str = "harness") -> dict[str, Any]:
    """实验格子覆盖度矩阵（前端 g_coverage_matrix 图位数据源）。

    返回 rows / cols / counts[r][c]（seed 数），0 表示该格未跑。
    """
    rows = _distinct([(ep.get("factors") or {}).get(row_field) for ep in episodes])
    cols = _distinct([(ep.get("factors") or {}).get(col_field) for ep in episodes])
    counts = [[0] * len(cols) for _ in rows]
    for ep in episodes:
        f = ep.get("factors") or {}
        r, c = f.get(row_field), f.get(col_field)
        if r in rows and c in cols:
            counts[rows.index(r)][cols.index(c)] += 1
    return {"row_field": row_field, "col_field": col_field,
            "rows": [str(r) for r in rows], "cols": [str(c) for c in cols],
            "counts": counts}
