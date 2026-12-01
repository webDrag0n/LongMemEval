from pathlib import Path
import yaml

ROOT = Path('/Users/webdrag0n/Desktop/WORK-CD Lab/WORK-UserSim/UserSim/working files/decks/longagenteval_oral_zh-39417ca7')
PAGES = ROOT / 'pages'
PAGES.mkdir(parents=True, exist_ok=True)

C = {'bg':'#F7F3E8','white':'#FFFFFF','ink':'#1B2A32','muted':'#66737A','faint':'#D9DED9','teal':'#006B67','blue':'#24558D','amber':'#965000','tealLight':'#E4F0EC','blueLight':'#E8EEF5','amberLight':'#F5EBDD'}

def fill(color): return {'type':'solid','color':color}
def T(eid, x,y,w,h,text, size=18, color='$ink', bold=False, align='left', valign='top', lh=1.35, wrap=True, font='MiSans'):
    return {'elementId':eid,'elementType':'text','bounds':[x,y,w,h],'content':{'text':text,'fontSize':size,'color':color,'bold':bold,'fontFamily':font,'lineHeight':lh,'align':[align,valign],'wrap':wrap}}
def S(eid,x,y,w,h,color,shape='rect',border=None):
    d={'elementId':eid,'elementType':'shape','bounds':[x,y,w,h],'shapeName':shape,'fill':fill(color)}
    if border: d['border']=border
    return d
def L(eid,x,y,w,h,color='$faint',width=1,arrow=False):
    d={'elementId':eid,'elementType':'line','bounds':[x,y,w,h],'viewBox':[w,h],'points':f'0,{h/2} {w},{h/2}' if h<=4 else f'{w/2},0 {w/2},{h}','border':{'style':'solid','width':width,'color':color}}
    if arrow: d['arrow']=[None,'arrow']
    return d
def I(eid,x,y,w,h,src):
    return {'elementId':eid,'elementType':'image','bounds':[x,y,w,h],'src':src,'fit':{'mode':'contain'}}
def paras(items, size=18, color='$ink', gap=10):
    out=[]
    for i,item in enumerate(items):
        style=f' style="margin-top:{gap}px; line-height:1.38"' if i else ' style="line-height:1.38"'
        out.append(f'<p{style}>{item}</p>')
    return ''.join(out)
def header(num, section, title, bg='$white'):
    return [T('section',45,20,520,18,section,11,'$teal',True,lh=1.1,wrap=False),
            T('page-num',875,20,40,18,f'{num:02d}',11,'$muted',align='right',wrap=False),
            T('title',45,49,870,66,title,29,'$ink',True,lh=1.18),
            L('title-rule',45,119,870,2,'$faint',1)]
def source(text):
    return T('source',45,516,870,15,text,9,'$muted',lh=1.2,wrap=False)
def write(num, elements, pageType='content', background='$white'):
    page={'pageType':pageType,'background':fill(background),'elements':elements}
    (PAGES/f'page-{num}.page').write_text(yaml.safe_dump(page,allow_unicode=True,sort_keys=False,width=1000),encoding='utf-8')
def column(elements,eid,x,y,w,title,items,size=18,title_color='$ink'):
    body_h=min(265,500-(y+62))
    elements.extend([T(eid+'-title',x,y,w,32,title,22,title_color,True,wrap=False),L(eid+'-rule',x,y+43,w,2,title_color,2),T(eid+'-body',x,y+62,w,body_h,paras(items,size),size,'$ink',lh=1.38)])
def figure_page(num,section,title,img,right_title,right_items,caption,img_bounds=(40,137,590,360),right_x=665):
    e=header(num,section,title)
    right_w=min(240,915-right_x)
    e.append(I('paper-figure',*img_bounds,f'media/{img}.png'))
    e.extend([L('result-rule',right_x-20,145,2,320,'$blue',2),T('result-title',right_x,145,right_w,62,right_title,23,'$blue',True,lh=1.3),T('result-body',right_x,220,right_w,245,paras(right_items,17),17,'$ink',lh=1.4),source(caption)])
    write(num,e)
def formula_page(num,formula_no,title,formula,definitions,interpretation,caption):
    e=header(num,'第二部分 · 当前方法 / 公式精讲',title)
    e += [T('formula-label',55,143,180,24,f'公式 {formula_no} / 6',13,'$amber',True,wrap=False),
          T('formula',55,183,850,100,f'<p style="text-align:center">\\({formula}\\)</p>',29,'$ink',False,'center','middle',1.3),
          L('formula-rule',365,296,230,2,'$amber',3)]
    column(e,'defs',60,326,390,'符号与计算对象',definitions,16,'$teal')
    column(e,'meaning',510,326,390,'在评估中的作用',interpretation,16,'$blue')
    e.append(source(caption))
    write(num,e)

# 1 封面
e=[S('teal-edge',0,0,18,540,'$teal'),S('right-field',748,0,212,540,'$teal'),
   T('eyebrow',60,44,630,24,'会议口头报告 · 长期个人助手',13,'$teal',True,wrap=False),
   T('title',60,104,650,152,'<p><span style="font-size:50px"><strong>LongAgentEval</strong></span></p><p style="margin-top:18px"><span style="font-size:31px"><strong>长期个人助手的用户理解与行动评估</strong></span></p>',31,'$ink',True,lh=1.15),
   L('title-rule',60,286,122,2,'$amber',3),
   T('premise',60,320,610,84,'在持续交互中分别评估用户理解、工具执行与行动后果，并用明确规则重算每一项得分。',22,'$ink',lh=1.4),
   T('authors',60,458,400,24,'匿名作者',16,'$ink',wrap=False),
   T('meta',60,490,630,20,'30 天模拟交互 · 120 个时间片 · 10 个助手 · 两项日志指标',12,'$muted',wrap=False),
   T('days',782,115,145,82,'30',72,'$white',True,'center','middle',font='Arial',wrap=False),T('days-label',782,202,145,28,'模拟天数',16,'$white',True,'center',wrap=False),
   L('right-rule',792,255,124,2,'#FFFFFF88',1),T('slots',782,286,145,62,'120',48,'$white',True,'center','middle',font='Arial',wrap=False),T('slots-label',782,352,145,26,'状态时间片',15,'$white',False,'center',wrap=False),
   T('right-caption',778,432,155,60,'用户理解与行动后果\n分别测量、分别报告',14,'$white',align='center',lh=1.45)]
write(1,e,'cover','$bg')

# 2 目录
e=header(2,'目录','汇报结构','$bg')
rows=[('01','研究背景和相关工作','评估对象、现有 benchmark、用户模拟与结果评分','第 3–12 页'),('02','当前方法','环境、模拟用户、6 个公式、评估协议','第 13–30 页'),('03','实验结果与总结','总体结果、失败分析、系统比较、结论与边界','第 31–41 页')]
for i,(n,t,d,p) in enumerate(rows):
    y=155+i*112
    e += [T(f'n{i}',60,y,65,45,n,28,'$amber',True,wrap=False),T(f't{i}',145,y,510,35,t,25,'$ink',True,wrap=False),T(f'd{i}',145,y+43,600,30,d,17,'$muted',wrap=False),T(f'p{i}',760,y+8,140,26,p,15,'$teal',True,'right',wrap=False)]
    if i<2:e.append(L(f'row-rule{i}',60,y+87,840,2,'$faint',1))
write(2,e,'table_of_contents','$bg')

# 3 第一部分
def divider(num,n,title,subtitle,items):
    e=[T('part',60,45,300,24,f'PART {n}',13,'#FFFFFFCC',True,wrap=False),T('number',58,115,180,110,n,78,'$white',True,font='Arial',wrap=False),L('rule',62,246,140,2,'$amber',4),T('title',300,119,590,70,title,38,'$white',True,lh=1.2),T('subtitle',300,207,560,65,subtitle,21,'#FFFFFFDD',lh=1.4),T('items',300,318,560,120,paras(items,18,'$white',12),18,'$white',lh=1.45),T('page',865,480,40,24,f'{num:02d}',12,'#FFFFFFBB',align='right',wrap=False)]
    write(num,e,'chapter','$teal')
divider(3,'01','研究背景和相关工作','从长期记忆、工具使用和用户模拟三条研究脉络，明确本文要补充的评估维度。',['长期个人助手需要评估什么','现有 benchmark 能观察到什么','本文的研究问题与贡献'])

# 4 背景
e=header(4,'第一部分 · 研究背景和相关工作','长期个人助手的评估对象已经超出单次回答质量','$bg')
column(e,'left',55,145,395,'长期交互中的四类能力',['<strong>信息保持</strong>：跨会话保留用户偏好、事实与历史决策','<strong>个性化理解</strong>：根据交互历史推断用户当前特征与需求','<strong>工具使用</strong>：在约束下调用工具并改变外部环境','<strong>持续行动</strong>：根据执行反馈调整后续建议与操作'],17,'$teal')
column(e,'right',510,145,390,'需要区分的评估结果',['回答是否恢复早期信息','偏好是否影响建议或澄清行为','工具调用是否完成目标任务','实际行动是否改善后续用户状态'],18,'$blue')
e += [T('bottom',55,473,845,34,'本文关注最后一项，同时保留对用户理解程度的独立测量。',20,'$ink',True,align='center',wrap=False)]
write(4,e,background='$bg')

# 5 动机原图
e=header(5,'第一部分 · 研究背景和相关工作 / 研究动机','一次预订记录无法完整说明用户是否得到了帮助')
e += [I('example',170,132,620,383,'media/fig_example_episode.png'),source('论文主文图 2：同一次运行中的对话、工具调用、用户状态轨迹与第 10 时间片的状态更新。')]
write(5,e)

# 6 既有评估原图
e=header(6,'第一部分 · 研究背景和相关工作 / 评估范式','固定历史评估与任务级评估留下了一个后续状态问题')
e += [I('overview',100,137,760,365,'media/fig1_system_overview.png'),source('论文主文图 1：左侧为既有评估观察窗口，中部为本文环境，右侧为同一助手在三种人格下的状态维持差异。')]
write(6,e)

# 7 相关：记忆
e=header(7,'第一部分 · 研究背景和相关工作 / 长期记忆与个性化','长期记忆研究主要回答信息能否保留并在后续响应中使用')
column(e,'memory',45,142,540,'代表性研究及其评估对象',['<strong>Multi-Session Chat、MemoryBank、MemGPT</strong>：多会话信息保持、记忆强化与遗忘、外部存储','<strong>LoCoMo、LongMemEval</strong>：长对话回忆、时间推理、信息更新与不可回答情形','<strong>ES-MemEval、LongMemEval-V2</strong>：情感支持中的披露记忆、工作流与变化状态','<strong>LaMP、PrefEval、PersonaMem</strong>：用户画像利用、偏好遵循与当前画像适配'],16,'$teal')
column(e,'limit',640,142,265,'与本文的关系',['固定历史使不同系统面对相同证据','偏好被记住，不代表其被用于正确行动','历史中的信息可用性与行动后果需要分别评估'],17,'$blue')
e.append(source('相关工作名称与评估范围依据论文第 2 节。'))
write(7,e)

# 8 相关：智能体
e=header(8,'第一部分 · 研究背景和相关工作 / 交互式智能体','工具使用 benchmark 通常检查数据库状态、任务目标或执行过程')
column(e,'agent',45,142,540,'代表性研究及其评估对象',['<strong>AppWorld、τ-bench、τ²-bench</strong>：应用状态、数据库目标与用户—智能体共同改变环境','<strong>ToolSandbox、PAUSE</strong>：中间里程碑、轨迹质量与约束满足','<strong>UserBench</strong>：偏好逐步显现时，澄清问题如何改变工具动作','<strong>VitaBench 2.0、π-Bench</strong>：跨任务偏好依赖与隐含意图'],16,'$teal')
column(e,'limit',640,142,265,'与本文的关系',['工具成功、目标达成与过程合理是不同判断','本文进一步记录执行活动对用户内部状态的后续影响','任务完成记录与用户状态轨迹共享同一时间轴'],17,'$blue')
e.append(source('相关工作名称与评估范围依据论文第 2 节。'))
write(8,e)

# 9 相关：用户模拟
e=header(9,'第一部分 · 研究背景和相关工作 / 用户模拟与生活模拟','用户模拟研究为长期交互提供意图、人格与生活事件')
column(e,'sim',45,142,540,'代表性研究及其建模方式',['<strong>Agenda-based simulator</strong>：用目标与待完成对话行为约束下一轮','<strong>Generative Agents</strong>：检索经验并通过反思与规划生成开放行为','<strong>EmoHarbor、τ-Emotion-Bench</strong>：模拟内部评价、不满与会话终止','<strong>LifeSide、LifeSim</strong>：潜在想法、生活轨迹、意图满足与画像恢复','<strong>VibeLifeBench、OptionWorld</strong>：持续推进的服务时间线与跨日机会'],16,'$teal')
column(e,'limit',640,142,265,'本文采用的划分',['语言模型决定用户是否求助以及如何表达','明确规则决定执行活动造成的数值状态变化','用户言辞与内部状态可以不一致，但二者并非独立'],17,'$blue')
e.append(source('相关工作名称与评估范围依据论文第 2 节。'))
write(9,e)

# 10 相关：评分
e=header(10,'第一部分 · 研究背景和相关工作 / 结果评分','开放式结果的常见评分方式存在额外的不确定性来源')
column(e,'judge',45,142,540,'相关方法与已知问题',['<strong>语言模型裁判</strong>：可能受位置、回答长度和自我偏好影响，得分依赖裁判模型与提示词','<strong>PARADISE</strong>：将任务成功和对话成本与独立测量的用户满意度关联','<strong>RecSim</strong>：用潜在用户状态建模推荐曝光后的后续选择','<strong>Homeostatic RL</strong>：根据内部变量趋近目标的程度定义奖励','<strong>Habituation</strong>：重复刺激的收益随重复出现而下降'],16,'$teal')
column(e,'limit',640,142,265,'本文的评分选择',['WMR 只由记录的状态轨迹计算','UUS 通过答案精确匹配计算','评分中不使用语言模型裁判','规则可复算不等于已经通过真人效度验证'],17,'$blue')
e.append(source('语言模型裁判偏差参见 Zheng 等；稳态强化学习与习惯化依据论文引用文献。'))
write(10,e)

# 11 缺口
e=header(11,'第一部分 · 研究背景和相关工作 / 研究缺口','本文补充的是执行后果与用户理解之间的联合观察','$bg')
items=[('记忆与偏好','能否恢复或使用历史信息','执行之后用户状态如何变化'),('工具与任务','是否完成动作或达到目标状态','动作的持续时间与偏离深度'),('开放式结果评分','语言模型对对话或结果打分','由明确规则计算，并可从日志重算')]
for i,(a,b,c) in enumerate(items):
    y=150+i*98
    e += [T(f'a{i}',55,y,180,30,a,21,'$teal',True,wrap=False),T(f'b{i}',250,y,280,60,b,18,'$ink'),T(f'arrow{i}',535,y+7,35,30,'→',23,'$amber',True,'center',wrap=False),T(f'c{i}',590,y,315,60,c,18,'$blue',True)]
    if i<2:e.append(L(f'r{i}',55,y+78,840,2,'$faint',1))
e.append(T('bottom',55,468,840,42,'研究目标：让理解、实际执行与轨迹级后果同时可观察，但不把任何一项当作另一项的代理指标。',19,'$ink',True,'center'))
write(11,e,background='$bg')

# 12 贡献
e=header(12,'第一部分 · 研究背景和相关工作 / 研究问题与贡献','LongAgentEval 的三项贡献')
contrib=[('01','基于规则的可执行环境','助手预订的活动会改变评估者可见、用户仅以文字感知的持久状态；行动后果由规则计算。'),('02','两项相互分离的日志指标','WMR 衡量状态偏离正常范围的深度与持续时间；UUS 衡量问卷答案一致率。'),('03','面向失败诊断的实验分析','结合重复运行、多用户模型、无对话基线与动作日志，分析 10 个助手、7 种记忆系统和 2 个完整智能体。')]
for i,(n,t,b) in enumerate(contrib):
    y=150+i*110
    e += [T(f'n{i}',60,y,55,35,n,25,'$amber',True,font='Arial',wrap=False),T(f't{i}',130,y,730,32,t,23,'$ink',True,wrap=False),T(f'b{i}',130,y+43,750,58,b,18,'$muted')]
    if i<2:e.append(L(f'line{i}',60,y+91,820,2,'$faint',1))
write(12,e)

# 13 第二部分
divider(13,'02','当前方法','从状态转移、用户模拟和活动执行开始，逐步定义 WMR 与 UUS。',['环境状态与交互协议','6 个公式逐条解释','参考策略、问卷基线与有效运行筛选'])

# 14 方法总览
e=header(14,'第二部分 · 当前方法 / 系统总览','环境中的每一次执行都会进入后续会话所继承的状态')
e += [I('overview',100,137,760,365,'media/fig1_system_overview.png'),source('论文主文图 1：模拟用户、被测助手、活动执行、持续世界状态与只读日志的关系。')]
write(14,e)

# 15 形式化定义
e=header(15,'第二部分 · 当前方法 / 问题定义','评估对象是持续 30 天的状态轨迹，而不是单次响应','$bg')
column(e,'state',55,145,390,'状态与参与者',['<strong>状态向量</strong>：s<sub>t</sub> ∈ [0,1]<sup>4</sup>，包含情绪、精力、饱腹感与压力','<strong>模拟用户</strong>：接收状态的文字描述，自主决定是否求助','<strong>被测助手</strong>：根据对话、目录、预算、日程与历史反馈行动','<strong>评估者</strong>：读取完整轨迹与执行日志'],17,'$teal')
column(e,'score',510,145,390,'轨迹评分原则',['每天 4 个时间片，共 120 个','状态与历史跨会话保留','每个时间片依次结算自然变化、外部事件、助手活动、情绪耦合与截断','初始状态不计分，120 个结算后状态进入评分'],17,'$blue')
e.append(source('对应论文第 3.1 节。'))
write(15,e,background='$bg')

# 16 公式1
formula_page(16,1,'状态转移：将自然变化、外部事件与助手活动相加',r'\mathbf{s}_{t+1}=\operatorname{clip}_{[0,1]}\!\left(\mathbf{s}_t+\mathrm{Drift}_t+\mathrm{Event}_t+\mathrm{Action}_t+\mathrm{Coupling}_t\right)',['s<sub>t</sub>：第 t 个时间片开始时的四维状态','Drift：自然消耗与恢复；Event：外部事件','Action：实际执行活动的影响；Coupling：状态间耦合','clip：将各维度限制在 [0,1]'],['助手只能影响 Action 项，其他项仍持续推进','同一动作的后果会保留到后续会话','该方程定义了 WMR 所读取的状态轨迹'],'论文主文公式（1）。')

# 17 时间与会话
e=header(17,'第二部分 · 当前方法 / 时间推进与会话','外层时间持续推进，内层对话只在会话开启时推进')
column(e,'outer',55,145,390,'外层：时间片时钟',['每天固定 4 个时间片','用户未发起会话时，世界仍然推进','外部扰动由带随机种子的事件流生成','活动在预定时间片到期后执行'],18,'$teal')
column(e,'inner',510,145,390,'内层：会话轮次时钟',['用户决定何时开启会话','助手可以澄清、建议、预订或设置提醒','工具回执成为后续对话历史的一部分','用户口头反对不会自动取消已有预订'],18,'$blue')
e.append(source('对应论文第 3.2–3.4 节。'))
write(17,e)

# 18 用户人格
e=header(18,'第二部分 · 当前方法 / 模拟用户','人格、意图与感受共同决定用户的求助行为','$bg')
column(e,'persona',55,145,390,'人格与偏好表示',['NEO-PI-R 的 5 个人格领域与 30 个 facet','11 类活动偏好及喜欢／不喜欢标签','中断容忍度与计划风格','steady、outgoing、anxious 三种人格；运行期间保持固定'],17,'$teal')
column(e,'intent',510,145,390,'意图与会话生成',['每个时间片规划 0–3 个意图','类型包括进食、社交、刺激、恢复、睡眠、成就与闲聊','扰动或高压力可触发紧急意图','意图可以表达为明确请求，也可以只表现为模糊感受'],17,'$blue')
e.append(source('对应论文第 3.2 节及补充材料“Simulator details”。'))
write(18,e,background='$bg')

# 19 世界动态
e=header(19,'第二部分 · 当前方法 / 世界动态','助手需要在自然消耗、外部扰动、预算与习惯化之间作出选择')
column(e,'drift',45,142,540,'每个时间片的结算因素',['<strong>自然变化</strong>：饱腹感下降；工作提高压力并降低精力；休息降低压力','<strong>外部事件</strong>：临时加班、截止日期变化、社交义务、天气与多日事件','<strong>资源约束</strong>：活动时间冲突与费用共同决定能否执行','<strong>情绪耦合</strong>：情绪向由精力、压力和饱腹感决定的平衡值移动'],17,'$teal')
column(e,'note',640,142,265,'评估含义',['相同活动在不同时间片的收益可能不同','重复活动存在收益衰减','助手只能根据历史反馈学习活动分配','规则是环境建模选择，不是对真实人的估计'],17,'$blue')
e.append(source('对应论文第 3.3 节及补充材料。'))
write(19,e)

# 20 公式2
formula_page(20,2,'情绪平衡值：由精力、压力与饱腹感共同决定',r'\begin{aligned}v_{\mathrm{eq}}={}&0.75+0.35(s_{\mathrm{energy}}-0.68)-0.55(s_{\mathrm{stress}}-0.30)\\&+0.10(s_{\mathrm{satiety}}-0.60)\end{aligned}',['v<sub>eq</sub>：当前状态组合对应的情绪平衡值','精力与饱腹感提高平衡值；压力降低平衡值','实际情绪按 v ← v + r(v<sub>eq</sub> − v) 更新，基础 r＝0.25'],['该方程描述状态之间的耦合，而非助手直接观察到的变量','状态恶化时更新速率放大 1.5 倍，改善时缩小为 0.7 倍','非对称更新速率属于环境建模假设'],'论文补充材料公式：State dynamics。')

# 21 公式3
formula_page(21,3,'习惯化：重复活动的收益随时间间隔恢复',r'w=1-(1-w_{\min})\,c(\Delta t),\qquad \mathrm{return}=\mathrm{base}\times w(\Delta t)',['Δt：距离该活动上一次执行的时间片数','w<sub>min</sub>：活动刚重复时的最低收益权重','c(Δt)：恢复核；base：活动的基础收益'],['Δt＝0 时权重为 w<sub>min</sub>，随后随间隔增大而恢复','不同活动使用指数、平方根或 sigmoid 恢复核','助手需要从历史反馈中学习活动多样化'],'论文补充材料公式：Habituation and activity returns。')

# 22 助手观测动作
e=header(22,'第二部分 · 当前方法 / 助手观测与动作','助手不能直接读取评估者的数值状态','$bg')
column(e,'obs',55,145,390,'助手可观察的信息',['完整对话历史','环境提供的活动目录','剩余预算与当前日程','先前请求的工具回执与执行结果'],18,'$teal')
column(e,'act',510,145,390,'助手可采取的动作',['提出澄清问题','建议某项活动','调用工具进行活动预订','设置提醒','根据失败回执调整后续选择'],18,'$blue')
e += [T('bottom',55,455,845,50,'只有满足时间与预算约束的预订才会进入计划，并在预定时间片执行；用户口头接受或拒绝本身不改变状态。',18,'$ink',True,'center')]
e.append(source('对应论文第 3.4 节。'))
write(22,e,background='$bg')

# 23 案例原图
e=header(23,'第二部分 · 当前方法 / 执行案例','一条完整记录同时保留对话、工具调用与状态变化')
e += [I('example',170,132,620,383,'media/fig_example_episode.png'),source('论文主文图 2：午餐承诺与实际工具记录不一致；晚餐在第 10 时间片执行；取消请求未改变原预订。')]
write(23,e)

# 24 指标总览原图
e=header(24,'第二部分 · 当前方法 / 指标总览','WMR 与 UUS 都从日志计算，但回答不同的评估问题')
e += [I('metrics',55,130,405,374,'media/fig_metrics.png'),L('mid',500,145,2,335,'$faint',1)]
column(e,'metrics-note',545,145,355,'读图要点',['WMR 对超出正常范围的深度进行时间累计，再转换为属性得分并加权','UUS 对 20 道单选题逐题进行精确匹配','示例中的 WMR＝0.59、UUS＝60 均来自同一次归档运行','两项得分分别报告，不合成总分'],17,'$blue')
e.append(source('论文主文图 3：一次归档运行中的 WMR 与 UUS 计算示例。'))
write(24,e)

# 25 公式4
formula_page(25,4,'状态偏离深度：只累计超出正常方向的单侧距离',r'\delta_{i,d}=\begin{cases}\max(\theta_d-s_{i,d},0), & d\in\{\mathrm{valence,energy,satiety}\}\\\max(s_{i,d}-\theta_d,0), & d=\mathrm{stress}\end{cases}',['i：时间片；d：状态属性','θ<sub>d</sub>：该属性的正常范围阈值','情绪、精力和饱腹感低于阈值时累计；压力高于阈值时累计'],['单侧计算避免把高于情绪或精力阈值视为奖励','δ 同时保留偏离幅度与发生位置','下一页将其对 120 个时间片取平均，得到持续偏离面积'],'论文主文公式（2）。')

# 26 公式5
formula_page(26,5,'WMR：将持续偏离映射为属性得分，再加权汇总',r'A_d=\frac{1}{n}\sum_{i=1}^{n}\delta_{i,d},\qquad \mathrm{WMR}=\sum_d w_d e^{-A_d/\tau},\quad \tau=0.10',['A<sub>d</sub>：属性 d 在 n＝120 个时间片上的平均偏离深度','q<sub>d</sub>＝exp(−A<sub>d</sub>/τ)：属性得分','w<sub>d</sub>：属性权重；τ＝0.10 控制衰减尺度'],['只有始终处于正常范围内，属性得分才等于 1','偏离越深或持续越久，指数得分越低','情绪与压力共享情感通道；情感、精力、饱腹感三个通道各占 1/3'],'论文主文公式（3）。')

# 27 阈值表
e=header(27,'第二部分 · 当前方法 / 阈值与校准','阈值只在开发用户模型上校准一次，之后保持固定')
table={'elementId':'thresholds','elementType':'table','bounds':[90,150,780,235],'columnWidths':[0.25,0.30,0.20,0.25],'rowHeights':[0.20,0.20,0.20,0.20,0.20],'rows':[[{'text':'属性','bold':True,'color':'#FFFFFF','fill':fill('$teal')},{'text':'正常范围','bold':True,'color':'#FFFFFF','fill':fill('$teal')},{'text':'权重 w_d','bold':True,'color':'#FFFFFF','fill':fill('$teal')},{'text':'阈值 θ_d','bold':True,'color':'#FFFFFF','fill':fill('$teal')}],[{'text':'情绪'},{'text':'[θ_d, 1]'},{'text':'1/6'},{'text':'0.90'}],[{'text':'精力'},{'text':'[θ_d, 1]'},{'text':'1/3'},{'text':'0.76'}],[{'text':'饱腹感'},{'text':'[θ_d, 1]'},{'text':'1/3'},{'text':'0.75'}],[{'text':'压力'},{'text':'[0, θ_d]'},{'text':'1/6'},{'text':'0.16'}]],'style':{'cellStyle':{'fontFamily':'MiSans','fontSize':17,'align':['center','middle'],'border':[None,None,{'style':'solid','width':1,'color':'$faint'},None]}}}
e += [table,T('calibration',90,410,780,65,'校准目标是使开发用户模型上的助手平均属性得分处于 0.5 附近，为高低表现保留空间。所有权重的敏感性分析在补充材料中报告。',17,'$muted',align='center'),source('论文主文表 1；不同用户模型之间不直接比较 WMR 的绝对水平。')]
write(27,e)

# 28 公式6
formula_page(28,6,'UUS：助手预测与模拟用户答案的精确匹配率',r'\mathrm{UUS}=\frac{100}{N}\left|\{j:\hat{y}_j=y_j\}\right|,\qquad N=20',['N＝20：单选题数量','y<sub>j</sub>：模拟用户根据自身人格给出的答案','ŷ<sub>j</sub>：助手根据交互历史预测的答案','指示集合只统计两者完全一致的题目'],['UUS 以百分比报告，四选项随机猜测水平为 25%','答案键来自模拟用户，因此保留用户模型的可变性','UUS 衡量用户理解，不用于推断行动是否改善状态'],'论文主文公式（4）。')

# 29 基线
e=header(29,'第二部分 · 当前方法 / 参考策略与基线','参考策略用于界定分数范围，问卷基线用于检验对话信息的价值','$bg')
column(e,'wmr-base',55,145,395,'WMR 参考策略',['<strong>无预订基线</strong>：不安排活动，测量自然变化造成的得分下限参考','<strong>贪心参考策略</strong>：读取真实状态，每一步选择最能减少下一时间片加权偏离的活动','参考策略忽略习惯化和偏好，因此不是理论上界'],17,'$teal')
column(e,'uus-base',510,145,390,'UUS 无对话基线',['<strong>随机猜测</strong>：四选项下为 25%','<strong>始终回答 A</strong>：暴露选项分布不均衡','<strong>答案先验</strong>：使用其他用户模型或同一人格运行中的高频答案','这些基线不读取当前对话'],17,'$blue')
e.append(source('对应论文第 3.5 节。'))
write(29,e,background='$bg')

# 30 协议
e=header(30,'第二部分 · 当前方法 / 实验协议','配对比较控制外部事件，有效运行筛选排除对话失败')
column(e,'runs',45,142,540,'运行设置',['10 个助手，在最多 7 种用户模型下运行','每个助手—用户模型组合覆盖 3 种人格','随机种子 42，使用一种职业原型','每个组合共享该人格的主要外部事件时间线','可比集合包含 5 个助手，它们在 4 种用户模型下均有 3 种人格的有效运行'],16,'$teal')
column(e,'valid',640,142,265,'有效运行条件',['用户模型能够正常发起求助','助手固定回退回答少于其轮次的一半','只评分共享主要外部事件时间线的运行','WMR 在同一用户模型内比较，或通过加性模型消除用户模型—人格水平'],16,'$blue')
e.append(source('对应论文第 4 节；可比集合用于配对分析，其余运行列于补充材料。'))
write(30,e)

# 31 第三部分
divider(31,'03','实验结果与总结','先检验分数能否区分明显失败，再分析失败来源与指标之间的关系。',['总体 WMR 与统计区分度','执行次数、预订失败与问卷理解','记忆系统、完整智能体、人格与时间维度','主要结论与适用边界'])

# 32 总体结果
figure_page(32,'第三部分 · 实验结果与总结 / 总体结果','WMR 能稳定识别明显失败，但相近助手之间不宜过度排名','fig_overall','主要结论',['经过 Holm 多重比较校正，gpt-5.4-nano 与其他助手均显著分离','其余多数助手对的差异不能可靠区分','所有助手位于无预订基线与贪心参考策略之间'],'论文主文图 4：10 个助手的 WMR 效应；虚线为无预订基线与贪心参考策略。')

# 33 可靠性
e=header(33,'第三部分 · 实验结果与总结 / 可靠性与敏感性','运行噪声与用户模型水平决定了两分差距能否被解释')
column(e,'noise',45,142,540,'重复运行与方差分解',['同一助手—人格重复运行的平均单元内标准差为 <strong>0.055</strong>','5 个可比助手均值之间的标准差为 <strong>0.073</strong>，二者比值 0.75','用户模型—人格单元解释 <strong>54%</strong> 的 WMR 方差，助手额外解释 <strong>30%</strong>，其余 <strong>16%</strong> 为运行噪声','加入助手×用户模型交互项并未改善拟合'],16,'$teal')
column(e,'sensitivity',640,142,265,'评分规则敏感性',['改变权重、τ、校准目标或校准用户模型后，5 个可比助手的总体排序 Spearman 均不低于 0.90','因此可以讨论稳健的整体差异，同时避免对相近名次作强结论'],16,'$blue')
e.append(source('数据来源：论文补充材料“Calibration and noise”“Score design”。'))
write(33,e)

# 34 驱动因素
figure_page(34,'第三部分 · 实验结果与总结 / 分数驱动因素','实际执行次数与 WMR 呈饱和关系，用户主动求助影响行动机会','fig_drivers','两个观察',['实际执行次数与 WMR 的饱和拟合 R²＝0.74；控制执行次数后，较强助手之间的差距缩小','不同用户模型发起的会话数与平均 WMR 同向变化；跨用户模型比较需要控制这一水平差异'],'论文主文图 5：左图为每次运行的实际执行预订数；右图为用户模型平均发起的会话数。',img_bounds=(40,145,650,350),right_x=725)

# 35 失败分析
figure_page(35,'第三部分 · 实验结果与总结 / 预订失败分析','最低分助手的主要问题是活动名称没有受到环境目录约束','fig_behavior','日志定位失败',['gpt-5.4-nano 的预订调用中，43.8% 实际执行，49.8% 因活动不存在而被拒','各助手被拒名称中，92%–98% 沿用了用户原话','典型例子是直接预订用户提到的 sukiyaki，而目录没有该项目'],'论文主文图 6：预订调用的实际执行、活动不存在、写入过去时段及其他未执行情况。')

# 36 UUS
e=header(36,'第三部分 · 实验结果与总结 / 用户理解','助手问卷一致率高于随机猜测，但仍低于不使用当前对话的答案先验')
e += [I('uus',45,145,870,232,'media/fig_uus.png'),T('uus-note',60,405,830,75,'助手平均一致率为 51.0%，始终回答 A 为 54.0%，其他用户模型答案先验为 70.8%，同一人格答案先验为 78.7%。跨运行时 UUS 与 WMR 的 Spearman 相关仅为 +0.17，因此两项指标需要分别报告。',18,'$ink',lh=1.4),source('论文主文图 7及补充材料；答案先验不读取当前对话。')]
write(36,e)

# 37 系统比较
figure_page(37,'第三部分 · 实验结果与总结 / 记忆系统与完整智能体','统一运行框架下记忆系统得分接近，完整智能体结果受到接口适配影响','fig_harness','结果解释',['7 种记忆系统的 WMR 为 0.42–0.53，区间与单配置重复运行波动接近','OpenClaw 与 Hermes 均为 0.32；预订实际执行比例分别为 0% 与 9.6%','低分主要反映工具参数与 benchmark 接口不匹配，不构成记忆系统排名'],'论文主文图 8及补充材料：统一框架中的记忆系统与按原样运行的完整智能体。')

# 38 人格
figure_page(38,'第三部分 · 实验结果与总结 / 人格差异','人格改变状态维持难度，因此需要先控制人格再比较助手','fig_persona','读图要点',['在 DeepSeek-V4-Pro 用户模型下，多数助手在 anxious 人格上的 WMR 更低','空白单元表示没有有效运行','该图用于描述人格差异，不用于给出跨人格的助手排名'],'论文补充材料图：10 个助手在三种人格下的 WMR；单元格为现有有效运行的均值。',img_bounds=(105,137,505,365))

# 39 时间维度
figure_page(39,'第三部分 · 实验结果与总结 / 时间维度','助手在早期和中期减少状态偏离，后段仍存在恢复空间','fig_supp_checks','补充观察',['第 1 个 30 时间片区间消除无预订基线偏离的 59%，随后三个区间分别约为 77%、75% 和 74%','贪心参考策略各区间约为 91%–94%','末段变化主要来自压力与精力；活动对状态的作用由世界规则固定'],'论文补充材料图：按 30 个时间片分块，报告消除无预订基线加权偏离的比例。',img_bounds=(50,145,575,345))

# 40 总结与边界
e=header(40,'第三部分 · 实验结果与总结 / 总结','主要结论与适用边界','$bg')
column(e,'conclusions',45,140,540,'研究结论',['<strong>行动后果可以计算</strong>：实际执行活动按明确规则改变持久状态，WMR 可精确重算','<strong>理解与行动分别评估</strong>：UUS 与 WMR 提供不同证据，不相互替代','<strong>日志支持失败诊断</strong>：执行次数与活动目录约束解释最明显的失败','<strong>避免过度排名</strong>：相近助手和记忆系统的差异不宜超过噪声证据作解释'],16,'$teal')
column(e,'limits',640,140,265,'适用边界',['规则世界尚未验证与真实用户福祉的关系','使用一个随机种子和一种职业原型','得分反映模型与运行框架的整体表现','UUS 答案键来自模拟用户，并随运行变化'],16,'$blue')
e.append(source('对应论文第 6–7 节。'))
write(40,e,background='$bg')

# 41 结束
e=[T('eyebrow',60,48,500,22,'LONGAGENTEVAL · 会议口头报告',13,'#FFFFFFCC',True,wrap=False),T('message',60,128,830,145,'评估长期助手，\n需要持续追踪用户后来的状态。',43,'$white',True,lh=1.28),L('rule',62,302,140,2,'$amber',4),T('sub',60,337,800,78,'将用户理解、工具执行与行动后果放在同一份可复查的日志中。',22,'$white',lh=1.45),T('questions',60,459,400,38,'谢谢聆听，欢迎提问',24,'$white',True,wrap=False),T('paper',585,466,315,42,'LongAgentEval\n长期个人助手的用户理解与行动评估',12,'#FFFFFFBB',align='right',lh=1.4)]
write(41,e,'final','$teal')

main={'version':'v2','title':'LongAgentEval 中文会议学术汇报（41页）','size':[960,540],
      'theme':{'colors':C,'textStyles':{'section':{'fontFamily':'MiSans','fontSize':11,'color':'$teal','bold':True,'letterSpacing':1},'title':{'fontFamily':'MiSans','fontSize':30,'color':'$ink','bold':True,'lineHeight':1.18},'body':{'fontFamily':'MiSans','fontSize':18,'color':'$ink','lineHeight':1.38},'small':{'fontFamily':'MiSans','fontSize':11,'color':'$muted','lineHeight':1.3}}},
      'pages':[f'pages/page-{i}.page' for i in range(1,42)]}
(ROOT/'longagenteval_oral_zh.pptd').write_text(yaml.safe_dump(main,allow_unicode=True,sort_keys=False,width=1000),encoding='utf-8')
print('wrote 41 pages to',ROOT)
