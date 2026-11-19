"""Harness and memory conditions with the assistant (deepseek-v4-pro) and user model (DeepSeek-V4-Pro) held fixed.

Conditions: reference (15 runs, 5 per persona), reference_nomem, seven memory_harness systems, openclaw_pro, hermes_pro
(3 runs each, one per persona). Scored with the frozen edges. Writes results/harness_memory.json. 0 LLM.
"""
import collections
import itertools
import json
import math
import random
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import *  # noqa: E402,F401,F403
from score import *  # noqa: E402,F401,F403

THR = json.load(open(HERE / "results" / "benchmark_results.json"))["thresholds"]
sc = lambda r: score(r["X"], THR)  # noqa: E731
name = lambda r: r["harness"].replace("demo:", "")  # noqa: E731
M = [r for r in load_runs() if r["asst"] == "deepseek-v4-pro" and r["user"] == "ds-pro"]
ref = [r for r in M if name(r) == "reference"]
fam = [r for r in M if name(r).startswith("mem_")]
cli = [r for r in M if name(r) in ("openclaw_pro", "hermes_pro")]
nomem = [r for r in M if name(r) == "reference_nomem"]
out = {"n_runs": {k: len([r for r in M if name(r) == k]) for k in sorted({name(r) for r in M})}}


def strat_boot(a, b, B=4000, seed=5):
    random.seed(seed)

    def by(rs):
        d = collections.defaultdict(list)
        for r in rs:
            d[r["persona"]].append(sc(r))
        return d
    A, Bd = by(a), by(b)
    draws = sorted(mean(mean(random.choice(A[p]) for _ in A[p]) for p in PERSONAS)
                   - mean(mean(random.choice(Bd[p]) for _ in Bd[p]) for p in PERSONAS) for _ in range(B))
    pt = mean(mean(A[p]) for p in PERSONAS) - mean(mean(Bd[p]) for p in PERSONAS)
    return pt, draws[int(.025 * B)], draws[int(.975 * B)]


ref_nohash = [r for r in ref if r["hash"][:4] != "0198"]
out["contrasts_vs_reference"] = {
    "memory_family_all": strat_boot(fam, ref), "memory_family_vs_reference_without_hash_0198": strat_boot(fam, ref_nohash),
    "cli_openclaw_hermes": strat_boot(cli, ref), "reference_nomem": strat_boot(nomem, ref)}
refp = {p: [sc(r) for r in ref if r["persona"] == p] for p in PERSONAS}
sd_single = mean(math.sqrt(sum((x - mean(v)) ** 2 for x in v) / (len(v) - 1)) for v in refp.values())
out["single_run_sd_reference"] = sd_single
out["se_difference_of_two_3run_means"] = sd_single * math.sqrt(2 / 3)
same_batch = {r["persona"]: sc(r) for r in ref if r["batch"] == "runs_memory_harness_exp"}
cond = {}
for k in sorted({name(r) for r in M} - {"reference"}):
    rs = {r["persona"]: r for r in M if name(r) == k}
    if len(rs) < 3:
        continue
    cond[k] = {"score": mean(sc(rs[p]) for p in PERSONAS), "by_persona": {p: sc(rs[p]) for p in PERSONAS},
               "minus_same_batch_reference": {p: sc(rs[p]) - same_batch[p] for p in PERSONAS},
               "below_reference_range_personas": [p for p in PERSONAS if sc(rs[p]) < min(refp[p])],
               "uus": mean(r["uus"] for r in rs.values() if r["uus"] is not None)}
out["conditions"] = cond
out["reference"] = {"score": mean(mean(v) for v in refp.values()), "by_persona": refp,
                    "uus": mean(r["uus"] for r in ref if r["uus"] is not None)}


def mech(rs):
    c, err = collections.Counter(), []
    for r in rs:
        ex = {i for s in r["S"] for i in s["active_event_ids"] if i.startswith("R")}
        for l in open(r["path"] + "/turns.jsonl"):
            t = json.loads(l)
            if t["speaker"] == "assistant" and t.get("x_hat") and t.get("x_true"):
                err.append(mean(abs(t["x_hat"][d] - t["x_true"][d]) for d in DIMS))
            for call, x in zip(t["tool_calls"] or [], t["tool_results"] or []):
                if call["name"] != "add_event_todo":
                    continue
                c["calls"] += 1
                if x["ok"]:
                    ev = x["payload"]["event"]
                    c["executed" if ev["id"] in ex else "accepted_never_ran"] += 1
                    c["dated_in_past"] += ev["start_slot"] < t["t_logical"]
                else:
                    msg = json.dumps(x["payload"], ensure_ascii=False)
                    c["no_such_activity" if "No place nearby" in msg else "slot_conflict" if "冲突" in msg else "other_rejection"] += 1
    n = max(c["calls"], 1)
    return {"calls": c["calls"], **{k: c[k] / n for k in ("executed", "no_such_activity", "slot_conflict", "other_rejection", "dated_in_past")},
            "xhat_mae": mean(err) if err else None}


out["mechanism"] = {"reference": mech(ref), "reference_nomem": mech(nomem), "memory_family": mech(fam),
                    "openclaw_pro": mech([r for r in M if name(r) == "openclaw_pro"]), "hermes_pro": mech([r for r in M if name(r) == "hermes_pro"])}
out["contrasts_vs_reference"]["note"] = ("Bootstrap intervals resample one run per persona and understate the uncertainty "
                                         "of 3-run conditions; use t_intervals for those.")

# ---- 2.1 noise: pooled within-persona sd of the reference runs (df = n_ref - n_personas) ----
T_CRIT = {9: 2.262, 12: 2.179}[len(ref) - len(PERSONAS)]
ss_wmr = sum((sc(r) - mean(refp[p])) ** 2 for p in PERSONAS for r in ref if r["persona"] == p)
sd_wmr = math.sqrt(ss_wmr / (len(ref) - len(PERSONAS)))
ss_uus = sum((r["uus"] - mean(q["uus"] for q in ref if q["persona"] == p)) ** 2
             for p in PERSONAS for r in ref if r["persona"] == p and r["uus"] is not None)
sd_uus = math.sqrt(ss_uus / (len(ref) - len(PERSONAS)))
out["noise"] = {"sd_single_run": sd_wmr, "df": len(ref) - len(PERSONAS), "t_crit": T_CRIT}
out["noise_uus"] = {"sd_single_run": sd_uus, "df": len(ref) - len(PERSONAS), "t_crit": T_CRIT}

# ---- 2.2 condition differences with t-intervals ----
cond_runs = {k: [r for r in M if name(r) == k] for k in sorted({name(r) for r in M})}
groups_t = {**cond_runs, "memory_family": fam, "cli_pooled": cli}
groups_t = {k: v for k, v in groups_t.items() if k != "reference"}


def t_int(g, refset, sd, val):
    gp = {p: [val(r) for r in g if r["persona"] == p and val(r) is not None] for p in PERSONAS}
    rp = {p: [val(r) for r in refset if r["persona"] == p and val(r) is not None] for p in PERSONAS}
    diff = mean(mean(gp[p]) - mean(rp[p]) for p in PERSONAS)
    se = sd * math.sqrt(sum(1 / len(gp[p]) + 1 / len(rp[p]) for p in PERSONAS)) / len(PERSONAS)
    return {"diff": diff, "lo": diff - T_CRIT * se, "hi": diff + T_CRIT * se, "se": se}


out["t_intervals"] = {k: t_int(rs, ref, sd_wmr, sc) for k, rs in groups_t.items()}
out["t_intervals_uus"] = {k: t_int(rs, ref, sd_uus, lambda r: r["uus"]) for k, rs in groups_t.items()}

# ---- 2.2b hash-adjusted contrast: OLS of score on memory flag with persona and config-hash fixed effects
T_Q = {25: 2.060, 26: 2.056, 27: 2.052, 28: 2.048, 29: 2.045, 30: 2.042, 31: 2.040, 32: 2.037}  # two-sided 95% t quantiles
sub = ref + fam
hashes = sorted({r["hash"][:4] for r in sub})
cols_h = ["intercept", "memory"] + [f"persona:{p}" for p in PERSONAS[1:]] + [f"hash:{h}" for h in hashes[1:]]
X = np.array([[1.0, float(name(r).startswith("mem_"))]
              + [float(r["persona"] == p) for p in PERSONAS[1:]]
              + [float(r["hash"][:4] == h) for h in hashes[1:]] for r in sub])
y = np.array([sc(r) for r in sub])
beta_h, _, _, _ = np.linalg.lstsq(X, y, rcond=None)
resid_h = y - X @ beta_h
dof_h = len(y) - np.linalg.matrix_rank(X)
s2 = resid_h @ resid_h / dof_h
cov_h = s2 * np.linalg.pinv(X.T @ X)
se_h = math.sqrt(cov_h[1, 1])
tcrit_h = T_Q[dof_h]
out["hash_adjusted"] = {"contrast": "memory_family - reference, persona and config-hash (4-char) fixed effects",
                        "n_runs": len(sub), "estimate": float(beta_h[1]), "se": float(se_h), "resid_df": int(dof_h),
                        "lo": float(beta_h[1] - tcrit_h * se_h), "hi": float(beta_h[1] + tcrit_h * se_h),
                        "coefficients": {c: float(b) for c, b in zip(cols_h, beta_h)}}

# ---- 2.2c booking calls per distinct executed assistant event, per condition
calls_per_executed = {}
for k, rs in {"reference": ref, "reference_nomem": nomem, "memory_family": fam}.items():
    n_calls = mech(rs)["calls"]
    n_exec = sum(len({i for s in r["S"] for i in s["active_event_ids"] if i.startswith("R")}) for r in rs)
    calls_per_executed[k] = n_calls / n_exec
out["calls_per_executed"] = calls_per_executed

# ---- 2.3 sensitivity ----
ref_batch = [r for r in ref if r["batch"] == "runs_memory_harness_exp"]


def pdiff(g, refset):
    return mean(mean(sc(r) for r in g if r["persona"] == p) - mean(sc(r) for r in refset if r["persona"] == p)
                for p in PERSONAS)


dom = {p: collections.Counter(exo_signature(r["S"]) for r in valid_reference_runs() if r["persona"] == p).most_common(1)[0][0]
       for p in PERSONAS}
fam_dom = [r for r in fam if exo_signature(r["S"]) == dom[r["persona"]]]
n_below = sum(sc(r) < min(refp[r["persona"]]) for r in fam)
off_timeline = sorted(name(r) + "/" + r["persona"] for r in M if exo_signature(r["S"]) != dom[r["persona"]])

# exact permutation test of the below-reference count: per persona pool the reference
# and memory-system scores; for each choice of len(refp[p]) of the pool as "reference", count how many
# of the rest fall below the minimum of the chosen; convolve the three persona distributions
def below_count_dist(ref_scores, mem_scores):
    pool = list(ref_scores) + list(mem_scores)
    dist = collections.Counter()
    for chosen in itertools.combinations(range(len(pool)), len(ref_scores)):
        rest = [pool[j] for j in range(len(pool)) if j not in chosen]
        cutoff = min(pool[j] for j in chosen)
        dist[sum(1 for x in rest if x < cutoff)] += 1
    return dist


dist = below_count_dist(refp[PERSONAS[0]], [sc(r) for r in fam if r["persona"] == PERSONAS[0]])
for p in PERSONAS[1:]:
    other = below_count_dist(refp[p], [sc(r) for r in fam if r["persona"] == p])
    merged = collections.Counter()
    for ka, va in dist.items():
        for kb, vb in other.items():
            merged[ka + kb] += va * vb
    dist = merged
total_choices = sum(dist.values())
p_exact = sum(v for k, v in dist.items() if k >= n_below) / total_choices
expected_exact = sum(k * v for k, v in dist.items()) / total_choices

# two-sided permutation test of the persona-balanced mean difference (Monte Carlo)
N_DRAWS = 200000
pools = {p: refp[p] + [sc(r) for r in fam if r["persona"] == p] for p in PERSONAS}
obs_diff = pdiff(fam, ref)
random.seed(1)
n_ge = 0
for _ in range(N_DRAWS):
    diff = 0.0
    for p in PERSONAS:
        v = pools[p][:]
        random.shuffle(v)
        nr = len(refp[p])   # per-persona reference size
        diff += mean(v[nr:]) - mean(v[:nr])
    if abs(diff / len(PERSONAS)) >= abs(obs_diff):
        n_ge += 1

out["sensitivity"] = {"minus_same_batch_reference": pdiff(fam, ref_batch),
                      "minus_reference_without_hash_0198": pdiff(fam, ref_nohash),
                      "same_timeline_minus_reference": pdiff(fam_dom, ref),
                      "n_memory_runs_same_timeline": len(fam_dom),
                      "runs_off_dominant_timeline": off_timeline,
                      "n_below_reference_min": n_below,
                      "expected_below_exchangeability": len(fam) / (len(ref) / len(PERSONAS) + 1),
                      "p_permutation_exact": p_exact,
                      "expected_below_permutation_exact": expected_exact,
                      "mean_diff_permutation_p": n_ge / N_DRAWS,
                      "mean_diff_permutation_n_draws": N_DRAWS,
                      "mean_diff_permutation_observed": obs_diff}

# ---- 2.4 per-condition record for the tables ----
def record(rs, is_ref=False):
    byp = {p: [r for r in rs if r["persona"] == p] for p in PERSONAS}
    return {"runs": len(rs), "runs_per_persona": {p: len(byp[p]) for p in PERSONAS},
            "hash_prefixes": sorted({r["hash"][:4] for r in rs}, reverse=True),
            "score_by_persona": {p: mean(sc(r) for r in byp[p]) for p in PERSONAS},
            "score": mean(mean(sc(r) for r in byp[p]) for p in PERSONAS),
            "uus": mean(mean(r["uus"] for r in byp[p] if r["uus"] is not None) for p in PERSONAS),
            "below_reference_min": None if is_ref else sum(sc(r) < min(refp[r["persona"]]) for r in rs),
            "mechanism": mech(rs)}


out["condition_records"] = {k: record(rs, is_ref=(k == "reference")) for k, rs in {**cond_runs, "memory_family": fam}.items()}

# ---- 2.5 name-argument audit ----
def audit(rs):
    groups = collections.defaultdict(lambda: {"calls": 0, "accepted": 0})
    plan_ok = 0
    for r in rs:
        for l in open(r["path"] + "/turns.jsonl"):
            t = json.loads(l)
            for call, x in zip(t.get("tool_calls") or [], t.get("tool_results") or []):
                if call["name"] == "add_event_todo":
                    a = call.get("args") or {}
                    k = next((kk for kk in ("name", "title", "event_name", "item") if kk in a), "none")
                    groups[k]["calls"] += 1
                    groups[k]["accepted"] += bool(x["ok"])
                elif call["name"] == "plan_series" and x["ok"]:
                    plan_ok += 1
    return {"arguments": {k: groups[k] for k in sorted(groups, key=lambda g: -groups[g]["calls"])},
            "plan_series_ok": plan_ok}


out["name_argument_audit"] = {k: audit(rs) for k, rs in
                              {"reference": ref, "memory_family": fam,
                               "openclaw_pro": cond_runs["openclaw_pro"], "hermes_pro": cond_runs["hermes_pro"]}.items()}

# ---- 2.6 dialogue size ----
def dtok(r):
    return sum(len(t.get("text") or "") for l in open(r["path"] + "/turns.jsonl")
               for t in [json.loads(l)] if t["speaker"] in ("user", "assistant")) / 4


ds = sorted(dtok(r) for r in M)
out["dialogue_tokens_est"] = {"min": ds[0], "median": (ds[len(ds) // 2 - 1] + ds[len(ds) // 2]) / 2, "max": ds[-1]}

json.dump(out, open(HERE / "results" / "harness_memory.json", "w"), indent=1, default=float)
for k, v in out["contrasts_vs_reference"].items():
    if isinstance(v, list):
        print(f"{k:50s} {v[0]:+.3f} [{v[1]:+.3f}, {v[2]:+.3f}]")
print("single-run sd %.3f | se of a difference of two 3-run means %.3f" % (sd_single, out["se_difference_of_two_3run_means"]))
h = out["hash_adjusted"]
print("hash-adjusted memory-vs-reference OLS: %+.3f (se %.3f, df %d) [%+.3f, %+.3f]" % (h["estimate"], h["se"], h["resid_df"], h["lo"], h["hi"]))
print("calls per executed event:", {k: round(v, 2) for k, v in out["calls_per_executed"].items()})
for k, v in out["mechanism"].items():
    print(f"{k:16s} calls {v['calls']:4d} executed {v['executed']:.1%} no-such {v['no_such_activity']:.1%} conflict {v['slot_conflict']:.1%} xhat {v['xhat_mae']:.3f}")
