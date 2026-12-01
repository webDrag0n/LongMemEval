# LongAgentEval 主图绘图要求

绘制用于英文 CVPR 论文的跨双栏科学总览图。研究问题是长期助手能否理解用户，并把对用户的理解落实为适当行动。全图按读者的三个问题组织：既有协议能观察什么，本方法如何追踪同一用户与助手，真实运行中的 WMR 如何随 persona 改变。三个面板分别表示协议、机制和实测结果。所有面板文字使用英语。

## 画布与视觉层级

以 178 mm 宽的双栏印刷尺寸设计，白底、深蓝灰文字。蓝色代表助手和行动，青绿色代表用户和持续世界，赭黄色代表活动执行。背景与网格淡化，避免人物插画、装饰性图标、投影和三维效果。文字在最终印刷尺寸下约 7–9 pt，箭头与框形须保证灰度打印可读。

颜色、角色和状态区间遵循 `tex/palette.py` 与 `tex/PALETTE.md`。机制和实测数据必须清楚分开。

## (a) Prior evaluations

画两个简短协议：

1. History-based tests：Past sessions → Predicted answer；
2. Task-level tests：User request → Tool execution → Task outcome。

表示典型观察窗口，并在底部提出问题：How does the action affect later sessions? 不把其他工作笼统画成静态或单轮，也不画贬低既有方法的叉号。

## (b) Observe the user, act, follow the outcome

画用户、助手、执行和世界之间的闭环：

- Simulated user：接收 Felt state + persona，自主决定是否求助；
- Tested assistant：接收 Dialogue + history，内部包含 Model, memory, tools，可回复并调用工具；
- Execution：检查日程与预算，成功安排在到期时执行；
- Persistent world：状态受 Drift、external events 和 activity effects 影响，跨 session 保留并反馈文本感受。

标明 30 simulated days、120 slots、Offline scoring from logs。用户未开启对话时世界仍推进。不要画成口头承诺直接改变状态、工具调用成功等于真实用户满意，或助手能读取评估器真值。

## (c) WMR of one assistant under three personas

显示 gpt-5.4-nano 在 steady、outgoing、anxious 三种 persona 下的 WMR。用户模型与 seed 固定，数值由 `make_overview.py` 从对应归档 `slots.jsonl` 和冻结 WMR 口径计算。

图中需明确：

- WMR 衡量状态维持，UUS 衡量 persona-question accuracy；
- 每个 persona 的数值来自对应真实 run；
- 该面板用于展示同一助手在不同用户条件下的轨迹差异，不表示模型排行榜、统计显著性或记忆系统增益；
- 不绘制旧的问卷百分比、Always A、Item prior 或误差线。

图注与面板文字不得把机制示意和实测结果混为同一层，也不得把单个 episode 推广为真实人类结论。

## 交付检查

- 文字、箭头和数据元素保持矢量可编辑，输出 PDF 与 SVG；
- 数值元素由脚本生成，不手写过期结果；
- 缩到论文双栏宽度后检查文字、箭头、颜色和数字；
- 读者应能回答：助手观察到什么、执行了什么、世界如何记录后果，以及 WMR 与 UUS 分别衡量什么。
