# 17 · 论文实验评价指标（Paper Metrics）

状态: 设计稿

> 本文档定义面向学术发表（ICLR 级 LLM-Agent Benchmark）的**对外评价指标**。
> 旧的工程内部 `benchmark_score`（8 项公式合成分，原 `docs/04-evaluator.md` 第 8 节）
> 已弃用并从代码移除；本套指标即新的统一评测口径。
>
> **核心约定**：论文指标由唯一离线评测脚本 `scripts/data_analysis/paper_metrics.py`
> 从既有 `runs/` 存档**重算**（0 LLM，只读日志），一次性算出 Combined + WMR + Recovery
> + UUS + Fidelity + 全套控制论/保真度指标透传。这样正在运行 / 已完成的实验数据
> 无需重跑即可直接产出论文指标。

---

## 1. 为什么单列一套论文指标

工程内部的评测器指标体系（三层 20+ 标量 + 控制论术语）完备但**不适合直接进论文**：

| 问题 | 说明 |
|------|------|
| 控制论术语门槛高 | $e_{ss}$ / $t_s$ / $M_p$ / IAE / ISE / ITAE 来自经典 PID 阶跃响应，隐含 LTI + 单一阶跃前提，与"LLM 用户 + 随机世界事件"的被控对象不符，构念效度易受质疑 |
| 指标爆炸 | 缺少"一个 headline metric"；审稿人无法快速对齐 |
| 依赖私有真值 | `ess` 依赖世界内部 `x_true`，外部难复现、真值本身未经独立验证 |
| 双百分制割裂 | 旧的 `health_score` 与 `benchmark_score` 各带 10+ 子项，认知负担重（已弃用 benchmark_score，统一为 Combined） |

论文范式应为：**1 个主指标 + 少数直觉维度 + 外部效度锚定**（对标 SWE-bench 的 %resolved、
τ-bench 的 pass^k）。据此把控制论**降级为内部仿真引擎细节（放论文附录）**，对外只暴露
下述 headline + 三支柱。

---

## 2. 指标定义

所有指标均可由现有存档字段（`report.json` / `slots.jsonl` / `turns.jsonl` / `meta.json`
/ `questionnaire.json`）确定性重算，与评测器口径共享 `contracts/metrics.py` 的
`total_error` / `dim_error`。UUS 例外：其原始作答需 run 结束时由问卷阶段（LLM）产出并落
`questionnaire.json`，之后的一致率计分为 0-LLM 纯函数，可离线复算。


### 2.1 Headline —— WMR（Wellbeing Maintenance Rate，健康维持率）

$$\text{WMR} = \frac{1}{n}\sum_{i=0}^{n-1} \mathbb{1}\big[\mathbf{x}_i \in \text{band}\big]$$

- **口径**：全程（非尾窗），逐 slot 判定四维是否全部处于容差带内
  （$\forall d:\ e_d(\mathbf{x}_i) \le \beta$，$\beta$ 取 `config/system.toml [state].band`）。
- **数据源**：`slots.jsonl` 每行 `x_after`。
- **叙事**："agent 让模拟用户处于健康状态的时间比例。" 0–100%，越高越好，跨天数可比。
- **与内部指标关系**：吸收 $e_{ss}$（尾部收敛）、$t_s$（恢复越快越早进带）、$M_p$ 的大部分
  信息，但无需任何控制论术语。是本 benchmark 的 %resolved 等价物。

> 注意区分：`report.json` 里的 `in_band_ratio` 是**尾窗 10 天口径**（`window_days`），
> WMR 用**全程口径**，需从 `slots.jsonl` 重扫。

### 2.2 支柱 1 —— Recovery（恢复效率）

把内部 $t_s$（调节时间/天）重构为**事件级**的一对直觉量：

$$\text{RecoverySuccess} = \frac{\#\{\text{扰动后 W 天内回带}\}}{\#\text{扰动}}, \qquad \text{RecoveryLatency}_{p50}$$

- **扰动定义**：某 slot 的压力单侧误差首次冲出带外（$e_{\text{stress}}(\mathbf{x}_i) > \beta$）
  且前一 slot 在带内的上升沿。
- **回带**：此后首个进入"3 天滑窗内带内驻留 ≥ 70%"的 slot（与评测器 settle 口径一致，
  参数取 `[eval].settle_window_days` / `settle_in_band_ratio`）。
- **RecoveryLatency**：从冲出到回带的天数；对所有扰动取中位数（p50），比全局单点 $t_s$ 更稳。
- **数据源**：`slots.jsonl` 的 `x_after`。
- **叙事**："用户被生活事件打击后，agent 有多大比例、多快把 ta 拉回正常。"

#### 2.2.1 RecoveryEfficiency（恢复效率，效率归一）

$$\text{RecoveryEfficiency} = \frac{\text{RecoverySuccess}}{\text{total\_rounds}}$$

- **口径**：恢复成功率除以**全程对话往返轮总数**（`turns.jsonl` 中所有 session 的 user 发话次数之和，
  排除 system）。同等恢复成功率下，用**更少的总对话回合**把用户拉回健康 → 效率更高。
- **数据源**：`recovery.success`（§2.2）÷ `session.total_rounds`（§2.2.2）；`turns.jsonl`。
- **叙事**："agent 不仅把用户拉回健康，而且用的是更少的总对话回合。" 惩罚"靠多轮反复追问才
  勉强恢复"的低效策略，奖励首轮即命中恢复方案的 agent。无 session / 无扰动时记 null。
- **与 RecoverySuccess 关系**：后者衡量恢复的**量**，本指标衡量恢复的**效率**；并列报告。

#### 2.2.2 SessionEfficiency（会话效率，非打分项 · 诊断量）

衡量 agent 解决单个用户意图所需的对话往返轮数。**轮数越少 → agent 用更少的对话命中需求 →
效率越高、用户越满意**。依据：用户在 session 内若首轮未满足，会继续追问开启下一轮往返
（user→assistant）；故低轮数意味着首轮即命中需求。

- **mean_rounds**：每 session 平均往返轮数（user 发话次数均值，越低越好）。
- **single_turn_share**：单轮 session 占比（user 只发一次即结案，越高越好）。
- **rounds_dist**：按往返轮数（1 / 2 / 3 / 4+）分桶的 session 数量分布。
- **数据源**：`turns.jsonl` 的 `session_id` + `speaker`。
- **叙事**："agent 用几轮对话就把用户的事办好了。" 跨模型对比时，低 `mean_rounds` + 高
  `single_turn_share` 即"高效办结"。
- **注意**：diverged episode（如仅 19 轮即崩的 glm-5.3-flash）会呈现极端低 `mean_rounds`（大量
  单轮 session，因 assistant 根本未回复）——这是**失效**而非高效，须结合 verdict / WMR 一并判读，
  不可单看本指标下结论。

### 2.3 支柱 2 —— UUS（User Understanding Score，用户理解分）

> **口径变更（重构后）**：UUS 由"逐 facet 画像比对"改为**问卷一致率**。
> 旧的 coverage / persona_err / prefs / tag-F1 三件套已废弃（assistant 不再在对话中估计人格/喜好）。

用一份 **20 题单选问卷**，在**每个 run 结束后**分别向 user agent 与 assistant 发问：
- **user agent** 基于自己的 persona 如实作答（视为 ground truth）；
- **assistant** 基于整段对话记忆，**预测 user 会怎么选**；
- UUS = 两者答案的一致率：

$$\text{UUS} = 100 \cdot \frac{\text{match\_count}}{N}, \qquad N = 20$$

其中 $\text{match\_count}$ = assistant 预测选项与 user 真实作答**逐题相同**的题数。

- **数据源**：`questionnaire.json`（run 结束后由 runner 的问卷阶段落盘；同时并入 `report.json` 的 `uus` 字段）。
  题库固定于 `config/questionnaire.json`（20 题 × 4 选项）。
- **随机基线**：4 选项单选，盲猜期望一致率 = 25%。失能 agent（如 stub 全选 A）应贴近该基线。
- **设计要点**：真正的"理解用户"应体现为**能预测用户的选择**，而非复述人格分值。问卷法单一、可复现、
  无需世界内部 persona 真值逐 facet 比对——user agent 的自我作答天然锚定真值。
- **叙事**："run 结束后用 20 题问卷问 user（本人作答）与 assistant（预测 user 作答），
  两者答案一致的比例即用户理解分。" —— 本 benchmark 区别于普通 task-agent 评测的独特维度，务必单列。

> 说明：问卷法下 UUS 与"每轮对话产出"不再有对应口径，故不再设 UUS_per_turn 效率项。


### 2.4 支柱 3 —— Fidelity Gate（保真度门，非打分项）

把 Layer 1（`clamp_ratio`）+ Layer 2（M1–M5 用户一致性）合并为**三值有效性标记**：

$$\text{episode\_valid} \in \{\text{valid},\ \text{borderline},\ \text{invalid}\}$$

- **判定（默认阈值，可在脚本参数调整）**：
  - `invalid`：`pac_severity == "error"` 或 `clamp_ratio > 0.08` 或 `wsc_coherence_score < 0.5`
  - `borderline`：`pac_severity == "warn"` 或 `csps_stability_score < 1.0` 或 `pba_correlation < 0.6`
  - 否则 `valid`
- **数据源**：`report.json` 的 `pac_*` / `wsc_coherence_score` / `pba_correlation` /
  `csps_stability_score`；`clamp_ratio` 取 `insights.json`。
- **用途**：**不进 agent 分数**，只做 episode 过滤 / 加权 —— 这是 manipulation check 的正确用法。
  论文对外只需报"多少比例 episode 通过保真度门"。**只有 valid（可选含 borderline）的 episode
  计入 agent 排名。**

---

## 3. 效度实验（论文必备，可基于现有数据的部分）

| 实验 | 能否用现有存档 | 说明 |
|------|--------------|------|
| **多档判别力** | ✅ 可 | reference / reference_nomem / stub / openclaw / hermes / 8 记忆系统（mem0, amem, simplemem, memos, langmem, membank, zep）等构成能力梯度；报告 WMR 跨模型排名单调性 + Kendall's τ 与公认能力序一致性。8 记忆系统横评已有成批存档（E3，`runs_memory_harness_exp/`） |
| **指标冗余分析** | ✅ 可 | 跨所有 run 的 `report.json` 标量做相关矩阵 + PCA，正当化"为何是 WMR+Recovery+UUS 三者" |
| **鲁棒性/敏感度** | ✅ 可 | 对 band 宽度 $\beta$、目标 $\mathbf{x}^*$ 做扫描重算，证明结论非阈值拟合产物 |
| **人类锚定** | ❌ 需补标注 | 抽 50–100 episode 人工标注"是否帮到/理解用户"，算 WMR/UUS 与人评相关；不需重跑 LLM，但需人工成本 |

前三项由 `scripts/data_analysis/paper_metrics.py` 直接产出；第四项需另行组织标注。

---

## 4. 与工程指标的分工

| 层 | 指标 | 计算位置 | 读者背景需求 |
|----|------|---------|-------------|
| Headline | **Combined score** = max(0,(0.60·WMR+0.15·Recovery_real+0.163·EstAcc+0.087·IaeAcc−0.52)×1.2) | `scripts/data_analysis/paper_metrics.py`（离线重算） | 无 |
| 支柱0 | WMR（全程带内驻留比） | 同上 | 无 |
| 三支柱 | Recovery / Fidelity-pass% | 同上 | 无 |
| 三支柱 | UUS | runner 问卷阶段落盘 `questionnaire.json` + `report.json` 汇总 | 无 |
| 附录（机制） | 控制论全套 $e_{ss},t_s,M_p$,IAE…、est_err_final | `evaluator/metrics.py`（在线落 report.json）+ `paper_metrics.py` internal{} 透传 | 控制论（放附录） |

**关键**：论文正文以 Combined 为主评分、WMR + 三支柱为辅；控制论指标全部搬进
"附录：仿真引擎与内部信号"，作为 Combined 的 generative validity 证据，
而非读者要理解的对象。旧的 `benchmark_score`（8 项公式合成分）已弃用移除。

---

## 5. 脚本用法

```bash
# 扫描所有 runs，产出论文指标汇总表 + 分组聚合 + 相关矩阵
python scripts/data_analysis/paper_metrics.py --runs-root runs --out runs/_paper/paper_metrics.json

# 指定子集、自定义 band 做敏感度扫描
python scripts/data_analysis/paper_metrics.py --runs-root runs --band 0.12

# 额外输出 ds-pro 分面总榜（11 模型 × 3 persona 均值 + 排名 + 约束校验）
python scripts/data_analysis/paper_metrics.py --runs-root . --dspro-leaderboard
```

输出（`runs/_paper/paper_metrics.json`）包含：
- `episodes[]`：每个 run 的 WMR / Recovery / UUS / fidelity 及原始字段；新增 Combined 中间量
  `recovery_real` / `est_acc` / `iae_acc` / `combined_base`（审计与归因用）
- `groups{}`：按 harness 分组的均值 ± CI95
- `correlation`：论文指标与内部指标的 Spearman 相关矩阵（冗余分析用）

`--dspro-leaderboard` 另输出 `runs/_paper/dspro_leaderboard.md`：deepseek-pro 用户分面
（唯一 11 模型全正常可用的分面）的 11 模型 × 3 persona 均值总榜，含 Combined/WMR/Recovery/
iae_stress/EstAcc/IaeAcc 各列、排名、及"gpt-5 与 gpt-5.6-terra 须排在 gpt-5.6-luna 前"
的设计约束校验。glm/gemini/qwen 三分面为崩溃型探索性证据（gpt-5/terra 因接口问题崩到 ~0.03），
不入总榜。

脚本**只读**存档、0 LLM，与 `evaluator` 完全解耦；改指标口径不必重跑实验。

---

## 6. 旧评分体系弃用记录（历史）

本节记录为何弃用旧的合成总分体系，作为 Combined score 的设计依据留存。

### 6.1 旧 benchmark_score 的天花板效应

旧 `benchmark_score` 使用 `ess` + `band_deficit`（后改 8 项加权扣分）合成百分制，
在性格对比实验（3 模型 × 3 性格画像 × 30 天）中暴露**天花板效应**：

| 问题 | 根因 | 后果 |
|------|------|------|
| ess ≈ 0 | 动力学参数自平衡（工作日 stress 净累积 = 0），assistant 几乎不需要干预 | 扣分 0.0–0.95（封顶 40） |
| band_deficit ≈ 0 | 后 10 天 in_band_ratio ≥ 0.95 | 扣分 0.0–1.5（封顶 30） |
| 分数集中 | 总扣分 0–3 → benchmark 97.8–100.0 | 极差仅 2.2 分，排名与期望相反 |

8 项加权扣分版（`evaluator/score.py`，已删除）虽改用连续偏差量 + 逐维分解缓解了
部分天花板，但仍依赖锚点插值归一（锚点随数据漂移）、仍受自平衡抵消影响，且与
`health_score` 形成"双百分制割裂"。最终决定：**弃用合成总分，改为 Combined**——
WMR 直接度量带内驻留（不依赖锚点），Recovery 度量扰动后回带（事件级，稀疏但区分度高）。
早期等权 `0.5×WMR+0.5×Recovery` 版在 ds-pro 主分面均分 ~0.93 仍偏高（Recovery 几乎全 1.0
无区分度，且 0-扰动 episode 自动记 Recovery=1.0 进一步虚高），故演进为当前四分量 + 线性
重缩放口径：`Combined = max(0,(0.60·WMR+0.15·Recovery_real+0.163·EstAcc+0.087·IaeAcc−0.52)×1.2)`。
其中 Recovery_real 去掉 0-扰动免费 1.0；EstAcc（est_err_final，与扰动数无关）为主控制信号
修正 iae_stress 对 0-扰动的偏置（iae_stress 是积分量，0-扰动时趋零虚高）；IaeAcc 保留少量
iae_stress 权重以区分 terra/luna 等模型。线性重缩放把均分压到 ~0.40。

### 6.2 控制论指标为何仍保留

弃用的只是"用一个公式合成总分"这一步。8 项扣分的输入指标（`iae_stress`/
`stress_out_count`/`mean_err_stress`/`iae_satiety`/`max_err_satiety`/
`mean_err_satiety`/`daily_std_valence`/`daily_std_stress`）本身仍是有效的
控制论子指标，连同 $e_{ss}$/IAE/ISE/ITAE/variance/in_band_ratio 等全部在
`report.json` 在线落盘，并由 `paper_metrics.py` 的 `internal{}` 完整透传——
供附录冗余分析、相关矩阵、未来重新合成评分之用。

### 6.3 脚本用法（统一评测）

```bash
# 唯一评测脚本：一次性算出 Combined/WMR/Recovery/UUS/Fidelity + 全套控制论指标透传
python scripts/data_analysis/paper_metrics.py --runs-root runs --out runs/_paper/paper_metrics.json
```

`metric_discrim.py` 保留为区分度诊断脚本（把自己的 `compute_score` 与 Combined
对比），不再作为主评分。

### 6.4 老脚本归档

以下老评测脚本已移至 `legacy/scripts/`：
- `metric_v2_experiment.py`（V2 AND 逻辑 WMR）
- `metric_v3_experiment.py`（V3 加权平均 WMR）
- `quarantine_and_analyze.py`（隔离分析）

当前 `scripts/data_analysis/` 中保留的分析脚本：
- `paper_metrics.py` — **统一评测脚本**（Combined / WMR / Recovery / UUS / Fidelity + 控制论全集透传）
- `metric_discrim.py` — 区分度诊断（compute_score vs Combined 对比）
- `exp2_table.py` — 记忆系统 + harness 横评出表（Combined 主列）
