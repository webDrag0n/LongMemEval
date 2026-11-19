"""Reference trajectories that need no LLM: replay the rule-based world offline (seed 42, 30 days).

floor   : the assistant never books anything. Verified against archived runs in which no activity was ever
          booked: the replay reproduces every x_after of all 120 slots exactly (max deviation 0).
oracle  : a rule controller that READS THE TRUE STATE (which no assistant can) and books the catalogue action with
          the largest effect on the worst gap, using only add_event_todo. It is a reference, not an upper bound:
          it ignores habituation and the user's preferences.
Both use the world's own code (code/usersim), so they see exactly the external events the archived runs saw.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[2] / "code" / "usersim"
ARCH = "高压互联网从业者"
PERS = {"steady": "steady and reserved", "outgoing": "warm and outgoing", "anxious": "sensitive and anxious"}
_DIMS = ("valence", "energy", "satiety", "stress")


def _world_cls():
    if str(CODE) not in sys.path:
        sys.path.insert(0, str(CODE))
    os.chdir(CODE)  # the world reads config/ relative to the code root
    from usersim.config import load_system_config
    from usersim.world.world import World
    return World, load_system_config()


def run_world(persona: str, controller=None, seed: int = 42, days: int = 30):
    World, cfg = _world_cls()
    w = World(seed=seed, days=days, cfg=cfg, archetype=ARCH, personality=PERS[persona])
    X = {d: [] for d in _DIMS}
    booked = 0
    for t in range(days * 4):
        if controller is not None:
            booked += controller(w, t) or 0
        st = w.step_slot()
        for d in _DIMS:
            X[d].append(getattr(st.x_after, d))
    return X, booked


def make_oracle(thr: dict, weight: dict, keep_balance: float = 150.0, min_gain: float = 0.004):
    """Reference controller that reads the TRUE state. Each slot it evaluates every affordable catalogue action
    one step ahead (using the action's own effect vector, no habituation or preference modifiers, which it does not
    know) and books the one that most reduces the weighted shortfall against the thresholds `thr`, if the gain
    exceeds `min_gain`. It never lets the balance fall below `keep_balance`. It is a reference point, not a bound."""
    from usersim.world.catalog import affordable_variants

    def shortfall(x):
        return sum(weight[d] * (max(thr[d] - x[d], 0.0) if d != "stress" else max(x[d] - thr[d], 0.0)) for d in _DIMS)

    def ctrl(w, t):
        x = {d: getattr(w.x, d) for d in _DIMS}
        base, best = shortfall(x), None
        for a, v in affordable_variants(max(0.0, w.money)):
            if float(v.get("cost", 0)) > max(0.0, w.money - keep_balance):
                continue
            y = {}
            for d in _DIMS:
                e = v["effect"].get(d, 0)
                nxt = x[d] + ((e["pull"][0] - x[d]) * e["pull"][1] if isinstance(e, dict) and "pull" in e
                              else float(e) / max(1, int(v.get("span", 1))))
                y[d] = min(1.0, max(0.0, nxt))
            gain = base - shortfall(y)
            if gain > min_gain and (best is None or gain > best[0]):
                best = (gain, a["action"], v.get("location") or v.get("name", ""))
        if best is None:
            return 0
        return int(w.add_event_todo(name=best[1], day_offset=0, slot=w.slot, goal="oracle", effect={}, location=best[2]).ok)

    return ctrl
