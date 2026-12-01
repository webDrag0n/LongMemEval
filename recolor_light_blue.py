from pathlib import Path
import yaml

ROOT=Path('/Users/webdrag0n/Desktop/WORK-CD Lab/WORK-UserSim/UserSim/working files/decks/longagenteval_oral_zh.draft-7085928d-44d0f5fd-27eaaf5f')
MAIN=ROOT/'longagenteval_oral_zh.draft-7085928d-44d0f5fd.pptd'
COLORS={
'#1B2A32':'#20384F','#000000':'#20384F','#1F2937':'#20384F','#333333':'#29465D',
'#66737A':'#5F7484','#D9DED9':'#D4E3ED','#006B67':'#3F7B9B','#24558D':'#376F95',
'#965000':'#729EB8','#F7F3E8':'#F2F7FB','#F7F3E8F2':'#EAF3F9F2',
'#F3F4F6':'#EAF3F9','#4472C4':'#5B93B3','#ED7D31':'#8EB6CC','#A5A5A5':'#B8CFDD',
'#FFC000':'#D6E7F1','#5B9BD5':'#7CA8C2','#70AD47':'#A8C4D6','#0563C1':'#2F6F94','#954F72':'#5C86A0'
}

def recolor(v):
    if isinstance(v,dict): return {k:recolor(x) for k,x in v.items()}
    if isinstance(v,list): return [recolor(x) for x in v]
    if isinstance(v,str): return COLORS.get(v,v)
    return v

main=yaml.safe_load(MAIN.read_text())
main['theme']['colors'].update({
'dk1':'#20384F','lt1':'#FFFFFF','dk2':'#20384F','lt2':'#EAF3F9','accent1':'#5B93B3','accent2':'#8EB6CC','accent3':'#B8CFDD','accent4':'#D6E7F1','accent5':'#7CA8C2','accent6':'#A8C4D6','hlink':'#2F6F94','folHlink':'#5C86A0','paper':'#F7FBFE','panel':'#DCEBF5','ink':'#20384F'})
main=recolor(main)
# 浅底章节页和结束页使用深色文字。
for key in ['text8','text9','text10','text11','text12','text13']:
    if key in main['theme']['textStyles']: main['theme']['textStyles'][key]['color']='#20384F'
MAIN.write_text(yaml.safe_dump(main,allow_unicode=True,sort_keys=False,width=1000))

for i in range(1,42):
    path=ROOT/'pages'/f'page-{i}.page'
    p=yaml.safe_load(path.read_text())
    if i in [3,13,31,41]: p['background']={'type':'solid','color':'$panel'}
    elif i==1:p['background']={'type':'solid','color':'#F2F7FB'}
    elif p.get('background',{}).get('color')=='$lt1':p['background']={'type':'solid','color':'$paper'}
    p=recolor(p)
    if i==1:
        for e in p['elements']:
            if e.get('elementId')=='right-field':e['fill']={'type':'solid','color':'$panel'}
            if e.get('elementId')=='teal-edge':e['fill']={'type':'solid','color':'#6A9BB8'}
    if i in [1,3,13,31,41]:
        def dark_text(v):
            if isinstance(v,dict): return {k:('#20384F' if k=='color' and x=='$lt1' else dark_text(x)) for k,x in v.items()}
            if isinstance(v,list): return [dark_text(x) for x in v]
            return v
        p=dark_text(p)
    path.write_text(yaml.safe_dump(p,allow_unicode=True,sort_keys=False,width=1000))
print('recolored 41 pages; image files untouched')
