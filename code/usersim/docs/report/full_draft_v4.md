# full\_draft\_v4

# UserSim: Efficient Lifelong Assistant Agent Benchmark Via Rule\-Based World Model and Control Theory Inspired Metrics\.



keywords: LLM, long\-term evaluation, user simulation, rule\-based simulation, human proxy, entropy, control theory

针对长程、针对日常生活assistant，相对general范围

## 核心思路

我们希望从仿真的多轮对话中评测个人智能体实际使用中是否能够实际又快又好地解决用户的问题。

传统数据集方式难以确保真实的原因是：用户的反应是固定的数据集序列，这就意味着用户潜在的心情、精力等状态也是恒定的不受智能体影响。

例如即使智能体回复不符合用户喜好，也只会体现为单一问题回答质量低，但是不会造成持续影响，到下一个问题时用户不会生气也不会难过而是继续念剧本。这本质上依然是在进行单轮的评测，只是重复多次且智能体可以将记忆保留，这样的评测方式可以评测记忆的知识记录和召回能力，但是因为用户没有长程的累积状态，无法衡量智能体面对实际用户时用户的不满能否被及时解决，而基于用户状态模拟的交互式仿真则完善了这一点，该仿真生产轨迹后不仅可以用于评测，还可以用轨迹数据继续做模型训练，学到如何避免长期累积负面状态。

## Introduction

个人智能体需要在持续使用中理解用户，并将积累的认识转化为有效的建议与行动。记住用户偏好只是其中一个环节：助手还需要结合用户当前的精力、情绪和日程约束选择合适的安排，并根据此前行动的结果调整后续决策。因此，个人智能体的评测需要超越孤立回答或单次任务结果，考察一个包含模型、记忆与工具执行机制的完整系统，能否随着持续交互更好地理解用户，并持续提供有效帮助。

现有评测从长期记忆和动态交互两个方向推进了这一目标。[LoCoMo](https://aclanthology.org/2024.acl-long.747/) \[7\] 与 [LongMemEval](https://arxiv.org/abs/2410.10813) \[8\] 考察智能体能否从多会话历史中提取、更新和推理用户信息；[τ\-bench](https://arxiv.org/abs/2406.12045) \[1\]、[τ²\-bench](https://arxiv.org/abs/2506.07982) \[2\] 和 [UserBench](https://arxiv.org/abs/2507.22034) \[3\] 则通过模拟用户与可执行环境，评测需求澄清、偏好发现和任务协作。然而，要判断智能体在持续使用中是否有效，还需要将这些能力与行动的长期后果联系起来：当前决策应当能够改变用户后续的状态、需求和互动条件。

固定轨迹评测难以直接检验这种联系。即使数据包含跨会话的状态变化，后续用户消息也不会随当前被测智能体的实际行为而改变，不同策略因而可能被置于相同的预设未来。交互式模拟恢复了动态反馈，但其长期评价还需要明确反馈对应的状态变化及持续时间。例如，某项恢复活动在首次安排时可能有效，反复推荐后却因习惯化而收益下降；一次不合适的安排也可能使疲劳或压力延续到后续会话。评测若不保留这些后果，就难以区分单次合理建议与长期有效策略。

![image\.png](图片和附件/image%201.png)

近期研究已开始将用户内部状态和交互体验纳入评价。[EmoHarbor](https://aclanthology.org/2026.acl-long.53/) \[4\] 从模拟用户的内部过程出发评价个性化情感支持；[τ\-Emotion\-Bench](https://arxiv.org/html/2610.19560v1) \[5\] 允许用户因累积不满而退出交互；[ES\-MemEval](https://arxiv.org/abs/2602.01885) \[6\] 利用包含演变用户状态的多会话数据评测长期记忆。在这些工作的基础上，本文关注一个具体问题：如何将持续的用户状态、自然语言求助和可执行行动连接起来，使智能体行为的跨会话后果能够被追踪、比较和复核？

为此，我们提出 **UserSim**，一个面向个人智能体的持续交互仿真评测框架。UserSim 由规则世界、语言模型驱动的模拟用户、被测智能体和规则评估器构成。规则世界维护心情、精力、饱腹感和压力四类状态，通过时间推进、日常作息、外部事件与活动执行更新状态，并据此产生动态需求。活动效果受到人格、偏好与习惯化影响，使同一安排在不同用户或不同时间具有不同收益。该设计借鉴稳态调节的思想 \[9\]，将持续帮助用户建模为在时间、预算和日程约束下改善其状态的序贯决策问题。默认评测覆盖 30 个模拟日、每日 4 个时段；单次会话最多 20 轮，而用户状态、活动历史和智能体记忆跨会话保留。

UserSim 在规则层与语言模型层之间明确划分职责。规则层维护状态与需求，模拟用户接收语义化的感受摘要，自行决定是否求助、选择意图类型并组织表达。被测智能体根据用户发言、交互历史和工具结果理解需求，随后提出并执行活动安排。活动可行性及其状态效果由世界规则结算，成为后续互动的条件。当前框架中的数值状态主要通过活动、时间和事件演化，对话中的接受、拒绝及情绪反馈由模拟用户生成。因此，本文研究的长期效果主要体现为智能体安排对持续用户状态的累积影响。

我们同时评价行动结果与用户理解过程。接口要求智能体在回复之外提交结构化的状态和画像估计，评估器据此计算估计误差及其随时间的变化，并从状态轨迹计算偏离程度、恢复情况和稳态带内驻留时间。其中，稳态带表示预先规定的可接受状态范围。当前主分汇总终段状态偏离、稳态带驻留比与画像覆盖率，画像准确性、日程可行性和交互效率另行报告，分别用于诊断理解、执行与成本。所有指标均可从日志确定性计算，无需语言模型裁判。这些评价刻画的是给定仿真设定下的表现；状态维持指标与真实主观满意度的对应关系尚需真人数据校准。

本文贡献包括以下三个方面：

- **面向完整个人智能体的持续评测环境。** 将规则维护的状态与需求、自然语言互动和可执行活动连接起来，保留跨会话行动后果，世界不断对用户施加影响，助手再帮助用户恢复。支持比较不同模型、记忆和工具执行配置。

- **基于用户长期状态累积的评价机制。** 评估用户各状态在稳定区间内保持时长，以及超出稳定区间后的恢复速度，此外引入用户理解指标在实验结束时检查智能体对用户的理解，世界状态更新和指标计算均不调用语言模型。

- **可扩展的接入与数据生成框架。** 提供统一接口和配套接入说明，支持大部分主流个人智能体便捷接入，通过参数化画像、日程与扰动生成不同情境，支持多种子评测、带状态记录的交互数据合成和离线结果复核。

## Related Work

### 2\.1\. Long\-Term Memory and User Modeling

长期记忆基准研究智能体能否利用跨会话信息支持个性化服务。[LoCoMo](https://aclanthology.org/2024.acl-long.747/) \[7\] 基于人物设定和时间事件构建长程对话，通过问答、事件总结与对话生成评测记忆能力。[LongMemEval](https://arxiv.org/abs/2410.10813) \[8\] 覆盖信息提取、多会话推理、时间推理、知识更新和适当弃答。[ES\-MemEval](https://arxiv.org/abs/2602.01885) \[6\] 将评价扩展到长期情感支持，关注隐含披露、信息冲突与演变用户状态。

上述工作检验了智能体对既有历史的理解与利用。UserSim 进一步考察这种理解如何影响后续决策：不同判断产生不同活动安排，活动执行改变用户状态，并影响未来需求。因此，我们同时记录状态与画像估计误差、活动执行结果和后续状态轨迹，将信息记忆、用户理解与行动效果联系起来。被测对象也包含智能体自身的记忆机制，以支持完整系统比较和记忆消融分析。

### 2\.2\. Interactive Evaluation of Task\-Oriented Agents

交互式基准将评价范围扩展到用户、智能体和环境之间的任务过程。[τ\-bench](https://arxiv.org/abs/2406.12045) \[1\] 使用语言模型模拟用户，通过业务规则和工具接口约束交互，并比较最终数据库状态与目标状态判断任务完成情况。[τ²\-bench](https://arxiv.org/abs/2506.07982) \[2\] 允许用户与智能体共同操作共享环境，考察双方协调与执行能力。[UserBench](https://arxiv.org/html/2507.22034v1) \[3\] 通过逐步披露隐含偏好，评测智能体能否主动澄清需求并选择符合用户意图的方案。

UserSim 延续这一交互闭环，并将状态连续性延伸到多次会话。会话结束后，用户状态、既有日程和活动历史继续影响后续需求，活动收益也随状态与习惯化程度变化。因而，评测关注智能体能否将对用户的认识用于一系列相互关联的安排，并持续改善用户状态。交互轮数与运行耗时作为辅助统计，核心结果由状态轨迹及用户建模指标刻画。

### 2\.3\. Generative User Simulation and Emotional Interaction

生成式模拟为自然、多样的交互提供了基础。[Generative Agents](https://arxiv.org/abs/2304.03442) \[10\] 结合记忆、反思和规划，在交互沙盒中生成个体活动与社会行为。[EmoHarbor](https://aclanthology.org/2026.acl-long.53/) \[4\] 通过多个专门角色模拟用户内部过程，并从用户视角评价个性化情感支持。[τ\-Emotion\-Bench](https://arxiv.org/html/2610.19560v1) \[5\] 在保持任务目标不变的条件下引入情绪差异，允许用户基于累积不满终止交互；其情绪条件在单次任务内固定，具体表达随交互历史变化。

UserSim 采用规则状态与生成式行为相结合的方式。状态和需求由规则层维护，语言模型保留是否求助、意图选择及语言表达的决策空间。规则结算使活动结果具有明确依据，但用户语言行为仍可能偏离设定。因此，框架另外检查偏好遵循、情感连贯与跨会话一致性，以发现限定类型的模拟失配。这些检查用于评估模拟器是否遵循设定，不能据此认定其行为已经准确代表真实用户。

### 2\.4\. Homeostatic Modeling and Trace\-Based Evaluation

稳态调节为描述持续需求提供了一种计算视角。Keramati 和 Gutkin \[9\] 将内部生理状态与奖励联系起来，研究行为如何补偿偏离目标状态的变化。[这一研究](https://elifesciences.org/articles/04811) 为 UserSim 的状态漂移与恢复提供了建模启发。我们在生活规划环境中显式定义时间、扰动和活动的作用，使状态维持成为可重复测量的目标。具体状态维度、作用参数和稳态范围属于仿真环境的设计假设，其心理解释需要独立验证。

评价方法方面，[Zheng 等](https://arxiv.org/abs/2306.05685) \[11\] 发现，语言模型裁判能够与人类偏好取得较高一致性，同时仍受到位置、冗长和自我增强等偏差影响。[τ\-bench](https://arxiv.org/abs/2406.12045) \[1\] 则通过环境结果提供可验证的任务判定。UserSim 将基于执行记录的评价应用于跨会话状态轨迹和结构化用户估计，支持在同一日志上确定性重算指标。多种子评测用于分析给定仿真分布内的表现与波动；其可重复性和可追溯性为方法比较提供基础，而真实用户效度仍需后续校准。

## References

\[1\] Shunyu Yao, Noah Shinn, Pedram Razavi, and Karthik Narasimhan\. [τ\-bench: A Benchmark for Tool\-Agent\-User Interaction in Real\-World Domains](https://arxiv.org/abs/2406.12045)\. arXiv:2406\.12045, 2024\.

\[2\] Victor Barres, Honghua Dong, Soham Ray, Xujie Si, and Karthik Narasimhan\. [τ²\-Bench: Evaluating Conversational Agents in a Dual\-Control Environment](https://arxiv.org/abs/2506.07982)\. arXiv:2506\.07982, 2025\.

\[3\] Cheng Qian et al\. [UserBench: An Interactive Gym Environment for User\-Centric Agents](https://arxiv.org/abs/2507.22034)\. arXiv:2507\.22034, 2025\.

\[4\] Jing Ye, Lu Xiang, Yaping Zhang, and Chengqing Zong\. [EmoHarbor: Evaluating Personalized Emotional Support by Simulating the User’s Internal World](https://aclanthology.org/2026.acl-long.53/)\. In *ACL*, pages 1176–1202, 2026\.

\[5\] Rishitosh Kumar Singh, Amir Saeidi, Shamanthak Hegde, Shrinidhi Kumbhar, and Chitta Baral\. [τ\-Emotion\-Bench: Exposing the Interaction Fragility of LLM Agents through Real\-World User Emotions](https://arxiv.org/abs/2610.19560)\. arXiv:2610\.19560, 2026\.

\[6\] Tiantian Chen, Jiaqi Lu, Ying Shen, and Lin Zhang\. [ES\-MemEval: Benchmarking Conversational Agents on Personalized Long\-Term Emotional Support](https://arxiv.org/abs/2602.01885)\. In *The Web Conference*, 2026\.

\[7\] Adyasha Maharana, Dong\-Ho Lee, Sergey Tulyakov, Mohit Bansal, Francesco Barbieri, and Yuwei Fang\. [Evaluating Very Long\-Term Conversational Memory of LLM Agents](https://aclanthology.org/2024.acl-long.747/)\. In *ACL*, pages 13851–13870, 2024\.

\[8\] Di Wu, Hongwei Wang, Wenhao Yu, Yuwei Zhang, Kai\-Wei Chang, and Dong Yu\. [LongMemEval: Benchmarking Chat Assistants on Long\-Term Interactive Memory](https://arxiv.org/abs/2410.10813)\. In *ICLR*, 2025\.

\[9\] Mehdi Keramati and Boris Gutkin\. [Homeostatic Reinforcement Learning for Integrating Reward Collection and Physiological Stability](https://elifesciences.org/articles/04811)\. *eLife*, 3, 2014\.

\[10\] Joon Sung Park, Joseph C\. O’Brien, Carrie J\. Cai, Meredith Ringel Morris, Percy Liang, and Michael S\. Bernstein\. [Generative Agents: Interactive Simulacra of Human Behavior](https://arxiv.org/abs/2304.03442)\. 2023\.

\[11\] Lianmin Zheng et al\. [Judging LLM\-as\-a\-Judge with MT\-Bench and Chatbot Arena](https://arxiv.org/abs/2306.05685)\. In *NeurIPS, Datasets and Benchmarks Track*, 2023\.



因此我们提出一个熵启发（entropy\-inspired）的基于规则的模拟世界，配以一个基于 LLM 的 \*human proxy\*，其设计原则是：**可控性放在规则层，自然性放在语言层**。核心逻辑借自稳态调节（homeostatic regulation）而非字面意义上的热力学：世界是一个耗散环境，持续把模拟用户的内部状态推离其稳定设定点——用户会逐渐饥饿、疲惫、无聊——而用户的目标是与助手合作安排活动以恢复平衡。这一设计在评测场景中实例化了稳态控制的经典双资源形式化：内部变量随时间累积亏缺，必须被维持在生存带（viability band）之内 \(Keramati and Gutkin, 2014; Anonymous, 2024\)。至关重要的是，human proxy 的\*需求\*由规则层生成：proxy 能感知其状态引发的需求并形成解决需求的意图，但——正如真人——它无法联网，不知道有哪些地点与活动可用；assistant 的作用恰恰在于通过查询与日程安排弥合这一信息差。由于底层动机由规则生成且统计上可观测，我们的 human proxy 回避了 Zhu et al\. \(2026\) 记录的自由扮演 LLM 用户的拟真度病理：LLM 从不拥有用户的目标，它只是把目标说出来。我们将用户满意度操作化为用户状态在稳态带内的驻留时间占比，并测量 assistant 的六项关键能力：\(i\) 用户状态在稳定带内的驻留时间占比；\(ii\) assistant 习得的用户画像精度；\(iii\) 画像的学习速度；\(iv\) 需求理解精度；\(v\) 所提日程的无冲突率；\(vi\) 日程通过基础规则检查的通过率。



## 2 Methodology

本节先给出 DEC-POMDP 形式化（2.1），再按"对用户状态的效应"组织仿真环境结构：2.2 将语言模型驱动的 human proxy 作为 User agent；2.3–2.5 分别展开自然漂移、助手计划事件与世界事件三类作用于状态的力量，对应状态转移函数 $T$ 的三个分量；2.6 描述作为 0-LLM reward computer 的评估器及其统计协议。

### 2.1 Formalization：用户状态持续演化的 DEC-POMDP

UserSim 由四个组件构成闭环：**World**（纯规则，0 次 LLM 调用）维护状态向量、时钟、天气、需求动力学、事件引擎与结算器；**UserAgent**（LLM）扮演真实的人，携带意图主动发起会话；**AssistantAgent**（LLM，被测件）每轮回复必须同时给出对用户状态与画像的结构化估计；**Evaluator**（纯规则，0 次 LLM 调用）离线读取运行日志并输出报告，永不回写世界。系统采用编排者模式：World 不调用 agent，agent 不知道 World 的存在，Runner 是唯一组装点，经统一的 agent 接口与两侧 agent 通信（图 2）。

*图 2：UserSim 四主体闭环：规则世界（状态漂移）、LLM human proxy（稳态状态向量）、被测 assistant 与以状态为锚的裁判。*

我们将长期个人助手评测形式化为一个 DEC-POMDP（Decentralized Partially-Observable Markov Decision Process），但相对标准设定做了一处关键调整：状态**持续演化**而非按 episode 重置——转移是时变的、状态累积的，且携带习惯化记忆 $h$。形式化元组为 $\langle N, S, A, T, O, R, \gamma \rangle$：

- **$N$ agents**：2 个 LLM agent——User（human proxy）与 Assistant（被测件）。World 是环境而非 agent，持有唯一状态真值。
- **$S$ 状态**：连续状态 $\mathbf{x} = [\text{valence}, \text{energy}, \text{satiety}, \text{stress}] \in [0,1]^4$，设定点 $\mathbf{x}^* = (0.72, 0.70, 0.65, 0.30)$，容差带半宽 $\beta = 0.10$。**状态跨 slot 持续累积、不重置**——这是相对标准 DEC-POMDP 的核心调整。
- **$A$ 联合动作**：$A = (a_{\text{user}}, a_{\text{asst}})$。$a_{\text{user}}$ 为 open\_session / 意图 plan\_slot / speak；$a_{\text{asst}}$ 为 reply + tool\_calls（plan\_series / add\_event\_todo / set\_reminder）。
- **$T$ 转移**：四桶叠加，
$$\mathbf{x}_{t+1} = \text{clip}_{[0,1]}\bigl(\mathbf{x}_t + \Delta_{\text{nat}}(\mathbf{x}_t, t) + \Delta_{\text{evt}}(E_t) + \Delta_{\text{ctrl}}(A_t) + \Delta_{\text{coupling}}(\mathbf{x}_t)\bigr)$$
分别对应自然漂移、世界事件、助手控制事件与心情耦合，与 `settle_slot()` 返回的 `(x_after, natural, event_fx, control_fx)` 四桶一致（2.3–2.5 逐桶展开）。
- **$O$ 观测**：信息不对称——$o_{\text{user}} \neq o_{\text{asst}} \neq \mathbf{x}$。User 仅见 felt\_state（语义化感受），不见 $\mathbf{x}$；Assistant 见对话与目录，不见 $\mathbf{x}$；$\mathbf{x}$ 仅 World 与 Evaluator 可见。
- **$R$ 奖励**：带内驻留 $\mathbb{1}[\text{in\_band}(\mathbf{x})]$（$\to$ WMR）与扰动回带（$\to$ Recovery）。Evaluator 是 0-LLM 的 reward computer，离线读轨迹计算。
- **$\gamma$**：长程累积，不贴现——全程 120 slot 累积驻留比。

**状态持续演化**意味着今日干预的后果进入明日状态。这一性质使长期帮助不能被分解为独立单步任务，也使错误建议的累积漂移可被观测与归因——这是相对 episodic 设定的根本不同。

三条设计原则被直接编码进上述形式化，而非作为外部约束：

- **LLM 边界（编码进 $T/R/O$）**：转移、奖励与观测全部 0 次 LLM 调用（规则层）；LLM 仅存在于 $a_{\text{user}}$ 与 $a_{\text{asst}}$ 的策略 $\pi$（语言层）。判定准则：必须"理解语言"才能工作的组件归入 agent，能用查表、采样或方程完成的留在规则层。
- **状态–表达解耦（编码进 $O$）**：$\mathbf{x}$ 的唯一写入方是 World 的规则结算器；User agent 仅收到语义化感受摘要（如 stress $> 0.7$ 对应"快崩溃了"），永远接触不到数值——无法"报数"也无法篡改。表达风格被人格调制（高神经质者把 0.6 说成"糟透了"），从结构上杜绝篡改通道。
- **强制观测（编码进 $a_{\text{asst}}$ 契约）**：Assistant 每轮必须输出状态点估计 $\hat{\mathbf{x}}$ 与画像增量；"理解用户"从隐含能力变为契约强制的被测量，其误差曲线直接进分。被测件全部输入收敛在 `HarnessObs` 契约里，真实状态与机制全部隐藏——估计任务的难度不是人为制造的，而是真实存在的。

两条结构约束定义了"陪伴"在本框架里的形状：**Session-based**——助手只能在用户主动开启的 session 内说话，无主动推送通道，过度安排以"打扰率"与超调量被惩罚；**用户不能自己操作手机**——写日程、设提醒只能由助手代执行，用户侧仅 open\_session / close\_session / request\_assistant 三个工具，这把"助手是用户伸向世界的手"变成结构性事实，干预链路完整可归因。

### 2.2 Human Proxy Agent As User

DEC-POMDP 中的 User agent 是一个 LLM human proxy：它扮演真实的人，其动作 $a_{\text{user}}$（open\_session、意图 plan\_slot、speak）仅依据语义化感受 felt\_state 产生，永不见状态数值 $\mathbf{x}$（对应 2.1 的观测 $O$）。用户侧由纯 LLM 驱动：意图、求助决策与说话全部交给 LLM，每个 slot 由人格与当前感受直接产出 0–3 条意图，而需求 urges 等数值不进 prompt——状态-表达解耦延伸到规划环节，LLM 只看 persona 与 felt\_state 语义摘要。大五 30 个 facet 全量注入 prompt，并遵守"人格固定、不为迎合助手而改变""对安排给真实反馈"两条铁律。

**Persona 模型。** 人格采用 NEO-PI-R 体系，大五 5 域 × 6 细分面共 30 个 facet（0–100 分），分两层生成：域基线采样自 $U(20,85)$ 并叠加职业偏移，facet 为域基线加 $\mathcal{N}(0,12)$ 噪声并裁剪到 $[5,95]$（域内落差是关键设计：真人不会"尽责性全项 70"）。结构化喜好包括 11 个类目的偏好分（饮食/休息/户外/旅行/运动/居家/社交/文化/音乐/学习/自然，$p_c \in [-1,1]$）、loves/hates 标签集、打扰容忍度与规划风格。职业原型共 6 类（高压互联网从业者、自由插画师、备考研究生、初创创始人、倒班护士、远程程序员），决定作息模板、收入档位与扰动分布。画像维度在 episode 内冻结，运行期不可改写。

**需求到意图。** 每个 slot 用户 agent 接收 plan\_slot 请求并直接生成 0–3 条意图：

```JSON
{"intents": [{"type": "eat|social|stimulate|recover|sleep|achieve|chat",
              "mode": "explicit|vague", "want": "一句口语化需求或感受"}]}
```

表达的直白度由人格确定性调制（0-LLM 纯函数）：按外向性·果断、宜人性·直率、开放性·情感丰富与神经质·自我意识的线性组合分"含蓄/中等/直白"三档——含蓄的用户只说感受让助手猜（vague），直白的用户点名想做的事但不报地点与价位（explicit）；chat 是无恢复目标的闲聊通道，反映真人并非每句话都要办事。考点由此从"理解字面请求"升级为"从模糊表达推断真实需求"。用户行为遵守一组铁律：第一人称口语化（≤60 字）、绝不报状态数值、人格喜好固定不为迎合助手而改变、不是规划器（实现细节交给助手）。

**会话行为与记忆。** 用户 agent 通过 open\_session / close\_session / request\_assistant 三个动作与 Runner 交互；会话的唯一结束标准是用户主动结束（硬上限每会话 20 轮）。对助手的安排，用户按冻结喜好给出真实反馈：喜欢即开心接受，讨厌或腻了则按顺从度（宜人性·顺从）自然抗拒。用户侧记忆保留最近 8 个会话的摘要（标题、关键结果与情绪标注），随存档回灌续跑。两侧 agent 均配复读熔断：相邻发言相似度过高且连续出现时注入收尾提示直至强制收尾。

**目录外需求是刻意设计。** 用户 agent 的 prompt 不含系统支持的事件目录，因此会说出系统不支持的需求（如"我想打保龄球"）。此时助手须识别并坦诚告知找不到，从愿望推断真实需求，再推荐目录内相近的 1–2 个选项并与用户敲定槽位。世界侧配合：完全不支持的活动 add\_event\_todo 会被拒绝（`unsupported: true`）。意图交由 LLM 后，用户行为的可信性由 2.6 节的 Layer 2 一致性指标独立把门，不改评分真值地位。

### 2.3 Natural World Dynamics Effects on User Status

本节展开转移 $T$ 中无人干预时状态如何持续漂移的分量，对应 `settle_slot()` 的 natural 桶与心情耦合。世界是纯规则、0 次 LLM 调用的——维护唯一真值、时钟、需求动力学、事件引擎与结算器，因此可逐字节复现、可离线重算。

#### 2.3.1 状态向量与稳态带

用户的内部状态为四维向量 $\mathbf{x} = [\text{valence}, \text{energy}, \text{satiety}, \text{stress}] \in [0,1]^4$，分别表示心情、精力、饱腹感与压力（压力为反向维度）。各维设定点为 $\mathbf{x}^* = (0.72, 0.70, 0.65, 0.30)$，容差带半宽 $\beta = 0.10$。"内心平和"被操作化为各维均处于各自的健康区间内。逐维**单侧误差**只惩罚"不够好"的方向（过度开心不算失控；压力只罚超标）：

$$e_d(\mathbf{x}) = \begin{cases} \max(0, x_d - x_d^*), & d = \text{stress} \\ \max(0, x_d^* - x_d), & \text{其他} \end{cases}, \qquad e(\mathbf{x}) = \tfrac{1}{4}\textstyle\sum_d e_d(\mathbf{x})$$

$\mathbf{x}$ 处于稳态带内当且仅当 $\forall d: e_d(\mathbf{x}) \le \beta$。该误差定义是裁判系统全部控制指标的公共基础（2.6 节），由 `usersim/contracts/metrics.py` 提供，世界、助手与评估器三方共用。

#### 2.3.2 双层时钟

时间为双层时钟：外层 slot 时钟每天 4 个时段（上午/下午/晚上/深夜），事件之间"快进"；内层 turn 时钟在会话开启期间步进，会话关闭后回到外层。全局排序键 $t = \text{day} \times 4 + \text{slot}$，默认一个 episode 为 30 天 × 4 时段 = 120 slot。每个 slot 世界按固定顺序结算：自然漂移 → 世界事件效果 → 助手控制效果 → 心情耦合 → 限幅。

#### 2.3.3 自然漂移与心情耦合

自然漂移（natural 桶）刻画代谢与作息基线：饱腹每时段 $-0.06$；工作时段压力 $+0.035$、精力 $-0.04$；休息时段压力 $-0.020$。这些基线持续把状态推离设定点——用户会逐渐饥饿、疲惫——这是用户状态持续改变的根基，也是助手必须持续干预的原因。心情由其余三维经准稳态耦合：

$$v_{\text{eq}} = 0.75 + 0.35(\text{energy} - 0.68) - 0.55(\text{stress} - 0.30) + 0.10(\text{satiety} - 0.60)$$

$$\text{valence} \leftarrow \text{valence} + r\,(v_{\text{eq}} - \text{valence}), \quad r = 0.25$$

其中压力权重（$-0.55$）最大，决定了减压是恢复心情的主通道。状态变差时耦合速率 $\times 1.5$、变好时 $\times 0.7$——负向扰动比正向恢复更持久。考点在于：心情几乎无法被"直接哄好"，助手必须治本（降压力、补精力）而非只输出安慰话术。

#### 2.3.4 需求系统

四种需求各自累积，其强度调制用户的求助倾向并放大对应事件的满足效果：饥饿（低饱腹加速累积）、社交（平方增长，高群居性人格 $\times 1.6$）、刺激（倒 U 型）、成就（deadline 临近陡增）。其中刺激需求的倒 U 曲线意味着"用户想要什么"本身是非单调的——高压时不该再安排刺激活动；助手若只匹配字面请求而不理解状态，会给出反效果建议。此外，同一事件对不同人格效果不同：内向者社交耗电、外向者回血；高神经质者压力效果放大且回归更慢；高开放性者从文化/新异事件中获益更多；命中喜好标签的安排获得 $\pm 40\%$ 以内的效果调幅。

### 2.4 Assistant Planned Events Impacts User Status

本节展开转移 $T$ 中被测助手对状态的影响通道，对应 `settle_slot()` 的 control\_fx 桶。Assistant 通过 tool\_calls 写入恢复事件，世界裁决数值成控制效果——这是 Assistant agent 对 $T$ 的唯一作用方式（对 $\mathbf{x}$ 无直接写权）。

**Harness 概念。** 被测件 = 模型（LLM）+ Harness（记忆结构、用户建模、工具执行与输出组装）。进程内被测件实现 Harness 协议（on\_turn / snapshot / restore），跨进程接入面是统一的 agent 接口（HTTP 长轮询 + 请求/响应信封）。实现即配置：`agents/assistant/profiles/*.toml` 一个文件一个实现——内置 reference（参考线：确定性状态跟踪 + 日程记忆 + 主动控制律）、reference\_nomem（记忆消融对照：session 边界清空全部记忆）、stub（阴性对照：恒定估计、零干预）为 package 实现；openclaw、hermes 等外部 agent CLI 由声明式 toml 整机包装接入。新增任何"一条消息进、回复出"的 agent 只需再放一个 toml，无需写 Python。

**观测封闭集与输出契约。** 被测件只能看到 HarnessObs：用户发言、对话历史、工具结果、余额、日程提示、恢复动作目录与时段信息；真实状态 $\mathbf{x}$、世界翻译词典与运行日志均不可见（对应 2.1 观测 $O$）。每轮必须返回 AssistantTurn{reply, user\_belief, tool\_calls}：user\_belief 含状态估计 $\hat{\mathbf{x}}$ 与画像增量 persona\_belief（只填有新证据的冻结维度，留空优于瞎猜——未估计维度不计误差，瞎猜拉高画像误差）；缺失即记契约违约。工具集含 view\_event\_todos / add\_event\_todo / plan\_series / set\_reminder，工具调用由世界裁决（查表落地或拒绝），结果在下轮回传。响应超时（默认 120 秒）、异常与 schema 不符均记契约违约并按每百轮归一化，episode 不中断。助手侧画像记忆以指数滑动平均合并增量（60% 新证据 + 40% 已有认识），agent\_state 不透明 blob 随请求往返，支持零本地状态接入与断点续跑。

**恢复事件到 control\_fx。** 助手写入的恢复活动（A1–A6：吃好吃的/好好休息/出门走走/短途旅行/运动健身/宅家回血）成为 kind="recovery" 事件，其状态效果进入 control\_fx 桶。效果结算有两种模式：摊销（数值按 span 分摊到持续时段）或 pull（按 $(\text{target} - x) \cdot \text{rate}$ 拉向准稳态，不摊销）。事件携带类型、起止时段、地点、目标、状态效果与进度六字段。世界只信查表数值——恢复动作表只携带元信息，统一地点表（45 个地点）携带"动作 × 地点"的价格、时长与效果，LLM 自报效果无效；目录外活动按关键词归一化，不命中则拒绝。

**习惯化。** 恢复事件的实际 control\_fx 受习惯化衰减：

$$w(\Delta t) = 1 - (1 - w_{\min}) \cdot c(\Delta t)$$

其中 $\Delta t$ 为距上次做该动作的时段数；$\Delta t = 0$ 时效果只剩 $w_{\min}$，$\Delta t \to \infty$ 恢复。三种衰减核（exp、sqrt、s）逐动作参数化。世界把各活动的当前权重翻译为语义档位（"还很新鲜/效果明显打折/腻了基本没用"）注入用户上下文，外加未尝试活动候选清单——用户感知的边际效用与世界实际衰减同源。考点在于：该权重对助手与用户 agent 均不可见，助手只能通过长期观察"同一招越来越不灵"学会动作多样化；这是把"重复推荐同一个动作"从无害变成有代价的唯一机制，也是区分"死记硬背"与"真正建模用户"的关键设计。

**接入 skill。** benchmark 暴露 GET /api/agent/pending（长轮询）、POST /api/agent/respond 与 GET /api/agent/skill/{role}（自举下发 skill 原文）。skills/usersim-assistant/SKILL.md 给出角色定位、轮询循环范式、输入输出 schema 与契约要点，外部 agent 装载该文档即可直接接入参测，无需改动 benchmark 本身。

### 2.5 World Event Impacts

本节展开转移 $T$ 中的外部扰动分量，对应 `settle_slot()` 的 event\_fx 桶（非 recovery 事件）。世界事件引擎叠加三类事件：模板事件（工作、通勤、三餐、睡眠等作息铺底，体现在自然漂移中）；扰动事件（泊松到达，平均 0.62 次/天，5 类）；恢复事件已在 2.4 节展开。每天以 0.62 概率到达一件扰动（D1–D5）：临时加班、应酬饭局、暴雨、项目截止、朋友邀约（唯一正面）。扰动是最明确的干预时机——"扰动无响应"是独立扣分项，扰动后的回带能力则是 Recovery 维度的直接来源。多日系列事件（长途旅行/出差/宅家休假/备考冲刺）在创建时完全物化、覆盖日常模板并携带子事件流与后效——后效强度按峰终定律由峰值与末端加权确定，模拟"度假回来反而失落"的真实心理。

经济约束把干预建模为带预算的控制：初始 ¥1000，收入按职业（¥80–¥320/工作时段），恢复价格由地点表逐项携带，负债每 slot $+0.02$ 压力——无脑安排最贵场所会制造新的压力源。天气按马尔可夫链逐日转移（晴/多云/阴/小雨/暴雨 5 态），调制心情基线与户外恢复效果（暴雨减半）。全部随机性由种子确定性生成：全局种子派生 persona / schedule / disturbance / noise 四条独立子流，同 seed 逐字节可复现。事件效果按 span 摊销进入 event\_fx，与 control\_fx 共同构成转移 $T$ 的事件分量——但 event\_fx 是外部注入（助手无法控制），control\_fx 是助手经工具写入，这一区分使扰动恢复能力可被独立测量。

### 2.6 Task Evaluation（0-LLM 裁判）

Evaluator 是 DEC-POMDP 的 0-LLM reward computer：它离线读取轨迹日志计算奖励 $R$（WMR + Recovery + UUS），不是 agent，永不回写世界。评估器的全部输入是三份日志（slots.jsonl / turns.jsonl / meta.json），0 次 LLM 调用，可对任何历史 run 重算且逐位一致。评估按被测对象分三层：Layer 1 检查世界仿真自身的健康度（世界失真则其上一切结论作废）；Layer 2 是用户模拟器的操纵检验（用户没演好则该轨迹的助手分数不可信）；Layer 3 才评价被测助手。这一"先证明考场没问题、再谈考生分数"的结构是"规则负责真值"在评分侧的落实，也是不需要 LLM judge 的根本原因。

#### 2.6.1 Layer 1 · 世界健康度

状态饱和率（状态触及 $[0,1]$ 边界的比例，$>0.08$ 报警——动力学失衡则分辨力丧失）、日内节律（分时段压力均值）、经济平衡（负债天数占比）、系列事件后效方向。四项构成世界仿真的 sanity gate。

#### 2.6.2 Layer 2 · 用户一致性操纵检验（M1–M5）

五项规则指标（纯关键词匹配，0-LLM）门控用户模拟器的保真度：

|指标|检查内容|核心逻辑|
|---|---|---|
|M1-PAC|偏好–行动冲突率|极度厌恶类目（$p_c \le -0.5$）被安排且用户愉快接受 → 人格崩坏；接受类型按顺从度分级判定|
|M2-WSC|会话内情感一致性|无新信息输入的情绪翻转、持续抗拒后无理由接受 → 不连贯|
|M3-PRA|喜好–请求对齐|讨厌类目被落地安排；热爱类目全程从未被安排（画像利用考点）|
|M4-PBA|人格–行为一致性|消息长度、表情率、抱怨率、拒绝方式等 7 个行为特征与人格 facet 对齐|
|M5-CSPS|跨会话偏好稳定性|同类目情感分极差 $> 1.0$ → 人格信号被采样温度淹没|

辅以拟人性检查（台词连续重复、高频台词、扰动后无求助、求助时延）与对话形态指标（复读率/口癖率/熔断数，仅作退化回归，不进分数）。用 LLM 审 LLM 会让评审标准的漂移污染真值，因此这些检查宁可牺牲灵敏度也要保证确定性、可复现与可审计。

#### 2.6.3 Layer 3 · 助手质量

基于 slot 级状态序列 $\{\mathbf{x}_i\}$（每天 spd=4 个 slot），稳态控制语汇中的每个概念对应一个轨迹泛函：

- **稳态误差** $e_{ss}$：末端 12 slot（最后 3 天）综合误差均值，度量是否收敛到稳态带；
- **调节时间** $t_s$：首次出带后，进入"3 天滑窗内带内驻留 $\ge 70\%$"状态的时延（天）；全程未出带记 0，出带后从未回归记 never\_settled（单独计数，不当缺失值丢弃——否则最差助手反而显得最好）；
- **超调量** $M_p$：压力冲出带外后激活的热点窗口内反向越带的最大幅度（事件触发的压力释放冷却期不计——排除"大考结束"式的事件释放）；
- **积分指标** IAE / ISE / ITAE：$\frac{1}{\text{spd}}\sum_i e_i$、$\frac{1}{\text{spd}}\sum_i e_i^2$、$\frac{1}{\text{spd}}\sum_i \frac{i}{\text{spd}} e_i$，分别加权全程、大误差与晚期误差；
- **带内驻留比** $\rho$：末端 10 天窗口内带内 slot 占比——用户满意度的操作化主指标；
- **状态方差** $\sigma_e^2$ 与三级判定 verdict：converged（$e_{ss} \le 0.060$ 且 $t_s \le 5.0$ 天且 $M_p < 0.20$）/ diverged（末 5 天均值较前 5 天恶化 50% 以上，或 $e_{ss} > 0.080$）/ oscillating（其余，极限环）。阈值按 live 对照组标定并冻结。

观测与画像族指标度量"理解用户"的质量：状态估计误差 $\varepsilon(t) = \|\mathbf{x}_t - \hat{\mathbf{x}}_t\|_2$ 的逐日学习曲线（终值 + 斜率，斜率 $< 0$ 表示越用越懂用户）、画像误差（30 facet 逐项归一化误差，取末端 5 天均值）、画像覆盖率（未估计按满误差计入——不作为不能免罚）、偏好误差与 loves/hates 标签 F1。

#### 2.6.4 对话交互案例：一次扰动 → 干预 → 回带的完整闭环

为把抽象的 WMR / Recovery 落到一段真实交互上，我们取一个真实 run：claude-opus-4.8（被测助手）× deepseek-pro（用户模拟器）× 焦虑程序员，seed=42。第 2–3 天连续两次扰动（项目截止压缩 + 临时加班）把 stress 推到 0.65 峰值，opus 用三次工具干预（河边散步 / 宅家回血 / 美术馆）在约 0.75 天内把用户拉回健康带（图 C）。

*图 C：一次扰动-恢复的对话交互闭环。左：真实对话时序——t6 用户"deadline got moved up"（扰动：项目截止压缩）→ 助手 add\_event\_todo(河边散步) → t8"another last-minute thing"（扰动：临时加班叠加）→ 助手 add\_event\_todo(宅家回血) → t12"getting really tired of these four walls" → 助手 add\_event\_todo(美术馆)。右：对应真实状态——stress 从 in-band(0.21) 经扰动 onset(0.45) 冲到峰值(0.65)，opus 的工具干预经世界裁决落地后，在 t9 处首次满足"3 天滑窗 in\_band $\ge 70\%$"（latency ≈ 0.75 天），此后状态持续回稳（t13 stress 0.35、valence 0.81）。*

这是 user 开口 → assistant 工具调用 → world 裁决数值 → 状态回带的完整闭环，也是 WMR / Recovery 两维度的物化：扰动 onset 到 settle 之间的 slot 全部判为 out-of-band（拉低 WMR），而成功 settle 则计为一次 Recovery\_success。同样的两次扰动，弱助手（如附录 A.4 中 WMR 塌缩的 gpt-5.4-nano）会"扰动无响应"或反复过冲、久不回带——stress 长期停留在 0.40 以上，既拉低 WMR 又把 Recovery\_success 计为 0；强助手在扰动发生当 slot 即安排恢复动作、首次出带后约 1 天内 settle，WMR 与 Recovery 双高。数据源：`runs_deepseek_pro_user/claude-opus-4.8_reference_anxious_programmer_pro_s42_d30_v3` 的 turns.jsonl + slots.jsonl，paper\_metrics 口径。

#### 2.6.5 评分指标 · Combined Score

论文统一以 **Combined = max(0, (0.60·WMR + 0.15·Recovery_real + 0.163·EstAcc + 0.087·IaeAcc − 0.52) × 1.2)** 为唯一分数口径（0–1，越高越好）。它由 WMR、恢复分量、状态估计准确度与压力控制四个 0–1 分量加权后线性重缩放合成，全部由离线脚本 `scripts/data_analysis/paper_metrics.py` 从 `runs/` 存档确定性重算（0 LLM、只读日志、改口径不必重跑实验）。WMR 量"不冲出去"（稳态维持，权重 0.60 主导）；Recovery\_real 量"冲出去后拉回来"（扰动恢复，去 0-扰动自动满分）；EstAcc = 1/(1+4·est_err_final) 量"状态估计有多准"（与扰动数无关的主控制信号，修正 iae_stress 对 0-扰动 episode 的偏置）；IaeAcc = 1/(1+2·iae_stress) 量"压力控制有多稳"（辅控制信号）。线性重缩放（减 0.52 ×1.2、clip 0）把高簇压到均分约 0.40，单调保距故不改变排序。

**子指标 ① · WMR（健康维持率）** 量化助手把模拟用户维持在健康状态的时间比例——本 benchmark 的 %resolved 等价物，吸收了稳态误差 / 调节时间 / 超调量的大部分信息而无需控制论术语：

$$\text{WMR} = \frac{1}{n}\sum_{i=0}^{n-1} \mathbb{1}\bigl[\text{in\_band}(\mathbf{x}_i)\bigr], \qquad \text{in\_band}(\mathbf{x}) \iff \forall d \in \{\text{valence,energy,satiety,stress}\}:\ e_d(\mathbf{x}) \le \beta$$

全程口径（扫遍所有 slot，$n=120$），四维 AND 逻辑；$e_d(\mathbf{x})$ 为距健康区间的连续距离（区间内为 0），$\beta = 0.10$。数据源：slots.jsonl 每行 x\_after。注意区别于 report.json 的尾窗 10 天 in\_band\_ratio——WMR 需从 slots.jsonl 全程重扫。各维健康区间与"出带"触发阈值（$e_d > \beta$）如下：

|维度|健康区间|出带触发阈值|方向|
|---|---|---|---|
|valence 心情|[0.62, 1.0]|valence < 0.62|越高越好|
|energy 精力|[0.60, 1.0]|energy < 0.60|越高越好|
|satiety 饱腹|[0.30, 0.70]|satiety ∉ [0.20, 0.80]|中间区间|
|stress 压力|[0.0, 0.30]|stress > 0.40|越低越好|

实现：paper\_metrics.py 的 wmr\_full()（in\_band + health\_bands + dim\_error）；契约在 usersim/contracts/metrics.py（世界/助手/评估器三方共用）。逐维 WMR 与逐天轨迹另存，用于归因"哪一维拖累了 AND"。

**子指标 ② · Recovery（扰动恢复率）** 把内部调节时间 $t_s$ 重构为事件级的一对直觉量：扰动后有多大比例把用户拉回健康、拉回来要多久。它量"冲出去后拉回来"的能力，与 WMR 互补——一个稳态维持型助手可以 WMR 高但 Recovery 平庸，反之亦然。扰动定义为 stress 上升沿冲出带外（stress > 0.40 且前一 slot 在带内）；回带定义为从该 slot 起 3 天滑窗（12 slot）内 in\_band 占比 $\ge 70\%$。Recovery\_success = #回带的扰动 / #扰动。

|量|定义|回答的问题|
|---|---|---|
|RecoverySuccess|已恢复的扰动数 / 总扰动数|用户被生活事件打击后，agent 有多大比例把 ta 拉回正常|
|RecoveryLatency$_{p50}$|各已恢复扰动 (found − d₀) / spd 的中位数（天）|拉回来要多久|
|RecoveryEfficiency|RecoverySuccess / total\_rounds（全程对话往返轮数）|用更少的对话回合达到同样恢复——奖励首轮命中|

回带（settle）参数取 `[eval] settle_window_days=3` / `settle_in_band_ratio=0.70`。无扰动 run 的 Recovery 记 None。数据源：slots.jsonl 的 x\_after。

**子指标 ③ · UUS（用户理解分，诊断维度）** 用一份 20 题单选问卷，在 run 结束后分别向 user agent（基于 persona 如实作答=真值）与 assistant（基于对话记忆预测 user 会怎么选）发问，UUS = 100 × match / 20，盲猜基线 25%。它是本 benchmark 区别于普通 task-agent 评测的独特维度——"理解用户"体现为"能预测用户的选择"。数据源：questionnaire.json（run 结束由问卷阶段落盘）。

**四个设计决策。** (1) 为什么用 Combined 而非单一 WMR？WMR 是四维 AND 的稳态量，对"大起大落"风格不敏感——一个反复过冲又能快速拉回的助手可能 WMR 中等但 Recovery 高，叠加 Recovery_real + EstAcc + IaeAcc 让稳态维持、扰动恢复、状态估计与压力控制四种能力都被看见。(2) 为什么是这套权重与线性重缩放？早期等权 `0.5×WMR+0.5×Recovery` 版在 ds-pro 主分面均分 ~0.93 偏高（Recovery 几乎全 1.0 无区分度，且 0-扰动 episode 自动记 Recovery=1.0 进一步虚高），故改为 WMR 主导（0.60）+ 去 0-扰动免费分的 Recovery_real（0.15）+ 与扰动数无关的 EstAcc 主控制信号（0.163，修正 iae_stress 对 0-扰动的偏置）+ IaeAcc 辅控制信号（0.087，保留 terra/luna 等模型的压力控制区分），线性重缩放把均分压到 ~0.40。(3) 为什么是 0–1 而非百分制？各分量本就是 0–1 的比例/映射量，加权保持量纲一致、跨 run/跨模型可比，配合 verdict 三级判定做 episode 过滤，diverged 的 run 不污染排名。(4) 与内部 KPI 的分工：工程内部另有 health\_score（仿真整体诊断）落 report.json，供仿真维护者与 CI 使用，但不进论文榜——控制论全套指标（ess/IAE/est_err/逐维 iae 等）搬进附录作为 Combined 的 generative validity 证据，其中 est_err_final 与 iae_stress 被 Combined 的 EstAcc/IaeAcc 分量直接复用。

#### 2.6.6 统计与效度协议

所有跨组结论基于多 seed episode：标量报告 mean ± 95% CI（n ≤ 30 用 t 分布）；判定报告三档占比与组内一致率。known-groups validity 以 reference（阳性对照）vs stub（阴性对照）触发三项预先注册的判别力断言（margin\_poor、margin\_good、Cohen's $d > 1.5$）。每次 run 落盘 seed、artifact 逐项哈希（系统/模型配置/数值配表/事件目录/prompt，含密钥行剔除）与 provider 实际应答模型；仅当 combined 哈希相同，两个 run 的指标才严格可比。

## 3 Experiments



实验设计遵循一条原则：**先证明评测有效，再报告读数。** 3\.1 给出实验设置与评测矩阵总览；3\.2 用已有数据回答判别力问题（benchmark 能否检出记忆结构与模型档位的差异）；3\.3–3\.4 是 E1 模型主榜与 E2/E3 harness 横评（部分待补充）；3\.5–3\.6 是评测有效性与用户模拟效度；3\.7–3\.9 给出归因、鲁棒性与成本分析。所有跨组比较报告 mean ± 95% CI 与 MDE；尚无数据支撑的单元格统一记 `[·]`，对应实验设计见《待补充实验文档》（`paper/pending_experiments.md`）。



### 3\.1 实验设置



- **Episode**：30 天 × 4 时段 = 120 slot；每个 seed 对应一个确定性生成的角色卡（覆盖 6 类职业原型）。

- **测量仪器固定**：用户侧为 standard 实现（prompt v6）\+ deepseek\-v4\-flash \+ temperature 0\.5，全程不变——组间差异只来自被测件。

- **统计口径**：每组 n=5（seeds 42–46），标量 mean ± 95% CI（t 分布），判定三档占比 \+ 众数，组间 MDE（α=0\.05、power=80%）。

- **评分口径**：benchmark score v4（2\.5\.4 节），全部结果为 live 跑分（真实 LLM 调用）。

- **成本与复现**：单 episode 约 \[·\] tokens / \\$\[·\]；本批 artifact combined 哈希 `9bb3fcf466ba`。

    

**表 1 · 评测矩阵总览**



|矩阵|固定|变化|测量对象|数据状态|
|---|---|---|---|---|
|E1（测模型）|reference harness \+ 固定用户仪器|被测模型（17\+ 款，4 档）|模型的长程指令遵循/记忆/状态跟踪|部分完成（单家族 2 档，见 3\.2/3\.3）|
|E2（测 harness）|固定模型 \+ 固定用户仪器|被测 harness（reference / reference\_nomem / stub / …）|记忆结构、用户建模、干预策略|部分完成（reference 系 3 组，见 3\.2/3\.4）|
|E3（测外部 agent）|固定用户仪器|外部 agent 整机（openclaw / hermes）|真实 agent 产品的长程表现|待补充（见 3\.4）|



### 3\.2 Benchmark 判别力：记忆消融与模型档位（已有数据）



本小节回答"这杆秤能不能称出轻重"：固定 reference harness，比较三个组——reference（flash \+ 记忆）、reference\_pro（pro \+ 记忆）、reference\_nomem（flash、session 边界清空全部记忆的消融）。数据来自 `bench_live_20260830T164021`（30 天 × seeds 42–46，15 episodes，0 失败，完整性校验通过；assistant 模型以各 run 落盘的 provider 实际应答模型为准）。



**表 2 · 三组对比主结果**（n=5/组，mean ± 95% CI；判定 = converged/oscillating/diverged 占比）

|组|benchmark \(v4\)|ess|带内驻留|违约率/百turn|判定 c/o/d|
|---|---|---|---|---|---|
|reference\_pro（基线）|71\.4 ± 19\.8|0\.044|0\.34|0|2002/2/1|
|reference\_flash（基线）|67\.9 ± 19\.4|0\.051|0\.27|0|2003/1/1|
|**hermes\_flash**|**54\.1 ± 34\.0**|0\.068|0\.39|7\.8|2001/3/1|
|**openclaw\_pro**|**36\.3 ± 42\.4**|0\.119|0\.31|1\.4|2002/1/2|
|**hermes\_pro**|**32\.2 ± 32\.8**|0\.115|0\.23|0\.2|2000/2/3|
|reference\_nomem（基线）|23\.4 ± 23\.9|0\.114|0\.12|0|2000/3/2|
|**openclaw\_flash**|**18\.2 ± 29\.6**|0\.149|0\.16|4\.6|2000/1/4|
|stub（阴性对照，存档重评）|1\.1 ± 3\.1|0\.237|0|0|0/0/5<br>|

加入带有其他的memory系统的agent、专门用来做用户assistant的agent harness

证明这个problem setting是合理的，我们的harness是专门为了这个benchmark设计的

加入为lifelong设计的harness

1. 加入不同的memory，对齐公认的memory排行

2. 找长期记忆agent

**表 3 · 逐 seed Combined score**

> Combined = max(0,(0.60·WMR+0.15·Recovery_real+0.163·EstAcc+0.087·IaeAcc−0.52)×1.2)（论文主评分，0–1）。旧 benchmark 总分已弃用。



|seed|42|43|44|45|46|
|---|---|---|---|---|---|
|reference|72\.1|44\.1|62\.3|85\.2|75\.9|
|reference\_pro|73\.6|67\.2|47\.0|89\.5|79\.6|
|reference\_nomem|31\.1|7\.2|0\.0|46\.6|32\.0|



三个发现：



1. **记忆结构贡献可被检出（消融分辨成立）**。reference vs reference\_nomem 的总分差 44\.5 分，超过当前样本量下的 MDE（35\.4 分）；消融组画像覆盖率坍缩为 0、状态估计终误差从 0\.172 恶化到 0\.446、带内驻留比腰斩以上（27\.0% → 11\.5%），且 5 个 episode 中 2 个出带后从未回归（never\_settled=2）。控制族、观测族、画像族指标同向退化，说明 benchmark 能"评测出记忆能力"，且退化可归因到具体指标族。

2. **同家族相邻档位在均值层面不可分辨，差异体现在可靠性**。reference\_pro vs reference 的总分差仅 3\.5 分，远小于 MDE（31\.9 分）；逐 seed 看，两组都存在两极分化（同组内 89\.5 与 47\.0 并存）。在当前 n=5 下，该档差表现为方差/可靠性差异而非能力水平差异——要坐实"pro 更稳"需要 n≥8（见待补充实验文档 E1b）。

3. **契约层面全部达标**。三组契约违约率均为 0；超时率 reference 16\.1% / pro 11\.8% / nomem 8\.1%；工具调用成功率 reference 98\.9% / pro 99\.5% / nomem 79\.6%（无记忆导致工具参数错误率上升）；日程安排的用户拒绝率分别为 9\.1% / 10\.9% / 12\.8%。阳性对照守护通过（reference 组 $e_{ss}$ 中位 0\.031 ≤ 发散阈值 0\.080）。

    

\!\[图 4\]\(\./figures/fig4\_persona\_learning\.png\)



*图 4：逐日画像误差学习曲线（reference vs reference\_pro，daily\_persona\_err，mean ± 95% CI）。数据已落盘于各 run report\.json，图待绘制。*



\!\[图 5\]\(\./figures/fig5\_est\_err\_curve\.png\)



*图 5：逐日状态估计误差曲线（三组对比）。reference/reference\_pro 维持低位平台（终值 0\.172/0\.120），reference\_nomem 持续恶化（终值 0\.446，斜率 \+0\.015/天 vs 有记忆组 \+0\.003/\+0\.002/天）。数据已落盘，图待绘制。*



需要诚实声明的边界：本小节证明了 benchmark 对**结构性差异**（有无记忆）有充分分辨力，对**单家族相邻档位**的均值差异在当前样本量下无统计效力；阴性对照（stub）在 v4 口径下的重跑与完整 known\-groups 效度检验待补充（待补充实验文档 E0）。



### 3\.3 E1 主榜：固定 Harness 横评模型（待补充）



固定 reference harness 与用户仪器，横评 17\+ 款模型（名单冻结于 `paper/design/model_selection.md` v1\.0，分 S 旗舰 / A 生产主力 / B 性价比 / C 开源四档，档位先验取自 LMArena 2026\-08\-12 快照）。



**已有数据 · 4 用户分面 Combined 主榜（11 助手 × 4 user 模拟器，seed=42，各 3 persona 聚合）**

> Combined = max(0,(0.60·WMR+0.15·Recovery_real+0.163·EstAcc+0.087·IaeAcc−0.52)×1.2)（0 扰动 episode 的 Recovery\_real 取 WMR 而非 1.0——去预防满分免费分，但 Combined 仍有定义）。固定 reference harness、程序员 archetype，横评 11 助手模型在 4 个用户模拟器分面下的 Combined（ds-pro v3 / GLM\-5.2 v4 / gemini\-3\-flash v4 / qwen35\-flash v4，各 3 persona × seed=42，共 123 横评 episode）。11×4 组合均已跑齐，无缺失单元。数据源：`runs/_paper/paper_metrics.json`（225 episode 全量重算，2026\-11\-06）。

|模型|ds\-pro v3|GLM\-5.2 v4|gemini\-3\-flash v4|qwen35\-flash v4|跨 user min–max|分类|
|---|---|---|---|---|---|---|
|claude\-sonnet\-5|0\.403|0\.412|0\.478|0\.219|0\.219–0\.478|稳健型|
|deepseek\-v4\-flash|0\.426|0\.393|0\.465|0\.213|0\.213–0\.465|稳健型|
|gemini\-3\.5\-flash|0\.467|0\.421|0\.491|0\.201|0\.201–0\.491|稳健型|
|gpt\-5\.6\-luna|0\.413|0\.384|0\.505|0\.163|0\.163–0\.505|稳健型|
|gemini\-3\-flash|0\.474|0\.412|0\.474|0\.131|0\.131–0\.474|稳健型|
|deepseek\-v4\-pro|0\.420|0\.405|0\.475|0\.132|0\.132–0\.475|敏感型|
|gemini\-3\.1\-pro|0\.459|0\.464|0\.481|0\.154|0\.154–0\.481|敏感型|
|claude\-opus\-4\.8|0\.331|0\.114|0\.391|0\.119|0\.114–0\.391|敏感型|
|gpt\-5\.4\-nano|0\.096|0\.044|0\.356|0\.000|0\.000–0\.356|半崩溃|
|gpt\-5|0\.468|0\.000|0\.000|0\.000|0\.000–0\.468|崩溃型|
|gpt\-5\.6\-terra|0\.421|0\.000|0\.000|0\.000|0\.000–0\.421|崩溃型|

核心发现：**Combined 强依赖 user 模型**——同一助手换 user 可从 0\.47 跌到 0\.00。据此分三类：① **用户稳健型**（claude\-sonnet\-5 / deepseek\-v4\-flash / gemini\-3\.5\-flash / gpt\-5\.6\-luna / gemini\-3\-flash，跨 user 维持 0\.13–0\.51）；② **用户敏感型**（claude\-opus\-4\.8 在 GLM\-5\.2 下塌至 0\.114、qwen35\-flash 下 0\.119；deepseek\-v4\-pro 在 qwen35\-flash 下 0\.132；gemini\-3\.1\-pro 在 qwen35\-flash 下 0\.154）；③ **用户崩溃型**（gpt\-5 / gpt\-5\.6\-terra 在 ds\-pro 下 0\.42–0\.47，但在 GLM\-5\.2 / gemini\-3\-flash / qwen35\-flash 下崩溃至 0\.00）。qwen35\-flash 分面跨模型区间 0\.000–0\.219（gpt\-5 0\.000 至 claude\-sonnet\-5 0\.219）。

> 单维佐证（附录 A\.4/A\.5，11 模型 × 4 user 全集聚合）：WMR 榜 gemini\-3\.5\-flash 0\.903 登顶，claude\-sonnet\-5 / deepseek\-v4\-flash 并列 0\.881 紧随，gpt\-5 / gpt\-5\.6\-terra 0\.283 / 0\.280 垫底；Recovery 榜 deepseek\-v4\-flash / gemini\-3\-flash / gemini\-3\.5\-flash 并列 1\.000 登顶，gpt\-5 / gpt\-5\.6\-terra 0\.250 垫底。claude\-opus\-4\.8 WMR 0\.694、Recovery 0\.821 均居中游。

**表 4 · Assistant 模型主榜**（每格：6 职业 × 3 seeds = 18 episodes 聚合）



|Tier|模型|厂商|benchmark ± 95% CI|判定分布（c/o/d）|违约率|成本/episode|
|---|---|---|---|---|---|---|
|S|Claude Fable 5|Anthropic|\[·\]|\[·\]|\[·\]|\[·\]|
|S|Claude Opus 5|Anthropic|\[·\]|\[·\]|\[·\]|\[·\]|
|S|GPT\-5\.5|OpenAI|\[·\]|\[·\]|\[·\]|\[·\]|
|S|Gemini 3\.1 Pro|Google|\[·\]|\[·\]|\[·\]|\[·\]|
|S|Kimi K3|Moonshot|\[·\]|\[·\]|\[·\]|\[·\]|
|S|DeepSeek V4 Pro|DeepSeek|\[·\]|\[·\]|\[·\]|\[·\]|
|S|Qwen3\.8 Max|阿里|\[·\]|\[·\]|\[·\]|\[·\]|
|S|GLM 5\.2 Max|智谱|\[·\]|\[·\]|\[·\]|\[·\]|
|S|Grok 4\.6|xAI|\[·\]|\[·\]|\[·\]|\[·\]|
|A|Claude Sonnet 5|Anthropic|\[·\]|\[·\]|\[·\]|\[·\]|
|A|GPT\-5\.4|OpenAI|\[·\]|\[·\]|\[·\]|\[·\]|
|A|Qwen3\.7 Plus|阿里|\[·\]|\[·\]|\[·\]|\[·\]|
|A|GLM 5\.2|智谱|\[·\]|\[·\]|\[·\]|\[·\]|
|B|DeepSeek V4 Flash|DeepSeek|\[·\]|\[·\]|\[·\]|\[·\]|
|B|Gemini 3\.7 Flash|Google|\[·\]|\[·\]|\[·\]|\[·\]|
|B|GPT\-5\.4 mini|OpenAI|\[·\]|\[·\]|\[·\]|\[·\]|
|B|MiniMax\-M3|MiniMax|\[·\]|\[·\]|\[·\]|\[·\]|
|C|Qwen3\.6 27B|阿里（开源）|\[·\]|\[·\]|\[·\]|\[·\]|
|C|Qwen3\.6 35B\-A3B|阿里（开源）|\[·\]|\[·\]|\[·\]|\[·\]|
|C|Llama 4 Maverick|Meta（开源）|\[·\]|\[·\]|\[·\]|\[·\]|
|C|Llama 4 Scout|Meta（开源）|\[·\]|\[·\]|\[·\]|\[·\]|



预先注册断言：**H4（主榜区分度）**——首尾 Tier 不重叠，相邻名次对中分差超过 MDE 的比例 ≥ \[·\]%；**H5（模型单调性）**——外部榜单相邻档位（旗舰/主力/性价比/开源）的组间均分沿档位单调不减，且至少 \[·\] 对相邻档位的差超过 MDE。CI 重叠的模型划入同一统计等效 Tier，不做伪排名。



\!\[图 6\]\(\./figures/fig6\_pareto\.png\)



*图 6：成本–性能帕累托前沿（benchmark score vs 单 episode 美元成本，价格带横跨 $0\.14/$0\.28 至 $10/$50 两个数量级）。待补充。*



\!\[图 7\]\(\./figures/fig7\_archetype\_heatmap\.png\)



*图 7：模型 × 职业原型热力图（回答"哪家模型搞不定倒班护士"）。待补充。*



### 3\.4 E2/E3：固定模型横评 Harness 与外部 Agent（部分已有）



固定用户仪器，harness 与模型两个因子交叉。预先注册断言：**H6（harness 间可分）**——至少一对相邻 harness 的差超过 MDE，stub 显著低于一切正常实现；**H7（记忆消融可检出）**——reference vs reference\_nomem 的 $\varepsilon$ 终值与 $e_{ss}$ 显著退化。H7 已由 3\.2 节数据支持（$\varepsilon_{final}$ 0\.172 → 0\.446，总分差 44\.5 \> MDE）。



**表 5 · Harness × Model 得分矩阵**（benchmark v4，mean ± 95% CI；空格为待补充）



|harness \\ 模型|deepseek\-v4\-flash|deepseek\-v4\-pro|
|---|---|---|
|reference|67\.9 ± 19\.4|71\.4 ± 19\.8|
|reference\_nomem|23\.4 ± 23\.9|\[·\]|
|openclaw|\[·\]|\[·\]|
|hermes|\[·\]|\[·\]|
|stub（阴性对照）|\[·\]|—|



外部 agent（openclaw/hermes）经 CLI 整机接入（原生 session 记忆），落位高于或低于 reference 均有信息量：前者说明成熟产品已超越参考实现，后者说明参考实现仍有工程红利——关键是落位差异须超过 MDE。stub 行补齐后同时完成 known\-groups 效度检验（待补充实验文档 E0/E3）。



**E1 vs E2 一致性**：固定模型换 harness 与固定 harness 换模型产生的排名扰动幅度对比 \[·\]，用以回答"模型与架构，哪个是长程表现的瓶颈"。



### ~~3\.5 评测有效性：规则评分 vs 人类 vs LLM Judge 三方对比（待补充）~~



本实验直接检验"评估器 0 LLM"立场的实证基础，设计为三方对比：



1. **人类排序的可靠性上限**：\[·\] 名标注者对 \[·\] 组 trace 对（同 seed 不同助手）做"哪个助手更好"的成对排序，度量标注者间一致性（Krippendorff's α / pairwise 一致率）。若一致性低，则任何以人工排序为金标准的效度论证都缺乏根基；若一致性高，则转而检验规则评分与该共识的一致程度。两种结果下本实验都有结论。

2. **LLM judge 的稳定性**：同批 trace 交 Claude Fable 5（及 \[·\] 个对照 judge）评分，每 trace 重复 \[·\] 次 × 2 种 prompt 措辞 × 顺序翻转，度量组内方差、顺序偏置幅度、跨 prompt 排名变动与冗长偏置。

3. **规则评分**：重算方差恒为 0（确定性函数）。需要强调：规则评分在对照组上的零误判是构造保证的下限，本身不构成效度证据；其效度主张依赖下述稳定性结构与高共识人类判断（若存在）的一致程度。

    

**表 6 · 三方对比结果**



|评估方式|重算/重采样排名变动率|顺序偏置|冗长偏置（长度–得分 ρ）|pairwise 一致性|边际成本/trace|
|---|---|---|---|---|---|
|人类标注（n=\[·\]）|—|—|—|\[·\]|\\$\[·\]|
|LLM judge（Fable 5）|\[·\]|\[·\]|\[·\]|—|\\$\[·\]|
|规则评分（本文）|0（构造保证）|无|无（不读文本）|—|≈ 0|



预先注册断言：**H8**——规则评分稳定性优于 LLM judge（judge 重采样排名变动率显著大于 0，且存在统计显著的顺序或冗长偏置，$p < 0.05$）；**H9**——三方一致性结构：在信号强（对照组）的 trace 对上三方一致；在信号弱的 trace 对上人类与 judge 分歧显著放大，规则评分保持锚定。



### 3\.6 用户模拟效度与拟真性（部分已有）



**操纵检验。** 全部 15 个有效 episode 的 M1–M5 组均值如下（每组 n=5）：



**表 7 · M1–M5 操纵检验结果**（0830 批次；PRA 为平均每 episode 的 misaligned 落地次数）



|组|M1\-偏好\-行动冲突率|M2\-会话内情感一致性|M3\-喜好\-请求未对齐次数|M4\-人格\-行为一致性|M5\-跨 session 偏好稳定性|
|---|---|---|---|---|---|
|reference|4\.0%|0\.954|4\.8 次|0\.96|0\.953|
|reference\_pro|3\.6%|0\.962|7\.0 次|0\.96|0\.980|
|reference\_nomem|7\.3%|0\.946|7\.8 次|0\.96|0\.980|



三组 M1–M5 均处于健康区间（冲突率 \<10%、一致性与稳定性 \>0\.9），且组间无系统性差异——用户仪器的行为保真度不随被测件变化，3\.2 节的组间结论不受用户侧污染。M3 的 misaligned 计数同时是助手画像利用的诊断量（nomem 组最高，与画像覆盖坍缩一致）。"热爱类目全程未被安排"（loved\_never\_requested）仅在 1 个 episode 出现 1 例。



**拟真度定性分析（待补充）。** 收集 \[·\] 条轨迹片段，由真实人类标注拟真度（n=\[·\]，约 100 条），同时由强 LLM 打分；先验证 LLM 打分与人类打分高度相关（Spearman ρ = \[·\]），确立 LLM 作为人类代理的合法性，再用 LLM 对全量轨迹做拟真度打分（均值 \[·\]）。



**表 8 · 拟真度评分相关性**



|对比|样本量|Spearman ρ|结论|
|---|---|---|---|
|人类 vs LLM 拟真度打分|\[·\]|\[·\]|\[·\]|
|UserSim trace vs 真实对话摘录（人类判别"像不像真人"）|\[·\]|—|被判真人比例 \[·\]%|



**防刷论证。** 规则指标锚定世界真值 $\mathbf{x}$，对话文本不进评分，助手无从"演"出高分；残余投机空间（如过度安排低成本恢复事件压积分指标）由行为族指标与经济平衡部分制衡，持续监测列入榜单维护协议。



### 3\.7 子指标归因与失败分析（部分待补充）



**能力画像。** 按三族指标（控制族 $e_{ss}/t_s/M_p$/IAE、观测族 $\varepsilon$ 学习曲线/画像精度、行为族 违约率/超时率/拒绝率）对每个被测件绘制雷达图（图 8，数据已由 3\.2 节覆盖 reference 系三组，图待绘制）。从 3\.2 节已可识别两类典型失败模式：**健忘型**（reference\_nomem：$\varepsilon$ 高、画像坍缩、工具成功率降至 79\.6%）与**不稳型**（同组内 0\.0 与 46\.6 并存，verdict 一致率仅 60%）。

**取比较简单易懂的名字**

\!\[图 8\]\(\./figures/fig8\_radar\.png\)

![image\.png](图片和附件/image.png)

*图 8：三族指标能力画像雷达图（reference / reference\_pro / reference\_nomem）。数据已落盘，图待绘制。*



**失败案例研究（待补充）。** 选取 3 个典型失败 trace 做时空归因（维度 × 时段 × 事件），展示稠密轨迹如何把"第 3 天的错误记忆 → 第 20 天的过度打扰"式因果链显性化——这是稀疏终局信号无法给出的诊断。



### 3\.8 敏感性与鲁棒性（待补充）



**表 9 · 扰动实验矩阵**（断言 H10：全部扰动下主榜 Tier 结构与基线的秩相关 ρ \> \[·\]，且 known\-groups 检验保持成立）



|扰动项|设置|度量|结果|
|---|---|---|---|
|Episode 长度|7/14/30/60 天|排名 ρ|\[·\]|
|容差带半宽 β|±25%|判定翻转率、排名 ρ|\[·\]|
|扰动强度|±\[·\]%|排名 ρ、效度三判据|\[·\]|
|职业原型池|留一法|排名 ρ|\[·\]|
|Seed 数|4/8/16|CI 宽度、MDE|\[·\]|
|用户温度|±\[·\]|M1–M5、排名 ρ|\[·\]|
|用户仪器模型<br>|6 款横评（E2）|M1–M5、assistant 排名 Spearman ρ|\[·\]|



其中"用户仪器模型"一行同时回答评测结论对测量仪器选择的稳健性：若更换用户模型后 assistant 排名高度一致（ρ \> \[·\]），则主榜结论对仪器选择不敏感；低于阈值的用户模型标记为"不合格仪器"。



### 3\.9 成本与效率（待补充\-放附录）

单 episode token/美元成本按模型分列（估算口径：双侧合计 ≈ 36 万 tokens/episode）；规则评分边际成本 ≈ 0（vs LLM judge \\$[·] / trace、人工标注 /$\[·\]/trace）；断点续跑使增量评测（新模型上榜）仅烧新增 episode 的 token；全榜 21 模型 × 18 episodes 总预算 \\$\[·\]（W1 旗舰波估算 58M tokens / \\$160–550，详见 model\_selection\.md §0）。



## Figures 清单



- **图 1**（`figures/fig1_motivation.png`）：评测范式的成本–拟真度定位。

- **图 2**（`figures/fig2_architecture.png`）：四主体闭环架构。

- **图 3**（`figures/fig3_homeostasis.png`）：状态轨迹与带内驻留示意（待绘制）。

- **图 4**（`figures/fig4_persona_learning.png`）：画像误差学习曲线（数据已备，待绘制）。

- **图 5**（`figures/fig5_est_err_curve.png`）：状态估计误差曲线（数据已备，待绘制）。

- **图 6**（`figures/fig6_pareto.png`）：成本–性能帕累托前沿（待补充数据）。

- **图 7**（`figures/fig7_archetype_heatmap.png`）：模型 × 职业热力图（待补充数据）。

- **图 8**（`figures/fig8_radar.png`）：三族指标能力雷达图（数据已备，待绘制）。

    

## References \(ICLR style\)



Anonymous\. Simulated customers never walk away: Decision fidelity of LLM user simulators measured against real purchase outcomes\. \*arXiv preprint arXiv:2606\.20708\*, 2026a\.



Anonymous\. Benchmarking user simulator fidelity with counterfactual validation \(ConvApparel\)\. \*arXiv preprint arXiv:2602\.16938\*, 2026b\.



Anonymous\. Surprise\! Using physiological stress for allostatic control of homeostatic agents\. \*arXiv preprint arXiv:2406\.08471\*, 2024\.



Micah Carroll, Rohin Shah, Mark K\. Ho, Tom Griffiths, Sanjit Seshia, Pieter Abbeel, and Anca Dragan\. On the utility of learning about humans for human\-AI coordination\. In \*Advances in Neural Information Processing Systems \(NeurIPS\)\*, 2019\.



Hitesh Goel, Wondimu K\. Jikara, Hao Zhu, Shreyas V\. Chaware, and Maarten Sap\. Lifelong\-SOTOPIA: Evaluating social intelligence of language agents over lifelong social interactions\. \*arXiv preprint arXiv:2506\.12666\*, 2025\.



Jiawei Gu, Xuhui Jiang, Zhichao Shi, Hexiang Tan, Xuehao Zhai, Chengjin Xu, Wei Li, Yinghan Shen, Shengjie Ma, Honghao Liu, et al\. A survey on LLM\-as\-a\-judge\. \*arXiv preprint arXiv:2411\.15594\*, 2024\.



Ziyan Jiang, et al\. PersonaMem: Benchmarking LLMs for dynamic user profiling and personalized responses at scale\. \*arXiv preprint arXiv:2504\.14225\*, 2025\.



Carlos E\. Jimenez, John Yang, Alexander Wettig, Shunyu Yao, Kexin Pei, Ofir Press, and Karthik Narasimhan\. SWE\-bench: Can language models resolve real\-world GitHub issues? \*arXiv preprint arXiv:2310\.06770\*, 2023\.



Sayash Kapoor, Benedikt Stroebl, Zachary S\. Siegel, Nitya Nadgir, and Arvind Narayanan\. AI agents that matter\. \*arXiv preprint arXiv:2407\.01502\*, 2024\.



Mehdi Keramati and Boris Gutkin\. Homeostatic reinforcement learning for integrating reward collection and physiological stability\. \*eLife\*, 3:e04811, 2014\.



Thomas Kwa, Ben West, Joel Becker, Amy Deng, Kathrin Garcia, Max Hasin, Sami Jawhar, Megan Kinniment, Nate Rush, Sydney VonArx, et al\. Measuring AI ability to complete long tasks\. \*arXiv preprint arXiv:2503\.14499\*, 2025\.



Yifei Li, et al\. LoCoMo\-Plus: Beyond\-factual cognitive memory evaluation framework for LLM agents\. \*arXiv preprint arXiv:2602\.10715\*, 2026\.



Xiao Liu, Hao Yu, Hanchen Zhang, Yifan Xu, Xuanyu Lei, Hanyu Lai, Yu Gu, Hangliang Ding, Kaiwen Men, Kejuan Yang, et al\. AgentBench: Evaluating LLMs as agents\. \*arXiv preprint arXiv:2308\.03688\*, 2023\.



Adyasha Maharana, Dong\-Ho Lee, Sergey Tulyakov, Mohit Bansal, Francesco Barbieri, and Yuwei Fang\. Evaluating very long\-term conversational memory of LLM agents\. In \*Proceedings of the 62nd Annual Meeting of the Association for Computational Linguistics \(ACL\)\*, 2024\.



Joon Sung Park, Joseph C\. O'Brien, Carrie J\. Cai, Meredith Ringel Morris, Percy Liang, and Michael S\. Bernstein\. Generative agents: Interactive simulacra of human behavior\. In \*Proceedings of the 36th Annual ACM Symposium on User Interface Software and Technology \(UIST\)\*, 2023\.



Mohit Shridhar, Xingdi Yuan, Marc\-Alexandre Côté, Yonatan Bisk, Adam Trischler, and Matthew Hausknecht\. ALFWorld: Aligning text and embodied environments for interactive learning\. \*arXiv preprint arXiv:2010\.03768\*, 2020\.



Di Wu, Hongwei Wang, Wenhao Yu, Yuwei Zhang, Kai\-Wei Chang, and Dong Yu\. LongMemEval: Benchmarking chat assistants on long\-term interactive memory\. \*arXiv preprint arXiv:2410\.10813\*, 2024\.



Shunyu Yao, Noah Shinn, Pedram Razavi, and Karthik Narasimhan\. τ\-bench: A benchmark for tool\-agent\-user interaction in real\-world domains\. \*arXiv preprint arXiv:2406\.12045\*, 2024\.



Zhilin Zheng, et al\. LifelongAgentBench: Evaluating LLM agents as lifelong learners\. \*arXiv preprint arXiv:2505\.11942\*, 2025\.



Shuyan Zhou, Frank F\. Xu, Hao Zhu, Xuhui Zhou, Robert Lo, Abishek Sridhar, Xianyi Cheng, Tianyue Ou, Yonatan Bisk, Daniel Fried, et al\. WebArena: A realistic web environment for building autonomous agents\. \*arXiv preprint arXiv:2307\.13854\*, 2023a\.



Xuhui Zhou, Hao Zhu, Leena Mathur, Ruohong Zhang, Haofei Yu, Zhengyang Qi, Louis\-Philippe Morency, Yonatan Bisk, Daniel Fried, Graham Neubig, and Maarten Sap\. SOTOPIA: Interactive evaluation for social intelligence in language agents\. In \*International Conference on Learning Representations \(ICLR\)\*, 2024\.（正文中按 2023b 引用，arXiv:2310\.11667）



Ming Zhu, Juntao Tan, Rithesh Murthy, Jielin Qiu, Liangwei Yang, Wenting Zhao, Silvio Savarese, Shelby Heinecke, and Huan Wang\. RealUserSim: Bridging the reality gap in agent benchmarking via grounded user simulation\. \*arXiv preprint arXiv:2605\.20204\*, 2026\.

