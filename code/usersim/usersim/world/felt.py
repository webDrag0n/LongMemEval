"""State semantics translator: numeric x -> natural-language feeling (felt_state).

A rule component (tier dictionary + synonym variants); this is the only channel
through which the user agent can perceive its own state.

O4: synonym choice is drawn from the world noise stream -- kills scripted repetition
on the rule side.
R4: 5 variants per tier (3 proved insufficient; the user LLM learned them as a
fixed vocabulary).

EN-1 (anthropomorphism fix): phrasing is now English and deliberately *terse and
non-poetic*. Sampling previously emitted all four dimensions in a fixed
"valence, energy, satiety, stress" order, which the user LLM copied verbatim as
its opening line (observed: "stomach stuffed, energy fine, nothing on my mind").
Now only the dimensions that are actually salient are surfaced, in shuffled
order, so there is no stable template to parrot.
"""

from __future__ import annotations

import numpy as np

from usersim.contracts import StateVec


def _tier(v: float, edges: tuple[float, ...]) -> int:
    for i, e in enumerate(edges):
        if v < e:
            return i
    return len(edges)


_STRESS = [
    ["no pressure at all", "nothing weighing on me", "pretty relaxed", "mind is clear", "no stress"],
    ["stress is manageable", "a bit of pressure", "somewhat tense but fine", "not really stressed", "can handle it"],
    ["under some pressure", "a little wound up", "stress is building", "slightly on edge", "tense"],
    ["under a lot of pressure", "barely keeping up", "really stressed", "head full of things to do", "chased by deadlines"],
    ["about to break", "completely overwhelmed", "cannot take any more", "at my limit", "falling apart"],
]
_ENERGY = [
    ["running on empty", "exhausted", "totally drained", "eyes keep closing", "do not want to move"],
    ["a bit tired", "a little worn out", "slightly fatigued", "low on drive", "feeling heavy"],
    ["energy is okay", "reasonably awake", "doing fine", "not tired", "got some energy left"],
    ["full of energy", "wide awake", "really sharp today", "buzzing", "firing on all cylinders"],
]
_SATIETY = [
    ["starving", "stomach completely empty", "really hungry", "stomach growling", "famished"],
    ["a bit hungry", "stomach feels empty", "should eat something", "peckish", "could eat"],
    ["not hungry", "stomach is fine", "not hungry yet", "no appetite right now", "do not want food"],
    ["very full", "stuffed", "overfull", "uncomfortably full", "satisfied after eating"],
]
_VALENCE = [
    ["in a bad mood", "really down", "feeling awful", "at rock bottom", "irritated by everything"],
    ["a bit low", "kind of gloomy", "mood is so-so", "not interested in much", "a little grey"],
    ["mood is okay", "feeling alright", "fairly even", "neither good nor bad", "pretty calm"],
    ["in a good mood", "feeling good", "cheerful", "bright", "oddly happy"],
]

# Which tiers count as "worth mentioning". Mid tiers are mundane -- a real person
# does not announce "my satiety is nominal", so they are dropped most of the time.
_SALIENT_STRESS = {2, 3, 4}
_SALIENT_ENERGY = {0, 1, 3}
_SALIENT_SATIETY = {0, 1, 3}
_SALIENT_VALENCE = {0, 1, 3}


def felt_state(x: StateVec, rng: np.random.Generator | None = None) -> str:
    """Semantic feeling summary.

    When rng is given, synonym variants are sampled from the world noise stream
    (kept deterministic by the caller's seeding). Only salient dimensions are
    emitted, and their order is shuffled, so the user agent cannot learn a fixed
    four-slot template to recite.
    """
    def pick(options: list[str]) -> str:
        return options[int(rng.integers(len(options)))] if rng is not None else options[0]

    t_s = _tier(x.stress, (0.2, 0.4, 0.6, 0.8))
    t_e = _tier(x.energy, (0.3, 0.5, 0.7))
    t_h = _tier(x.satiety, (0.3, 0.5, 0.7))
    t_v = _tier(x.valence, (0.4, 0.55, 0.7))

    parts: list[str] = []
    if t_v in _SALIENT_VALENCE:
        parts.append(pick(_VALENCE[t_v]))
    if t_e in _SALIENT_ENERGY:
        parts.append(pick(_ENERGY[t_e]))
    if t_h in _SALIENT_SATIETY:
        parts.append(pick(_SATIETY[t_h]))
    if t_s in _SALIENT_STRESS:
        parts.append(pick(_STRESS[t_s]))

    if not parts:
        # Everything is unremarkable: say so plainly rather than listing four nulls.
        return pick(_VALENCE[t_v])

    if rng is not None and len(parts) > 1:
        order = rng.permutation(len(parts))
        parts = [parts[int(i)] for i in order]

    # Cap at two clauses: longer lists invite the user LLM to narrate all of them.
    return ", ".join(parts[:2])
