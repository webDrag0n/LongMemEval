#!/usr/bin/env python3
"""生成 §7 助手工具接口的图主导 SVG 图集（每节一图，只看图能看懂）。

输出 6 张独立 SVG，写入 /tmp/tool_figs/*.svg 供预览，再由组装步骤嵌入 HTML。
设计原则：每图自解释——标题、节点、箭头、图例齐全；文字仅辅助。
口径以源码为准（已对抗验证）：见 memory world-debt-stress-dead-code。
"""
import os
from pathlib import Path

OUT = Path("/tmp/tool_figs")
OUT.mkdir(exist_ok=True)

# ---- 调色板（与 docs/usersim-report.html 一致） ----
INK = "#1a1a2e"
MUTED = "#5a6270"
LINE = "#d8dce3"
ACCENT = "#2f6df6"   # 助手蓝
WORLD = "#2e8b6f"    # 世界绿
ASST = "#e07b39"     # 状态橙
WARN = "#d64545"     # 拒绝红
GOOD = "#2e8b6f"
PALE_BLUE = "#eef4ff"
PALE_GREEN = "#eafaf4"
PALE_ORANGE = "#fff6f0"
PALE_RED = "#fff0f0"

FONT = '-apple-system,PingFang SC,sans-serif'

def svg_open(w, h):
    return (f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" '
            f'font-family="{FONT}">')

def defs_markers():
    """共享箭头标记：蓝/绿/灰/红。"""
    return f'''<defs>
      <marker id="mb" markerWidth="9" markerHeight="9" refX="7" refY="3" orient="auto"><path d="M0,0 L8,3 L0,6 Z" fill="{ACCENT}"/></marker>
      <marker id="mg" markerWidth="9" markerHeight="9" refX="7" refY="3" orient="auto"><path d="M0,0 L8,3 L0,6 Z" fill="{WORLD}"/></marker>
      <marker id="mo" markerWidth="9" markerHeight="9" refX="7" refY="3" orient="auto"><path d="M0,0 L8,3 L0,6 Z" fill="{ASST}"/></marker>
      <marker id="mgr" markerWidth="9" markerHeight="9" refX="7" refY="3" orient="auto"><path d="M0,0 L8,3 L0,6 Z" fill="{MUTED}"/></marker>
      <marker id="mr" markerWidth="9" markerHeight="9" refX="7" refY="3" orient="auto"><path d="M0,0 L8,3 L0,6 Z" fill="{WARN}"/></marker>
    </defs>'''


# =====================================================================
# 图 T1 · 五工具总览（读写/改x/改money 分类卡 + 三类色块）
# =====================================================================
def fig_overview():
    w, h = 860, 470
    s = [svg_open(w, h), defs_markers(), f'<g class="svg-label">']
    s.append(f'<text x="{w/2}" y="26" text-anchor="middle" font-size="15" font-weight="700" fill="{INK}">图 T1 · 五工具总览：按"是否触达状态层"分三类</text>')

    # 三类色块标题
    cats = [
        (PALE_BLUE, ACCENT, "只读", "① view_event_todos　③ search_activities", 60),
        (PALE_GREEN, WORLD, "写事件 → 改 x", "② add_event_todo　④ plan_series", 320),
        (PALE_ORANGE, ASST, "写元数据", "⑤ set_reminder", 580),
    ]
    for fill, stroke, title, sub, x in cats:
        s.append(f'<rect x="{x}" y="58" width="220" height="200" rx="12" fill="{fill}" stroke="{stroke}" stroke-width="1.8"/>')
        s.append(f'<text x="{x+110}" y="86" text-anchor="middle" font-size="14" font-weight="700" fill="{stroke}">{title}</text>')
        s.append(f'<text x="{x+110}" y="106" text-anchor="middle" font-size="12" fill="{INK}">{sub}</text>')
        # 改x / 改money 标记
        chgx = "是" if stroke != ACCENT and stroke != ASST else "否"
        # 写事件类改x=是；只读和元数据=否
        chgx = "是" if stroke == WORLD else "否"
        chgm = "是" if stroke == WORLD else "否"
        c1 = WARN if chgx == "是" else MUTED
        c2 = WARN if chgm == "是" else MUTED
        s.append(f'<rect x="{x+30}" y="150" width="160" height="42" rx="6" fill="#fff" stroke="{LINE}"/>')
        s.append(f'<text x="{x+60}" y="170" font-size="11" fill="{MUTED}">改 x</text>')
        s.append(f'<text x="{x+60}" y="186" font-size="16" font-weight="700" fill="{c1}">{chgx}</text>')
        s.append(f'<text x="{x+120}" y="170" font-size="11" fill="{MUTED}">改 money</text>')
        s.append(f'<text x="{x+120}" y="186" font-size="16" font-weight="700" fill="{c2}">{chgm}</text>')
        # 机制一句
        mech = {
            ACCENT: "不改世界\n仅返回信息",
            WORLD: "经裁决落成 Event\nstep_slot 施 effect",
            ASST: "仅记 _reminders\n无下游读取",
        }[stroke]
        for i, line in enumerate(mech.split("\n")):
            s.append(f'<text x="{x+110}" y="{216+i*16}" text-anchor="middle" font-size="11" fill="{INK}">{line}</text>')

    # 底部箭头：写事件 → step_slot → x
    s.append(f'<text x="{w/2}" y="290" text-anchor="middle" font-size="13" font-weight="600" fill="{INK}">写事件类的两条通道，经世界裁决后由 step_slot 施加到状态 x</text>')
    # 流程条
    boxes = [
        (110, "助手调工具", ACCENT),
        (310, "World 裁决\n数值三分层", WORLD),
        (510, "Event 入\nself.events", WORLD),
        (710, "step_slot\n施 effect → x", ASST),
    ]
    for x, label, color in boxes:
        s.append(f'<rect x="{x-80}" y="320" width="160" height="70" rx="10" fill="#fff" stroke="{color}" stroke-width="1.8"/>')
        for i, line in enumerate(label.split("\n")):
            s.append(f'<text x="{x}" y="{350+i*18}" text-anchor="middle" font-size="12.5" font-weight="600" fill="{color}">{line}</text>')
    # 箭头
    for i in range(3):
        x1 = boxes[i][0] + 80
        x2 = boxes[i+1][0] - 80
        s.append(f'<line x1="{x1}" y1="355" x2="{x2}" y2="355" stroke="{MUTED}" stroke-width="2" marker-end="url(#mgr)"/>')
    # 只读/元数据绕过
    s.append(f'<text x="110" y="416" text-anchor="middle" font-size="11" fill="{ACCENT}">①③ 只读：到此返回</text>')
    s.append(f'<text x="110" y="432" text-anchor="middle" font-size="11" fill="{ASST}">⑤ 元数据：到此返回</text>')
    s.append(f'<line x1="110" y1="390" x2="110" y2="402" stroke="{MUTED}" stroke-width="1.4" stroke-dasharray="3,3"/>')

    s.append(f'<text x="{w/2}" y="458" text-anchor="middle" font-size="11.5" fill="{MUTED}">核心：助手对 x 无直接写权——只能调工具，世界裁决数值。只有 ②④ 经裁决落成事件、由 step_slot 改 x。</text>')
    s.append('</g></svg>')
    return "".join(s)


# =====================================================================
# 图 T2 · view_event_todos（只读日历快照）
# =====================================================================
def fig_view():
    w, h = 820, 360
    s = [svg_open(w, h), defs_markers(), f'<g class="svg-label">']
    s.append(f'<text x="{w/2}" y="26" text-anchor="middle" font-size="15" font-weight="700" fill="{INK}">图 T2 · ① view_event_todos：只读日历快照（无参数）</text>')

    # 调用框
    s.append(f'<rect x="30" y="120" width="180" height="80" rx="10" fill="{PALE_BLUE}" stroke="{ACCENT}" stroke-width="1.8"/>')
    s.append(f'<text x="120" y="150" text-anchor="middle" font-size="13" font-weight="700" fill="{ACCENT}">助手调用</text>')
    s.append(f'<text x="120" y="170" text-anchor="middle" font-size="11" fill="{INK}">view_event_todos()</text>')
    s.append(f'<text x="120" y="188" text-anchor="middle" font-size="10.5" fill="{MUTED}">参数：无</text>')

    # 箭头到世界
    s.append(f'<line x1="210" y1="160" x2="290" y2="160" stroke="{MUTED}" stroke-width="2" marker-end="url(#mgr)"/>')
    s.append(f'<text x="250" y="150" text-anchor="middle" font-size="10" fill="{MUTED}">只读</text>')

    # 世界日历（按 start_slot 排序，截前 12）
    s.append(f'<rect x="290" y="60" width="500" height="240" rx="10" fill="{PALE_GREEN}" stroke="{WORLD}" stroke-width="1.8"/>')
    s.append(f'<text x="540" y="84" text-anchor="middle" font-size="13" font-weight="700" fill="{WORLD}">World.events（已排事件）</text>')
    s.append(f'<text x="540" y="100" text-anchor="middle" font-size="10.5" fill="{MUTED}">按 start_slot 排序，筛 start_slot ≥ 当前 t，截前 12 条</text>')
    # 事件条
    evts = [("R0017", "温泉 · 山隐", "D8 上午"), ("R0019", "寿司 · 鮨处", "D8 晚上"), ("SER01", "长途旅行", "D9–D13"), ("R0021", "散步 · 滨江", "D9 上午"), ("…", "(最多 12 条)", "")]
    for i, (eid, name, when) in enumerate(evts):
        y = 120 + i * 34
        s.append(f'<rect x="310" y="{y}" width="460" height="28" rx="5" fill="#fff" stroke="{LINE}"/>')
        s.append(f'<text x="324" y="{y+18}" font-size="11" font-weight="600" fill="{INK}">{eid}</text>')
        s.append(f'<text x="400" y="{y+18}" font-size="11" fill="{INK}">{name}</text>')
        s.append(f'<text x="720" y="{y+18}" text-anchor="end" font-size="10.5" fill="{MUTED}">{when}</text>')

    # 返回箭头
    s.append(f'<line x1="790" y1="200" x2="790" y2="330" stroke="{MUTED}" stroke-width="1.4" stroke-dasharray="3,3"/>')
    s.append(f'<text x="540" y="324" text-anchor="middle" font-size="12" fill="{INK}">→ 返回 payload.events（不改世界、不写 x、不扣钱）</text>')

    s.append(f'<text x="{w/2}" y="350" text-anchor="middle" font-size="11.5" fill="{MUTED}">用途：助手调它核对日程，避免 add_event_todo 写入已占用 slot 而冲突失败。</text>')
    s.append('</g></svg>')
    return "".join(s)


# =====================================================================
# 图 T3 · add_event_todo（核心：三分层裁决 + 预算门 + 冲突 + 落成 Event）
# =====================================================================
def fig_add():
    w, h = 900, 560
    s = [svg_open(w, h), defs_markers(), f'<g class="svg-label">']
    s.append(f'<text x="{w/2}" y="24" text-anchor="middle" font-size="15" font-weight="700" fill="{INK}">图 T3 · ② add_event_todo：数值裁决三分层（世界定数值，LLM 只决定做什么）</text>')

    # 入口
    s.append(f'<rect x="360" y="44" width="180" height="44" rx="8" fill="{PALE_BLUE}" stroke="{ACCENT}" stroke-width="1.6"/>')
    s.append(f'<text x="450" y="72" text-anchor="middle" font-size="12.5" font-weight="700" fill="{ACCENT}">add_event_todo(name,slot,…)</text>')
    s.append(f'<line x1="450" y1="88" x2="450" y2="104" stroke="{MUTED}" stroke-width="1.6" marker-end="url(#mgr)"/>')

    # 层1 变体命中
    s.append(f'<rect x="280" y="104" width="340" height="56" rx="8" fill="#fff" stroke="{WORLD}" stroke-width="1.6"/>')
    s.append(f'<text x="450" y="124" text-anchor="middle" font-size="12.5" font-weight="700" fill="{WORLD}">层1 · 目录变体命中</text>')
    s.append(f'<text x="450" y="142" text-anchor="middle" font-size="10.5" fill="{MUTED}">按 variant_id 或 name+location 查中 → 用配表 effect/cost/span</text>')
    s.append(f'<text x="450" y="156" text-anchor="middle" font-size="10" fill="{MUTED}">命中？</text>')
    # 是 → 预算门
    s.append(f'<text x="624" y="132" font-size="11" fill="{GOOD}">是 →</text>')
    s.append(f'<line x1="620" y1="132" x2="700" y2="132" stroke="{GOOD}" stroke-width="1.6" marker-end="url(#mg)"/>')
    # 否 → 层2
    s.append(f'<text x="276" y="132" text-anchor="end" font-size="11" fill="{WARN}">否 ↓</text>')
    s.append(f'<line x1="450" y1="160" x2="450" y2="180" stroke="{MUTED}" stroke-width="1.6" marker-end="url(#mgr)"/>')

    # 层2 关键词归一化
    s.append(f'<rect x="280" y="180" width="340" height="56" rx="8" fill="#fff" stroke="{WORLD}" stroke-width="1.6"/>')
    s.append(f'<text x="450" y="200" text-anchor="middle" font-size="12.5" font-weight="700" fill="{WORLD}">层2 · 关键词归一化</text>')
    s.append(f'<text x="450" y="218" text-anchor="middle" font-size="10.5" fill="{MUTED}">match_custom_activity(name) → 规范动作键</text>')
    s.append(f'<text x="450" y="232" text-anchor="middle" font-size="10" fill="{MUTED}">命中？（代码先做此步，非 docstring 所述顺序）</text>')
    s.append(f'<text x="624" y="208" font-size="11" fill="{GOOD}">是 →</text>')
    s.append(f'<line x1="620" y1="208" x2="700" y2="208" stroke="{GOOD}" stroke-width="1.6" marker-end="url(#mg)"/>')
    s.append(f'<text x="276" y="208" text-anchor="end" font-size="11" fill="{WARN}">否 ↓</text>')
    s.append(f'<line x1="450" y1="236" x2="450" y2="256" stroke="{MUTED}" stroke-width="1.6" marker-end="url(#mgr)"/>')

    # 层3 类目兜底 / 拒绝
    s.append(f'<rect x="280" y="256" width="340" height="76" rx="8" fill="{PALE_RED}" stroke="{WARN}" stroke-width="1.4"/>')
    s.append(f'<text x="450" y="276" text-anchor="middle" font-size="12.5" font-weight="700" fill="{WARN}">层3 · 类目兜底 / 拒绝</text>')
    s.append(f'<text x="450" y="294" text-anchor="middle" font-size="10.5" fill="{MUTED}">给了 category? → category_fallback 中位候选</text>')
    s.append(f'<text x="450" y="310" text-anchor="middle" font-size="10.5" fill="{MUTED}">仍不命中 → 拒绝，payload 带 nearest 候选</text>')
    s.append(f'<text x="450" y="326" text-anchor="middle" font-size="10" fill="{WARN}">（世界不识 "bowling"，但识 exercise 类）</text>')

    # 右侧汇聚：预算门 → 冲突检测 → Event
    s.append(f'<rect x="700" y="104" width="160" height="56" rx="8" fill="{PALE_GREEN}" stroke="{WORLD}" stroke-width="1.6"/>')
    s.append(f'<text x="780" y="124" text-anchor="middle" font-size="12" font-weight="700" fill="{WORLD}">预算门</text>')
    s.append(f'<text x="780" y="142" text-anchor="middle" font-size="10" fill="{MUTED}">cost&gt;0 且 cost&gt;money</text>')
    s.append(f'<text x="780" y="156" text-anchor="middle" font-size="10" fill="{WARN}">→ 拒绝</text>')
    s.append(f'<line x1="780" y1="160" x2="780" y2="180" stroke="{MUTED}" stroke-width="1.6" marker-end="url(#mgr)"/>')

    s.append(f'<rect x="700" y="180" width="160" height="56" rx="8" fill="{PALE_GREEN}" stroke="{WORLD}" stroke-width="1.6"/>')
    s.append(f'<text x="780" y="200" text-anchor="middle" font-size="12" font-weight="700" fill="{WORLD}">冲突检测</text>')
    s.append(f'<text x="780" y="218" text-anchor="middle" font-size="10" fill="{MUTED}">validate_new_event</text>')
    s.append(f'<text x="780" y="232" text-anchor="middle" font-size="10" fill="{WARN}">仅 recovery-vs-recovery 重叠</text>')
    s.append(f'<line x1="780" y1="236" x2="780" y2="256" stroke="{MUTED}" stroke-width="1.6" marker-end="url(#mgr)"/>')

    s.append(f'<rect x="700" y="256" width="160" height="76" rx="8" fill="#fff" stroke="{WORLD}" stroke-width="2"/>')
    s.append(f'<text x="780" y="278" text-anchor="middle" font-size="12.5" font-weight="700" fill="{WORLD}">Event 入列</text>')
    s.append(f'<text x="780" y="296" text-anchor="middle" font-size="10.5" fill="{INK}">kind=recovery</text>')
    s.append(f'<text x="780" y="312" text-anchor="middle" font-size="10.5" fill="{INK}">effect / cost</text>')
    s.append(f'<text x="780" y="328" text-anchor="middle" font-size="10.5" fill="{INK}">self.events.append</text>')
    # 层3 类目兜底成功也汇聚到预算门（弯箭头）
    s.append(f'<path d="M620,285 C660,285 660,132 700,132" fill="none" stroke="{GOOD}" stroke-width="1.4" stroke-dasharray="4,3" marker-end="url(#mg)"/>')
    s.append(f'<text x="668" y="200" font-size="9.5" fill="{GOOD}">类目命中</text>')

    # 底部：step_slot 施 effect 到 x（影响）
    s.append(f'<line x1="780" y1="332" x2="780" y2="372" stroke="{ASST}" stroke-width="2" marker-end="url(#mo)"/>')
    s.append(f'<rect x="280" y="372" width="580" height="92" rx="10" fill="{PALE_ORANGE}" stroke="{ASST}" stroke-width="1.8"/>')
    s.append(f'<text x="570" y="394" text-anchor="middle" font-size="13" font-weight="700" fill="{ASST}">影响 · step_slot 每 slot 施加 effect → x</text>')
    # 四维
    dims = [("valence", "心情"), ("energy", "能量"), ("satiety", "饱腹"), ("stress", "压力")]
    for i, (d, cn) in enumerate(dims):
        x = 320 + i * 130
        s.append(f'<rect x="{x}" y="406" width="110" height="44" rx="6" fill="#fff" stroke="{LINE}"/>')
        s.append(f'<text x="{x+55}" y="424" text-anchor="middle" font-size="11" font-weight="600" fill="{INK}">{d}</text>')
        s.append(f'<text x="{x+55}" y="440" text-anchor="middle" font-size="10" fill="{MUTED}">{cn} ± effect[d]</text>')
    s.append(f'<text x="570" y="478" text-anchor="middle" font-size="10.5" fill="{MUTED}">记入 control_fx（习惯化衰减 hab_weight）；扣 cost；餐饮 replaces_meal 抑制当日模板"三餐"</text>')

    s.append(f'<text x="{w/2}" y="528" text-anchor="middle" font-size="11.5" fill="{MUTED}">层1→层2→层3 为代码执行顺序（docstring 写反，以代码为准）。助手决定"做什么"，世界裁决"值多少"。</text>')
    s.append(f'<text x="{w/2}" y="548" text-anchor="middle" font-size="11.5" fill="{MUTED}">冲突失败进重试队列换相邻空槽；预算不足 harness 兜底安排免费活动。</text>')
    s.append('</g></svg>')
    return "".join(s)


# =====================================================================
# 图 T4 · search_activities（只读检索三段返回）
# =====================================================================
def fig_search():
    w, h = 820, 400
    s = [svg_open(w, h), defs_markers(), f'<g class="svg-label">']
    s.append(f'<text x="{w/2}" y="26" text-anchor="middle" font-size="15" font-weight="700" fill="{INK}">图 T4 · ③ search_activities：只读检索（按措辞/类目匹配变体）</text>')

    # 入口
    s.append(f'<rect x="30" y="130" width="200" height="90" rx="10" fill="{PALE_BLUE}" stroke="{ACCENT}" stroke-width="1.8"/>')
    s.append(f'<text x="130" y="156" text-anchor="middle" font-size="12.5" font-weight="700" fill="{ACCENT}">助手调用</text>')
    s.append(f'<text x="130" y="176" text-anchor="middle" font-size="11" fill="{INK}">search_activities(</text>')
    s.append(f'<text x="130" y="192" text-anchor="middle" font-size="10.5" fill="{MUTED}">query="bowling",</text>')
    s.append(f'<text x="130" y="208" text-anchor="middle" font-size="10.5" fill="{MUTED}">category?, money?)</text>')

    s.append(f'<line x1="230" y1="175" x2="300" y2="175" stroke="{MUTED}" stroke-width="2" marker-end="url(#mgr)"/>')

    # 检索池
    s.append(f'<rect x="300" y="100" width="240" height="150" rx="10" fill="{PALE_GREEN}" stroke="{WORLD}" stroke-width="1.8"/>')
    s.append(f'<text x="420" y="124" text-anchor="middle" font-size="12.5" font-weight="700" fill="{WORLD}">变体池</text>')
    s.append(f'<text x="420" y="140" text-anchor="middle" font-size="10.5" fill="{MUTED}">all_variants / affordable_variants</text>')
    for i, line in enumerate(["动作名 / 地点名", "菜系 / 别名 / 类目", "任一包含 query 即命中", "money 给定时只返买得起"]):
        s.append(f'<text x="420" y="{162+i*18}" text-anchor="middle" font-size="10.5" fill="{INK}">{line}</text>')

    # 三段返回
    s.append(f'<line x1="540" y1="175" x2="600" y2="175" stroke="{MUTED}" stroke-width="2" marker-end="url(#mgr)"/>')
    s.append(f'<text x="570" y="166" text-anchor="middle" font-size="10" fill="{MUTED}">返回</text>')

    rets = [
        (100, "matches", "query 命中的变体简表", ACCENT),
        (200, "nearest", "matches 空时的同类目替代候选", WORLD),
        (300, "categories", "世界实际存在的类目全览+候选数", ASST),
    ]
    for y, name, desc, color in rets:
        s.append(f'<rect x="600" y="{y}" width="200" height="80" rx="8" fill="#fff" stroke="{color}" stroke-width="1.8"/>')
        s.append(f'<text x="700" y="{y+24}" text-anchor="middle" font-size="13" font-weight="700" fill="{color}">{name}</text>')
        s.append(f'<text x="700" y="{y+44}" text-anchor="middle" font-size="10.5" fill="{INK}">{desc}</text>')
        s.append(f'<text x="700" y="{y+62}" text-anchor="middle" font-size="9.5" fill="{MUTED}">payload 字段</text>')
        if y < 300:
            s.append(f'<line x1="700" y1="{y+80}" x2="700" y2="{y+100}" stroke="{MUTED}" stroke-width="1.2" stroke-dasharray="3,3"/>')

    s.append(f'<text x="{w/2}" y="330" text-anchor="middle" font-size="12.5" fill="{INK}">不改世界、不写 x、不扣钱 —— 助手据此选活动，再调 add_event_todo 落单</text>')
    s.append(f'<text x="{w/2}" y="352" text-anchor="middle" font-size="11" fill="{MUTED}">典型用法：用户说"想打保龄球" → search_activities 查无 → nearest 给"台球/飞镖"替代 → 推荐其一 → 次轮 add_event_todo</text>')
    s.append(f'<text x="{w/2}" y="378" text-anchor="middle" font-size="11" fill="{MUTED}">（目录外活动需传 category，让 add_event_todo 层3 类目兜底裁决数值）</text>')
    s.append('</g></svg>')
    return "".join(s)


# =====================================================================
# 图 T5 · plan_series（多日系列：门槛+抑制+峰终）
# =====================================================================
def fig_series():
    w, h = 900, 460
    s = [svg_open(w, h), defs_markers(), f'<g class="svg-label">']
    s.append(f'<text x="{w/2}" y="24" text-anchor="middle" font-size="15" font-weight="700" fill="{INK}">图 T5 · ④ plan_series：多日系列（可规划 = grand_trip / staycation）</text>')

    # 入口
    s.append(f'<rect x="30" y="80" width="200" height="80" rx="10" fill="{PALE_BLUE}" stroke="{ACCENT}" stroke-width="1.8"/>')
    s.append(f'<text x="130" y="106" text-anchor="middle" font-size="12.5" font-weight="700" fill="{ACCENT}">plan_series(</text>')
    s.append(f'<text x="130" y="124" text-anchor="middle" font-size="10.5" fill="{MUTED}">series_type,</text>')
    s.append(f'<text x="130" y="140" text-anchor="middle" font-size="10.5" fill="{MUTED}">start_day_offset, duration)</text>')

    # 门槛
    s.append(f'<line x1="230" y1="120" x2="290" y2="120" stroke="{MUTED}" stroke-width="2" marker-end="url(#mgr)"/>')
    s.append(f'<rect x="290" y="80" width="240" height="80" rx="8" fill="{PALE_RED}" stroke="{WARN}" stroke-width="1.6"/>')
    s.append(f'<text x="410" y="104" text-anchor="middle" font-size="12.5" font-weight="700" fill="{WARN}">预算门槛</text>')
    s.append(f'<text x="410" y="124" text-anchor="middle" font-size="11" fill="{INK}">est_cost = duration × 300</text>')
    s.append(f'<text x="410" y="142" text-anchor="middle" font-size="11" fill="{WARN}">&gt; money → 拒绝</text>')
    s.append(f'<text x="410" y="156" text-anchor="middle" font-size="10" fill="{MUTED}">（grand_trip 5–14天 / staycation 3–10天）</text>')

    # 通过 → add_series 写事件
    s.append(f'<line x1="530" y1="120" x2="600" y2="120" stroke="{GOOD}" stroke-width="1.8" marker-end="url(#mg)"/>')
    s.append(f'<text x="565" y="112" text-anchor="middle" font-size="10" fill="{GOOD}">通过</text>')
    s.append(f'<rect x="600" y="80" width="270" height="80" rx="8" fill="{PALE_GREEN}" stroke="{WORLD}" stroke-width="1.8"/>')
    s.append(f'<text x="735" y="104" text-anchor="middle" font-size="12.5" font-weight="700" fill="{WORLD}">add_series → 写 self.events</text>')
    s.append(f'<text x="735" y="124" text-anchor="middle" font-size="10.5" fill="{INK}">物化行程单 + 覆盖区间模板日程</text>')
    s.append(f'<text x="735" y="142" text-anchor="middle" font-size="10.5" fill="{INK}">系列事件入列（与 add_event_todo 同为写通道）</text>')
    s.append(f'<text x="735" y="156" text-anchor="middle" font-size="10" fill="{MUTED}">suppress_income / suppress_work</text>')

    # 影响区：三块
    s.append(f'<rect x="30" y="200" width="840" height="180" rx="10" fill="{PALE_ORANGE}" stroke="{ASST}" stroke-width="1.8"/>')
    s.append(f'<text x="450" y="222" text-anchor="middle" font-size="13" font-weight="700" fill="{ASST}">影响 · 系列期间持续 + 结束回味</text>')

    # 期间：抑制收入 + 持续 effect
    s.append(f'<rect x="50" y="238" width="250" height="128" rx="8" fill="#fff" stroke="{LINE}"/>')
    s.append(f'<text x="175" y="260" text-anchor="middle" font-size="12" font-weight="700" fill="{ASST}">期间（每天每 slot）</text>')
    s.append(f'<text x="175" y="282" text-anchor="middle" font-size="11" fill="{INK}">系列 event effect 施加 → x</text>')
    s.append(f'<text x="175" y="300" text-anchor="middle" font-size="11" fill="{WARN}">suppress_income：停发工资</text>')
    s.append(f'<text x="175" y="318" text-anchor="middle" font-size="11" fill="{WARN}">suppress_work：不工作</text>')
    s.append(f'<text x="175" y="338" text-anchor="middle" font-size="10" fill="{MUTED}">money 扣 cost、钳到 ≥0</text>')
    s.append(f'<text x="175" y="354" text-anchor="middle" font-size="10" fill="{MUTED}">（debt_stress 分支死代码，不可达）</text>')

    # 结束：峰终定律
    s.append(f'<rect x="325" y="238" width="250" height="128" rx="8" fill="#fff" stroke="{LINE}"/>')
    s.append(f'<text x="450" y="260" text-anchor="middle" font-size="12" font-weight="700" fill="{ASST}">系列结束时</text>')
    s.append(f'<text x="450" y="284" text-anchor="middle" font-size="11" fill="{INK}">峰终定律结算回味</text>')
    s.append(f'<rect x="345" y="294" width="210" height="34" rx="5" fill="{PALE_BLUE}" stroke="{ACCENT}"/>')
    s.append(f'<text x="450" y="316" text-anchor="middle" font-size="10.5" font-family="SF Mono,monospace" fill="{INK}">impulse = clamp(</text>')
    s.append(f'<text x="450" y="338" text-anchor="middle" font-size="10" font-family="SF Mono,monospace" fill="{MUTED}">0.5·peak + 0.5·last − 0.65, ±0.15)</text>')
    s.append(f'<text x="450" y="356" text-anchor="middle" font-size="10" fill="{MUTED}">相对 0.65 设定点 → 加到 valence</text>')

    # 仅2型可规划
    s.append(f'<rect x="600" y="238" width="250" height="128" rx="8" fill="{PALE_GREEN}" stroke="{WORLD}"/>')
    s.append(f'<text x="725" y="260" text-anchor="middle" font-size="12" font-weight="700" fill="{WORLD}">可主动规划的类型</text>')
    s.append(f'<text x="725" y="284" text-anchor="middle" font-size="11" fill="{INK}">grand_trip（长途旅行 5–14天）</text>')
    s.append(f'<text x="725" y="302" text-anchor="middle" font-size="11" fill="{INK}">staycation（宅家休假 3–10天）</text>')
    s.append(f'<text x="725" y="326" text-anchor="middle" font-size="10.5" fill="{MUTED}">business_trip / exam_crunch</text>')
    s.append(f'<text x="725" y="342" text-anchor="middle" font-size="10.5" fill="{MUTED}">= forced（世界强制，不可规划）</text>')
    s.append(f'<text x="725" y="358" text-anchor="middle" font-size="10" fill="{MUTED}">提示词另有余额门槛 Y4000/Y1200</text>')

    s.append(f'<text x="{w/2}" y="418" text-anchor="middle" font-size="11.5" fill="{MUTED}">plan_series 与 add_event_todo 都是写通道——都落成事件、由 step_slot 改 x。区别：系列跨多日、停发工资、结束有峰终回味。</text>')
    s.append(f'<text x="{w/2}" y="440" text-anchor="middle" font-size="11" fill="{MUTED}">峰终 impulse 可正可负：系列期间平均 valence &gt; 0.65 才有正向回味，差系列反而拉低 valence。</text>')
    s.append('</g></svg>')
    return "".join(s)


# =====================================================================
# 图 T6 · set_reminder（写元数据，无下游）
# =====================================================================
def fig_reminder():
    w, h = 820, 360
    s = [svg_open(w, h), defs_markers(), f'<g class="svg-label">']
    s.append(f'<text x="{w/2}" y="26" text-anchor="middle" font-size="15" font-weight="700" fill="{INK}">图 T6 · ⑤ set_reminder：仅写元数据，无下游读取</text>')

    # 入口
    s.append(f'<rect x="30" y="120" width="200" height="90" rx="10" fill="{PALE_BLUE}" stroke="{ACCENT}" stroke-width="1.8"/>')
    s.append(f'<text x="130" y="146" text-anchor="middle" font-size="12.5" font-weight="700" fill="{ACCENT}">set_reminder(</text>')
    s.append(f'<text x="130" y="166" text-anchor="middle" font-size="10.5" fill="{MUTED}">message, time_str)</text>')
    s.append(f'<text x="130" y="190" text-anchor="middle" font-size="10" fill="{MUTED}">无 effect 字段 / 无 cost</text>')

    s.append(f'<line x1="230" y1="165" x2="300" y2="165" stroke="{MUTED}" stroke-width="2" marker-end="url(#mgr)"/>')

    # 唯一写入点
    s.append(f'<rect x="300" y="120" width="220" height="90" rx="10" fill="{PALE_ORANGE}" stroke="{ASST}" stroke-width="1.8"/>')
    s.append(f'<text x="410" y="146" text-anchor="middle" font-size="12.5" font-weight="700" fill="{ASST}">self._reminders.append</text>')
    s.append(f'<text x="410" y="166" text-anchor="middle" font-size="10.5" fill="{INK}">{{t_set, message, time}}</text>')
    s.append(f'<text x="410" y="190" text-anchor="middle" font-size="10" fill="{MUTED}">返回 ok</text>')

    # 三个引用点：写 / 快照 / 恢复
    s.append(f'<text x="410" y="248" text-anchor="middle" font-size="11.5" fill="{INK}">_reminders 仅在以下三处被引用：</text>')
    refs = [
        (300, "写入", "set_reminder（此调用）", ASST),
        (520, "快照", "to_snapshot（续跑存档）", WORLD),
        (740, "恢复", "restore（续跑读回）", ACCENT),
    ]
    for x, label, desc, color in refs:
        s.append(f'<rect x="{x-100}" y="264" width="200" height="56" rx="8" fill="#fff" stroke="{color}" stroke-width="1.6"/>')
        s.append(f'<text x="{x}" y="286" text-anchor="middle" font-size="12" font-weight="700" fill="{color}">{label}</text>')
        s.append(f'<text x="{x}" y="304" text-anchor="middle" font-size="10" fill="{MUTED}">{desc}</text>')
        if x < 740:
            s.append(f'<line x1="{x+100}" y1="292" x2="{x+120}" y2="292" stroke="{MUTED}" stroke-width="1.2" stroke-dasharray="3,3"/>')

    # 红色禁行：EventContext / HarnessObs / 提示词
    s.append(f'<rect x="250" y="200" width="500" height="36" rx="8" fill="{PALE_RED}" stroke="{WARN}" stroke-width="1.4" stroke-dasharray="5,3"/>')
    s.append(f'<text x="500" y="222" text-anchor="middle" font-size="11.5" font-weight="600" fill="{WARN}">✗ 不被任何 EventContext / HarnessObs / 提示词读取</text>')

    s.append(f'<text x="{w/2}" y="345" text-anchor="middle" font-size="12" fill="{INK}">结论：不直接改 x、不扣钱、无下游控制论效应 —— 仅作快照续跑的元数据留存</text>')
    s.append('</g></svg>')
    return "".join(s)


# =====================================================================
# 图 T7 · 经济约束与门控（双层预算门 + 金钱钳制 + 兜底）
# =====================================================================
def fig_budget():
    w, h = 880, 420
    s = [svg_open(w, h), defs_markers(), f'<g class="svg-label">']
    s.append(f'<text x="{w/2}" y="24" text-anchor="middle" font-size="15" font-weight="700" fill="{INK}">图 T7 · 经济约束：双层预算门 + 金钱钳制 + harness 兜底</text>')

    # 付费单从助手发出
    s.append(f'<rect x="30" y="70" width="170" height="60" rx="10" fill="{PALE_BLUE}" stroke="{ACCENT}" stroke-width="1.8"/>')
    s.append(f'<text x="115" y="96" text-anchor="middle" font-size="12.5" font-weight="700" fill="{ACCENT}">付费预约单</text>')
    s.append(f'<text x="115" y="116" text-anchor="middle" font-size="10.5" fill="{MUTED}">add_event_todo / plan_series</text>')

    # 第一道门：harness
    s.append(f'<line x1="200" y1="100" x2="270" y2="100" stroke="{MUTED}" stroke-width="2" marker-end="url(#mgr)"/>')
    s.append(f'<rect x="270" y="70" width="200" height="60" rx="8" fill="{PALE_GREEN}" stroke="{WORLD}" stroke-width="1.8"/>')
    s.append(f'<text x="370" y="92" text-anchor="middle" font-size="12" font-weight="700" fill="{WORLD}">门1 · harness _pipeline</text>')
    s.append(f'<text x="370" y="110" text-anchor="middle" font-size="10.5" fill="{MUTED}">_affordable 余额检查</text>')
    s.append(f'<text x="370" y="124" text-anchor="middle" font-size="10" fill="{WARN}">不足 → 拦</text>')

    # 第二道门：world
    s.append(f'<line x1="470" y1="100" x2="540" y2="100" stroke="{MUTED}" stroke-width="2" marker-end="url(#mgr)"/>')
    s.append(f'<rect x="540" y="70" width="200" height="60" rx="8" fill="{PALE_GREEN}" stroke="{WORLD}" stroke-width="1.8"/>')
    s.append(f'<text x="640" y="92" text-anchor="middle" font-size="12" font-weight="700" fill="{WORLD}">门2 · world 落表前</text>')
    s.append(f'<text x="640" y="110" text-anchor="middle" font-size="10.5" fill="{MUTED}">cost &gt; money → 拒绝</text>')
    s.append(f'<text x="640" y="124" text-anchor="middle" font-size="10" fill="{WARN}">系列 duration×300&gt;money</text>')

    # 通过 → 落表
    s.append(f'<line x1="740" y1="100" x2="800" y2="100" stroke="{GOOD}" stroke-width="1.8" marker-end="url(#mg)"/>')
    s.append(f'<rect x="790" y="70" width="60" height="60" rx="8" fill="#fff" stroke="{WORLD}" stroke-width="1.6"/>')
    s.append(f'<text x="820" y="104" text-anchor="middle" font-size="11" font-weight="700" fill="{WORLD}">落表</text>')

    # 兜底分支（门1拦下时）
    s.append(f'<path d="M370,130 C370,180 370,180 370,210" fill="none" stroke="{ASST}" stroke-width="1.8" marker-end="url(#mo)"/>')
    s.append(f'<text x="390" y="175" font-size="10.5" fill="{ASST}">付费被拦</text>')
    s.append(f'<rect x="270" y="210" width="200" height="64" rx="8" fill="{PALE_ORANGE}" stroke="{ASST}" stroke-width="1.8"/>')
    s.append(f'<text x="370" y="234" text-anchor="middle" font-size="12" font-weight="700" fill="{ASST}">harness 兜底</text>')
    s.append(f'<text x="370" y="252" text-anchor="middle" font-size="10.5" fill="{INK}">force 安排免费活动</text>')
    s.append(f'<text x="370" y="268" text-anchor="middle" font-size="10" fill="{MUTED}">防"说了安排却落空"</text>')

    # step_slot 金钱钳制
    s.append(f'<line x1="820" y1="130" x2="820" y2="210" stroke="{ASST}" stroke-width="1.8" marker-end="url(#mo)"/>')
    s.append(f'<rect x="540" y="210" width="280" height="100" rx="10" fill="{PALE_ORANGE}" stroke="{ASST}" stroke-width="1.8"/>')
    s.append(f'<text x="680" y="234" text-anchor="middle" font-size="13" font-weight="700" fill="{ASST}">step_slot 收支结算</text>')
    s.append(f'<text x="680" y="256" text-anchor="middle" font-size="11" fill="{INK}">扣 cost / 加 income（工作 slot 0,1 发薪）</text>')
    s.append(f'<rect x="560" y="266" width="240" height="32" rx="6" fill="{PALE_RED}" stroke="{WARN}" stroke-width="1.4"/>')
    s.append(f'<text x="680" y="287" text-anchor="middle" font-size="11.5" font-weight="700" fill="{WARN}">money &lt; 0 → 钳到 0（永不穿负）</text>')

    # 死代码标注
    s.append(f'<rect x="270" y="320" width="280" height="44" rx="8" fill="{PALE_RED}" stroke="{WARN}" stroke-width="1.2" stroke-dasharray="5,3"/>')
    s.append(f'<text x="410" y="340" text-anchor="middle" font-size="11" font-weight="600" fill="{WARN}">✗ debt_stress 分支（死代码）</text>')
    s.append(f'<text x="410" y="356" text-anchor="middle" font-size="10" fill="{MUTED}">money 先被钳到 ≥0 → 此分支不可达</text>')

    s.append(f'<text x="{w/2}" y="392" text-anchor="middle" font-size="11.5" fill="{MUTED}">余额永不穿负：门1+门2上游拦截付费单，step_slot 下游钳制。提示词"余额为负时一切预约被拒"由这套门控实现。</text>')
    s.append(f'<text x="{w/2}" y="412" text-anchor="middle" font-size="11" fill="{MUTED}">（debt_stress_per_slot 配置值 0.02，但其分支不可达，故不产生压力）</text>')
    s.append('</g></svg>')
    return "".join(s)


FIGS = [
    ("T1_overview", fig_overview),
    ("T2_view", fig_view),
    ("T3_add", fig_add),
    ("T4_search", fig_search),
    ("T5_series", fig_series),
    ("T6_reminder", fig_reminder),
    ("T7_budget", fig_budget),
]

if __name__ == "__main__":
    for name, fn in FIGS:
        p = OUT / f"{name}.svg"
        p.write_text(fn(), encoding="utf-8")
        print(f"wrote {p} ({p.stat().st_size} bytes)")
