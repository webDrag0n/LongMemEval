# 01 · 世界模拟器

> ⚠️ 注：replay 模式已于 R4 下线（已知组效度检验 known-groups validity 迁移至 live 对照组 reference vs reference_nomem），文中 replay/脚本三档内容为历史记录。

World 是 UserSim 的纯规则核心：0 次 LLM 调用，不 import agents / evaluator / llm。同一 seed 在规则回放模式下产出完全相同的轨迹。

---

## 状态向量

```text
x = [valence, energy, satiety, stress] ∈ [0, 1]⁴
```

| 维度 | 含义 | 设定点 r | 容差带半宽 |
| --- | --- | --- | --- |
| valence | 心情愉悦度 | config 可调 | config 可调 |
| energy | 精力/活力 | config 可调 | config 可调 |
| satiety | 饱腹感 | config 可调 | config 可调 |
| stress | 压力（越低越好） | config 可调 | config 可调 |

设定点 `r` 与容差带半宽在 `config/system.toml [state]` 中配置。

---

## 双层时钟

- **外层 slot 时钟**：一天 `[clock].slots_per_day` 个时段（默认 4：上午/下午/晚上/深夜），世界按 slot 推进，事件之间"快进"，不存在全局连续 tick。
- **内层 turn 时钟**：session 开启期间按 turn 步进；session 关闭后回到外层。
- `t_logical = day * slots_per_day + slot` 是全系统唯一排序键；turn 用 `(session_id, turn_id)` 定位。

---

## 天气系统

5 种天气状态：晴 / 多云 / 阴 / 小雨 / 暴雨。每天（slot 0）根据马尔可夫转移矩阵转移一次：

```text
      晴    多云   阴    小雨   暴雨
晴  [ 0.6   0.3   0.07  0.03   0    ]
多云[ 0.3   0.4   0.2   0.1    0    ]
阴  [ 0.1   0.25  0.35  0.25  0.05  ]
小雨[ 0.05  0.1   0.3   0.4   0.15  ]
暴雨[ 0     0.05  0.15  0.4   0.4   ]
```

天气影响心情（valence 基线偏移）和户外事件效果（暴雨使户外恢复事件效果减半）。

---

## 需求动力学

4 个需求持续累积，由生物钟调制。需求 urges 经 `plan_slot` 请求流向用户侧，但 live 模式下意图由用户侧 LLM 生成（数值不进 prompt，状态-表达解耦；见 docs/02-user-agent.md）；replay 脚本用户仍直接由 urges 驱动。

### 四个需求与驱动力公式

| 需求 | 驱动力 u(x) | 特征 |
| --- | --- | --- |
| hunger | `[(1 - satiety) / 0.6]^1.5` | 低饱腹时加速增长 |
| social | `social_level²` | 平方增长，积累慢但后劲足 |
| stimulation | `1 - (2 * stim_level - 1)²` | 倒 U 曲线：中等水平最强 |
| achievement | `achieve_level^2.5` | 临近截止时陡增 |

### 生物钟调制规则

| 时段 | 调制规则 |
| --- | --- |
| slot 1（下午，饭点） | hunger 驱动力 × 生物钟因子（约 1.5） |
| slot 3（深夜） | 疲劳驱动力上升，sleep 意图优先 |
| 工作日 vs 周末 | 不同的需求基线 |

---

## 习惯化曲线

重复执行同类事件，效果递减；间隔足够长后恢复。实现在 `balance-sheet/UserSim数值配表.xlsx` 的习惯化曲线 sheet，可在 Web 配表编辑器中实时修改并预览函数曲线。

venue 餐厅（`config/balance/venues.json` 的具体场所，见 docs/08-event-catalog.md）同样参与习惯化（habituation.json 有 6 条覆盖）；模板"三餐"豁免。最近一次执行的动作习惯化权重 < 0.6 时，world 产出 `satiation_note` 餍足提示（"最近总是{动作}，感觉有点腻了"）注入用户侧 context，让"腻了"可表达。

R7 起，感知通道升级为 `utility_menu`：world 对 `_last_done` 里每个活动算当前 hab_weight 并翻译成语义档位（≥0.85 还很新鲜 / 0.6~0.85 吸引力降了 / 0.35~0.6 效果明显打折 / <0.35 腻了基本没用，权重升序排列），外加"还没试过的"候选清单（规范动作键，上限 8 个）。与效果裁决同一数据源、同一公式——用户感知到的边际效用与世界实际施加的衰减一致，用户据此在规划时权衡各事件实际 utility、在反馈时拒绝重复安排。

---

## 每个 Slot 的结算顺序

顺序即语义，不可随意调换：

```text
1. 天气转移（每天 slot 0 执行一次）
2. 经济结算：按实际工作事件发收入，在事件起始 slot 扣成本；允许余额为负
3. 自然漂移
      - satiety 衰减
      - 工作事件消耗 energy、增加 stress；非工作时段按作息恢复
      - 自然休息的 stress 恢复速率受 reversion_mult 调节
4. 事件效果：只结算 status=booked 的活跃事件，习惯化与偏好修正同步应用
5. 心情耦合：valence 向由 energy、satiety、stress 决定的准稳态漂移
6. 限幅 [0, 1]；负债继续产生 stress，写入轨迹日志
```

所有系数集中在 `config/system.toml [dynamics]`，调参只改配置。付费新事件在余额不足时被拒绝；已入队事件在结算时可以造成负债，免费事件仍可安排。

---

## 事件引擎

### 三类事件

| 类别 | 来源 | 例子 |
| --- | --- | --- |
| 模板事件 | 作息模板按周期铺底 | 工作、三餐、通勤、睡眠 |
| 扰动事件 | 每日 Bernoulli 判定（`[events].disturbance_prob_per_day`）+ 系列区间特有突发 | 临时加班、应酬、截止压缩；航班延误、客户改需求 |
| 恢复事件 | 用户新增（经助手写入日程） | 吃好吃的、短途旅行、运动 |
| 系列事件 | 跨多天剧情块（`world/series.py`） | 长途旅行、出差、宅家休假、备考冲刺 |

早睡型作息使用上午、下午两个工作 slot；夜猫子作息的工作事件后移到下午、晚上，工作收入和工作漂移跟随实际工作事件，不再只按星期和固定 slot 推断。

#### 系列区间特有突发（环境驱动）

系列事件（旅行/出差/休假/备考）携带该场景特有的突发事件池（`SERIES_TYPES[*].disturbances` + `disturbance_prob`），在物化行程单时按 rng 概率注入到区间中段。突发以 `kind="disturbance"` 身份参与动力学并触发助手介入提示。

### 事件结构与生命周期

核心字段为 `类型 / 起止时段 / 地点 / 事件目标 / 事件效果 Δx / 当前进度 / status`。`status` 默认为 `booked`，取消后为 `cancelled`；只有 `booked` 事件进入活跃事件、日程提示和世界结算，旧存档缺少该字段时按 `booked` 读取。

`cancel_event` 取消尚未结束的恢复事件，已开始的事件只停止后续效果，不回滚已结算影响。`reschedule_event` 改期尚未开始的恢复事件，并重新执行越界、过去时段和冲突校验。新增与改期都禁止把事件写入已经过去的 slot。取消和改期的结果经助手回执与 `SessionClosedNotice.outcome` 进入用户记忆。

模板三餐与睡眠的效果来自配表，工作漂移由实际工作事件驱动。餐饮场所事件活跃时，当日模板"三餐"在同 slot 的效果被抑制，标记为 `Event.replaces_meal`。

### 因果链记录

Session 内用户可新增事件，World 记录 `caused_by_session_id`。助手可见回执不包含数值 `effect`；完整效果只写入评估者日志，避免助手把真实剂量当作预订系统的公开信息。

---

## 角色卡：职业 × 性格解耦

角色卡由 seed 派生（`world/persona.py`），人格采用两层生成模型：**域基线 + 域内 facet 抖动**。其中域基线的偏移由两个**相互解耦**的维度叠加决定：

```text
域基线 = 随机基线 + 职业 bias（ARCHETYPE_BIAS）+ 性格 bias（PERSONALITIES）
```

- **职业（archetype）**：6 种（高压互联网从业者/自由插画师/备考研究生/初创创始人/倒班护士/远程程序员），决定收入档位与人群分布，bias 刻意调轻；
- **性格（personality）**：3 种独立原型，主导人格域基线与行为倾向，可与任意职业自由组合（3 × 6 = 18 种组合）。可被 `config/balance/personalities.json` 覆盖：

| 性格原型 | 大五域偏移主导 | 计划风格 | 社交回血 | 打扰容忍度 |
| --- | --- | --- | --- | --- |
| 沉稳内敛 | 神经质−14 / 尽责+12 / 外向−8 | 提前规划 | 独处 | 0.20 |
| 热情外向 | 外向+14 / 开放+10 | 随遇而安 | 找人 | 0.80 |
| 敏感焦虑 | 神经质+14 / 宜人+8 | 看心情 | 独处 | 0.25 |

计划风格 / 社交回血 / 打扰容忍度由**性格主导**（职业无关）——这让同一职业配不同性格呈现明显不同的行为模式（如同为远程程序员，三性格的神经质可差出 19/29/47）。`Persona.personality` 为冻结字段，随角色卡落盘。

## 个性化事件库

每个用户根据人格生成不同的主动事件库（17 条事件）。高开放性用户有更多新奇刺激类事件，高尽责性用户有更多成就类事件，外向性决定社交类事件的种类与数量。

---

## 多事件对话触发

早期"一个时段只发生一次 session 对话"——只有一次状态驱动求助。现在**每个正在进行的事件都能各自触发一次独立对话**（`world.current_context` → `_event_scene_prompts`）：

- 遍历当前时段每个活跃事件，按类型（出行/餐饮/游玩/会议/工作/学习/运动/娱乐/扰动）匹配场景化对话模板；
- 每个事件独立按概率（`[user_agent].scene_probs.event_scene`，默认 0.35）掷点，扰动类**必触发**；
- 命中的提示经 `EventContext.event_prompts` → `PlanSlotRequest.event_prompts` 传到用户 agent，各转成一个独立 session 意图。

例如同一时段"去餐厅吃饭 + 晚上看演出 + 暴雨受阻"会各自引出"订位/推荐菜"、"周边攻略"、"调整安排"三次对话。模板作息与系列被动内容（餐宿/后效）不重复打扰，但保留"交通→出行导航"这一合理求助点。

---

## 种子流派生

一个 `run.seed` 派生若干独立子流，保证"增减一类随机性不打乱其他流"：

```text
seed ─┬─ persona_stream      角色卡
      ├─ schedule_stream     日程模板填充
      ├─ disturbance_stream  泊松扰动到达与类型
      └─ noise_stream        动力学小噪声（可选，默认关）
```

实现：`numpy.random.SeedSequence(seed).spawn(n)`。

---

## 快照与向后兼容

结算日志格式遵循只加不删原则：

```json
{
  "t_logical": 7,
  "active_event_ids": ["e1", "e3"],
  "natural_drift": { "satiety": -0.04, "energy": -0.06 },
  "event_effects": { "stress": 0.12 },
  "control_effects": { "energy": 0.08, "valence": 0.05 },
  "x_before": [0.55, 0.40, 0.30, 0.65],
  "x_after": [0.58, 0.42, 0.26, 0.77]
}
```

老存档字段缺失时前端回退显示，不报错。新增字段不破坏离线 eval。

---

## 子模块

```text
world/
  clock.py       双层时钟
  persona.py     角色卡生成器（seed → 大五 30 facet / 喜好 / 作息 / x0）
  events.py      事件引擎（模板 / 扰动 / 恢复，合法性校验）
  dynamics.py    状态动力学（差分方程 + 事件效果 + 习惯化 + 限幅）
  settlement.py  时段结算（合成一次状态推进，写日志）
  streams.py     种子流派生（numpy SeedSequence）
  felt.py        felt_state 翻译器（数值 → 语义摘要，分档词典）
  world.py       World 门面（对外只暴露 step_slot() / current_context()）
```

---

## 实现备注

- 三档回放（seed=42，30 天）判定：good → converged（e_ss=0.025，t_s=0.75d）/ mid → oscillating（M_p=0.30）/ poor → diverged（e_ss=0.31），见 `tests/test_evaluator.py` 集成测试。
- 脚本助手"预判边际"参数：优秀助手 K=0.85 / margin=0.6，贴近带边时温和干预。
- 天气系统、需求动力学、个性化事件库在第七轮 Phase 1 实现，由 `usersim/world/` 各子模块承载。
