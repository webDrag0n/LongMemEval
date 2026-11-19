"""Questionnaire (UUS) analysis on the valid comparable runs, plus dialogue-free controls."""
import sys, json, collections, itertools
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
from common import *
res = json.load(open(HERE / "results" / "benchmark_results.json")); COMP = res["comparable"]
R = valid_reference_runs()
dom = {p: collections.Counter(exo_signature(r["S"]) for r in R if r["persona"] == p).most_common(1)[0][0] for p in PERSONAS}
R = [r for r in R if exo_signature(r["S"]) == dom[r["persona"]]]; C = [r for r in R if r["asst"] in COMP and r["uus"] is not None]
for r in C: r["Q"] = json.load(open(r["path"] + "/questionnaire.json"))
items = sorted(C[0]["Q"]["user_answers"]); print("comparable runs with a questionnaire:", len(C), "of", sum(1 for r in R if r["asst"] in COMP))
asst = mean(r["uus"] for r in C) / 100
alwaysA = mean(mean(r["Q"]["user_answers"][i] == "A" for i in items) for r in C)
# leave-one-user-line-out prior: for an episode of user line U, answer each item with the modal key among runs of OTHER user lines (same persona)
def prior(r, same_persona=True):
    peers = [o for o in C if o["user"] != r["user"] and (o["persona"] == r["persona"] or not same_persona)]
    hit = 0
    for i in items:
        c = collections.Counter(o["Q"]["user_answers"][i] for o in peers); top = max(c.values()); g = sorted(k for k, v in c.items() if v == top)[0]
        hit += g == r["Q"]["user_answers"][i]
    return hit / len(items)
pr_persona = mean(prior(r) for r in C); pr_global = mean(prior(r, False) for r in C)
print("assistant %.1f%% | always A %.1f%% | item prior from other user lines, any persona %.1f%% | same persona %.1f%% | random 25%%" % (100 * asst, 100 * alwaysA, 100 * pr_global, 100 * pr_persona))
beat = sum(r["uus"] / 100 > mean(r["Q"]["user_answers"][i] == "A" for i in items) for r in C)
print("runs whose assistant answers beat their own always-A score:", beat, "of", len(C))
by = collections.defaultdict(list)
for r in C: by[r["asst"]].append(r["uus"])
print("UUS by assistant:", {a: round(mean(v), 1) for a, v in sorted(by.items(), key=lambda kv: -mean(kv[1]))})
# the key varies across runs: share of items whose key is not constant within a (persona, user line)
var = []
for u in {r["user"] for r in C}:
    for p in PERSONAS:
        rs = [r for r in C if r["user"] == u and r["persona"] == p]
        if len(rs) > 1: var.append(mean(len({r["Q"]["user_answers"][i] for r in rs}) > 1 for i in items))
print("items whose key differs between runs of the same (user line, persona): %.0f%% on average over %d groups" % (100 * mean(var), len(var)))
# the same quantities over ALL valid runs with a questionnaire (every assistant and user line)
A = [r for r in R if r["uus"] is not None]
for r in A:
    r["Q"] = json.load(open(r["path"] + "/questionnaire.json"))
asst_a = mean(r["uus"] for r in A) / 100
alwaysA_a = mean(mean(r["Q"]["user_answers"][i] == "A" for i in items) for r in A)


def prior_a(r, same_persona=True):
    peers = [o for o in A if o["user"] != r["user"] and (o["persona"] == r["persona"] or not same_persona)]
    hit = 0
    for i in items:
        c = collections.Counter(o["Q"]["user_answers"][i] for o in peers)
        top = max(c.values())
        g = sorted(k for k, v in c.items() if v == top)[0]
        hit += g == r["Q"]["user_answers"][i]
    return hit / len(items)


pr_persona_a = mean(prior_a(r) for r in A)
pr_global_a = mean(prior_a(r, False) for r in A)
beat_a = sum(r["uus"] / 100 > mean(r["Q"]["user_answers"][i] == "A" for i in items) for r in A)
print("all %d valid runs with a questionnaire: assistant %.1f%% | always A %.1f%% | prior other lines any persona %.1f%% |"
      " same persona %.1f%% | beat own always-A: %d of %d"
      % (len(A), 100 * asst_a, 100 * alwaysA_a, 100 * pr_global_a, 100 * pr_persona_a, beat_a, len(A)))
json.dump({"n": len(C), "assistant": asst, "always_a": alwaysA, "prior_any": pr_global, "prior_persona": pr_persona,
           "beat_always_a": beat, "key_varies": mean(var),
           "all_valid": {"n": len(A), "assistant": asst_a, "always_a": alwaysA_a, "prior_any": pr_global_a,
                         "prior_persona": pr_persona_a, "beat_always_a": beat_a}},
          open(HERE / "results" / "uus.json", "w"), indent=1)
