"""Benchmark analysis on the comparable model set. Writes results/benchmark_results.json. 0 LLM."""
import argparse, json, sys, collections, math, random
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import *
from score import *
from anchors import run_world, make_oracle

COMPARABLE = ["claude-sonnet-5", "deepseek-v4-pro", "gemini-3-flash", "gpt-5.4-nano", "gpt-5.6-luna"]
DEV_USER = "ds-pro"
HELD_OUT = ["gemini-3-flash", "glm-5.2", "qwen3.5-flash"]

ap = argparse.ArgumentParser()
ap.add_argument("--recalibrate", action="store_true",
                help="recalibrate the edges on the development line instead of using bench/frozen_edges.json")
args = ap.parse_args()

R = valid_reference_runs()
dom = {p: collections.Counter(exo_signature(r["S"]) for r in R if r["persona"] == p).most_common(1)[0][0] for p in PERSONAS}
R = [r for r in R if exo_signature(r["S"]) == dom[r["persona"]]]   # one shared external timeline per persona -> paired design
cmp_runs = [r for r in R if r["asst"] in COMPARABLE]
print("valid runs on the shared timeline:", len(R), "| comparable-set runs:", len(cmp_runs))

# ---- edges: frozen at the paper's calibrated values; --recalibrate restores the old behaviour
dev = collections.defaultdict(list)
for r in cmp_runs:
    if r["user"] == DEV_USER: dev[r["asst"]].append(r)
if args.recalibrate:
    THR = calibrate(dev)
    print("RECALIBRATED thresholds (not the frozen paper edges):", {d: round(v, 3) for d, v in THR.items()})
else:
    THR = json.load(open(HERE / "frozen_edges.json"))
print("frozen thresholds:", {d: round(v, 3) for d, v in THR.items()}, "| development runs:", sum(len(v) for v in dev.values()))

# ---- anchors under the same thresholds
anch = {}
for p in PERSONAS:
    f, _ = run_world(p); o, n = run_world(p, make_oracle(THR, WEIGHT))
    anch[p] = {"floor": score(f, THR), "oracle": score(o, THR), "floor_attr": attr_scores(f, THR), "oracle_attr": attr_scores(o, THR), "oracle_bookings": n,
               "floor_count": wmr_count(f), "oracle_count": wmr_count(o)}
floor = mean(a["floor"] for a in anch.values()); oracle = mean(a["oracle"] for a in anch.values())
print("anchors (persona-balanced): floor %.3f | oracle %.3f" % (floor, oracle), {p: (round(a["floor"], 3), round(a["oracle"], 3)) for p, a in anch.items()})

def cell(user, a):
    return [r for r in cmp_runs if r["user"] == user and r["asst"] == a]
def pb(runs, fn):  # persona-balanced
    return balanced_mean(runs, fn) if len({r["persona"] for r in runs}) == 3 else None
out = {"thresholds": THR, "tau": TAU, "weight": WEIGHT, "dev_user": DEV_USER, "held_out": HELD_OUT, "comparable": COMPARABLE, "anchors": anch,
       "floor": floor, "oracle": oracle, "table": {}}
for u in [DEV_USER] + HELD_OUT:
    out["table"][u] = {}
    for a in COMPARABLE:
        rs = cell(u, a)
        out["table"][u][a] = {"n": len(rs), "score": pb(rs, lambda r: score(r["X"], THR)), "count_wmr": pb(rs, lambda r: wmr_count(r["X"])),
                              "attr": {d: pb(rs, lambda r: attr_score(r["X"], d, THR[d])) for d in DIMS},
                              "by_persona": {p: mean(score(r["X"], THR) for r in rs if r["persona"] == p) for p in PERSONAS},
                              "uus": mean(r["uus"] for r in rs if r["uus"] is not None) if any(r["uus"] is not None for r in rs) else None}
out["dev_line_mean_under_frozen_edges"] = mean(out["table"][DEV_USER][a]["score"] for a in COMPARABLE)
print("development-line mean under the frozen edges: %.3f" % out["dev_line_mean_under_frozen_edges"])
(HERE / "results").mkdir(exist_ok=True)
json.dump(out, open(HERE / "results" / "benchmark_results.json", "w"), indent=1, default=float)
for u in out["table"]:
    print(f"\nuser line {u} ({'development' if u == DEV_USER else 'held out'}): score by assistant")
    for a, v in sorted(out["table"][u].items(), key=lambda kv: -kv[1]["score"]): print(f"   {a:17s} {v['score']:.3f}  (count-WMR {v['count_wmr']:.3f}, n={v['n']})")
    print("   mean over assistants: %.3f" % mean(v["score"] for v in out["table"][u].values()))
