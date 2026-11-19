"""Paired comparison of assistants over (user line x persona) cells, and the other numbers the text quotes."""
import sys, json, collections, itertools, math, random
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
from common import *
from score import *
res = json.load(open(HERE / "results" / "benchmark_results.json")); THR = res["thresholds"]; COMP = res["comparable"]; USERS = [res["dev_user"]] + res["held_out"]
R = valid_reference_runs()
dom = {p: collections.Counter(exo_signature(r["S"]) for r in R if r["persona"] == p).most_common(1)[0][0] for p in PERSONAS}
R = [r for r in R if exo_signature(r["S"]) == dom[r["persona"]]]; C = [r for r in R if r["asst"] in COMP]
sc = lambda r: score(r["X"], THR)
# runs per cell on the development line
print("runs per (assistant, persona) on the development line:")
for a in COMP: print("  %-17s" % a, {p: sum(1 for r in C if r["user"] == res["dev_user"] and r["asst"] == a and r["persona"] == p) for p in PERSONAS})
# cell scores
cell = {(u, p, a): mean(sc(r) for r in C if r["user"] == u and r["persona"] == p and r["asst"] == a) for u in USERS for p in PERSONAS for a in COMP}
cells = [(u, p) for u in USERS for p in PERSONAS]
print("\npaired differences over %d (user line, persona) cells; 'wins' = cells in which the first assistant scores higher" % len(cells))
def sign_p(k, n): return min(1.0, 2 * sum(math.comb(n, i) for i in range(0, min(k, n - k) + 1)) / 2 ** n)
rows = []
for a, b in itertools.combinations(sorted(COMP, key=lambda x: -mean(cell[(u, p, x)] for u, p in cells)), 2):
    d = [cell[(u, p, a)] - cell[(u, p, b)] for u, p in cells]; w = sum(x > 0 for x in d)
    random.seed(3); bs = sorted(mean(random.choice(d) for _ in d) for _ in range(4000)); lo, hi = bs[100], bs[3899]
    rows.append((a, b, mean(d), lo, hi, w, sign_p(w, len(d))))
    print(f"  {a:17s} vs {b:17s}: mean diff {mean(d):+.3f} [{lo:+.3f}, {hi:+.3f}] | wins {w:2d}/12 | sign test p {sign_p(w, len(d)):.3f}")
sep = [r for r in rows if r[3] > 0 or r[4] < 0]
print("pairs whose paired-cell bootstrap interval excludes 0: %d of %d" % (len(sep), len(rows)))
print("pairs with a sign-test p < 0.05 (>=10 of 12 cells): %d of %d" % (sum(r[6] < 0.05 for r in rows), len(rows)))
# UUS vs the area score over the valid comparable and all valid runs with a questionnaire
def rank(v):
    o = sorted(range(len(v)), key=v.__getitem__); r = [0.0] * len(v); i = 0
    while i < len(o):
        j = i
        while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]: j += 1
        for k in range(i, j + 1): r[o[k]] = (i + j) / 2 + 1
        i = j + 1
    return r
def sp(a, b):
    ra, rb = rank(a), rank(b); ma, mb = mean(ra), mean(rb); d = math.sqrt(sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb)); return sum((x - ma) * (y - mb) for x, y in zip(ra, rb)) / d
Q = [r for r in R if r["uus"] is not None]
print("\nUUS vs area-score WMR, Spearman: all valid runs with a questionnaire (n=%d): %+.2f | comparable set (n=%d): %+.2f" % (len(Q), sp([r["uus"] for r in Q], [sc(r) for r in Q]), len([r for r in Q if r["asst"] in COMP]), sp([r["uus"] for r in Q if r["asst"] in COMP], [sc(r) for r in Q if r["asst"] in COMP])))
# assistant-level: mean UUS vs mean WMR over the 5 comparable assistants
print("assistant-level (5 assistants): Spearman of mean UUS vs mean WMR: %+.2f" % sp([mean(r["uus"] for r in Q if r["asst"] == a) for a in COMP], [mean(sc(r) for r in Q if r["asst"] == a) for a in COMP]))
# nano on the development line by persona, new score, for Figure 1(c)
print("\ngpt-5.4-nano on the development line, new score by persona:", {p: [round(sc(r), 3) for r in C if r["asst"] == "gpt-5.4-nano" and r["user"] == res["dev_user"] and r["persona"] == p] for p in PERSONAS})
# which config files differ between system hashes
meta = collections.defaultdict(set)
for r in load_runs():
    a = r["meta"].get("artifact_hashes") or {}; meta[r["hash"][:6]].add((a.get("llm"), a.get("balance"), a.get("catalog"), a.get("prompts")))
print("\nper system hash: distinct (llm, balance, catalog, prompts) hashes:", {h: sorted(v) for h, v in meta.items()})
json.dump([{"a": a, "b": b, "diff": d, "lo": lo, "hi": hi, "wins": w, "p": p} for a, b, d, lo, hi, w, p in rows], open(HERE / "results" / "paired.json", "w"), indent=1)
