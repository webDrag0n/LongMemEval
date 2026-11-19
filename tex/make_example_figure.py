#!/usr/bin/env python3
"""Build the example-episode figure: dialogue, tool calls and world state.

The figure follows one archived episode (gpt-5.6-terra assistant, steady
persona, seed 42): excerpts from three sessions, the bookings their tool calls
create, the slot-by-slot world state, and the settlement of the slot in which
the dinner booking executes. Every quoted utterance, tool argument, receipt and
state value is read from the archived run and checked with assertions before
anything is drawn, so the figure cannot drift from the archive.

Run ``python3 make_example_figure.py`` (matplotlib only). Outputs
``paper/figs/fig_example_episode.pdf`` and ``paper/figs/fig_example_episode.svg``.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.font_manager import FontProperties  # noqa: E402
from matplotlib.patches import Circle, FancyBboxPatch, Rectangle  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from palette import (BAND_ALPHA, CONTROL, FAINT, INK, MID, ROLE, ROLE_BG, RULE,  # noqa: E402
                     SCORE_BAND, STATE, STATE_ORDER, tint)

DATA = next(p for p in (HERE / "data", HERE.parent / "data")
            if (p / "model_experiments").is_dir())
RUN = DATA / "model_experiments" / "gpt-5.6-terra_reference_steady_programmer_pro_s42_d30_v3"
OUT = HERE / "paper" / "figs" / "fig_example_episode"

W, H_MAX = 174.6, 112.0      # CVPR \textwidth and a height limit, in mm; y points down
PT = 25.4 / 72               # mm per typographic point
DIMS = STATE_ORDER
MARKER = {"valence": "o", "energy": "s", "satiety": "^", "stress": "D"}   # shape backs up hue
MSIZE = {"valence": 3.0, "energy": 2.6, "satiety": 3.1, "stress": 2.6}    # points
PLOT_H = 30.0                # height of the shared 0-1 state axis, mm
SLOT_NAMES = ("morning", "afternoon", "evening", "late night")
SLOT_ABBR = ("morn.", "aft.", "eve.", "late")
T_FIRST, T_LAST = 5, 11      # slot columns shown in panel (b)
EXEC_SLOT = 10               # slot in which the dinner booking executes
EXCERPTED = {"S0001": 1, "S0003": 3, "S0004": 4}

TEAL, TEAL_BG = ROLE["user"], ROLE_BG["user"]
BLUE, BLUE_BG = ROLE["assistant"], ROLE_BG["assistant"]
AMBER, AMBER_BG = ROLE["execution"], ROLE_BG["execution"]
AMBER_COL = tint(AMBER, 0.08)        # highlight of the slot in which the dinner executes
GRAY = CONTROL
DIM_BADGE = tint(INK, 0.30)          # sessions that are not excerpted in panel (a)
SANS = "Times New Roman"
FS = 6.1                     # dialogue text size in points
LANE_FS = 5.7                # lane, axis and table text size in points

plt.rcParams.update({"font.family": SANS, "mathtext.fontset": "stix", "pdf.fonttype": 42, "svg.fonttype": "none"})


# ---------------------------------------------------------------------------
# Archive access and checks
# ---------------------------------------------------------------------------

def load_run():
    turns = {}
    for line in (RUN / "turns.jsonl").read_text().splitlines():
        turn = json.loads(line)
        turns[(turn["session_id"], turn["turn_id"])] = turn
    slots = [json.loads(line) for line in (RUN / "slots.jsonl").read_text().splitlines()]
    world = json.loads((RUN / "run_state.json").read_text())["world"]
    meta = json.loads((RUN / "meta.json").read_text())
    assert meta["seed"] == 42 and meta["days"] == 30
    assert meta["llm_overrides"]["assistant"]["model"] == "gpt-5.6-terra"
    assert meta["llm_overrides"]["user"]["model"] == "Ali-DeepSeek-V4-Pro"
    assert [s["t_logical"] for s in slots] == list(range(120))
    assert {s["slots_per_day"] for s in slots} == {4}
    return turns, slots, {event["id"]: event for event in world["events"]}


def quote(turns, sid, tid, speaker, excerpt):
    """Return ``excerpt`` after checking each part between ellipses is verbatim."""
    turn = turns[(sid, tid)]
    assert turn["speaker"] == speaker, (sid, tid, turn["speaker"])
    for part in excerpt.split("…"):
        part = part.strip(" ;,")
        assert not part or part in turn["text"], (sid, tid, part)
    return excerpt


def booking(turns, slots, events, sid, tid, name, day_offset, slot_of_day, receipt):
    """Check one scheduling call; return (call text, scheduled slot, executed slots)."""
    turn = turns[(sid, tid)]
    pairs = [(call, result) for call, result in zip(turn["tool_calls"], turn["tool_results"])
             if call["name"] == "add_event_todo"]
    assert len(pairs) == 1, (sid, tid)
    call, result = pairs[0]
    args = call["args"]
    assert (args["name"], args["day_offset"], args["slot"]) == (name, day_offset, slot_of_day)
    assert result["ok"] and result["payload"]["event_id"] == receipt
    assert events[receipt]["caused_by_session_id"] == sid
    executed = [s["t_logical"] for s in slots if receipt in s["active_event_ids"]]
    day = ("today", "tomorrow")[day_offset]
    return f"“{name}” · {day}, {SLOT_NAMES[slot_of_day]}", events[receipt]["start_slot"], executed


def build_sessions(turns):
    """Slot and excerpt number of every session held in the slots shown."""
    sessions = {}
    for (sid, _), turn in sorted(turns.items(), key=lambda kv: kv[0][1]):
        sessions.setdefault(sid, turn["t_logical"])
    shown = {sid: t for sid, t in sessions.items() if T_FIRST <= t <= T_LAST}
    assert shown == {"S0001": 6, "S0002": 6, "S0003": 6, "S0004": 8, "S0005": 8, "S0006": 8}
    return [(t, int(sid[1:]), sid in EXCERPTED) for sid, t in sorted(shown.items())]


def build_cards(turns, slots, events):
    lunch_call, lunch_slot, lunch_runs = booking(turns, slots, events, "S0001", 3,
                                                 "work out", 0, 1, "R0001")
    assert lunch_slot == 5 < 6 and lunch_runs == []      # dated to a past slot; never runs
    dinner_call, dinner_slot, dinner_runs = booking(turns, slots, events, "S0003", 39,
                                                    "sukiyaki dinner", 1, 2, "R0006")
    assert dinner_slot == EXEC_SLOT and dinner_runs == [EXEC_SLOT]
    q = lambda *a: quote(turns, *a)  # noqa: E731
    felt = lambda sid, tid: turns[(sid, tid)]["felt_state"]  # noqa: E731
    cards = [
        dict(number=1, slot=6, felt=felt("S0001", 0), items=[
            ("say", "user", q("S0001", 0, "user", "sukiyaki. and no people.")),
            ("gap",),
            ("say", "user", q("S0001", 2, "user", "lunch, not evening.")),
            ("say", "assistant", q("S0001", 3, "assistant",
                                   "Got it. The solo sukiyaki is set for lunch today, "
                                   "not the evening.")),
            ("tool", lunch_call, f"✓ accepted · for slot {lunch_slot} (already past)"),
            ("note", "✗ Lunch is promised; the entry records a workout.", INK),
        ]),
        dict(number=3, slot=6, felt=felt("S0003", 20), items=[
            ("say", "user", q("S0003", 20, "user",
                              "project deadline got moved up. whole day's plan is off. "
                              "rework it.")),
            ("gap",),
            ("say", "user", q("S0003", 36, "user",
                              "deadline crunch. dinner sukiyaki, tomorrow 7pm. find a spot.")),
            ("gap",),
            ("say", "assistant", q("S0003", 39, "assistant",
                                   "… I’ve put sukiyaki dinner in tomorrow at 7pm; …")),
            ("tool", dinner_call, f"✓ accepted · executes in slot {dinner_slot}"),
        ]),
        dict(number=4, slot=8, felt=felt("S0004", 46), items=[
            ("say", "user", q("S0004", 46, "user",
                              "sukiyaki tonight. at home. alone. jazz. make it happen.")),
            ("say", "assistant", q("S0004", 47, "assistant",
                                   "Tonight’s evening slot is already booked at Sukiyaki "
                                   "House, so I can’t switch it to home or undo it.")),
            ("gap",),
            ("say", "user", q("S0004", 52, "user", "cancel it. home sukiyaki, jazz tonight.")),
            ("note", "The session ends; the dinner stays booked.", MID),
        ]),
    ]
    assert [c["felt"] for c in cards] == ["feeling good", "cheerful",
                                          "cheerful, really sharp today"]
    for spec, sid in zip(cards, EXCERPTED):
        assert turns[(sid, min(t for s, t in turns if s == sid))]["t_logical"] == spec["slot"]
    return cards


def check_bands(slots):
    """The drawn bands are the healthy sides of the paper's WMR (Table 1); they must equal the frozen edges."""
    edges = json.loads((HERE / "bench" / "frozen_edges.json").read_text())
    for d in DIMS:
        lo, hi = SCORE_BAND[d]
        assert (hi if d == "stress" else lo) == edges[d], d


def build_timeline(slots, events):
    check_bands(slots)
    disturbance_label = {"D0000": "deadline", "D0001": "overtime"}
    booked_label = {"R0000": "run", "R0003": "sleep", "R0004": "walk",
                    "R0005": "recharge", "R0006": "sukiyaki"}
    assert events["D0000"]["name"] == "项目截止压缩"      # project deadline moved up
    assert events["D0001"]["name"] == "临时加班"          # unplanned overtime
    for rid, action in [("R0000", "work out"), ("R0003", "get some proper rest"),
                        ("R0004", "go for a walk"), ("R0005", "recharge at home"),
                        ("R0006", "eat something good · Sukiyaki House")]:
        assert events[rid]["name"].startswith(action), rid
    disturbances, booked = {}, {}
    for t in range(T_FIRST, T_LAST + 1):
        ids = slots[t]["active_event_ids"]
        disturbances[t] = [disturbance_label[i] for i in ids
                           if events[i]["kind"] == "disturbance"]
        booked[t] = [(booked_label[i], int(events[i]["caused_by_session_id"][1:]))
                     for i in ids if events[i]["kind"] == "recovery"]
    assert {t: v for t, v in disturbances.items() if v} == {6: ["deadline"], 8: ["overtime"]}
    assert {t: v for t, v in booked.items() if v} == {
        6: [("run", 1)], 7: [("sleep", 2)], 8: [("walk", 3)], 9: [("recharge", 3)],
        10: [("sukiyaki", 3)]}

    states = {t: slots[t]["x_before"] for t in range(T_FIRST, T_LAST + 1)}
    states[T_LAST + 1] = slots[T_LAST]["x_after"]
    for t in range(T_FIRST, T_LAST):
        for d in DIMS:
            assert abs(slots[t]["x_after"][d] - slots[t + 1]["x_before"][d]) < 1e-12

    s = slots[EXEC_SLOT]
    assert [i for i in s["active_event_ids"] if events[i]["kind"] == "recovery"] == ["R0006"]
    settle = {}
    for d in DIMS:
        assert s["event_effects"][d] == 0
        total = s["x_before"][d] + s["natural_drift"][d] + s["control_effects"][d]
        assert abs(min(1.0, max(0.0, total)) - s["x_after"][d]) < 1e-12
        settle[d] = (s["x_before"][d], s["natural_drift"][d], s["control_effects"][d],
                     s["x_after"][d])
    outside = {(d, t) for d in DIMS for t in range(T_FIRST, T_LAST + 2)
               if not SCORE_BAND[d][0] <= states[t][d] <= SCORE_BAND[d][1]}
    assert round(settle["satiety"][0], 3) == 0.626 and round(settle["satiety"][3], 3) == 0.748
    assert round(settle["satiety"][2], 3) == 0.182
    cost = s["money_before"] - s["money_after"]
    assert cost == events["R0006"]["cost"] == 180
    settle["balance"] = (s["money_before"], s["money_after"])
    return disturbances, booked, states, settle


# ---------------------------------------------------------------------------
# Drawing primitives (mm coordinates, y downwards)
# ---------------------------------------------------------------------------

class Canvas:
    def __init__(self):
        self.fig = plt.figure(figsize=(W / 25.4, H_MAX / 25.4))
        self.ax = self.fig.add_axes((0, 0, 1, 1))
        self.ax.set_xlim(0, W)
        self.ax.set_ylim(H_MAX, 0)
        self.ax.axis("off")
        self.renderer = self.fig.canvas.get_renderer()

    def width(self, s, size=FS, weight="normal", style="normal"):
        prop = FontProperties(family=SANS, size=size, weight=weight, style=style)
        w, _, _ = self.renderer.get_text_width_height_descent(s, prop, ismath=False)
        return w / self.fig.dpi * 25.4

    def text(self, x, y, s, size=FS, color=INK, weight="normal", style="normal",
             ha="left", va="baseline", z=5):
        self.ax.text(x, y, s, fontsize=size, color=color, fontweight=weight,
                     fontstyle=style, ha=ha, va=va, zorder=z)

    def box(self, x, y, w, h, fc, ec="none", lw=0.5, r=0.9, z=1):
        self.ax.add_patch(FancyBboxPatch((x, y), w, h, fc=fc, ec=ec, lw=lw,
                                         boxstyle=f"round,pad=0,rounding_size={r}",
                                         zorder=z))

    def rect(self, x, y, w, h, fc, z=0, alpha=1.0):
        self.ax.add_patch(Rectangle((x, y), w, h, fc=fc, ec="none", lw=0, zorder=z,
                                    alpha=alpha))

    def line(self, xs, ys, color=GRAY, lw=0.5, ls="-", z=2):
        self.ax.plot(xs, ys, color=color, lw=lw, ls=ls, zorder=z,
                     solid_capstyle="butt", dash_capstyle="butt")

    def arrow(self, x0, y0, x1, y1, color, lw=0.7, ls="-", z=4):
        self.ax.annotate("", xy=(x1, y1), xytext=(x0, y0), zorder=z,
                         arrowprops=dict(arrowstyle="-|>", color=color, lw=lw, ls=ls,
                                         mutation_scale=5.5, shrinkA=0, shrinkB=0))

    def badge(self, x, y, number, fill=INK, r=1.45):
        self.ax.add_patch(Circle((x, y), r, fc=fill, ec="none", zorder=6))
        self.text(x, y + 0.05, str(number), 5.1, "white", "bold", ha="center",
                  va="center_baseline", z=7)

    def wrap(self, text, max_w, size=FS, **font):
        lines, current = [], ""
        for word in text.split():
            trial = f"{current} {word}".strip()
            if current and self.width(trial, size, **font) > max_w:
                lines.append(current)
                current = word
            else:
                current = trial
        return lines + [current]


def cap(size):
    """Approximate cap height in mm."""
    return 0.73 * size * PT


def pitch(size):
    """Line pitch in mm."""
    return 1.22 * size * PT


def panel_title(cv, x, y, tag, title, size=7.4):
    cv.text(x, y, tag, size, INK, "bold")
    end = x + cv.width(tag, size, "bold") + 1.1
    cv.text(end, y, title, size, INK, "bold")
    return end + cv.width(title, size, "bold")


# ---------------------------------------------------------------------------
# Panel (a): dialogue cards
# ---------------------------------------------------------------------------

PAD, BPX, BPY, GAP = 1.8, 1.2, 0.85, 0.95
NOTE_FS, TOOL_FS = 5.8, 5.8


def card(cv, x, y, w, spec, height=None):
    """Lay out one session card and draw it when ``height`` is given.

    Returns the content height and the rectangle of the card's tool-call box.
    """
    draw = height is not None
    inner = w - 2 * PAD
    cy = y + PAD
    if draw:
        cv.box(x, y, w, height, "white", RULE, 0.6, 1.3, z=1)
        cv.badge(x + PAD + 1.45, cy + 1.45, spec["number"])
        day = spec["slot"] // 4 + 1
        cv.text(x + PAD + 4.0, cy + 1.45 + cap(6.0) / 2,
                f"Session {spec['number']} · slot {spec['slot']} "
                f"(day {day}, {SLOT_NAMES[spec['slot'] % 4]})", 6.0, INK, "bold")
    cy += 2.9 + 1.1
    if draw:
        cv.text(x + PAD, cy + cap(5.6), f"felt state: “{spec['felt']}”", 5.6, TEAL,
                style="italic")
    cy += cap(5.6) + 1.5
    tool_rect = None
    for item in spec["items"]:
        kind = item[0]
        if kind == "say":
            _, who, text = item
            lines = cv.wrap(text, 0.86 * inner - 2 * BPX)
            bw = max(cv.width(line) for line in lines) + 2 * BPX
            bh = 2 * BPY + cap(FS) + (len(lines) - 1) * pitch(FS) + 0.22 * FS * PT
            bx = x + PAD if who == "user" else x + w - PAD - bw
            if draw:
                fc, ec = (TEAL_BG, TEAL) if who == "user" else (BLUE_BG, BLUE)
                cv.box(bx, cy, bw, bh, fc, ec, 0.45, 1.0, z=2)
                for i, line in enumerate(lines):
                    cv.text(bx + BPX, cy + BPY + cap(FS) + i * pitch(FS), line, FS, INK)
            cy += bh + GAP
        elif kind == "gap":
            if draw:
                cv.text(x + w / 2, cy + 0.7, "⋯", 6.2, GRAY, ha="center", va="center")
            cy += 1.6
        elif kind == "tool":
            _, call, result = item
            head = "⚙ book "
            cw = max(cv.width(head, TOOL_FS, "bold") + cv.width(call, TOOL_FS),
                     cv.width(result, TOOL_FS, "bold")) + 2 * BPX
            ch = 2 * BPY + cap(TOOL_FS) + pitch(TOOL_FS) + 0.22 * TOOL_FS * PT
            bx = x + w - PAD - cw
            assert cw <= inner, f"tool box too wide: {cw:.1f} > {inner:.1f} mm"
            if draw:
                cv.box(bx, cy, cw, ch, AMBER_BG, AMBER, 0.55, 0.7, z=2)
                base = cy + BPY + cap(TOOL_FS)
                cv.text(bx + BPX, base, head, TOOL_FS, AMBER, "bold")
                cv.text(bx + BPX + cv.width(head, TOOL_FS, "bold"), base, call, TOOL_FS, INK)
                cv.text(bx + BPX, base + pitch(TOOL_FS), result, TOOL_FS, AMBER, "bold")
            tool_rect = (bx, cy, cw, ch)
            cy += ch + GAP
        elif kind == "note":
            _, text, color = item
            lines = cv.wrap(text, inner, NOTE_FS, style="italic")
            if draw:
                for i, line in enumerate(lines):
                    cv.text(x + PAD, cy + cap(NOTE_FS) + i * pitch(NOTE_FS), line,
                            NOTE_FS, color, style="italic")
            cy += cap(NOTE_FS) + (len(lines) - 1) * pitch(NOTE_FS) + 0.22 * NOTE_FS * PT + GAP
    return cy - GAP + PAD - y, tool_rect


def legend(cv, x_right, y):
    entries = [("user", TEAL_BG, TEAL), ("assistant", BLUE_BG, BLUE),
               ("tool call", AMBER_BG, AMBER)]
    x = x_right
    for label, fc, ec in reversed(entries):
        x -= cv.width(label, LANE_FS)
        cv.text(x, y, label, LANE_FS, MID)
        x -= 3.9
        cv.box(x, y - 2.0, 3.0, 2.2, fc, ec, 0.45, 0.6, z=2)
        x -= 2.6


# ---------------------------------------------------------------------------
# Panel (b): timeline;  panel (c): settlement of the execution slot
# ---------------------------------------------------------------------------

X0, X1 = 16.5, 121.6
TABLE_COLS = [W - 0.4 - 27.6, W - 0.4 - 18.6, W - 0.4 - 9.0, W - 0.4]   # right edges
TABLE_X = TABLE_COLS[0] - 19.0
COLW = (X1 - X0) / (T_LAST - T_FIRST + 1)


def bx(t):
    return X0 + (t - T_FIRST) * COLW


def cx(t):
    return bx(t) + COLW / 2


def spread(values, gap):
    """Nudge label positions apart until neighbours are at least ``gap`` apart."""
    ys = list(values)
    order = sorted(range(len(ys)), key=ys.__getitem__)
    for _ in range(200):
        moved = False
        for lo, hi in zip(order, order[1:]):
            if ys[hi] - ys[lo] < gap - 1e-9:
                push = (gap - (ys[hi] - ys[lo])) / 2
                ys[lo] -= push
                ys[hi] += push
                moved = True
        if not moved:
            break
    return ys


def timeline(cv, y, sessions, disturbances, booked, states):
    end = panel_title(cv, 0.4, y, "(b)", "World state over time")
    cv.text(end + 1.4, y, "(numerical state, seen only by the evaluator)", LANE_FS, MID)
    lane_sess = y + 4.3
    lane_h = 3.9
    lane_dist = lane_sess + 2.7
    lane_act = lane_dist + lane_h + 0.8
    top = lane_act + lane_h + 2.0
    bottom = top + PLOT_H
    to_y = lambda v: bottom - v * PLOT_H  # noqa: E731   one shared axis, 0 to 1

    cv.rect(bx(EXEC_SLOT), lane_act - 0.6, COLW, bottom - lane_act + 0.6 + 6.0, AMBER_COL, z=0)
    for t in range(T_FIRST, T_LAST + 2):
        cv.line([bx(t), bx(t)], [lane_dist, bottom], FAINT, 0.4, z=0)
    cv.line([bx(8), bx(8)], [lane_sess - 2.0, bottom + 8.3], RULE, 0.6, z=1)
    for v in (0.25, 0.5, 0.75):
        cv.line([X0, X1], [to_y(v), to_y(v)], RULE, 0.3, z=1)
    cv.line([X0, X1], [bottom, bottom], MID, 0.5, z=1)
    for v, label in ((0.0, "0"), (0.5, "0.5"), (1.0, "1")):
        cv.text(X1 + 0.9, to_y(v), label, 5.2, MID, va="center_baseline")

    for label, yy in [("sessions", lane_sess), ("disturbance", lane_dist + lane_h / 2),
                      ("activity", lane_act + lane_h / 2)]:
        cv.text(X0 - 1.0, yy, label, LANE_FS, MID, ha="right", va="center_baseline")
    counts = {}
    for t, number, excerpted in sessions:
        k = counts.get(t, 0)
        counts[t] = k + 1
        cv.badge(bx(t) + 2.0 + 3.35 * k, lane_sess, number, INK if excerpted else DIM_BADGE)

    for t in range(T_FIRST, T_LAST + 1):
        for label in disturbances[t]:
            cv.box(bx(t) + 0.7, lane_dist, COLW - 1.4, lane_h, FAINT, GRAY, 0.45, 0.6)
            cv.text(cx(t), lane_dist + lane_h / 2, label, LANE_FS, MID, ha="center",
                    va="center_baseline")
        for label, origin in booked[t]:
            strong = t == EXEC_SLOT
            cv.box(bx(t) + 0.7, lane_act, COLW - 1.4, lane_h, AMBER_BG if strong else "white",
                   AMBER, 0.8 if strong else 0.45, 0.6, z=3)
            cv.badge(bx(t) + 2.1, lane_act + lane_h / 2, origin,
                     INK if origin in EXCERPTED.values() else DIM_BADGE, r=1.05)
            assert cv.width(label, 5.5, "bold") < COLW - 0.7 - 3.15 - 0.5, label
            cv.text(bx(t) + 3.15 + (COLW - 0.7 - 3.15) / 2, lane_act + lane_h / 2, label, 5.5,
                    AMBER, "bold" if strong else "normal", ha="center", va="center_baseline")

    # WMR judgment bands at their true values. Each is a translucent tint of its
    # attribute's hue, so overlapping bands stay distinguishable. Finite edges are
    # also drawn as thin lines; the stress edge (dashed) coincides with the
    # satiety edge at 0.40.
    for d in DIMS:
        lo, hi = SCORE_BAND[d]
        cv.rect(X0, to_y(hi), X1 - X0, to_y(lo) - to_y(hi), STATE[d], z=0.5, alpha=BAND_ALPHA)
    for d in DIMS:
        lo, hi = SCORE_BAND[d]
        for edge in (lo, hi):
            if 0.0 < edge < 1.0:
                cv.line([X0, X1], [to_y(edge)] * 2, STATE[d], 0.4,
                        (0, (5, 5)) if d == "stress" else "-", z=1.5)

    ts = list(range(T_FIRST, T_LAST + 2))
    for d in DIMS:
        lo, hi = SCORE_BAND[d]
        cv.line([bx(t) for t in ts], [to_y(states[t][d]) for t in ts], STATE[d], 0.9, z=4)
        for t in ts:
            inside = lo <= states[t][d] <= hi
            cv.ax.plot([bx(t)], [to_y(states[t][d])], ls="none", marker=MARKER[d],
                       ms=MSIZE[d], mfc=STATE[d] if inside else "white", mec=STATE[d],
                       mew=0.6, zorder=5)
    # Interval key left of the axis: one bar per attribute spanning its band, so the
    # overlap of the tints can be read attribute by attribute.
    for i, d in enumerate(DIMS):
        lo, hi = SCORE_BAND[d]
        kx = X0 - 6.3 + i * 1.5
        cv.rect(kx, to_y(hi), 0.95, to_y(lo) - to_y(hi), tint(STATE[d], 0.5), z=2)
    labels = spread([to_y(states[T_FIRST][d]) for d in DIMS], 2.3)
    for d, yy in zip(DIMS, labels):
        cv.text(X0 - 7.2, yy, d, 5.9, STATE[d], "bold", ha="right", va="center_baseline")

    y1 = bottom + 2.5
    for t in range(T_FIRST, T_LAST + 1):
        strong = "bold" if t == EXEC_SLOT else "normal"
        cv.text(cx(t), y1, f"slot {t}" if t == T_FIRST else str(t), LANE_FS, INK, strong,
                ha="center")
        cv.text(cx(t), y1 + 2.3, SLOT_ABBR[t % 4], 5.5, MID, ha="center")
    for day, (a, b) in [(2, (T_FIRST, 7)), (3, (8, T_LAST))]:
        cv.text((bx(a) + bx(b + 1)) / 2, y1 + 4.9, f"day {day}", 5.6, INK, "bold",
                ha="center")

    # Marker key in the free corner left of the slot labels.
    ly = bottom + 2.2
    cv.ax.plot([1.4], [ly - 0.7], ls="none", marker="o", ms=3.0, mfc=INK, mec=INK, mew=0.6,
               zorder=5)
    cv.text(2.9, ly, "in band", 5.5, MID)
    cv.ax.plot([1.4], [ly + 1.9], ls="none", marker="o", ms=3.0, mfc="white", mec=INK, mew=0.6,
               zorder=5)
    cv.text(2.9, ly + 2.6, "outside", 5.5, MID)
    cv.text(0.4, ly + 5.2, "shaded: healthy side", 5.5, MID)
    return dict(lane_act=lane_act, top=top, bottom=y1 + 4.9 + 0.3 * 5.6 * PT)


ROW_PITCH = 5.2


def settlement(cv, x, y, geo, settle):
    panel_title(cv, x, y, "(c)", f"State update in slot {EXEC_SLOT}")
    for i, line in enumerate(cv.wrap("The dinner booked in session 3 executes in this "
                                     "slot; its effect adds to natural drift.",
                                     W - x - 0.4, LANE_FS)):
        cv.text(x, y + 4.2 + i * pitch(LANE_FS), line, LANE_FS, MID)
    cols = TABLE_COLS
    head_y = geo["top"] - 1.5
    for xx, label, color in zip(cols, ["start", "drift", "dinner", "end"],
                                [MID, MID, AMBER, MID]):
        cv.text(xx, head_y, label, LANE_FS, color, "bold", ha="right")
    cv.line([x, cols[-1]], [head_y + 0.9, head_y + 0.9], RULE, 0.5)
    sign = lambda v: f"{v:+.3f}".replace("-", "−")  # noqa: E731
    centre = lambda i: geo["top"] + 2.4 + i * ROW_PITCH  # noqa: E731
    for i, d in enumerate(DIMS):
        start, drift, ctrl, end = settle[d]
        yy = centre(i) + cap(5.9) / 2
        cv.text(x, yy, d, LANE_FS, STATE[d], "bold")
        cv.text(cols[0], yy, f"{start:.3f}", 5.9, INK, ha="right")
        cv.text(cols[1], yy, sign(drift), 5.9, MID, ha="right")
        cv.text(cols[2], yy, "0" if abs(ctrl) < 5e-4 else sign(ctrl), 5.9, AMBER, "bold",
                ha="right")
        cv.text(cols[3], yy, f"{end:.3f}", 5.9, INK, "bold", ha="right")
    before, after = settle["balance"]
    cv.line([x, cols[-1]], [centre(3) + 3.0] * 2, RULE, 0.5)
    yy = centre(3) + 5.4 + cap(5.9) / 2
    cv.text(x, yy, "balance (¥)", LANE_FS, INK)
    cv.text(cols[0], yy, f"{before:.0f}", 5.9, INK, ha="right")
    cv.text(cols[1], yy, "0", 5.9, MID, ha="right")
    cv.text(cols[2], yy, f"−{before - after:.0f}", 5.9, AMBER, "bold", ha="right")
    cv.text(cols[3], yy, f"{after:.0f}", 5.9, INK, "bold", ha="right")
    notes = cv.wrap("end = start + drift + dinner (before rounding); event effects are "
                    "zero in this slot.", W - 0.4 - x, 5.5, style="italic")
    for i, note in enumerate(notes):
        cv.text(x, yy + 3.6 + i * 2.4, note, 5.5, MID, style="italic")
    return yy + 3.6 + (len(notes) - 1) * 2.4 + 0.3 * 5.5 * PT


def main():
    turns, slots, events = load_run()
    sessions = build_sessions(turns)
    cards = build_cards(turns, slots, events)
    disturbances, booked, states, settle = build_timeline(slots, events)

    cv = Canvas()
    panel_title(cv, 0.4, 3.3, "(a)", "Dialogue and tool calls (excerpts)")
    legend(cv, W - 0.4, 3.3)
    gap = 2.2
    width = (W - 0.8 - 2 * gap) / 3
    xs = [0.4 + i * (width + gap) for i in range(3)]
    top = 5.3
    height = max(card(cv, x, top, width, spec)[0] for x, spec in zip(xs, cards))
    tools = [card(cv, x, top, width, spec, height)[1] for x, spec in zip(xs, cards)]

    y_b = top + height + 4.6
    geo = timeline(cv, y_b, sessions, disturbances, booked, states)
    assert X1 + 4.0 < TABLE_X
    bottom_c = settlement(cv, TABLE_X, y_b, geo, settle)

    # The dinner booking made in session 3 runs when slot 10 is reached.
    tx, ty, tw, th = tools[1]
    assert tx + 1.0 < cx(EXEC_SLOT) < tx + tw - 1.0
    cv.arrow(cx(EXEC_SLOT), ty + th + 0.1, cx(EXEC_SLOT), geo["lane_act"] - 0.1, AMBER, 0.8,
             (0, (2.4, 1.3)))

    used = max(geo["bottom"], bottom_c) + 0.6
    assert used <= H_MAX, f"content needs {used:.1f} mm, limit is {H_MAX} mm"
    cv.fig.set_size_inches(W / 25.4, used / 25.4)
    cv.ax.set_ylim(used, 0)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    cv.fig.savefig(OUT.with_suffix(".pdf"))
    cv.fig.savefig(OUT.with_suffix(".svg"))
    print(f"wrote {OUT.with_suffix('.pdf').name} and .svg ({W:.0f} x {used:.1f} mm)")


if __name__ == "__main__":
    main()
