# LongAgentEval Documentation

This is the documentation hub for **LongAgentEval** and its **UserSim** simulation engine. It consolidates the project overview, common commands, and paper/figure guide in one place. The specialized documents linked below remain the canonical references for their respective subsystems.

## Start here

- [Project overview and English quickstart](../README.md)
- [Anonymous manuscript (PDF)](../tex/paper/main.pdf)
- [UserSim documentation (Chinese)](../code/usersim/docs/README.md)
- [LaTeX and figure guide (Chinese)](../tex/README.md)
- [Development guide (Chinese)](../code/usersim/DEVELOPMENT.md)

## Repository layout

```text
code/usersim/       Simulation engine, agent adapters, CLI, web UI, and tests
code/usersim/docs/  Architecture, world, agent, and evaluation references
tex/paper/          Anonymous paper, supplementary material, and paper figures
tex/bench/          Frozen paper scoring, statistical analyses, and result JSON
tex/make_*.py       Figure-generation scripts
docs/assets/        Web-ready PNG exports used by the project README
data/               Local episode archives; not tracked by Git
```

## Common commands

Run these commands from `code/usersim/` after installing the project and configuring model providers as described in the [root README](../README.md#installation).

```bash
# Install the locked Python environment and analysis dependencies
uv sync --extra analysis

# Run the deterministic test suite; no LLM calls
pytest -q

# Run one live episode; consumes LLM tokens
python -m usersim run --days 30 --seed 42 --harness reference

# Compare harnesses over multiple seeds; consumes LLM tokens
python -m usersim bench \
  --groups reference,reference_nomem \
  --seeds 1-8 --days 30 --max-episodes 16

# Recompute diagnostics for an existing run; no LLM calls
python -m usersim eval runs/<run_id>

# Extend an existing live run; consumes LLM tokens
python -m usersim continue runs/<run_id> --extra-days 10

# Start the API server and built web UI
./start.sh
```

Every live run writes append-only JSONL logs and a run directory under `code/usersim/runs/` by default. The CLI `eval` command recomputes the engine's run diagnostics; the paper's WMR/UUS analysis is implemented separately under `tex/bench/`.

## System documentation

### Architecture and integration

| Document | Contents |
|---|---|
| [Architecture overview](../code/usersim/docs/architecture/overview.md) | Components, data flow, and dependency boundaries |
| [Message contracts](../code/usersim/docs/architecture/contracts.md) | Cross-component messages and log schemas |
| [Agent API](../code/usersim/docs/architecture/agent-api.md) | HTTP polling protocol and external-agent integration |
| [Assistant integration skill](../code/usersim/skills/usersim-assistant/SKILL.md) | Concrete assistant contract and polling instructions |

### World and simulated users

| Document | Contents |
|---|---|
| [World overview](../code/usersim/docs/world/overview.md) | State, time, dynamics, events, and settlement |
| [Event catalog](../code/usersim/docs/world/event-catalog.md) | Activities, venues, costs, and the economy |
| [Series events](../code/usersim/docs/world/series-events.md) | Multi-day events and their consequences |
| [Persona model](../code/usersim/docs/world/persona-model.md) | Big Five facets, preferences, and persona ground truth |
| [User agent](../code/usersim/docs/agents/user.md) | Intentions, expression, memory, and feedback |
| [Anthropomorphism](../code/usersim/docs/world/anthropomorphism.md) | Habituation, needs, and personality modulation |

### Assistants and evaluation

| Document | Contents |
|---|---|
| [Assistant agents](../code/usersim/docs/agents/assistant.md) | Harnesses, observations, tools, and implementations |
| [Benchmark protocol](../code/usersim/docs/evaluation/benchmark.md) | Pluggable evaluation, multiple seeds, and validity checks |
| [WMR and UUS](../code/usersim/docs/evaluation/wmr-uus.md) | Metric definitions, scenarios, and validity considerations |
| [Evaluator](../code/usersim/docs/evaluation/evaluator.md) | Offline diagnostics and report generation |

## Paper and figure guide

The paper uses **WMR** and **UUS** as separate outcomes. There is no combined headline score.

- `tex/paper/main.tex`: anonymous manuscript.
- `tex/paper/supplementary.tex`: supplementary material.
- `tex/paper/references.bib`: bibliography.
- `tex/paper/figs/`: PDF/SVG paper figures.
- `docs/assets/`: PNG exports of the same figures for GitHub.

Build the paper with LaTeX:

```bash
cd tex/paper
latexmk -pdf main.tex
latexmk -pdf supplementary.tex
```

The CVPR 2027 author kit supplies the current manuscript template; the template does not imply acceptance or publication.

### Main figures

| Figure | Source | Web export |
|---|---|---|
| System overview | `tex/paper/figs/fig1_system_overview.pdf` | `assets/system_overview.png` |
| Dialogue-to-state example | `tex/paper/figs/fig_example_episode.pdf` | `assets/fig_example_episode.png` |
| WMR/UUS computation | `tex/paper/figs/fig_metrics.pdf` | `assets/fig_metrics.png` |
| Overall assistant WMR | `tex/paper/figs/fig_overall.pdf` | `assets/fig_overall.png` |
| Booking and session drivers | `tex/paper/figs/fig_drivers.pdf` | `assets/fig_drivers.png` |
| Booking outcomes | `tex/paper/figs/fig_behavior.pdf` | `assets/fig_behavior.png` |
| Questionnaire agreement | `tex/paper/figs/fig_uus.pdf` | `assets/fig_uus.png` |
| Memory systems and complete agents | `tex/paper/figs/fig_harness.pdf` | `assets/fig_harness.png` |

### Frozen results and raw archives

The canonical paper analysis reads `tex/bench/frozen_edges.json` and writes aggregate outputs to `tex/bench/results/`. In particular:

- `run_benchmark.py`: area-based WMR, attribute decomposition, and frozen-threshold results.
- `overall.py`, `depth.py`, and `paired.py`: assistant effects, action drivers, and paired comparisons.
- `harness_memory.py`: memory-system, complete-agent, and ablation conditions.
- `uus_analysis.py`, `robustness.py`, and `validity.py`: questionnaire, sensitivity, and validity analyses.
- `results/benchmark_results.json`: frozen thresholds, reference policies, and headline scores.

Do **not** use `run_benchmark.py --recalibrate` for ordinary reproduction: recalibration changes the paper's frozen thresholds and results.

Raw run archives are excluded from version control. To recompute statistics from episodes, place the authors' archive at `data/runs20261116/` and review the loading and validity rules in [`tex/bench/common.py`](../tex/bench/common.py). The checked-in aggregate JSON files are sufficient to regenerate the main result figures without raw episodes:

```bash
# From the repository root, with numpy and matplotlib installed
python tex/make_drivers.py
```

Earlier scoring scripts and `data/wmr_scores.json` use an older 66-episode analysis and must not replace the frozen results in `tex/bench/results/`.

## Development and maintenance

- Follow the [development guide](../code/usersim/DEVELOPMENT.md) for environment, configuration, and test conventions.
- Follow the [contribution boundaries](../code/usersim/AGENT.md) before changing the engine.
- Keep the world and evaluator free of LLM calls; assistants receive only the observations allowed by their contracts.
- Preserve append-only, backward-compatible log schemas.
- Update the relevant documentation whenever behavior or paths change.
- Do not compare historical results with new runs unless their configuration hashes and scoring protocol are comparable.
