#!/usr/bin/env python3
"""记忆系统 + 多 harness 横评：Combined score 汇总表（0 LLM，只读 runs/ 重算）。

扫描 runs_memory_harness_exp/ 下所有完成 episode（report.json 存在），
用 paper_metrics.analyze_run 重算 Combined/WMR/Recovery（从 slots.jsonl）+ UUS，
按 harness 组聚合（3 persona 均值），输出两张表：
  表 A · 记忆系统对比（reference_nomem / reference / mem0 / simplemem / amem / memos）
  表 B · 多 harness 横评（reference / reference_nomem / openclaw / hermes）

Combined score = max(0,(0.5·WMR+0.5·Recovery_dev−0.52)×1.2)（论文主评分，0–1）。
等权 WMR + 累计偏离恢复（Recovery_dev=exp(−mean_cum_dev/k)，mean_cum_dev=扰动窗口内 stress 距健康带距离之和的均值）；FLOOR 0.52。
旧的 benchmark 分已移除；控制论指标全集仍由 paper_metrics.py 透传供附录分析。

用法：python scripts/data_analysis/exp2_table.py
"""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.data_analysis.paper_metrics import (  # noqa: E402
    analyze_run, DEFAULT_TARGETS, DEFAULT_BAND, DEFAULT_SATIETY_LO, DEFAULT_SATIETY_HI)

RUNS_ROOT = PROJECT_ROOT / "runs_memory_harness_exp"

# group_label → (harness label, memory description, batch membership)
GROUP_META = {
    "reference":       ("reference",       "built-in session",     "both"),
    "reference_nomem": ("reference_nomem", "none (ablation)",      "memory"),
    "openclaw":        ("openclaw",        "native session",       "harness"),
    "mem0":            ("mem0",            "mem0 (vector)",        "memory"),
    "simplemem":       ("simplemem",       "simplemem (3-stage)",  "memory"),
    "amem":            ("amem",            "a-mem (agentic)",      "memory"),
    "memos":           ("memos",           "memos (MemoryOS)",     "memory"),
    "hermes":          ("hermes",          "native session",       "harness"),
}

# 记忆系统横评：基于 reference harness，仅换记忆系统（含 4 稳定记忆系统）
MEMORY = ["reference_nomem", "reference", "mem0", "simplemem", "amem", "memos"]
# harness 横评：不同 agent 实现层级（reference 内置 / openclaw + hermes CLI 整机）
HARNESS = ["reference", "openclaw", "hermes"]


def find_group_from_rid(rid: str) -> str | None:
    """run_id 形如 deepseek-v4-pro_{group}_{persona}_...

    最长前缀优先：reference_nomem 必须先于 reference 匹配，否则
    _reference_ 会误中 reference_nomem_* 的目录名。
    """
    for g in sorted(GROUP_META, key=len, reverse=True):
        if f"_{g}_" in rid:
            return g
    return None


def collect() -> dict:
    """返回 {group: {persona: {combined, wmr, recovery, uus}}}。"""
    data: dict[str, dict[str, dict]] = {}
    if not RUNS_ROOT.exists():
        return data
    for d in sorted(RUNS_ROOT.iterdir()):
        if not d.is_dir() or d.name.startswith("_"):
            continue
        report = d / "report.json"
        if not report.exists():
            continue
        group = find_group_from_rid(d.name)
        if group is None:
            continue
        # Combined/WMR/Recovery from slots.jsonl via analyze_run（统一评测脚本）
        try:
            ep = analyze_run(d, DEFAULT_TARGETS, DEFAULT_BAND, False,
                             DEFAULT_SATIETY_LO, DEFAULT_SATIETY_HI)
        except (json.JSONDecodeError, KeyError, ValueError):
            ep = None
        combined = ep.get("combined") if ep else None
        wmr = ep.get("wmr") if ep else None
        recovery = (ep.get("recovery") or {}).get("success") if ep else None
        # UUS from report.json
        try:
            rep = json.loads(report.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            rep = {}
        uus = rep.get("uus")
        # persona from rid
        persona = None
        for p in ("steady", "outgoing", "anxious"):
            if f"_{p}_" in d.name:
                persona = p
                break
        if persona is None:
            continue
        if any(v is not None for v in (combined, wmr, recovery, uus)):
            data.setdefault(group, {})[persona] = {
                "combined": combined, "wmr": wmr, "recovery": recovery, "uus": uus}
    return data


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else float("nan")


def _std(xs):
    xs = [x for x in xs if x is not None]
    return statistics.stdev(xs) if len(xs) > 1 else 0.0


def main():
    data = collect()

    lines = ["# 记忆系统 + 多 harness 横评：Combined score",
             "",
             "> user 模型 = assistant 模型 = deepseek-v4-pro，archetype = 高压互联网从业者，"
             "seed=42，days=30。每 harness × 3 persona。",
             "> Combined = max(0,(0.5·WMR+0.5·Recovery_dev−0.52)×1.2)（论文主评分，0–1）。"
             "Recovery_real 去 0-扰动免费 1.0；EstAcc=1/(1+4·est_err_final) 主控制；IaeAcc=1/(1+2·iae_stress) 辅控制。"
             "数据源：0 LLM 只读重算（Combined/WMR/Recovery 从 slots.jsonl，UUS 从 report.json）。",
             ""]

    def table(batch_groups, title, show_memory=False):
        lines = [f"## {title}", "",
                 f"| harness |{' memory |' if show_memory else ''} "
                 f"Combined 均值 | ± sd | WMR 均值 | Recovery 均值 | UUS 均值 | n |",
                 f"|---|{'---|' if show_memory else ''}---:|---:|---:|---:|---:|---:|"]
        rows = []
        for g in batch_groups:
            gd = data.get(g, {})
            combs = [gd[p]["combined"] for p in ("steady", "outgoing", "anxious") if p in gd and gd[p]["combined"] is not None]
            wmrs = [gd[p]["wmr"] for p in ("steady", "outgoing", "anxious") if p in gd and gd[p]["wmr"] is not None]
            recs = [gd[p]["recovery"] for p in ("steady", "outgoing", "anxious") if p in gd and gd[p]["recovery"] is not None]
            uuss = [gd[p]["uus"] for p in ("steady", "outgoing", "anxious") if p in gd and gd[p]["uus"] is not None]
            if not any((combs, wmrs, recs, uuss)):
                rows.append((g, GROUP_META.get(g, (g, "", ""))[1],
                             float("nan"), 0, float("nan"), float("nan"), float("nan"), 0, True))
                continue
            rows.append((g, GROUP_META.get(g, (g, "", ""))[1],
                         _mean(combs), _std(combs),
                         _mean(wmrs), _mean(recs), _mean(uuss), len(combs) or len(wmrs), False))
        for g, mem, comb_m, comb_s, wmr_m, rec_m, uus_m, n, missing in rows:
            if missing:
                mem_col = f"{mem} |" if show_memory else ""
                lines.append(f"| `{g}` |{mem_col} — | — | — | — | — | 0 |")
            else:
                mem_col = f"{mem} |" if show_memory else ""
                lines.append(f"| `{g}` |{mem_col} {comb_m:.3f} | {comb_s:.3f} | "
                             f"{wmr_m:.3f} | {rec_m:.3f} | {uus_m:.1f} | {n} |")
        lines.append("")
        return lines

    lines += table(MEMORY, "表 A · 记忆系统横评（基于 reference harness，Combined + WMR/Recovery/UUS，3 persona 均值）", show_memory=True)
    lines += table(HARNESS, "表 B · harness 横评（Combined + WMR/Recovery/UUS，3 persona 均值）", show_memory=False)

    # 发现
    lines += ["## 发现", ""]
    # 记忆系统：有记忆 vs 无记忆（Combined 主轴）
    def _gmean(group, key):
        return _mean([data.get(group, {}).get(p, {}).get(key)
                      for p in ("steady", "outgoing", "anxious")])

    nomem_comb = _gmean("reference_nomem", "combined")
    ref_comb = _gmean("reference", "combined")
    mem0_comb = _gmean("mem0", "combined")
    simplemem_comb = _gmean("simplemem", "combined")
    amem_comb = _gmean("amem", "combined")
    memos_comb = _gmean("memos", "combined")

    if not any(x != x for x in [nomem_comb, ref_comb, mem0_comb]):  # none are NaN
        lines += [f"- **记忆系统对 Combined 的贡献**（vs reference_nomem 消融基线 {nomem_comb:.3f}）："
                  f"reference（内置 session）{ref_comb:.3f}，mem0 {mem0_comb:.3f}，"
                  f"simplemem {simplemem_comb:.3f}（NaN=未完成）"
                  f"，amem {amem_comb:.3f}，memos {memos_comb:.3f}。", ""]
    else:
        lines += ["- （数据不完整，待全部 episode 完成后补充发现；当前值含未完成 episode 的部分结果）", ""]

    out = PROJECT_ROOT / "runs" / "_paper" / "exp2_table.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # JSON
    json_path = PROJECT_ROOT / "runs" / "_paper" / "exp2_table.json"
    json_path.write_text(json.dumps(
        {g: data.get(g, {}) for g in GROUP_META}, ensure_ascii=False, indent=2),
        encoding="utf-8")

    print(f"输出 → {out}")
    print(f"JSON  → {json_path}")
    print()
    print("\n".join(lines))


if __name__ == "__main__":
    main()
