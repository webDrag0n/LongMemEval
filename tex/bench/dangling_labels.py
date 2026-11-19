"""Lost-booking hand labels for the sampled confirmed dangling offers.

Reads results/dangling_hand_labels.json (50 offers sampled from the 392 confirmed
dangling offers of the 203 shared-timeline runs; labels by an LLM in a single pass,
to be re-labelled by an author before submission), prints the count of lost bookings
per assistant and in total, and stores them under "dangling_hand_labels" in
results/depth.json. Run after depth.py. 0 LLM.
"""
import collections
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

d = json.load(open(HERE / "results" / "dangling_hand_labels.json"))
items = d["items"]

per = collections.defaultdict(lambda: [0, 0])
for x in items:
    per[x["assistant"]][0] += int(x["lost_booking"])
    per[x["assistant"]][1] += 1

print("dangling hand labels (lost bookings / sampled), labeler: %s" % d["labeler"])
total = [0, 0]
for a in sorted(per):
    lost, n = per[a]
    total[0] += lost
    total[1] += n
    print("   %-18s %d of %d" % (a, lost, n))
print("   %-18s %d of %d" % ("TOTAL", total[0], total[1]))

res_path = HERE / "results" / "depth.json"
out = json.load(open(res_path))
out["dangling_hand_labels"] = {
    "labeler": d["labeler"], "sampling": d["sampling"], "lost": total[0], "n": total[1],
    "by_assistant": {a: {"lost": v[0], "n": v[1]} for a, v in sorted(per.items())}}
json.dump(out, open(res_path, "w"), indent=1, ensure_ascii=False)
print("wrote results/depth.json under dangling_hand_labels")
sys.exit(0)
