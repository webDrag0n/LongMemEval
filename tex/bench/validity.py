"""Validity analyses for the benchmark: discrimination against anchors, reliability, cross-user stability, robustness."""
import json, sys, collections, math, random, itertools
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
from common import *
from score import *
res = json.load(open(HERE / "results" / "benchmark_results.json")); THR = res["thresholds"]
COMPARABLE = res["comparable"]; USERS = [res["dev_user"]] + res["held_out"]
R = valid_reference_runs()
dom = {p: collections.Counter(exo_signature(r["S"]) for r in R if r["persona"] == p).most_common(1)[0][0] for p in PERSONAS}
R = [r for r in R if exo_signature(r["S"]) == dom[r["persona"]]]; C = [r for r in R if r["asst"] in COMPARABLE]
sc = lambda r, thr=THR, w=WEIGHT, tau=TAU: score(r["X"], thr, w, tau)
rank = lambda v: [sorted(v).index(x) + sum(1 for y in v if y == x) / 2 + .5 - 1 + 1 - 1 for x in v]
def ranks(v):
    o = sorted(range(len(v)), key=v.__getitem__); r = [0.0] * len(v); i = 0
    while i < len(o):
        j = i
        while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]: j += 1
        for k in range(i, j + 1): r[o[k]] = (i + j) / 2 + 1
        i = j + 1
    return r
def spearman(a, b):
    ra, rb = ranks(a), ranks(b); ma, mb = mean(ra), mean(rb)
    d = math.sqrt(sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb))
    return sum((x - ma) * (y - mb) for x, y in zip(ra, rb)) / d if d else float("nan")
def kendall(a, b):
    n = len(a); c = d = 0
    for i in range(n):
        for j in range(i + 1, n):
            s = (a[i] - a[j]) * (b[i] - b[j]); c += s > 0; d += s < 0
    return (c - d) / (n * (n - 1) / 2)
out = {}

# ---- 1. discrimination against anchors (all 191 valid runs, development + held-out lines)
anch = res["anchors"]; floor, oracle = res["floor"], res["oracle"]
allsc = [(r, sc(r)) for r in R]
good = [s for r, s in allsc if r["asst"] not in ("gpt-5.4-nano",)]
print("== 1. anchors vs assistants (persona-balanced anchors: floor %.3f, oracle %.3f)" % (floor, oracle))
for a in sorted({r["asst"] for r in R}):
    xs = [s for r, s in allsc if r["asst"] == a]
    print(f"   {a:19s} mean score {mean(xs):.3f} (n={len(xs)}) -> position between floor and oracle: {(mean(xs) - floor) / (oracle - floor):+.2f}")
below = [(r["asst"], r["user"], r["persona"], round(s, 3)) for r, s in allsc if s <= floor + 0.02]
print("   runs at or within 0.02 of the floor:", len(below), "of", len(allsc), "|", collections.Counter(b[0] for b in below))
above = [s for r, s in allsc if s >= oracle]; print("   runs at or above the oracle reference:", len(above), "of", len(allsc))
out["near_floor"] = {"count": len(below), "total": len(allsc),
                     "by_assistant": dict(collections.Counter(b[0] for b in below))}
out["at_oracle"] = {"count": len(above), "total": len(allsc)}

# ---- 2. reliability: repeat noise inside a cell, on the development line (the only line with repeats)
cell = collections.defaultdict(list)
for r in C:
    if r["user"] == "ds-pro": cell[(r["asst"], r["persona"])].append(sc(r))
sds = [math.sqrt(sum((x - mean(v)) ** 2 for x in v) / (len(v) - 1)) for v in cell.values() if len(v) > 1]
mm = collections.defaultdict(list)
for (a, p), v in cell.items(): mm[a].append(mean(v))
bs = math.sqrt(mean([(mean(v) - mean(mean(x) for x in mm.values())) ** 2 for v in mm.values()]))
print("\n== 2. repeat noise (development line, new score): cells with repeats %d | mean within-cell sd %.3f | sd of the 5 assistant means %.3f | noise/between ratio %.2f" % (len(sds), mean(sds), bs, mean(sds) / bs))
out["repeat"] = {"cells": len(sds), "within_sd": mean(sds), "between_sd": bs}
# separation of assistant pairs on the development line (bootstrap over runs, persona-stratified)
random.seed(7)
def boot_mean(a, B=2000):
    by = collections.defaultdict(list)
    for r in C:
        if r["user"] == "ds-pro" and r["asst"] == a: by[r["persona"]].append(sc(r))
    return [mean(mean(random.choice(v) for _ in v) for v in by.values()) for _ in range(B)]
bm = {a: boot_mean(a) for a in COMPARABLE}
print("   pairwise: probability that the first assistant outscores the second in a bootstrap resample (development line)")
order = sorted(COMPARABLE, key=lambda a: -mean(bm[a]))
sep = 0; tot = 0
for a, b in itertools.combinations(order, 2):
    p = mean(x > y for x, y in zip(bm[a], bm[b])); tot += 1; sep += (p > .975 or p < .025)
    print(f"     {a:17s} > {b:17s}: {p:.3f}")
print(f"   pairs separated at the 95% level: {sep} of {tot}")
out["pairs_sep_stratified_bootstrap_dev_line"] = [sep, tot]   # superseded by paired.py (paired design over 12 cells); kept for the record

# ---- 3. stability of the ranking across user lines (frozen thresholds)
tab = res["table"]; lines = USERS
print("\n== 3. assistant ranking across the 4 user lines (frozen thresholds)")
for u in lines: print("   %-15s" % u + "  ".join(f"{a[:8]} {tab[u][a]['score']:.2f}" for a in sorted(COMPARABLE, key=lambda a: -tab[u][a]["score"])))
sp, kd = [], []
for u, v in itertools.combinations(lines, 2):
    a = [tab[u][x]["score"] for x in COMPARABLE]; b = [tab[v][x]["score"] for x in COMPARABLE]
    sp.append(spearman(a, b)); kd.append(kendall(a, b)); print(f"   {u:15s} vs {v:15s}: Spearman {sp[-1]:+.2f}  Kendall {kd[-1]:+.2f}")
print("   mean pairwise Spearman %.2f | Kendall %.2f" % (mean(sp), mean(kd)))
# rank of each assistant on each line
print("   rank (1 = best) per user line:")
for a in COMPARABLE:
    rk = []
    for u in lines:
        o = sorted(COMPARABLE, key=lambda x: -tab[u][x]["score"]); rk.append(o.index(a) + 1)
    print(f"     {a:17s} {rk}  spread {max(rk) - min(rk)}")
out["cross_user"] = {"spearman": sp, "kendall": kd}
# leave-one-user-out: does the ordering on the 3 remaining lines predict the held-out line?
print("   leave-one-line-out: rank-sum of the other 3 lines vs the held-out line (Spearman)")
loo = []
for u in lines:
    others = [x for x in lines if x != u]; agg = [mean(tab[o][a]["score"] for o in others) for a in COMPARABLE]
    loo.append(spearman(agg, [tab[u][a]["score"] for a in COMPARABLE])); print(f"     hold out {u:15s} {loo[-1]:+.2f}")
print("   mean %.2f" % mean(loo))
out["loo_mean"] = mean(loo)
out["loo"] = loo

# ---- 4. does the count-based WMR (author definition) agree with the area score?
cs = [(tab[u][a]["score"], tab[u][a]["count_wmr"]) for u in lines for a in COMPARABLE]
print("\n== 4. area score vs author count-based WMR over the 20 (user line, assistant) cells: Spearman %.2f" % spearman([x for x, _ in cs], [y for _, y in cs]))
print("   spread of the 20 cells: area score range %.2f-%.2f (sd %.3f) | count WMR range %.2f-%.2f (sd %.3f)" % (min(x for x, _ in cs), max(x for x, _ in cs), math.sqrt(mean([(x - mean(a for a, _ in cs)) ** 2 for x, _ in cs])), min(y for _, y in cs), max(y for _, y in cs), math.sqrt(mean([(y - mean(b for _, b in cs)) ** 2 for _, y in cs]))))
# ---- 3b. count-based noise on the development-line repeat cells (stored for the text) ----
# Same cells as item 2, scored with the author count-based WMR: within-cell sd, sd of the
# five assistant means, and their ratio.
cellc = collections.defaultdict(list)
for r in C:
    if r["user"] == "ds-pro":
        cellc[(r["asst"], r["persona"])].append(wmr_count(r["X"]))
sdsc = [math.sqrt(sum((x - mean(v)) ** 2 for x in v) / (len(v) - 1)) for v in cellc.values() if len(v) > 1]
mmc = collections.defaultdict(list)
for (a, p), v in cellc.items():
    mmc[a].append(mean(v))
bsc = math.sqrt(mean([(mean(v) - mean(mean(x) for x in mmc.values())) ** 2 for v in mmc.values()]))
out["noise_count"] = {"cells": len(sdsc), "within_sd": mean(sdsc), "between_sd": bsc, "ratio": mean(sdsc) / bsc}
print("== 3b. count-based noise on the %d dev-line repeat cells: within %.3f | between %.3f | ratio %.2f"
      % (out["noise_count"]["cells"], out["noise_count"]["within_sd"], out["noise_count"]["between_sd"], out["noise_count"]["ratio"]))

json.dump(out, open(HERE / "results" / "validity.json", "w"), indent=1, default=float)
