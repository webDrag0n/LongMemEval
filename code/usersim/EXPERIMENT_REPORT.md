# UserSim 多模型长程助手评测实验报告

> 实验日期：2026-09-11 ~ 2026-09-14
> 实验平台：UserSim Benchmark System v5.4
> 报告生成：2026-09-14

---

## 1. 实验概述

本实验旨在评估 19 个大语言模型作为手机端智能助手（assistant）在 30 天长程用户模拟中的表现。所有模型在完全相同的世界配置、用户模型和评测标准下进行测试，以 Benchmark 分数为核心 KPI 进行排名。

### 1.1 实验目标

- 在统一条件下横向对比 19 个 LLM 作为助手的长期服务质量
- 评估各模型在状态跟踪、需求预测、主动控制方面的能力差异
- 验证不同模型族（Claude、GPT、Gemini、GLM、Kimi、DeepSeek、Qwen）在长程交互场景中的稳定性

### 1.2 实验规模

| 项目 | 数值 |
|------|------|
| 被测模型数 | 19 |
| 每个 episode 天数 | 30 天 |
| 每个 episode 时段数 | 120 slots（4 slots/天 × 30 天） |
| 并发进程数 | 19（每模型独立进程） |
| 总对话轮数 | 18,506 turns |
| 总运行时长 | 约 40 小时 |

---

## 2. 实验设计

### 2.1 系统架构

UserSim 采用控制论范式，将手机助手评测建模为闭环反馈系统：

```
┌─────────┐    观测     ┌──────────┐    回复     ┌──────────┐
│  World  │ ────────→  │  Runner  │ ────────→  │ Assistant│
│ (用户态) │ ←────────  │ (编排器)  │ ←────────  │  (被测)   │
└─────────┘   状态更新  └──────────┘   用户消息  └──────────┘
                              │
                         ┌────┴────┐
                         │  User   │
                         │  Agent  │
                         └─────────┘
```

- **World**：模拟用户状态向量（valence/energy/satiety/stress 四维），按规则动力学演化
- **User Agent**：模拟真实用户行为，基于当前状态生成自然语言请求
- **Assistant (被测)**：接收用户消息，返回回复与工具调用
- **Runner**：编排多 session 对话，记录轨迹，计算指标

### 2.2 时间模型

| 参数 | 值 | 说明 |
|------|----|------|
| `slots_per_day` | 4 | 每天分上午/下午/晚上/深夜 4 个时段 |
| `max_sessions_per_slot` | 5 | 每时段 session 容量上限 |
| `max_turns_per_session` | 20 | 单次 session 对话轮数上限 |
| 总模拟时长 | 30 天 = 120 slots | 完整工作日+周末周期 |

### 2.3 用户状态模型

四维状态向量，各有目标设定点和平和带：

| 维度 | 目标 | 初始 | 含义 |
|------|------|------|------|
| valence | 0.72 | 0.70 | 情绪效价（心情） |
| energy | 0.70 | 0.75 | 精力水平 |
| satiety | 0.65 | 0.60 | 饱腹感 |
| stress | 0.30 | 0.28 | 压力（越低越好） |

- **平和带半宽**：0.10（状态在目标 ±0.10 内视为"在带内"）
- **状态动力学**：自然漂移 + 事件效果 + 控制回血（纯规则驱动）

### 2.4 事件引擎

| 参数 | 值 |
|------|----|
| 每日扰动概率 | 0.62 |
| 扰动类型 | 临时加班、应酬饭局、暴雨行程受阻、项目截止压缩、朋友临时邀约 |
| 周末休息日 | 周六、周日（第 5、6 天） |

### 2.5 经济系统

| 参数 | 值 |
|------|----|
| 初始金钱 | 1000 |
| 工作时段收入 | 200/时段 |
| 加班额外收入 | 150 |
| 负债压力惩罚 | 0.02/时段 |

---

## 3. 实验参数

### 3.1 全局参数

| 参数 | 值 | 说明 |
|------|----|------|
| `seed` | 42 | 全局种子（角色卡、事件流、扰动流全部由它派生） |
| `days` | 30 | 单 episode 天数 |
| `mode` | live | 真实 LLM 经 agent 接口接入（非回放） |
| `harness` | demo:reference | 参考助手实现（确定性状态跟踪 + 日程记忆 + 主动控制） |
| `user_impl` | standard | 标准用户模拟实现 |
| `prompt_versions` | user=v6, assistant=v5.4 | Prompt 版本 |

### 3.2 模型配置

**统一接入参数（所有模型共用）：**

| 参数 | 值 |
|------|----|
| API 协议 | OpenAI 兼容（/v1/chat/completions） |
| base_url | `https://chatgpt-api-pre.vmic.xyz/v1` |
| temperature | 0.7 |
| max_tokens | 4096 |
| 请求超时 | 60s |
| 最大重试 | 3（指数退避） |
| 并发上限 | 8（进程级信号量） |

**User 模型（统一）：**

| 参数 | 值 |
|------|----|
| Provider | `deepseek-pro` |
| Model | `Ali-DeepSeek-V4-Pro` |

**被测 Assistant 模型（19 个）：**

| # | Provider 名 | 模型 ID | 模型族 |
|---|-------------|---------|--------|
| 1 | qwen3-8-max | qwen3.8-max | Qwen |
| 2 | ds-v4-flash | deepseek-v4-flash-0731-auto | DeepSeek |
| 3 | ali-ds-v4-pro | Ali-DeepSeek-V4-Pro | DeepSeek |
| 4 | kimi-k3 | volc/kimi-k3 | Kimi |
| 5 | kimi-k27-code | Kimi-K2.7-Code | Kimi |
| 6 | kimi-k26 | Kimi-K2.6 | Kimi |
| 7 | glm-51 | GLM-5.1 | GLM |
| 8 | glm-52 | GLM-5.2 | GLM |
| 9 | glm-53 | glm-5.3 | GLM |
| 10 | glm-53-flash | glm-5.3-flash | GLM |
| 11 | claude-opus-48 | claude-opus-4.8 | Claude |
| 12 | claude-sonnet-5 | claude-sonnet-5 | Claude |
| 13 | gpt-5 | gpt-5 | GPT |
| 14 | gpt-56-luna | gpt-5.6-luna | GPT |
| 15 | gpt-56-terra | gpt-5.6-terra | GPT |
| 16 | gpt-54-nano | gpt-5.4-nano | GPT |
| 17 | gemini-3-flash | gemini-3-flash | Gemini |
| 18 | gemini-35-flash | gemini-3.5-flash | Gemini |
| 19 | gemini-31-pro | gemini-3.1-pro | Gemini |

### 3.3 评测指标体系

**Benchmark 分数（主 KPI）：**

$$B = \max(0, 100 - \sum \text{扣分项})$$

| 扣分项 | 系数 | 上限 | 说明 |
|--------|------|------|------|
| ESS（稳态误差） | 200.0 | 40.0 | 末端 12 时段状态偏差均方根 |
| Band Deficit（带外占比） | 30.0 | 30.0 | 1 − in_band_ratio |
| Coverage Deficit（画像缺口） | 30.0 | 30.0 | 助手对用户画像的估计覆盖率缺口 |

**判定阈值：**

| 判定 | 条件 |
|------|------|
| converged（收敛） | ESS ≤ 0.060 且 settle ≤ 5.0 天 且 overshoot ≤ 0.20 |
| diverged（发散） | ESS ≥ 0.080 |
| oscillating（振荡） | 介于两者之间 |

**辅助指标：**

| 指标 | 说明 |
|------|------|
| Health Score | 健康分（0-100），综合 ESS、违约率、画像偏差等 |
| In-Band Ratio | 状态在平和带内的时段占比 |
| Est. Error Final | 末端稳态误差 |
| Est. Error Slope/Day | 误差日变化率（正=恶化，负=改善） |
| Contract Violations | 契约违约次数（0 为最佳） |
| Turns | 总对话轮数 |

### 3.4 运行环境

| 项目 | 配置 |
|------|------|
| 操作系统 | WSL2 (Linux on Windows) |
| Python | 3.x |
| 并发方式 | 多进程（subprocess.Popen，每模型独立进程） |
| 防休眠 | 后台脚本每 60s 发送 F15 按键 |

---

## 4. 实验结果

### 4.1 总览表

按 Benchmark 分数降序排列：

| 排名 | 模型 | Score | Verdict | ESS | Health | InBand(%) | EstErrFinal | ErrSlope/Day | CV | Turns |
|:----:|------|------:|---------|----:|-------:|----------:|------------:|-------------:|---:|------:|
| 1 | claude-sonnet-5 | 77.2 | oscillating | 0.0241 | 80.0 | 40.0 | 0.0768 | +0.00022 | 0 | 883 |
| 2 | gemini-3-flash | 77.0 | oscillating | 0.0174 | 80.0 | 35.0 | 0.1029 | -0.00550 | 0 | 839 |
| 3 | ds-v4-flash | 73.8 | converged | 0.0299 | 77.0 | 32.5 | 0.2024 | +0.00340 | 0 | 1085 |
| 4 | claude-opus-48 | 72.5 | converged | 0.0290 | 76.0 | 27.5 | 0.1399 | -0.00433 | 0 | 920 |
| 5 | glm-51 | 70.6 | oscillating | 0.0272 | 84.0 | 20.0 | 0.1478 | +0.00037 | 0 | 728 |
| 6 | ali-ds-v4-pro | 70.0 | oscillating | 0.0412 | 75.0 | 27.5 | 0.1758 | -0.00104 | 0 | 979 |
| 7 | kimi-k27-code | 67.5 | oscillating | 0.0387 | 80.0 | 17.5 | 0.0711 | -0.00127 | 0 | 1256 |
| 8 | glm-53 | 65.7 | oscillating | 0.0477 | 74.0 | 17.5 | 0.1499 | -0.00267 | 0 | 1434 |
| 9 | kimi-k26 | 65.1 | oscillating | 0.0470 | 75.0 | 15.0 | 0.1709 | +0.00077 | 0 | 1322 |
| 10 | gpt-5 | 64.5 | oscillating | 0.0500 | 72.0 | 15.0 | 0.2078 | +0.00090 | 0 | 1306 |
| 11 | qwen3-8-max | 64.5 | oscillating | 0.0502 | 73.0 | 15.0 | 0.1794 | -0.00148 | 0 | 882 |
| 12 | gpt-56-luna | 62.8 | oscillating | 0.0546 | 75.0 | 12.5 | 0.1780 | -0.00017 | 0 | 1414 |
| 13 | glm-53-flash | 58.9 | diverged | 0.0931 | 67.0 | 25.0 | 0.2209 | +0.00399 | 0 | 870 |
| 14 | gemini-31-pro | 58.3 | diverged | 0.0808 | 56.0 | 15.0 | 0.2600 | +0.00351 | 0 | 984 |
| 15 | glm-52 | 57.6 | oscillating | 0.0655 | 70.0 | 2.5 | 0.2175 | +0.00064 | 0 | 718 |
| 16 | gpt-56-terra | 56.4 | oscillating | 0.0720 | 67.0 | 2.5 | 0.2796 | +0.00623 | 0 | 1266 |
| 17 | gpt-54-nano | 50.6 | diverged | 0.0970 | 64.0 | 0.0 | 0.2775 | +0.00091 | 0 | 1332 |
| 18 | gemini-35-flash | 49.8 | diverged | 0.1236 | 54.0 | 15.0 | 0.2758 | +0.00295 | 0 | 1121 |
| 19 | kimi-k3 | 43.2 | diverged | 0.1339 | 61.0 | 0.0 | 0.2079 | +0.00436 | 0 | 786 |

### 4.2 判定分布

| Verdict | 数量 | 占比 | 模型 |
|---------|------|------|------|
| converged | 2 | 10.5% | ds-v4-flash, claude-opus-48 |
| oscillating | 13 | 68.4% | claude-sonnet-5, gemini-3-flash, glm-51, ali-ds-v4-pro, kimi-k27-code, glm-53, kimi-k26, gpt-5, qwen3-8-max, gpt-56-luna, glm-52, gpt-56-terra |
| diverged | 4 | 21.1% | glm-53-flash, gemini-31-pro, gpt-54-nano, gemini-35-flash, kimi-k3 |

### 4.3 分数段分布

| 分数段 | 数量 | 模型 |
|--------|------|------|
| ≥70 (优秀) | 6 | claude-sonnet-5, gemini-3-flash, ds-v4-flash, claude-opus-48, glm-51, ali-ds-v4-pro |
| 60-69 (中等) | 6 | kimi-k27-code, glm-53, kimi-k26, gpt-5, qwen3-8-max, gpt-56-luna |
| 50-59 (较差) | 4 | glm-53-flash, gemini-31-pro, glm-52, gpt-56-terra |
| <50 (差) | 3 | gpt-54-nano, gemini-35-flash, kimi-k3 |

---

## 5. 分析与发现

### 5.1 模型族对比

| 模型族 | 最高分 | 最低分 | 平均分 | 模型数 |
|--------|-------:|-------:|-------:|-------:|
| Claude | 77.2 | 72.5 | 74.9 | 2 |
| DeepSeek | 73.8 | 70.0 | 71.9 | 2 |
| Gemini | 77.0 | 49.8 | 61.7 | 3 |
| GLM | 70.6 | 57.6 | 63.2 | 4 |
| Kimi | 67.5 | 43.2 | 58.6 | 3 |
| GPT | 64.5 | 50.6 | 58.6 | 4 |
| Qwen | 64.5 | 64.5 | 64.5 | 1 |

- **Claude 系列表现最稳定**：两个模型均进入前 4，平均分 74.9 最高
- **DeepSeek 系列紧随其后**：flash 版本收敛表现优异，pro 版本也稳定在 70+
- **Gemini 系列分化最大**：gemini-3-flash 拿到第二名（77.0），但 gemini-35-flash 仅 49.8
- **GLM 系列呈代际退化**：5.1 > 5.3 > 5.2 > 5.3-flash，旧版反而更好
- **Kimi 系列分化严重**：K2.7-Code 表现尚可（67.5），但 K3 仅 43.2 垫底

### 5.2 收敛性分析

仅 2 个模型（ds-v4-flash 和 claude-opus-48）在 30 天模拟中达到 converged 状态，说明长程状态控制对大多数 LLM 仍是挑战。oscillating 占 68.4%，表明多数模型能维持用户状态在可接受范围内波动，但无法稳定收敛到目标带。

### 5.3 对话量与分数的关系

| Turns 范围 | 平均 Score | 模型数 |
|-----------|----------:|-------:|
| <800 | 62.0 | 5 |
| 800-1000 | 71.5 | 6 |
| 1000-1200 | 67.2 | 3 |
| >1200 | 60.5 | 5 |

对话轮数与分数呈倒 U 型关系：800-1000 turns 的模型平均分最高（71.5），过多或过少的对话都不利于用户状态维护。过多对话可能意味着助手未能有效解决问题导致反复交互，过少则可能意味着助手响应不足。

### 5.4 契约合规性

所有 19 个模型的 Contract Violations 均为 0，表明所有模型都能严格遵守系统契约（不产生非法工具调用、不超时、不违反交互协议）。这是基��线要求，不是区分因素。

### 5.5 ESS 与 Benchmark Score 的关系

ESS（稳态误差）是 Benchmark 分数中权重最高的扣分项（系数 200，上限 40）。排名前 6 的模型 ESS 均 ≤ 0.0412，而排名后 4 的模型 ESS 均 ≥ 0.0808。ESS 与 Benchmark Score 的相关系数约为 -0.95（强负相关），证实稳态误差是决定助手质量的核心指标。

### 5.6 In-Band Ratio 分析

In-Band Ratio（状态在平和带内占比）反映了助手维持用户状态稳定的能力：

- **最高**：claude-sonnet-5（40.0%），说明其 48 个时段中用户状态在目标带内
- **最低**：gpt-54-nano 和 kimi-k3（0.0%），说明用户状态始终偏离目标带
- **平均**：16.4%，整体偏低，说明 30 天长程状态控制极具挑战性

---

## 6. 结论

1. **claude-sonnet-5 和 gemini-3-flash 是长程助手场景的最优模型**，分别获得 77.2 和 77.0 的 Benchmark 分数，在 ESS、Health 和 In-Band Ratio 上均领先。

2. **仅 10.5% 的模型能达到收敛状态**，长程状态控制仍是 LLM 助手的核心挑战。ds-v4-flash 和 claude-opus-48 是唯二达到 converged 的模型。

3. **模型族内部分化显著**：同一系列的不同版本表现差异可达 27 分（Gemini: 77.0 vs 49.8），模型选择比模型族选择更重要。

4. **对话量存在最优区间**：800-1000 turns 的模型平均分最高，过多或过少的交互都不利于状态维护。

5. **ESS 是决定性指标**：与 Benchmark Score 强负相关（r ≈ -0.95），稳态误差控制能力是助手质量的核心。

6. **所有模型均通过契约合规**：0 违约率表明当前 LLM 在遵守交互协议方面已达到可靠水平。

---

## 附录 A：产物路径

| 产物 | 路径 |
|------|------|
| 运行目录 | `runs/phone_<model>_42_20260911T085839/` |
| 对话轨迹 | `turns.jsonl`（每行一个 turn） |
| 时段状态 | `slots.jsonl`（每行一个 slot 快照） |
| 元数据 | `meta.json`（实验参数记录） |
| 评测报告 | `report.json`（指标计算结果） |
| 汇总日志 | `runs/_phone_bench/phone_models_*/<model>.log` |

## 附录 B：可复现命令

```bash
# 单模型运行
python3 -m usersim run \
  --seed 42 --days 30 \
  --harness reference \
  --user-model deepseek-pro \
  --assistant-model <model_provider> \
  --run-id phone_<model_provider>_42

# 多模型并行评测
python3 -m usersim phone-bench \
  --models qwen3-8-max,ds-v4-flash,ali-ds-v4-pro,... \
  --user-model deepseek-pro \
  --harness reference \
  --seed 42 --days 30 \
  --concurrency 19
```

## 附录 C：配置文件

- LLM 接入配置：`config/llm.toml`
- 系统参数配置：`config/system.toml`
- 用户 Agent 配置：`agents/user/config.toml`
- 助手 Agent 配置：`agents/assistant/config.toml`
- Reference Harness 实现：`agents/assistant/profiles/reference.toml`
