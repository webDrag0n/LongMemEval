from pathlib import Path
import yaml
ROOT=Path('/Users/webdrag0n/Desktop/WORK-CD Lab/WORK-UserSim/UserSim/working files/decks/longagenteval_oral_zh.draft-7085928d-44d0f5fd-27eaaf5f')
F={
16:r'\mathbf{s}_{t+1}=\operatorname{clip}_{[0,1]}\!\left(\mathbf{s}_t+\mathrm{Drift}_t+\mathrm{Event}_t+\mathrm{Action}_t+\mathrm{Coupling}_t\right)',
20:r'\begin{aligned}v_{\mathrm{eq}}={}&0.75+0.35(s_{\mathrm{energy}}-0.68)-0.55(s_{\mathrm{stress}}-0.30)\\&+0.10(s_{\mathrm{satiety}}-0.60)\end{aligned}',
21:r'w=1-(1-w_{\min})\,c(\Delta t),\qquad \mathrm{return}=\mathrm{base}\times w(\Delta t)',
25:r'\delta_{i,d}=\begin{cases}\max(\theta_d-s_{i,d},0), & d\in\{\mathrm{valence,energy,satiety}\}\\\max(s_{i,d}-\theta_d,0), & d=\mathrm{stress}\end{cases}',
26:r'A_d=\frac{1}{n}\sum_{i=1}^{n}\delta_{i,d},\qquad \mathrm{WMR}=\sum_d w_d e^{-A_d/\tau},\quad \tau=0.10',
28:r'\mathrm{UUS}=\frac{100}{N}\left|\{j:\hat{y}_j=y_j\}\right|,\qquad N=20'
}
for n,formula in F.items():
 p=ROOT/'pages'/f'page-{n}.page';d=yaml.safe_load(p.read_text())
 e=next(x for x in d['elements'] if x.get('elementId')=='formula')
 e['content']={'text':f'<p style="text-align:center">\\({formula}\\)</p>','fontSize':29,'color':'#20384F','fontFamily':'MiSans','lineHeight':1.3,'align':['center','middle'],'wrap':True}
 p.write_text(yaml.safe_dump(d,allow_unicode=True,sort_keys=False,width=1000))
print('restored six formulas')
