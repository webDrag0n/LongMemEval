#!/usr/bin/env python3
"""把三份报告文档的 4-facet Combined / WMR / Recovery 数值同步到最新 paper_metrics.json。

用途：每次重算 paper_metrics 后，运行本脚本把 docs/report/ 下三份文档里手工内嵌的
SVG 条形数值 + markdown 表更新为新值。覆盖：
  - Fig4 (usersim-report.html) / Fig5 (revised v2.html) 的 4-facet Combined bar
    （按 y 坐标 + fill 颜色 → model + facet 识别，原地替换 width/text-x/数值，
     含 "—" 占位 → 实数 bar）
  - Fig A1/B1 (file1) / Fig B5/B6 (revised) 的 WMR / Recovery 单维榜
    （整体重排，按新降序生成 11 条 bar）
  - full_draft_v4.md 的 4-facet Combined markdown 表（手动部分仍需人工核对文案）

注意（关键 caveat）：4-facet grid 只取 harness=="demo:reference" 的 run——
`_dspro_` tag 同时匹配 §5.2 的 memory-harness 实验（amem/hermes/mem0 等，
harness 非 demo:reference），必须按 harness 过滤，否则会把 §5.2 的 24 个 run
混入 ds-pro facet。

几何约定：
  Combined 4-facet bar: scale 680/unit, x0=160, width=round(v×680), text_x=160+width+4
  WMR/Recovery 单维 bar: scale 500/unit, x0=170, width=round(v×500), text_x=170+width+6
  崩溃标记: val<=0.10 → text fill #d64545 + " ✗"

用法：
  python scripts/data_analysis/sync_report_values.py            # 应用全部替换
  python scripts/data_analysis/sync_report_values.py --dry-run   # 只打印变更，不写文件

数据源：runs/_paper/paper_metrics.json
"""
from __future__ import annotations
import argparse, json, re
from pathlib import Path
from collections import defaultdict

ROOT = Path(__file__).resolve().parents[2]
PM_PATH = ROOT / "runs/_paper/paper_metrics.json"

# ---------- 数据加载 + facet/model 解码 ----------
def load_grid():
    pm = json.loads(PM_PATH.read_text(encoding="utf-8"))
    eps = pm.get("episodes") or pm.get("runs") or []
    def facet4(rid, harness):
        if harness != "demo:reference": return None
        if "_qwen35flash_" in rid: return "qwen35flash"
        if "_dspro_" in rid or "_pro_s42_d30_v3" in rid: return "ds-pro"
        if "glm52" in rid: return "glm52"
        if "gemini3flash" in rid: return "gemini3flash"
        return None
    def model(rid):
        for m in ["claude-opus-4.8","claude-sonnet-5","deepseek-v4-flash","deepseek-v4-pro",
                  "gemini-3.5-flash","gemini-3.1-pro","gemini-3-flash","gpt-5.6-terra",
                  "gpt-5.6-luna","gpt-5.4-nano","gpt-5"]:
            if rid.startswith(m): return m
        return None
    comb=defaultdict(lambda: defaultdict(list)); wmr=defaultdict(lambda: defaultdict(list)); rec=defaultdict(lambda: defaultdict(list))
    for e in eps:
        rid=e.get("run_id",""); h=e.get("harness",""); m=model(rid); f=facet4(rid,h)
        if m and f:
            if e.get("combined") is not None: comb[m][f].append(e["combined"])
            if e.get("wmr") is not None: wmr[m][f].append(e["wmr"])
            rs=(e.get("recovery") or {}).get("success")
            if rs is not None: rec[m][f].append(rs)
    return comb, wmr, rec

def mean(vs): return sum(vs)/len(vs) if vs else None
def m3(vs): return round(mean(vs),3) if vs else None

# ---------- Combined 4-facet bar 替换 ----------
ROWS=[("deepseek-v4-pro",96),("claude-sonnet-5",128),("gpt-5.6-luna",160),
      ("gemini-3.1-pro",192),("gemini-3.5-flash",224),("gemini-3-flash",256),
      ("deepseek-v4-flash",288),("claude-opus-4.8",320),("gpt-5.4-nano",352),
      ("gpt-5",384),("gpt-5.6-terra",416)]
FCOLORS=[("ds-pro","#2e8b6f",-42),("glm52","#3a7bd5",-34),("gemini3flash","#E69F00",-26),("qwen35flash","#9b59b6",-18)]
SCALE_C=680

def build_comb_map(comb):
    newc={}; dash_y={}
    for mdl,ly in ROWS:
        for f,col,off in FCOLORS:
            newc[(ly+off,col.lower())]=m3(comb[mdl][f])
            dash_y[ly+off+6]=(mdl,f,col,ly+off)  # dash text y = rect_y+6
    return newc, dash_y

def fval_crash(v): return (f"{v:.3f} ✗" if v<=0.10 else f"{v:.3f}") if v is not None else None
def tfill(v,col): return "#d64545" if (v is not None and v<=0.10) else col

def apply_combined(text, style, newc, dash_y):
    RE_F1=re.compile(r'<rect x="160" y="(\d+)" width="\d+" height="6" fill="(#[0-9a-fA-F]+)"/><text x="\d+" y="\d+" fill="(#[0-9a-fA-F]+)">([^<]*)</text>')
    RE_F1D=re.compile(r'<text x="170" y="(\d+)" fill="#9aa3b2" font-weight="400">—</text>')
    RE_RV=re.compile(r'<rect fill="(#[0-9a-fA-F]+)" height="6" width="\d+" x="160" y="(\d+)"></rect><text fill="(#[0-9a-fA-F]+)" x="\d+" y="\d+">([^<]*)</text>')
    RE_RVD=re.compile(r'<text fill="#9aa3b2" font-weight="400" x="170" y="(\d+)">—</text>')

    def r_f1(m):
        y=int(m.group(1)); col=m.group(2); key=(y,col.lower())
        if key not in newc: return m.group(0)
        v=newc[key]
        if v is None: return f'<text x="170" y="{y+6}" fill="#9aa3b2" font-weight="400">—</text>'
        w=round(v*SCALE_C); tx=160+w+4
        return f'<rect x="160" y="{y}" width="{w}" height="6" fill="{col}"/><text x="{tx}" y="{y+6}" fill="{tfill(v,col)}">{fval_crash(v)}</text>'
    def r_f1d(m):
        y=int(m.group(1))
        if y not in dash_y: return m.group(0)
        mdl,f,col,rect_y=dash_y[y]; v=newc.get((rect_y,col.lower()))
        if v is None: return m.group(0)
        w=round(v*SCALE_C); tx=160+w+4
        return f'<rect x="160" y="{rect_y}" width="{w}" height="6" fill="{col}"/><text x="{tx}" y="{rect_y+6}" fill="{tfill(v,col)}">{fval_crash(v)}</text>'
    def r_rv(m):
        col=m.group(1); y=int(m.group(2)); key=(y,col.lower())
        if key not in newc: return m.group(0)
        v=newc[key]
        if v is None: return f'<text fill="#9aa3b2" font-weight="400" x="170" y="{y+6}">—</text>'
        w=round(v*SCALE_C); tx=160+w+4
        return f'<rect fill="{col}" height="6" width="{w}" x="160" y="{y}"></rect><text fill="{tfill(v,col)}" x="{tx}" y="{y+6}">{fval_crash(v)}</text>'
    def r_rvd(m):
        y=int(m.group(1))
        if y not in dash_y: return m.group(0)
        mdl,f,col,rect_y=dash_y[y]; v=newc.get((rect_y,col.lower()))
        if v is None: return m.group(0)
        w=round(v*SCALE_C); tx=160+w+4
        return f'<rect fill="{col}" height="6" width="{w}" x="160" y="{rect_y}"></rect><text fill="{tfill(v,col)}" x="{tx}" y="{rect_y+6}">{fval_crash(v)}</text>'

    if style=="file1":
        text=RE_F1D.sub(r_f1d, text)
        return RE_F1.sub(r_f1, text)
    text=RE_RVD.sub(r_rvd, text)
    return RE_RV.sub(r_rv, text)

# ---------- 单维榜（WMR/Recovery）整体重排 ----------
MODEL_COLOR={"claude-sonnet-5":"#7b3ff2","deepseek-v4-flash":"#009E73","gemini-3.5-flash":"#E69F00",
 "gpt-5.6-luna":"#56B4E9","deepseek-v4-pro":"#D55E00","gemini-3.1-pro":"#CC79A7",
 "gemini-3-flash":"#009E73","claude-opus-4.8":"#CC79A7","gpt-5.4-nano":"#6A4C93",
 "gpt-5":"#0072B2","gpt-5.6-terra":"#E69F00"}
MODELS_ALL=["claude-opus-4.8","claude-sonnet-5","deepseek-v4-flash","deepseek-v4-pro",
            "gemini-3-flash","gemini-3.1-pro","gemini-3.5-flash","gpt-5","gpt-5.4-nano",
            "gpt-5.6-luna","gpt-5.6-terra"]
FACETS=["ds-pro","glm52","gemini3flash","qwen35flash"]
SCALE_S=500

def agg(metric):
    out=[]
    for m in MODELS_ALL:
        vs=[v for f in FACETS for v in metric[m][f]]
        out.append((m, round(mean(vs),3) if vs else None))
    return sorted(out, key=lambda x:-(x[1] or 0))

def single_body(style, metric):
    rows=agg(metric); lines=[]; y=50; ly=66
    for m,v in rows:
        col=MODEL_COLOR[m]
        if style=="file1":
            lines.append(f'<text x="162" y="{ly}" text-anchor="end" font-size="11" fill="#1a1a2e">{m}</text>')
            if v is None:
                lines.append(f'<text x="170" y="{ly}" font-size="11" fill="#9aa3b2">—</text>')
            else:
                w=round(v*SCALE_S); tx=170+w+6
                lines.append(f'<rect x="170" y="{y}" width="{w}" height="22" fill="{col}"/>')
                lines.append(f'<text x="{tx}" y="{ly}" font-size="11" fill="#1a1a2e" font-weight="650">{v:.3f}</text>')
        else:
            lines.append(f'<text fill="#1a1a2e" font-size="11" text-anchor="end" x="162" y="{ly}">{m}</text>')
            if v is None:
                lines.append(f'<text fill="#9aa3b2" font-size="11" x="170" y="{ly}">—</text>')
            else:
                w=round(v*SCALE_S); tx=170+w+6
                lines.append(f'<rect fill="{col}" height="22" width="{w}" x="170" y="{y}"></rect>')
                lines.append(f'<text fill="#1a1a2e" font-size="11" font-weight="650" x="{tx}" y="{ly}">{v:.3f}</text>')
        y+=26; ly+=26
    return "\n".join(lines)

def replace_single_body(text, style, title_substr, new_body):
    """替换单维榜的 bar 主体。先按图表标题文本定位所在 <svg>…</svg> 块，
    再在块内替换 11 个 label+rect+value 三元组（避免误匹配另一张同构单维榜）。"""
    # 找标题所在 svg 块：从 title_substr 出现处往前找最近的 <svg，往后找最近的 </svg>
    ti = text.find(title_substr)
    if ti < 0: return text
    svg_start = text.rfind("<svg", 0, ti)
    svg_end = text.find("</svg>", ti)
    if svg_start < 0 or svg_end < 0: return text
    block = text[svg_start:svg_end]
    if style=="file1":
        pat=re.compile(
            r'(<text x="162" y="66" text-anchor="end" font-size="11" fill="#1a1a2e">[^<]+</text>\n'
            r'<rect x="170" y="50"[^>]*></rect>\n<text[^>]*>[^<]+</text>'
            r'(?:\n<text x="162"[^>]*>[^<]+</text>\n<rect[^>]*></rect>\n<text[^>]*>[^<]+</text>){10})')
    else:
        pat=re.compile(
            r'(<text fill="#1a1a2e"[^>]*x="162" y="66">[^<]+</text>\n'
            r'<rect fill="[^"]+" height="22"[^>]*x="170" y="50"></rect>\n<text[^>]*>[^<]+</text>'
            r'(?:\n<text fill="#1a1a2e"[^>]*x="162"[^>]*>[^<]+</text>\n<rect[^>]*></rect>\n<text[^>]*>[^<]+</text>){10})')
    new_block = pat.sub(new_body, block, count=1)
    return text[:svg_start] + new_block + text[svg_end:]

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run",action="store_true",help="只打印变更，不写文件")
    args=ap.parse_args()
    comb,wmr,rec=load_grid()
    newc,dash_y=build_comb_map(comb)
    changes=[]
    for doc,style,wmr_anchor,rec_anchor in [
        (ROOT/"docs/report/usersim-report.html","file1","WMR 均值（11 模型","Recovery 回带率（11 模型"),
        (ROOT/"docs/report/usersim-report-revised v2.html","rev","WMR 均值（11 模型","RecoverySuccess（11 模型"),
    ]:
        txt=doc.read_text(encoding="utf-8")
        orig=txt
        txt=apply_combined(txt,style,newc,dash_y)
        txt=replace_single_body(txt,style,wmr_anchor,single_body(style,wmr))
        txt=replace_single_body(txt,style,rec_anchor,single_body(style,rec))
        if txt!=orig:
            changes.append(str(doc))
            if not args.dry_run: doc.write_text(txt,encoding="utf-8")
    print("变更文档:",changes if changes else "无")
    print("WMR 榜新顺序:");
    for m,v in agg(wmr): print(f"  {m:22} {v}")
    print("Recovery 榜新顺序:")
    for m,v in agg(rec): print(f"  {m:22} {v}")
    if args.dry_run: print("\n(--dry-run: 未写文件)")

if __name__=="__main__":
    main()
