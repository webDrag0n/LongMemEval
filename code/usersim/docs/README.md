# UserSim 文档

UserSim 通过纯规则世界、模拟用户和可插拔助手，评测长期智能体的两个互补结果：

- **WMR（Well-being Maintenance Rate）**：行动是否让用户持续处于良好状态，是 benchmark 对 `Satisfied` 的操作化定义；
- **UUS（User Understanding Score）**：助手是否形成准确、当前有效的用户理解。

本目录只保留长期有效的架构、契约和评测文档。历史方案、迁移说明、优化记录、实验报告和论文草稿不放在这里；既有实验数据仍按原位置保留。

## 常用命令

```bash
# 全部测试：0 token
pytest -q

# 一次 live 运行：消耗 LLM token
python -m usersim run --days 30

# 批量比较
python -m usersim bench --groups reference,reference_nomem \
  --seeds 1-8 --days 30 --max-episodes 16

# 离线重算已有 run
python -m usersim eval runs/<run_id>
```

依赖、前端启动和开发约定见根目录 `DEVELOPMENT.md`；协作边界见 `AGENT.md`。

## 文档结构

```text
docs/
├── README.md
├── architecture/     # 系统结构、消息契约与接入协议
├── world/            # 世界动力学、事件、人格与拟人化规则
├── agents/           # 用户与助手实现及 Harness 约定
└── evaluation/       # WMR/UUS、评估器与实验协议
```

### Architecture

| 文档 | 内容 |
|---|---|
| [overview](architecture/overview.md) | 总体架构、组件职责、数据流与依赖方向 |
| [contracts](architecture/contracts.md) | `contracts/` 中的跨组件消息与日志 schema |
| [agent-api](architecture/agent-api.md) | Agent HTTP 轮询协议、demo 与外部 agent 接入方式 |

### World

| 文档 | 内容 |
|---|---|
| [overview](world/overview.md) | 世界状态、时间模型、动力学、事件与结算 |
| [event-catalog](world/event-catalog.md) | 活动目录、地点、成本与经济系统 |
| [series-events](world/series-events.md) | 跨多日系列事件及其状态后果 |
| [anthropomorphism](world/anthropomorphism.md) | 习惯化、需求动力学、人格调节与数值来源 |
| [persona-model](world/persona-model.md) | 大五 facet、结构化喜好与画像真值 |

### Agents

| 文档 | 内容 |
|---|---|
| [user](agents/user.md) | 模拟用户的意图、表达、记忆与反馈 |
| [assistant](agents/assistant.md) | 助手 Harness、可见信息、工具与实现约定 |

### Evaluation

| 文档 | 内容 |
|---|---|
| [evaluator](evaluation/evaluator.md) | 离线评估、行为一致性与报告生成 |
| [benchmark](evaluation/benchmark.md) | 可插拔评测、配置凭证、多 seed 与已知组检查 |
| [wmr-uus](evaluation/wmr-uus.md) | WMR 与 UUS 的定义、场景、效度及记忆系统比较方式 |
| [wmr-uus.html](evaluation/wmr-uus.html) | 上述双核心设计的图文版 |

## 阅读顺序

1. 先读 [总体架构](architecture/overview.md)，理解 World、User、Assistant、Evaluator 与 Runner 的边界；
2. 再读 [数据契约](architecture/contracts.md) 和 [Agent API](architecture/agent-api.md)，确认允许交换的信息；
3. 按任务查看世界、用户或助手文档；
4. 最后读 [WMR 与 UUS](evaluation/wmr-uus.md) 和 [实验协议](evaluation/benchmark.md)，理解如何比较智能体。

## 维护约定

- 行为变化时更新对应文档与相关链接，不在 `docs/` 新增按日期或轮次命名的报告；
- 新设计必须写明目标构念、数据契约、指标与效度检查，不堆实现流水账；
- `world/` 与 `evaluator/` 保持 0 LLM，助手只能获得 `HarnessObs` 允许的信息；
- 日志采用 append-only、向后兼容的字段扩展；
- 历史结果不得因代码或指标变化而与新版结果直接比较。
