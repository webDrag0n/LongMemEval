"""Shared loading and validity rules for the benchmark analysis (reads data/runs20261116, 0 LLM).

A run is *valid* when
  - harness is demo:reference and all 120 slots are logged,
  - the user model is not gpt-5.4-nano (that user opens ~2-13 sessions per run, vs. a median of 66),
  - fewer than half of the assistant turns are the harness fallback template.
The failed runs the authors' pipeline already removed once (18 assistant runs answering only the
fallback template, 3 runs with 0 assistant turns) are present again in data/runs20261116; the
validity rule above excludes them, and data/_removed_failed_runs_20261115 stays unused.

One substitution: data/runs20261116/runs_deepseek_pro_user_4/gpt-5.6-luna_reference_outgoing_
programmer_pro_s42_d30_v3 was overwritten by a restarted run that stopped after 8 slots (the
complete 120-slot version is kept in data/runs20261115). SUBSTITUTE below maps that run to the
complete copy. It is DISABLED by default: enabling it adds one extra valid run, moving every count
by +1 (210 valid / 204 shared / 119 comparable / 56 development runs) and the paper's acceptance
numbers (recomputed in /tmp/ana/final, which excludes this run) no longer reproduce. All
results/*.json were generated with SUBSTITUTE_ACTIVE = False. Set SUBSTITUTE_ACTIVE = True to
read the complete copy (keep batch and run names unchanged).
"""
from __future__ import annotations

import collections
import json
import math
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "data" / "runs20261116"
SUBSTITUTE_ACTIVE = False
# assistants left out of every analysis (their runs stay in the archive and are skipped by load_runs)
EXCLUDED_ASSISTANTS = {"claude-opus-4.8"}
SUBSTITUTE = {
    ("runs_deepseek_pro_user_4", "gpt-5.6-luna_reference_outgoing_programmer_pro_s42_d30_v3"):
        HERE.parents[1] / "data" / "runs20261115" / "runs_deepseek_pro_user_4"
        / "gpt-5.6-luna_reference_outgoing_programmer_pro_s42_d30_v3",
}
DIMS = ("valence", "energy", "satiety", "stress")
PERSONAS = ("steady", "outgoing", "anxious")
PERSONA_OF = {"sensitive and anxious": "anxious", "warm and outgoing": "outgoing", "steady and reserved": "steady"}
ASSISTANT_NAME = {"deepseek-v4-flash-0731-auto": "deepseek-v4-flash", "Ali-DeepSeek-V4-Pro": "deepseek-v4-pro"}
USER_NAME = {"Ali-DeepSeek-V4-Pro": "ds-pro", "gemini-3-flash": "gemini-3-flash", "GLM-5.2": "glm-5.2",
             "qwen3.5-flash": "qwen3.5-flash", "gpt-5": "gpt-5", "gpt-5.6-luna": "gpt-5.6-luna",
             "gpt-5.4-nano": "gpt-5.4-nano"}
FALLBACK = "Got it. I'll sort the schedule out shortly."
# the authors' scoring intervals (health band plus tolerance 0.10); see paper_metrics.py
LIM = {"valence": (0.52, 1.0), "energy": (0.50, 1.0), "satiety": (0.40, 1.0), "stress": (0.0, 0.40)}


def mean(v):
    v = list(v)
    return sum(v) / len(v) if v else float("nan")


def in_band(x) -> bool:
    return all(LIM[d][0] <= x[d] <= LIM[d][1] for d in DIMS)


def wmr_count(X) -> float:
    """Author's WMR: share of slots with all four dimensions in band. X = {dim: [120 values]}."""
    return mean(in_band({d: X[d][i] for d in DIMS}) for i in range(len(X["stress"])))


def exo_signature(slots) -> tuple:
    """Template and disturbance events active in each slot; assistant bookings (R*) and series (SER*) excluded."""
    return tuple(tuple(sorted(i for i in s["active_event_ids"] if i[0] in "TD")) for s in slots)


def load_runs(complete_only: bool = True) -> list[dict]:
    out = []
    for batch in sorted(os.listdir(DATA)):
        bp = DATA / batch
        if not bp.is_dir():
            continue
        for run in sorted(os.listdir(bp)):
            p = bp / run
            # the restarted copy of this run in runs20261116 stops after 8 slots; SUBSTITUTE (when
            # active) points load_runs at the complete 1115 copy instead
            if SUBSTITUTE_ACTIVE:
                p = SUBSTITUTE.get((batch, run), p)
            if run.startswith("_") or not (p / "meta.json").exists() or not (p / "slots.jsonl").exists():
                continue
            m = json.loads((p / "meta.json").read_text())
            if not m.get("llm_overrides"):
                continue
            if ASSISTANT_NAME.get(m["llm_overrides"]["assistant"]["model"], m["llm_overrides"]["assistant"]["model"]) in EXCLUDED_ASSISTANTS:
                continue
            S = [json.loads(l) for l in (p / "slots.jsonl").read_text().splitlines()]
            if complete_only and len(S) != 120:
                continue
            q = p / "questionnaire.json"
            out.append(dict(
                batch=batch, run=run, path=str(p), meta=m, S=S,
                X={d: [s["x_after"][d] for s in S] for d in DIMS},
                uus=json.loads(q.read_text())["uus"] if q.exists() else None,
                user=USER_NAME.get(m["llm_overrides"]["user"]["model"], m["llm_overrides"]["user"]["model"]),
                asst=ASSISTANT_NAME.get(m["llm_overrides"]["assistant"]["model"], m["llm_overrides"]["assistant"]["model"]),
                harness=m.get("harness"), persona=PERSONA_OF[m["persona"]["personality"]],
                hash=m["config_hash"], started=m.get("started_at", ""),
            ))
    return out


def turn_stats(run: dict) -> dict:
    n_a = fb = n_s = 0
    sess = set()
    for l in open(run["path"] + "/turns.jsonl"):
        t = json.loads(l)
        if t.get("session_id"):
            sess.add(t["session_id"])
        if t["speaker"] == "assistant":
            n_a += 1
            fb += (t["text"] or "").strip() == FALLBACK
    return dict(n_assistant=n_a, n_fallback=fb, n_sessions=len(sess))


def valid_reference_runs() -> list[dict]:
    runs = [r for r in load_runs() if r["harness"] == "demo:reference" and r["user"] != "gpt-5.4-nano"]
    keep = []
    for r in runs:
        ts = turn_stats(r)
        r.update(ts)
        if ts["n_assistant"] > 0 and ts["n_fallback"] / ts["n_assistant"] < 0.5:
            keep.append(r)
    return keep
