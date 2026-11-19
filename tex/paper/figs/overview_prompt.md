# LongAgentEval 主图绘图提示词

绘制用于英文 CVPR 论文的跨双栏科学总览图。研究问题是长期助手能否理解用户，并把对用户的理解落实为适当行动。全图按读者的三个问题组织：传统协议能观察什么，本方法如何追踪同一用户与助手，既有数据实际揭示了什么。以三个面板区分协议示意、机制示意和实测观察。所有面板文字使用英语。

## 画布与视觉层级

以 178 mm 宽的双栏印刷尺寸设计，横向画布宽高比约 2.4:1。白底、深蓝灰文字，蓝色代表助手和回答预测，青绿色代表用户和持续世界，赭黄色代表活动执行。背景与网格淡化。将左右面板分别留约 22% 与 31%，中央留约 47%。面板标题左对齐，正文标签最终印刷约 7–9 pt。用箭头方向、清晰动词和框形保证灰度打印可读。避免插画人物、装饰性图标、投影、三维效果和虚构示例照片。

## (a) Prior evaluations

从上到下画两个小协议。第一行标 History-based tests，输入 Past sessions，输出 Predicted answer；第二行标 Task-level tests，输入 User request，工具执行后输出 Task outcome。均表示典型观察窗口。底部留一个跨面板问题：How does the action affect later sessions? 不将所有相关工作概括为静态或单轮，也不画贬低已有方法的叉号。

## (b) Observe the user, act, follow the outcome

画一个四节点闭环。左上 Simulated user，用 Felt state + persona 和 Decides whether to seek help 标明观察与自主求助。右上 Tested assistant，输入包括 Dialogue + history，内部标注 Model, memory, tools。用户发送请求，助手可回复并发出工具调用。右下先检查日程和预算，成功安排的活动在到期时执行。左下 Persistent world，保留状态，受 Drift, external events, activity effects 共同影响。由世界回到用户的边仅传递文本感受。用户未开启对话时世界仍推进。用小字标明 30 simulated days、120 slots 与 Offline scoring from logs。优先让跨会话闭环一眼可见，细节可在图注展开。不要画成对话承诺直接改变状态、工具调用成功等于真实用户满意，或助手可以读取评估器真值。

## (c) What the archive reveals

上半栏标题 Predicting user answers。显示模型批次 27 次有完整问卷的运行，540 个答案对。画从同一零点开始的三条水平条，直接标数字：Assistant 47.6%；Always A 58.0%；Item prior 60.7%。解释星号：Estimated separately for each item on the other two personas. 三行使用同一比例尺；助手用蓝色，两种无对话对照用灰色。全部来自现有问卷。不可绘制误差线、显著性、效率增益或对真实用户的泛化。

下半栏标题 Following a tool action。以两步真实事件带呈现：Slot 6: dinner scheduled for slot 10；Slot 10: event R0006 active, satiety 0.626 → 0.748。图注说明这是同一 steady-persona 运行中的一个经挑选的实例，饱腹感净变化包含该时隙全部因素。若版面允许，在图注补一句同次运行较早的午餐承诺对应 workout 回执 R0001。区分午餐承诺和后续晚餐事件；不要把前一笔错误订单画成后者的执行回执。问卷正确率和个案来自不同分析层级，不要连接因果箭头。

## 交付检查

文字、箭头、数据条保持矢量可编辑。以真实数据脚本生成有数值的元素，输出 PDF 和 SVG。将成图缩到论文双栏宽度，检查每处文字、箭头和数字；最终让读者能回答：助手知道什么、实际安排了什么、世界日志能独立确认什么。机制或实测结果不得混用。
