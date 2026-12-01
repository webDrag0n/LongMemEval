from pathlib import Path
from PIL import Image
import yaml

ROOT=Path('/Users/webdrag0n/Desktop/WORK-CD Lab/WORK-UserSim/UserSim/working files/decks/longagenteval_oral_zh.draft-7085928d-44d0f5fd-27eaaf5f')

def fill(c):return {'type':'solid','color':c}
def text(eid,x,y,w,h,s,size=14,color='#20384F',bold=False,lh=1.32):
 return {'elementId':eid,'elementType':'text','bounds':[x,y,w,h],'content':{'text':s,'fontSize':size,'color':color,'bold':bold,'fontFamily':'MiSans','lineHeight':lh,'align':['left','top'],'wrap':True}}
def line(eid,x,y,w=2,h=330,color='#376F95'):
 return {'elementId':eid,'elementType':'line','bounds':[x,y,w,h],'viewBox':[w,h],'points':f'{w/2},0 {w/2},{h}','border':{'style':'solid','width':2,'color':color}}
def load(n):return yaml.safe_load((ROOT/'pages'/f'page-{n}.page').read_text())
def save(n,p):(ROOT/'pages'/f'page-{n}.page').write_text(yaml.safe_dump(p,allow_unicode=True,sort_keys=False,width=1000))
def display_box(p):
 im=next(e for e in p['elements'] if e.get('elementType')=='image');x,y,w,h=im['bounds'];iw,ih=Image.open(ROOT/im['src']).size;s=min(w/iw,h/ih);dw,dh=iw*s,ih*s;return im,(x+(w-dw)/2,y+(h-dh)/2,dw,dh)

# 第18页：人格种类与具体设置。
p=load(18);keep={'section','page-num','title','title-rule','source'};p['elements']=[e for e in p['elements'] if e.get('elementId') in keep]
for e in p['elements']:
 if e.get('elementId')=='title':e['content']['text']='模拟用户包含三种人格设置：沉稳内敛、热情外向与敏感焦虑'
 if e.get('elementId')=='source':e['content']['text']='论文第 3.2 节及补充材料；人格偏移与行为参数对应当前模拟器的 personalities 配置。'
headers=['人格设置','NEO-PI-R 领域偏移','计划、社交恢复与中断容忍','对外部扰动的响应']
rows=[headers,
['steady\n沉稳内敛','神经质 −14；尽责性 +12；外向性 −8；开放性 −2','提前规划；独处恢复；中断容忍度 0.20（较低）','情绪波动较小，恢复较快'],
['outgoing\n热情外向','外向性 +14；开放性 +10；神经质 −4；宜人性 +4','随遇而安；通过社交恢复；中断容忍度 0.80（较高）','对突发邀约和计划变化接受度高，可从中恢复'],
['anxious\n敏感焦虑','神经质 +14；宜人性 +8；开放性 +4；尽责性 −2','看心情安排；独处恢复；中断容忍度 0.25（较低）','突发事件冲击更明显，消化更慢']]
trows=[]
for r,row in enumerate(rows):
 trows.append([{'text':c,'fontSize':13 if r else 14,'bold':r==0,'color':'#FFFFFF' if r==0 else '#20384F','fill':fill('#3F7B9B') if r==0 else fill('#F7FBFE'),'lineHeight':1.22,'align':['center','middle'] if r==0 else ['left','middle']} for c in row])
p['elements'].append({'elementId':'persona-table','elementType':'table','bounds':[45,140,870,265],'columnWidths':[0.16,0.30,0.30,0.24],'rowHeights':[0.16,0.28,0.28,0.28],'rows':trows,'style':{'cellStyle':{'fontFamily':'MiSans','border':[None,None,{'style':'solid','width':1,'color':'#D4E3ED'},None]}}})
p['elements'] += [text('persona-note-title',50,428,300,26,'实验中的使用方式',18,'#376F95',True),text('persona-note',50,460,850,48,'三种人格在运行期间均保持固定，不会根据助手行为改变。每个人格内部，各助手面对配对的外部事件；人格设置同时影响意图表达、求助行为与状态响应。',15,'#20384F',False,1.35)]
save(18,p)

# 将大图调整为左图右释，并按原相对位置移动可编辑标注。
def side_layout(n,new_bounds,side_x,side_w,title,sections):
 p=load(n);im,old=display_box(p)
 # 记录标注的相对位置。
 ann=[]
 for e in p['elements']:
  if e.get('elementId','').startswith('anno') and 'bounds' in e:
   x,y,w,h=e['bounds'];ann.append((e,(x-old[0])/old[2],(y-old[1])/old[3]))
 im['bounds']=new_bounds;_,new=display_box(p)
 for e,nx,ny in ann:
  x,y,w,h=e['bounds'];e['bounds']=[new[0]+nx*new[2],new[1]+ny*new[3],w,h]
 p['elements']=[e for e in p['elements'] if e.get('elementId') not in {'side-rule','side-title','side-content'} and not e.get('elementId','').startswith('side-head-') and not e.get('elementId','').startswith('side-body-')]
 rich=[]
 for i,(head,body) in enumerate(sections):
  margin=12 if i else 0
  rich.append(f'<p style="margin-top:{margin}px"><span style="color:#3F7B9B"><strong>{head}</strong></span></p><p style="margin-top:3px">{body}</p>')
 p['elements'] += [line('side-rule',side_x-18,145,2,330),text('side-title',side_x,145,side_w,32,title,21,'#376F95',True),text('side-content',side_x,187,side_w,302,''.join(rich),13,'#20384F',False,1.28)]
 save(n,p)

side_layout(5,[35,137,610,365],680,230,'案例要点',[
('既有评估的缺口','只看回答或预订记录，无法判断承诺是否执行，也看不到执行后的用户状态。'),
('本文的解决方法','把对话、工具回执、活动执行和四维状态写入同一条时间线。'),
('图中证据','第 1 会话午餐未执行；第 3 会话晚餐在第 10 时间片执行；取消请求未改变原预订。'),
('读图结论','只读日志能够区分口头承诺、工具记录与实际状态后果。')])

side_layout(6,[35,140,620,345],690,220,'系统总览：从缺口到结果',[
('过去工作的限制','固定历史评估关注回答得分；任务级评估关注任务完成，均未追踪行动后的用户状态。'),
('我们怎么解决','建立基于规则的可执行环境，让活动改变持久状态；分别计算 WMR 与 UUS。'),
('怎么实现','用户接收文字感受并自主求助；助手调用工具；通过时段和预算检查后，活动到期执行。'),
('图中结果','固定用户模型与种子时，gpt-5.4-nano 在 anxious／outgoing／steady 下的 WMR 分别为 0.287／0.390／0.329。')])

side_layout(14,[35,140,620,345],690,220,'方法实现步骤',[
('1. 用户感知与求助','人格与历史决定意图；数值状态不直接暴露，只提供文字形式的感受。'),
('2. 助手决策与调用','助手读取对话、目录、预算、日程和历史回执，再决定是否预订。'),
('3. 世界执行与更新','通过检查后活动进入日程，到期执行；状态按漂移、事件、活动和耦合规则更新。'),
('4. 日志评分','对话、状态、动作和工具结果全部归档，评估者离线重算 WMR 与 UUS。')])

side_layout(23,[35,137,610,365],680,230,'执行记录的四个观察点',[
('第 1 会话：承诺未兑现','助手承诺寿喜烧午餐，工具却记录为过去时段的 workout，因此没有执行。'),
('第 3 会话：晚餐可执行','寿喜烧晚餐通过约束检查，在第 10 时间片实际执行。'),
('第 4 会话：取消未生效','用户要求取消，但没有取消工具操作，原预订继续保留。'),
('第 10 时间片：状态改变','饱腹感 0.626→0.748，压力 0.380→0.268；费用 180 写入同一记录。')])

# 第36页原本是横向通栏图，也改为左图右释。
side_layout(36,[35,150,630,168],700,210,'用户理解结果',[
('左图：问卷一致率','助手 51.0%；始终回答 A 为 54.0%；其他用户模型先验 70.8%；同一人格先验 78.7%。'),
('右图：相关性层级','图中助手均值相关为 +0.90；补充材料报告的跨运行相关仅为 +0.17，二者聚合层级不同。'),
('结论','高于随机猜测 25% 并不代表充分利用了对话；UUS 与 WMR 应分别报告。')])
p=load(36)
for e in p['elements']:
 if e.get('elementId')=='uus-note':
  e['bounds']=[45,355,620,105];e['content']['text']='答案先验不使用当前对话。固定回答 A 已略高于助手平均值，说明当前交互历史尚未转化为更准确的问卷答案预测。';e['content']['fontSize']=16
save(36,p)
print('updated persona page and side explanations for all large figures')
