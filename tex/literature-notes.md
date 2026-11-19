# LongAgentEval：Introduction 与 Related Work 引用核查

两节合计由 16 篇不同文献增至 34 篇；下表 18 篇均已在正文实际引用。方法节另引 NEO-PI-R 手册，故全篇共 35 篇。计数按 BibTeX 键去重。

## 从原稿实际追到的引用

箭头表示左侧原文确实引用或讨论右侧工作；下表的其他条目则是按问题独立补查的相关研究。

- [LoCoMo 原文参考文献](https://arxiv.org/html/2402.17753) → [Xu 等的 Multi-Session Chat](https://aclanthology.org/2022.acl-long.356/)：较早的多会话人际对话基准；适合交代长期记忆评测的起点。
- [LongMemEval 原文及方法比较](https://arxiv.org/html/2410.10813v2) → [MemoryBank](https://arxiv.org/abs/2305.10250)：从评测回溯到记忆更新机制，而非把两者当作同类基准。
- [MemPABench 原文，相关工作](https://arxiv.org/html/2610.30485v1) → [PrefEval](https://arxiv.org/abs/2502.09597)：前者检查是否按用户期望澄清、确认或自主行动，后者检查回复是否遵循内容偏好。

## 新增文献与正文用途

| 方向 | 文献（原文） | 对应论点 |
|---|---|---|
| 记忆与画像 | [msc, 2022](https://aclanthology.org/2022.acl-long.356/) | 多会话人际对话；检索旧话轮或会话摘要能帮助模型在重逢时接续话题。 |
| 记忆与画像 | [memorybank, 2024](https://ojs.aaai.org/index.php/AAAI/article/view/29946) | 用时间和记忆强化机制更新长期记忆，说明跨会话可用的信息取决于写入和保留策略。 |
| 记忆与画像 | [memgpt, 2023](https://arxiv.org/abs/2310.08560) | 在有限上下文和外部存储之间调度信息；是被测助手可以采用的记忆机制，不是用户模拟器。 |
| 记忆与画像 | [lamp, 2024](https://aclanthology.org/2024.acl-long.399/) | 从用户历史条目中检索证据，评估个性化分类或文本生成；提供静态个性化的对照。 |
| 记忆与画像 | [prefeval, 2025](https://arxiv.org/abs/2502.09597) | 同时设置显式和隐式偏好；通过生成和选择任务考查能否在较长上下文后仍遵守偏好。 |
| 记忆与画像 | [personamem, 2025](https://arxiv.org/abs/2504.14225) | 历史中的用户画像会更新，模型要选出适合当前画像的答复；区别于只记住最早陈述。 |
| 工具与长期任务 | [appworld, 2024](https://aclanthology.org/2024.acl-long.850/) | 用程序检查应用数据库的目标变更和意外副作用，允许不同操作序列实现同一任务。 |
| 工具与长期任务 | [toolsandbox, 2025](https://aclanthology.org/2025.findings-naacl.65/) | 对有依赖的工具调用检查中间和最终里程碑；直接说明过程评分已有先例。 |
| 工具与长期任务 | [pausebench, 2026](https://arxiv.org/abs/2607.27354) | 对开放式服务管理和约束明确的任务采用不同验证方式，区分服务资源状态与用户自身状态。 |
| 工具与长期任务 | [pibench, 2026](https://arxiv.org/abs/2605.14678) | 跨任务保留隐含意图与依赖，分别考查提前发现需求和完成任务。 |
| 工具与长期任务 | [vibelife, 2026](https://arxiv.org/abs/2608.10875) | 模拟时钟独立推进；检查跨周行动时机、结果和约束遵守情况。是持续世界与日志评分的近邻。 |
| 工具与长期任务 | [optionworld, 2026](https://arxiv.org/abs/2610.28491) | 沿多日任务检查信息是否取得、是否把握行动机会及是否按时完成。是行动失败诊断的近邻。 |
| 用户模拟 | [agenda, 2007](https://aclanthology.org/N07-2038/) | 用目标和待完成的对话动作约束下一步用户行为，作为结构化用户模拟的早期参照。 |
| 用户模拟 | [esconv, 2021](https://aclanthology.org/2021.acl-long.269/) | 在人与人支持对话中标注支持策略，区分回复使用了什么策略与后续发生了什么。 |
| 用户模拟 | [lifeside, 2026](https://arxiv.org/abs/2606.04660) | 分开模拟未说出的想法和可见表达，以跨会话任务测试用户理解、隐私及情感陪伴。 |
| 评分与理论 | [recsim, 2019](https://arxiv.org/abs/1909.04847) | 推荐动作可影响模拟用户的隐状态和后续选择；提醒读者，动作改变用户这一思想已有先例。 |
| 评分与理论 | [rankin, 2009](https://doi.org/10.1016/j.nlm.2008.09.012) | 界定重复刺激下的习惯化现象；仅作为建模动机，不为本文活动的衰减幅度提供经验依据。 |
| 评分与理论 | [paradise, 1997](https://aclanthology.org/P97-1035/) | 把任务成功和对话成本与人类报告的满意度联系起来，说明测量人类满意度需要独立的效标。 |

## 最接近的工作：如何表述差异

- [AMemGym](https://arxiv.org/abs/2603.01966) 中助手参与生成自己的交互史，但用于出题的用户状态演化轨迹预先定义。[LongMemEval-V2](https://arxiv.org/abs/2605.12493) 则考查对网页环境和工作流的经验，不能简单归到用户偏好回忆。
- [LifeSim](https://aclanthology.org/2026.findings-acl.1022/) 已将意图放在有物理情境的生活轨迹中，并评估显式和隐式意图的完成及画像恢复。[VitaBench 2.0](https://arxiv.org/abs/2605.27141) 也已跨任务检验对碎片化偏好的积累和使用。区别应落到实际评分对象。
- [VibeLifeBench](https://arxiv.org/abs/2608.10875) 和 [OptionWorld](https://arxiv.org/abs/2610.28491) 已检查跨天行动、时机和失败原因。因此本文不主张首创跨日模拟、日志评分或失败追溯。具体增量是把预订执行、逐时段用户状态、轨迹评分及独立画像问卷放入同一条可复算记录。
- 在 LongAgentEval 中，WMR 度量规则世界给定阈值下的状态维持；UUS 度量答题一致率，需与无对话先验对照。二者都没有经真人满意度或福祉校准。

