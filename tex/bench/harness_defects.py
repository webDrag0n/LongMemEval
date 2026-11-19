"""Harness defect statistics over the 209 valid reference-harness runs. Writes
results/harness_defects.json. 0 LLM.

(a) User utterances (speaker "user" rows in turns.jsonl) and how many of them match the
    felt-state lookup tables of the reference tracker. The tracker module is loaded with
    importlib from its file path; a hit is any dimension matching (_STRESS_TIERS,
    _ENERGY_TIERS, _SATIETY_TIERS, _VALENCE_TIERS via its _lookup).
(b) Booking calls (add_event_todo) and the number of accepted bookings whose event goal
    contains the character 恢复, with their activity names.

The schedule-hint statistic (83%) is NOT recomputed: the hint is not logged, so it
cannot be recomputed from the archive.
"""
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import valid_reference_runs  # noqa: E402

R = valid_reference_runs()

# (a) felt-state lookup hits
TRACKER = HERE.parents[1] / "code" / "usersim" / "agents" / "assistant" / "reference" / "state_tracker.py"
spec = importlib.util.spec_from_file_location("state_tracker", TRACKER)
st = importlib.util.module_from_spec(spec)
spec.loader.exec_module(st)
TIERS = [st._STRESS_TIERS, st._ENERGY_TIERS, st._SATIETY_TIERS, st._VALENCE_TIERS]

utterances = 0
hits = 0
for r in R:
    for line in open(r["path"] + "/turns.jsonl"):
        t = json.loads(line)
        if t["speaker"] != "user":
            continue
        utterances += 1
        text = t.get("text") or ""
        if any(st._lookup(text, tiers) is not None for tiers in TIERS):
            hits += 1
print("user utterances in the %d valid reference-harness runs: %d | felt-lookup hits: %d" % (len(R), utterances, hits))

# (b) booking calls and the 恢复 goal signature of the Chinese-keyword fallback path
calls = 0
recovery = 0
recovery_names = {}
for r in R:
    for line in open(r["path"] + "/turns.jsonl"):
        t = json.loads(line)
        for call, x in zip(t.get("tool_calls") or [], t.get("tool_results") or []):
            if call["name"] != "add_event_todo":
                continue
            calls += 1
            if x["ok"] and "恢复" in (x["payload"]["event"].get("goal") or ""):
                recovery += 1
                name = x["payload"]["event"].get("name")
                recovery_names[name] = recovery_names.get(name, 0) + 1
print("booking calls: %d | accepted with 恢复 in the goal: %d (%.1f%% of calls) | activities: %s"
      % (calls, recovery, 100 * recovery / calls, recovery_names))
print("note: the schedule-hint statistic (83%) is not recomputed; the hint is not logged.")

out = {
    "n_valid_runs": len(R),
    "utterances": utterances,
    "felt_lookup_hits": hits,
    "booking_calls": calls,
    "recovery_goal_bookings": recovery,
    "recovery_goal_share": recovery / calls,
    "recovery_goal_activities": recovery_names,
    "schedule_hint_note": ("the schedule-hint statistic (83%) comes from the earlier analysis of 197 runs "
                           "and was not recomputed on the current archive because the hint is not logged"),
}
json.dump(out, open(HERE / "results" / "harness_defects.json", "w"), indent=1)
print("wrote results/harness_defects.json")
