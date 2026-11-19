"""Robustness of the conclusions to the design choices of the area score (weights, tau, target level, calibration line)."""
import sys, json, collections, itertools, math
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
from common import *
from score import *
res = json.load(open(HERE / "results" / "benchmark_results.json")); COMPARABLE = res["comparable"]; DEV = res["dev_user"]; USERS = [DEV] + res["held_out"]
R = valid_reference_runs()
dom = {p: collections.Counter(exo_signature(r["S"]) for r in R if r["persona"] == p).most_common(1)[0][0] for p in PERSONAS}
R = [r for r in R if exo_signature(r["S"]) == dom[r["persona"]]]; C = [r for r in R if r["asst"] in COMPARABLE]
def ranks(v):
    o = sorted(range(len(v)), key=v.__getitem__); r = [0.0] * len(v); i = 0
    while i < len(o):
        j = i
        while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]: j += 1
        for k in range(i, j + 1): r[o[k]] = (i + j) / 2 + 1
        i = j + 1
    return r
def spearman(a, b):
    ra, rb = ranks(a), ranks(b); ma, mb = mean(ra), mean(rb); d = math.sqrt(sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb))
    return sum((x - ma) * (y - mb) for x, y in zip(ra, rb)) / d if d else float("nan")
def cell_scores(thr, w, tau, users=USERS):
    return {(u, a): balanced_mean([r for r in C if r["user"] == u and r["asst"] == a], lambda r: score(r["X"], thr, w, tau)) for u in users for a in COMPARABLE}
def pooled_order(cs, users=USERS): return [mean(cs[(u, a)] for u in users) for a in COMPARABLE]
base_cs = cell_scores(res["thresholds"], WEIGHT, TAU); base = pooled_order(base_cs)
print("reference ordering (mean of the 4 user lines):", [a for _, a in sorted(zip(base, COMPARABLE), reverse=True)])
dev_groups = collections.defaultdict(list)
for r in C:
    if r["user"] == DEV: dev_groups[r["asst"]].append(r)
rows = []
def trial(label, w=WEIGHT, tau=TAU, target=TARGET):
    thr = calibrate(dev_groups, tau, target); cs = cell_scores(thr, w, tau); po = pooled_order(cs)
    lines = [spearman([cs[(u, a)] for a in COMPARABLE], [base_cs[(u, a)] for a in COMPARABLE]) for u in USERS]
    pairs = [spearman([cs[(u, a)] for a in COMPARABLE], [cs[(v, a)] for a in COMPARABLE]) for u, v in itertools.combinations(USERS, 2)]
    rows.append((label, spearman(po, base), mean(lines), mean(pairs), thr)); return rows[-1]
trial("baseline (three channels, w 1/6,1/3,1/3,1/6, tau .10, target .5)")
trial("first-version weights (.30/.20/.10/.40)", w=WEIGHT_V1)
for lab, w in (("equal weights", {d: .25 for d in DIMS}), ("stress-heavy (.10/.10/.10/.70)", {"valence": .1, "energy": .1, "satiety": .1, "stress": .7}),
               ("no satiety (.35/.25/0/.40)", {"valence": .35, "energy": .25, "satiety": 0.0, "stress": .40}), ("valence-heavy (.50/.15/.05/.30)", {"valence": .5, "energy": .15, "satiety": .05, "stress": .3})):
    trial(lab, w=w)
for tau in (0.05, 0.20): trial(f"tau = {tau:.2f}", tau=tau)
for tg in (0.3, 0.7): trial(f"calibration target = {tg}", target=tg)
print("\nvariant | Spearman of pooled ordering vs baseline | mean per-line Spearman vs baseline | mean pairwise cross-line Spearman")
for lab, a, b, c, thr in rows: print(f"  {lab:50s} {a:+.2f}   {b:+.2f}   {c:+.2f}   thr " + " ".join(f"{thr[d]:.2f}" for d in DIMS))
# calibration line: calibrate on each other user line in turn and evaluate on the others
print("\ncalibrate on a different line, evaluate pooled ordering:")
cal_rows = []
for dev in USERS:
    g = collections.defaultdict(list)
    for r in C:
        if r["user"] == dev: g[r["asst"]].append(r)
    thr = calibrate(g); cs = cell_scores(thr, WEIGHT, TAU); po = pooled_order(cs)
    lines_c = [spearman([cs[(u, a)] for a in COMPARABLE], [base_cs[(u, a)] for a in COMPARABLE]) for u in USERS]
    pairs_c = [spearman([cs[(u, a)] for a in COMPARABLE], [cs[(v, a)] for a in COMPARABLE]) for u, v in itertools.combinations(USERS, 2)]
    print(f"  calibrated on {dev:15s} -> ordering vs baseline {spearman(po, base):+.2f} | thresholds " + " ".join(f"{thr[d]:.2f}" for d in DIMS))
    if dev != DEV:
        cal_rows.append({"variant": f"calibrated on {dev}", "pooled_vs_base": spearman(po, base),
                         "per_line": mean(lines_c), "cross_line": mean(pairs_c)})
# the author's count-based WMR as a variant
cw = {(u, a): balanced_mean([r for r in C if r["user"] == u and r["asst"] == a], lambda r: wmr_count(r["X"])) for u in USERS for a in COMPARABLE}
count_based_pooled = spearman(pooled_order(cw), base)
count_based_cross_line = mean(spearman([cw[(u, a)] for a in COMPARABLE], [cw[(v, a)] for a in COMPARABLE]) for u, v in itertools.combinations(USERS, 2))
print("\nauthor count-based WMR: pooled ordering vs baseline %+.2f | mean pairwise cross-line Spearman %+.2f" % (count_based_pooled, count_based_cross_line))
variants = [{"variant": a, "pooled_vs_base": b, "per_line": c, "cross_line": d} for a, b, c, d, _ in rows] + cal_rows
json.dump({"variants": variants,
           "count_based_pooled": count_based_pooled,
           "count_based_cross_line": count_based_cross_line,
           "n_variants_pooled_ge_090": sum(1 for r in variants if r["pooled_vs_base"] >= 0.90),
           "n_variants_pooled_eq_100": sum(1 for r in variants if r["pooled_vs_base"] == 1.00)},
          open(HERE / "results" / "robustness.json", "w"), indent=1)
