# Figure palette

All figure scripts import from `palette.py`. This file explains the choices.

## Roles (who acts)

| Role | Color | Used for |
|---|---|---|
| user | `#006B67` teal | simulated user, persistent world (Figure 1), user bubbles |
| assistant | `#24558D` blue | assistant, assistant-model bars |
| tool / execution | `#965000` amber | tool calls, executed activities, the "dinner" contribution, the bookings dose-response curve |
| memory systems | `#6F9BC9` light blue | assistants with an external memory system |
| controls | `#92A0AA` gray | dialogue-free baselines |

Light backgrounds for boxes and bubbles are in `ROLE_BG`.

## State attributes (what is measured)

| Attribute | Color |
|---|---|
| valence | `#7E4BA8` purple |
| energy | `#7F9412` olive |
| satiety | `#2E8B57` green |
| stress | `#B6403A` red |

## Rules

1. Roles and attributes never share a hue.
2. One hue per attribute in every figure, table label and caption.
3. An attribute's interval is a light tint of its hue; its curve is the full hue.
4. Intervals are drawn at their true values on one shared axis and may overlap.
   Tints are translucent, and each finite band edge is a thin line in the same hue.
5. Marker fill: filled = inside the attribute's own interval, white = outside.
6. A quantity derived from one attribute (for example the cumulative stress
   deviation) uses that attribute's hue or the neutral ink, never another hue.

Known risk: teal (user) and green (satiety) are close in hue. They are never
the same object in one panel, and teal is much darker than the satiety tints.

## Intervals

`WMR_BAND` in `palette.py` holds the limits the scores were computed with.
Its valence and energy lower limits (0.52, 0.50) differ from Table 1 of the
manuscript (0.62, 0.60). See the comment in `palette.py`.

## Adding a figure

Import colors and intervals from `palette.py`, label attributes in their hue,
and add any new role or hue to `palette.py` and this file first.

`SCORE_BAND` in `palette.py` holds the healthy sides of the paper's area-based WMR (the frozen edges in `bench/frozen_edges.json`, Table 1). Figures that show a healthy side draw these. `WMR_BAND` belongs to the older count-based score and is no longer used by the example figure.

## One scheme for every figure (2026-11-17)

- Assistant blue is for anything that belongs to the assistant or its score: bars of assistants, the WMR and UUS result boxes. Lighter blue (`MEMORY`) is for memory systems and for per-run points that belong to assistants.
- Teal (user) is only used for the simulated user and the persistent world, never for assistant runs.
- Reference levels (floor, oracle, reference harness, random guess, controls) are neutral gray or ink, dashed for levels.
- Every bar of an assistant, a memory system or a booking outcome is assistant blue (`ROLE["assistant"]`), with tints of it for the other categories of a stacked bar. Controls are gray. Amber is for tool calls and the bookings curve. State hues are only used for the four attributes.
- `make_metrics_figure.py` builds `fig_metrics.pdf` and follows these rules.
