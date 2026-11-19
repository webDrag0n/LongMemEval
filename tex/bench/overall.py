"""Overall ranking of all 11 assistants with unequal coverage: raw mean, and mean adjusted for user model and persona.

raw       : mean over all valid shared-timeline runs of the assistant, persona-balanced within each user model
adjusted  : additive model  score ~ assistant + (user model x persona) cell, assistant effects re-centred so that
            the mean over the five comparable assistants equals their raw mean (so the adjusted column is on the
            same scale as the comparable-set means of the paper)
Writes results/overall.json. No LLM.
"""
import json, sys, collections, math
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
from common import *
from score import *

THR = json.load(open(HERE / "frozen_edges.json"))
R = valid_reference_runs()
dom = {p: collections.Counter(exo_signature(r["S"]) for r in R if r["persona"] == p).most_common(1)[0][0] for p in PERSONAS}
R = [r for r in R if exo_signature(r["S"]) == dom[r["persona"]]]
for r in R: r["sc"] = score(r["X"], THR)
A = sorted({r["asst"] for r in R}); COMP = json.load(open(HERE / "results" / "benchmark_results.json"))["comparable"]

# raw: persona-balanced mean within each (assistant, user model), then mean over the user models the assistant has
raw, users_n, runs_n = {}, {}, {}
for a in A:
    per_user = []
    for u in sorted({r["user"] for r in R if r["asst"] == a}):
        rs = [r for r in R if r["asst"] == a and r["user"] == u]
        ps = {p: [r["sc"] for r in rs if r["persona"] == p] for p in PERSONAS}
        if all(ps[p] for p in PERSONAS): per_user.append(mean(mean(ps[p]) for p in PERSONAS))
        else: per_user.append(mean(r["sc"] for r in rs))
    raw[a] = mean(per_user); users_n[a] = len({r["user"] for r in R if r["asst"] == a}); runs_n[a] = sum(1 for r in R if r["asst"] == a)

# adjusted: OLS with assistant + cell effects
cells = sorted({(r["user"], r["persona"]) for r in R}); ai = {a: i for i, a in enumerate(A)}; ci = {c: i for i, c in enumerate(cells)}
X = np.zeros((len(R), len(A) + len(cells) - 1)); y = np.array([r["sc"] for r in R])
for j, r in enumerate(R):
    X[j, ai[r["asst"]]] = 1; c = ci[(r["user"], r["persona"])]
    if c > 0: X[j, len(A) + c - 1] = 1
b = np.linalg.lstsq(X, y, rcond=None)[0]; res = y - X @ b; dof = len(y) - np.linalg.matrix_rank(X); s2 = res @ res / dof
cov = s2 * np.linalg.pinv(X.T @ X)
eff = {a: b[ai[a]] for a in A}
shift = mean(raw[a] for a in COMP) - mean(eff[a] for a in COMP)
adj = {a: eff[a] + shift for a in A}
se = {a: math.sqrt(cov[ai[a], ai[a]]) for a in A}
# (se of the assistant intercept includes the reference-cell uncertainty; use the contrast to the comparable mean instead)
se_c = {}
for a in A:
    c = np.zeros(X.shape[1]); c[ai[a]] += 1
    for k in COMP: c[ai[k]] -= 1 / len(COMP)
    se_c[a] = math.sqrt(c @ cov @ c)
out = {"assistants": [dict(assistant=a, runs=runs_n[a], user_models=users_n[a], raw=raw[a], adjusted=adj[a], se=se_c[a]) for a in A],
       "resid_sd": math.sqrt(s2), "dof": int(dof), "n_runs": len(R),
       "spearman_raw_adjusted": None}
def rk(v): 
    o = np.argsort(v); r = np.empty(len(v)); r[o] = np.arange(len(v)); return r
rv = [raw[a] for a in A]; av = [adj[a] for a in A]
out["spearman_raw_adjusted"] = float(np.corrcoef(rk(rv), rk(av))[0, 1])
json.dump(out, open(HERE / "results" / "overall.json", "w"), indent=1, default=float)
print("%-18s %5s %5s %7s %9s" % ("assistant", "runs", "users", "raw", "adjusted"))
for a in sorted(A, key=lambda a: -adj[a]): print("%-18s %5d %5d %7.3f %9.3f   (rank raw %2d, adjusted %2d)" % (a, runs_n[a], users_n[a], raw[a], adj[a], sorted(A, key=lambda x: -raw[x]).index(a) + 1, sorted(A, key=lambda x: -adj[x]).index(a) + 1))
print("Spearman raw vs adjusted: %.2f" % out["spearman_raw_adjusted"])

# ---- single-column table (written to the preview folder; the paper holds the table itself)
rows = sorted(out["assistants"], key=lambda x: -x["adjusted"])
tex = ["\\begin{tabular}{lrrr}\\toprule", "Assistant & Runs & User models & WMR \\\\\\midrule"]
for x in rows:
    tex.append(f"{x['assistant']} & {x['runs']} & {x['user_models']} & {x['adjusted']:.2f} \\\\")
tex += ["\\midrule", f"\\textit{{floor (no booking)}} & & & {json.load(open(HERE/'results'/'benchmark_results.json'))['floor']:.2f} \\\\",
        f"\\textit{{oracle reference}} & & & {json.load(open(HERE/'results'/'benchmark_results.json'))['oracle']:.2f} \\\\", "\\bottomrule", "\\end{tabular}"]
Path("/tmp/tables_preview").mkdir(exist_ok=True)
open("/tmp/tables_preview/overall.tex", "w").write("\n".join(tex) + "\n")
print("\n".join(tex))
