"""Area-based maintenance score (WMR-area) and its calibration.

Per attribute d the score is   s_d = exp(-A_d / tau),   A_d = mean over slots of the distance outside a ONE-SIDED band:
    valence, energy, satiety:  band [x_d, 1]   (distance = max(x_d - value, 0))
    stress:                    band [0, x_d]   (distance = max(value - x_d, 0))
The overall score combines the four attribute scores over THREE channels with equal weight:
    Affect  = (q_valence + q_stress) / 2      (valence and stress are almost the same signal on
                                               these data: residual correlation 0.97 after removing
                                               assistant and cell effects, so a per-attribute weighting
                                               double-counts one channel)
    WMR-area = (Affect + q_energy + q_satiety) / 3
             = weights (1/6, 1/3, 1/3, 1/6) on (valence, energy, satiety, stress).
This is a structural choice, not a fit; WEIGHT_V1 below keeps the first version of the paper's
weights (0.30/0.20/0.10/0.40) as a sensitivity variant.

Only the one free end of each band (x_d) is a parameter. It is calibrated on a DEVELOPMENT subset so that the mean
attribute score over assistants is TARGET (0.5); the thresholds are then frozen and applied unchanged to the
held-out user lines. tau and the weights are design choices, not fitted.
"""
from __future__ import annotations

import math

from common import DIMS, mean

TAU = 0.10
TARGET = 0.5
WEIGHT = {"valence": 1/6, "energy": 1/3, "satiety": 1/3, "stress": 1/6}
WEIGHT_V1 = {"valence": 0.30, "energy": 0.20, "satiety": 0.10, "stress": 0.40}  # weights of the first version of the paper, kept for the sensitivity table
POSITIVE = {"valence": True, "energy": True, "satiety": True, "stress": False}
assert abs(sum(WEIGHT.values()) - 1.0) < 1e-12 and set(WEIGHT) == set(DIMS)


def distance(value: float, d: str, x: float) -> float:
    return max(x - value, 0.0) if POSITIVE[d] else max(value - x, 0.0)


def attr_area(X, d: str, x: float) -> float:
    return mean(distance(v, d, x) for v in X[d])


def attr_score(X, d: str, x: float, tau: float = TAU) -> float:
    return math.exp(-attr_area(X, d, x) / tau)


def score(X, thr: dict, weight: dict = WEIGHT, tau: float = TAU) -> float:
    return sum(weight[d] * attr_score(X, d, thr[d], tau) for d in DIMS)


def attr_scores(X, thr: dict, tau: float = TAU) -> dict:
    return {d: attr_score(X, d, thr[d], tau) for d in DIMS}


def balanced_mean(runs, fn) -> float:
    """Mean over personas of the mean over runs inside a persona (each persona counts once)."""
    by: dict[str, list] = {}
    for r in runs:
        by.setdefault(r["persona"], []).append(fn(r))
    return mean(mean(v) for v in by.values())


def calibrate(groups: dict[str, list], tau: float = TAU, target: float = TARGET) -> dict:
    """groups: assistant -> runs. Returns thr with mean_a(persona-balanced attribute score) == target for every attribute."""
    thr = {}
    for d in DIMS:
        lo, hi = 0.0, 1.0
        for _ in range(60):
            mid = (lo + hi) / 2
            m = mean(balanced_mean(rs, lambda r: attr_score(r["X"], d, mid, tau)) for rs in groups.values())
            # positive attributes: a higher threshold lowers the score; stress: a higher threshold raises it
            too_high = m > target
            if POSITIVE[d]:
                lo, hi = (mid, hi) if too_high else (lo, mid)
            else:
                lo, hi = (lo, mid) if too_high else (mid, hi)
        thr[d] = (lo + hi) / 2
    return thr
