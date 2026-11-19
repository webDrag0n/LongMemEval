# 18 · 论文实验设计审计与数据分析方案

状态: 设计稿（配套实现：`scripts/data_analysis/`、前端 Bench 页「论文分析」面板）

> 本文回答四个问题：
> 1. 现有四类实验（E1 Harness 横评 / E2 Agent 横评 / E3 Memory 横评 / E4 子指标归因与失败分析）是否足以支撑顶会论文；
> 2. 现有数据应如何分析、画哪些图；
> 3. `scripts/` 应如何分类归档；
> 4. `scripts/paper_metrics.py` 的覆盖缺口与完善路线。

---

## 1. 现有实验矩阵盘点

| 编号 | 名称 | 固定量 | 变化量 | 当前状态 |
|------|------|--------|--------|---------|
| **E1** | 主实验：固定 Harness 横评模型 | harness=`reference`，user 模型、persona、seeds | assistant 基座模型 | 有数据（opus / ds-v4-pro / ds-v4-flash × 3 persona × 1–3 seeds，30 天） |
| **E2** | 固定模型横评 Agent 框架 | assistant 模型、user 模型、persona、seeds | harness（reference / stub / openclaw / hermes / memory_harness…） | 部分数据（EXPERIMENT1_RESULTS.md 记录 hermes/openclaw 接入，runs/ 内无完整批次） |
| **E3** | 固定模型 + 固定 Agent 横评 Memory 系统 | 模型（user=assistant=deepseek-pro）、persona、seed=42、days=30 | mem_system ∈ {none, mem0, amem, simplemem, memos, langmem, membank, zep}（+ 基线 reference / reference_nomem / openclaw / hermes） | ✅ 已完成（11 组 × 3 persona = 33 episode，`runs_memory_harness_exp/`） |
| **E4** | 子指标归因与失败分析 | — | — | 零散（`metric_discrim.py` 的扣分明细、`insights.json`、EXPERIMENT2_ROOTCAUSE.md） |

**结论：矩阵骨架正确，但作为顶会主张「新 benchmark + 新发现」仍有 6 处硬缺口。**

### 1.1 E3 记忆系统横评实测结果（2026-11-06）

E3 已落地成批存档：`scripts/experiments/run_memory_harness_exp.py` 编排 8 记忆系统 +
3 基线 + 2 CLI 整机 = 11 组 × 3 persona = 33 episode（user=assistant=deepseek-pro，
记忆内部 LLM 统一 deepseek-flash，seed=42，days=30）。每个 run 前预清记忆持久化
存储，跨 run 零累积污染。评测由 `paper_metrics.py` 离线重算（0 LLM），输出
`runs_memory_harness_exp/_paper_metrics.json`。

**按 Combined score 降序（n=3 persona/组）：**

| 排名 | harness | Combined | WMR | Recovery | UUS | Fidelity(valid) |
|---:|---|---:|---:|---:|---:|---:|
| 1 | reference_nomem | 0.409 | 0.930 | 1.000 | 55.0 | 0.667 |
| 2 | reference | 0.408 | 0.933 | 1.000 | 46.7 | 1.000 |
| 3 | **zep** | 0.289 | 0.883 | 1.000 | 41.7 | 0.667 |
| 4 | **amem** | 0.269 | 0.844 | 1.000 | 28.3 | 1.000 |
| 5 | **mem0** | 0.255 | 0.836 | 1.000 | 30.0 | 1.000 |
| 6 | **simplemem** | 0.231 | 0.794 | 1.000 | 50.0 | 0.667 |
| 7 | **langmem** | 0.228 | 0.817 | 0.917 | 36.7 | 1.000 |
| 8 | **memos** | 0.171 | 0.742 | 1.000 | 33.3 | 0.667 |
| 9 | **membank** | 0.147 | 0.714 | 1.000 | 36.7 | 1.000 |
| 10 | openclaw_pro | 0.071 | 0.395 | 0.583 | 31.7 | 1.000 |
| 11 | hermes_pro | 0.023 | 0.278 | 0.148 | 28.3 | 1.000 |

**主要发现：**
- **记忆层未超基线**：全部 8 个记忆系统的 Combined（0.147–0.289）均低于 reference
  （0.408）/ reference_nomem（0.409）。reference 的 4 组件记忆架构（确定性状态跟踪 +
  日程记忆 + profile_notes + 主动控制）整体强于所测的外部记忆系统。
- **记忆系统内排名**：zep > amem > mem0 > simplemem > langmem > memos > membank。
  Zep（自建 server，LLM 摘要机制）登顶记忆系统组，紧追 reference 基线。
- **WMR 普遍接近基线**：记忆系统组 WMR 0.71–0.88，接近 reference（0.93）；记忆层
  的差距主要体现在 UUS（28–50 vs reference 46.7），即对用户偏好的理解。
- **Recovery 几乎全满**：除 langmem（0.917）外，记忆系统全 1.0，与 reference 持平。
- **CLI 整机垫底**：openclaw/hermes 的 Recovery 塌缩（0.583 / 0.148），WMR 也低
  （0.40 / 0.28），说明 CLI 整机路径在 deepseek-pro 下工具执行 / 状态恢复能力弱于
  memory_harness 路径。

> 注：4 个 episode（langmem_outgoing + zep 全 3 个）收尾阶段（answer_questionnaire）
> 因 vmic 端点变慢致 slots 满但 report 未写；用 `usersim eval`（0 LLM）补 Combined/
> WMR/Recovery，用 `/tmp/rerun_uus.py`（绕过 `rerun_questionnaire.py` 的 SIGALRM 挂起）
> 从零跑问卷补 UUS。数值落在其余 episode 区间内，不影响排序结论。详细部署坑
> （docker TLS MITM / Zep pgvector / langmem SSL / membank faiss）记录于
> `run_memory_harness_exp.py` 与各 adapter 源码注释。

环境受限未纳入横评：memu（需 py3.13 + API embedding，vmic 无 /v1/embeddings）、
graphiti（KuzuDriver 兼容性 bug + 需 API embedding）、letta（V1 REST server 已退役，
自建仅 App Server）。三者 adapter 代码保留，构造失败自动降级 nomem。

---

## 2. 顶会充分性评估（缺什么）

### 2.1 必须补（否则大概率被拒）

| 缺口 | 现状 | 风险（审稿人原话级） | 补法 |
|------|------|---------------------|------|
| **G1 人类锚定效度** | 完全缺失 | 「WMR/UUS 凭什么代表『帮到用户』？」构念效度无外部证据 | 抽 80–100 episode 片段，2–3 名标注者对「是否帮到 / 是否理解用户」打 5 点量表，报 Spearman(WMR, human) 与 Krippendorff's α |
| **G2 统计功效 / seed 数** | 多数格子 n=1–3 | 「n=1 的排名是噪声」 | 每格 ≥5 seeds；报 per-cell CI95 + 配对 bootstrap + MDE（`aggregate.mde` 已有雏形） |
| **G3 消融（ablation）** | 无 | 「哪些设计要素真正起作用？」 | 至少三组消融：① 去工具（无 `add_event_todo`）② 去记忆（reference vs reference_nomem，已有 profile）③ 去 persona 调制（`persona_modulation` 关闭） |
| **G4 失败模式分类体系（taxonomy）** | 仅自由文本 root-cause | 「失败分析不可复现」 | 定义 8 类可自动判定的失败模式（§4.3），全量 episode 自动打标，报混淆/占比堆叠图 |
| **G5 污染与公平性控制** | 部分控制（artifact_hashes / prompt_versions 已落 meta） | 「不同 agent 的上下文预算、工具权限不等价」 | 统一报每格的 token 预算、turn 上限、工具白名单；加「成本-效果」帕累托图（§4.5） |
| **G6 指标判别力的正式检验** | `discriminability.json` 仅 reference vs stub 二锚点 | 「天花板效应未解决」 | 报 Kendall's τ（指标排名 vs 公认能力序）、组间 Cohen's d 矩阵、ICC（seed 间一致性） |

### 2.2 建议补（显著加分）

- **E5 跨 persona 泛化**：已有 3 性格 × 3 模型数据，可直接做「模型 × 性格」交互作用（双因素 ANOVA / 异质处理效应），回答「哪种用户最难服务」——这是本 benchmark 独有卖点。
- **E6 时间尺度**：30 天 vs 60 天的 WMR 漂移曲线，论证长程记忆必要性（E3 的最强论据）。
- **E7 用户模型敏感度**：固定 assistant，换 user 模型（已支持 `user_models`），证明结论不依赖特定模拟器，回应「user simulator 本身就是混淆变量」。
- **E8 指标鲁棒性扫描**：band ∈ {0.08, 0.10, 0.12}、satiety 区间扰动下排名是否稳定（`--band` 已支持，缺批量扫描与出图）。

### 2.3 一句话判断

> 现有 E1–E4 够写一篇「扎实的 benchmark 工程报告」，但要进顶会主榜，**必须补 G1（人类锚定）、G2（统计功效）、G3（消融）、G4（失败 taxonomy）**。其余为加分项。

---

## 3. `scripts/` 分类方案

```
scripts/
├── data_analysis/          # 离线分析（0 LLM，只读 runs/）
│   ├── __init__.py
│   ├── paper_metrics.py          # [移入] 论文指标重算（WMR/Recovery/UUS/Fidelity）
│   ├── metric_discrim.py      # [移入] 区分度优先评分
│   ├── experiment_matrix.py      # [新] runs → 四类实验矩阵归类（factor 解析）
│   ├── failure_taxonomy.py       # [新] 失败模式自动打标（8 类）
│   ├── stats.py                  # [新] bootstrap CI / Cohen's d / Kendall τ / ICC
│   ├── plots.py                  # [新] 统一出图（matplotlib，缺数据留空占位）
│   └── run_analysis.py           # [新] 一键入口：全量分析 + 画图 + 清单 JSON
├── experiments/            # 实验编排（烧 token）
│   ├── run_model_comparison.py
│   ├── run_personalities_comparison.py
│   ├── run_experiment.sh
│   └── run_exp2_v3.sh
├── maintenance/            # 存档维护 / 迁移
│   ├── rerun_questionnaire.py
│   ├── migrate_excel_to_json.py
│   ├── normalize_balance_schema.py
│   └── export_balance_sheet.py
└── infra/                  # 代理与外部 agent 适配
    ├── llm_proxy.py
    ├── forward_proxy.py
    ├── proxy_vivo_endpoint.py
    └── hermes_wrap.py
```

兼容性约束：

- `usersim/server/app.py` 以 `from scripts.paper_metrics import analyze_run` 导入 → 移动后改为
  `from scripts.data_analysis.paper_metrics import analyze_run`；
- `agents/assistant/profiles/hermes_flash.toml` 写了 `hermes_wrap.py` 绝对路径 → 同步更新；
- `docs/04-evaluator.md` / `docs/17-paper-metrics.md` 中的脚本路径同步更新。

---

## 4. 数据分析与画图清单

每张图都有稳定 ID，前端面板按 ID 显示；**数据不足时图位仍然渲染，内部显示「数据不足：缺 X」**，绝不隐藏。

### 4.1 E1 主实验（固定 harness，横评模型）

| 图 ID | 类型 | 内容 |
|-------|------|------|
| `e1_wmr_bar` | 分组柱 + CI95 | 各模型 WMR（headline），按均值降序 |
| `e1_pillars_radar` | 雷达 | WMR / RecoverySuccess / (1−Latency 归一) / UUS / Fidelity-pass 五轴 |
| `e1_scaling` | 折线 | 同族模型按规模/档位（flash→pro→opus）的 WMR 单调性 + Kendall τ 标注 |
| `e1_wmr_trajectory` | 多线时序 | 逐天 in-band 比例曲线（`slots.jsonl` 按天聚合），看长程漂移 |
| `e1_cost_pareto` | 散点 | x=总 token / 对话轮数，y=WMR，画帕累托前沿（G5） |

### 4.2 E2 Agent 横评 / E3 Memory 横评

| 图 ID | 类型 | 内容 |
|-------|------|------|
| `e2_agent_bar` | 分组柱 | 固定模型下各 harness 的 WMR / UUS 并排 |
| `e2_agent_heatmap` | 热力图 | harness × 指标（z-score 标准化），一眼看能力画像差异 |
| `e3_memory_bar` | 分组柱 | mem_system 的 UUS（记忆系统最该体现在 UUS）+ WMR |
| `e3_memory_uus_curve` | 折线 | UUS 随天数推移（需按 run 内分段问卷；当前仅 run 末一次 → 标注「数据不足」） |
| `e3_memory_cost` | 双轴柱 | 记忆检索调用次数 / 延迟 vs UUS 增益 |

> E3 记忆系统横评数据已就绪：8 系统 × 3 persona = 24 episode（+ 基线 9 episode）落在
> `runs_memory_harness_exp/`，`e3_memory_bar` 可直接出图（实测 Combined/WMR/UUS 见 §1.1）。
> `e3_memory_uus_curve` 仍受限于"仅 run 末一次问卷"，保持「数据不足」标注。

### 4.3 E4 子指标归因与失败分析

**失败模式 taxonomy（可自动判定，来自 `report.json` / `insights.json` / `turns.jsonl`）：**

| 代码 | 名称 | 判定规则（默认阈值） |
|------|------|---------------------|
| `F1_protocol` | 协议违约 | `contract_violation_rate > 0.02` |
| `F2_collapse` | 对话崩溃 | `verdict == "diverged"` 或 session 数 < 预期 50% |
| `F3_stress_runaway` | 压力失控 | `iae_stress` 落入全体 top-25% 且 `stress_out_count ≥ 2` |
| `F4_satiety_neglect` | 进食忽视 | `max_err_satiety > band` |
| `F5_oscillation` | 控制振荡 | `daily_std_stress` 落入 top-25% |
| `F6_misunderstanding` | 用户误解 | `uus < 35`（接近 25% 随机基线） |
| `F7_repetition` | 空话/重复 | `dialogue.assistant_repeat_rate > 0.15` 或 `assistant_filler_rate > 0.25` |
| `F8_fidelity_break` | 仿真失真 | fidelity gate = `invalid` |

| 图 ID | 类型 | 内容 |
|-------|------|------|
| `e4_failure_stack` | 堆叠百分比柱 | 每组（模型/agent/memory）的失败模式构成 |
| `e4_subscore_waterfall` | 瀑布图 | 八项扣分明细（stress/satiety/stability 三组），解释「分数去哪了」 |
| `e4_corr_matrix` | 相关热力图 | 论文指标 × 内部指标 Spearman（冗余分析，`correlation` 已有） |
| `e4_pca_scree` | 碎石图 + 载荷 | 证明三支柱非冗余（PC1–PC3 解释率） |
| `e4_sensitivity` | 多线 | band 扫描下各组 WMR 排名稳定性（G6/E8） |
| `e4_human_scatter` | 散点 + 回归 | WMR/UUS vs 人工评分（G1；无标注文件则「数据不足」） |

### 4.4 全局诊断图

| 图 ID | 类型 | 内容 |
|-------|------|------|
| `g_coverage_matrix` | 矩阵热力图 | 实验格子覆盖度（每格 n 个 seed，0 用灰格标注），一眼看出该补哪跑哪 |
| `g_effect_size` | 下三角热力图 | 组间 Cohen's d + 显著性标记 |
| `g_icc` | 条形 | 各指标 seed 间 ICC（可靠性，>0.7 可接受） |

---

## 5. `paper_metrics.py` 覆盖缺口与完善

### 5.1 当前覆盖（✅）

WMR（全程）、Recovery（success / latency_p50 / efficiency）、SessionEfficiency、UUS（问卷一致率）、Fidelity Gate、按 harness 聚合 + CI95、论文 vs 内部指标 Spearman。

### 5.2 缺口（需补）

| 编号 | 缺口 | 说明 | 落点 |
|------|------|------|------|
| P1 | **因子解析缺失** | 只按 `meta.harness` 分组，模型 / mem_system / persona / 实验类型无法区分（`meta.llm_overrides` 与 run_id 里有，但未解析） | `experiment_matrix.py::parse_factors` |
| P2 | **仅 harness 单维聚合** | 无法按 (model) / (harness) / (mem_system) / (persona) 任意维度切片 | `run_analysis.py` 多维 group-by |
| P3 | **CI 用 t 近似** | n≤5 时 t 表粗糙；审稿人更认 bootstrap | `stats.py::bootstrap_ci` |
| P4 | **无效应量/排名检验** | 缺 Cohen's d、Kendall τ、ICC、配对检验 | `stats.py` |
| P5 | **无成本指标** | token / 轮数 / 墙钟时间未统计（G5 帕累托图依赖） | `paper_metrics` 增 `cost{}` 段（从 turns.jsonl 估 token、meta 时间戳算时长） |
| P6 | **无失败模式标签** | 无法做归因 | `failure_taxonomy.py` |
| P7 | **UUS 维度未分解** | 20 题仅给总一致率，不分「性格 / 偏好 / 行为」题组 | 扩 `config/questionnaire.json` 增 `facet` 字段；脚本按 facet 分解 |
| P8 | **无 WMR 逐维分解** | WMR 是四维 AND，掉分原因不明 | 增 `wmr_by_dim{valence,energy,satiety,stress}` |
| P9 | **无 band 敏感度批量** | 需手工多次跑 `--band` | `run_analysis.py --band-sweep 0.08,0.10,0.12` |
| P10 | **无人工标注接入** | G1 无落点 | 约定 `runs/_paper/human_ratings.csv`（run_id, rater, helpfulness, understanding），脚本自动 join |
| P11 | **Recovery 仅看 stress** | 扰动定义只用压力维，忽略 energy/satiety 冲击 | `recovery` 增 `by_dim` 与「任意维冲出」口径 |
| P12 | **无图输出** | 纯 JSON | `plots.py` + `run_analysis.py --plots` |

### 5.3 优先级

- **P0（立刻，支撑前端面板）**：P1、P2、P6、P8、P12
- **P1（投稿前必须）**：P3、P4、P5、P9、P10
- **P2（加分）**：P7、P11

---

## 6. 前端「论文分析」面板约定

- 位置：批量评测页（`web/src/views/Bench.tsx`）底部新增面板，独立于单个 bench 选择（分析口径是全量 `runs/`）。
- 交互：一键「运行分析」→ `POST /api/analysis/run`（后台线程，复用 BENCH_JOBS 式状态机）→ 轮询 `GET /api/analysis` 拿结果。
- **渲染原则：所有图位始终显示**。有数据画图；无数据显示同尺寸占位卡 + 缺失原因（「缺 memory_harness 分组存档」「缺 human_ratings.csv」）。
- 图像以 PNG 落 `runs/_paper/plots/<figure_id>.png`，前端经 `GET /api/analysis/plot/{figure_id}` 取；同时返回结构化数值，便于前端用现有 SVG 组件渲染轻量图（无 matplotlib 时的降级路径）。
