"""Single source of truth for figure colors and state intervals.

Every figure script in this directory imports its colors and intervals from
here. Do not write hex colors or band limits in a figure script; add them to
this module and to PALETTE.md first.

Rules
-----
* Roles (who acts) and state attributes (what is measured) never share a hue.
* Each state attribute has one hue in every figure. Its interval is drawn as a
  light tint of that hue and its curve in the full hue.
* Intervals are drawn at their true values on a shared axis, so they may
  overlap. Tints are translucent and each band edge is also drawn as a thin
  line in the attribute's hue.
"""

from __future__ import annotations

# --- neutrals ---------------------------------------------------------------
INK = "#172E43"      # text, axes, badges
MID = "#4F5D68"      # secondary text
ARROW = "#687B88"    # connectors
CONTROL = "#92A0AA"  # dialogue-free controls and other baselines
RULE = "#D7DEE3"     # hairlines and panel dividers
FAINT = "#EEF2F4"    # very light fills and grid

# --- roles ------------------------------------------------------------------
ROLE = {
    "user": "#006B67",       # also the persistent world in Figure 1
    "assistant": "#24558D",
    "execution": "#965000",  # tool calls and executed activities
}
ROLE_BG = {
    "user": "#E3F1EE",
    "assistant": "#E8EFF8",
    "execution": "#F7E8CF",
}
MEMORY = "#6F9BC9"       # assistants with an external memory: lighter assistant blue

# --- state attributes -------------------------------------------------------
STATE_ORDER = ("valence", "energy", "satiety", "stress")
STATE = {
    "valence": "#7E4BA8",  # purple
    "energy": "#7F9412",   # olive
    "satiety": "#2E8B57",  # green
    "stress": "#B6403A",   # red
}
BAND_ALPHA = 0.14        # opacity of an interval tint over white


def tint(color: str, amount: float) -> str:
    """Blend ``color`` with white; ``amount`` is the share of ``color``."""
    c = color.lstrip("#")
    r, g, b = (int(c[i:i + 2], 16) for i in (0, 2, 4))
    mix = lambda v: round(255 + (v - 255) * amount)  # noqa: E731
    return f"#{mix(r):02X}{mix(g):02X}{mix(b):02X}"


# --- intervals ---------------------------------------------------------------
# Target bands: Table 1, column "Target".
TARGET_BAND = {
    "valence": (0.72, 1.00),
    "energy": (0.70, 1.00),
    "satiety": (0.50, 0.90),
    "stress": (0.00, 0.30),
}

# WMR judgment bands: the intervals a slot's state is compared with.
# The valence and energy lower limits are the values that reproduce every
# archived WMR (33 of 33 episodes, per-dimension and joint, state read after
# each slot). Table 1 of the manuscript prints 0.62 and 0.60 for these two
# limits, which reproduce only 1 of 33 episodes; keep the two in agreement.
# The satiety lower limit cannot be identified from the archive (any value up
# to 0.56 gives the same scores), so it keeps the Table 1 value.
WMR_BAND = {
    "valence": (0.52, 1.00),
    "energy": (0.50, 1.00),
    "satiety": (0.40, 1.00),
    "stress": (0.00, 0.40),
}

# Healthy sides used by the paper's WMR (area score): the one-sided edges calibrated once
# and frozen in bench/frozen_edges.json (Table 1 of the paper). Figures that show the
# healthy side of an attribute draw these; WMR_BAND above belongs to the older count-based score.
import json as _json
from pathlib import Path as _Path

_EDGE = _json.loads((_Path(__file__).resolve().parent / "bench" / "frozen_edges.json").read_text())
SCORE_BAND = {
    "valence": (_EDGE["valence"], 1.00),
    "energy": (_EDGE["energy"], 1.00),
    "satiety": (_EDGE["satiety"], 1.00),
    "stress": (0.00, _EDGE["stress"]),
}
