#!/usr/bin/env python3
"""Compute WMR (well-being maintenance) for every archived episode.

WMR is a weighted mean of one score per state attribute. Each attribute score is the
exponential of that attribute's area outside its band:

    delta_{i,d}  = max(l_d - x_{i,d}, 0, x_{i,d} - u_d)    distance outside the band B_d = [l_d, u_d]
    A_d          = (1/n) * sum_i delta_{i,d}                area outside the band, per slot
    s_d          = exp(-A_d / tau)                          score of attribute d, in (0, 1]
    WMR          = sum_d w_d * s_d,   sum_d w_d = 1         weighted mean of the four scores

so WMR lies in (0, 1] and equals 1 exactly when no attribute ever leaves its band.
The scale tau = 0.10 and the weights w_d below are design choices (see WEIGHT).
x_i is the state at the end of slot i, i = 1..n. The bands come from palette.py (WMR_BAND).

Reads  data/{model,memory}_experiments/<run>/{slots.jsonl, meta.json, questionnaire.json}.
Writes data/wmr_scores.json, read by make_tables.py, make_figures.py and make_overview.py.

Run: python3 wmr_metrics.py
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from palette import STATE_ORDER, WMR_BAND  # noqa: E402

DATA = next(p for p in (HERE / "data", HERE.parent / "data")
            if (p / "model_experiments").is_dir())
OUT = DATA / "wmr_scores.json"
BATCHES = ("model_experiments", "memory_experiments")
TAU = 0.10           # scale of the exponential, in state units per slot
N_SLOTS = 120

# Importance weights. Stress is the attribute the world's perturbations hit directly and,
# with coefficient 0.55 in the valence equilibrium (Eq. 2), the largest driver of valence.
# Valence is the felt outcome the user experiences. Energy has coupling coefficient 0.35.
# Satiety has coupling 0.10 and is restored by routine meals. These are design choices.
WEIGHT = {"valence": 0.30, "energy": 0.20, "satiety": 0.10, "stress": 0.40}
assert set(WEIGHT) == set(STATE_ORDER) and abs(sum(WEIGHT.values()) - 1.0) < 1e-12
# Alternatives used to check that rankings do not hinge on the choice above.
ALTERNATIVE_WEIGHTS = {
    "equal": {d: 0.25 for d in STATE_ORDER},
    "coupling": {"valence": 0.0, "energy": 0.35, "satiety": 0.10, "stress": 0.55},
}


def depth(x: float, d: str, band=WMR_BAND) -> float:
    lo, hi = band[d]
    return max(lo - x, 0.0, x - hi)


def area_per_attribute(slots, band=WMR_BAND):
    assert len(slots) == N_SLOTS
    return {d: sum(depth(s["x_after"][d], d, band) for s in slots) / len(slots)
            for d in STATE_ORDER}


def wmr(areas, weight=WEIGHT):
    """Return (WMR, total area, per-attribute scores)."""
    per_attribute = {d: math.exp(-a / TAU) for d, a in areas.items()}
    return sum(weight[d] * per_attribute[d] for d in STATE_ORDER), sum(areas.values()), per_attribute


def load_episodes():
    """Every run directory, with UUS and harness read from the run's own files."""
    for batch in BATCHES:
        for run in sorted(p for p in (DATA / batch).iterdir() if p.is_dir()):
            meta = json.loads((run / "meta.json").read_text())
            assert meta["run_id"] == run.name
            q = run / "questionnaire.json"
            uus = json.loads(q.read_text())["uus"] if q.exists() else None
            slots = [json.loads(line) for line in (run / "slots.jsonl").read_text().splitlines()]
            yield batch, run.name, meta.get("harness"), uus, slots


def group_means(episodes, batch, weight):
    """Mean WMR per model (model batch) or per memory system (memory batch)."""
    groups: dict[str, list] = {}
    for e in episodes:
        if e["batch"] != batch:
            continue
        key = e["run_id"].split("_reference_")[0] if batch == "model_experiments" else e["harness"]
        if batch == "memory_experiments" and not key.startswith("demo:mem_"):
            continue
        groups.setdefault(key, []).append(wmr(e["area"], weight)[0])
    return {k: sum(v) / len(v) for k, v in groups.items()}


def main():
    episodes = []
    for batch, run_id, harness, uus, slots in load_episodes():
        areas = area_per_attribute(slots)
        score, total, per_attribute = wmr(areas)
        assert 0.0 < score <= 1.0 and (score == 1.0) == (total == 0.0)
        # A_d = (share of slots out of band in d) * (mean depth in those slots), per attribute
        out_share, mean_depth = {}, {}
        for d in STATE_ORDER:
            deep = [depth(s["x_after"][d], d) for s in slots]
            deep = [v for v in deep if v > 0]
            out_share[d] = len(deep) / N_SLOTS
            mean_depth[d] = sum(deep) / len(deep) if deep else 0.0
            assert abs(areas[d] - out_share[d] * mean_depth[d]) < 1e-12
        episodes.append({"batch": batch, "run_id": run_id, "harness": harness, "uus": uus,
                         "area": areas, "area_total": total, "wmr_by_attribute": per_attribute,
                         "wmr": score, "out_share": out_share, "mean_depth": mean_depth})
    # The ordering of models and of memory systems must not depend on the weights chosen.
    sensitivity = {}
    for batch in BATCHES:
        base = group_means(episodes, batch, WEIGHT)
        order = sorted(base, key=lambda k: -base[k])
        for name, w in ALTERNATIVE_WEIGHTS.items():
            alt = group_means(episodes, batch, w)
            assert sorted(alt, key=lambda k: -alt[k]) == order, (batch, name)
            sensitivity[f"{batch}:{name}"] = "same order"
    OUT.write_text(json.dumps({"definition": {"tau": TAU, "weight": WEIGHT, "bands": WMR_BAND,
                                              "state_sample": "x_after"},
                               "sensitivity": sensitivity, "episodes": episodes}, indent=1))
    s = sorted(e["wmr"] for e in episodes)
    print(f"wrote {OUT} ({len(episodes)} episodes)")
    print(f"WMR: min {s[0]:.3f}  median {s[len(s) // 2]:.3f}  max {s[-1]:.3f}; equal to 1: {sum(v == 1.0 for v in s)}")
    print("model and memory-system orders unchanged under equal weights and coupling weights")


if __name__ == "__main__":
    main()
