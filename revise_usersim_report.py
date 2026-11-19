from pathlib import Path
from bs4 import BeautifulSoup
from copy import deepcopy

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "usersim-report.html"
OUTPUT = ROOT / "usersim-report-revised.html"

src = BeautifulSoup(SOURCE.read_text(encoding="utf-8"), "html.parser")
old_main = src.find("main")
figs = old_main.find_all("div", class_="fig")
tables = old_main.find_all("table")
references = old_main.find("div", class_="footnote").find("ol")
css = src.style.string
css += """
  h5 { font-size: 15px; margin: 22px 0 8px; }
  .keywords { font-size: 14px; color: var(--ink-soft); }
  .section-note { font-size: 13.5px; color: var(--ink-faint); }
  .cap { clear: both; }
  @media print {
    nav.toc { display: none; }
    main { padding: 0; }
    aside.note, aside.note-block { float: none; width: auto; margin: 12px 0; }
  }
"""

doc = BeautifulSoup(f'''<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>UserSim：面向长期个人助手的持续交互仿真评测</title>
<style>{css}</style></head><body><div class="layout">
<nav class="toc"><div class="toc-title">目录</div></nav><main></main>
</div></body></html>''', "html.parser")
nav = doc.find("nav")
main = doc.find("main")


def add(parent, html):
    frag = BeautifulSoup(html, "html.parser")
    for node in list(frag.contents):
        parent.append(node)


def add_note(parent, tag, html):
    aside = doc.new_tag("aside", attrs={"class": "note"})
    add(aside, f'<span class="note-tag">{tag}</span>{html}')
    parent.append(aside)
    return aside


def section(sec_id, number, title):
    sec = doc.new_tag("section", id=sec_id)
    add(sec, f'<h2><span class="num">{number}</span>{title}</h2>')
    main.append(sec)
    return sec


def add_figure(parent, index, label, caption, svg_title=None, note=None):
    fig = deepcopy(figs[index])
    if svg_title:
        first_text = fig.find("svg").find("text")
        if first_text:
            first_text.string = svg_title
    parent.append(fig)
    cap = doc.new_tag("div", attrs={"class": "cap"})
    add(cap, f"<b>{label}</b> {caption}")
    parent.append(cap)
    if note:
        tag, html = note
        add_note(parent, tag, html)
    return fig


def add_svg_figure(parent, svg_markup, label, caption, note=None):
    fig = doc.new_tag("div", attrs={"class": "fig"})
    add(fig, svg_markup)
    parent.append(fig)
    cap = doc.new_tag("div", attrs={"class": "cap"})
    add(cap, f"<b>{label}</b> {caption}")
    parent.append(cap)
    if note:
        tag, html = note
        add_note(parent, tag, html)
    return fig


def add_table(parent, index):
    table = deepcopy(tables[index])
    parent.append(table)
    return table


nav_items = [
    ("abstract", "摘要", 0),
    ("intro", "1 引言", 0),
    ("related-work", "2 相关工作", 0),
    ("rw-memory", "2.1 长期记忆与用户建模", 2),
    ("rw-interactive", "2.2 交互式任务智能体评测", 2),
    ("rw-user", "2.3 生成式用户模拟与情感交互", 2),
    ("rw-homeostasis", "2.4 稳态建模与轨迹评价", 2),
    ("method", "3 方法", 0),
    ("formalization", "3.1 问题定义与系统概述", 2),
    ("user-model", "3.2 模拟用户", 2),
    ("world-dynamics", "3.3 世界动态", 2),
    ("assistant-interface", "3.4 助手与接入接口", 2),
    ("evaluation", "3.5 评价指标与模拟诊断", 2),
    ("setup", "4 实验设置", 0),
    ("results", "5 结果", 0),
    ("discussion", "6 讨论", 0),
    ("limitations", "7 局限性", 0),
    ("conclusion", "8 结论", 0),
    ("references", "参考文献", 0),
    ("appendix-a", "附录 A 实现细节", 0),
    ("appendix-b", "附录 B 补充结果", 0),
    ("appendix-c", "附录 C 辅助诊断指标", 0),
    ("meta-review", "批注汇总：投稿前必查事项", 0),
]
for href, text, level in nav_items:
    a = doc.new_tag("a", href=f"#{href}")
    if level:
        a["class"] = f"l{level}"
    a.string = text
    nav.append(a)

# Title
add(main, '''
<header class="hero">
  <div class="kicker">UserSim · A Rule-Grounded Benchmark for Longitudinal Personal Assistant Evaluation</div>
  <h1>UserSim：面向长期个人助手的<br>持续交互仿真评测</h1>
  <p class="subtitle">将持续用户状态、自然语言求助与可执行行动连接起来，追踪并复核个人智能体行为的跨会话后果。</p>
  <div class="meta"><span>结构与语言深度修改版</span><span>规则世界 · 模拟用户 · 确定性评价</span></div>
</header>
''')
add_note(main, "投稿信息", "正文尚缺作者、单位、联系方式与目标会议所需的匿名化信息；提交前应按模板补齐，并将中英文标题与摘要保持一致。")

# Abstract
sec = section("abstract", "·", "摘要")
add(sec, '''
<p class="lead">长期个人助手需要在跨会话交互中理解用户，并通过行动持续改善用户状态。现有长期记忆与交互式智能体基准分别侧重历史信息利用和单次任务完成，难以评价当前决策对后续用户状态与需求的持续影响。我们提出 UserSim，一个由规则世界与大语言模型模拟用户构成的持续交互评测框架。规则世界维护心情、精力、饱腹感和压力，并依据时间、外部事件和助手安排更新状态；模拟用户仅接收语义化状态摘要，自主决定是否求助以及如何表达；评估器根据执行日志确定性计算健康状态维持率（WMR）、扰动恢复率（Recovery）和用户理解分（UUS），不使用语言模型裁判。实验覆盖多组助手模型、用户模拟器、人格以及记忆与接入配置。结果表明，该框架能够区分预设控制策略，并揭示助手表现对用户模拟器、人格和会话频率的敏感性；但在当前单种子设置下，跨条件排名尚不稳健，记忆收益也未得到稳定支持。UserSim 为研究跨会话行动的长期后果提供了可复现的实验环境，其外部效度与排名可靠性仍需多种子实验和真人研究进一步验证。</p>
<p class="keywords"><strong>关键词：</strong>个人智能体；用户模拟；长期交互；稳态调节；基准评测</p>
''')
add_note(sec, "摘要更新", "当前摘要按已有单种子证据降调。补跑多种子后，应更新实验规模、统计区间和结论强度；不要加入“首个”“最优”或“保真度满分”等未经验证的表述。")

# Introduction
sec = section("intro", "01", "引言")
add(sec, '''
<p>个人智能体需要在持续使用中理解用户，并将积累的认识转化为有效的建议与行动。记住用户偏好只是其中一个环节：助手还需要结合用户当前的精力、情绪和日程约束选择合适的安排，并根据此前行动的结果调整后续决策。因此，个人智能体评测不能只看孤立回答或单次任务结果，还应考察包含模型、记忆和工具执行机制的完整系统能否在持续交互中提供有效帮助。</p>
<p>现有评测从长期记忆和动态交互两个方向推进了这一目标。LoCoMo [7] 与 LongMemEval [8] 考察智能体能否从多会话历史中提取、更新和推理用户信息；τ-bench [1]、τ²-bench [2] 和 UserBench [3] 通过模拟用户与可执行环境，评测需求澄清、偏好发现和任务协作。然而，要判断智能体在持续使用中是否有效，还需要将这些能力与行动的长期后果联系起来：当前决策应能改变用户后续的状态、需求和互动条件。</p>
<p>固定轨迹难以直接检验这种联系。即使数据包含跨会话状态变化，后续用户消息也不会随当前被测智能体的实际行为而改变，不同策略因而可能面对相同的预设未来。交互式模拟恢复了动态反馈，但长期评价还需要明确反馈对应的状态变化及其持续时间。例如，一项恢复活动首次安排时可能有效，反复推荐后却因习惯化而收益下降；一次不合适的安排也可能使疲劳或压力延续到后续会话。若不保留这些后果，评测就难以区分单次合理建议与长期有效策略。</p>
<p>近期研究已开始将用户内部状态和交互体验纳入评价。EmoHarbor [4] 从模拟用户的内部过程出发评价个性化情感支持；τ-Emotion-Bench [5] 允许用户因累积不满而退出交互；ES-MemEval [6] 利用包含演变用户状态的多会话数据评测长期记忆。在此基础上，本文关注一个具体问题：<strong>如何将持续用户状态、自然语言求助和可执行行动连接起来，使智能体行为的跨会话后果能够被追踪、比较与复核？</strong></p>
<p>为此，我们提出 <strong>UserSim</strong>，一个面向个人智能体的持续交互仿真评测框架。UserSim 由规则世界、语言模型驱动的模拟用户、被测智能体和规则评估器构成。规则世界维护心情、精力、饱腹感和压力，通过时间推进、日常作息、外部事件与活动执行更新状态，并据此产生动态需求。活动效果受人格、偏好和习惯化影响，使同一安排在不同用户或不同时间具有不同收益。该设计借鉴稳态调节思想 [9]，将持续帮助建模为在时间、预算和日程约束下改善用户状态的序贯决策问题。默认评测覆盖 30 个模拟日、每日 4 个时段；单次会话最多 20 轮，用户状态、活动历史和智能体记忆跨会话保留。</p>
<p>UserSim 在规则层与语言模型层之间明确划分职责。规则层维护状态与需求，模拟用户接收语义化感受摘要，自行决定是否求助、选择意图类型并组织表达。被测智能体根据用户发言、交互历史和工具结果理解需求，随后提出并执行活动安排。活动可行性及其状态效果由世界规则结算，成为后续互动的条件。当前框架中的数值状态主要通过活动、时间和事件演化，对话中的接受、拒绝及情绪反馈由模拟用户生成。因此，本文研究的长期效果主要体现为智能体安排对持续用户状态的累积影响，而非真实对话对心理状态的因果效应。</p>
<p>我们同时评价行动结果与用户理解过程。接口要求智能体在回复之外提交结构化的状态和画像估计，评估器据此计算估计误差及其变化，并从状态轨迹计算带内驻留和扰动恢复情况。所有主指标均可从日志确定性重算，无需语言模型裁判。需要强调的是，这些指标刻画的是给定仿真设定下的表现；状态维持指标与真实主观满意度的对应关系仍需真人数据校准。</p>
<p>本文贡献包括以下三个方面：</p>
<ul class="tight">
  <li><strong>持续交互评测环境。</strong> 将规则维护的状态与需求、自然语言互动和可执行活动连接起来，保留跨会话行动后果，支持比较不同模型、记忆与工具执行配置。</li>
  <li><strong>基于状态轨迹的确定性评价。</strong> 以健康状态维持和扰动恢复刻画行动结果，以用户理解分及结构化估计刻画用户建模过程，并配套世界动态与模拟用户一致性诊断。</li>
  <li><strong>可复核的实验与接入框架。</strong> 提供统一接口、参数化画像与扰动、种子流派生和日志重算工具；通过多组探索性实验识别用户模拟器、人格和会话频率对结论的影响及其边界。</li>
</ul>
''')

# Related work
sec = section("related-work", "02", "相关工作")
add(sec, '''
<h3 id="rw-memory">2.1 长期记忆与用户建模</h3>
<p>长期记忆基准研究智能体能否利用跨会话信息支持个性化服务。LoCoMo [7] 基于人物设定和时间事件构建长程对话，通过问答、事件总结与对话生成评测记忆能力。LongMemEval [8] 覆盖信息提取、多会话推理、时间推理、知识更新和适当弃答。ES-MemEval [6] 将评价扩展到长期情感支持，关注隐含披露、信息冲突与演变用户状态。</p>
<p>上述工作主要检验智能体对既有历史的理解与利用。UserSim 进一步考察这种理解如何影响后续决策：不同判断产生不同活动安排，活动执行改变用户状态，并影响未来需求。因此，框架同时记录状态与画像估计、活动执行结果和后续状态轨迹，将信息记忆、用户理解与行动效果联系起来。被测对象也包含智能体自身的记忆机制，以支持完整系统比较和记忆消融分析。</p>
<h3 id="rw-interactive">2.2 交互式任务智能体评测</h3>
<p>交互式基准将评价范围扩展到用户、智能体和环境之间的任务过程。τ-bench [1] 使用语言模型模拟用户，通过业务规则和工具接口约束交互，并比较最终数据库状态与目标状态以判断任务完成情况。τ²-bench [2] 允许用户与智能体共同操作共享环境，考察双方协调与执行能力。UserBench [3] 通过逐步披露隐含偏好，评测智能体能否主动澄清需求并选择符合用户意图的方案。</p>
<p>UserSim 延续这一交互闭环，并将状态连续性延伸到多次会话。会话结束后，用户状态、既有日程和活动历史继续影响后续需求，活动收益也随状态与习惯化程度变化。因而，评测关注智能体能否将对用户的认识用于一系列相互关联的安排。与以任务终态为主的评价相比，UserSim 更强调跨会话状态轨迹；交互轮数和运行耗时则作为辅助统计报告。</p>
<h3 id="rw-user">2.3 生成式用户模拟与情感交互</h3>
<p>生成式模拟为自然、多样的交互提供了基础。Generative Agents [10] 结合记忆、反思和规划，在交互沙盒中生成个体活动与社会行为。EmoHarbor [4] 通过多个专门角色模拟用户内部过程，并从用户视角评价个性化情感支持。τ-Emotion-Bench [5] 在保持任务目标不变的条件下引入情绪差异，允许用户基于累积不满终止交互；其情绪条件在单次任务内固定，具体表达随交互历史变化。</p>
<p>UserSim 采用规则状态与生成式行为相结合的方式。状态和需求由规则层维护，语言模型保留是否求助、意图选择及语言表达的决策空间。规则结算使活动结果具有明确依据，但用户语言行为仍可能偏离设定。因此，框架另外检查偏好遵循、情感连贯与跨会话一致性，以发现限定类型的模拟失配。这些检查用于评价模拟器是否遵循设定，不能据此认定其行为已经准确代表真实用户。</p>
<h3 id="rw-homeostasis">2.4 稳态建模与基于轨迹的评价</h3>
<p>稳态调节为描述持续需求提供了一种计算视角。Keramati 和 Gutkin [9] 将内部生理状态与奖励联系起来，研究行为如何补偿偏离目标状态的变化。这一研究为 UserSim 的状态漂移与恢复提供了建模启发。我们在生活规划环境中显式定义时间、扰动和活动的作用，使状态维持成为可重复测量的目标。具体状态维度、作用参数和目标区间属于仿真环境的设计假设，其心理解释需要独立验证。</p>
<p>评价方法方面，Zheng 等 [11] 发现，语言模型裁判能够与人类偏好取得较高一致性，同时仍受到位置、冗长和自我增强等偏差影响。τ-bench [1] 则通过环境结果提供可验证的任务判定。UserSim 将基于执行记录的评价应用于跨会话状态轨迹和结构化用户估计，支持在同一日志上确定性重算指标。多种子评测用于分析给定仿真分布内的表现与波动；其可重复性和可追溯性为方法比较提供基础，而真实用户效度仍需后续校准。</p>
''')

# Method
sec = section("method", "03", "方法")
add(sec, '<p class="lead">本节先定义持续交互与状态更新，再介绍模拟用户、世界动态、助手接口和评价指标。规则层负责可复现的状态与评价真值，语言模型负责模拟用户的交互决策和表达。</p>')
add(sec, '<h3 id="formalization">3.1 问题定义与系统概述</h3>')
add(sec, '''
<p>UserSim 由四个组件构成闭环：<strong>World</strong> 以规则维护状态向量、时钟、天气、需求、事件和结算器；<strong>UserAgent</strong> 由语言模型驱动，根据人格和语义化感受决定是否求助并生成发言；<strong>AssistantAgent</strong> 是被测系统，每轮回复需同时给出对用户状态与画像的结构化估计；<strong>Evaluator</strong> 离线读取日志并计算指标，不回写世界。Runner 是唯一的流程组装点，负责在组件之间传递符合接口契约的观测与动作。</p>
''')
add_figure(sec, 0, "图 1", "UserSim 的组件与信息流。World 持有状态真值，模拟用户仅接收语义化感受，被测助手通过工具调用间接影响状态，Evaluator 根据日志离线重算指标。", "UserSim 四组件闭环与不对称观测")
add(sec, '''
<p>我们将持续帮助抽象为具有不对称观测的序贯决策问题，并用稳态调节描述评价目标。为统一符号，使用 ⟨S, A, T, O, R⟩ 分别表示环境状态、联合动作、状态转移、观测和评价函数。该表示强调两类智能体看到的信息不同；评价函数用于离线分析，不等同于训练环境中的在线奖励。</p>
<table>
  <tr><th>分量</th><th>定义</th><th>UserSim 中的实例</th></tr>
  <tr><td><strong>S</strong> 状态</td><td>用户状态、习惯化历史、日程与外部环境</td><td>x = [valence, energy, satiety, stress] ∈ [0,1]⁴；相关历史随 episode 保留</td></tr>
  <tr><td><strong>A</strong> 联合动作</td><td>A = (a_user, a_asst)</td><td>用户决定是否会话及如何表达；助手生成回复、结构化估计与工具调用</td></tr>
  <tr><td><strong>T</strong> 转移</td><td>时间、外部事件、助手活动与状态耦合共同更新环境</td><td>由 settle_slot 按固定顺序结算，随机事件由独立种子流生成</td></tr>
  <tr><td><strong>O</strong> 观测</td><td>o_user ≠ o_asst ≠ 完整环境状态</td><td>用户见 felt_state；助手见对话、目录和工具结果；真值仅 World 与 Evaluator 可见</td></tr>
  <tr><td><strong>R</strong> 评价</td><td>对完整状态轨迹与行为日志的离线度量</td><td>WMR、Recovery、UUS 及辅助诊断，不使用语言模型裁判</td></tr>
</table>
<div class="formula">x<sub class="sub">t+1</sub> = clip₀¹ ( x<sub class="sub">t</sub> + NaturalDrift(x<sub class="sub">t</sub>, t) + WorldEventFx(E<sub class="sub">t</sub>) + AssistantControlFx(A<sub class="sub">t</sub>) + ValenceCoupling(x<sub class="sub">t</sub>) )</div>
<p>与单次任务评价不同，状态及其历史不会在每个会话后重置。若需要马尔可夫描述，可将习惯化、在途事件和必要记忆一并纳入增广状态；本文不依赖“记忆天然破坏马尔可夫性”或“持续状态必然导致非平稳”之类的额外假设。</p>
<p>评价目标借鉴稳态调节 [9]：助手应在扰动和日常消耗下，使用户状态尽可能停留在预设目标区间附近。令 C<sub>d</sub> = [l<sub>d</sub>, u<sub>d</sub>] 为维度 d 的目标区间，dist(x<sub>d</sub>, C<sub>d</sub>) = max(l<sub>d</sub> − x<sub>d</sub>, 0, x<sub>d</sub> − u<sub>d</sub>)。当所有维度均满足 dist(x<sub>d</sub>, C<sub>d</sub>) ≤ β 时，该时刻记为带内；默认 β = 0.10。该定义同时适用于单向上界或下界约束以及饱腹感的双侧约束。</p>
<table>
<tr><th>维度</th><th>目标区间 C<sub>d</sub></th><th>β = 0.10 时的 WMR 判定区间</th><th>约束方向</th></tr>
<tr><td>valence 心情</td><td class="mono">[0.72, 1.00]</td><td class="mono">[0.62, 1.00]</td><td>低于下界时计偏差</td></tr>
<tr><td>energy 精力</td><td class="mono">[0.70, 1.00]</td><td class="mono">[0.60, 1.00]</td><td>低于下界时计偏差</td></tr>
<tr><td>satiety 饱腹感</td><td class="mono">[0.30, 0.70]</td><td class="mono">[0.20, 0.80]</td><td>双侧约束</td></tr>
<tr><td>stress 压力</td><td class="mono">[0.00, 0.30]</td><td class="mono">[0.00, 0.40]</td><td>高于上界时计偏差</td></tr>
</table>
<p>世界动力学另使用参考点 x* = (0.72, 0.70, 0.65, 0.30)。动力学参考点与评价目标区间承担不同功能，不应混写为同一“健康带”。WMR 的实际判定以评价代码和版本化配置为准。</p>
''')
add_note(sec, "形式化修订", "旧稿把 DEC-POMDP 描述为通常要求 episode 结束即状态归零，并认为状态增广无法吸收习惯化，这两点均不严谨。现改为更稳妥的“不对称观测序贯决策 + 稳态调节”表述；如仍需使用 DEC-POMDP 名称，应补充完整状态、联合观测与转移假设，并删除未经证明的新颖性声明。")
add_note(sec, "P0 · 指标口径核验", "旧稿同时出现 satiety 目标区间 [0.30,0.70]、配置 [0.50,0.90]、参考点 0.65 及容差后区间 [0.20,0.80]。本版按旧稿 WMR 阈值表暂统一为“目标 [0.30,0.70] + β=0.10 → 判定 [0.20,0.80]”。投稿前必须回查 paper_metrics.py、contracts/metrics.py 与各批次配置；若实际代码不同，应统一正文并重算全部结果。")

add(sec, '<h3 id="user-model">3.2 模拟用户</h3>')
add(sec, '''
<h4 id="user-structure">3.2.1 基本结构与信息边界</h4>
<p>模拟用户负责人格条件下的意图生成、会话决策和自然语言表达，不直接生成或修改状态真值。每个 slot 中，用户模型依次决定是否产生意图、是否开启会话以及如何回应助手。规则世界仅向其提供语义化感受摘要 felt_state、天气、当前事件和记忆，不提供数值状态或需求强度，从而减少数值泄漏和直接篡改评分状态的通道。</p>
''')
add_svg_figure(sec, '''
<svg viewBox="0 0 900 360" xmlns="http://www.w3.org/2000/svg" font-family="inherit">
<defs><marker id="ua-basic" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto"><path d="M0,0 L7,3 L0,6 Z" fill="#64748b"/></marker></defs>
<text x="450" y="24" text-anchor="middle" font-size="14" font-weight="700" fill="#1f2937">模拟用户的基本结构与信息流</text>
<rect x="35" y="52" width="250" height="82" rx="10" fill="#eaf1ff" stroke="#2f6df6" stroke-width="1.3"/>
<text x="160" y="76" text-anchor="middle" font-size="12" font-weight="700" fill="#2f6df6">冻结人格与偏好</text>
<text x="160" y="98" text-anchor="middle" font-size="10.5" fill="#1f2937">NEO-PI-R 30 细分面 · 活动偏好</text>
<text x="160" y="117" text-anchor="middle" font-size="10" fill="#64748b">职业原型 · 表达直白度</text>
<rect x="325" y="52" width="250" height="82" rx="10" fill="#eafaf4" stroke="#2e8b6f" stroke-width="1.3"/>
<text x="450" y="76" text-anchor="middle" font-size="12" font-weight="700" fill="#2e8b6f">语义化观测</text>
<text x="450" y="98" text-anchor="middle" font-size="10.5" fill="#1f2937">felt_state · 天气 · 当前事件</text>
<text x="450" y="117" text-anchor="middle" font-size="10" fill="#b45309">不包含数值状态 x 或需求强度</text>
<rect x="615" y="52" width="250" height="82" rx="10" fill="#fef3c7" stroke="#d4a017" stroke-width="1.3"/>
<text x="740" y="76" text-anchor="middle" font-size="12" font-weight="700" fill="#b45309">用户侧记忆</text>
<text x="740" y="98" text-anchor="middle" font-size="10.5" fill="#1f2937">最近 8 个会话摘要 · 近期发言</text>
<text x="740" y="117" text-anchor="middle" font-size="10" fill="#64748b">跨会话提供上下文与重复检测</text>
<line x1="160" y1="134" x2="160" y2="184" stroke="#64748b" stroke-width="1.2" marker-end="url(#ua-basic)"/>
<line x1="450" y1="134" x2="450" y2="184" stroke="#64748b" stroke-width="1.2" marker-end="url(#ua-basic)"/>
<line x1="740" y1="134" x2="740" y2="184" stroke="#64748b" stroke-width="1.2" marker-end="url(#ua-basic)"/>
<rect x="45" y="188" width="230" height="82" rx="10" fill="#ffffff" stroke="#2f6df6" stroke-width="1.4"/>
<text x="160" y="214" text-anchor="middle" font-size="12.5" font-weight="700" fill="#2f6df6">① plan_slot</text>
<text x="160" y="237" text-anchor="middle" font-size="10.5" fill="#1f2937">生成 0–3 条意图</text>
<text x="160" y="256" text-anchor="middle" font-size="10" fill="#64748b">需求类型 · 明确或模糊表达</text>
<rect x="335" y="188" width="230" height="82" rx="10" fill="#ffffff" stroke="#2f6df6" stroke-width="1.4"/>
<text x="450" y="214" text-anchor="middle" font-size="12.5" font-weight="700" fill="#2f6df6">② decide_open</text>
<text x="450" y="237" text-anchor="middle" font-size="10.5" fill="#1f2937">决定是否开启会话</text>
<text x="450" y="256" text-anchor="middle" font-size="10" fill="#64748b">人格 · 感受 · 当前意图</text>
<rect x="625" y="188" width="230" height="82" rx="10" fill="#ffffff" stroke="#2f6df6" stroke-width="1.4"/>
<text x="740" y="214" text-anchor="middle" font-size="12.5" font-weight="700" fill="#2f6df6">③ speak</text>
<text x="740" y="237" text-anchor="middle" font-size="10.5" fill="#1f2937">生成自然语言回应</text>
<text x="740" y="256" text-anchor="middle" font-size="10" fill="#64748b">维持人格与会话一致性</text>
<line x1="275" y1="229" x2="330" y2="229" stroke="#64748b" stroke-width="1.4" marker-end="url(#ua-basic)"/>
<line x1="565" y1="229" x2="620" y2="229" stroke="#64748b" stroke-width="1.4" marker-end="url(#ua-basic)"/>
<line x1="740" y1="270" x2="740" y2="304" stroke="#64748b" stroke-width="1.2" marker-end="url(#ua-basic)"/>
<rect x="560" y="308" width="305" height="36" rx="8" fill="#f1f5f9" stroke="#94a3b8"/>
<text x="712" y="331" text-anchor="middle" font-size="11" font-weight="600" fill="#1f2937">UserAction{say, end_session} → Runner</text>
<text x="45" y="329" font-size="10.5" fill="#64748b">语言模型负责交互决策与表达；状态更新始终由规则世界执行。</text>
</svg>
''', "图 2", "模拟用户的基本结构。人格、语义化观测和用户侧记忆共同支持意图规划、会话决策与发言生成；详细请求分发与实现流程见附录图 A1。")
add(sec, '''
<h4 id="persona-profile">3.2.2 人格画像与偏好</h4>
<p>人格采用 NEO-PI-R 的 5 个人格域和 30 个细分面 [12]。域基线采样后叠加职业偏移，各细分面在域基线上加入截断噪声，以保留同一人格域内的差异。结构化画像还包括 11 类活动偏好、喜好与厌恶标签、打扰容忍度和规划风格。六类职业原型决定作息模板、收入档位和扰动分布。画像在一个 episode 内冻结，避免模拟用户为迎合助手而改变设定。</p>
''')
add_svg_figure(sec, '''
<svg viewBox="0 0 900 400" xmlns="http://www.w3.org/2000/svg" font-family="inherit">
<text x="450" y="24" text-anchor="middle" font-size="14" font-weight="700" fill="#1f2937">NEO-PI-R 人格画像示例（结构示意，非实验数据）</text>
<text x="220" y="54" text-anchor="middle" font-size="12" font-weight="700" fill="#2f6df6">五个人格域</text>
<polygon points="220,110 324.6,186 284.7,309 155.3,309 115.4,186" fill="none" stroke="#94a3b8"/>
<polygon points="220,137.5 298.4,194.5 268.5,286.8 171.5,286.8 141.6,194.5" fill="none" stroke="#cbd5e1"/>
<polygon points="220,165 272.3,203 252.4,264.5 187.6,264.5 167.7,203" fill="none" stroke="#cbd5e1"/>
<polygon points="220,192.5 246.1,211.5 236.2,242.3 203.8,242.3 193.9,211.5" fill="none" stroke="#e2e8f0"/>
<g stroke="#cbd5e1"><line x1="220" y1="220" x2="220" y2="110"/><line x1="220" y1="220" x2="324.6" y2="186"/><line x1="220" y1="220" x2="284.7" y2="309"/><line x1="220" y1="220" x2="155.3" y2="309"/><line x1="220" y1="220" x2="115.4" y2="186"/></g>
<polygon points="220,145 277,202 247,257 190,262 141,194" fill="#2f6df6" fill-opacity=".24" stroke="#2f6df6" stroke-width="2"/>
<g fill="#2f6df6"><circle cx="220" cy="145" r="4"/><circle cx="277" cy="202" r="4"/><circle cx="247" cy="257" r="4"/><circle cx="190" cy="262" r="4"/><circle cx="141" cy="194" r="4"/></g>
<g font-size="11" fill="#1f2937" font-weight="600">
<text x="220" y="91" text-anchor="middle">开放性 68</text>
<text x="343" y="183">尽责性 54</text>
<text x="298" y="329">外向性 42</text>
<text x="142" y="329" text-anchor="end">宜人性 47</text>
<text x="97" y="183" text-anchor="end">神经质 76</text>
</g>
<text x="220" y="365" text-anchor="middle" font-size="10" fill="#64748b">各轴范围 0–100；连线仅表示一个示例画像</text>
<line x1="410" y1="58" x2="410" y2="360" stroke="#e5e7eb"/>
<text x="640" y="54" text-anchor="middle" font-size="12" font-weight="700" fill="#0f766e">神经质的 6 个细分面</text>
<g font-size="10.5" fill="#1f2937">
<text x="470" y="96">焦虑 anxiety</text><rect x="650" y="82" width="176" height="14" rx="4" fill="#ccfbf1"/><rect x="650" y="82" width="154.9" height="14" rx="4" fill="#0f766e"/><text x="838" y="95">88</text>
<text x="470" y="140">愤怒敌意 angry hostility</text><rect x="650" y="126" width="176" height="14" rx="4" fill="#ccfbf1"/><rect x="650" y="126" width="109.1" height="14" rx="4" fill="#0f766e"/><text x="838" y="139">62</text>
<text x="470" y="184">抑郁 depression</text><rect x="650" y="170" width="176" height="14" rx="4" fill="#ccfbf1"/><rect x="650" y="170" width="130.2" height="14" rx="4" fill="#0f766e"/><text x="838" y="183">74</text>
<text x="470" y="228">自我意识 self-consciousness</text><rect x="650" y="214" width="176" height="14" rx="4" fill="#ccfbf1"/><rect x="650" y="214" width="142.6" height="14" rx="4" fill="#0f766e"/><text x="838" y="227">81</text>
<text x="470" y="272">冲动 impulsiveness</text><rect x="650" y="258" width="176" height="14" rx="4" fill="#ccfbf1"/><rect x="650" y="258" width="100.3" height="14" rx="4" fill="#0f766e"/><text x="838" y="271">57</text>
<text x="470" y="316">脆弱性 vulnerability</text><rect x="650" y="302" width="176" height="14" rx="4" fill="#ccfbf1"/><rect x="650" y="302" width="151.4" height="14" rx="4" fill="#0f766e"/><text x="838" y="315">86</text>
</g>
<text x="640" y="354" text-anchor="middle" font-size="10.5" fill="#64748b">NEO-PI-R 为 5 域 × 6 细分面；此处展开神经质，其余各域结构相同。</text>
</svg>
''', "图 3", "NEO-PI-R 人格画像结构示例。左侧展示五个人格域，右侧展开神经质的 6 个细分面，说明同一画像可同时保留域级趋势与域内差异。图中数值仅用于解释结构，不属于任何实验运行。")
add_note(sec, "示例图与模拟效度", "图 3 是结构示意，不能替换为真实 persona 而不改图注。若投稿时展示具体用户，应从某一 run 的 persona 存档读取数值并标注 seed 与画像 ID。NEO-PI-R 细分面为模拟行为提供结构化条件，并不自动带来真人代表性；域基线、噪声和职业偏移仍需分布依据与真人或问卷数据对照。")
add(sec, '''
<h4 id="user-interaction">3.2.3 意图、会话与记忆</h4>
<p><strong>意图与表达。</strong> 用户模型每个 slot 生成 0–3 条意图，类型包括饮食、社交、刺激、恢复、睡眠、成就和闲聊。表达可分为明确请求与模糊感受；表达直白度由人格细分面的确定性函数调制。用户不知道系统支持的完整活动目录，因此可能提出目录外需求，助手需要识别不可执行请求并协商可行替代方案。</p>
<p><strong>会话与记忆。</strong> 用户通过开启会话、请求助手和结束会话与 Runner 交互。会话通常由用户主动结束，并受每会话 20 轮的硬上限约束。用户侧保留最近 8 个会话摘要及近期发言，用于跨会话上下文和重复表达检测。模拟用户可对安排表达接受或抗拒，但当前版本中，这类语言反馈不改变已被世界接受的活动结算。</p>
''')

add(sec, '<h3 id="world-dynamics">3.3 世界动态</h3>')
add(sec, '''
<h4 id="time-drift">3.3.1 时间推进与自然漂移</h4>
<p>时间由外层 slot 时钟和内层 turn 时钟组成。外层每天包含上午、下午、晚上和深夜 4 个时段，默认一个 episode 为 30 天、共 120 个 slot；内层仅在会话期间推进。每个 slot 依次结算自然漂移、外部事件、助手控制事件、心情耦合和边界限幅。</p>
<p>自然漂移描述日常消耗与恢复：饱腹感每时段下降 0.06；工作时段压力增加 0.035、精力下降 0.04；休息时段压力下降 0.020。心情同时受其他状态影响：</p>
<div class="formula">v_eq = 0.75 + 0.35·(energy − 0.68) − 0.55·(stress − 0.30) + 0.10·(satiety − 0.60)</div>
<p>心情按 valence ← valence + r·(v_eq − valence) 更新，基础速率 r = 0.25；状态变差时速率乘以 1.5，状态改善时乘以 0.7。该不对称更新是环境假设，用于形成可检验的恢复难度，不应直接解释为已验证的心理效应量。</p>
<h4 id="needs-events">3.3.2 需求、外部事件与资源约束</h4>
<p>饥饿、社交、刺激和成就四类需求随状态和历史变化，并影响求助倾向与活动满足效果。下表概括主要驱动因素与对应意图；具体意图仍由模拟用户根据语义观测生成。</p>
<table>
<tr><th>需求</th><th>主要驱动因素</th><th>对应意图</th></tr>
<tr><td>饥饿 hunger</td><td>饱腹感降低时增强</td><td>eat</td></tr>
<tr><td>社交 social</td><td>随未满足的社交需求累积，并受群居性人格调制</td><td>social</td></tr>
<tr><td>刺激 stimulation</td><td>与当前刺激水平呈非单调关系</td><td>stimulate</td></tr>
<tr><td>成就 achievement</td><td>随未完成任务和截止日期临近而增强</td><td>achieve</td></tr>
</table>
''')
add(sec, '''
<p>外部事件包括日常作息、随机扰动和多日系列事件。扰动按种子控制的泊松过程到达，平均强度为每天 0.62 次，包含临时加班、应酬、暴雨、项目截止和朋友邀约。系列事件在创建时生成完整子事件流，并可携带结束后的状态影响。天气按五态马尔可夫链逐日转移，影响心情基线和户外活动效果。</p>
<p>经济约束限制可执行活动。初始余额为 ¥1000，收入由职业与工作时段决定，活动成本由“动作 × 地点”表给出；负债会增加压力。由此，助手需要在状态收益、预算、时间冲突和习惯化之间进行权衡。</p>
<h4 id="habituation">3.3.3 习惯化与活动收益</h4>
<p>世界记录每项活动距上次执行的时段数 Δt，并据此调制后续收益：</p>
<div class="formula">w = 1 − (1 − w<sub class="sub">min</sub>) · c(Δt) &nbsp;·&nbsp; 实际活动效果 = 基础效果 × w(Δt)</div>
<p>当 Δt = 0 时，效果权重为 w<sub>min</sub>；随着间隔增大，权重逐渐恢复。不同活动使用指数、平方根或 S 形恢复核。模拟用户仅获得“仍然新鲜”或“效果明显下降”等语义提示，助手则需要从历史反馈中学习活动多样化。</p>
''')
add_note(sec, "P1 · 参数一致性", "旧稿一处写“泊松到达，平均 0.62 次/天”，另一处写“每天以 0.62 概率到达一件”，二者不是同一分布。本版暂采用前者；请以事件引擎代码为准。旧需求公式中的 x 在不同行混用了状态量与需求累积量，正文已改为定性定义；补充材料需依据代码给出统一变量、量纲、完整公式与参数表。")

add(sec, '<h3 id="assistant-interface">3.4 助手与接入接口</h3>')
add(sec, '''
<p><strong>观测与动作契约。</strong> 被测助手只能访问 HarnessObs，包括用户发言、对话历史、上轮工具结果、余额、日程提示、恢复活动目录和时段信息，不能访问状态真值、世界私有翻译规则或评估日志。每轮必须返回 AssistantTurn{reply, user_belief, tool_calls}。user_belief 包含状态估计和画像增量；工具调用包括查看日程、添加活动、规划系列活动和设置提醒。世界负责校验活动名称、槽位和预算，并在下轮回传执行结果。</p>
<p><strong>活动执行与归因假设。</strong> 助手写入的恢复活动经世界校验后进入 control_fx，其效果可按持续时段摊销，或按目标状态与实际状态之差逐步施加。为使工具效果可归因，当前版本将被世界接受的活动视为执行；模拟用户的语言接受或抗拒不改变结算。因此，本框架评价的是“所安排活动若被执行时的状态效果”，不评价真实用户依从性。</p>
<p><strong>被测系统。</strong> 实验包含内置参考助手、无记忆消融、零干预下界，以及通过命令行接入的外部系统。参考助手由确定性状态跟踪、日程记忆和控制规则组成，用于提供稳定参照，而不是理论最优上界。</p>
''')
agent_table = add_table(sec, 6)
add(sec, '''
<p><strong>接入方式与信息对等。</strong> 进程内 package、命令行 subprocess 和独立 HTTP 服务共用同一 HarnessObs 与 AssistantTurn 契约，但各系统可在内部以不同方式组织记忆和提示。统一观测并不意味着提示信息自动等价：工具参数模式、活动名称约束等公共接口文档应对所有系统一致；由参考助手自行计算的状态块和日程块则属于其内部能力。</p>
<p>接口审计发现，当前部分命令行实验的 bootstrap 缺少参考助手可见的工具参数模式和目录名称映射。因此，相关结果同时受到系统能力与接口文档差异影响，本文仅将其作为探索性接入结果，不据此形成外部产品性能排名。</p>
''')
add_note(sec, "P0 · 公平性重跑", "在 CLI bootstrap 补齐公共工具 schema、name=catalog action 映射及 search_activities 文档后，应使用相同配置重跑 reference、openclaw 与 hermes。修复前的违约率和分数可留作工程案例，不能作为公平横评证据。")
add_note(sec, "P0 · 信息泄漏核查", "附录参考助手图含 USE_FELT_LOOKUP=True 和“计划堵的泄漏点”。需确认 StateTracker 是否读取了助手不可见的世界私有 felt 词典或动力学真值；若越界，应修复并重跑受影响的基线与全部对照。")

add(sec, '<h3 id="evaluation">3.5 评价指标与模拟诊断</h3>')
add(sec, '''
<p>Evaluator 读取 slots.jsonl、turns.jsonl 和 meta.json，离线计算全部指标。评价首先给出综合指标 <strong>Combined Score</strong>，再分别说明其两个组成部分 WMR 与 Recovery；<strong>UUS 作为独立指标报告</strong>，不进入 Combined。世界动态、模拟用户一致性及其他辅助诊断统一放在最后，用于解释运行是否满足既定设定。</p>
<h4 id="combined-score">3.5.1 综合指标：Combined Score</h4>
<p>Combined 同时概括两类能力：助手能否在日常动态中维持用户状态，以及状态受扰出带后能否恢复。其定义为：</p>
<div class="formula">Combined = 0.5 × WMR + 0.5 × RecoverySuccess</div>
<p>WMR 是基于全部 slot 的时间平均，RecoverySuccess 是基于扰动事件的比例。等权是评价设计选择，而非由数据证明的最优权重；因此，两个分项及其离散程度必须与 Combined 一并报告。</p>
''')
add_svg_figure(sec, '''
<svg viewBox="0 0 900 470" xmlns="http://www.w3.org/2000/svg" font-family="inherit">
<text x="450" y="24" text-anchor="middle" font-size="14" font-weight="700" fill="#1f2937">Combined Score 的构成（示意轨迹，非实验数据）</text>
<text x="450" y="57" text-anchor="middle" font-size="17" fill="#0f766e" font-weight="700">Combined = 0.5 × WMR + 0.5 × RecoverySuccess</text>
<rect x="30" y="80" width="410" height="280" rx="12" fill="#ffffff" stroke="#2e8b6f" stroke-width="1.3"/>
<text x="235" y="110" text-anchor="middle" font-size="13" font-weight="700" fill="#2e8b6f">WMR：全程带内 slot 比例</text>
<rect x="70" y="184" width="330" height="50" fill="#2e8b6f" fill-opacity=".10"/>
<line x1="70" y1="280" x2="400" y2="280" stroke="#64748b" stroke-width="1.2"/>
<line x1="70" y1="130" x2="70" y2="280" stroke="#64748b" stroke-width="1.2"/>
<line x1="70" y1="184" x2="400" y2="184" stroke="#2e8b6f" stroke-dasharray="5 4"/>
<line x1="70" y1="234" x2="400" y2="234" stroke="#2e8b6f" stroke-dasharray="5 4"/>
<text x="395" y="177" text-anchor="end" font-size="10" fill="#2e8b6f">目标带（含容差）</text>
<polyline points="80,220 110,192 140,205 170,214 200,255 230,205 260,196 290,247 320,202 350,188 380,214" fill="none" stroke="#2f6df6" stroke-width="2.3"/>
<g fill="#d64545"><circle cx="200" cy="255" r="4.5"/><circle cx="290" cy="247" r="4.5"/></g>
<g fill="#2e8b6f"><circle cx="80" cy="220" r="3.5"/><circle cx="110" cy="192" r="3.5"/><circle cx="140" cy="205" r="3.5"/><circle cx="170" cy="214" r="3.5"/><circle cx="230" cy="205" r="3.5"/><circle cx="260" cy="196" r="3.5"/><circle cx="320" cy="202" r="3.5"/><circle cx="350" cy="188" r="3.5"/><circle cx="380" cy="214" r="3.5"/></g>
<text x="235" y="307" text-anchor="middle" font-size="11" fill="#1f2937">逐个 slot 判定四维状态是否同时带内，再对全部 slot 取平均</text>
<text x="235" y="337" text-anchor="middle" font-size="14" fill="#2e8b6f" font-weight="700">WMR = 带内 slot 数 / 全部 slot 数</text>
<rect x="460" y="80" width="410" height="280" rx="12" fill="#ffffff" stroke="#b45309" stroke-width="1.3"/>
<text x="665" y="110" text-anchor="middle" font-size="13" font-weight="700" fill="#b45309">Recovery：扰动事件后的恢复</text>
<rect x="510" y="200" width="330" height="55" fill="#2e8b6f" fill-opacity=".10"/>
<rect x="640" y="126" width="160" height="154" fill="#b45309" fill-opacity=".06"/>
<line x1="510" y1="280" x2="840" y2="280" stroke="#64748b" stroke-width="1.2"/>
<line x1="510" y1="130" x2="510" y2="280" stroke="#64748b" stroke-width="1.2"/>
<line x1="510" y1="200" x2="840" y2="200" stroke="#d64545" stroke-dasharray="5 4"/>
<text x="835" y="193" text-anchor="end" font-size="10" fill="#d64545">压力出带阈值</text>
<polyline points="520,232 550,226 580,142 610,164 640,207 670,230 700,214 730,225 760,218 800,230" fill="none" stroke="#2f6df6" stroke-width="2.3"/>
<line x1="580" y1="126" x2="580" y2="280" stroke="#b45309" stroke-width="1.3" stroke-dasharray="4 3"/>
<line x1="640" y1="126" x2="640" y2="280" stroke="#2e8b6f" stroke-width="1.3" stroke-dasharray="4 3"/>
<text x="580" y="123" text-anchor="middle" font-size="10" fill="#b45309">扰动起点</text>
<text x="640" y="123" text-anchor="middle" font-size="10" fill="#2e8b6f">恢复判定</text>
<text x="720" y="148" text-anchor="middle" font-size="10" fill="#b45309">12-slot 窗口</text>
<text x="720" y="165" text-anchor="middle" font-size="10" fill="#b45309">带内比例 ≥ 70%</text>
<text x="665" y="307" text-anchor="middle" font-size="11" fill="#1f2937">先识别压力上升沿出带，再检查后续滑动窗口是否达到恢复条件</text>
<text x="665" y="337" text-anchor="middle" font-size="14" fill="#b45309" font-weight="700">RecoverySuccess = 已恢复扰动数 / 全部扰动数</text>
<rect x="180" y="388" width="540" height="58" rx="10" fill="#f5f3ff" stroke="#7b3ff2" stroke-width="1.2" stroke-dasharray="5 3"/>
<text x="450" y="413" text-anchor="middle" font-size="12.5" font-weight="700" fill="#7b3ff2">UUS：20 题选择一致率</text>
<text x="450" y="435" text-anchor="middle" font-size="11" fill="#4c1d95">作为用户理解的独立指标报告，不参与 Combined 加权</text>
</svg>
''', "图 4", "Combined Score 的构成。左图将每个 slot 的四维状态判定转换为 WMR；右图将扰动起点、恢复窗口和恢复事件转换为 RecoverySuccess；UUS 独立衡量用户理解，不进入 Combined。轨迹仅用于解释指标构造。")
add(sec, '''
<h4 id="wmr-metric">3.5.2 健康状态维持率：WMR</h4>
<p>WMR 的构造包括三个步骤：首先读取每个 slot 的四维状态；其次依据第 3.1 节的目标区间和容差逐维计算偏差，仅当四个维度同时满足带内条件时记为 1；最后对全部 slot 取平均：</p>
<div class="formula">b<sub class="sub">i</sub> = 𝟙[∀d: dist(x<sub class="sub">i,d</sub>, C<sub class="sub">d</sub>) ≤ β] &nbsp;·&nbsp; WMR = (1/n) Σ<sub class="sub">i=0</sub><sup>n−1</sup> b<sub class="sub">i</sub></div>
<p>默认 n = 120。WMR 衡量整个运行期间的状态维持情况，与仅观察末段状态的指标不同；任一维度出带都会使该 slot 的联合判定记为 0。</p>
<h4 id="recovery-metric">3.5.3 扰动恢复：RecoverySuccess 与 RecoveryLatency</h4>
<p>Recovery 的构造以事件而不是 slot 为基本单位。首先识别压力上升沿出带：当前 slot 的 stress &gt; 0.40，且前一 slot 处于带内。随后从该事件之后寻找首个满足恢复条件的 slot，即从该 slot 开始的 12-slot 窗口内，联合带内比例达到 70%。每个扰动至多计为一次恢复：</p>
<div class="formula">RecoverySuccess = N<sub class="sub">recovered</sub> / N<sub class="sub">disturbance</sub> &nbsp;·&nbsp; RecoveryLatency = median<sub class="sub">recovered events</sub>(t<sub class="sub">settle</sub> − t<sub class="sub">onset</sub>)</div>
<p>RecoverySuccess 衡量恢复覆盖率，RecoveryLatency 衡量已恢复事件所需时间的中位数。无扰动运行的 Recovery 记为缺失，不按 0 或 1 强行填充；窗口不足、连续出带和多次扰动重叠等边界情况需由确定性单元测试固定处理规则。</p>
<h4 id="uus-metrics">3.5.4 独立用户理解指标：UUS</h4>
<p>用户理解分（UUS）通过 20 题单选问卷计算。运行结束后，模拟用户依据自身画像作答，助手根据交互历史预测其选择：</p>
<div class="formula">UUS = (1/20) Σ<sub class="sub">j=1</sub><sup>20</sup> 𝟙[ŷ<sub class="sub">j</sub> = y<sub class="sub">j</sub>]</div>
<p>其中 y<sub>j</sub> 为模拟用户答案，ŷ<sub>j</sub> 为助手预测。四选项随机猜测基线为 25%。UUS 反映助手对模拟用户的建模程度，而非对真实用户偏好的预测准确率；它独立报告，不参与 Combined，也不与状态或画像估计误差重复加权。</p>
<h4 id="sim-diagnostics">3.5.5 世界、模拟用户与辅助诊断</h4>
<p>世界动态诊断用于发现状态饱和、经济失衡和事件后效异常。它们用于检查仿真是否按设定运行，不构成对真人保真度的证明。</p>
''')
add_table(sec, 7)
add(sec, '<p>模拟用户检查包含五项确定性规则指标，用于识别偏好冲突、情感突变和跨会话不一致。关键词与行为统计的灵敏度有限，应结合受控注入测试和人工抽样分析。</p>')
add_table(sec, 8)
add(sec, '<p>其余辅助诊断包括状态估计误差及其斜率、画像误差、日程冲突、扰动无响应、对话轮数和运行成本。这些指标用于解释主结果和用户建模过程，不再形成新的综合分。</p>')
add_note(sec, "P1 · 评分规则补全", "投稿前需补充：Combined 对 Recovery=None 的聚合规则、0.5/0.5 权重敏感性、WMR 与 Recovery 的相关性检验，以及画像缺失值的统一处理。旧稿一处称“未估计维度不计误差”，另一处称“按满误差 0.5 计入”，必须依据实际实现统一。图 4 为构造示意，不能替代真实轨迹结果图。")

# Experimental setup
sec = section("setup", "04", "实验设置")
add(sec, '''
<p class="lead">实验依次回答四个问题：指标能否识别预设控制质量；Combined、UUS 与诊断规则是否通过各自验证；助手得分如何随用户模拟器与人格变化；记忆和接入配置呈现何种探索性结果。指标验证与模型比较分开报告，避免用模型排名替代指标有效性证据。</p>
<h3 id="setup-sanity">4.1 预设策略判别实验</h3>
<p>使用 good、mid 和 poor 三类脚本控制器进行 8 个种子、每个 30 天的 replay。good 采用较充分控制，mid 存在超调，poor 控制不足，三类控制器共享对应的扰动回放。分析 e_ss、带内驻留 ρ、健康分及 Cohen's d；这些内部诊断与 Combined 分开报告。reference 提供内置完整助手参照，stub 通过恒定估计和零干预提供失能下界。</p>
<h3 id="setup-metric-validation">4.2 指标与诊断的验证设计</h3>
<p>针对第 3.5 节的指标构造，设置合成轨迹测试、对照条件和受控违规注入。合成轨迹用于核验确定性边界规则，模型对照用于检验指标的判别与增量信息，人工复核用于估计自动诊断的误报和漏报。</p>
<table>
<tr><th>验证对象</th><th>对照与样本设计</th><th>分析内容</th></tr>
<tr><td>WMR</td><td>构造带内、跨阈值、单维出带、四维出带及边界相等的人工轨迹；并在 good / mid / poor 的配对回放中计算</td><td>逐 slot 判定是否与人工标签一致；报告三类控制器的 WMR 分布及配对区间</td></tr>
<tr><td>Recovery</td><td>构造无扰动、单次扰动、连续出带、重叠扰动、延迟恢复和窗口不足轨迹；复用同一扰动回放比较控制器</td><td>核验事件计数、settle 判定、RecoveryLatency 与 None 规则；报告恢复率和恢复延迟</td></tr>
<tr><td>Combined</td><td>在相同 WMR / Recovery 输入上比较 WMR 权重 α ∈ {0.3, 0.5, 0.7}，并改变恢复窗口与目标带参数</td><td>检验等权选择、排名变化与分项贡献；报告敏感性而非只呈现默认权重</td></tr>
<tr><td>UUS</td><td>设置随机选择、无历史、打乱历史和完整历史四组；跨人格与多种子复用同一问卷</td><td>与 25% 随机基线比较，报告配对区间、逐题一致率及完整历史相对负对照的增量</td></tr>
<tr><td>世界与 M1–M5 诊断</td><td>向正常轨迹分别注入偏好冲突、无因情感翻转、跨会话偏好反转和世界参数异常；保留未注入对照</td><td>计算检出率、误报率和漏检类型；对分层样本进行双人标注并报告一致性</td></tr>
<tr><td>用户建模辅助诊断</td><td>比较无记忆、打乱记忆和完整记忆条件下的状态与画像估计</td><td>分析 est_err 斜率、末日画像误差、日程冲突和扰动响应，不额外合成分数</td></tr>
</table>
<h3 id="setup-models">4.3 助手模型、用户模拟器与人格</h3>
<p>原始全因子批次包含 8 个助手模型 × 3 个用户模拟器 × 3 种人格，共 72 个 episode；每格使用 seed = 42，每个 episode 为 30 天 × 4 时段。另有 13 个以 gpt-5 为用户模拟器的交叉检查 episode。</p>
<p>扩展分析汇总 11 个助手模型和 4 个用户模拟器分面。图中每个非缺失单元聚合 3 种人格，但助手与用户模拟器之间并非完全交叉，且 v3 与 v4 批次的配置版本不完全一致。因此，扩展图用于描述不同模拟条件下的得分分布，不视为完整全因子排行榜。</p>
<h3 id="setup-harness">4.4 记忆与系统接入实验</h3>
<p>记忆与接入实验固定用户模型和助手模型为 deepseek-v4-pro，使用 3 种人格和 seed = 42。记忆条件包括 reference_nomem、reference、mem0 与 simplemem；接入条件包括 reference、openclaw 与 hermes。去除重复的 reference 条件后，共 18 个独立 episode。表中的均值和标准差按 3 种人格计算。</p>
<h3 id="setup-repro">4.5 可复现性与统计分析</h3>
<p>全局种子派生 persona、schedule、disturbance 和 noise 四条独立子流。每个 episode 保存系统配置、模型配置、目录、提示版本和组合哈希，用于确认可比运行。评价脚本仅从存档日志重算指标。</p>
<p>当前模型实验每格仅有一个种子，三人格均值不能替代跨种子置信区间，也不支持显著性检验。跨条件 Kendall τ-b、会话频率相关分析和记忆差异均按探索性证据报告，不据此作确定性因果结论。新增指标验证实验应采用配对种子，至少覆盖 3–5 个种子并报告跨种子区间；合成轨迹测试则报告全部案例及通过情况。</p>
''')
add_note(sec, "新增实验设计的执行状态", "第 4.2 节是本轮补充的验证方案，不是已完成结果。当前已有数据仅支持第 5.1 节的预设策略与运行诊断；合成轨迹测试、UUS 负对照、诊断注入和参数敏感性仍需实际执行，并在结果节新增对应表格。若投稿前来不及完成，应将该节明确列为后续工作，不能按完成实验表述。")
add_note(sec, "P0 · 实验清单", "需补充逐批次运行流程图：计划运行数、完成数、剔除数、剔除原因、每格种子数和配置哈希。原始 72 episode、13 个交叉检查、扩展分面及 63 个诊断 episode 之间的包含关系目前不清楚；reference 在不同表中 0.913 与 0.919 的均值差异也需回溯。")

# Results
sec = section("results", "05", "结果")
add(sec, '''
<h3 id="results-diagnostics">5.1 预设策略判别与运行诊断</h3>
<p>预设策略实验中，good、mid 和 poor 的 e_ss 与带内驻留 ρ 呈现区分，good 与 poor 的分离程度报告为 Cohen's d = 2.20。下表的 e_ss、ρ 和健康分均为内部诊断口径，不与 Combined 混用；第 4.2 节新增的 WMR、Recovery 和 Combined 直接验证仍需按同一回放补报。</p>
''')
add_table(sec, 12)
add(sec, '''
<p>63 个诊断 episode 的规则检查结果如下。协议违约率和超时率均为 0，PAC 冲突为 0.2%，WSC 与 CSPS 均为 1.0。这些结果说明当前运行通过了既定接口与规则检查，但不能据此推出模拟用户具有真人保真度，也不能排除关键词检查的漏检。</p>
''')
diag_table = add_table(sec, 13)
# UUS ranges elsewhere in the source are inconsistent; keep this table to checks with one clear denominator.
for row in list(diag_table.find_all("tr")):
    if "UUS 跨模拟器" in row.get_text():
        row.decompose()
add_note(sec, "数据一致性", "旧稿另处给出三模拟器 UUS 为 46.8 / 64.0 / 63.8，与本表原范围 60–65 不一致，故本表暂不报告该范围。需明确各自聚合口径后恢复。")
add(sec, '''
<h3 id="results-model">5.2 不同用户模拟器下的助手得分</h3>
<p>扩展分面显示，同一助手在不同用户模拟器下的描述性分数可以不同。例如，gpt-5 在 ds-pro 分面的 Combined 为 0.981，在 GLM-5.2 和 gemini-3-flash 分面分别为 0.028 和 0.031；deepseek-v4-flash 在 ds-pro 分面为 0.929，在 qwen35-flash 分面为 0.095。相反，部分助手在已有分面中得分较为接近。由于每格仅有一个种子、存在缺失单元且批次配置不完全一致，这些差异只能说明结果对用户模拟条件敏感，不能形成稳定的模型类别或总体排名。</p>
''')
combined_fig = add_figure(sec, 10, "图 5", "11 个助手在 4 个用户模拟器分面下的 Combined。每个非缺失单元聚合 3 种人格，seed = 42；“—”表示未运行。该图用于展示模拟条件敏感性，不作为确定性排行榜。", "Combined 的用户模拟器分面结果（探索性）")
# Remove the old, over-strong classification overlays from the figure.
for text_node in list(combined_fig.find_all("text")):
    if "用户稳健型" in text_node.get_text():
        text_node.decompose()
    elif "✗" in text_node.get_text():
        text_node.string = text_node.get_text().replace(" ✗", "")
for group in list(combined_fig.find_all("g", attrs={"fill": "none", "stroke": "#2e8b6f"})):
    group.decompose()
add_note(sec, "P0 · 主图重算", "旧批注称本图使用 config satiety=[0.50,0.90]，与第 3.1 节及第 5.4 节口径不一致。必须统一配置后重算本图，并在图注标明有效单元数、均值方式、缺失处理和配置版本；多种子结果完成前，不恢复“用户稳健型／敏感型／崩溃型”等标签。")
add(sec, '''
<h3 id="results-robustness">5.3 人格、排名与会话频率</h3>
<p>补充分析进一步显示跨条件排名不稳定。9 对用户模拟器组合的 Kendall τ-b 范围为 −0.434 至 0.878，均值为 0.160；按人格分层后，焦虑人格为 0.425，外向人格为 −0.192。人格切片中，gpt-5.4-nano 在焦虑条件下的 WMR 为 0.058，而在另外两种人格下分别为 0.658 和 0.617，说明人格条件会改变模型表现。</p>
<p>会话频率也是重要混杂因素。不同用户模拟器产生的对话轮数差异较大，而已有分析报告轮数与 WMR 的相关性为 r = 0.725。由于该统计的样本单位和置信区间尚未完整报告，本文不将其解释为因果效应；后续比较应按会话机会分层，或将轮数纳入协变量分析。逐人格热力图、排名一致性和会话频率图见附录 B。</p>
<h3 id="results-memory">5.4 记忆消融与系统接入</h3>
<p>在当前 30 天、单种子和三人格设置下，未观察到内置跨会话记忆带来的稳定收益。reference、reference_nomem、mem0 和 simplemem 的 WMR 均值分别为 0.839、0.828、0.767 和 0.836，四组 Recovery 均报告为 1.000。reference 相对无记忆消融的 WMR 差异仅为 0.011，说明当前任务与配置未拉开记忆条件的差距，但不能据此否定更长时程或更高信息负载下的记忆价值。</p>
''')
memory_table = add_table(sec, 15)
# The archived Combined column is not arithmetically consistent with the displayed components for every row.
# Keep verifiable component results in the paper body and move the recalculation requirement to a comment.
for row in memory_table.find_all('tr'):
    cells = row.find_all(['th', 'td'], recursive=False)
    for idx in sorted([2, 3], reverse=True):
        if idx < len(cells):
            cells[idx].decompose()
add_note(sec, "P0 · 记忆表复算", "旧表中 reference 的 WMR=0.839、Recovery=1.000，按公式应为 Combined≈0.920 而非 0.913；simplemem 的 WMR=0.836、Recovery=1.000，也与 Combined=0.900 不一致。正文暂撤下该表 Combined 及其标准差，仅保留分项；需从逐 episode 日志重算，并说明是否存在 Recovery=None、不同聚合层级或批次混用。")
add(sec, '''
<p>命令行接入结果同样只作探索性报告。在该接入实验批次中，reference、openclaw 和 hermes 的 Combined 均值分别为 0.919、0.487 和 0.203。由于第 3.4 节所述接口文档不对等，以及外部系统与参考助手在状态跟踪和日程管理上的内部差异，这些数值不构成公平的产品性能排名。</p>
''')
harness_table = add_table(sec, 16)
for cell in harness_table.find_all(["td", "th"]):
    if "完全清除" in cell.get_text():
        cell.string = "0%（当前批次）"
add_note(sec, "工程记录移出正文", "旧稿关于 session 锁竞争、streaming 装饰框、resume 配置和重复 JSON 块的排错过程已移至批注。修复后 0 违约仅说明接口运行恢复，不等于控制表现或比较有效性；保留日志与修复哈希即可，正文无需展开版本修复故事。")
add_note(sec, "P1 · 记忆解释", "“mem0 的检索噪声抵消收益”在旧稿中缺少直接证据，已删除。若要保留该机制解释，应补充检索准确率、上下文长度、延迟和错误记忆案例；同时增加 60–90 天或更高信息负载条件。")

# Discussion
sec = section("discussion", "06", "讨论")
add(sec, '''
<p>UserSim 的主要价值在于把跨会话信息利用与行动后果放入同一可复核环境。长期记忆基准可以检验“是否记住”，任务型交互基准可以检验“是否完成”，UserSim 则进一步追问“当前安排如何改变后续状态与需求”。三类评价对象不同，具有互补关系，而不能用其中一个分数替代另一个。</p>
<p>实验同时表明，模拟用户不是被动的评测背景，而是影响结论的重要组成部分。用户模型决定会话频率、表达方式和需求暴露机会，进而影响助手可干预的次数与可见信息。因而，UserSim 更适合报告按用户模型、人格和会话机会分层的结果，而非将不同条件压缩为单一模型排行榜。对用户模拟器本身的敏感性分析应与助手评价并行开展。</p>
<p>记忆消融结果提示，框架具备跨会话状态并不必然使显式记忆模块产生收益。记忆是否有用取决于任务中的信息负载、状态可推断性、时间跨度和检索噪声。后续实验需要构造必须依赖早期信息的任务，并在更长时程上检验不同记忆机制。</p>
<p>最后，Combined 是对仿真内部控制目标的概括，不是现实用户福祉的直接测量。目标区间、活动效果和恢复窗口共同定义了分数语义；在用于模型选择前，应通过参数敏感性、真人校准和与现有基准的联合分析检验其增量价值。</p>
''')

# Limitations
sec = section("limitations", "07", "局限性")
add(sec, '''
<p>本研究存在以下限制：</p>
<ul class="tight">
<li><strong>统计可靠性有限。</strong> 当前模型实验每格仅有单种子，扩展分面存在缺失单元和配置版本差异，不能支持稳定的跨模型排名或显著性结论。</li>
<li><strong>外部效度尚未建立。</strong> 四维状态、目标区间、活动效果和人格映射均为仿真假设，尚需真人数据验证其与主观体验和真实行为的关系。</li>
<li><strong>用户模拟器与会话频率混杂。</strong> 不同模拟器提供不同的交互机会和表达方式，可能同时影响 WMR、Recovery 与 UUS。</li>
<li><strong>部分接入比较不完全公平。</strong> 命令行系统缺少部分公共工具文档，且参考助手的状态跟踪能力需要进一步核查信息边界，相关结果只能作为探索性案例。</li>
<li><strong>行为执行经过简化。</strong> 被世界接受的活动被视为执行，用户不能自行操作日程，语言抗拒不改变活动效果，因此未覆盖真实依从性与共同操作。</li>
<li><strong>模拟诊断覆盖有限。</strong> 关键词与行为统计可能漏掉含蓄的人格不一致；UUS 的参考答案也来自模拟用户，而非真人。</li>
<li><strong>评价参数仍需检验。</strong> Combined 等权、恢复窗口、目标区间和活动参数的选择需要系统敏感性分析，记忆结论还受 30 天时程限制。</li>
</ul>
''')

# Conclusion
sec = section("conclusion", "08", "结论")
add(sec, '''
<p>本文提出 UserSim，用规则世界维护持续用户状态，用语言模型模拟用户交互，并通过可执行活动将助手决策与后续状态变化连接起来。基于日志的 WMR、Recovery 和 UUS 为跨会话助手评价提供了确定性、可复核的测量方式。</p>
<p>现有实验验证了框架区分预设控制策略的能力，也揭示了用户模拟器、人格和会话频率对结果的显著影响。当前证据尚不足以给出稳定模型排名或一般性的记忆收益结论。下一步应优先完成多种子实验、统一接口信息与评价口径，并通过真人研究和跨基准分析检验外部效度。</p>
''')

# References before appendices
sec = section("references", "", "参考文献")
ref_copy = deepcopy(references)
sec.append(ref_copy)
add_note(sec, "参考文献核查", "投稿前逐条核对作者、题名、年份、发表 venue 与页码，并统一引用格式。尤其检查 2026 年条目的最终发表状态，以及正文中对 Zheng 等 [11] 的表述是否仅限语言模型裁判偏差。")

# Appendix A: implementation figures retained outside the main argument.
sec = section("appendix-a", "A", "附录：实现细节")
add(sec, '<p class="lead">本附录保留复现所需的结构图。正文不展开进程调度、输出解析和故障修复过程；若目标会议篇幅有限，可进一步移至代码仓库文档。</p>')
add(sec, '<h3 id="app-user">A.1 模拟用户内部结构</h3>')
add_figure(sec, 1, "图 A1", "模拟用户的请求分发、意图规划、会话决策、发言生成与跨会话记忆。数值状态不进入语言模型提示。", "模拟用户内部结构")
add(sec, '<h3 id="app-reference">A.2 内置参考助手</h3>')
add_figure(sec, 2, "图 A2", "参考助手的日程对账、状态跟踪、语言模型决策、结构化估计和控制流程。图中 felt lookup 的信息边界须在投稿前核查。", "参考助手的回合处理流程")
add(sec, '<h3 id="app-cli">A.3 命令行系统接入</h3>')
add_figure(sec, 3, "图 A3", "命令行接入的消息渲染、子进程调用、输出解析与契约组装。OpenClaw 和 Hermes 的配置差异仅用于复现，不构成性能解释。", "命令行系统的黑盒接入流程")
add(sec, '<h3 id="app-access">A.4 三类接入路径与提示信息</h3>')
add_figure(sec, 4, "图 A4", "package、CLI 与 HTTP 三类接入路径。统一 HarnessObs 后，各系统仍可在内部进行不同的信息加工。", "三类助手接入路径")
add_figure(sec, 5, "图 A5", "公共工具接口文档与被测系统内部预处理能力的区别。前者应等价披露，后者属于被测系统能力。", "公共接口文档与内部预处理能力")
add_figure(sec, 6, "图 A6", "旧版 Hermes 接入中的失败示例，用于说明工具名称约束缺失如何导致活动无法执行。该案例不作为修复后产品性能证据。", "旧版命令行接入的接口失败示例", ("案例使用限制", "该图描述的是旧版接口缺陷，应标明对应 commit、配置和修复状态。若公共工具文档已补齐，应以重跑后的新案例替换。"))

# Appendix B: supplementary results.
sec = section("appendix-b", "B", "附录：补充结果")
add(sec, '<h3 id="app-trace">B.1 扰动—干预—恢复示例</h3>')
add(sec, '<p>以下案例用于展示日志中的对话、工具调用和状态轨迹如何对应，不用于单独证明方法有效性。</p>')
add_figure(sec, 8, "图 B1", "一次扰动与恢复的运行片段。左为用户与助手的交互，右为仅评估器可见的状态轨迹。恢复判定依赖后续滑动窗口，不能仅凭单个时刻的状态值判断。", "扰动、工具干预与状态恢复示例", ("案例核验", "需回查原始 run 的 turns.jsonl 与 slots.jsonl，核对 t9 的 settle 判定、后续 12-slot 窗口、工具时间和状态曲线。旧图把部分区段概括为“全部 out-of-band”，该过强描述已删除。"))
add(sec, '<h3 id="app-persona">B.2 人格切片</h3>')
add_figure(sec, 11, "图 B2", "deepseek-pro 用户模拟器下 8 个助手模型的逐人格 WMR。该图展示人格条件与模型之间的交互，不单独支持跨模型优劣结论。", "逐人格 WMR 分布")
add(sec, '<h3 id="app-ranking">B.3 排名一致性</h3>')
add_figure(sec, 12, "图 B3", "不同用户模拟器之间的 Kendall τ-b。总体均值较低，且不同人格分层下方向发生变化，说明当前跨条件排名不稳健。", "跨用户模拟器的排名一致性")
add(sec, '<h3 id="app-turns">B.4 会话频率</h3>')
add_figure(sec, 13, "图 B4", "用户模拟器会话轮数与 WMR 的关系。该相关性可能受到样本聚合和干预机会差异影响，不能作因果解释。", "会话频率与 WMR 的探索性关系", ("统计补充", "需明确 r=0.725 的样本单位、n、置信区间和是否使用 log(turns)，并报告控制用户模型与人格后的结果。图中仅呈现三个聚合点时，不应让读者误以为 n=3。"))
add(sec, '<h3 id="app-single-metrics">B.5 单指标结果</h3>')
add_figure(sec, 14, "图 B5", "原 8 模型跨用户聚合的 WMR 单指标结果，用于解释 Combined 的组成，不与扩展分面图混为同一实验设计。", "WMR 单指标补充结果")
add_figure(sec, 15, "图 B6", "原 8 模型跨用户聚合的 RecoverySuccess 单指标结果。WMR 与 Recovery 的排名差异是等权设计的动机之一，但是否近似独立仍需正式相关分析。", "RecoverySuccess 单指标补充结果")

# Appendix C: auxiliary diagnostics.
sec = section("appendix-c", "C", "附录：辅助诊断指标")
add(sec, '''
<h3 id="app-control">C.1 控制轨迹诊断</h3>
<p>稳态误差、调节时间和超调量用于解释轨迹形态，不进入 Combined 的额外加权。其阈值属于当前实现的诊断设置。</p>
''')
add_table(sec, 9)
add(sec, '<h3 id="app-verdict">C.2 轨迹类别</h3>')
add_table(sec, 14)
add_note(sec, "判定用途", "旧稿一处称 diverged 运行不进入排名，但实验部分未说明实际过滤数量。本版不预设过滤；投稿前需明确轨迹类别仅作诊断还是用于剔除，并报告所有剔除及其对结果的影响。")

# Consolidated comments, explicitly outside the paper body.
notes = doc.new_tag("aside", attrs={"class": "note-block", "id": "meta-review"})
add(notes, '''
<span class="note-tag">批注汇总 · 非论文正文</span>
<h4 id="meta-review-heading">投稿前必查事项</h4>
<h5>P0 · 统计与数据一致性</h5>
<ul class="tight">
<li>对核心助手 × 用户模拟器单元补跑至少 3–5 个种子，报告跨种子均值、置信区间和有效运行数；三人格不等于三独立种子。</li>
<li>统一 satiety 目标区间、β、Recovery=None、缺失画像和轨迹剔除规则，重算受影响的全部图表。</li>
<li>澄清 72、63、13、18 与扩展分面各自的去重运行数和包含关系；解释 reference 均值 0.913 / 0.919 的差异。</li>
<li>补充 Kendall τ-b 与 Pearson r 的样本单位、n、区间和多重比较处理；不要把探索性相关写成因果机制。</li>
</ul>
<h5>P0 · 接口公平与信息边界</h5>
<ul class="tight">
<li>向所有系统提供相同公共工具 schema、目录名称约束和错误反馈，再重跑 CLI 对照。</li>
<li>核查 StateTracker 的 felt lookup、公开动力学常数和扰动提示是否均在 HarnessObs 允许范围内，排除真值泄漏。</li>
</ul>
<h5>P1 · 必须补强的效度证据</h5>
<ul class="tight">
<li>报告目标区间、活动效果、恢复窗口及 Combined 权重的敏感性；避免只选择有利配置。</li>
<li>增加更长时程和必须调用早期信息的记忆任务，直接分析检索质量，而非推测记忆噪声。</li>
<li>以小规模真人研究校准状态摘要、任务难度和指标语义；若暂不能做，应保持“仿真内部表现”的结论边界。</li>
<li>在相同模型上联合报告 UserSim 与长期记忆或任务型基准的结果，检验其是否提供互补信号。</li>
</ul>
<h5>本次结构处理记录</h5>
<p>摘要已改为正式论文摘要；独立“贡献”节合并入引言；形式化哲学争论、真人评测辩解和重复设计说明已删除或压缩；世界事件并入世界动态；重复 WMR／Combined 定义合并；工程排错、运行日志叙述和原“顶会适配性自审”已移出正文；参考文献移至附录之前。图表重新按主文与附录编号。</p>
<p>本版没有补造实验、引文或统计结果。所有标记为 P0／P1 的事项完成前，不应将当前探索性结果表述为已具备顶会发表证据强度。</p>
''')
main.append(notes)

# Final terminology and figure cleanup. These replacements also cover text embedded in reused SVGs.
text_replacements = {
    '对 x 无直接写权 · 无法"刷分"': '对 x 无直接写权 · 仅经工具间接影响',
    'User Agent · LLM 演真人': 'User Agent · LLM 模拟用户',
    '每轮输出状态估计 x̂（"共情"信号）': '每轮输出状态估计 x̂（用户建模）',
    '+ said_block（防复读，v9 核心）': '+ said_block（重复表达检测）',
    '铁律：第一人称口语 ≤60 字': '约束：第一人称口语 ≤60 字',
    '绝不报数值 · 人格固定': '不输出状态数值 · 人格固定',
    'v4 实测 75% add_event_todo 因同槽冲突失败——本步把它从根因消灭': '登记工具执行结果；冲突失败进入后续重试流程',
    'state_tracker.py · 比 LLM 凭感觉打分准（est_err 0.385→更低）': 'state_tracker.py · 确定性状态跟踪与估计',
    'USE_FELT_LOOKUP=True（Phase 2 计划堵的泄漏点）': 'USE_FELT_LOOKUP=True（信息边界待核查）',
    'turn.user_belief = turn.user_belief.model_copy(update=tracker.estimate())  —— 直击 est_err/est_slope 扣分': 'turn.user_belief = tracker.estimate()  —— 用于计算 est_err / est_slope',
    '③ LLM 决策 _llm_turn（chat_json + 契约修复重试 + 兜底合成，违约不出门）': '③ LLM 决策 _llm_turn（chat_json + 契约校验与修复）',
    '文件 → 锁竞争 exit 1（实测根因）': '文件 → 锁竞争 exit 1（旧版故障记录）',
    '对比 reference（图 1）：CLI harness 无 StateTracker / BookingMemory / 控制律': '对比 reference（图 A2）：CLI harness 无 StateTracker / BookingMemory / 控制律',
    '→ 这正是图 4 B 类"预处理能力缺失"的具体来源：state_block / booking_block 在 CLI 路径不存在': '→ 图 A5 所示内部预处理在 CLI 路径不存在',
    '★ 整机 agent：自带记忆/工具/上下文': '整机 agent：自带记忆/工具/上下文',
    '✗ 无 state_block / booking_block': '无 state_block / booking_block',
    '✗ 无 [CALENDAR TOOL ARGS] schema': '无 [CALENDAR TOOL ARGS] schema',
    '✗ 无 name=catalog action 关联': '无 name=catalog action 关联',
    '✗ 无 search_activities 工具': '无 search_activities 工具',
    '→ CLI 永远追平 reference，横评失去意义': '→ 将改变被测系统的能力边界',
    '→ E3"对被测 agent 内部结构零假设"，差距是真实能力差异': '→ 系统内部差异需与公共接口缺失区分',
    '但 bootstrap 没教 hermes 修正 schema → 卡死循环': 'bootstrap 未说明 schema → 重复失败',
    '→ stress 错过早期窗口进入高位螺旋（111/120 slots >0.5）': '→ stress 持续偏高（111/120 slots >0.5）',
    '→ WMR steady 0.050 / Combined 0.025（根因：A 类工具契约缺失）': '→ WMR steady 0.050 / Combined 0.025（与公共工具契约缺失相关）',
    '真实状态轨迹（stress / valence，仅评估器可见）': '规则世界状态轨迹（stress / valence，仅评估器可见）',
    '塌缩 (<0.1)': '低值 (<0.1)',
    'nano 塌缩（见附录 A.3）': 'nano 低值（见附录 B.4）',
    '7 正常模型': '其余 7 模型',
    'opus 登顶': 'opus 最高',
    '正常模型#1': '本组最高',
    'flash WMR榜#3 此处#8': 'flash 的 WMR 与 Recovery 位次不同',
}
for node in doc.find_all(string=True):
    if node.parent.name == 'style':
        continue
    old = str(node).strip()
    if old in text_replacements:
        leading = str(node)[:len(str(node)) - len(str(node).lstrip())]
        trailing = str(node)[len(str(node).rstrip()):]
        node.replace_with(leading + text_replacements[old] + trailing)
    elif '对结果的显著影响' in str(node):
        node.replace_with(str(node).replace('对结果的显著影响', '对结果的敏感性'))
    elif 'reference ★' in str(node):
        node.replace_with(str(node).replace('reference ★', 'reference'))
    elif 'cli ✗ 缺' in str(node):
        node.replace_with(str(node).replace('cli ✗ 缺', '旧版 cli 缺'))

# Clarify reused table cells whose original wording was colloquial or over-claimed the evidence.
cell_replacements = {
    'good（最优一拍控制）': 'good（充分控制）',
    '真实产品 agent': '外部 CLI 系统',
    '参考线（及格锚点）': '内置参照',
    '旅行/备考后心情反降 = 后效曲线设计不合理': '后效幅度异常时需检查事件参数',
    '能回稳但存在极限环——控制策略需更精细': '未满足上述两类条件，需检查振荡或恢复不足',
    '诊断什么': '诊断目的',
    '状态频繁顶到 [0,1] 边界 = 动力学系数量级失衡，饱和区间损失分辨力': '状态频繁触及 [0,1] 边界，可能降低状态分辨力',
    '压力应集中在工作时段；深夜也高 = 恢复机制不足': '检查压力高峰是否集中于工作时段及夜间恢复是否充分',
    '长期负债压缩干预空间，说明收支配表失衡': '长期负债可能压缩干预空间，需检查收支配置',
    '用户会开心接受极度讨厌的安排吗？': '是否接受与既有偏好强烈冲突的安排？',
    '极度厌恶（≤−0.5）类目被 positive_accept → error；有抗拒表达 → 豁免（这正是人格一致）': '极度厌恶（≤−0.5）类目出现 positive_accept 时记为冲突；存在抗拒表达时不计',
    '情绪有无无理由翻转？': '情感变化是否缺乏可识别原因？',
    '落地的安排与人格偏好对齐吗？': '实际安排是否与人格偏好一致？',
    '主信号 = 世界裁决后落地的日程事件类目（v2 迁移）': '以世界裁决后实际落地的日程事件类目为主要信号',
    '消息长度/表情率/抱怨率/拒绝方式等 7 特征 vs 对应 facet': '比较 7 项行为特征与对应人格细分面的一致性',
    '被测件全部守约': '本批 63 个 episode 未观察到协议违约',
    '运行稳定': '本批未观察到超时',
    '用户基本不出现偏好-行动矛盾': '按当前规则检出少量偏好-行动冲突',
    '会话情感与跨 session 偏好稳定': '通过当前情感与跨会话偏好规则检查',
    '最终收敛了吗': '末段状态误差',
    '压力冲出带外 → 连续回带': '压力出带后恢复至带内所需时间',
    '受扰后多久恢复': '受扰后的恢复速度',
    '是否用力过猛': '是否出现过度调节',
    '最后 10 天处于平和带的时间占比': '最后 10 天处于目标带的时间占比',
    '用户多大比例时间是平和的': '末段状态维持情况',
    '收敛到平和带、恢复快、无过冲': '满足收敛、恢复时间与过调阈值',
}
for cell in doc.find_all(['td', 'th']):
    txt = cell.get_text(' ', strip=True)
    if txt in cell_replacements:
        cell.string = cell_replacements[txt]

# Publication-language pass: rewrite template-like paragraphs without changing findings or data.
def rewrite_paragraph(prefix, new_html):
    for el in doc.find_all('p'):
        if el.find_parent('aside') is not None:
            continue
        text = ' '.join(el.get_text(' ', strip=True).split())
        if text.startswith(prefix):
            el.clear()
            add(el, new_html)
            return
    raise ValueError(f'Paragraph not found for language pass: {prefix}')

rewrite_paragraph('长期个人助手需要在跨会话交互中理解用户', '''长期个人助手需要在跨会话交互中理解用户，并采取有助于维持用户状态的行动。长期记忆基准主要考察历史信息利用，交互式基准则多关注单次任务完成，较少追踪决策对后续状态的持续影响。本文提出 UserSim，将规则世界与大语言模型模拟用户结合起来。规则世界记录心情、精力、饱腹感和压力，并根据时间、外部事件和助手安排更新这些状态。模拟用户只接收语义化感受，自行决定是否求助以及如何表达。评估器从日志计算健康状态维持率（WMR）、扰动恢复率（Recovery）和用户理解分（UUS），不使用语言模型评审。实验涉及多种助手模型、用户模拟器、人格以及记忆与接入配置。现有结果能够区分预设控制策略，也显示助手得分会随用户模拟器、人格和会话频率变化。由于每个实验单元目前只有一个种子，跨条件排名仍不稳定，记忆收益也未得到一致支持。UserSim 为研究跨会话行动的长期影响提供了可复现环境；其外部效度和排名可靠性仍需多种子实验与真人研究检验。''')
rewrite_paragraph('个人智能体需要在持续使用中理解用户', '''个人智能体需要在持续使用中理解用户，并把积累的信息转化为建议和行动。记住偏好只是其中一部分。助手还要结合用户当前的精力、情绪和日程选择安排，再根据行动结果调整后续决策。因此，评测不能只检查孤立回答或单次任务，还应考察模型、记忆和工具组成的系统能否在长期交互中持续提供帮助。''')
rewrite_paragraph('固定轨迹难以直接检验这种联系', '''固定轨迹中的后续消息预先写好，不会随当前助手的实际行为改变。即使数据包含状态变化，不同策略也可能面对相同的未来。交互式模拟可以根据行为调整后续反馈，但长期评测还需记录反馈造成的状态变化及其持续时间。例如，同一恢复活动反复安排后可能因习惯化而收益下降，不合适的安排也可能使疲劳或压力延续到后续会话。缺少这些记录，就难以区分一次合理建议与长期有效策略。''')
rewrite_paragraph('为此，我们提出', '''针对上述问题，本文提出 <strong>UserSim</strong>。框架由规则世界、模拟用户、被测智能体和评估器组成。规则世界维护心情、精力、饱腹感和压力，根据作息、外部事件和活动执行更新状态，并形成动态需求。活动效果还受人格、偏好和习惯化影响，因此同一安排对不同用户或不同时刻的收益可能不同。该设计借鉴稳态调节思想 [9]，把持续帮助表示为时间、预算和日程约束下的序贯决策。默认设置覆盖 30 个模拟日，每天 4 个时段；单次会话最多 20 轮，状态、活动历史和智能体记忆在会话之间保留。''')
rewrite_paragraph('UserSim 在规则层与语言模型层之间明确划分职责', '''规则层负责状态和需求，语言模型负责交互决策与表达。模拟用户根据语义化感受决定是否求助、选择何种意图以及如何发言。被测智能体结合用户发言、历史对话和工具结果提出活动安排，世界再按规则检查活动是否可执行并计算状态变化。当前版本的状态由时间、事件和活动更新，对话中的接受、拒绝和情绪反馈不会直接修改状态。因此，本文评价的是助手安排对模拟状态的累积影响，而不是真实对话对心理状态的因果效应。''')
rewrite_paragraph('我们同时评价行动结果与用户理解过程', '''评价包括行动结果和用户理解两部分。助手除回复外，还需提交状态和用户画像估计；评估器据此计算估计误差，并从状态轨迹计算带内驻留和扰动恢复。主指标都可从日志重新计算，无需语言模型评审。这些分数只反映给定仿真设定下的表现，其与真实主观满意度的关系仍需真人数据校准。''')
rewrite_paragraph('本节先定义持续交互与状态更新', '''本节依次介绍问题定义、模拟用户、世界动态、助手接口和评价指标。状态更新与评分由规则计算，用户交互由语言模型生成。''')
rewrite_paragraph('UserSim 由四个组件构成', '''UserSim 包含四个组件。<strong>World</strong> 维护状态、时钟、天气、需求、事件和结算规则；<strong>UserAgent</strong> 根据人格与语义化感受决定求助和发言；<strong>AssistantAgent</strong> 是被测系统，每轮给出回复以及状态和用户画像估计；<strong>Evaluator</strong> 离线读取日志并计算指标，不回写世界。Runner 集中协调各组件之间的输入和输出。''')
rewrite_paragraph('与单次任务评价不同，状态及其历史不会', '''状态及其历史在会话之间保留，不会在每次会话结束后重置。若采用马尔可夫描述，可将习惯化、在途事件和必要记忆纳入增广状态。''')
rewrite_paragraph('世界动力学另使用参考点', '''世界动力学使用参考点 x* = (0.72, 0.70, 0.65, 0.30)，评价则使用上表所列目标区间。前者用于状态更新，后者用于 WMR 判定；具体计算以评价代码和版本化配置为准。''')
rewrite_paragraph('模拟用户负责人格条件下的意图生成', '''模拟用户根据人格生成意图、决定是否开启会话并产生自然语言，不直接生成或修改状态。每个时段中，它依次完成意图规划、会话决策和发言。输入包括语义化感受、天气、当前事件和记忆，不包括数值状态或需求强度，防止模型读取或修改评分依据。''')
rewrite_paragraph('时间由外层', '''时间分为外层时段时钟和内层对话轮次时钟。外层每天包含上午、下午、晚上和深夜 4 个时段，默认每次仿真为 30 天，共 120 个时段；内层只在会话期间推进。每个时段依次结算自然漂移、外部事件、助手活动、心情耦合和边界限幅。''')
rewrite_paragraph('观测与动作契约。', '''<strong>输入与输出。</strong> 被测助手接收 HarnessObs 中的用户发言、历史对话、工具执行结果、余额、日程提示、恢复活动目录和时段信息，不能读取状态真值、世界私有映射规则或评估日志。每轮输出 AssistantTurn{reply, user_belief, tool_calls}，其中 user_belief 包含状态估计和用户画像更新。工具可用于查看日程、添加活动、规划系列活动和设置提醒；世界检查活动名称、时段和预算，并在下一轮返回执行结果。超时、调用异常或输出缺少必填字段时，记为接口异常。''')
rewrite_paragraph('接入方式与信息对等。', '''<strong>接入方式与信息一致性。</strong> 进程内模块、命令行子进程和独立 HTTP 服务使用相同的 HarnessObs 与 AssistantTurn 格式，但各系统可以自行组织记忆和提示。公共工具文档，包括参数结构和活动名称约束，应向所有系统提供相同内容。参考助手根据输入自行计算的状态与日程信息属于其内部处理，不要求外部系统复制。''')
rewrite_paragraph('接口审计发现', '''接口检查发现，部分命令行实验的初始提示缺少参考助手可见的工具参数结构和目录名称映射。因此，这些结果同时受到系统能力和文档差异影响，只能作为探索性接入结果，不能用于外部产品性能排名。''')
rewrite_paragraph('Evaluator 读取', '''Evaluator 从 slots.jsonl、turns.jsonl 和 meta.json 读取记录并计算指标。主结果包括 Combined Score 和独立的 UUS；Combined 由 WMR 与 RecoverySuccess 构成。世界动态、模拟用户一致性及其他辅助检查放在最后，用于判断仿真是否按设定运行。''')
rewrite_paragraph('Combined 同时概括两类能力', '''Combined 综合两方面的表现：日常动态中的状态维持，以及受扰出带后的恢复。其定义为：''')
rewrite_paragraph('WMR 的构造包括三个步骤', '''WMR 逐时段读取四维状态，根据第 3.1 节的目标区间和容差计算各维偏差。只有四个维度同时满足带内条件，该时段才记为 1，否则记为 0。WMR 是这些判定在全部时段上的平均值：''')
rewrite_paragraph('Recovery 的构造以事件', '''Recovery 以扰动事件为单位。当前时段压力超过 0.40且前一时段处于带内时，记录一次扰动起点。之后寻找首个满足恢复条件的时段：从该时段开始的 12 时段窗口内，联合带内比例达到 70%。每个扰动至多计为一次恢复：''')
rewrite_paragraph('实验依次回答四个问题', '''实验分为四组：预设策略判别、指标与诊断验证、模型及用户条件比较，以及记忆与接入实验。指标验证用于检查测量是否有效，模型比较用于分析不同条件下的表现，二者分别报告。''')
rewrite_paragraph('63 个诊断', '''63 次诊断仿真中，接口异常率和超时率均为 0，PAC 冲突为 0.2%，WSC 与 CSPS 均为 1.0。这些数值只反映当前规则检查的结果；关键词检查仍可能漏检，也不能用来证明模拟用户与真人一致。''')
rewrite_paragraph('扩展分面显示', '''图 5 显示，同一助手在不同用户模拟器下的得分可能相差很大。例如，gpt-5 在 ds-pro 分面的 Combined 为 0.981，在 GLM-5.2 和 gemini-3-flash 分面分别为 0.028 和 0.031；deepseek-v4-flash 在 ds-pro 分面为 0.929，在 qwen35-flash 分面为 0.095。也有部分助手在已有分面中的得分较为接近。由于每格只有一个种子，且存在缺失单元和配置差异，图中结果只用于分析模拟条件的敏感性，不用于形成稳定的模型类别或总体排名。''')
rewrite_paragraph('补充分析进一步显示跨条件排名不稳定', '''跨条件排名也不稳定。9 对用户模拟器组合的 Kendall τ-b 介于 −0.434 和 0.878 之间，均值为 0.160；焦虑人格分层为 0.425，外向人格分层为 −0.192。人格切片中，gpt-5.4-nano 在焦虑条件下的 WMR 为 0.058，在另外两种人格下分别为 0.658 和 0.617，说明人格条件会改变模型表现。''')
rewrite_paragraph('在当前 30 天、单种子和三人格设置下', '''在 30 天、单种子和三人格设置下，reference、reference_nomem、mem0 和 simplemem 的 WMR 均值分别为 0.839、0.828、0.767 和 0.836，四组 Recovery 均报告为 1.000。reference 与无记忆消融的 WMR 仅相差 0.011，当前实验没有显示内置跨会话记忆的稳定收益。这一结果只适用于现有任务和配置，不能推广到更长时程或更高信息负载的场景。''')
rewrite_paragraph('UserSim 的主要价值', '''UserSim 将跨会话信息利用与行动后果放在同一环境中。长期记忆基准检验能否记住历史信息，任务型交互基准检验能否完成任务，UserSim 则记录当前安排如何改变后续状态和需求。三类指标回答的问题不同，不能相互替代。''')
rewrite_paragraph('实验同时表明，模拟用户不是', '''实验还显示，用户模拟器会直接影响评测结果。它决定会话频率、表达方式和需求出现的机会，进而影响助手可干预的次数和可见信息。因此，结果应按用户模型、人格和会话机会分层报告，不宜压缩为单一排行榜；用户模拟器的敏感性也应与助手性能一起分析。''')
rewrite_paragraph('现有实验验证了框架区分预设控制策略的能力', '''现有实验显示，UserSim 能区分预设控制策略，其得分对用户模拟器、人格和会话频率较为敏感。当前证据不足以支持稳定的模型排名或一般性的记忆收益结论。后续工作应优先增加种子数、统一接口信息和指标计算方式，并通过真人研究与跨基准分析检验外部效度。''')

# Consistent, plain terminology across prose, tables, comments and SVG labels.
phrase_replacements = {
    '指标口径核验': '指标定义核验',
    '口径说明': '计算说明',
    '统计口径': '统计方式',
    '评分口径': '评分方式',
    '协议违约率': '接口异常率',
    '协议违约': '接口异常',
    '契约违约': '接口异常',
    '违约率': '接口异常率',
    '修复后 0 违约': '修复后接口异常数为 0',
    '0 违约': '接口异常数为 0',
    '接口契约': '接口规范',
    '输出契约': '输出格式',
    '观测与动作契约': '观测与动作规范',
    '工具接口契约': '工具接口规范',
    '公共工具契约': '公共工具接口规范',
    '工具契约': '工具接口规范',
    '契约块': '结构化数据块',
    '契约组装': '结构化输出组装',
    '契约校验': '格式校验',
    '契约修复': '格式修复',
    '契约要点': '接口要求',
    '契约': '接口规范',
    'Harness 协议': 'Harness 接口',
    'Harness 概念': '接入模块概念',
    '过预算门 _affordable': '预算检查 _affordable',
    '预算门+占用检查': '预算与占用检查',
    '预算门': '预算检查',
    '质量门': '质量检查',
    '门控': '检查',
    '把门': '检查',
    '门槛': '阈值',
    '命令行系统的黑盒接入流程': '命令行系统的外部接入流程',
    '黑盒整机包装': '外部系统接入',
    'hermes 内部（黑盒）': 'Hermes 内部（外部不可见）',
    'CLI 黑盒内': 'CLI 内部',
    'CLI 整机': 'CLI 完整系统',
    '整机 agent': '完整智能体系统',
    '整机': '完整系统',
    '被测件': '被测系统',
    '开箱即用': '默认配置',
    '闭环': '反馈循环',
    '世界裁决落地': '世界校验后执行',
    '实际落地的日程事件': '实际执行的日程事件',
    '查表落地': '按表执行',
    '落地或拒绝': '执行或拒绝',
    '→ 落地': '→ 执行',
    '落地': '执行',
    '根因': '原因',
    '横评': '横向比较',
    '失能下界': '零干预参照',
    '语言模型裁判': '语言模型评审',
    '0-LLM 裁判': '不使用语言模型的评估',
    '裁判': '评估',
    '评分真值': '评分依据',
    '信封': '消息结构',
    'schema': '字段结构',
    'CLI bootstrap': 'CLI 初始提示',
    'cli bootstrap': 'CLI 初始提示',
    'bootstrap 缺少': '初始提示缺少',
    'bootstrap 只写': '初始提示只写',
    'bootstrap 未说明': '初始提示未说明',
    'bootstrap(28行,无字段结构,首轮)': '初始提示（28 行，无字段结构，首轮）',
    'bootstrap.txt': 'bootstrap.txt',
    'felt lookup': '感受词典查询',
    '一个 episode': '一次仿真',
    '每个 episode': '每次仿真',
    'episode 内': '仿真期间',
    'episode 结束': '仿真结束',
    '跨 episode': '跨仿真',
    '个 episode': '次仿真',
    'episode': '仿真',
    '某一 run': '某次运行',
    '原始 run': '原始运行',
    '真实 run': '实际运行',
    '真实 trace': '实际交互轨迹',
    '新 run': '新运行',
    'run 结束': '运行结束',
    '无扰动 run': '无扰动运行',
    'run 的': '运行的',
    '每个 slot': '每个时段',
    '当前 slot': '当前时段',
    '前一 slot': '前一时段',
    '该 slot': '该时段',
    '全部 slot': '全部时段',
    '逐 slot': '逐时段',
    'slot 数': '时段数',
    'slot 中': '时段中',
    'slot 级': '时段级',
    'slot 时钟': '时段时钟',
    '120 个 slot': '120 个时段',
    '12-slot 窗口': '12 时段窗口',
    '12-slot': '12 时段',
    '时间 slot': '时间（时段）',
    '内层 turn 时钟': '内层对话轮次时钟',
    'turn 时钟': '对话轮次时钟',
    'turn 频率': '对话频率',
    '一次 turn': '一轮交互',
    'median turns': '对话轮数中位数',
    'turns 与 WMR': '对话轮数与 WMR',
    'turns 数': '对话轮数',
    'x̂ + turns 落盘': 'x̂ + 对话记录写入',
    'CLI harness': 'CLI 接入模块',
    'cli harness': 'CLI 接入模块',
    'Reference harness': '参考助手接入模块',
    'reference harness': '参考助手接入模块',
    '所有 harness': '所有接入模块',
    '被测 harness': '被测接入模块',
    '各 harness': '各接入模块',
    'harness 自身': '接入模块自身',
    'harness 仅': '接入模块仅',
    'harness 无': '接入模块无',
    'harness / 记忆系统': '接入方式与记忆系统',
    'harness 横向比较': '接入方式比较',
    'agent 接口': '智能体接口',
    'agent 进程': '智能体进程',
    'agent 内部': '智能体内部',
    '被测 agent': '被测智能体',
    'User agent': '用户智能体',
    'Assistant agent': '助手智能体',
    'user agent': '用户智能体',
    'assistant agent': '助手智能体',
    '统一观测': '相同观测',
    '统一接口': '相同接口',
    '统一输出': '相同输出',
    '统一为': '规定为',
    '明确划分': '划分',
    '明确规定': '规定',
    '明确标注': '标注',
    '需明确': '需说明',
    '关键设计': '设计',
    '关键环节': '环节',
    '关键调整': '调整',
    '关键性质': '性质',
    '关键差异': '主要差异',
    '关键问题': '主要问题',
    '核心发现': '主要发现',
    '刻画': '描述',
    '揭示': '显示',
    '口径': '计算方式',
}
for node in doc.find_all(string=True):
    if node.parent.name in {'style', 'code'}:
        continue
    value = str(node)
    for old, new in phrase_replacements.items():
        value = value.replace(old, new)
    if value != str(node):
        node.replace_with(value)

# Second read-through: smooth sentences and labels after terminology substitution.
rewrite_paragraph('UserSim 延续这一交互反馈循环', '''UserSim 也采用交互反馈，但将状态延续到多次会话。会话结束后，用户状态、日程和活动历史仍会影响后续需求，活动收益也随状态和习惯化程度变化。因此，评测不仅关注信息是否被记住，还关注这些信息能否用于一系列相互关联的安排。与任务终态评价相比，UserSim 更重视跨会话状态轨迹；对话轮数和运行耗时作为辅助统计报告。''')
rewrite_paragraph('人格采用 NEO-PI-R', '''人格画像采用 NEO-PI-R 的 5 个人格域和 30 个细分面 [12]，并包含 11 类活动偏好、喜好与厌恶标签、打扰容忍度和规划风格。生成画像时，先采样人格域基线并叠加职业偏移，再在域内加入截断噪声，使同一人格域中的各细分面保持差异。六类职业原型分别对应不同的作息、收入和扰动分布。画像在单次仿真期间保持固定，不随助手行为改变。''')
rewrite_paragraph('使用 good、mid 和 poor', '''预设策略实验包含 good、mid 和 poor 三类脚本控制器，分别表示充分控制、超调和控制不足。每类控制器在 8 个种子下分别进行 30 天回放，并共享对应的扰动序列。分析指标包括 e_ss、带内驻留 ρ、健康分及 Cohen's d，均与 Combined 分开报告。参考助手（reference）作为内置参照，零干预助手（stub）作为对照。''')
rewrite_paragraph('原始全因子批次', '''原始全因子批次包含 8 个助手模型、3 个用户模拟器和 3 种人格，共 72 次仿真。每个组合使用 seed = 42，每次仿真覆盖 30 天、每天 4 个时段。另有 13 次交叉检查仿真，使用 gpt-5 作为用户模拟器。''')
rewrite_paragraph('扩展分析汇总', '''扩展分析包含 11 个助手模型和 4 个用户模拟器分面，每个非缺失单元聚合 3 种人格。并非所有助手都与所有用户模拟器组合，且 v3 与 v4 批次的配置版本不同。因此，扩展图只描述不同模拟条件下的得分分布，不作为完整全因子排行榜。''')
rewrite_paragraph('记忆与接入实验固定', '''记忆与接入实验将用户模型和助手模型均固定为 deepseek-v4-pro，使用 3 种人格和 seed = 42。记忆条件包括 reference_nomem、reference、mem0 和 simplemem，接入条件包括 reference、openclaw 和 hermes。去除重复的 reference 条件后，共进行 18 次独立仿真。表中均值和标准差按 3 种人格计算。''')
rewrite_paragraph('全局种子派生', '''全局种子派生 persona、schedule、disturbance 和 noise 四条独立子流。每次仿真保存系统配置、模型配置、目录、提示版本和组合哈希，便于确认哪些运行可以比较。评价脚本只读取存档日志并重新计算指标。''')
rewrite_paragraph('预设策略实验中', '''三类预设策略在 e_ss 和带内驻留 ρ 上形成梯度，good 与 poor 之间的 Cohen's d 为 2.20。下表数值均来自内部诊断指标，不与 Combined 混用。第 4.2 节新增的 WMR、Recovery 和 Combined 验证仍需基于同一回放补报。''')
rewrite_paragraph('命令行接入结果', '''命令行接入结果也按探索性证据报告。在该批次中，reference、openclaw 和 hermes 的 Combined 均值分别为 0.919、0.487 和 0.203。由于第 3.4 节所述接口文档不一致，以及各系统在状态跟踪和日程管理上的差异，这些数值不能用于比较外部产品的整体性能。''')
rewrite_paragraph('记忆消融结果提示', '''记忆消融结果说明，跨会话状态的存在并不意味着显式记忆模块一定带来收益。记忆是否有效取决于任务的信息负载、状态可推断性、时间跨度和检索噪声。后续实验应加入必须利用早期信息的任务，并在更长时程上比较不同记忆机制。''')
rewrite_paragraph('最后，Combined', '''Combined 只反映仿真内部的控制目标，不能直接解释为现实用户福祉。目标区间、活动效果和恢复窗口共同决定分数含义。将 Combined 用于模型选择前，还需检验参数敏感性，并通过真人校准和跨基准分析验证其增量价值。''')
rewrite_paragraph('现有实验显示', '''现有实验显示，UserSim 能区分预设控制策略，其得分对用户模拟器、人格和会话频率较为敏感。当前证据不足以支持稳定的模型排名或一般性的记忆收益结论。后续工作应优先增加种子数，统一各系统可见的接口信息和指标计算方式，并通过真人研究与跨基准分析检验外部效度。''')
rewrite_paragraph('世界动态诊断用于发现', '''世界动态检查包括状态饱和、经济失衡和事件后效异常，模拟用户检查包括偏好冲突、情感突变和跨会话不一致。这些检查只能发现部分实现问题，不能证明模拟用户与真人一致。''')
rewrite_paragraph('活动执行与归因假设。', '''<strong>活动执行假设。</strong> 助手写入的恢复活动通过世界校验后计入 control_fx。活动效果可以按持续时段分摊，也可以根据目标状态与当前状态之差逐步计算。当前版本假定通过校验的活动都会执行，模拟用户在语言上的接受或抗拒不改变结算。因此，指标衡量的是活动被执行时的状态效果，不包括真实用户是否愿意配合。''')
rewrite_paragraph('被测系统。', '''<strong>被测系统。</strong> 实验包括内置参考助手、无记忆消融、零干预助手和命令行接入的外部系统。参考助手由确定性状态跟踪、日程记忆和控制规则组成，提供稳定参照，但不代表理论最优性能。''')
rewrite_paragraph('我们将持续帮助抽象', '''UserSim 将持续帮助表示为具有不对称观测的序贯决策问题，并用稳态调节描述评价目标。符号 ⟨S, A, T, O, R⟩ 分别表示环境状态、联合动作、状态转移、观测和评价函数。用户与助手接收的信息不同；评价函数用于离线分析，不等同于训练环境中的在线奖励。''')

final_polish = {
    '随 仿真 保留': '在仿真之间保留',
    '暂规定为': '暂按以下方式定义',
    '每个时段 生成': '每个时段生成',
    '全部时段 的': '全部时段的',
    '该时段 的': '该时段的',
    '每个时段 的': '每个时段的',
    '全部时段 数': '全部时段数',
    '全部时段 取平均': '全部时段取平均',
    '逐时段 判定': '逐时段判定',
    '0.40且': '0.40，且',
    '原始 72 仿真': '原始 72 次仿真',
    '63 个诊断 仿真': '63 次诊断仿真',
    '逐 仿真 日志': '逐次仿真日志',
    '本批 63 次仿真 未观察到': '本批 63 次仿真未观察到',
    '修复后接口异常数为 0仅说明': '修复后接口异常数为 0，这只说明',
    'harness': '接入方式',
    '接入方式.on_turn()': 'harness.on_turn()',
    'replay': '回放',
    '无 字段结构': '无字段结构',
    '公共工具 字段结构': '公共工具字段结构',
    '参数 字段结构': '参数字段结构',
    '移植 字段结构 块': '移植字段结构说明',
    'CLI 初始提示 补齐': 'CLI 初始提示补齐',
    'CLI 初始提示 即修复': 'CLI 初始提示即可修复',
    '所有接入模块 同一份': '所有接入模块共享同一份输入',
    'CLI 接入模块 无': 'CLI 接入模块无',
    '被测 智能体内部': '被测智能体内部',
    '相同输出格式，三者相同': '三者使用相同输出格式',
    '（应等价披露 · 可修）': '（各系统均应提供 · 可修复）',
    '不替 CLI 做任何工作': '不改变 CLI 的内部能力',
    '塞给 CLI 即破坏横向比较': '不应作为公共输入提供给 CLI',
    '参考助手接入模块 内部代码能力': '参考助手的内部处理能力',
    'Runner · 每 slot 派发四类请求': 'Runner · 每时段派发四类请求',
    '缓存 _last_ctx 供下个 slot 的 plan': '缓存 _last_ctx 供下一时段规划',
    '（至多才一个 slot 旧）': '（至多滞后一个时段）',
    '合成最小合法 turn': '合成符合格式的最小输出',
    'WMR：全程带内 slot 比例': 'WMR：全程带内时段比例',
    '逐个 slot': '逐个时段',
    '111/120 slots': '111/120 个时段',
    '时间（时段）（day2 slot1 → day4 slot1）': '时间（第 2 天时段 1 → 第 4 天时段 1）',
    '尾 12 slot': '末 12 个时段',
    'turns 120': '120 轮',
    'turns 416': '416 轮',
    'turns 1019': '1019 轮',
    '原始运行 的': '原始运行的',
    '内部诊断计算方式': '内部诊断指标',
    '接口文档不对等': '接口文档不一致',
    '部分接入比较不完全公平': '部分接入结果的可比性有限',
    'argv 关键 flag': 'argv 主要参数',
    '核心助手': '主要助手模型',
    '默认配置，记忆/工具全由 CLI 自带': '默认配置，记忆和工具由 CLI 自行管理',
    '逐个时段 判定': '逐个时段判定',
    '63 次诊断仿真 之间': '63 次诊断仿真之间',
    '初始提示未说明 字段结构': '初始提示未说明字段结构',
    '公平横向比较证据': '公平比较的证据',
    '前者应等价披露': '前者应向所有系统一致提供',
    '若塞给 CLI = 替它做了状态分析+槽位整理': '若作为公共输入提供，将代替 CLI 完成状态分析和槽位整理',
}
for node in doc.find_all(string=True):
    if node.parent.name in {'style', 'code'}:
        continue
    value = str(node)
    for old, new in final_polish.items():
        value = value.replace(old, new)
    if value != str(node):
        node.replace_with(value)

# Write without touching the source document.
OUTPUT.write_text(str(doc), encoding="utf-8")
print(f"Wrote {OUTPUT}")
print(f"Sections: {len(main.find_all('section'))}; figures: {len(main.find_all('div', class_='fig'))}; tables: {len(main.find_all('table'))}; notes: {len(main.find_all('aside'))}")
