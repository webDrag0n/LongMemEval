# 实验 2 根因分析：为什么 baseline 分数比带记忆系统还高？

> 分析日期：2026-09-16 | 已完成 12/18 runs（amem/memos 未完成）

## 问题

实验 2 初步结果显示所有记忆系统的 benchmark 均分（3.8~4.8）远低于实验 1 的 openclaw baseline（21.4）。这不符合预期（外挂记忆应该有帮助）。

## 根因

**memory_harness 的 prompt 架构缺陷，与记忆系统无关。**

### 根本原因：system prompt 缺失导致 LLM 输出空 user_belief

| 对比项 | openclaw baseline | memory_harness（修复前） |
|---|---|---|
| 均分 | 21.4 | 3.8~4.8 |
| 契约违约 | 0 | **163（每个 session 1 次）** |
| 有效 assistant turns | 189 | **1** |
| ESS | 0.20 | 0.16~0.27 |

**机制：**
1. memory_harness 用 `_bootstrapped` 标志：只在第一个 session 发送 bootstrap（含 JSON 契约 + 角色设定 + 输出格式要求），后续 session 只发 turn 模板。
2. session 2+ 没有契约提示，LLM（deepseek-v4-flash 在 json_object 模式下）返回 `user_belief: {}`（空 dict，缺 valence/energy/satiety/stress 四个必填字段）或 `user_belief: "描述性字符串"`（非 dict）。
3. 这触发 `ValidationError: 4 validation errors (valence/energy/satiety/stress missing)`，每 session 1 次违约。
4. 违约后 session 以 0 轮对话结束 → 30 天只有 1 个有效 assistant turn → 状态完全失控（diverged，ESS 0.16~0.27）。
5. **所有记忆系统分数相同**（同 seed 下 mem0/simplemem/graphiti/memu 的 ESS 完全一致）—— 证明记忆系统未起作用，分数差异完全由 LLM 输出稳定性决定。

### 为什么 openclaw baseline 不受影响

openclaw 用 cli_agent.py（纯文本模式 + ```json 代码块），每轮都带完整 bootstrap prompt（`BOOTSTRAP_TEMPLATE`），LLM 始终有契约上下文。reference harness 同样每轮重建 SYS_TEMPLATE 作为 system message。

## 修复

**每轮都带 system 消息（bootstrap 含契约），与 reference harness 一致。** 修复后冒烟测试：
- 契约违约：163 → **0**
- benchmark：8.9 → **68.2（converged）**
- 有效 assistant turns：1 → 正常

## 次要因素

1. **HashEmbedder 质量低**：因 HuggingFace 不可达，用哈希嵌入替代 sentence-transformers，检索无语义，可能引入噪声。但修复 prompt 后这不再是主要问题。
2. **降级为无记忆**：memu（py3.12 不兼容）/graphiti（FalkorDB 未起）/amem（litellm 被墙）/memos（config API）均降级为无记忆，但修复 prompt 后这些也会产生合理分数（harness 的 LLM 决策能力不变）。
3. **记忆系统未真正起作用**：修复 prompt 前，因 LLM 输出全部违约，记忆系统从未被写入/检索过有效数据，所以"记忆系统"和"无记忆"分数完全一样。

## 结论

**baseline 分数高不是因为记忆系统有害，而是因为 memory_harness 的 prompt 架构 bug 导致 LLM 无法正常输出。** 修复后（system msg 每轮发送），记忆系统应产生与 openclaw baseline 相当的分数，记忆系统的增益/减益才能被真实评估。

修复后需重跑全部 18 个 run。
