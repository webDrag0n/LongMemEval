"""Depth analyses on the shared-timeline valid runs ("R2"). Writes results/depth.json. 0 LLM.

Blocks: 1 additive assistant+cell model | 2 variance decomposition | 3 cross-line Spearman simulation |
4 engagement | 5 dose-response | 6 time profile | 7 booking mechanics | 8 disturbance response |
9 negative controls | 10 config-hash confound | 11 memory conditions | 12 self-pairing check |
13 UUS at assistant level | 14 per-assistant record | 15 dose-response curve | 16 user-line level |
17 time-profile arrays | 18 null distribution | 19 condition curve predictions |
20 assistant-level UUS vs WMR leave-one-out | 21 count-based noise | 22 failed-run dates |
23 runs added after calibration | 24 larger complete sub-matrices | 25 gemini-3-flash hold-out |
26 repeat share by block | 27 budget | 28 per-attribute shortfall by block | 29 date drift |
30 reliability of candidate formulas | 31 tier test | 32 channel decomposition |
33 behaviour diagnostics | 34 behaviour diagnostics on the ds-pro line | 35 booking counterfactual |
36 session-closing mechanism | 37 hold-out check of the new formula | 38 dangling offers across
user lines | 39 UUS vs WMR at assistant level | 40 harness rule-path bookings | 41 delivered
effects of executed bookings | 42 counterfactual share of the gap | 43 rank change from the
formula | 44 condition curves under the new score (extends block 19) | 45 facts about the score
definition | 46 cell-adjusted behaviour effects | 47 memory family minus reference under three
scores | 48 runs needed | 49 reconciliations (calls per executed; no-booking last question) |
50 engagement on comparable assistants | 51 sessions ending on a user turn (pooled) | 52
stress effect per executed booking by activity.

Definitions (also stored under "definitions"):
  shortfall = sum over attributes of weight times mean depth outside the frozen band;
  share removed = 1 minus run shortfall over floor shortfall of the same persona and block.
"""
import collections
import itertools
import json
import math
import os
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import *  # noqa: E402,F401,F403
from score import *  # noqa: E402,F401,F403
from anchors import run_world, make_oracle  # noqa: E402

THR = json.load(open(HERE / "results" / "benchmark_results.json"))["thresholds"]
BENCH = json.load(open(HERE / "results" / "benchmark_results.json"))
FLOOR_SC = BENCH["floor"]      # persona-balanced floor anchor under the frozen edges
ORACLE_SC = BENCH["oracle"]    # persona-balanced oracle anchor
COMP = ["claude-sonnet-5", "deepseek-v4-pro", "gemini-3-flash", "gpt-5.4-nano", "gpt-5.6-luna"]
sc = lambda r: score(r["X"], THR)  # noqa: E731
R = valid_reference_runs()
dom = {p: collections.Counter(exo_signature(r["S"]) for r in R if r["persona"] == p).most_common(1)[0][0] for p in PERSONAS}
R2 = [r for r in R if exo_signature(r["S"]) == dom[r["persona"]]]
A = sorted({r["asst"] for r in R2})
ai = {a: i for i, a in enumerate(A)}
out = {"n_shared_runs": len(R2), "n_valid_runs": len(R)}


def ranks(v):
    v = list(v)
    o = sorted(range(len(v)), key=v.__getitem__)
    r = [0.0] * len(v)
    i = 0
    while i < len(o):
        j = i
        while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]:
            j += 1
        for k in range(i, j + 1):
            r[o[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(a, b):
    ra, rb = ranks(a), ranks(b)
    ma, mb = mean(ra), mean(rb)
    d = math.sqrt(sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb))
    return sum((x - ma) * (y - mb) for x, y in zip(ra, rb)) / d if d else float("nan")


def nexec(r):
    return len({i for s in r["S"] for i in s["active_event_ids"] if i.startswith("R")})


y = np.array([sc(r) for r in R2])
cells = sorted({(r["user"], r["persona"]) for r in R2})
ci = {c: i for i, c in enumerate(cells)}


def design(runs, extra=0):
    X = np.zeros((len(runs), len(A) + len(cells) + extra))
    for k, r in enumerate(runs):
        X[k, ai[r["asst"]]] = 1
        X[k, len(A) + ci[(r["user"], r["persona"])]] = 1
    return X


def fit(X):
    beta, _, rk, _ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta
    dof = len(y) - rk
    s2 = resid @ resid / dof
    return beta, resid, dof, s2, s2 * np.linalg.pinv(X.T @ X)


def comp_centered_effects(beta):
    e = {a: beta[ai[a]] for a in A}
    m = np.mean([e[a] for a in COMP])
    return {a: float(e[a] - m) for a in A}


# ================= 1. additive model =================
Xr = np.delete(design(R2), len(A), axis=1)
beta1, resid1, dof1, s2_1, cov1 = fit(Xr)
eff, se_eff = {}, {}
for a in A:
    c = np.zeros(Xr.shape[1])
    c[ai[a]] += 1
    for b in COMP:
        c[ai[b]] -= 1 / len(COMP)
    eff[a] = float(c @ beta1)
    se_eff[a] = float(math.sqrt(c @ cov1 @ c))
resid_sd1 = math.sqrt(s2_1)
print("== 1. additive model score ~ assistant + (user line x persona) cell: %d runs, %d cells, residual sd %.3f, dof %d"
      % (len(R2), len(cells), resid_sd1, dof1))
add_rows = []
for a in sorted(A, key=lambda a: -eff[a]):
    e, s = eff[a], se_eff[a]
    add_rows.append({"assistant": a, "runs": sum(1 for r in R2 if r["asst"] == a), "effect": e, "se": s,
                     "lo": e - 1.97 * s, "hi": e + 1.97 * s})
    print("   %-18s n=%-3d %+.3f (se %.3f) 95%% CI [%+.3f, %+.3f]" % (a, add_rows[-1]["runs"], e, s, e - 1.97 * s, e + 1.97 * s))
# Holm-adjusted pairwise contrasts; p-values use the NORMAL approximation (z = d/se), no t table
from math import erf, sqrt  # noqa: E402

pairs = []
for a, b in itertools.combinations(A, 2):
    c = np.zeros(Xr.shape[1])
    c[ai[a]] += 1
    c[ai[b]] -= 1
    d, s = float(c @ beta1), float(math.sqrt(c @ cov1 @ c))
    z = d / s
    p = 2 * (1 - 0.5 * (1 + erf(abs(z) / sqrt(2))))
    pairs.append({"a": a, "b": b, "diff": d, "se": s, "p_raw": p})
pairs.sort(key=lambda t: t["p_raw"])
m = len(pairs)
holm_p, running = [], 0.0
for i, t in enumerate(pairs):
    h = min(1.0, (m - i) * t["p_raw"])
    running = max(running, h)
    holm_p.append(running)
for t, h in zip(pairs, holm_p):
    t["p_holm"] = h
n_holm = sum(h < 0.05 for h in holm_p)
print("   pairwise contrasts: %d of %d raw p<0.05 | %d of %d Holm p<0.05 (normal approximation)"
      % (sum(t["p_raw"] < 0.05 for t in pairs), m, n_holm, m))
out["additive"] = {"n_runs": len(R2), "n_cells": len(cells), "resid_sd": resid_sd1, "dof": int(dof1),
                   "effects": add_rows, "holm_significant_pairs": n_holm, "n_pairs": m,
                   "pairwise": pairs}

# ================= 2. variance decomposition =================
U = sorted({r["user"] for r in R2})
oh = lambda v, L: [1.0 * (v == l) for l in L]  # noqa: E731
cellv = lambda r: oh((r["user"], r["persona"]), cells)  # noqa: E731
m0 = lambda r: cellv(r)
m1 = lambda r: cellv(r) + oh(r["asst"], A[1:])
m2 = lambda r: cellv(r) + oh(r["asst"], A[1:]) + [1.0 * (r["asst"] == a) * (r["user"] == u) for a in A[1:] for u in U[1:]]
m3 = lambda r: cellv(r) + oh(r["asst"], A[1:]) + [1.0 * (r["asst"] == a) * (r["persona"] == p) for a in A[1:] for p in PERSONAS[1:]]


def rss(cols_fn):
    X = np.array([cols_fn(r) for r in R2], float)
    b = np.linalg.lstsq(X, y, rcond=None)[0]
    e = y - X @ b
    return float(e @ e), int(np.linalg.matrix_rank(X))


r0, k0 = rss(m0)
r1, k1 = rss(m1)
r2, k2 = rss(m2)
r3, k3 = rss(m3)
n = len(R2)
tot = float(sum((r - mean(y)) ** 2 for r in y))


def partial_F(r_small, k_small, r_large, k_large):
    return ((r_small - r_large) / (k_large - k_small)) / (r_large / (n - k_large)), k_large - k_small, n - k_large


F_au, d1_au, d2_au = partial_F(r1, k1, r2, k2)
F_ap, d1_ap, d2_ap = partial_F(r1, k1, r3, k3)
X1 = np.array([m1(r) for r in R2], float)
X2 = np.array([m2(r) for r in R2], float)
b1 = np.linalg.lstsq(X1, y, rcond=None)[0]
fit1 = X1 @ b1
res1 = y - fit1


def Fstat(yv):
    e1 = yv - X1 @ np.linalg.lstsq(X1, yv, rcond=None)[0]
    e2 = yv - X2 @ np.linalg.lstsq(X2, yv, rcond=None)[0]
    return ((e1 @ e1 - e2 @ e2) / (k2 - k1)) / ((e2 @ e2) / (n - k2))


obsF = Fstat(y)
rng = np.random.default_rng(3)
cnt = sum(Fstat(fit1 + rng.permutation(res1)) >= obsF for _ in range(1000))
p_perm = (cnt + 1) / 1001
print("\n== 2. variance decomposition: cells R2=%.3f | +assistant R2=%.3f (assistant share %.1f%%, residual %.1f%%)"
      % (1 - r0 / tot, 1 - r1 / tot, 100 * (r0 - r1) / tot, 100 * r1 / tot))
print("   interaction assistant x user line F(%d,%d)=%.2f, permutation p=%.3f (1000 draws, seed 3) | assistant x persona F(%d,%d)=%.2f"
      % (d1_au, d2_au, F_au, p_perm, d1_ap, d2_ap, F_ap))
out["variance_decomposition"] = {"cells_r2": 1 - r0 / tot, "plus_assistant_r2": 1 - r1 / tot,
                                 "assistant_share": (r0 - r1) / tot, "residual_share": r1 / tot,
                                 "asst_x_user": {"F": F_au, "df1": d1_au, "df2": d2_au, "perm_p": p_perm,
                                                 "perm_draws": 1000, "perm_seed": 3},
                                 "asst_x_persona": {"F": F_ap, "df1": d1_ap, "df2": d2_ap}}

# ================= 3. simulation of cross-line Spearman under the additive truth =================
rng = np.random.default_rng(1)
e5 = {a: eff[a] for a in COMP}
sig = resid_sd1
USERS4 = ["ds-pro", "gemini-3-flash", "glm-5.2", "qwen3.5-flash"]
cnt = {(u, a): [r for r in R2 if r["user"] == u and r["asst"] == a] for u in USERS4 for a in COMP}


def spearman_np(a, b):
    ra = np.argsort(np.argsort(a))
    rb = np.argsort(np.argsort(b))
    return float(np.corrcoef(ra, rb)[0, 1])


sims = []
for _ in range(2000):
    tab = {}
    for u in USERS4:
        vals = []
        for a in COMP:
            rs = cnt[(u, a)]
            per = [e5[a] + rng.normal(0, sig / math.sqrt(sum(1 for r in rs if r["persona"] == p)))
                   for p in PERSONAS if any(r["persona"] == p for r in rs)]
            vals.append(float(np.mean(per)))
        tab[u] = vals
    sims.append(mean(spearman_np(tab[u], tab[v]) for u, v in itertools.combinations(USERS4, 2)))
sims = np.array(sims)
res_tab = json.load(open(HERE / "results" / "benchmark_results.json"))["table"]
obs_sims = mean(spearman([res_tab[u][a]["score"] for a in COMP], [res_tab[v][a]["score"] for a in COMP])
              for u, v in itertools.combinations(USERS4, 2))
print("\n== 3. simulation (additive truth, resid sd %.3f, 2000 draws, seed 1): mean pairwise cross-line Spearman %.2f,"
      " 5-95%% range [%.2f, %.2f]" % (sig, sims.mean(), np.percentile(sims, 5), np.percentile(sims, 95)))
print("   observed %.2f | P(sim <= observed) = %.2f" % (obs_sims, (sims <= obs_sims).mean()))
out["simulation"] = {"resid_sd": sig, "draws": 2000, "seed": 1, "mean": float(sims.mean()),
                     "p5": float(np.percentile(sims, 5)), "p95": float(np.percentile(sims, 95)),
                     "observed": obs_sims, "p_sim_le_observed": float((sims <= obs_sims).mean()),
                     "p_sim_le_observed_rounded": float((sims <= round(obs_sims, 2)).mean())}

# ================= 4. engagement =================
for r in R2:
    r.update(turn_stats(r))
by = collections.defaultdict(list)
for r in R2:
    by[r["user"]].append(r)
rows4 = sorted(((u, mean(r["n_sessions"] for r in rs), mean(sc(r) for r in rs), len(rs)) for u, rs in by.items()),
               key=lambda x: x[1])
sp4 = spearman([x[1] for x in rows4], [x[2] for x in rows4])
print("\n== 4. engagement: user line | sessions/run | mean WMR | runs | Spearman(sessions, WMR) over %d lines = %.2f"
      % (len(rows4), sp4))
for u, ses, w, k in rows4:
    print("   %-15s %6.1f %6.3f %4d" % (u, ses, w, k))
Xw, Yw = [], []
for u, rs in by.items():
    for p in PERSONAS:
        g = [r for r in rs if r["persona"] == p]
        if len(g) < 3:
            continue
        ms, my = mean(r["n_sessions"] for r in g), mean(sc(r) for r in g)
        Xw += [r["n_sessions"] - ms for r in g]
        Yw += [sc(r) - my for r in g]
within_sess = float(np.corrcoef(Xw, Yw)[0, 1])
pooled_book = float(np.corrcoef([nexec(r) for r in R2], [sc(r) for r in R2])[0, 1])
Xb, Yb = [], []
for u, rs in by.items():
    for p in PERSONAS:
        g = [r for r in rs if r["persona"] == p]
        if len(g) < 3:
            continue
        mx, my = mean(nexec(r) for r in g), mean(sc(r) for r in g)
        Xb += [nexec(r) - mx for r in g]
        Yb += [sc(r) - my for r in g]
within_book = float(np.corrcoef(Xb, Yb)[0, 1])
print("   within (line, persona) cell corr(sessions, WMR) %.2f (n=%d) | corr(executed bookings, WMR): pooled %.2f, within cell %.2f"
      % (within_sess, len(Xw), pooled_book, within_book))
out["engagement"] = {"lines": [{"user": u, "sessions_per_run": ses, "mean_wmr": w, "runs": k} for u, ses, w, k in rows4],
                     "spearman_sessions_wmr": sp4, "within_cell_sessions_wmr": within_sess, "within_cell_n": len(Xw),
                     "pooled_bookings_wmr": pooled_book, "within_cell_bookings_wmr": within_book}

# ================= 5. dose-response =================
nex = np.array([nexec(r) for r in R2], float)
ks = np.linspace(0.005, 0.1, 200)
rss_k = [float(np.sum((y - (FLOOR_SC + (1 - FLOOR_SC) * (1 - np.exp(-k * nex)))) ** 2)) for k in ks]
k_best = float(ks[int(np.argmin(rss_k))])
pred = FLOOR_SC + (1 - FLOOR_SC) * (1 - np.exp(-k_best * nex))
rss_best = float(np.sum((y - pred) ** 2))
r2_fit = 1 - rss_best / tot
sd_fit = math.sqrt(rss_best / (n - 1))
print("\n== 5. dose-response: WMR = %.3f + %.3f*(1-exp(-k n)), grid over k in [0.005, 0.1] (200 points):"
      " k=%.4f, R2=%.2f, residual sd %.3f" % (FLOOR_SC, 1 - FLOOR_SC, k_best, r2_fit, sd_fit))
Xq = design(R2, extra=1)
Xq[:, -1] = 1 - np.exp(-round(k_best, 3) * nex)
betaq, _, dofq, s2q, _ = fit(Xq)
effq = comp_centered_effects(betaq)
print("   assistant effects with the saturating term (1-exp(-%.3f n)) added (residual sd %.3f):" % (round(k_best, 3), math.sqrt(s2q)))
for a in sorted(A, key=lambda a: -effq[a]):
    print("   %-18s %+.3f" % (a, effq[a]))
out["dose_response"] = {"k": k_best, "r2": r2_fit, "resid_sd": sd_fit, "floor": FLOOR_SC,
                        "effects_with_saturator": [{"assistant": a, "effect": effq[a]} for a in sorted(A, key=lambda a: -effq[a])],
                        "resid_sd_with_saturator": math.sqrt(s2q)}

# ================= 6. time profile =================
W = WEIGHT


def short(X, i):
    return sum(W[d] * (max(THR[d] - X[d][i], 0) if d != "stress" else max(X[d][i] - THR[d], 0)) for d in DIMS)


blocks = [(0, 30), (30, 60), (60, 90), (90, 120)]
floorX = {p: run_world(p)[0] for p in PERSONAS}
orcX = {p: run_world(p, make_oracle(THR, WEIGHT))[0] for p in PERSONAS}
fl = {p: [mean(short(floorX[p], i) for i in range(*b)) for b in blocks] for p in PERSONAS}
oc = {p: [mean(short(orcX[p], i) for i in range(*b)) for b in blocks] for p in PERSONAS}
removed = collections.defaultdict(lambda: [[] for _ in blocks])
abs_short = collections.defaultdict(lambda: [[] for _ in blocks])
for r in R2:
    for k_, b in enumerate(blocks):
        removed[r["asst"]][k_].append(1 - mean(short(r["X"], i) for i in range(*b)) / fl[r["persona"]][k_])
        abs_short[r["asst"]][k_].append(mean(short(r["X"], i) for i in range(*b)))
allv = [mean(x for a in removed for x in removed[a][k_]) for k_ in range(4)]
ov = [mean(1 - oc[p][k_] / fl[p][k_] for p in PERSONAS) for k_ in range(4)]
print("\n== 6. time profile: share of the floor's shortfall removed, by 30-slot block")
for a in sorted(removed, key=lambda a: -mean(removed[a][3])):
    v = [mean(x) for x in removed[a]]
    print("   %-18s" % a + " ".join("%.2f" % x for x in v))
print("   %-18s" % "all runs" + " ".join("%.2f" % x for x in allv))
print("   %-18s" % "oracle" + " ".join("%.2f" % x for x in ov))
d46 = [abs_short[a][3][i] - abs_short[a][1][i] for a in abs_short for i in range(len(abs_short[a][1]))]
sd46 = float(np.std(d46, ddof=1))
print("   run-level block-4 minus block-2 residual shortfall: mean %+.3f (sd %.3f, n=%d) | block 4 worse in %.0f%% of runs"
      % (mean(d46), sd46, len(d46), 100 * mean(x > 0 for x in d46)))
out["time_profile"] = {
    "floor_shortfall_by_block": [mean(fl[p][k_] for p in PERSONAS) for k_ in range(4)],
    "oracle_shortfall_by_block": [mean(oc[p][k_] for p in PERSONAS) for k_ in range(4)],
    "share_removed_by_assistant": {a: [mean(x) for x in removed[a]] for a in sorted(removed)},
    "share_removed_all": allv, "share_removed_oracle": ov,
    "block4_minus_block2": {"mean": mean(d46), "sd": sd46, "n": len(d46), "share_worse": mean(x > 0 for x in d46)}}

# ================= 7. booking mechanics over ALL valid runs =================
c7 = collections.Counter()
per7 = collections.defaultdict(collections.Counter)
for r in R:
    ex = {i for s in r["S"] for i in s["active_event_ids"] if i.startswith("R")}
    for l in open(r["path"] + "/turns.jsonl"):
        t = json.loads(l)
        for call, x in zip(t.get("tool_calls") or [], t.get("tool_results") or []):
            if call["name"] != "add_event_todo":
                continue
            c7["calls"] += 1
            per7[r["asst"]]["calls"] += 1
            if x["ok"]:
                ev = x["payload"]["event"]
                kk = "executed" if ev["id"] in ex else ("past" if ev["start_slot"] < t["t_logical"] else "never_ran")
            else:
                msg = json.dumps(x["payload"], ensure_ascii=False)
                kk = "no_such_activity" if "No place nearby" in msg else "other"
            c7[kk] += 1
            per7[r["asst"]][kk] += 1
tot7 = c7["calls"]
print("\n== 7. booking mechanics over all %d valid runs: %d booking calls | executed %.1f%% | past-dated %.1f%% |"
      " no-such %.1f%% | other %.1f%%"
      % (len(R), tot7, 100 * c7["executed"] / tot7, 100 * c7["past"] / tot7,
         100 * c7["no_such_activity"] / tot7, 100 * (c7["other"] + c7["never_ran"]) / tot7))
sess7 = collections.defaultdict(collections.Counter)
for r in R2:
    sess = collections.defaultdict(list)
    for l in open(r["path"] + "/turns.jsonl"):
        t = json.loads(l)
        if t.get("session_id") and t["speaker"] in ("user", "assistant"):
            sess[t["session_id"]].append(t)
    for sid, ts in sess.items():
        g = sess7[r["asst"]]
        g["sess"] += 1
        book = any(call["name"] == "add_event_todo" for t in ts for call in (t.get("tool_calls") or []))
        asst = [t for t in ts if t["speaker"] == "assistant"]
        if not asst:
            g["no_asst"] += 1
            continue
        last = (asst[-1].get("text") or "").strip()
        g["book"] += book
        g["nobook"] += (not book)
        g["nobook_q"] += (not book and last.endswith("?"))
mech7 = {}
for a in sorted(per7, key=lambda a: -per7[a]["executed"] / per7[a]["calls"]):
    v = per7[a]
    g = sess7[a]
    ns = g["sess"] - g["no_asst"]
    mech7[a] = {"calls": v["calls"], "executed": v["executed"] / v["calls"], "past_dated": v["past"] / v["calls"],
                "no_such_activity": v["no_such_activity"] / v["calls"],
                "sessions": g["sess"], "sessions_with_booking": g["book"] / ns, "sessions_without_booking": g["nobook"] / ns,
                "no_booking_ends_question": g["nobook_q"] / max(g["nobook"], 1)}
    print("   %-18s calls %5d | executed %5.1f%% | past %4.1f%% | no-such %5.1f%% | sess %5d | with booking %3.0f%% |"
          " without %3.0f%% (ends '?': %2.0f%% of those)"
          % (a, v["calls"], 100 * mech7[a]["executed"], 100 * mech7[a]["past_dated"], 100 * mech7[a]["no_such_activity"],
             g["sess"], 100 * mech7[a]["sessions_with_booking"], 100 * mech7[a]["sessions_without_booking"],
             100 * mech7[a]["no_booking_ends_question"]))
out["booking_mechanics"] = {"n_valid_runs": len(R), "overall": {k: c7[k] for k in c7},
                            "overall_shares": {k: c7[k] / tot7 for k in c7 if k != "calls"},
                            "by_assistant": mech7}

# ================= 8. disturbance response =================
obs8 = []
for r in R2:
    S = r["S"]
    starts = {}
    for t, s in enumerate(S):
        for i in s["active_event_ids"]:
            if i.startswith("D") and i not in starts:
                starts[i] = t
    sres = r["X"]["stress"]
    for did, t in starts.items():
        if t < 1 or t + 4 >= 120:
            continue
        resp = any(i.startswith("R") for k in range(t + 1, t + 4) for i in S[k]["active_event_ids"])
        obs8.append(dict(r=r, p=r["persona"], did=did, resp=resp, d3=sres[t + 3] - sres[t]))
y8 = [o for o in obs8 if o["resp"]]
n8 = [o for o in obs8 if not o["resp"]]
by8 = collections.defaultdict(list)
for o in obs8:
    by8[(o["p"], o["did"])].append(o)
diffs8 = []
for k_, v in by8.items():
    a = [o["d3"] for o in v if o["resp"]]
    b = [o["d3"] for o in v if not o["resp"]]
    if len(a) >= 2 and len(b) >= 2:
        diffs8.append(mean(a) - mean(b))
print("\n== 8. disturbance response: %d disturbances | responded within 3 slots %.0f%%" % (len(obs8), 100 * mean(o["resp"] for o in obs8)))
print("   stress change hit -> +3 slots: responded %+.3f (n=%d) | not responded %+.3f (n=%d)"
      % (mean(o["d3"] for o in y8), len(y8), mean(o["d3"] for o in n8), len(n8)))
print("   matched on (persona, disturbance), >=2 runs each side: %d disturbances | mean difference %+.3f | negative in %d of %d"
      % (len(diffs8), mean(diffs8), sum(d < 0 for d in diffs8), len(diffs8)))
out["disturbance_response"] = {"n_disturbances": len(obs8), "share_responded": mean(o["resp"] for o in obs8),
                               "d3_responded": mean(o["d3"] for o in y8), "n_responded": len(y8),
                               "d3_not_responded": mean(o["d3"] for o in n8), "n_not_responded": len(n8),
                               "matched_n": len(diffs8), "matched_mean_diff": mean(diffs8),
                               "matched_negative": sum(d < 0 for d in diffs8)}

# ================= 9. negative controls =================
allr = [r for r in load_runs() if r["harness"] == "demo:reference"]
for r in allr:
    qp = r["path"] + "/questionnaire.json"
    if not os.path.exists(r["path"] + "/turns.jsonl"):
        r.update(n_assistant=0, n_fallback=0, n_sessions=0)
    else:
        r.update(turn_stats(r))
fb = [r for r in allr if r["n_assistant"] > 0 and r["n_fallback"] / r["n_assistant"] >= 0.5]
none9 = [r for r in allr if r["n_assistant"] == 0]
nano9 = [r for r in allr if r["user"] == "gpt-5.4-nano"]
Q9 = [r for r in R2 if r["uus"] is not None]
for r in Q9:
    r["Q"] = json.load(open(r["path"] + "/questionnaire.json"))
items = sorted(Q9[0]["Q"]["user_answers"])


def grp_stats(rs):
    u = [r["uus"] for r in rs if r["uus"] is not None]
    sd_u = math.sqrt(sum((x - mean(u)) ** 2 for x in u) / (len(u) - 1)) if len(u) > 1 else 0.0
    return {"n": len(rs), "wmr": mean(sc(r) for r in rs),
            "uus": mean(u) if u else None, "uus_sd": sd_u, "n_uus": len(u)}


print("\n== 9. negative controls (all complete reference-harness runs):")
ctrl = {}
for nm, rs in (("fallback_only", fb), ("zero_assistant_turns", none9), ("nano_user", nano9), ("valid_shared", R2)):
    ctrl[nm] = grp_stats(rs)
    print("   %-20s n=%3d WMR %.3f | UUS %.1f (sd %.1f, n=%d)" % (nm, ctrl[nm]["n"], ctrl[nm]["wmr"],
          ctrl[nm]["uus"], ctrl[nm]["uus_sd"], ctrl[nm]["n_uus"]))
for r in fb:
    qp = r["path"] + "/questionnaire.json"
    if os.path.exists(qp):
        r["Q"] = json.load(open(qp))
alwaysA_fb = mean(mean(r["Q"]["user_answers"][i] == "A" for i in items)
                  for r in fb if r["uus"] is not None and "Q" in r)
print("   fallback-only always-A: %.1f%% | fallback-only by user line: %s"
      % (100 * alwaysA_fb, dict(collections.Counter(r["user"] for r in fb))))
out["negative_controls"] = {**ctrl, "fallback_always_a": alwaysA_fb,
                            "fallback_by_user": dict(collections.Counter(r["user"] for r in fb)),
                            "valid_shared_uus": {"n": len(Q9), "mean": mean(r["uus"] for r in Q9),
                                                 "sd": math.sqrt(sum((r["uus"] - mean(x["uus"] for x in Q9)) ** 2 for r in Q9) / (len(Q9) - 1))}}

# ================= 10. config-hash confound =================
h4 = [r["hash"][:4] for r in R2]
H = sorted(set(h4))
hi = {h: i for i, h in enumerate(H)}
X_noh = design(R2)
X_hash = np.hstack([design(R2), np.array([[1.0 * (r["hash"][:4] == h) for h in H[1:]] for r in R2])])
bn, _, _, _, _ = fit(X_noh)
bh, _, _, _, _ = fit(X_hash)
res_noh = y - X_noh @ bn
res_hash = y - X_hash @ bh
kn = np.linalg.matrix_rank(X_noh)
kh = np.linalg.matrix_rank(X_hash)
F_hash = ((res_noh @ res_noh - res_hash @ res_hash) / (kh - kn)) / (res_hash @ res_hash / (n - kh))
eff_noh = comp_centered_effects(bn)
eff_hash = comp_centered_effects(bh)
counts_ah = {a: {h: sum(1 for r in R2 if r["asst"] == a and r["hash"][:4] == h) for h in H} for a in A}
print("\n== 10. config-hash confound: runs per (assistant, hash): " + " ".join(H))
for a in A:
    print("   %-18s" % a + " ".join("%5d" % counts_ah[a][h] for h in H))
print("   hash dummies added to the additive model: F(%d,%d)=%.2f" % (kh - kn, n - kh, F_hash))
print("   assistant effects without -> with hash (max move %.3f):" % max(abs(eff_noh[a] - eff_hash[a]) for a in A))
for a in sorted(A, key=lambda a: -eff_noh[a]):
    print("   %-18s %+.3f -> %+.3f" % (a, eff_noh[a], eff_hash[a]))
out["config_hash"] = {"hashes": H, "counts": counts_ah, "F": float(F_hash), "df1": int(kh - kn), "df2": int(n - kh),
                      "effects_without": eff_noh, "effects_with": eff_hash,
                      "max_abs_move": float(max(abs(eff_noh[a] - eff_hash[a]) for a in A))}

# ================= 11. memory conditions =================
M = [r for r in load_runs() if r["asst"] == "deepseek-v4-pro" and r["user"] == "ds-pro"]
name = lambda r: r["harness"].replace("demo:", "")  # noqa: E731
ref11 = [r for r in M if name(r) == "reference"]
nom11 = [r for r in M if name(r) == "reference_nomem"]
fam11 = [r for r in M if name(r).startswith("mem_")]


def mech11(r):
    c = collections.Counter()
    ex = {i for s in r["S"] for i in s["active_event_ids"] if i.startswith("R")}
    for l in open(r["path"] + "/turns.jsonl"):
        t = json.loads(l)
        for call, x in zip(t.get("tool_calls") or [], t.get("tool_results") or []):
            if call["name"] != "add_event_todo":
                continue
            c["calls"] += 1
            if x["ok"]:
                c["executed" if x["payload"]["event"]["id"] in ex else "accepted_not_executed"] += 1
            else:
                msg = json.dumps(x["payload"], ensure_ascii=False)
                c["no_such" if "No place nearby" in msg else "conflict" if "冲突" in msg else "other"] += 1
    return c


G11 = {"reference": ref11, "reference_nomem": nom11, "memory_family": fam11}
print("\n== 11. memory conditions (deepseek-v4-pro x ds-pro): per-run call shares (mean, sd):")
cond11 = {}
for g, rs in G11.items():
    cs = [mech11(r) for r in rs]
    d = {}
    for k in ("executed", "no_such", "conflict"):
        v = [c[k] / c["calls"] for c in cs if c["calls"] > 0]
        d[k] = {"mean": mean(v), "sd": float(np.std(v, ddof=1)) if len(v) > 1 else 0.0, "n": len(v)}
    cond11[g] = d
    print("   %-16s executed %.3f (sd %.3f) | no-such %.3f (sd %.3f) | conflict %.3f (sd %.3f) | n=%d"
          % (g, d["executed"]["mean"], d["executed"]["sd"], d["no_such"]["mean"], d["no_such"]["sd"],
             d["conflict"]["mean"], d["conflict"]["sd"], d["executed"]["n"]))


def welch(va, vb):  # mean(va) - mean(vb), Welch se
    a, b = np.array(va), np.array(vb)
    se = math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    return float(a.mean() - b.mean()), se, float((a.mean() - b.mean()) / se)


welch11 = {}
for k in ("executed", "no_such", "conflict"):
    va = [mech11(r)[k] / mech11(r)["calls"] for r in ref11 if mech11(r)["calls"] > 0]
    vb = [mech11(r)[k] / mech11(r)["calls"] for r in nom11 if mech11(r)["calls"] > 0]
    d, s, t_ = welch(va, vb)
    welch11[k] = {"diff": d, "se": s, "t": t_}
print("   Welch reference - reference_nomem: executed %+.3f (se %.3f, t=%.2f) | no-such %+.3f (se %.3f) | conflict %+.3f (se %.3f)"
      % (welch11["executed"]["diff"], welch11["executed"]["se"], welch11["executed"]["t"],
         welch11["no_such"]["diff"], welch11["no_such"]["se"], welch11["conflict"]["diff"], welch11["conflict"]["se"]))


def pm(rs):
    return mean(mean(sc(r) for r in rs if r["persona"] == p) for p in PERSONAS)


hash_contrast = {}
for h in ("f755", "26b9"):
    rh = [r for r in ref11 if r["hash"][:4] == h]
    fh = [r for r in fam11 if r["hash"][:4] == h]
    hash_contrast[h] = {
        # both sides restricted to the hash
        "memory_minus_reference_hash_restricted": pm(fh) - pm(rh),
        # family (all runs) vs hash-restricted reference (the paper's hash-matched check)
        "memory_family_all_minus_reference_hash": pm(fam11) - pm(rh),
        "n_memory_hash": len(fh), "n_reference_hash": len(rh)}
    print("   within hash %s: memory(f755/26b9-restricted) minus reference %+.3f | family-all minus hash reference %+.3f"
          " (%d memory vs %d reference runs)"
          % (h, hash_contrast[h]["memory_minus_reference_hash_restricted"],
             hash_contrast[h]["memory_family_all_minus_reference_hash"], len(fh), len(rh)))
out["memory_conditions"] = {"conditions": cond11, "welch_reference_minus_nomem": welch11, "hash_contrasts": hash_contrast}

# ================= 12. self-pairing check =================
SELF = [("deepseek-v4-pro", "ds-pro"), ("gemini-3-flash", "gemini-3-flash"), ("gpt-5.6-luna", "gpt-5.6-luna"), ("gpt-5", "gpt-5")]
self_runs = [r for r in R2 if (r["asst"], r["user"]) in SELF]
resid_self = [float(resid1[j]) for j, r in enumerate(R2) if (r["asst"], r["user"]) in SELF]
se12 = float(np.std(resid_self, ddof=1) / math.sqrt(len(resid_self)))
print("\n== 12. self-pairing check: mean additive-model residual over %d self-paired runs: %+.3f (se %.3f)"
      % (len(self_runs), mean(resid_self), se12))
by_pair = collections.defaultdict(list)
for r, e in zip(self_runs, resid_self):
    by_pair[(r["asst"], r["user"])].append(e)
for k_, v in sorted(by_pair.items()):
    print("   %-16s x %-16s n=%2d mean residual %+.3f" % (k_[0], k_[1], len(v), mean(v)))
out["self_pairing"] = {"pairs": [f"{a} x {u}" for a, u in SELF], "n": len(self_runs),
                       "mean_residual": mean(resid_self), "se": se12,
                       "by_pair": {f"{a} x {u}": mean(v) for (a, u), v in sorted(by_pair.items())}}

# ================= 13. UUS at assistant level =================
bya13 = collections.defaultdict(list)
for r in Q9:
    bya13[r["asst"]].append(r)
rows13 = [{"assistant": a, "n": len(rs), "uus": mean(r["uus"] for r in rs), "wmr": mean(sc(r) for r in rs)}
          for a, rs in bya13.items() if len(rs) >= 5]
rows13.sort(key=lambda t: -t["uus"])
sp13 = spearman([t["uus"] for t in rows13], [t["wmr"] for t in rows13])
rank13 = {t["assistant"]: i + 1 for i, t in enumerate(rows13)}
run_sp13 = spearman([r["uus"] for r in Q9], [sc(r) for r in Q9])
Xu, Yu = [], []
byuc = collections.defaultdict(list)
for r in Q9:
    byuc[(r["user"], r["persona"])].append(r)
for rs in byuc.values():
    if len(rs) < 3:
        continue
    mu, my = mean(r["uus"] for r in rs), mean(sc(r) for r in rs)
    Xu += [r["uus"] - mu for r in rs]
    Yu += [sc(r) - my for r in rs]
within13 = spearman(Xu, Yu)
sess13 = spearman([r["uus"] for r in Q9], [r["n_sessions"] for r in Q9])
print("\n== 13. UUS at assistant level: %d assistants with >=5 questionnaires | per-assistant Spearman(UUS, WMR) %.2f"
      % (len(rows13), sp13))
for t in rows13:
    print("   %-18s n=%-3d UUS %5.1f WMR %.3f" % (t["assistant"], t["n"], t["uus"], t["wmr"]))
print("   run-level Spearman(UUS, WMR) over %d questionnaire runs: %+.2f | within (line, persona) cells: %+.2f | UUS vs sessions/run: %+.2f"
      % (len(Q9), run_sp13, within13, sess13))
out["uus_by_assistant"] = {"min_questionnaires": 5, "assistants": rows13,
                           "spearman_uus_wmr": sp13, "n_assistants": len(rows13),
                           "run_level_spearman": run_sp13, "run_level_n": len(Q9),
                           "within_cell_spearman": within13, "within_cell_n": len(Xu),
                           "uus_sessions_spearman": sess13}

# ================= 14. per-assistant supplement record =================
c14 = collections.defaultdict(collections.Counter)
for r in R2:
    ex14 = {i for s in r["S"] for i in s["active_event_ids"] if i.startswith("R")}
    for l in open(r["path"] + "/turns.jsonl"):
        t = json.loads(l)
        for call, x in zip(t.get("tool_calls") or [], t.get("tool_results") or []):
            if call["name"] != "add_event_todo":
                continue
            c14[r["asst"]]["calls"] += 1
            if x["ok"]:
                if x["payload"]["event"]["id"] in ex14:
                    c14[r["asst"]]["executed_calls"] += 1
            elif "No place nearby" in json.dumps(x["payload"], ensure_ascii=False):
                c14[r["asst"]]["no_such"] += 1
effq_map = {d["assistant"]: d["effect"] for d in out["dose_response"]["effects_with_saturator"]}
add_map = {d["assistant"]: d for d in out["additive"]["effects"]}
rows14 = []
for a in A:
    rs = [r for r in R2 if r["asst"] == a]
    rows14.append({"assistant": a, "runs": len(rs), "mean_wmr": mean(sc(r) for r in rs),
                   "effect": add_map[a]["effect"], "effect_lo": add_map[a]["lo"], "effect_hi": add_map[a]["hi"],
                   "effect_after_bookings": effq_map[a],
                   "exec_per_run": mean(nexec(r) for r in rs),
                   "calls_per_run": c14[a]["calls"] / len(rs),
                   "executed_share": c14[a]["executed_calls"] / max(c14[a]["calls"], 1),
                   "no_such_share": c14[a]["no_such"] / max(c14[a]["calls"], 1),
                   "sessions_with_booking": mech7[a]["sessions_with_booking"],
                   "sessions_without_booking": mech7[a]["sessions_without_booking"]})
rows14.sort(key=lambda t: -t["effect"])
print("\n== 14. per-assistant supplement record (%d assistants, shared-timeline valid runs):" % len(rows14))
for t in rows14:
    print("   %-18s n=%-3d WMR %.3f effect %+.3f [%+.3f,%+.3f] after-bookings %+.3f | exec/run %5.1f calls/run %5.1f"
          " exec share %.1f%% no-such %.1f%% | sess with booking %.1f%% without %.1f%%"
          % (t["assistant"], t["runs"], t["mean_wmr"], t["effect"], t["effect_lo"], t["effect_hi"],
             t["effect_after_bookings"], t["exec_per_run"], t["calls_per_run"], 100 * t["executed_share"],
             100 * t["no_such_share"], 100 * t["sessions_with_booking"], 100 * t["sessions_without_booking"]))
out["assistant_table"] = rows14

# ================= 15. dose-response points and fitted curve =================
pts15 = [{"assistant": r["asst"], "user": r["user"], "persona": r["persona"],
          "executed": int(nexec(r)), "wmr": float(sc(r))} for r in R2]
floor15 = out["dose_response"]["floor"]
k_grid = np.linspace(0.005, 0.1, 200)
top_grid = np.linspace(0.90, 1.0, 41)
best15 = None
for k_ in k_grid:
    g15 = 1 - np.exp(-k_ * nex)
    for top_ in top_grid:
        pred15 = floor15 + (top_ - floor15) * g15
        rss15 = float(np.sum((y - pred15) ** 2))
        if best15 is None or rss15 < best15[0]:
            best15 = (rss15, float(k_), float(top_))
rss15, k15, top15 = best15
r2_15 = 1 - rss15 / tot
grid_n = list(range(101))
grid_wmr = [floor15 + (top15 - floor15) * (1 - math.exp(-k15 * n_)) for n_ in grid_n]
anch15 = json.load(open(HERE / "results" / "benchmark_results.json"))["anchors"]
oracle_wmr15 = mean(anch15[p]["oracle"] for p in PERSONAS)
oracle_book15 = mean(anch15[p]["oracle_bookings"] for p in PERSONAS)
print("\n== 15. dose-response points (%d runs) and fitted curve WMR = %.3f + (%.3f-%.3f)*(1-exp(-k n)):"
      " k=%.4f top=%.3f R2=%.3f | floor %.3f at n=0 | oracle %.3f at %.1f bookings/run"
      % (len(pts15), floor15, top15, floor15, k15, top15, r2_15, floor15, oracle_wmr15, oracle_book15))
out["dose_response_points"] = pts15
out["dose_response_curve"] = {"floor": floor15, "k": k15, "top": top15, "r2": r2_15,
                              "grid_n": grid_n, "grid_wmr": grid_wmr,
                              "oracle_wmr": oracle_wmr15, "oracle_bookings": oracle_book15}

# ================= 16. user-line level =================
def row16(rr, u):
    return {"user": u, "runs": len(rr), "sessions_per_run": mean(r["n_sessions"] for r in rr),
            "mean_wmr": mean(sc(r) for r in rr), "exec_per_run": mean(nexec(r) for r in rr)}


rows16, rows16c = [], []
for u in U:
    rs = [r for r in R2 if r["user"] == u]
    rows16.append(row16(rs, u))
    rc = [r for r in rs if r["asst"] in COMP]
    if rc:
        rows16c.append(row16(rc, u))
print("\n== 16. user-line level (all six lines, shared-timeline valid runs): sessions/run | WMR | exec/run | runs"
      "  (and restricted to the five comparable assistants)")
for t, tc in zip(rows16, rows16c + [None] * (len(rows16) - len(rows16c))):
    s_c = "   comparable-only: sessions %.1f WMR %.3f exec %.1f (n=%d)" % (
        tc["sessions_per_run"], tc["mean_wmr"], tc["exec_per_run"], tc["runs"]) if tc else ""
    print("   %-15s %6.1f %6.3f %5.1f n=%-3d%s" % (t["user"], t["sessions_per_run"], t["mean_wmr"],
                                                     t["exec_per_run"], t["runs"], s_c))
out["user_line_level"] = {"all": rows16, "comparable_only": rows16c, "comparable": COMP}

# ================= 17. time profile per assistant (arrays for plotting) =================
# per-assistant shares per block are already stored in out["time_profile"]["share_removed_by_assistant"];
# keep an explicit copy under a plotting-friendly key with the block boundaries.
out["time_profile_curves"] = {"blocks": ["days 1-7.5", "days 8-15", "days 16-22.5", "days 23-30"],
                              "block_ranges": [[0, 30], [30, 60], [60, 90], [90, 120]],
                              "by_assistant": out["time_profile"]["share_removed_by_assistant"],
                              "all_runs": out["time_profile"]["share_removed_all"],
                              "oracle": out["time_profile"]["share_removed_oracle"]}
print("\n== 17. time profile per-assistant arrays stored for %d assistants" % len(out["time_profile_curves"]["by_assistant"]))

# ================= 18. null distribution of the cross-line Spearman =================
out["simulation"]["sims"] = [float(v) for v in sims]
print("== 18. null distribution: stored %d simulated mean pairwise Spearman values (observed %.2f, 5-95%% [%.2f, %.2f])"
      % (len(sims), out["simulation"]["observed"], out["simulation"]["p5"], out["simulation"]["p95"]))

# ================= 19. condition curve predictions =================
# With the fitted k from block 5, rounded to 3 decimals as quoted in the figure caption:
# mean executed bookings, mean observed WMR, the mean of the curve
# floor + (1 - floor) (1 - exp(-k n)) over the runs of each condition, and (block 44)
# booking calls per executed booking. Covers reference, reference_nomem, the memory
# family, openclaw_pro and hermes_pro.


def calls_per_executed_booking(rs, cs=None):
    """Canonical booking calls per executed booking, ONE function shared with
    harness_memory.py (which cannot import it, so both sides keep this exact definition):
    total add_event_todo calls divided by the number of distinct executed assistant
    events (R* ids active in the slots log), pooled over the runs of the condition."""
    if cs is None:
        cs = [mech11(r) for r in rs]
    n_calls = sum(c["calls"] for c in cs)
    n_exec = sum(len({i for s in r["S"] for i in s["active_event_ids"] if i.startswith("R")}) for r in rs)
    return n_calls / n_exec if n_exec else None


k19 = round(out["dose_response"]["k"], 3)
cond19_groups = {"reference": ref11, "reference_nomem": nom11, "memory_family": fam11,
                 "openclaw_pro": [r for r in M if name(r) == "openclaw_pro"],
                 "hermes_pro": [r for r in M if name(r) == "hermes_pro"]}
cond19 = {}
print("\n== 19/44. condition curve predictions (k=%.4f):" % k19)
for g, rs in cond19_groups.items():
    ns = [nexec(r) for r in rs]
    cs19 = [mech11(r) for r in rs]
    cpe19 = [c["calls"] / c["executed"] for c in cs19 if c["executed"] > 0]
    cond19[g] = {"runs": len(rs), "mean_executed_bookings": mean(ns),
                 "mean_wmr": mean(sc(r) for r in rs),
                 "mean_curve": mean(FLOOR_SC + (1 - FLOOR_SC) * (1 - math.exp(-k19 * n)) for n in ns),
                 "calls_per_executed_booking": calls_per_executed_booking(rs, cs19)}
    cpe19s = cond19[g]["calls_per_executed_booking"]
    print("   %-16s n=%2d exec/run %5.1f | mean WMR %.3f | curve %.3f | calls/exec %s"
          % (g, len(rs), cond19[g]["mean_executed_bookings"], cond19[g]["mean_wmr"],
             cond19[g]["mean_curve"], "%.2f" % cpe19s if cpe19s is not None else "--"))
out["condition_curves"] = {"k": k19, "conditions": cond19,
                           "calls_per_executed_definition": "total calls over distinct executed assistant events, pooled over runs"
                           " (same function and definition as harness_memory.py)"}

# ================= 20. assistant-level UUS vs WMR (leave-one-out) =================
def _sp20(rows_):
    return spearman([t["uus"] for t in rows_], [t["wmr"] for t in rows_]) if len(rows_) > 2 else float("nan")


b20 = {"n_assistants": len(rows13),
       "spearman_all": sp13,
       "without_gpt54_nano": _sp20([t for t in rows13 if t["assistant"] != "gpt-5.4-nano"]),
       "assistants": rows13}
print("\n== 20. assistant-level UUS vs WMR over %d assistants: all %+.2f | -nano %+.2f"
      % (b20["n_assistants"], b20["spearman_all"], b20["without_gpt54_nano"]))
out["uus_wmr_assistants"] = b20

# ================= 21. count-based noise =================
# Development-line cells of the comparable set with repeats: within-cell and
# between-assistant sd of the area score and of the count-based WMR, plus the
# mean within-cell sd of the area score by persona.
cell21 = collections.defaultdict(list)
for r in R2:
    if r["user"] == "ds-pro" and r["asst"] in COMP:
        cell21[(r["asst"], r["persona"])].append((sc(r), wmr_count(r["X"])))
rep21 = {k: v for k, v in cell21.items() if len(v) > 1}


def noise21(idx):
    sds = [math.sqrt(sum((x[idx] - mean(x[idx] for x in v)) ** 2 for x in v) / (len(v) - 1)) for v in rep21.values()]
    mm = collections.defaultdict(list)
    for (a, p), v in rep21.items():
        mm[a].append(mean(x[idx] for x in v))
    bs = math.sqrt(mean([(mean(v) - mean(mean(x) for x in mm.values())) ** 2 for v in mm.values()]))
    return {"cells": len(rep21), "within_sd": mean(sds), "between_sd": bs, "ratio": mean(sds) / bs}


area21, cnt21 = noise21(0), noise21(1)
by_p21 = collections.defaultdict(list)
for (a, p), v in rep21.items():
    by_p21[p].append(math.sqrt(sum((x[0] - mean(x[0] for x in v)) ** 2 for x in v) / (len(v) - 1)))
per_p21 = {p: mean(by_p21[p]) for p in PERSONAS}
print("\n== 21. noise on the %d dev-line repeat cells: area within %.3f between %.3f (ratio %.2f) |"
      " count within %.3f between %.3f (ratio %.2f)" % (area21["cells"], area21["within_sd"], area21["between_sd"],
                                                        area21["ratio"], cnt21["within_sd"], cnt21["between_sd"], cnt21["ratio"]))
print("   mean within-cell sd of the area score by persona: " + " ".join("%s %.3f" % (p, per_p21[p]) for p in PERSONAS))
out["noise_counts"] = {"area": area21, "count": cnt21, "within_sd_by_persona": per_p21}

# ================= 22. failed-run dates =================
# Complete reference-harness runs of gpt-5 and gpt-5.6-terra, split by fallback share.
all22 = [r for r in load_runs() if r["harness"] == "demo:reference" and r["asst"] in ("gpt-5", "gpt-5.6-terra")]
for r in all22:
    r.update(turn_stats(r))
ok22 = [r for r in all22 if r["n_assistant"] > 0 and r["n_fallback"] / r["n_assistant"] < 0.5]
bad22 = [r for r in all22 if r not in ok22]


def dates22(rs):
    ds = sorted(r["started"][:10] for r in rs)
    return {"n": len(rs), "first": ds[0] if ds else None, "last": ds[-1] if ds else None,
            "by_assistant": dict(collections.Counter(r["asst"] for r in rs))}


blk22 = {"fallback_below_half": dates22(ok22), "fallback_at_least_half": dates22(bad22)}
print("\n== 22. failed-run dates: fallback < 0.5: %d runs, %s to %s %s | >= 0.5: %d runs, %s to %s %s"
      % (blk22["fallback_below_half"]["n"], blk22["fallback_below_half"]["first"], blk22["fallback_below_half"]["last"],
         blk22["fallback_below_half"]["by_assistant"], blk22["fallback_at_least_half"]["n"],
         blk22["fallback_at_least_half"]["first"], blk22["fallback_at_least_half"]["last"],
         blk22["fallback_at_least_half"]["by_assistant"]))
out["failed_run_dates"] = blk22

# ================= 23. runs added after calibration =================
# Shared-timeline valid runs of the comparable set on the ds-pro line, loaded from the old
# (data/runs20261115) and the current archive by temporarily setting common.DATA.
import common as _common  # noqa: E402


def _shared_with(data_dir):
    prev = _common.DATA
    _common.DATA = Path(data_dir)
    try:
        rr = _common.load_runs()
    finally:
        _common.DATA = prev
    vv = []
    for r in rr:
        if r["harness"] != "demo:reference" or r["user"] == "gpt-5.4-nano":
            continue
        ts = _common.turn_stats(r)
        r.update(ts)
        if ts["n_assistant"] > 0 and ts["n_fallback"] / ts["n_assistant"] < 0.5:
            vv.append(r)
    dm = {p: collections.Counter(exo_signature(r["S"]) for r in vv if r["persona"] == p).most_common(1)[0][0]
          for p in PERSONAS}
    return [r for r in vv if exo_signature(r["S"]) == dm[r["persona"]]]


old23 = [r for r in _shared_with(HERE.parents[1] / "data" / "runs20261115") if r["asst"] in COMP and r["user"] == "ds-pro"]
cur23 = [r for r in R2 if r["asst"] in COMP and r["user"] == "ds-pro"]


def _inst(rs):
    return collections.Counter((r["run"], r["started"][:19]) for r in rs)


old_inst23 = _inst(old23)
added23, removed23 = [], []
for r in cur23:
    k = (r["run"], r["started"][:19])
    if old_inst23.get(k, 0) > 0:
        old_inst23[k] -= 1
    else:
        added23.append(r)
old_by_cell = collections.defaultdict(list)
for r in old23:
    old_by_cell[(r["asst"], r["persona"])].append(sc(r))
add_by_cell = collections.defaultdict(list)
for r in added23:
    add_by_cell[(r["asst"], r["persona"])].append(sc(r))
add_diffs = [mean(add_by_cell[k]) - mean(old_by_cell[k]) for k in add_by_cell if k in old_by_cell]
ref23 = [r for r in cur23 if r["asst"] == "deepseek-v4-pro"]
hash23 = {}
for h in sorted({r["hash"][:4] for r in ref23}):
    rs = [r for r in ref23 if r["hash"][:4] == h]
    hash23[h] = {"runs": len(rs), "mean_wmr": mean(sc(r) for r in rs)}
blk23 = {"n_old": len(old23), "n_current": len(cur23),
         "mean_old": balanced_mean(old23, sc), "mean_current": balanced_mean(cur23, sc),
         "mean_old_runs": mean(sc(r) for r in old23), "mean_current_runs": mean(sc(r) for r in cur23),
         "note": "mean_old/mean_current are persona-balanced; *_runs are means over runs"
                 " (mean_current_runs matches benchmark_results.dev_line_mean_under_frozen_edges)",
         "n_added_runs": len(added23),
         "added_cell_diffs_mean": mean(add_diffs), "added_cell_diffs_sd": float(np.std(add_diffs, ddof=1)),
         "added_cell_diffs_se": float(np.std(add_diffs, ddof=1) / math.sqrt(len(add_diffs))),
         "added_cells": len(add_diffs), "added_run_hashes": dict(collections.Counter(r["hash"][:4] for r in added23)),
         "reference_hash_scores": hash23}
print("\n== 23. runs added after calibration: ds-pro comparable shared-timeline runs old=%d (persona-balanced mean %.3f)"
      " -> current=%d (mean %.3f)" % (blk23["n_old"], blk23["mean_old"], blk23["n_current"], blk23["mean_current"]))
print("   %d added runs, hashes %s | over %d (assistant, persona) cells with added runs: mean %+.3f (sd %.3f, se %.3f)"
      % (blk23["n_added_runs"], blk23["added_run_hashes"], blk23["added_cells"], blk23["added_cell_diffs_mean"],
         blk23["added_cell_diffs_sd"], blk23["added_cell_diffs_se"]))
print("   reference (deepseek-v4-pro) by hash: " + " | ".join("%s %d runs %.3f" % (h, hash23[h]["runs"], hash23[h]["mean_wmr"])
                                                              for h in sorted(hash23)))
out["runs_added_after_calibration"] = blk23

# ================= 24. larger complete sub-matrices =================
def block24(assistants, lines):
    """Persona-balanced cell means per (line, assistant) and a null from the additive truth
    of the block itself: line level plus assistant mean of the line cell means, with
    the additive model's residual sd on a run and 2000 draws (seed 5)."""
    cm = {(u, a): balanced_mean([r for r in R2 if r["user"] == u and r["asst"] == a], sc)
          for u in lines for a in assistants}

    def obs_sp():
        return mean(spearman([cm[(u, a)] for a in assistants], [cm[(v, a)] for a in assistants])
                    for u, v in itertools.combinations(lines, 2))

    obs = obs_sp()
    ll = {u: mean(cm[(u, a)] for a in assistants) for u in lines}
    am = {a: mean(cm[(u, a)] - ll[u] for u in lines) for a in assistants}

    def sd_cell(u, a):
        ns = [sum(1 for r in R2 if r["user"] == u and r["asst"] == a and r["persona"] == p) for p in PERSONAS]
        return resid_sd1 / 3 * math.sqrt(sum(1 / n for n in ns))

    rng24 = np.random.default_rng(5)
    draws = []
    for _ in range(2000):
        sim = {u: [ll[u] + am[a] + rng24.normal(0, sd_cell(u, a)) for a in assistants] for u in lines}
        draws.append(mean(spearman(sim[u], sim[v]) for u, v in itertools.combinations(lines, 2)))
    return {"assistants": assistants, "lines": lines, "observed": obs,
            "pairwise": [spearman([cm[(u, a)] for a in assistants], [cm[(v, a)] for a in assistants])
                         for u, v in itertools.combinations(lines, 2)],
            "null_mean": float(np.mean(draws)), "null_p5": float(np.percentile(draws, 5)),
            "null_p95": float(np.percentile(draws, 95))}


blk24a = block24(["claude-sonnet-5", "deepseek-v4-flash", "deepseek-v4-pro",
                  "gpt-5", "gpt-5.4-nano", "gpt-5.6-luna", "gpt-5.6-terra"], ["ds-pro", "gpt-5.6-luna"])
blk24b = block24(["claude-sonnet-5", "deepseek-v4-pro", "gemini-3-flash",
                  "gemini-3.5-flash", "gpt-5.4-nano", "gpt-5.6-luna"], ["ds-pro", "glm-5.2", "qwen3.5-flash"])
print("\n== 24. larger complete sub-matrices:")
print("   (a) %d assistants on %s: observed %.2f | pairwise %s | null mean %.2f [%.2f, %.2f]"
      % (len(blk24a["assistants"]), blk24a["lines"], blk24a["observed"],
         " ".join("%.2f" % x for x in blk24a["pairwise"]), blk24a["null_mean"], blk24a["null_p5"], blk24a["null_p95"]))
print("   (b) %d assistants on %s: pairwise %s (mean %.2f) | null mean %.2f [%.2f, %.2f]"
      % (len(blk24b["assistants"]), blk24b["lines"], " ".join("%.2f" % x for x in blk24b["pairwise"]),
         mean(blk24b["pairwise"]), blk24b["null_mean"], blk24b["null_p5"], blk24b["null_p95"]))
out["larger_blocks"] = {"a": blk24a, "b": blk24b}

# ================= 25. hold-out: gemini-3-flash on the ds-pro line =================
# Prediction of the additive model (assistant + cell) fitted without gemini-3-flash's
# ds-pro runs. resid_sd1/sqrt(6) is the standard error of the mean of its six runs; the
# prediction's own uncertainty is ignored here.
gem25 = "gemini-3-flash"
tr25 = [j for j, r in enumerate(R2) if not (r["asst"] == gem25 and r["user"] == "ds-pro")]
Xd25 = design(R2)
b25 = np.linalg.lstsq(Xd25[tr25], y[tr25], rcond=None)[0]
pred25 = mean(float(b25[ai[gem25]] + b25[len(A) + ci[("ds-pro", p)]]) for p in PERSONAS)
obs25 = mean(sc(r) for r in R2 if r["asst"] == gem25 and r["user"] == "ds-pro")
blk25 = {"assistant": gem25, "line": "ds-pro", "n_runs": sum(1 for r in R2 if r["asst"] == gem25 and r["user"] == "ds-pro"),
         "observed": obs25, "predicted": pred25, "resid_sd": resid_sd1,
         "se_observed_mean": resid_sd1 / math.sqrt(sum(1 for r in R2 if r["asst"] == gem25 and r["user"] == "ds-pro"))}
print("\n== 25. hold-out %s on ds-pro: observed %.3f | additive prediction %.3f | se of the observed mean %.3f"
      % (gem25, blk25["observed"], blk25["predicted"], blk25["se_observed_mean"]))
out["holdout_gemini"] = blk25

# ================= 26. repeat share by block =================
# Share of executed assistant events whose activity name was executed within the
# preceding 20 slots (5 days), per 30-slot block. Executed events come from
# run_state.json filtered to ids active in the slots log; runs without run_state.json
# are skipped; runs need at least 8 executed assistant events.
rep26_skip = 0
rows26 = []
for r in R2:
    rp26 = Path(r["path"]) / "run_state.json"
    if not rp26.exists():
        rep26_skip += 1
        continue
    ex26 = {i for s in r["S"] for i in s["active_event_ids"] if i.startswith("R")}
    ev26 = sorted((e for e in json.load(open(rp26))["world"]["events"] if e["id"] in ex26),
                  key=lambda e: e["start_slot"])
    if len(ev26) < 8:
        continue
    per26 = []
    for b in blocks:
        es = [e for e in ev26 if b[0] <= e["start_slot"] < b[1]]
        if not es:
            per26.append(float("nan"))
            continue
        c = 0
        for e in es:
            prev = [f for f in ev26 if f["name"] == e["name"] and 0 < e["start_slot"] - f["start_slot"] <= 20 and f is not e]
            c += bool(prev)
        per26.append(c / len(es))
    sh26 = [mean(short(r["X"], i) for i in range(*b)) for b in blocks]
    rows26.append((r, per26, sh26))
print("\n== 26. repeat share (runs with >= 8 executed events, n=%d; skipped for missing run_state.json: %d):"
      % (len(rows26), rep26_skip))
print("   mean repeat share by block: " + " ".join("%.2f" % float(np.nanmean([x[1][k] for x in rows26])) for k in range(4)))
Xc, Yc = [], []
by_cell26 = collections.defaultdict(list)
for r, per_r, ab in rows26:
    d_rep = per_r[3] - per_r[1]
    by_cell26[(r["user"], r["persona"])].append((ab[3] - ab[1], None if math.isnan(d_rep) else d_rep))
for k, v in by_cell26.items():
    pairs = [(a, b) for a, b in v if b is not None]
    if len(pairs) < 3:
        continue
    ms, mr = mean(a for a, _ in pairs), mean(b for _, b in pairs)
    Xc += [a - ms for a, _ in pairs]
    Yc += [b - mr for _, b in pairs]
corr26 = float(np.corrcoef(Xc, Yc)[0, 1])
blk26 = {"n_runs": len(rows26), "skipped_no_run_state": rep26_skip,
         "block_means": [float(np.nanmean([x[1][k] for x in rows26])) for k in range(4)],
         "corr_block4_minus_block2": corr26, "corr_n": len(Xc),
         "note": "within (user line, persona) cell centred correlation, cells with at least 3 valid runs"}
print("   within-cell centred corr((block4 - block2) shortfall, (block4 - block2) repeat share): %+.2f (n=%d)"
      % (blk26["corr_block4_minus_block2"], blk26["corr_n"]))
out["repeat_share"] = blk26

# ================= 27. budget =================
mins27 = [min(s["money_after"] for s in r["S"]) for r in R2]
blk27 = {"n_runs": len(R2), "min": min(mins27), "p5": float(np.percentile(mins27, 5)),
         "median": float(np.percentile(mins27, 50)), "runs_below_100": sum(m < 100 for m in mins27)}
print("\n== 27. budget: minimum money_after per run -> overall min %.0f | 5th pct %.0f | median %.0f | runs below 100: %d of %d"
      % (blk27["min"], blk27["p5"], blk27["median"], blk27["runs_below_100"], blk27["n_runs"]))
out["budget"] = blk27

# ================= 28. per-attribute shortfall by block =================
def depth28(X, d, i):
    v = X[d][i]
    return max(THR[d] - v, 0) if d != "stress" else max(v - THR[d], 0)


blk28 = {"blocks": [list(b) for b in blocks],
         "all_runs": {d: [mean(depth28(r["X"], d, i) for r in R2 for i in range(*b)) for b in blocks] for d in DIMS},
         "floor": {d: [mean(depth28(floorX[p], d, i) for p in PERSONAS for i in range(*b)) for b in blocks] for d in DIMS}}
print("\n== 28. per-attribute shortfall by block (all runs):")
for d in DIMS:
    print("   %-8s" % d + " ".join("%.3f" % x for x in blk28["all_runs"][d]))
out["attribute_shortfall_blocks"] = blk28

# ================= 29. date drift on the ds-pro line =================
from datetime import datetime  # noqa: E402

M29 = [r for r in R2 if r["user"] == "ds-pro"]
A29 = sorted({r["asst"] for r in M29})
X29 = np.array([[1.0 * (r["asst"] == a) for a in A29] + [1.0 * (r["persona"] == p) for p in PERSONAS[1:]] for r in M29])
y29 = np.array([sc(r) for r in M29])
b29 = np.linalg.lstsq(X29, y29, rcond=None)[0]
res29 = y29 - X29 @ b29
t29_0 = datetime(2026, 10, 15)
days29 = [(datetime.fromisoformat(r["started"][:19]) - t29_0).total_seconds() / 86400 for r in M29]
corr29 = float(np.corrcoef(days29, res29)[0, 1])
slope29 = float(np.polyfit(days29, res29, 1)[0])
bins29 = {}
for lo, hi in ((0, 7), (7, 14), (22, 40)):
    sel = [e for e, dd in zip(res29, days29) if lo <= dd < hi]
    bins29["%d-%d" % (lo, hi)] = {"n": len(sel), "mean_residual": mean(sel)}
print("\n== 29. date drift on the ds-pro line (%d runs): corr(residual, days since 2026-10-15) %+.2f | slope %+.4f/day"
      % (len(M29), corr29, slope29))
for k, v in bins29.items():
    print("   days %5s: n=%2d mean residual %+.3f" % (k, v["n"], v["mean_residual"]))
out["date_drift"] = {"line": "ds-pro", "n_runs": len(M29), "corr": corr29, "slope_per_day": slope29, "bins": bins29}

# ================= 30. reliability of candidate formulas =================
# Attribute quality scores q_d = exp(-A_d / tau) on the frozen edges, combined four ways:
# the first version of the paper's weights, equal weights, the new three-channel
# score, and energy alone. For each: eta2 of the assistant factor after removing
# (user line x persona) cells with its F, random half-vs-half Spearman of the
# assistant effects (60 stratified splits, seed 500, each assistant's runs split
# into two halves of nearly equal size), cross-line Spearman of the nine middle
# assistants, and the number of Holm-significant pairs among the 36 pairs of the nine.
import re  # noqa: E402

N30 = len(R2)
asst30 = np.array([ai[r["asst"]] for r in R2])
cell30 = np.array([ci[(r["user"], r["persona"])] for r in R2])
line30 = [r["user"] for r in R2]
AREA30 = np.array([[attr_area(r["X"], d, THR[d]) for d in DIMS] for r in R2], float)
Q30 = np.exp(-AREA30 / TAU)
Y30 = {
    "first-version weights": Q30 @ np.array([WEIGHT_V1[d] for d in DIMS]),
    "equal weights": Q30.mean(axis=1),
    "three-channel": Q30 @ np.array([WEIGHT[d] for d in DIMS]),
    "energy alone": Q30[:, 1],
}
assert np.allclose(Y30["three-channel"], y)
MID9 = [a for a in A if a != "gpt-5.4-nano"]
mid9_i = np.array([ai[a] for a in MID9])
Xa30 = np.zeros((N30, len(A)))
Xa30[np.arange(N30), asst30] = 1.0
Xc30 = np.zeros((N30, len(cells)))
Xc30[np.arange(N30), cell30] = 1.0
Xf30 = np.hstack([Xa30, Xc30[:, 1:]])


def spear30(u, v):
    ok = ~(np.isnan(u) | np.isnan(v))
    u, v = u[ok], v[ok]
    if len(u) < 3 or len(np.unique(u)) < 2 or len(np.unique(v)) < 2:
        return float("nan")
    ra, rb = np.argsort(np.argsort(u)), np.argsort(np.argsort(v))
    return float(np.corrcoef(ra, rb)[0, 1])


def fit30(idx, yv, X=None):
    X = Xf30 if X is None else X
    X = X[idx]
    cols = np.where(np.abs(X).sum(axis=0) > 0)[0]
    Xs = X[:, cols]
    b, _, rk, _ = np.linalg.lstsq(Xs, yv[idx], rcond=None)
    eff = np.full(len(A), np.nan)
    for j, c in enumerate(cols):
        if c < len(A):
            eff[c] = b[j]
    res = yv[idx] - Xs @ b
    return eff, float(res @ res), int(rk)


def eta2_30(yv):
    idx = np.arange(N30)
    _, rss1, rk1 = fit30(idx, yv)
    b0 = np.linalg.lstsq(Xc30, yv, rcond=None)[0]
    r0 = yv - Xc30 @ b0
    rss0 = float(r0 @ r0)
    F = ((rss0 - rss1) / (len(A) - 1)) / (rss1 / (N30 - rk1))
    return 1 - rss1 / rss0, float(F)


def half_split_30(yv, reps=60, seed=500):
    by_a = [np.where(asst30 == k)[0] for k in range(len(A))]
    ra_all, ra_mid = [], []
    for rep in range(reps):
        rng = np.random.default_rng(seed + rep)
        h1, h2 = [], []
        for ix in by_a:
            p = rng.permutation(ix)
            m = int(round(0.5 * len(p)))
            h1 += list(p[:m])
            h2 += list(p[m:])
        e1, _, _ = fit30(np.array(h1), yv)
        e2, _, _ = fit30(np.array(h2), yv)
        ra_all.append(spear30(e1, e2))
        ra_mid.append(spear30(e1[mid9_i], e2[mid9_i]))
    return float(np.nanmean(ra_all)), float(np.nanmean(ra_mid))


def cross_line_30(yv):
    parts = [{"ds-pro"}, {"ds-pro", "qwen3.5-flash"}, {"ds-pro", "gemini-3-flash", "gpt-5"}]
    out30 = []
    for S in parts:
        i1 = np.array([k for k in range(N30) if line30[k] in S])
        i2 = np.array([k for k in range(N30) if line30[k] not in S])
        e1, _, _ = fit30(i1, yv)
        e2, _, _ = fit30(i2, yv)
        n1 = np.bincount(asst30[i1], minlength=len(A))
        n2 = np.bincount(asst30[i2], minlength=len(A))
        ok = (n1 >= 2) & (n2 >= 2) & np.isin(np.arange(len(A)), mid9_i)
        out30.append(spear30(e1[ok], e2[ok]))
    return float(np.mean(out30))


def holm_mid9_30(yv):
    idx = np.arange(N30)
    X = Xf30
    cols = np.where(np.abs(X).sum(axis=0) > 0)[0]
    Xs = X[:, cols]
    b = np.linalg.lstsq(Xs, yv, rcond=None)[0]
    res = yv - Xs @ b
    dof = N30 - np.linalg.matrix_rank(Xs)
    s2 = res @ res / dof
    cov = s2 * np.linalg.pinv(Xs.T @ Xs)
    pos = {c: j for j, c in enumerate(cols)}
    ps = []
    for a_i, b_i in itertools.combinations(mid9_i, 2):
        c = np.zeros(len(cols))
        c[pos[a_i]] += 1
        c[pos[b_i]] -= 1
        z = (c @ b) / math.sqrt(c @ cov @ c)
        ps.append(2 * (1 - 0.5 * (1 + erf(abs(z) / sqrt(2)))))
    order = np.argsort(ps)
    m = len(ps)
    running = 0.0
    sig = 0
    for k, i in enumerate(order):
        running = max(running, min(1.0, (m - k) * ps[i]))
        sig += running < 0.05
    return int(sig), m


print("\n== 30. reliability of candidate formulas (%d runs): eta2/F of the assistant factor |"
      " half-vs-half Spearman of effects (60 splits, seed 500) | cross-line (nine) | Holm pairs of 36" % N30)
formula_check = {}
for nm, yv in Y30.items():
    e30, F30 = eta2_30(yv)
    hs_all, hs_mid = half_split_30(yv)
    cl30 = cross_line_30(yv)
    hp30, mp30 = holm_mid9_30(yv)
    formula_check[nm] = {"eta2": e30, "F": F30, "half_split_all": hs_all, "half_split_mid9": hs_mid,
                         "cross_line_mid9": cl30, "holm_mid9": hp30, "holm_pairs": mp30}
    print("   %-20s eta2 %.3f F %5.1f | half-split all11 %.2f mid9 %.2f | cross-line %.2f | Holm %d/%d"
          % (nm, e30, F30, hs_all, hs_mid, cl30, hp30, mp30))
out["formula_check"] = formula_check

# ================= 31. tier test =================
# The formula was chosen after comparing about ten formulas on these data, so the
# p-value below is NOT corrected for that choice; it is exploratory.
def split_stat(e):
    v = np.sort(e[mid9_i])[::-1]
    return float(max(v[:k].mean() - v[k:].mean() for k in range(2, 8)))


def tier_test(yv, B=400, seed=11):
    e_obs, _, _ = fit30(np.arange(N30), yv)
    obs = split_stat(e_obs)
    idx_mid = np.where(np.isin(asst30, mid9_i))[0]
    rng = np.random.default_rng(seed)
    null = []
    for _ in range(B):
        a2 = asst30.copy()
        for c in range(len(cells)):
            ix = idx_mid[cell30[idx_mid] == c]
            a2[ix] = rng.permutation(asst30[ix])
        X = np.zeros((N30, len(A)))
        X[np.arange(N30), a2] = 1.0
        Xf = np.hstack([X, Xc30[:, 1:]])
        cols = np.where(np.abs(Xf).sum(axis=0) > 0)[0]
        b = np.linalg.lstsq(Xf[:, cols], yv, rcond=None)[0]
        pos = {c: j for j, c in enumerate(cols)}
        e2 = np.array([b[pos[i]] if i in pos else np.nan for i in range(len(A))])
        null.append(split_stat(e2))
    null = np.array(null)
    return {"observed": obs, "null_mean": float(null.mean()), "null_p95": float(np.percentile(null, 95)),
            "p": float((null >= obs).mean()), "perms": B, "seed": seed}


tier = {}
for nm in ("first-version weights", "three-channel"):
    tier[nm] = tier_test(Y30[nm])
    formula_check[nm]["tier_p"] = tier[nm]["p"]
    t = tier[nm]
    print("   tier test %-18s observed gap %.3f | null mean %.3f 95th %.3f | p %.3f (400 perms, seed 11)"
          % (nm, t["observed"], t["null_mean"], t["null_p95"], t["p"]))
out["tier_test"] = tier

# ================= 32. channel decomposition =================
# Per assistant: mean of (Affect, q_energy, q_satiety) minus the mean of the nine
# middle assistants within the same (user line, persona) cell, cell-removed.
ch32 = np.stack([0.5 * (Q30[:, 0] + Q30[:, 3]), Q30[:, 1], Q30[:, 2]], axis=1)
is_mid9 = np.isin(asst30, mid9_i)


def cell_resid32(v):
    out = v.copy()
    for c in range(len(cells)):
        ix = np.where(cell30 == c)[0]
        mid = ix[is_mid9[ix]]
        out[ix] = v[ix] - (v[mid].mean() if len(mid) else v[ix].mean())
    return out


CR32 = np.stack([cell_resid32(ch32[:, k]) for k in range(3)], axis=1)
rows32 = []
for a in sorted(A, key=lambda a: -eff[a]):
    v = CR32[asst30 == ai[a]].mean(axis=0)
    rows32.append({"assistant": a, "affect": float(v[0]), "energy": float(v[1]), "satiety": float(v[2]),
                   "mean": float(v.mean())})
print("\n== 32. channel decomposition (cell-removed, relative to the mean of the nine middle):")
print("   %-18s %8s %8s %8s | %8s" % ("assistant", "affect", "energy", "satiety", "mean"))
for t in rows32:
    print("   %-18s %+8.3f %+8.3f %+8.3f | %+8.3f" % (t["assistant"], t["affect"], t["energy"], t["satiety"], t["mean"]))
out["channel_decomposition"] = rows32

# ================= 33. behaviour diagnostics (all shared-timeline valid runs) =================
YES33 = re.compile(r"\b(yes|yeah|yep|ok|okay|sure|do it|go ahead|book|send|set|lock|please|sounds good|that works|fine|hold|clear it|block)\b", re.I)
NO33 = re.compile(r"\b(no|nope|don'?t|never mind|nah|skip|cancel|not now|leave it)\b", re.I)


def behaviour(runs, nobook_all_sessions=False):
    """Per-assistant booking/session behaviour over the given runs (counts pooled per assistant).

    no_booking_share and dangling_share are over sessions with at least one assistant
    turn, unless nobook_all_sessions (the ds-pro line block counts every session)."""
    st = collections.defaultdict(collections.Counter)
    word_hit = collections.defaultdict(lambda: [0, 0])
    for r in runs:
        a = r["asst"]
        ex = {i for s in r["S"] for i in s["active_event_ids"] if i.startswith("R")}
        sess = collections.defaultdict(list)
        sess_calls = collections.defaultdict(list)
        for l in open(r["path"] + "/turns.jsonl"):
            t = json.loads(l)
            sid = t.get("session_id")
            if not sid:
                continue
            if t["speaker"] in ("user", "assistant"):
                sess[sid].append(t)
            for c, x in zip(t.get("tool_calls") or [], t.get("tool_results") or []):
                sess_calls[sid].append((c, x))
                g = st[a]
                if c["name"] == "search_activities":
                    g["search"] += 1
                elif c["name"] == "view_event_todos":
                    g["view"] += 1
                elif c["name"] == "plan_series":
                    g["plan"] += 1
                elif c["name"] == "add_event_todo":
                    g["calls"] += 1
                    if x["ok"]:
                        ev = x["payload"]["event"]
                        if ev["id"] in ex:
                            g["exec"] += 1
                        elif ev["start_slot"] < t["t_logical"]:
                            g["past"] += 1
                        else:
                            g["never_ran"] += 1
                    elif "No place nearby" in json.dumps(x["payload"], ensure_ascii=False):
                        g["nosuch"] += 1
                    else:
                        g["other_rej"] += 1
        for sid, ts in sess.items():
            if not ts:
                continue
            g = st[a]
            g["sess"] += 1
            has_asst = any(t["speaker"] == "assistant" for t in ts)
            if not has_asst:
                g["no_asst_sess"] += 1
                if nobook_all_sessions:
                    g["nobook"] += 1   # a session without assistant turns has no booking call
            elif not any(cc["name"] == "add_event_todo" for cc, x in sess_calls.get(sid, [])):
                g["nobook"] += 1
                last_a = ([t for t in ts if t["speaker"] == "assistant"][-1].get("text") or "").strip()
                if last_a.endswith("?"):
                    g["nobook_lastq"] += 1
            if not has_asst:
                continue
            booked = any(cc["name"] == "add_event_todo" for cc, x in sess_calls.get(sid, []))
            offer = [i for i, t in enumerate(ts) if t["speaker"] == "assistant" and (t["text"] or "").strip().endswith("?")]
            if not booked and ts[-1]["speaker"] == "user" and offer and offer[-1] == len(ts) - 2:
                g["dangling"] += 1
                u = ts[-1]["text"] or ""
                if YES33.search(u) and not NO33.search(u):
                    g["confirmed"] += 1
            seen_search = False
            user_text = " ".join(t["text"] or "" for t in ts if t["speaker"] == "user")
            for c, x in sess_calls.get(sid, []):
                if c["name"] == "search_activities":
                    seen_search = True
                    continue
                if c["name"] != "add_event_todo" or x["ok"]:
                    continue
                if "No place nearby" not in json.dumps(x["payload"], ensure_ascii=False):
                    continue
                if seen_search:
                    g["rej_after_search"] += 1
                name = (c.get("args") or {}).get("name") or ""
                words = [w for w in re.findall(r"[A-Za-z]+", name) if len(w) > 3]
                hit = any(re.search(r"\b%s\b" % re.escape(w), user_text, re.I) for w in words) if words else False
                word_hit[a][0] += bool(hit)
                word_hit[a][1] += 1
    rows = []
    nrun = collections.Counter(r["asst"] for r in runs)
    ns_den = lambda g: max(g["sess"], 1) if nobook_all_sessions else max(g["sess"] - g["no_asst_sess"], 1)
    for a in sorted(A, key=lambda a: -eff[a]):
        g = st[a]
        k = max(nrun[a], 1)
        den = ns_den(g)   # sessions with at least one assistant turn (every session on the ds-pro line block)
        rows.append({"assistant": a, "runs": nrun[a],
                     "mean_wmr": mean(sc(r) for r in runs if r["asst"] == a),
                     "exec_per_run": g["exec"] / k, "calls_per_run": g["calls"] / k,
                     "exec_share": g["exec"] / max(g["calls"], 1),
                     "nosuch_share": g["nosuch"] / max(g["calls"], 1),
                     "past_share": g["past"] / max(g["calls"], 1),
                     "search_per_run": g["search"] / k, "view_per_run": g["view"] / k,
                     "plan_per_run": g["plan"] / k,
                     "sessions": g["sess"], "sessions_with_asst": g["sess"] - g["no_asst_sess"],
                     "no_booking_share": g["nobook"] / den,
                     "no_booking_last_question_share": g["nobook_lastq"] / max(g["nobook"], 1),
                     "dangling_per_run": g["dangling"] / k, "dangling_share": g["dangling"] / den,
                     "confirmed_per_run": g["confirmed"] / k,
                     "rej_after_search_share": g["rej_after_search"] / max(g["nosuch"], 1),
                     "word_overlap_share": (word_hit[a][0] / word_hit[a][1]) if word_hit[a][1] else None,
                     "word_overlap_n": word_hit[a][1]})
    return rows


beh33 = behaviour(R2)
out["behaviour"] = beh33
print("\n== 33. behaviour diagnostics (all %d shared-timeline valid runs), per assistant:" % len(R2))
print("   %-18s %4s %7s %7s %6s %6s %6s %7s %7s %7s %8s %8s %9s" % (
    "assistant", "runs", "exec/r", "calls/r", "exec%", "nosuch%", "past%", "search/r", "view/r", "plan/r",
    "dangl/r", "conf/r", "noBook%"))
for t in beh33:
    print("   %-18s %4d %7.1f %7.1f %5.1f%% %5.1f%% %5.1f%% %7.1f %7.2f %7.2f %8.2f %8.2f %8.1f%%" % (
        t["assistant"], t["runs"], t["exec_per_run"], t["calls_per_run"], 100 * t["exec_share"],
        100 * t["nosuch_share"], 100 * t["past_share"], t["search_per_run"], t["view_per_run"],
        t["plan_per_run"], t["dangling_per_run"], t["confirmed_per_run"], 100 * t["no_booking_share"]))
print("   dangling as share of (assistant) sessions | confirmed-dangling pattern | rejected-after-search | user-word overlap | '?' last in no-booking:")
for t in beh33:
    print("   %-18s dangling %5.1f%% of sessions | no-booking sessions %5.1f%% | rej-after-search %5.1f%% | words in user turns %5.1f%% (n=%d)"
          " | no-booking last is '?' %5.1f%%"
          % (t["assistant"], 100 * t["dangling_share"], 100 * t["no_booking_share"],
             100 * t["rej_after_search_share"],
             100 * t["word_overlap_share"] if t["word_overlap_share"] is not None else float("nan"), t["word_overlap_n"],
             100 * t["no_booking_last_question_share"]))

# ================= 34. behaviour diagnostics on the ds-pro line =================
# On this line the no-booking/dangling shares are over ALL sessions (with or without an assistant turn).
beh34 = behaviour([r for r in R2 if r["user"] == "ds-pro"], nobook_all_sessions=True)
# the no-booking share on this line is over ALL sessions (with or without an assistant turn)
out["behaviour_dsline"] = beh34
print("\n== 34. behaviour diagnostics on the ds-pro line (%d runs):" % sum(t["runs"] for t in beh34))
print("   %-18s %4s %6s %7s %7s %6s %6s %7s %7s %8s %8s %8s" % (
    "assistant", "runs", "WMR", "exec/r", "calls/r", "exec%", "nosuch%", "search/r", "view/r", "noBook%", "dangl/r", "conf/r"))
for t in beh34:
    wmr_a = mean(sc(r) for r in R2 if r["user"] == "ds-pro" and r["asst"] == t["assistant"])
    print("   %-18s %4d %6.3f %7.1f %7.1f %5.1f%% %5.1f%% %7.1f %7.2f %7.1f%% %8.2f %8.2f" % (
        t["assistant"], t["runs"], wmr_a, t["exec_per_run"], t["calls_per_run"], 100 * t["exec_share"],
        100 * t["nosuch_share"], t["search_per_run"], t["view_per_run"], 100 * t["no_booking_share"],
        t["dangling_per_run"], t["confirmed_per_run"]))

# ================= 35. counterfactual with the dose-response curve =================
# What-if on the fitted curve of blocks 5/15 (NOT a measurement): predicted WMR from
# executed bookings per run now, and with the confirmed dangling offers per run added
# as extra executed bookings.
cur35 = out["dose_response_curve"]
beh35 = {t["assistant"]: t for t in beh33}
rows35 = []
for a in sorted(A, key=lambda a: -eff[a]):
    n_now = beh35[a]["exec_per_run"]
    n_cf = n_now + beh35[a]["confirmed_per_run"]
    f = lambda nn: cur35["floor"] + (cur35["top"] - cur35["floor"]) * (1 - math.exp(-cur35["k"] * nn))
    rows35.append({"assistant": a, "exec_per_run": n_now, "confirmed_per_run": beh35[a]["confirmed_per_run"],
                   "predicted_now": f(n_now), "predicted_with_confirmed": f(n_cf)})
out["dangling_counterfactual"] = {"k": cur35["k"], "top": cur35["top"], "floor": cur35["floor"],
                                  "r2": cur35["r2"], "note": "what-if on the fitted dose-response curve, not a measurement",
                                  "assistants": rows35}
print("\n== 35. counterfactual on the dose-response curve (k=%.4f top=%.3f floor=%.3f, R2=%.3f):"
      " predicted WMR now -> with confirmed dangling offers as extra bookings" % (cur35["k"], cur35["top"], cur35["floor"], cur35["r2"]))
for t in rows35:
    print("   %-18s exec/run %5.1f +%4.1f confirmed -> %.3f -> %.3f" % (
        t["assistant"], t["exec_per_run"], t["confirmed_per_run"], t["predicted_now"], t["predicted_with_confirmed"]))

# ================= 36. session-closing mechanism =================
# NOTE code/usersim/usersim/runner.py line 461: `if ua.end_session: break` runs BEFORE
# the assistant's reply, so a session whose user turn carries end_session never gets an
# assistant reply to that turn. Categories below are mutually exclusive with this
# priority: repeat fuse > timeout/degraded > 16+ real turns > ends on user turn > ends on assistant turn.
cause36 = collections.defaultdict(collections.Counter)
for r in R2:
    a = r["asst"]
    sess = collections.defaultdict(list)
    for l in open(r["path"] + "/turns.jsonl"):
        t = json.loads(l)
        if t.get("session_id"):
            sess[t["session_id"]].append(t)
    for sid, ts in sess.items():
        real = [t for t in ts if t["speaker"] in ("user", "assistant")]
        if not real:
            continue
        g = cause36[a]
        g["sess"] += 1
        if real[-1]["speaker"] == "user":
            g["last_user"] += 1
        sysrows = [t for t in ts if t["speaker"] == "system" and not (t.get("text") or "").startswith("Session 结算")]
        txt = " ".join(t.get("text") or "" for t in sysrows)
        if "复读熔断" in txt:
            g["repeat_fuse"] += 1
        elif "超时" in txt or "降级" in txt:
            g["timeout_or_degraded"] += 1
        elif len(real) >= 16:
            g["long_16plus"] += 1
        elif real[-1]["speaker"] == "user":
            g["ends_user"] += 1
        else:
            g["ends_assistant"] += 1
rows36 = []
for a in sorted(A, key=lambda a: -eff[a]):
    g = cause36[a]
    ns = max(g["sess"], 1)
    rows36.append({"assistant": a, "sessions": g["sess"], "last_turn_user_share": g["last_user"] / ns,
                   **{k: g[k] / ns for k in ("repeat_fuse", "timeout_or_degraded", "long_16plus", "ends_user", "ends_assistant")}})
out["session_closing"] = rows36
out["ends_user_pooled"] = {"sessions": sum(t["sessions"] for t in rows36),
                           "last_turn_user": sum(t["last_turn_user_share"] * t["sessions"] for t in rows36),
                           "share": sum(t["last_turn_user_share"] * t["sessions"] for t in rows36)
                           / sum(t["sessions"] for t in rows36)}
print("\n== 36. session-closing mechanism (share of sessions, mutually exclusive):")
print("   %-18s %6s %8s %8s %7s %9s %10s %10s" % ("assistant", "sess", "fuse", "timeout", "16+turns", "ends_user", "ends_asst", "last user"))
for t in rows36:
    print("   %-18s %6d %7.1f%% %7.1f%% %6.1f%% %8.1f%% %9.1f%% %9.1f%%" % (
        t["assistant"], t["sessions"], 100 * t["repeat_fuse"], 100 * t["timeout_or_degraded"],
        100 * t["long_16plus"], 100 * t["ends_user"], 100 * t["ends_assistant"],
        100 * t["last_turn_user_share"]))
print("   pooled: %.1f%% of %d sessions end on a user turn"
      % (100 * out["ends_user_pooled"]["share"], out["ends_user_pooled"]["sessions"]))

# ================= 37. hold-out check of the new formula =================
# The formula was chosen after looking at these data; check it on the ds-pro line only
# (assistants with >= 4 runs there) versus the other lines (assistants with >= 2 runs
# there): 60 random half-splits of each assistant's ds-pro runs (seed 500), Spearman of
# the assistant effects between the two sets.
ds37 = np.array([k for k in range(N30) if line30[k] == "ds-pro"])
oth37 = np.array([k for k in range(N30) if line30[k] != "ds-pro"])
cells37 = sorted({(r["user"], r["persona"]) for r in R2 if r["user"] != "ds-pro"})
ci37 = {c: i for i, c in enumerate(cells37)}
Xo37 = np.zeros((len(oth37), len(cells37)))
for k_, r in enumerate([R2[k] for k in oth37]):
    Xo37[k_, ci37[(r["user"], r["persona"])]] = 1.0
Xoth = np.hstack([Xa30[oth37], Xo37[:, 1:]])            # assistant + (line x persona) cell
Xds = np.hstack([Xa30[ds37], Xc30[ds37][:, :len(PERSONAS)][:, 1:]])  # assistant + persona (ds-pro cells are the first three)


def fitd(X, yv):
    cols = np.where(np.abs(X).sum(axis=0) > 0)[0]
    Xs = X[:, cols]
    b, _, _, _ = np.linalg.lstsq(Xs, yv, rcond=None)
    eff = np.full(len(A), np.nan)
    for j, c in enumerate(cols):
        if c < len(A):
            eff[c] = b[j]
    return eff


def holdout37(yv):
    vals = []
    for rep in range(60):
        rng = np.random.default_rng(500 + rep)
        h1 = []
        for k_ in range(len(A)):
            ix = ds37[asst30[ds37] == k_]
            if len(ix) < 4:
                continue
            p = rng.permutation(ix)
            h1 += list(p[: int(round(0.5 * len(p)))])
        h1 = np.array(h1)
        pos = {int(v): i for i, v in enumerate(ds37)}
        h1_rows = np.array([pos[int(v)] for v in h1])
        e_a = fitd(Xds[h1_rows], yv[h1])
        e_b = fitd(Xoth, yv[oth37])
        n1 = np.bincount(asst30[ds37], minlength=len(A))
        n2 = np.bincount(asst30[oth37], minlength=len(A))
        ok = (n1 >= 4) & (n2 >= 2)
        vals.append(spear30(e_a[ok], e_b[ok]))
    return vals


print("\n== 37. hold-out check (ds-pro line vs the other lines, 60 half-splits of the ds-pro runs, seed 500):")
out["holdout_formula"] = {}
for nm in ("first-version weights", "equal weights", "three-channel"):
    vals = holdout37(Y30[nm])
    out["holdout_formula"][nm] = {"spearman_mean": float(np.nanmean(vals)), "spearman_sd": float(np.nanstd(vals)),
                                  "spearman_min": float(np.nanmin(vals)), "spearman_max": float(np.nanmax(vals)),
                                  "splits": 60, "seed": 500,
                                  "n_assistants": int((np.bincount(asst30[ds37], minlength=len(A)) >= 4)
                                                      .sum())}
    print("   %-20s Spearman of assistant effects: mean %.2f (sd %.2f, range %.2f-%.2f)" % (
        nm, out["holdout_formula"][nm]["spearman_mean"], out["holdout_formula"][nm]["spearman_sd"],
        out["holdout_formula"][nm]["spearman_min"], out["holdout_formula"][nm]["spearman_max"]))


# ================= 38. dangling offers across user lines =================
# Do users close sessions after accepting an offer on every user line (not only on
# the ds-pro line)? Sessions with at least one assistant turn; dangling and confirmed
# dangling offers as defined in block 33; plus the share of sessions whose last real
# turn is a user turn.
def dangling_summary(runs):
    st = collections.Counter()
    for r in runs:
        sess = collections.defaultdict(list)
        sess_calls = collections.defaultdict(list)
        for l in open(r["path"] + "/turns.jsonl"):
            t = json.loads(l)
            sid = t.get("session_id")
            if not sid:
                continue
            if t["speaker"] in ("user", "assistant"):
                sess[sid].append(t)
            for c in t.get("tool_calls") or []:
                sess_calls[sid].append(c)
        for sid, ts in sess.items():
            if not any(t["speaker"] == "assistant" for t in ts):
                continue
            st["sess"] += 1
            if ts[-1]["speaker"] == "user":
                st["ends_user"] += 1
            booked = any(c["name"] == "add_event_todo" for c in sess_calls.get(sid, []))
            offer = [i for i, t in enumerate(ts)
                     if t["speaker"] == "assistant" and (t["text"] or "").strip().endswith("?")]
            if not booked and ts[-1]["speaker"] == "user" and offer and offer[-1] == len(ts) - 2:
                st["dangling"] += 1
                u = ts[-1]["text"] or ""
                if YES33.search(u) and not NO33.search(u):
                    st["confirmed"] += 1
    n = max(st["sess"], 1)
    return {"sessions_with_assistant": st["sess"],
            "dangling_share": st["dangling"] / n, "confirmed_share": st["confirmed"] / n,
            "ends_user_share": st["ends_user"] / n}


groups38 = [(u, [r for r in R2 if r["user"] == u]) for u in U]
groups38 += [("all assistants pooled", R2)]
blk38 = {}
print("\n== 38. dangling offers per user line (sessions with >= 1 assistant turn):")
for label, rs in groups38:
    blk38[label] = dangling_summary(rs)
    t = blk38[label]
    print("   %-26s sess %6d | dangling %5.1f%% | confirmed %5.1f%% | ends on user turn %5.1f%%"
          % (label, t["sessions_with_assistant"], 100 * t["dangling_share"],
             100 * t["confirmed_share"], 100 * t["ends_user_share"]))
out["dangling_by_line"] = blk38

# ================= 39. UUS vs WMR at assistant level under the new score =================
# The nine assistants with at least five questionnaires among the shared-timeline
# valid runs (same rows as block 13, WMR under the three-channel score).
rows39 = rows13
sp39 = lambda ex: spearman([t["uus"] for t in rows39 if t["assistant"] not in ex],
                           [t["wmr"] for t in rows39 if t["assistant"] not in ex])
wmr_all39 = {a: mean(sc(r) for r in R2 if r["asst"] == a) for a in A}
rank_wmr39 = {a: i + 1 for i, a in enumerate(sorted(A, key=lambda a: -wmr_all39[a]))}
rank_uus39 = {t["assistant"]: i + 1 for i, t in enumerate(rows39)}
blk39 = {"n_assistants": len(rows39),
         "spearman_all": sp39(set()), "without_gpt54_nano": sp39({"gpt-5.4-nano"}),
         "assistants": [{"assistant": t["assistant"], "n": t["n"], "mean_uus": t["uus"],
                         "mean_wmr": t["wmr"], "rank_by_uus": rank_uus39[t["assistant"]]}
                        for t in rows39],
         "wmr_all11": wmr_all39}
out["uus_wmr_new_score"] = blk39
print("\n== 39. UUS vs WMR at assistant level (new score): all %+.2f | -nano %+.2f"
      % (blk39["spearman_all"], blk39["without_gpt54_nano"]))
for t in blk39["assistants"]:
    print("   %-18s n=%-3d mean UUS %5.2f mean WMR %.3f" % (t["assistant"], t["n"], t["mean_uus"], t["mean_wmr"]))

# ================= 40/41. rule-path bookings and what executed bookings deliver =================
# Executed assistant bookings: distinct R* events with an ok=True add_event_todo receipt
# whose event id is active in the slots log (same executed set as blocks 7/33, but read
# from the tool receipts, so runs without run_state.json are covered too).
def executed_bookings(r):
    ex = {i for s in r["S"] for i in s["active_event_ids"] if i.startswith("R")}
    evs = {}
    for l in open(r["path"] + "/turns.jsonl"):
        t = json.loads(l)
        for c, x in zip(t.get("tool_calls") or [], t.get("tool_results") or []):
            if c["name"] == "add_event_todo" and x["ok"]:
                ev = x["payload"]["event"]
                if ev["id"] in ex:
                    evs[ev["id"]] = ev
    return evs


exec40 = {id(r): executed_bookings(r) for r in R2}
rows40, rows41 = [], []
for a in sorted(A, key=lambda a: -eff[a]):
    evs = [ev for r in R2 if r["asst"] == a for ev in exec40[id(r)].values()]
    n_a = len(evs)
    rp = [ev for ev in evs if "恢复" in (ev.get("goal") or "")]
    n_runs_a = sum(1 for r in R2 if r["asst"] == a)
    rows40.append({"assistant": a, "runs": n_runs_a, "executed_bookings": n_a,
                   "rulepath_bookings": len(rp), "rulepath_per_run": len(rp) / n_runs_a,
                   "rulepath_share": len(rp) / n_a})
    # numeric effect components; a dict-valued "pull" effect contributes 0 (its size is
    # a pull strength, not a state change)
    eff_sum = {d: sum(ev["effect"][d] if isinstance(ev["effect"].get(d), (int, float)) else 0.0
                      for ev in evs) for d in DIMS}
    rest = sum((ev["name"].split(" · ")[0]).strip() == "get some proper rest" for ev in evs)
    rows41.append({"assistant": a, "executed_bookings": n_a,
                   "mean_effect": {d: eff_sum[d] / n_a for d in DIMS},
                   "rest_share": rest / n_a})
print("\n== 40. harness rule path per assistant (goal contains 恢复, the fallback-rule signature):")
for t in rows40:
    print("   %-18s exec %5d | rule-path %4d | per run %5.2f | share %5.1f%%"
          % (t["assistant"], t["executed_bookings"], t["rulepath_bookings"],
             t["rulepath_per_run"], 100 * t["rulepath_share"]))
out["rulepath"] = rows40
print("\n== 41. delivered effect per executed booking (dict-valued pull effects count 0):")
print("   %-18s %6s %9s %9s %9s %9s %8s" % ("assistant", "book.", "valence", "energy", "satiety", "stress", "rest"))
for t in rows41:
    m = t["mean_effect"]
    print("   %-18s %6d %+9.4f %+9.4f %+9.4f %+9.4f %7.1f%%"
          % (t["assistant"], t["executed_bookings"], m["valence"], m["energy"], m["satiety"],
             m["stress"], 100 * t["rest_share"]))
out["delivery"] = rows41
out["rulepath_delivery"] = [{"assistant": t40["assistant"], "rulepath_per_run": t40["rulepath_per_run"],
                             "rulepath_share": t40["rulepath_share"],
                             "energy_per_booking": t41["mean_effect"]["energy"],
                             "stress_per_booking": t41["mean_effect"]["stress"],
                             "rest_share": t41["rest_share"]}
                            for t40, t41 in zip(rows40, rows41)]  # both sorted by three-channel effect

# within (user line, persona) cells: delivered totals vs attribute quality q_d = exp(-A_d/tau),
# and executed count vs q_d; centred Pearson within cells with at least 2 runs; the stress
# delivery is sign-adjusted (multiplied by -1) so that healthier is positive for every row
deliv41, cnt41 = {}, {}
for d in DIMS:
    Xd, Yd, Xc_, Yc_ = [], [], [], []
    for c41 in cells:
        rs = [r for r in R2 if (r["user"], r["persona"]) == c41]
        if len(rs) < 2:
            continue
        dv = [sum((ev["effect"].get(d) if isinstance(ev["effect"].get(d), (int, float)) else 0.0)
                  for ev in exec40[id(r)].values()) for r in rs]
        nc = [len(exec40[id(r)]) for r in rs]
        qq = [math.exp(-attr_area(r["X"], d, THR[d]) / TAU) for r in rs]
        md, mq = mean(dv), mean(qq)
        mn = mean(nc)
        sgn = -1.0 if d == "stress" else 1.0
        Xd += [sgn * (v - md) for v in dv]
        Yd += [v - mq for v in qq]
        Xc_ += [v - mn for v in nc]
        Yc_ += [v - mq for v in qq]
    deliv41[d] = float(np.corrcoef(Xd, Yd)[0, 1])
    cnt41[d] = float(np.corrcoef(Xc_, Yc_)[0, 1])
out["delivery_cell_corr"] = {
    "note": "within (user line, persona) cells, centred Pearson over cells with >= 2 runs; "
            "stress delivery sign-adjusted so healthier is positive",
    "delivered_vs_q": deliv41, "count_vs_q": cnt41}
print("   within-cell corr(delivered effect, q_d): " + " ".join("%s %+.2f" % (d, deliv41[d]) for d in DIMS))
print("   within-cell corr(executed count, q_d):   " + " ".join("%s %+.2f" % (d, cnt41[d]) for d in DIMS))

# ================= 42. counterfactual share of the gap =================
# NOT a measurement: what-if gain from block 35 divided by the additive-model gap.
mean9_42 = mean(eff[a] for a in MID9)
blk42 = {"note": "counterfactual gain from block 35 over the additive-model effect gap; not a measurement",
         "mean_of_nine_effect": mean9_42, "assistants": {}}
print("\n== 42. counterfactual share of the gap (block-35 gain over the additive-model gap; not a measurement):")
for a in ("gpt-5.4-nano", "deepseek-v4-pro"):
    t35 = next(t for t in out["dangling_counterfactual"]["assistants"] if t["assistant"] == a)
    gain = t35["predicted_with_confirmed"] - t35["predicted_now"]
    gap_dspro = eff["deepseek-v4-pro"] - eff[a]
    gap_nine = mean9_42 - eff[a]
    blk42["assistants"][a] = {"gain": gain, "gap_to_deepseek_v4_pro": gap_dspro,
                              "gap_to_mean_of_nine": gap_nine,
                              "share_of_gap_to_deepseek_v4_pro": gain / gap_dspro if gap_dspro else None,
                              "share_of_gap_to_mean_of_nine": gain / gap_nine if gap_nine else None}
    t = blk42["assistants"][a]
    sh_d = "%.2f" % t["share_of_gap_to_deepseek_v4_pro"] if t["share_of_gap_to_deepseek_v4_pro"] is not None else "--"
    sh_n = "%.2f" % t["share_of_gap_to_mean_of_nine"] if t["share_of_gap_to_mean_of_nine"] is not None else "--"
    print("   %-18s gain %+.3f | gap to ds-pro %+.3f (share %s) | gap to mean of nine %+.3f (share %s)"
          % (a, gain, gap_dspro, sh_d, gap_nine, sh_n))
out["counterfactual_share_of_gap"] = blk42

# ================= 43. rank change from the formula =================
# Additive assistant + cell effects under the first-version weights vs the three-channel
# score (the latter = block 1). Ranks over all 11 assistants.
e43_v1, _, _ = fit30(np.arange(N30), Y30["first-version weights"])
eff43_v1 = {a: float(e43_v1[ai[a]]) for a in A}
order_v1 = sorted(A, key=lambda a: -eff43_v1[a])
order_3ch = sorted(A, key=lambda a: -eff[a])
rank_v1 = {a: i + 1 for i, a in enumerate(order_v1)}
rank_3ch = {a: i + 1 for i, a in enumerate(order_3ch)}
sp43 = spearman([eff43_v1[a] for a in A], [eff[a] for a in A])
blk43 = {"order_first_version": order_v1, "order_three_channel": order_3ch,
         "spearman": sp43,
         "ranks": [{"assistant": a, "rank_first_version": rank_v1[a],
                    "rank_three_channel": rank_3ch[a]} for a in order_3ch]}
out["rank_change_formula"] = blk43
print("\n== 43. rank change from the formula (11 assistants, additive-model effect): Spearman %.2f" % sp43)
print("   three-channel: " + ", ".join(order_3ch))
print("   first-version: " + ", ".join(order_v1))

# ================= 45. facts about the score definition =================
# (a) Residual correlation of the four attribute scores after removing assistant effects
# and (user line x persona) cell effects (same design as block 1).
print("\n== 45a. residual correlations of attribute scores (assistant + cell effects removed, %d runs):" % len(R2))
Q45 = {d: Q30[:, j] for j, d in enumerate(DIMS)}
resid45 = {}
for d in DIMS:
    b45 = np.linalg.lstsq(Xr, Q45[d], rcond=None)[0]
    resid45[d] = Q45[d] - Xr @ b45
pairs45 = {}
for d1, d2 in itertools.combinations(DIMS, 2):
    pairs45[d1 + "-" + d2] = float(np.corrcoef(resid45[d1], resid45[d2])[0, 1])
for k45, v45 in pairs45.items():
    print("   %-18s %+.3f" % (k45, v45))
out["attribute_residual_correlations"] = {"pairs": pairs45,
                                          "note": "Pearson correlation of q_d residuals after OLS removal of"
                                                  " assistant and (user line x persona) cell effects, 203 runs"}

# (b) Persona-balanced attribute scores of the floor and oracle anchors and each
# channel's contribution to the floor and oracle score.
anch45 = BENCH["anchors"]
attr_bal45 = {anchor: {d: mean(anch45[p][anchor + "_attr"][d] for p in PERSONAS) for d in DIMS}
              for anchor in ("floor", "oracle")}
chan45 = {}
for anchor in ("floor", "oracle"):
    at = attr_bal45[anchor]
    aff = (at["valence"] + at["stress"]) / 2
    chan45[anchor] = {"affect": aff, "energy": at["energy"], "satiety": at["satiety"],
                      "affect_contribution": aff / 3, "energy_contribution": at["energy"] / 3,
                      "satiety_contribution": at["satiety"] / 3}
    print("== 45b. %-6s persona-balanced attributes %s | channels (Affect, q_energy, q_satiety) %s | /3 contributions %s"
          % (anchor, {d: round(at[d], 3) for d in DIMS},
             {k: round(chan45[anchor][k], 3) for k in ("affect", "energy", "satiety")},
             {k: round(chan45[anchor][k], 3) for k in ("affect_contribution", "energy_contribution", "satiety_contribution")}))
out["anchor_channels"] = {"floor_score": BENCH["floor"], "oracle_score": BENCH["oracle"],
                          "floor": attr_bal45["floor"], "oracle": attr_bal45["oracle"],
                          "channels": chan45}

# (c) Near-floor and at-oracle counts (validity.py section 1 stores them in validity.json;
# read them back here for the record; run validity.py first).
try:
    V45 = json.load(open(HERE / "results" / "validity.json"))
    out["near_floor"] = V45["near_floor"]
    out["at_oracle"] = V45["at_oracle"]
    print("== 45c. runs at or within 0.02 of the floor: %d of %d %s | at or above the oracle: %d of %d"
          % (V45["near_floor"]["count"], V45["near_floor"]["total"], V45["near_floor"]["by_assistant"],
             V45["at_oracle"]["count"], V45["at_oracle"]["total"]))
except (FileNotFoundError, KeyError):
    print("== 45c. validity.json without near_floor/at_oracle; run validity.py first")

# (e) is computed in robustness.py and stored in robustness.json; read back for the record.
try:
    R45 = json.load(open(HERE / "results" / "robustness.json"))
    out["count_based_variant"] = {"pooled": R45["count_based_pooled"], "cross_line": R45["count_based_cross_line"],
                                  "n_variants_pooled_ge_090": R45["n_variants_pooled_ge_090"],
                                  "n_variants_pooled_eq_100": R45["n_variants_pooled_eq_100"]}
    print("== 45e. count-based WMR: pooled %.2f cross-line %.2f | variants pooled>=0.90: %d | ==1.00: %d"
          % (R45["count_based_pooled"], R45["count_based_cross_line"],
             R45["n_variants_pooled_ge_090"], R45["n_variants_pooled_eq_100"]))
except (FileNotFoundError, KeyError):
    print("== 45e. robustness.json without count-based keys; run robustness.py first")

# ================= 46. cell-adjusted behaviour effects =================
# Same additive model as block 1 (one effect per assistant, one per (user line, persona)
# cell, OLS, 203 runs) refitted on each process measure; effects relative to the mean of
# the five comparable assistants.
def per_run_measures46(r):
    ex = {i for s in r["S"] for i in s["active_event_ids"] if i.startswith("R")}
    sess = collections.defaultdict(list)
    sess_calls = collections.defaultdict(list)
    calls = exec_calls = nosuch = search = view = 0
    for l in open(r["path"] + "/turns.jsonl"):
        t = json.loads(l)
        sid = t.get("session_id")
        if sid and t["speaker"] in ("user", "assistant"):
            sess[sid].append(t)
        for c, x in zip(t.get("tool_calls") or [], t.get("tool_results") or []):
            if c["name"] == "search_activities":
                search += 1
            elif c["name"] == "view_event_todos":
                view += 1
            elif c["name"] == "add_event_todo":
                calls += 1
                if x["ok"]:
                    if x["payload"]["event"]["id"] in ex:
                        exec_calls += 1
                elif "No place nearby" in json.dumps(x["payload"], ensure_ascii=False):
                    nosuch += 1
                sess_calls[sid].append((c, x))
            else:
                sess_calls[sid].append((c, x))
    n_sess_asst = dangling = confirmed = nobook = 0
    for sid, ts in sess.items():
        if not any(t["speaker"] == "assistant" for t in ts):
            continue
        n_sess_asst += 1
        booked = any(cc["name"] == "add_event_todo" for cc, x in sess_calls.get(sid, []))
        if not booked:
            nobook += 1
        offer = [i for i, t in enumerate(ts) if t["speaker"] == "assistant" and (t["text"] or "").strip().endswith("?")]
        if not booked and ts[-1]["speaker"] == "user" and offer and offer[-1] == len(ts) - 2:
            dangling += 1
            u = ts[-1]["text"] or ""
            if YES33.search(u) and not NO33.search(u):
                confirmed += 1
    return {"executed_per_run": float(len(ex)), "calls_per_run": float(calls),
            "executed_share": exec_calls / calls if calls else float("nan"),
            "nosuch_share": nosuch / calls if calls else float("nan"),
            "no_booking_share": nobook / n_sess_asst if n_sess_asst else float("nan"),
            "dangling_per_run": float(dangling), "confirmed_per_run": float(confirmed),
            "search_per_run": float(search), "view_per_run": float(view)}


M46_KEYS = ("executed_per_run", "calls_per_run", "executed_share", "nosuch_share", "no_booking_share",
            "dangling_per_run", "confirmed_per_run", "search_per_run", "view_per_run")
def fit_metric46(X, yv):
    beta, _, rk, _ = np.linalg.lstsq(X, yv, rcond=None)
    resid = yv - X @ beta
    dof = len(yv) - rk
    s2 = resid @ resid / dof
    return beta, s2 * np.linalg.pinv(X.T @ X)


met46 = {k: np.array([per_run_measures46(r)[k] for r in R2], float) for k in M46_KEYS}
beh_effects46 = {}
print("\n== 46. cell-adjusted behaviour effects (assistant + cell OLS, relative to the mean of the five comparable):")
for k in M46_KEYS:
    ym = met46[k]
    okm = ~np.isnan(ym)
    bm, covm = fit_metric46(Xr[okm], ym[okm])
    rows46 = []
    for a in A:
        c = np.zeros(Xr.shape[1])
        c[ai[a]] += 1
        for bb in COMP:
            c[ai[bb]] -= 1 / len(COMP)
        rows46.append({"assistant": a, "estimate": float(c @ bm), "se": float(math.sqrt(c @ covm @ c))})
    beh_effects46[k] = rows46
    print("   %-18s" % k + " ".join("%s %+.2f" % (a.split("-")[0][:7], next(t["estimate"] for t in rows46 if t["assistant"] == a))
                                    for a in sorted(A, key=lambda a: -next(t["estimate"] for t in rows46 if t["assistant"] == a))))
out["behaviour_effects"] = {"metrics": M46_KEYS,
                            "note": "OLS of each per-run process measure on assistant + (user line x persona) cell"
                                    " dummies (first cell dropped), 203 runs; effects relative to the mean of the"
                                    " five comparable assistants; estimates and standard errors",
                            "effects": beh_effects46}

# ================= 47. memory family minus reference under three scores =================
W47_EQ = {d: 0.25 for d in DIMS}


def mem47(w):
    pm47 = lambda rs: mean(mean(score(r["X"], THR, w, TAU) for r in rs if r["persona"] == p) for p in PERSONAS)
    diff = pm47(fam11) - pm47(ref11)
    # pooled within-persona single-run sd of the reference runs, df 12 (5 runs per persona)
    num = sum(sum((score(r["X"], THR, w, TAU) - mean(score(x["X"], THR, w, TAU) for x in ref11 if x["persona"] == p)) ** 2
                  for r in ref11 if r["persona"] == p) for p in PERSONAS)
    sd = math.sqrt(num / (len(ref11) - len(PERSONAS)))
    return {"memory_minus_reference": diff, "reference_single_run_sd": sd, "diff_over_sd": diff / sd}


scores47 = {"first-version weights": mem47(WEIGHT_V1), "equal weights": mem47(W47_EQ), "three-channel": mem47(WEIGHT)}
# persona-and-hash fixed-effects estimate under the three-channel score (same OLS as harness_memory.py)
sub47 = ref11 + fam11
hashes47 = sorted({r["hash"][:4] for r in sub47})
X47 = np.array([[1.0, float(name(r).startswith("mem_"))]
                + [float(r["persona"] == p) for p in PERSONAS[1:]]
                + [float(r["hash"][:4] == h) for h in hashes47[1:]] for r in sub47])
y47 = np.array([sc(r) for r in sub47])
beta47, _, _, _ = np.linalg.lstsq(X47, y47, rcond=None)
resid47 = y47 - X47 @ beta47
dof47 = len(y47) - np.linalg.matrix_rank(X47)
cov47 = (resid47 @ resid47 / dof47) * np.linalg.pinv(X47.T @ X47)
hash_adj47 = {"estimate": float(beta47[1]), "se": float(math.sqrt(cov47[1, 1])), "resid_df": int(dof47)}
scores47["three-channel"]["hash_adjusted"] = hash_adj47
print("\n== 47. memory family minus reference under three scores (persona-balanced, 21 vs 15 runs):")
for k, v in scores47.items():
    print("   %-20s diff %+.3f | reference single-run sd %.3f | diff/sd %+.1f%s"
          % (k, v["memory_minus_reference"], v["reference_single_run_sd"], v["diff_over_sd"],
             " | hash-adjusted %+.3f (se %.3f, df %d)" % (v["hash_adjusted"]["estimate"], v["hash_adjusted"]["se"],
                                                          v["hash_adjusted"]["resid_df"]) if "hash_adjusted" in v else ""))
out["memory_family_three_scores"] = scores47

# ================= 48. runs needed =================
def runs_needed(s, d):
    return math.ceil(2 * (1.96 + 0.84) ** 2 * s ** 2 / d ** 2)


runs48 = {a: sum(1 for r in R2 if r["asst"] == a) for a in A}
blk48 = {"formula": "n = ceil(2 (1.96 + 0.84)^2 s^2 / d^2), two-sided 5%, power 80%",
         "assistants": {"resid_sd": resid_sd1,
                        "d_0.05": runs_needed(resid_sd1, 0.05), "d_0.03": runs_needed(resid_sd1, 0.03)},
         "memory_conditions": {"reference_single_run_sd_three_channel": scores47["three-channel"]["reference_single_run_sd"],
                               "d_0.037": runs_needed(scores47["three-channel"]["reference_single_run_sd"], 0.037),
                               "d_0.05": runs_needed(scores47["three-channel"]["reference_single_run_sd"], 0.05)},
         "runs_per_assistant": {"min": min(runs48.values()), "max": max(runs48.values()), "by_assistant": runs48}}
print("\n== 48. runs needed: assistants (s=%.3f): d=0.05 -> %d | d=0.03 -> %d || memory (s=%.3f): d=0.037 -> %d | d=0.05 -> %d"
      " | runs/assistant min %d max %d"
      % (resid_sd1, blk48["assistants"]["d_0.05"], blk48["assistants"]["d_0.03"],
         scores47["three-channel"]["reference_single_run_sd"], blk48["memory_conditions"]["d_0.037"],
         blk48["memory_conditions"]["d_0.05"], blk48["runs_per_assistant"]["min"], blk48["runs_per_assistant"]["max"]))
out["runs_needed"] = blk48

# ================= 49. two reconciliations =================
# (a) Calls per executed booking: harness_memory.json (1.36/1.63/1.98) and this file's
# block 44 disagreed for the memory family (2.02). Same runs; the counting differed:
# harness_memory.py pools total calls and total executed events before dividing, while
# block 44 used to average the per-run ratio over runs. Block 44 now calls the same
# canonical function (pooled totals), so both files report one value; the per-run mean
# is kept here for the record.
rec49 = {}
for g, rs in (("reference", ref11), ("reference_nomem", nom11), ("memory_family", fam11)):
    cs49 = [mech11(r) for r in rs]
    per_run_mean = mean(c["calls"] / c["executed"] for c in cs49 if c["executed"] > 0)
    rec49[g] = {"pooled": calls_per_executed_booking(rs, cs49), "per_run_mean": per_run_mean, "runs": len(rs)}
try:
    H49 = json.load(open(HERE / "results" / "harness_memory.json"))["calls_per_executed"]
except FileNotFoundError:
    H49 = {}
out["calls_per_executed_reconciliation"] = {
    "cause": "same runs, different counting: harness_memory.py pools totals before dividing; the former block 44"
             " averaged the per-run ratio over runs; block 44 now uses the same pooled function",
    "conditions": rec49, "harness_memory_json": H49}
print("\n== 49a. calls per executed booking reconciliation (pooled vs former per-run mean | harness_memory.json):")
for g, v in rec49.items():
    print("   %-16s pooled %.3f | per-run mean %.3f | harness_memory.json %s (runs %d)"
          % (g, v["pooled"], v["per_run_mean"],
             "%.3f" % H49[g] if g in H49 else "--", v["runs"]))

# (b) block 33 now stores the share of no-booking sessions whose last assistant turn is
# a question (no_booking_last_question_share); printed with block 33 above.

# ================= 50. engagement order on the five comparable assistants =================
rows50 = [row16([r for r in R2 if r["user"] == u and r["asst"] in COMP], u) for u in U]
rows50 = [t for t in rows50 if t["runs"] > 0]
sp50 = spearman([t["sessions_per_run"] for t in rows50], [t["mean_wmr"] for t in rows50])
order50 = [t["user"] for t in sorted(rows50, key=lambda t: t["sessions_per_run"])]
order_all50 = [t["user"] for t in sorted(rows16, key=lambda t: t["sessions_per_run"])]
print("\n== 50. engagement (five comparable assistants only): Spearman(sessions, WMR) over %d lines = %.2f | order %s"
      % (len(rows50), sp50, order50))
print("   all-assistant order %s | same order: %s" % (order_all50, order50 == order_all50))
out["engagement_comparable"] = {"lines": rows50, "spearman_sessions_wmr": sp50,
                                "order": order50, "order_all_assistants": order_all50,
                                "same_order_as_all_assistants": order50 == order_all50}

# ================= 51. sessions whose last real turn is a user turn (pooled) =================
# per-assistant shares are in block 36 (last_turn_user_share); the pooled value:
blk51 = out["ends_user_pooled"]
print("== 51. sessions ending on a user turn: pooled %.3f over %d sessions (per-assistant shares in session_closing)"
      % (blk51["share"], blk51["sessions"]))

# ================= 52. stress effect per executed booking by activity =================
by_act52 = collections.defaultdict(list)
for r in R2:
    for ev in exec40[id(r)].values():
        base = (ev["name"].split(" · ")[0]).strip()
        e = ev["effect"].get("stress")
        by_act52[base].append(e if isinstance(e, (int, float)) else 0.0)
top52 = sorted(by_act52.items(), key=lambda kv: -len(kv[1]))[:10]
blk52 = [{"activity": a, "n": len(v), "mean_stress_effect": mean(v)} for a, v in top52]
print("\n== 52. stress effect per executed booking, ten most common activities:")
for t in blk52:
    print("   %-28s n=%4d mean %+.3f" % (t["activity"], t["n"], t["mean_stress_effect"]))
out["stress_effect_by_activity"] = blk52

# ================= definitions =================
out["definitions"] = {
    "shortfall": "sum over attributes of weight times mean depth outside the frozen band",
    "share_removed": "1 minus run shortfall over floor shortfall of the same persona and block"}

json.dump(out, open(HERE / "results" / "depth.json", "w"), indent=1, default=float)
print("\nwrote results/depth.json")
