from pathlib import Path
from PIL import Image
import yaml

ROOT=Path('/Users/webdrag0n/Desktop/WORK-CD Lab/WORK-UserSim/UserSim/working files/decks/longagenteval_oral_zh-39417ca7')

def fill(c): return {'type':'solid','color':c}
def text(eid,x,y,w,h,s,size=13,color='$ink',bold=False,align='left',lh=1.28):
    return {'elementId':eid,'elementType':'text','bounds':[x,y,w,h],'content':{'text':s,'fontSize':size,'color':color,'bold':bold,'fontFamily':'MiSans','lineHeight':lh,'align':[align,'top'],'wrap':True}}
def rect(eid,x,y,w,h,fill_color=None,border_color=None,width=1):
    d={'elementId':eid,'elementType':'shape','bounds':[x,y,w,h],'shapeName':'rect'}
    if fill_color:d['fill']=fill(fill_color)
    if border_color:d['border']={'style':'solid','width':width,'color':border_color}
    return d

def related_page(num,title,section,rows,takeaway):
    path=ROOT/'pages'/f'page-{num}.page'
    p=yaml.safe_load(path.read_text())
    keep={'section','page-num','title','title-rule','source'}
    elements=[e for e in p['elements'] if e.get('elementId') in keep]
    for e in elements:
        if e.get('elementId')=='title':e['content']['text']=title
        if e.get('elementId')=='section':e['content']['text']=section
        if e.get('elementId')=='source':e['content']['text']='代表研究与评估范围依据论文第 2 节；“与本文的区别”仅比较论文明确讨论的评估对象。'
    table_rows=[]
    headers=['研究脉络','代表研究','评估设置与主要对象','与本文的关键区别']
    table_rows.append([{'text':h,'bold':True,'color':'#FFFFFF','fill':fill('$teal'),'fontSize':14} for h in headers])
    for row in rows:
        table_rows.append([{'text':cell,'fontSize':13,'color':'$ink','lineHeight':1.25,'align':['left','middle']} for cell in row])
    table={'elementId':'related-table','elementType':'table','bounds':[45,140,870,302],
           'columnWidths':[0.15,0.23,0.30,0.32],'rowHeights':[0.14,0.172,0.172,0.172,0.172,0.172],'rows':table_rows,
           'style':{'cellStyle':{'fontFamily':'MiSans','fontSize':13,'border':[None,None,{'style':'solid','width':1,'color':'$faint'},None],'fill':fill('$white')}}}
    elements += [table,rect('takeaway-bar',45,462,5,38,'$amber'),text('takeaway',62,460,850,44,takeaway,16,'$ink',True,lh=1.35)]
    p['elements']=elements
    path.write_text(yaml.safe_dump(p,allow_unicode=True,sort_keys=False,width=1000))

related_page(7,'相关工作：长期记忆与个性化评估','第一部分 · 研究背景和相关工作 / 长期记忆与个性化',[
['多会话记忆','Multi-Session Chat；MemoryBank；MemGPT','跨会话检索或总结早期对话；记忆强化、遗忘与外部存储','本文保留跨会话交互，同时记录执行活动造成的后续用户状态变化'],
['长对话记忆评估','LoCoMo；LongMemEval','回忆、时间推理、信息更新，以及历史中没有答案的情形','固定历史由本文的交互式历史取代，助手的行为会改变后续证据'],
['情感与工作流记忆','ES-MemEval；LongMemEval-V2','情感支持中的披露与变化情况；Web 环境中的工作流和状态','本文使用规则世界中的数值状态，并将状态与工具执行记录放在同一时间轴'],
['画像与偏好利用','LaMP；PrefEval','画像用于分类和生成；偏好是否影响响应或澄清行为','本文分别测量问卷答案一致率与行动后果，不用偏好遵循代替状态维持'],
['动态画像适配','PersonaMem','用户当前画像变化后，模型能否选择匹配的响应','本文进一步观察执行动作如何改变后续会话所继承的状态']],
'本页结论：既有研究系统评估信息保持和偏好使用；本文补充“执行之后，用户状态如何变化”这一维度。')

related_page(8,'相关工作：交互式智能体与工具使用评估','第一部分 · 研究背景和相关工作 / 交互式智能体',[
['应用与数据库状态','AppWorld；τ-bench；τ²-bench','应用状态、数据库目标与副作用；用户和智能体均可改变环境','本文除环境执行结果外，还记录用户内部状态在每个时间片的变化'],
['过程与里程碑','ToolSandbox；PAUSE','中间里程碑、轨迹特征，以及显式任务约束是否满足','本文的 WMR 不由任务目标或过程里程碑替代，而由完整状态轨迹计算'],
['逐步显现的偏好','UserBench','用户偏好随任务展开，澄清问题会改变合适的工具动作','本文同时考察澄清、预订与活动实际执行后的持续后果'],
['跨任务依赖','VitaBench 2.0；π-Bench','早期交互提供后续偏好；助手预测未明确表达的意图','本文的持久对象包括用户状态，且助手行为会改变后续交互历史'],
['多日服务时间线','VibeLifeBench；OptionWorld','世界持续推进时的及时行动；跨日机会与期限','本文进一步量化执行活动之后状态偏离的深度与持续时间']],
'本页结论：工具成功、目标达成和过程合理是不同判断；本文将执行结果延伸到用户状态轨迹。')

related_page(9,'相关工作：用户模拟与长期生活模拟','第一部分 · 研究背景和相关工作 / 用户模拟与生活模拟',[
['目标导向用户','Agenda-based simulator','以用户目标和待完成对话行为约束下一轮响应','本文用户可自主决定是否求助，意图可表现为明确请求或模糊感受'],
['生成式智能体','Generative Agents','检索经验，通过反思与规划生成开放行为','本文将开放式语言行为与数值状态更新分开建模'],
['情绪与满意度','EmoHarbor；τ-Emotion-Bench','内部评价、情绪支持、不满与会话终止','本文数值状态只由规则改变；用户言辞与内部状态可以不一致'],
['潜在想法与生活轨迹','LifeSide；LifeSim','潜在想法、生活事件、意图满足与画像恢复','本文评估者读取数值状态，用户只接收其文字描述'],
['持续生活评估','VibeLifeBench；OptionWorld','多周服务时间线、静默变化、跨日机会与期限','本文不仅记录机会或事件，还计算助手活动对用户状态的后续影响']],
'本页结论：语言模型负责用户的求助与表达；明确规则负责执行活动造成的数值状态变化。')

related_page(10,'相关工作：结果评分与内部状态建模','第一部分 · 研究背景和相关工作 / 结果评分与建模基础',[
['语言模型裁判','Zheng 等','对开放式回答或行为评分；存在位置、长度与自我偏好偏差','本文两项得分均不使用语言模型裁判，避免裁判幻觉和偏差进入 WMR'],
['独立满意度准则','PARADISE','将任务成功和对话成本与独立测量的用户满意度关联','本文没有对真人满意度进行校准，因此不宣称规则得分具有人类效度'],
['序列推荐模拟','RecSim','曝光改变潜在用户状态，并影响后续选择','本文借鉴持久潜在状态，但评分对象是明确规则世界中的状态轨迹'],
['稳态强化学习','Keramati 等','根据内部变量趋近目标的程度定义奖励','本文采用单侧偏离：状态落在正常方向之外才累计，不奖励额外超出'],
['习惯化','Rankin 等','重复刺激或活动的反应随重复出现而减弱','本文用恢复核建模活动收益衰减；该规则是简化假设，并非个体参数估计']],
'本页结论：规则评分提供精确重算和失败追踪能力；可复算性与真实用户效度仍需分别讨论。')

# 图件标注：在原图上叠加可编辑的中文说明，不修改原图文件。
def display_box(page,img_id='paper-figure'):
    im_el=next((e for e in page['elements'] if e.get('elementId')==img_id),None)
    if im_el is None:
        im_el=next(e for e in page['elements'] if e.get('elementType')=='image')
    x,y,w,h=im_el['bounds']; iw,ih=Image.open(ROOT/im_el['src']).size
    scale=min(w/iw,h/ih); dw,dh=iw*scale,ih*scale
    return x+(w-dw)/2,y+(h-dh)/2,dw,dh

def annotate(page,box,nx,ny,w,h,label,accent='$amber',highlight=None):
    x,y,dw,dh=box; ax=x+nx*dw; ay=y+ny*dh
    page['elements'].append(rect(f'anno{len(page["elements"])}-bg',round(ax,2),round(ay,2),w,h,'#F7F3E8F2',accent,1))
    page['elements'].append(text(f'anno{len(page["elements"])}-text',round(ax+7,2),round(ay+5,2),w-14,h-10,label,12,'$ink',True,lh=1.25))
    if highlight:
        hx,hy,hw,hh=highlight
        page['elements'].append(rect(f'anno{len(page["elements"])}-highlight',round(x+hx*dw,2),round(y+hy*dh,2),round(hw*dw,2),round(hh*dh,2),None,accent,2))

def getpage(n):return yaml.safe_load((ROOT/'pages'/f'page-{n}.page').read_text())
def putpage(n,p):(ROOT/'pages'/f'page-{n}.page').write_text(yaml.safe_dump(p,allow_unicode=True,sort_keys=False,width=1000))

for n in [5,23]:
    p=getpage(n); b=display_box(p)
    annotate(p,b,0.01,0.03,178,47,'① 午餐承诺对应的记录\n写入过去时段，未执行')
    annotate(p,b,0.42,0.46,190,47,'② 第 10 时间片执行晚餐\n状态变化进入只读日志',accent='$teal')
    putpage(n,p)
for n in [6,14]:
    p=getpage(n); b=display_box(p)
    annotate(p,b,0.01,0.78,190,44,'既有评估：回答得分\n或任务是否完成',accent='$blue')
    annotate(p,b,0.35,0.80,205,44,'本文：活动执行改变后续状态\n评分只读取日志',accent='$teal')
    annotate(p,b,0.73,0.05,165,42,'同一助手在三种人格下\nWMR 仍存在差异')
    putpage(n,p)
p=getpage(24); b=display_box(p)
annotate(p,b,0.02,0.03,178,40,'WMR：累计偏离深度\n偏离越久，得分越低',accent='$blue')
annotate(p,b,0.02,0.69,170,38,'UUS：20 道单选题\n逐题精确匹配',accent='$teal')
putpage(24,p)
p=getpage(32); b=display_box(p)
annotate(p,b,0.54,0.03,158,35,'虚线：贪心参考策略\n与无预订基线',accent='$blue')
annotate(p,b,0.69,0.72,148,45,'最低分助手与其余助手\n经校正后仍显著分离')
putpage(32,p)
p=getpage(34); b=display_box(p)
annotate(p,b,0.05,0.04,150,43,'R²＝0.74\n实际执行次数是主要驱动因素')
annotate(p,b,0.57,0.65,158,43,'会话发起越多\n助手可行动机会越多',accent='$teal')
putpage(34,p)
p=getpage(35); b=display_box(p)
annotate(p,b,0.02,0.01,145,32,'深蓝：实际执行',accent='$blue')
annotate(p,b,0.42,0.79,202,43,'gpt-5.4-nano：49.8% 的调用\n使用目录中不存在的活动')
putpage(35,p)
p=getpage(36); b=display_box(p)
annotate(p,b,0.03,0.06,176,40,'助手 51.0%\n低于始终回答 A 的 54.0%',accent='$blue')
annotate(p,b,0.64,0.67,215,42,'图中为助手均值相关 +0.90\n跨运行相关仅 +0.17（正文）',accent='$teal')
putpage(36,p)
p=getpage(37); b=display_box(p)
annotate(p,b,0.07,0.05,170,42,'7 种记忆系统\nWMR 为 0.42–0.53',accent='$blue')
annotate(p,b,0.69,0.58,150,45,'两个完整智能体\n低分伴随接口参数不匹配')
putpage(37,p)
p=getpage(38); b=display_box(p)
annotate(p,b,0.37,0.02,180,40,'anxious 列：多数助手更低\n空白表示没有有效运行',accent='$blue')
putpage(38,p)
p=getpage(39); b=display_box(p)
annotate(p,b,0.04,0.62,176,43,'四个区间依次约为\n59%／77%／75%／74%',accent='$blue')
annotate(p,b,0.57,0.04,165,36,'贪心参考策略\n各区间约 91%–94%')
putpage(39,p)
print('updated related-work tables and annotated 12 figure pages')
