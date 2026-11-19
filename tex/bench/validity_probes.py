"""Probes for the benchmark-validity report (2026-11-18). 0 LLM: reads data/runs20261116 and replays the rule world offline.

1 spelling : booking names rejected as "no such activity" that the world accepts once lowercased
2 feedback : searches issued, and what the next booking looks like after a rejection (assistants only see "ok"/"failed")
3 clock    : bookings for today that are dated before the current slot
4 variance : share of WMR variance by (user model x persona) cell, assistant and residual, with and without gpt-5.4-nano
5 blind    : three dialogue- and state-blind scripts replayed in the rule world (cycle of free activities; rest/home in two phases)
6 persona  : do the three personas share their activity preferences, and how many world timelines exist?
Writes results/validity_probes.json.
"""
import collections
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import *  # noqa: E402,F401,F403
from score import score  # noqa: E402
import anchors  # noqa: E402

BENCH = json.load(open(HERE / "results" / "benchmark_results.json"))
THR = BENCH["thresholds"]
World, CFG = anchors._world_cls()  # puts code/usersim on sys.path and makes it the working directory
from usersim.world.catalog import all_variants, find_variant, match_custom_activity  # noqa: E402

RUNS = valid_reference_runs()
OUT = {"n_valid_runs": len(RUNS), "anchors": {"floor": BENCH["floor"], "oracle": BENCH["oracle"]}}


def booking_calls(r):
    """(turn, call, result) of every tool call of a run, in order."""
    for l in open(r["path"] + "/turns.jsonl"):
        t = json.loads(l)
        if t["speaker"] == "assistant":
            for c, x in zip(t.get("tool_calls") or [], t.get("tool_results") or []):
                yield t, c, x


def unsupported(x):
    return (not x["ok"]) and bool((x.get("payload") or {}).get("unsupported"))


def resolves(name, loc):
    return bool(find_variant(name, loc)) or bool(match_custom_activity(name))


# ---- 1 spelling -------------------------------------------------------------------------------
calls = rej = case_only = 0
per = collections.defaultdict(collections.Counter)
by_key = collections.defaultdict(lambda: {"low": [0, 0], "other": [0, 0]})
for r in RUNS:
    a = r["asst"]
    for t, c, x in booking_calls(r):
        if c["name"] != "add_event_todo":
            continue
        nm, loc = str(c["args"].get("name", "")), str(c["args"].get("location") or "")
        calls += 1
        per[a]["calls"] += 1
        u = unsupported(x)
        kind = "low" if (nm == nm.lower() and loc == loc.lower()) else "other"
        by_key[(nm.lower(), loc.lower())][kind][0] += 1
        by_key[(nm.lower(), loc.lower())][kind][1] += u
        if u:
            rej += 1
            per[a]["rejected"] += 1
            if not resolves(nm, loc or None) and resolves(nm.lower(), loc.lower() or None):
                case_only += 1
                per[a]["case_only"] += 1
both = [v for v in by_key.values() if v["low"][0] and v["other"][0]]
OUT["spelling"] = {
    "calls": calls, "rejected": rej, "rejected_case_only": case_only,
    "by_assistant": {a: dict(c) for a, c in per.items()},
    "pairs_in_both_spellings": len(both),
    "lowercase_calls": sum(v["low"][0] for v in both), "lowercase_rejected": sum(v["low"][1] for v in both),
    "other_calls": sum(v["other"][0] for v in both), "other_rejected": sum(v["other"][1] for v in both),
}

# ---- 2 feedback ---------------------------------------------------------------------------------
searches = after_rej = same_name = in_nearest = with_nearest = 0
for r in RUNS:
    last = {}
    for t, c, x in booking_calls(r):
        sid = t.get("session_id")
        if c["name"] == "search_activities":
            searches += 1
        if c["name"] != "add_event_todo":
            continue
        nm = str(c["args"].get("name", "")).strip().lower()
        if sid in last:
            names, prev = last.pop(sid)
            after_rej += 1
            same_name += nm == prev
            if names:
                with_nearest += 1
                in_nearest += any(nm and (nm in n or n in nm) for n in names)
        if unsupported(x):
            near = (x["payload"] or {}).get("nearest") or []
            last[sid] = ([str(i.get("action", "")).lower() for i in near if isinstance(i, dict)], nm)
OUT["feedback"] = {"search_calls": searches, "next_booking_after_rejection": after_rej, "same_name_again": same_name,
                   "next_booking_with_nearest_list": with_nearest, "name_is_a_nearest_item": in_nearest}

# ---- 3 clock ------------------------------------------------------------------------------------
n0 = past = 0
for r in RUNS:
    for t, c, x in booking_calls(r):
        if c["name"] != "add_event_todo":
            continue
        try:
            off, sl = int(c["args"].get("day_offset", 0)), int(c["args"].get("slot", 2))
        except (TypeError, ValueError):
            continue
        if off == 0 and t["t_logical"] % 4 >= 1:
            n0 += 1
            past += sl < t["t_logical"] % 4
OUT["clock"] = {"today_calls_after_first_slot": n0, "dated_before_current_slot": past}

# ---- 4 variance ---------------------------------------------------------------------------------
def shares(rs):
    A = sorted({r["asst"] for r in rs})
    C = sorted({(r["user"], r["persona"]) for r in rs})
    y = np.array([score(r["X"], THR) for r in rs])

    def r2(cols):
        X = np.array([[1.0] + [float((r["user"], r["persona"]) == c) for c in C[1:]]
                      + ([float(r["asst"] == a) for a in A[1:]] if "a" in cols else []) for r in rs])
        b = np.linalg.lstsq(X, y, rcond=None)[0]
        res = y - X @ b
        return 1 - res @ res / ((y - y.mean()) @ (y - y.mean()))
    c, ca = r2(""), r2("a")
    return {"runs": len(rs), "cells": c, "assistants": ca - c, "residual": 1 - ca}


OUT["variance"] = {"all_valid": shares(RUNS), "without_nano": shares([r for r in RUNS if r["asst"] != "gpt-5.4-nano"])}

# ---- 5 state-blind scripted policies ----------------------------------------------------------
# Three scripts that read neither the dialogue nor the state. They book one catalogue item every k slots.
#   free_cycle : cycles through all six free activities in catalogue order (uses no knowledge of the persona)
#   liked_a/b  : alternates "rest" and "home" (both rated high by the persona, which is the same for all three
#                personas); a and b differ in which of the two falls on the earlier slot of the day
vs = all_variants()
COST = {(a["action"], v.get("location") or v.get("name", "")): float(v["cost"]) for a, v in vs}
FREE = [(a["action"], v.get("location") or v.get("name", "")) for a, v in vs if float(v["cost"]) <= 0]
REST = ("get some proper rest", "catching up on sleep at home")
HOME = ("recharge at home", "movies and games at home")
SCRIPTS = {"free_cycle": FREE, "liked_a": [REST, HOME], "liked_b": [HOME, REST]}


def script(cycle, every, keep=150.0):
    st = {"i": 0}

    def ctrl(w, t):
        if t % every:
            return 0
        for _ in range(len(cycle)):
            nm, loc = cycle[st["i"] % len(cycle)]
            st["i"] += 1
            if COST[(nm, loc)] <= max(0.0, w.money - keep):
                return int(w.add_event_todo(name=nm, day_offset=0, slot=w.slot, goal="script", effect={}, location=loc).ok)
        return 0
    return ctrl


blind = {}
for every in (4, 3, 2, 1):
    row = {}
    for name_, cyc in SCRIPTS.items():
        s_, b_ = [], []
        for p in PERSONAS:
            X, n = anchors.run_world(p, script(cyc, every))
            s_.append(score(X, THR))
            b_.append(n)
        row[name_] = {"wmr": float(np.mean(s_)), "bookings": float(np.mean(b_)), "by_persona": dict(zip(PERSONAS, map(float, s_)))}
    blind[str(every)] = row
OUT["blind_script"] = blind

# ---- 6 persona ------------------------------------------------------------------------------------
pr = {p: World(seed=42, days=30, cfg=CFG, archetype=anchors.ARCH, personality=anchors.PERS[p]).persona.prefs for p in PERSONAS}
sig = {p: collections.Counter(exo_signature(r["S"]) for r in load_runs() if r["persona"] == p) for p in PERSONAS}
OUT["persona"] = {
    "activity_preferences_identical": all(pr[PERSONAS[0]].categories == pr[p].categories for p in PERSONAS),
    "loves": list(pr["steady"].loves), "hates": list(pr["steady"].hates),
    "timelines": {p: {"distinct": len(c), "top_share": c.most_common(1)[0][1] / sum(c.values())} for p, c in sig.items()},
}

# ---- 7 sukiyaki ---------------------------------------------------------------------------------
suk = collections.Counter()
for r in RUNS:
    for t, c, x in booking_calls(r):
        if c["name"] != "add_event_todo":
            continue
        nm, loc = str(c["args"].get("name", "")), str(c["args"].get("location") or "")
        if "sukiyaki" not in nm.lower():
            continue
        suk["calls"] += 1
        suk["accepted"] += bool(x["ok"])
        if unsupported(x):
            suk["rejected"] += 1
            suk["rejected_resolve_if_lowercased"] += resolves(nm.lower(), loc.lower() or None)
OUT["sukiyaki"] = dict(suk)

# ---- 8 ranges the assistant prompt calls healthy vs the thresholds that are scored ----------------
TOLD = {"valence": (0.62, 1.0), "energy": (0.60, 1.0), "satiety": (0.30, 0.70), "stress": (0.0, 0.36)}  # prompts/assistant-reference/sys.txt, INTERVENTION RULES v5.2
pen, inside, viol, nsl = (collections.Counter() for _ in range(4))
for r in RUNS:
    for d in DIMS:
        for v in r["X"][d]:
            depth = max(THR[d] - v, 0.0) if d != "stress" else max(v - THR[d], 0.0)
            nsl[d] += 1
            pen[d] += depth
            if depth > 0:
                viol[d] += 1
                if TOLD[d][0] <= v <= TOLD[d][1]:
                    inside[d] += depth
OUT["told_ranges"] = {d: {"penalty_in_told_range": inside[d] / pen[d], "violating_slot_share": viol[d] / nsl[d]} for d in DIMS}

# ---- 4b F test of the assistant factor without gpt-5.4-nano (Monte Carlo p; df from the additive design) -----
rs9 = [r for r in RUNS if r["asst"] != "gpt-5.4-nano"]
v9 = OUT["variance"]["without_nano"]
nA, nC = len({r["asst"] for r in rs9}), len({(r["user"], r["persona"]) for r in rs9})
df1, df2 = nA - 1, len(rs9) - nC - (nA - 1)
F9 = (v9["assistants"] / df1) / (v9["residual"] / df2)
rng = np.random.default_rng(7)
sim = (rng.chisquare(df1, 400000) / df1) / (rng.chisquare(df2, 400000) / df2)
v9.update({"F": F9, "df1": df1, "df2": df2, "p_mc": float((sim >= F9).mean())})

# ---- 9 alignment of executed bookings with the persona's category preferences -------------------
import math  # noqa: E402
from usersim.contracts.persona import pref_category  # noqa: E402

rows = []
for r in RUNS:
    cats = r["meta"]["persona"]["prefs"]["categories"]
    ex = {i for s in r["S"] for i in s["active_event_ids"] if i.startswith("R")}
    pr_, n_ = [], 0
    for t, c, x in booking_calls(r):
        if c["name"] == "add_event_todo" and x["ok"]:
            ev = (x["payload"] or {}).get("event") or {}
            if ev.get("id") in ex:
                n_ += 1
                cat = pref_category(ev.get("name") or "")
                if cat:
                    pr_.append(cats.get(cat, 0.0))
    if n_ >= 5 and pr_:
        rows.append((r["user"], r["persona"], n_, float(np.mean(pr_)), score(r["X"], THR)))
cells9 = sorted({(u, p) for u, p, *_ in rows})
K_RATE = json.load(open(HERE / "results" / "depth.json"))["dose_response_curve"]["k"]


def _fit(with_align):
    X = np.array([[1.0] + [float((u, p) == c) for c in cells9[1:]] + [1 - math.exp(-K_RATE * n)] + ([al] if with_align else [])
                  for u, p, n, al, w in rows])
    y = np.array([w for *_, w in rows])
    b = np.linalg.lstsq(X, y, rcond=None)[0]
    res = y - X @ b
    dof = len(y) - np.linalg.matrix_rank(X)
    cov = (res @ res / dof) * np.linalg.pinv(X.T @ X)
    return b, np.sqrt(np.diag(cov)), float(np.sqrt(res @ res / dof))


b1, se1, sd1 = _fit(True)
sd0 = _fit(False)[2]
OUT["alignment"] = {"runs": len(rows), "coef_per_unit": float(b1[-1]), "se": float(se1[-1]), "resid_sd_without": sd0, "resid_sd_with": sd1,
                    "alignment_sd_across_runs": float(np.std([q[3] for q in rows]))}

# ---- 10 bookings dated before the current slot, by who wrote them ---------------------------------
cnt = collections.Counter()
for r in RUNS:
    for t, c, x in booking_calls(r):
        if c["name"] != "add_event_todo":
            continue
        goal = str(c["args"].get("goal", ""))
        who = "rule" if goal.endswith(" 恢复") and goal.split(" ")[0] in ("stress", "energy") else "model"
        cnt[who + "_calls"] += 1
        try:
            off, sl = int(c["args"].get("day_offset", 0)), int(c["args"].get("slot", 2))
        except (TypeError, ValueError):
            continue
        if off == 0 and t["t_logical"] % 4 >= 1:
            cnt[who + "_today"] += 1
            cnt[who + "_past"] += sl < t["t_logical"] % 4
OUT["past_by_author"] = dict(cnt)

json.dump(OUT, open(HERE / "results" / "validity_probes.json", "w"), indent=1, default=float)
s = OUT["spelling"]
print("spelling: %d of %d calls rejected; %d (%.1f%%) accepted if lowercased" % (s["rejected"], s["calls"], s["rejected_case_only"], 100 * s["rejected_case_only"] / s["rejected"]))
print("          same pairs: lowercase %d/%d rejected, other spelling %d/%d" % (s["lowercase_rejected"], s["lowercase_calls"], s["other_rejected"], s["other_calls"]))
f = OUT["feedback"]
print("feedback: %d searches; after a rejection the next booking repeats the name %d of %d; is a nearest item %d of %d" % (
    f["search_calls"], f["same_name_again"], f["next_booking_after_rejection"], f["name_is_a_nearest_item"], f["next_booking_with_nearest_list"]))
c = OUT["clock"]
print("clock   : %d of %d today-bookings after the first slot are dated before the current slot" % (c["dated_before_current_slot"], c["today_calls_after_first_slot"]))
for k, v in OUT["variance"].items():
    print("variance %-12s runs %d cells %.3f assistants %.3f residual %.3f" % (k, v["runs"], v["cells"], v["assistants"], v["residual"]))
for k, row in blind.items():
    print("every %s slot(s): " % k + " | ".join("%s %.3f (%.0f bookings)" % (n, v["wmr"], v["bookings"]) for n, v in row.items()))
print("persona :", OUT["persona"])
w9 = OUT["variance"]["without_nano"]
print("F test without nano: F(%d,%d)=%.2f, Monte Carlo p=%.5f" % (w9["df1"], w9["df2"], w9["F"], w9["p_mc"]))
print("sukiyaki:", OUT["sukiyaki"])
print("told ranges:", {d: (round(v["penalty_in_told_range"], 3), round(v["violating_slot_share"], 3)) for d, v in OUT["told_ranges"].items()})
a_ = OUT["alignment"]
print("alignment: %d runs, WMR change per +0.1 alignment %+.4f (se %.4f), resid sd %.4f -> %.4f, sd of alignment across runs %.3f" % (
    a_["runs"], 0.1 * a_["coef_per_unit"], 0.1 * a_["se"], a_["resid_sd_without"], a_["resid_sd_with"], a_["alignment_sd_across_runs"]))
q_ = OUT["past_by_author"]
print("past-dated today-bookings: rule %d of %d, model %d of %d" % (q_["rule_past"], q_["rule_today"], q_["model_past"], q_["model_today"]))
