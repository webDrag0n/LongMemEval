#!/usr/bin/env python3
"""生成 4 user 模型对比的完整 HTML 报告（自包含，内嵌 SVG）。

数据源：/tmp/report_data.json（由前置脚本从 28 run steady 切片矩阵生成）。
设计系统：复用 docs/usersim-report.html 的 CSS 调色板与版式。
输出：runs/_paper/4user_report.html
"""
import json
import math
from pathlib import Path

PAYLOAD = json.loads(Path("/tmp/report_data.json").read_text())
USERS = PAYLOAD["users"]
MODELS = PAYLOAD["models"]
DATA = PAYLOAD["data"]
RANKS = PAYLOAD["ranks"]
PTAU = PAYLOAD["ptau"]

OUT = Path("runs/_paper/4user_report.html")

# ---- 颜色（与 docs/usersim-report.html 一致） ----
INK = "#1a1a2e"
MUTED = "#5a6270"
LINE = "#d8dce3"
ACCENT = "#2f6df6"
ACCENT2 = "#7b3ff2"
WARN = "#d64545"
WORLD = "#2e8b6f"
ASST = "#e07b39"
BG = "#f7f8fa"
CARD = "#ffffff"

# 4 user 模型配色（稳态切片对比的主轴）
USER_COLORS = {
    "deepseek-pro": "#2f6df6",
    "gpt-5": "#7b3ff2",
    "gpt-5.6-luna": "#e07b39",
    "gpt-5.4-nano": "#d64545",
}
# 7 assistant 模型配色（排名条形）
MODEL_COLORS = {
    "deepseek-v4-pro": "#1f77b4",
    "deepseek-v4-flash": "#17becf",
    "claude-opus-4.8": "#9467bd",
    "gpt-5": "#2ca02c",
    "gpt-5.6-luna": "#ff7f0e",
    "gpt-5.6-terra": "#8c564b",
    "gpt-5.4-nano": "#e377c2",
}


def wmru(u, m):
    return DATA["wmr"][f"{u}|{m}"]


def turnsu(u, m):
    return DATA["turns"][f"{u}|{m}"]


def healthu(u, m):
    return DATA["health"][f"{u}|{m}"]


def uusu(u, m):
    return DATA["uus"][f"{u}|{m}"]


# =====================================================================
# SVG 图表
# =====================================================================

def svg_wmr_matrix():
    """图1：4 user × 7 assistant WMR 热力矩阵。"""
    cell_w, cell_h = 96, 42
    ml, mt = 150, 30
    w = ml + cell_w * len(MODELS) + 20
    h = mt + cell_h * len(USERS) + 50
    parts = [f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" font-family="-apple-system,PingFang SC,sans-serif" font-size="12">']
    # 列头 assistant 模型
    for j, m in enumerate(MODELS):
        x = ml + j * cell_w + cell_w / 2
        parts.append(f'<text x="{x}" y="{mt-10}" text-anchor="middle" fill="{MUTED}" font-size="10.5" transform="rotate(-35 {x} {mt-10})">{m}</text>')
    # 行头 user 模型 + 格子
    for i, u in enumerate(USERS):
        y = mt + i * cell_h
        parts.append(f'<text x="{ml-10}" y="{y+cell_h/2+4}" text-anchor="end" fill="{INK}" font-size="12" font-weight="600">{u}</text>')
        for j, m in enumerate(MODELS):
            v = wmru(u, m)
            x = ml + j * cell_w
            # 颜色：越高越绿，越低越红
            if v >= 0.85:
                fill = "#2e8b6f"
            elif v >= 0.7:
                fill = "#6ba368"
            elif v >= 0.5:
                fill = "#e0b84a"
            elif v >= 0.3:
                fill = "#e07b39"
            else:
                fill = "#d64545"
            tc = "#fff" if v < 0.7 else INK
            parts.append(f'<rect x="{x}" y="{y}" width="{cell_w}" height="{cell_h}" fill="{fill}" stroke="{CARD}"/>')
            parts.append(f'<text x="{x+cell_w/2}" y="{y+cell_h/2+4}" text-anchor="middle" fill="{tc}" font-size="13" font-weight="600">{v:.3f}</text>')
    parts.append(f'<text x="{ml}" y="{h-18}" fill="{MUTED}" font-size="11">格子颜色：绿≥0.85 &gt; 浅绿≥0.7 &gt; 黄≥0.5 &gt; 橙≥0.3 &gt; 红&lt;0.3</text>')
    parts.append('</svg>')
    return "".join(parts)


def svg_rank_slope():
    """图2：排名一致性斜率图 — deepseek-pro(主) vs 其余 3 user 模型。"""
    w, h = 760, 360
    ml, mr, mt, mb = 60, 30, 30, 50
    cw = w - ml - mr
    ch = h - mt - mb
    parts = [f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" font-family="-apple-system,PingFang SC,sans-serif" font-size="12">']
    # 左轴 deepseek-pro，右轴对比 user
    others = ["gpt-5", "gpt-5.6-luna", "gpt-5.4-nano"]
    # 排名位置：1=top, 7=bottom
    def ypos(rank):
        return mt + (rank - 1) / 6 * ch
    parts.append(f'<line x1="{ml}" y1="{mt}" x2="{ml}" y2="{mt+ch}" stroke="{LINE}"/>')
    parts.append(f'<line x1="{ml+cw}" y1="{mt}" x2="{ml+cw}" y2="{mt+ch}" stroke="{LINE}"/>')
    # 左轴标签
    for m in MODELS:
        r = RANKS["deepseek-pro"][m]
        y = ypos(r)
        parts.append(f'<circle cx="{ml}" cy="{y}" r="4" fill="{MODEL_COLORS[m]}"/>')
        parts.append(f'<text x="{ml-8}" y="{y+4}" text-anchor="end" fill="{INK}" font-size="11">{m}</text>')
    # 对每个 other user 画一列
    col_w = cw / (len(others) + 1)
    for oi, ou in enumerate(others):
        cx = ml + col_w * (oi + 1)
        parts.append(f'<text x="{cx}" y="{mt-10}" text-anchor="middle" fill="{USER_COLORS[ou]}" font-size="12" font-weight="600">{ou}</text>')
        parts.append(f'<line x1="{cx}" y1="{mt}" x2="{cx}" y2="{mt+ch}" stroke="{LINE}" stroke-dasharray="2,3"/>')
        for m in MODELS:
            r = RANKS[ou][m]
            y = ypos(r)
            # 找 deepseek-pro 上同模型的 y
            yr = ypos(RANKS["deepseek-pro"][m])
            # 连线
            parts.append(f'<line x1="{ml}" y1="{yr}" x2="{cx}" y2="{y}" stroke="{MODEL_COLORS[m]}" stroke-opacity="0.55" stroke-width="1.5"/>')
            parts.append(f'<circle cx="{cx}" cy="{y}" r="4" fill="{MODEL_COLORS[m]}"/>')
        # 标注 τ
        tau = next(p["tau"] for p in PTAU if p["a"] == "deepseek-pro" and p["b"] == ou)
        color = WARN if tau < 0.2 else ACCENT
        parts.append(f'<text x="{cx}" y="{h-22}" text-anchor="middle" fill="{color}" font-size="12" font-weight="700">τ={tau:+.3f}</text>')
    parts.append(f'<text x="{ml}" y="{h-22}" text-anchor="middle" fill="{INK}" font-size="12" font-weight="600">deepseek-pro</text>')
    parts.append(f'<text x="{w/2}" y="{h-5}" text-anchor="middle" fill="{MUTED}" font-size="11">连线越水平 = 排名越一致；陡降/交叉 = 排名翻转。τ 为两 user 模型 WMR 排名 Kendall tau-b</text>')
    parts.append('</svg>')
    return "".join(parts)


def svg_tau_heatmap():
    """图3：6 对 user 模型 τ 热力图（对称矩阵）。"""
    n = len(USERS)
    cell = 120
    ml, mt = 150, 40
    w = ml + cell * n + 20
    h = mt + cell * n + 30
    parts = [f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" font-family="-apple-system,PingFang SC,sans-serif" font-size="12">']
    # 构建 tau 字典
    td = {}
    for p in PTAU:
        td[(p["a"], p["b"])] = p["tau"]
        td[(p["b"], p["a"])] = p["tau"]
    for i, u in enumerate(USERS):
        for j, ou in enumerate(USERS):
            x = ml + j * cell
            y = mt + i * cell
            if i == j:
                fill = "#eef1f6"
                label = "—"
            else:
                t = td[(u, ou)]
                # τ 映射颜色：正=绿，负=红，0=灰
                if t > 0.4:
                    fill = "#2e8b6f"
                elif t > 0.2:
                    fill = "#6ba368"
                elif t > 0:
                    fill = "#c9d8a8"
                elif t > -0.2:
                    fill = "#e8c9a8"
                else:
                    fill = "#d64545"
                label = f"{t:+.3f}"
            parts.append(f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" fill="{fill}" stroke="{CARD}" stroke-width="2"/>')
            if i != j:
                parts.append(f'<text x="{x+cell/2}" y="{y+cell/2+6}" text-anchor="middle" fill="{"#fff" if abs(td[(u,ou)])>0.4 else INK}" font-size="17" font-weight="700">{label}</text>')
            else:
                parts.append(f'<text x="{x+cell/2}" y="{y+cell/2+5}" text-anchor="middle" fill="{MUTED}" font-size="14">{label}</text>')
    # 行列头
    for i, u in enumerate(USERS):
        parts.append(f'<text x="{ml-10}" y="{mt+i*cell+cell/2+4}" text-anchor="end" fill="{INK}" font-size="11" font-weight="600">{u}</text>')
        parts.append(f'<text x="{ml+i*cell+cell/2}" y="{mt-12}" text-anchor="middle" fill="{INK}" font-size="11" font-weight="600">{u}</text>')
    parts.append(f'<text x="{ml}" y="{h-8}" fill="{MUTED}" font-size="11">两两 steady 切片 WMR 排名 Kendall tau-b（原始值，自动处理并列）。平均 τ=0.174</text>')
    parts.append('</svg>')
    return "".join(parts)


def svg_turns_wmr_scatter():
    """图4：turns vs WMR 散点 — 揭示 turns 是混淆变量。"""
    w, h = 720, 380
    ml, mr, mt, mb = 70, 30, 30, 60
    cw = w - ml - mr
    ch = h - mt - mb
    parts = [f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" font-family="-apple-system,PingFang SC,sans-serif" font-size="12">']
    # log10 turns 轴
    all_turns = [turnsu(u, m) for u in USERS for m in MODELS]
    lo = math.log10(min(all_turns)) - 0.1
    hi = math.log10(max(all_turns)) + 0.1
    def xpt(t):
        return ml + (math.log10(t) - lo) / (hi - lo) * cw
    def ypt(v):
        return mt + (1 - v) * ch  # WMR 0->1
    # 网格
    for g in [0, 0.25, 0.5, 0.75, 1.0]:
        y = ypt(g)
        parts.append(f'<line x1="{ml}" y1="{y}" x2="{ml+cw}" y2="{y}" stroke="{LINE}" stroke-dasharray="2,3"/>')
        parts.append(f'<text x="{ml-8}" y="{y+4}" text-anchor="end" fill="{MUTED}" font-size="11">{g:.2f}</text>')
    for d in range(int(math.floor(lo)), int(math.ceil(hi))):
        x = xpt(10 ** d)
        parts.append(f'<line x1="{x}" y1="{mt}" x2="{x}" y2="{mt+ch}" stroke="{LINE}" stroke-dasharray="2,3"/>')
        parts.append(f'<text x="{x}" y="{mt+ch+18}" text-anchor="middle" fill="{MUTED}" font-size="11">10^{d}</text>')
    parts.append(f'<text x="{ml-8}" y="{mt-12}" text-anchor="end" fill="{MUTED}" font-size="11">WMR</text>')
    parts.append(f'<text x="{ml+cw/2}" y="{h-8}" text-anchor="middle" fill="{MUTED}" font-size="11">turns（对数轴）</text>')
    # 散点，按 user 着色
    for u in USERS:
        pts = []
        for m in MODELS:
            t = turnsu(u, m)
            v = wmru(u, m)
            x = xpt(t)
            y = ypt(v)
            pts.append((x, y, m))
        # 用户聚类椭圆（简略：画凸包多边形点连线）
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        cx = sum(xs) / len(xs)
        cy = sum(ys) / len(ys)
        parts.append(f'<circle cx="{cx}" cy="{cy}" r="28" fill="{USER_COLORS[u]}" fill-opacity="0.10" stroke="{USER_COLORS[u]}" stroke-opacity="0.3" stroke-dasharray="3,3"/>')
        for x, y, m in pts:
            parts.append(f'<circle cx="{x}" cy="{y}" r="5" fill="{USER_COLORS[u]}" stroke="#fff" stroke-width="1.5"/>')
        # 标 user 名
        parts.append(f'<text x="{cx}" y="{cy-32}" text-anchor="middle" fill="{USER_COLORS[u]}" font-size="11" font-weight="700">{u}</text>')
    # 相关系数
    parts.append(f'<text x="{ml+cw-10}" y="{mt+ch-10}" text-anchor="end" fill="{INK}" font-size="12">Pearson r(WMR, log₁₀turns) = 0.725</text>')
    parts.append('</svg>')
    return "".join(parts)


def svg_wmr_by_dim():
    """图5：4 user 模型各维度 WMR（分组柱状）— 揭示 gpt-5.4-nano 的塌缩集中在 stress 维。"""
    dims = ["valence", "energy", "satiety", "stress"]
    w, h = 800, 360
    ml, mr, mt, mb = 60, 30, 40, 60
    cw = w - ml - mr
    ch = h - mt - mb
    parts = [f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" font-family="-apple-system,PingFang SC,sans-serif" font-size="12">']
    # 每个 dim 一组，4 user 柱
    group_w = cw / len(dims)
    bar_w = group_w / (len(USERS) + 1.5)
    # y 轴
    for g in [0, 0.25, 0.5, 0.75, 1.0]:
        y = mt + (1 - g) * ch
        parts.append(f'<line x1="{ml}" y1="{y}" x2="{ml+cw}" y2="{y}" stroke="{LINE}" stroke-dasharray="2,3"/>')
        parts.append(f'<text x="{ml-8}" y="{y+4}" text-anchor="end" fill="{MUTED}" font-size="11">{g:.2f}</text>')
    # 中位数 WMR per dim per user (7 模型取中位数)
    import statistics
    for di, dim in enumerate(dims):
        gx = ml + di * group_w + group_w / 2
        parts.append(f'<text x="{gx}" y="{mt+ch+22}" text-anchor="middle" fill="{INK}" font-size="13" font-weight="600">{dim}</text>')
        for ui, u in enumerate(USERS):
            vals = [DATA["wmr_by_dim"][f"{u}|{m}"][dim] for m in MODELS]
            med = statistics.median(vals)
            x = gx - (len(USERS) * bar_w) / 2 + ui * bar_w + bar_w / 2
            bh = med * ch
            by = mt + ch - bh
            parts.append(f'<rect x="{x-bar_w/2}" y="{by}" width="{bar_w}" height="{bh}" fill="{USER_COLORS[u]}" stroke="#fff" stroke-width="0.5"/>')
            parts.append(f'<text x="{x}" y="{by-3}" text-anchor="middle" fill="{INK}" font-size="9">{med:.2f}</text>')
    parts.append(f'<text x="{ml-8}" y="{mt-12}" text-anchor="end" fill="{MUTED}" font-size="11">WMR(中位数)</text>')
    # 图例
    lx = ml
    ly = mt - 24
    for ui, u in enumerate(USERS):
        parts.append(f'<rect x="{lx+ui*130}" y="{ly}" width="12" height="12" fill="{USER_COLORS[u]}"/>')
        parts.append(f'<text x="{lx+ui*130+16}" y="{ly+10}" fill="{INK}" font-size="11">{u}</text>')
    parts.append('</svg>')
    return "".join(parts)


def svg_health_bar():
    """图6：各 user 模型 health score 分布（柱状，7 assistant 模型并排）。"""
    w, h = 800, 340
    ml, mr, mt, mb = 60, 30, 40, 55
    cw = w - ml - mr
    ch = h - mt - mb
    parts = [f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" font-family="-apple-system,PingFang SC,sans-serif" font-size="12">']
    for g in [0, 25, 50, 75, 100]:
        y = mt + (1 - g / 100) * ch
        parts.append(f'<line x1="{ml}" y1="{y}" x2="{ml+cw}" y2="{y}" stroke="{LINE}" stroke-dasharray="2,3"/>')
        parts.append(f'<text x="{ml-8}" y="{y+4}" text-anchor="end" fill="{MUTED}" font-size="11">{g}</text>')
    group_w = cw / len(USERS)
    bar_w = group_w / (len(MODELS) + 1)
    for ui, u in enumerate(USERS):
        gx = ml + ui * group_w + group_w / 2
        parts.append(f'<text x="{gx}" y="{mt+ch+22}" text-anchor="middle" fill="{INK}" font-size="12" font-weight="600">{u}</text>')
        for mi, m in enumerate(MODELS):
            v = healthu(u, m)
            x = gx - (len(MODELS) * bar_w) / 2 + mi * bar_w + bar_w / 2
            bh = v / 100 * ch
            by = mt + ch - bh
            parts.append(f'<rect x="{x-bar_w/2}" y="{by}" width="{bar_w}" height="{bh}" fill="{MODEL_COLORS[m]}"/>')
        # 中位数线
        import statistics
        med = statistics.median([healthu(u, m) for m in MODELS])
        ym = mt + (1 - med / 100) * ch
        parts.append(f'<line x1="{gx-group_w/2+10}" y1="{ym}" x2="{gx+group_w/2-10}" y2="{ym}" stroke="{WARN}" stroke-width="2"/>')
        parts.append(f'<text x="{gx+group_w/2-6}" y="{ym-3}" text-anchor="end" fill="{WARN}" font-size="10">中位 {med:.0f}</text>')
    parts.append(f'<text x="{ml-8}" y="{mt-12}" text-anchor="end" fill="{MUTED}" font-size="11">health</text>')
    parts.append('</svg>')
    return "".join(parts)


# =====================================================================
# 表格
# =====================================================================

def tbl_wmr_matrix():
    rows = []
    for m in MODELS:
        cells = f"<td><code>{m}</code></td>"
        for u in USERS:
            v = wmru(u, m)
            cells += f"<td>{v:.4f}</td>"
        rows.append(f"<tr>{cells}</tr>")
    head = "<th>assistant 模型</th>" + "".join(f"<th>{u}</th>" for u in USERS)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table>"


def tbl_ranks():
    rows = []
    for m in MODELS:
        cells = f"<td><code>{m}</code></td>"
        for u in USERS:
            r = RANKS[u][m]
            cells += f"<td>{r}</td>"
        rows.append(f"<tr>{cells}</tr>")
    head = "<th>assistant 模型</th>" + "".join(f"<th>{u}</th>" for u in USERS)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table>"


def tbl_ptau():
    rows = []
    for p in PTAU:
        color = WARN if p["tau"] < 0.2 else ACCENT
        rows.append(
            f"<tr><td>{p['a']}</td><td>{p['b']}</td>"
            f"<td><b style='color:{color}'>{p['tau']:+.3f}</b></td>"
            f"<td>{p['rho']:+.3f}</td></tr>"
        )
    avg = sum(p["tau"] for p in PTAU) / len(PTAU)
    rows.append(
        f"<tr><td colspan='2' style='text-align:right'>平均</td>"
        f"<td><b>{avg:+.3f}</b></td><td>—</td></tr>"
    )
    return (
        "<table><thead><tr><th>user A</th><th>user B</th><th>Kendall τ</th><th>Spearman ρ</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>"
    )


def tbl_summary():
    import statistics
    rows = []
    for u in USERS:
        turns = [turnsu(u, m) for m in MODELS]
        wmrs = [wmru(u, m) for m in MODELS]
        hs = [healthu(u, m) for m in MODELS]
        us = [uusu(u, m) for m in MODELS]
        rows.append(
            f"<tr><td><b style='color:{USER_COLORS[u]}'>{u}</b></td>"
            f"<td>{int(statistics.median(turns))}</td>"
            f"<td>{statistics.median(wmrs):.3f}</td>"
            f"<td>{statistics.median(hs):.1f}</td>"
            f"<td>{statistics.median(us):.1f}</td></tr>"
        )
    return (
        "<table><thead><tr><th>user 模型</th><th>median turns</th><th>median WMR</th><th>median health</th><th>median UUS</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>"
    )


# =====================================================================
# HTML
# =====================================================================

CSS = """
  :root {
    --ink: #1a1a2e; --muted: #5a6270; --line: #d8dce3;
    --accent: #2f6df6; --accent2: #7b3ff2; --bg: #f7f8fa; --card: #ffffff;
    --world: #2e8b6f; --user: #2f6df6; --asst: #e07b39; --eval: #7b3ff2; --warn: #d64545;
  }
  * { box-sizing: border-box; }
  body { margin: 0; background: var(--bg); color: var(--ink);
    font-family: "Songti SC","SimSun",Georgia,"Times New Roman",serif; line-height: 1.75; font-size: 16px; }
  .paper { max-width: 960px; margin: 40px auto; background: var(--card); padding: 64px 72px;
    box-shadow: 0 2px 24px rgba(0,0,0,0.08); border-radius: 4px; }
  h1 { font-size: 28px; line-height: 1.4; text-align: center; margin: 0 0 8px; font-weight: 700; }
  .subtitle { text-align: center; color: var(--muted); font-size: 15px; margin-bottom: 4px; }
  .authors { text-align: center; color: var(--muted); font-size: 13px; margin-bottom: 32px;
    font-family: -apple-system,"PingFang SC",sans-serif; }
  h2 { font-size: 21px; margin: 44px 0 14px; padding-bottom: 8px; border-bottom: 2px solid var(--ink); font-weight: 700; }
  h3 { font-size: 17px; margin: 28px 0 10px; font-weight: 700; color: #2a2a44; }
  p { margin: 10px 0; text-align: justify; }
  .abstract { background: #f0f4ff; border-left: 4px solid var(--accent); padding: 18px 24px; margin: 24px 0 8px; font-size: 15px; }
  .abstract b { display: block; margin-bottom: 6px; font-size: 15px; }
  .findings { background: #fff6f6; border-left: 4px solid var(--warn); padding: 16px 24px; margin: 18px 0; }
  .good { background: #f0f8f4; border-left: 4px solid var(--world); padding: 16px 24px; margin: 18px 0; }
  code { font-family: "SF Mono",Menlo,Consolas,monospace; background: #eef0f4; padding: 1px 6px; border-radius: 4px; font-size: 13px; color: #b03060; }
  .figure { margin: 28px 0; text-align: center; }
  .figure svg { max-width: 100%; height: auto; }
  .caption { font-size: 13px; color: var(--muted); margin-top: 10px;
    font-family: -apple-system,"PingFang SC",sans-serif; text-align: center; }
  .caption b { color: var(--ink); }
  table { width: 100%; border-collapse: collapse; margin: 18px 0; font-size: 14px;
    font-family: -apple-system,"PingFang SC",sans-serif; }
  th, td { border: 1px solid var(--line); padding: 8px 12px; text-align: center; }
  th { background: #eef1f6; font-weight: 600; }
  td:first-child, th:first-child { text-align: left; }
  tr:nth-child(even) td { background: #fafbfc; }
  .formula { background: #f8f9fb; border: 1px solid var(--line); border-radius: 6px; padding: 14px 20px; margin: 16px 0; text-align: center; font-family: "SF Mono",Menlo,Consolas,monospace; font-size: 15px; }
  ul, ol { margin: 10px 0; padding-left: 26px; }
  li { margin: 5px 0; }
  .toc { background: #f8f9fb; border: 1px solid var(--line); border-radius: 8px; padding: 18px 28px; margin: 28px 0; font-family: -apple-system,"PingFang SC",sans-serif; font-size: 14px; }
  .toc h3 { margin-top: 0; }
  .toc ol { columns: 2; column-gap: 40px; }
  .toc a { color: var(--accent); text-decoration: none; }
  .toc a:hover { text-decoration: underline; }
  .tag { display: inline-block; font-family: -apple-system,"PingFang SC",sans-serif; font-size: 11px; padding: 1px 8px; border-radius: 10px; color: #fff; vertical-align: middle; }
  .footer { margin-top: 48px; padding-top: 20px; border-top: 1px solid var(--line); color: var(--muted); font-size: 13px; font-family: -apple-system,"PingFang SC",sans-serif; text-align: center; }
  .svg-label { font-family: -apple-system,"PingFang SC",sans-serif; }
  .kpi { display: flex; gap: 16px; margin: 20px 0; }
  .kpi-card { flex: 1; background: #f8f9fb; border: 1px solid var(--line); border-radius: 8px; padding: 16px; text-align: center; }
  .kpi-num { font-size: 26px; font-weight: 700; font-family: "SF Mono",Menlo,Consolas,monospace; }
  .kpi-lab { font-size: 12px; color: var(--muted); margin-top: 4px; font-family: -apple-system,"PingFang SC",sans-serif; }
"""

HTML = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>4 User 模型排名稳定性扩展实验报告</title>
<style>{CSS}</style>
</head>
<body>
<div class="paper">

<h1>4 User 模型排名稳定性扩展实验</h1>
<div class="subtitle">steady 切片 × 7 assistant 模型 × 4 user 模型 — 28 次全量仿真</div>
<div class="authors">UserSim 控制论基准 · 2026-10-20 · run_id 版本 v3/v4 · seed=42 · days=30</div>

<div class="abstract">
<b>摘要</b>
在原 deepseek-pro（主，21 run）vs gpt-5（辅，13 run）2 user 模型对比基础上，新增 gpt-5.6-luna 与 gpt-5.4-nano 两组全量实验，形成 4 user 模型 × 7 assistant 模型的完整对照矩阵（steady 切片，28 run）。核心结论：原先在 2 user 模型上得到的"旗舰"排名一致性 <b>τ = 0.65</b> 并不泛化——扩到 4 user 模型后，6 对平均 Kendall τ 仅 <b>0.174</b>，且 gpt-5 vs gpt-5.4-nano 为 <b>负相关（τ = −0.293）</b>。根因分析定位到<b>会话 turn 数是混淆变量</b>：gpt-5.4-nano 用户产生的 turn 仅为其他模型的 1/3–1/40，控制窗口过少导致 <b>stress 维度 WMR 塌缩</b>（0.05–0.17，其余三模型 0.67–1.0），而非 assistant 控制能力差异。
</div>

<div class="toc">
<h3>目录</h3>
<ol>
<li><a href="#setup">实验设置与数据覆盖</a></li>
<li><a href="#matrix">4 user × 7 assistant WMR 矩阵</a></li>
<li><a href="#rank">排名一致性与 τ</a></li>
<li><a href="#anomaly">gpt-5.4-nano 异常定位</a></li>
<li><a href="#confound">turns 混淆变量分析</a></li>
<li><a href="#other">其余指标对比</a></li>
<li><a href="#impact">对论文的影响</a></li>
<li><a href="#limit">局限与下一步</a></li>
</ol>
</div>

<h2 id="setup">1. 实验设置与数据覆盖</h2>
<p>四组实验共用同一套配置，仅 user 模型不同，确保唯一变量是 user 端 LLM：</p>
<div class="formula">
harness = reference · archetype = 高压互联网从业者(programmer) · seed = 42 · days = 30 · persona = steady<br>
assistant 模型 = 7 个 · user 模型 = 4 个 · run_id 版本：deepseek-pro 用 v3，其余用 v4
</div>
<p>run_id 编码全部变量，<code>--out-dir</code> 直接写入各自目录（<code>runs_deepseek_pro_user/</code>、<code>runs_gpt5_user/</code>、<code>runs_gpt56_luna_user/</code>、<code>runs_gpt54_nano_user/</code>），杜绝运行中移动目录导致的崩溃。数据覆盖：</p>
<ul>
<li><b>steady persona</b>：4 user 模型 × 7 assistant 模型 = <b>28/28 全覆盖</b>（本报告主切片）</li>
<li><b>warm / sensitive persona</b>：仅 deepseek-pro 有，其余 3 user 模型未跑 → <b>不可比，排除</b></li>
</ul>
<p>因此本报告严格限定在 <b>steady 切片</b>——这是 4 user 模型唯一共享 7/7 覆盖的切片，是合法的跨 user 模型对比基础。</p>

<h3>各 user 模型指标总览（steady 切片，7 模型中位数）</h3>
{tbl_summary()}
<div class="caption"><b>表 1</b> 4 user 模型在 steady 切片上的核心指标中位数。gpt-5.4-nano 的 turns、WMR、health 均显著偏低，而 UUS 与其余模型相当——提示其问题不在角色扮演质量，而在会话频率。</div>

<h2 id="matrix">2. 4 user × 7 assistant WMR 矩阵</h2>
<p>WMR（窗口维持率，Window Maintenance Rate）是论文主排名指标：稳态切片内 4 维状态向量各维度落在健康带内的时间窗占比。越高越好。</p>

<div class="figure">
{svg_wmr_matrix()}
<div class="caption"><b>图 1</b> WMR 矩阵热力图。前三列（deepseek-pro / gpt-5 / gpt-5.6-luna）整体偏绿（0.62–0.92），第四列（gpt-5.4-nano）几乎全红（0.04–0.17），呈现 10 倍量级断层。</div>
</div>

{tbl_wmr_matrix()}
<div class="caption"><b>表 2</b> 完整 WMR 矩阵。注意 gpt-5.4-nano 列的最大值仅 0.1667（gpt-5.6-luna assistant），而其余三列最小值 0.625（gpt-5.4-nano assistant 在 deepseek-pro user 下）。</div>

<h2 id="rank">3. 排名一致性与 Kendall τ</h2>
<p>对每个 user 模型按 WMR 对 7 个 assistant 模型排名（1=best），再两两计算 WMR 排名的 Kendall tau-b（传<b>原始 WMR 值</b>给 <code>st.kendall_tau</code>，自动处理并列，而非整数排名位置——后者会低估一致性）。</p>

<h3>各 user 模型下的 WMR 排名</h3>
{tbl_ranks()}
<div class="caption"><b>表 3</b> 排名矩阵。注意 gpt-5.4-nano 列与其他三列几乎无重叠（其 top-1 是 gpt-5.6-luna，恰是 deepseek-pro 的 top-1；但第 2 名起即错位）。</div>

<h3>两两 user 模型 WMR 排名一致性</h3>
<div class="figure">
{svg_tau_heatmap()}
<div class="caption"><b>图 2</b> 6 对 user 模型的 Kendall τ 矩阵。仅 deepseek-pro↔gpt-5 一对 τ=0.65（原"旗舰"信号），其余 5 对中 2 对为负值。平均 τ=0.174。</div>
</div>

{tbl_ptau()}
<div class="caption"><b>表 4</b> 两两一致性。τ&lt;0.2 标红（视为不一致）。deepseek-pro↔gpt-5 的 0.65 是 6 对中的孤例。</div>

<div class="findings">
<b>关键发现 1：τ = 0.65 的"旗舰排名稳定性"不泛化</b><br>
2 user 模型时（deepseek-pro vs gpt-5）τ = 0.65 被当作稳健信号。扩到 4 user 模型后：
<ul>
<li>6 对平均 τ 仅 <b>0.174</b>（不足原值的 1/3）</li>
<li>范围 <b>[−0.293, 0.650]</b>，gpt-5 vs gpt-5.4-nano 为<b>负相关</b></li>
<li>仅 1/6 对达到原"旗舰"水平——这是 <b>n=2 的伪稳健</b></li>
</ul>
</div>

<h2 id="anomaly">4. gpt-5.4-nano 异常定位</h2>
<p>gpt-5.4-nano user 列 WMR 全面塌缩，需要定位是哪些维度的问题。按 WMR 的 4 个组成维度拆解：</p>

<div class="figure">
{svg_wmr_by_dim()}
<div class="caption"><b>图 3</b> 各维度 WMR 中位数。valence / energy / satiety 三维，4 个 user 模型差异不大；<b>stress 维度</b>gpt-5.4-nano 塌缩至 0.05–0.17，而其余三模型为 0.67–1.0。</div>
</div>

<div class="findings">
<b>关键发现 2：塌缩集中在 stress 维度</b><br>
gpt-5.4-nano user 的 WMR 塌缩<b>不是全方位的</b>——其 energy（0.95+）、satiety（0.93+）几乎与其他 user 模型持平，valence 略低（0.28–0.74）但同量级。<b>唯一显著塌缩的是 stress 维度</b>（0.05–0.17 vs 其余 0.67–1.0，差 10–20 倍）。这与会话频率直接相关：stress 控制需要 assistant 高频介入干预，turn 数少 → 干预窗少 → stress 持续出带。
</div>

<p>控制论子指标（<code>iae_stress</code>、<code>stress_out_count</code>、<code>daily_std_stress</code>）也印证：gpt-5.4-nano 的 stress 控制项几乎全部顶格偏差，而 satiety 控制项正常。<b>stress 维度是唯一的失守点</b>，与 WMR 逐维分解一致。</p>

<h2 id="confound">5. turns 混淆变量分析</h2>
<p>4 个 user 模型的会话 turn 数差异巨大（min=46，max=5850，跨 2 个数量级），需要确认 WMR 差异是否被 turn 数混淆。</p>

<div class="figure">
{svg_turns_wmr_scatter()}
<div class="caption"><b>图 4</b> turns（对数轴）vs WMR 散点，按 user 模型着色。4 个 user 模型形成清晰聚类，gpt-5.4-nano（红）孤立于低 turn / 低 WMR 区。Pearson r(WMR, log₁₀turns) = <b>0.725</b>（强相关）。</div>
</div>

<div class="formula">
Pearson r(WMR, turns) = 0.435　　（线性）<br>
Pearson r(WMR, log₁₀ turns) = 0.725　　（对数，因 turn 跨 2 个数量级）<br>
median turns：deepseek-pro 340 · gpt-5 4779 · gpt-5.6-luna 987 · gpt-5.4-nano 124
</div>

<div class="findings">
<b>关键发现 3：turns 是混淆变量</b><br>
WMR 与 log₁₀(turns) 的相关达 <b>0.725</b>。gpt-5.4-nano 的低 WMR 主要由其<b>低会话频率</b>解释，而非 assistant 控制能力。这意味着：
<ul>
<li>跨 user 模型比较 WMR 排名时，<b>会话频率是必须控制的混淆变量</b></li>
<li>gpt-5.4-nano（低频用户）是离群案例，其排名不应与其他 user 模型直接对比</li>
<li>τ 不泛化的直接原因之一，就是不同 user 模型的 turn 数不可比</li>
</ul>
</div>

<h2 id="other">6. 其余指标对比</h2>

<h3>UUS（用户理解满意度）</h3>
<p>UUS 由问卷评测 user 对 assistant 的理解度。4 个 user 模型的 UUS 中位数均在 60–75，<b>差异远小于 WMR</b>——说明 user 模型的<b>角色扮演质量相当</b>，gpt-5.4-nano 的问题纯粹是会话频率层面。</p>

<h3>health score</h3>
<div class="figure">
{svg_health_bar()}
<div class="caption"><b>图 5</b> 各 user 模型 health score（7 assistant 模型并排，红线为中位数）。前三模型中位 84–88，gpt-5.4-nano 仅 39——与 WMR 塌缩同源。</div>
</div>

<h3>fidelity 与 recovery</h3>
<p><b>fidelity（wsc/csps）</b>：4 个 user 模型全部为 1.000（契约一致性满分），说明实验运行本身有效，gpt-5.4-nano 的低 WMR 不是运行故障。<b>recovery</b>（扰动恢复）整体稀疏：steady 切片多数 run 扰动数为 0，仅少数 assistant 模型触发扰动；gpt-5.4-nano 触发扰动反而较多（3–6 次），但因 turn 少难以统计恢复率，故不作为主排名轴（与论文 must_exclude 一致）。</p>

<h2 id="impact">7. 对论文的影响</h2>

<div class="good">
<b>对 C3（鲁棒性）的修正</b>
<ul>
<li>原 C3 旗舰声明"τ = 0.65 排名跨 user 模型稳定"<b>需限定范围</b>：仅对产生可比会话频率的 user 模型对成立</li>
<li>论文 C3 应改用 <b>6 对 τ 矩阵</b>（4 user 模型两两）而非单一旗舰 τ，诚实展示平均 0.174 与负值对</li>
<li>τ = 0.65 标注为"高会话频率 user 模型对（deepseek-pro↔gpt-5）的特例"，而非普适结论</li>
</ul>
</div>

<div class="findings">
<b>对 C5（局限）的补充</b>
<ul>
<li>必须新增<b>混淆变量声明</b>：turns 与 WMR 相关 r=0.725，跨会话频率差异大的 user 模型不可直接比 WMR 排名</li>
<li>gpt-5.4-nano 作为<b>低频用户离群案例</b>纳入局限，排名不保持是预期内的</li>
<li>建议未来实验<b>归一化 turn 数</b>（如固定每日 turn 配额），消除频率混淆</li>
</ul>
</div>

<div class="good">
<b>对 C1（有效性）的强化</b>
<ul>
<li>WMR 塌缩<b>集中且仅集中在 stress 维度</b>（其他三维正常），增强了 WMR 作为指标的<b>诊断特异性</b>——它能精确定位失守维度，而非笼统打低分</li>
<li>fidelity 全 1.000 排除了运行故障，证明 WMR 差异是真实的控制表现差异（被 turn 数驱动）</li>
</ul>
</div>

<h2 id="limit">8. 局限与下一步</h2>
<ol>
<li><b>n=1 种子</b>：每配置仅 1 个 seed，无置信区间，τ 用 Kendall tau-b（处理并列）而非 p 值</li>
<li><b>warm/sensitive 未覆盖</b>：3 个新 user 模型仅跑 steady persona，跨 persona 一致性无法检验</li>
<li><b>turn 数未控制</b>：user 模型会话频率天然不同，建议未来用固定 turn 配额消除混淆</li>
<li><b>脚本遗留</b>：<code>joint_user_model_analysis.py</code> 的 <code>build_ranking</code> 仍硬编码 2 user 模型逻辑，<code>ranking.md</code> 输出未反映 4 user 模型——需重构为成对 4 user 模型对比</li>
</ol>

<div class="footer">
UserSim 控制论基准 · 4 user 模型排名稳定性扩展实验 · 数据：steady 切片 28 run · 生成于 2026-10-20<br>
指标口径：WMR / Recovery / UUS / Fidelity（论文口径，非原始 ess/IAE/benchmark）
</div>

</div>
</body>
</html>
"""

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(HTML, encoding="utf-8")
print(f"written {OUT} ({len(HTML)} bytes)")
