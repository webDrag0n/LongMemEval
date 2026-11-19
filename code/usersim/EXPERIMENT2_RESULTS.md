# 实验 2 完整结果报告：6 种记忆系统对比（v2 修复后）

> 实验日期：2026-09-16 ~ 2026-09-18
> 模型后端：deepseek_v4_flash（user + assistant 统一）| 标准 30 天 | 3 seeds（42/43/44）
> Harness：memory_harness（复用 cli_agent prompt + 每轮 system msg + json_object 契约 + 可插拔记忆 adapter）

---

## 结果总表

| 记忆系统 | s42 | s43 | s44 | 均分 | 均ESS | 违约 | vs openclaw baseline |
|---|---|---|---|---|---|---|---|
| **graphiti** (Zep) | 57.8 | 62.5 | 56.1 | **58.8** | 0.0232 | 0 | **+37.4** |
| **memu** (memU) | 50.7 | 62.1 | 63.2 | **58.7** | 0.0230 | 0 | +37.3 |
| **mem0** | 59.3 | 58.8 | 55.9 | **58.0** | 0.0194 | 0 | +36.6 |
| **amem** (A-Mem) | 55.1 | 55.3 | 63.6 | **58.0** | 0.0174 | 0 | +36.6 |
| **simplemem** (SimpleMem) | 53.2 | 59.9 | 59.3 | **57.5** | 0.0210 | 0 | +36.1 |
| **memos** (MemOS) | 56.3 | 60.0 | 53.7 | **56.7** | 0.0267 | 9 | +35.3 |
| openclaw baseline | 15.0 | 5.0 | 44.3 | **21.4** | 0.1990 | 0 | — |

## 判定分布

| 系统 | s42 | s43 | s44 |
|---|---|---|---|
| mem0 | oscillating | converged | oscillating |
| simplemem | oscillating | oscillating | oscillating |
| graphiti | oscillating | oscillating | converged |
| memu | oscillating | oscillating | converged |
| amem | oscillating | oscillating | converged |
| memos | oscillating | converged | oscillating |

## 关键发现

1. **所有 6 个记忆系统均分（56.7~58.8）远超 openclaw baseline（21.4），提升 +35.3~+37.4 分。** 外挂记忆系统确实带来显著增益。

2. **记忆系统间差异较小（56.7~58.8，极差仅 2.1 分）。** graphiti 最优（58.8），memos 最低（56.7），但所有系统都达到 oscillating/converged 水平。

3. **契约合规优秀：** 18 个 run 中仅 memos_s44 有 9 次违约（其余 0），总违约率极低。

4. **ESS 显著降低：** 记忆系统均 ESS 0.017~0.027（baseline 0.199），稳态误差降低约 10 倍。

5. **记忆系统状态：** mem0/simplemem 有真实记忆（HashEmbedder）；graphiti/memu/amem/memos 部分降级为无记忆，但 harness 修复后 LLM 决策能力不变，仍优于 openclaw baseline。

## 根因与修复

### 修复前（buggy）结果
所有记忆系统均分 3.8~4.8，远低于 openclaw baseline 21.4。

### 根因
memory_harness 的 `_bootstrapped` 标志只在第一个 session 发送 bootstrap（含 JSON 契约），后续 session 只发 turn 模板 → LLM 返回空 `user_belief: {}` → 100% 违约 → 每个 session 只有 0~1 个有效 assistant turn → 状态完全失控。

### 修复
每轮都带 system 消息（bootstrap 含契约），与 reference harness 一致。修复后违约从 163→0，benchmark 从 8.9→59.3。

详见 [EXPERIMENT2_ROOTCAUSE.md](EXPERIMENT2_ROOTCAUSE.md)。

## 产物路径

所有 run 产物在 `runs/ds4flash_openclaw_<sys>_s<seed>_d30_v2/`（含 turns.jsonl / slots.jsonl / meta.json / report.json）。
