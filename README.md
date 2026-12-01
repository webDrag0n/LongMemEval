<div align="center">

# LongAgentEval

### Evaluating User Understanding and Action in Long-Term Personal Assistants

[![Paper](https://img.shields.io/badge/Paper-Anonymous_Manuscript-B31B1B.svg)](tex/paper/main.pdf)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg?logo=python&logoColor=white)](code/usersim/pyproject.toml)
[![Documentation](https://img.shields.io/badge/Docs-Project_Guide-2E8B57.svg)](docs/README.md)
[![License](https://img.shields.io/badge/License-TBD-lightgrey.svg)](#license)

[Paper](tex/paper/main.pdf) · [Documentation](docs/README.md) · [Benchmark Protocol](code/usersim/docs/evaluation/benchmark.md) · [Agent Integration](code/usersim/skills/usersim-assistant/SKILL.md) · [Frozen Results](tex/bench/results/benchmark_results.json)

</div>

**LongAgentEval** is an executable benchmark for long-term personal assistants. An assistant interacts with an LLM-simulated user for **30 simulated days**, while a rule-based world executes its bookings and updates a persistent user state. The benchmark reports **Well-being Maintenance Rate (WMR)** and **User Understanding Score (UUS)** separately from structured logs—no LLM judge rates the assistant's behavior.

## Why LongAgentEval?

- **Consequences, not just conversation.** Executed activities change valence, energy, satiety, and stress. A reassuring reply without a valid action does not count as a successful intervention.
- **Computed, not judged.** Explicit world rules determine action effects; WMR is recomputed from logged states and UUS uses exact questionnaire-answer matches.
- **Longitudinal and interactive.** Each run contains 120 time slots across 30 days, with persistent state, schedules, budgets, external events, and habituation.
- **System-level evaluation.** Evaluate a model together with its memory, tools, and harness, or connect a complete external agent through the HTTP protocol.

<img src="docs/assets/system_overview.png" alt="LongAgentEval system overview: fixed-history and task-level evaluation, the interactive rule-based world, and log-based outcomes" width="100%">

*Figure 1. LongAgentEval connects dialogue, executable actions, and their later effects on the simulated user. The numerical state remains evaluator-only; the user receives a verbal felt-state description.*

## Benchmark Design

| Component | Protocol |
|---|---|
| Horizon | 30 days × 4 slots per day = 120 scored state transitions |
| Simulated user | An LLM user with a structured persona, preferences, intentions, and verbal felt-state observations |
| Persistent state | Valence, energy, satiety, and stress, updated by drift, events, executed activities, and coupling |
| System under test | A language model plus its harness, memory, and tools; complete agents can also run as shipped |
| Assistant actions | Clarify, search activities, book, cancel, reschedule, plan series events, and set reminders |
| Evaluation | WMR and UUS reported separately, plus action-level diagnostics from append-only logs |

<details>
<summary><strong>See one booking propagate from dialogue to a later state change</strong></summary>

<br>

<img src="docs/assets/fig_example_episode.png" alt="An archived episode showing dialogue and tool calls, the resulting world-state trajectory, and the numerical state update when dinner executes" width="100%">

*Figure 2. An archived episode traces a booking from the conversation to its execution and state update. It also shows why a verbal confirmation alone is insufficient evidence of a successful action.*

</details>

### Metrics

**Well-being Maintenance Rate (WMR)** measures both how far and how long each state attribute stays outside its healthy range. For attribute \(d\), the mean violation depth is \(A_d\), its score is \(q_d=e^{-A_d/\tau}\) with \(\tau=0.10\), and WMR is the weighted mean \(\sum_d w_dq_d\). A no-booking floor and a rule-based oracle provide reference points; the oracle is not an upper bound.

**User Understanding Score (UUS)** is the percentage of 20 four-choice questionnaire items for which the assistant predicts the simulated user's own answer exactly. Random guessing is 25%. The questionnaire key is a simulated-user output, so UUS inherits user-model variability.

WMR and UUS are **not combined** into a single score. Neither metric has been calibrated against real human well-being or satisfaction.

<img src="docs/assets/fig_metrics.png" alt="Computation of WMR from state violations and UUS from exact questionnaire-answer matches" width="720">

## Main Results

The paper evaluates **10 assistants**, **7 memory systems**, and **2 complete agent systems**. The figures below are generated from the frozen analysis in `tex/bench/results/`.

<img src="docs/assets/fig_overall.png" alt="Adjusted WMR for ten assistants, with the no-booking floor and rule-based oracle" width="820">

*Figure 3. Adjusted assistant WMR after removing user-model/persona cell effects. All assistants lie between the floor and oracle, but run-to-run variation does not support a fine-grained ranking of similar systems.*

**Key findings**

- **The clearest failure is action grounding.** The weakest assistant often books activities that the world does not offer. Across systems, WMR strongly tracks how many bookings actually execute.
- **User understanding remains an open problem.** Assistants achieve **51.0% UUS**, above random guessing (25%) but below always answering A (54.0%) and dialogue-free item priors (70.8%).
- **Similar assistants are not reliably ordered.** After multiple-comparison correction, one clear failure separates from the others; small differences among the remaining assistants should not be overinterpreted.
- **Memory-system differences are inconclusive under one shared harness.** Seven systems occupy a narrow band comparable to run-to-run variation. Complete agents run as shipped primarily reveal interface-fit failures, so they are not presented as a memory ranking.

<img src="docs/assets/fig_uus.png" alt="Questionnaire agreement for assistants and dialogue-free baselines, and the relationship between UUS and WMR" width="100%">

*Figure 4. UUS compared with random and dialogue-free baselines (left), and its relationship with WMR (right). Understanding and action are related but distinct outcomes.*

<details>
<summary><strong>Additional result figures: action drivers, booking failures, and memory systems</strong></summary>

<br>

<img src="docs/assets/fig_drivers.png" alt="WMR against executed bookings and user-model session counts" width="820">

*WMR rises with executed bookings and with how often the user model seeks help.*

<img src="docs/assets/fig_behavior.png" alt="Outcomes of booking calls for each assistant" width="820">

*Unsupported activity names are the largest single cause of failed booking attempts.*

<img src="docs/assets/fig_harness.png" alt="WMR of seven memory systems under a shared harness and two complete agents run as shipped" width="760">

*Memory systems are compared only within the shared-harness condition; complete-agent scores also reflect interface compatibility.*

</details>

## Installation

### Requirements

- Python **3.11+**
- [uv](https://docs.astral.sh/uv/) for the locked Python environment
- Node.js **20+** and npm only for the optional web UI
- An OpenAI-compatible model endpoint for live runs

From the repository root:

```bash
cd code/usersim
uv sync --extra analysis
cp config/llm.toml.example config/llm.toml
source .venv/bin/activate
```

Edit `config/llm.toml` to configure a provider. Then make the provider references in `agents/user/config.toml` and `agents/assistant/config.toml` point to providers defined in your file. API keys can instead be supplied through `USERSIM_<PROVIDER>_API_KEY` environment variables, such as `USERSIM_OPENAI_API_KEY`.

`config/llm.toml` is git-ignored. Never commit API keys or live-run archives containing private credentials.

## Quickstart

> **Live runs consume LLM tokens and may incur costs.** Start with the one-day smoke run. Only the full 30-day protocol is comparable with the paper setting.

Run these commands from `code/usersim/` with the virtual environment activated:

```bash
# One-day pipeline smoke test (live; not a paper-comparable score)
python -m usersim run --days 1 --seed 42 --harness reference --run-id smoke

# Recompute run diagnostics without another model call
python -m usersim eval runs/smoke

# Full 30-day evaluation episode (live)
python -m usersim run --days 30 --seed 42 --harness reference

# Multi-seed harness comparison (live; explicit cost cap is required)
python -m usersim bench \
  --groups reference,reference_nomem \
  --seeds 1-8 --days 30 --max-episodes 16
```

Runs are written to `code/usersim/runs/<run_id>/` by default, including metadata, slot and dialogue logs, questionnaire output when available, and diagnostic reports. Batch outputs are stored under `runs/_bench/<bench_id>/`.

For the optional dashboard:

```bash
./start.sh
# Open http://127.0.0.1:8610
```

## Evaluate Your Agent

### Profile-based harness or CLI agent

Add a TOML profile under `agents/assistant/profiles/`, then select it with:

```bash
python -m usersim run --days 30 --seed 42 --harness <profile-name>
```

Package profiles expose a Python `create(...)` implementation; CLI profiles declare the command, session behavior, and output format. See the [assistant guide](code/usersim/docs/agents/assistant.md) and [development guide](code/usersim/DEVELOPMENT.md) for the profile schema.

### External agent over HTTP

Start the server and create a run whose assistant is external:

```bash
python -m usersim serve

curl -X POST http://127.0.0.1:8610/api/runs \
  -H 'Content-Type: application/json' \
  -d '{"days":30,"seed":42,"assistant_agent":"external","user_agent":"demo"}'
```

Your agent polls `GET /api/agent/pending?role=assistant` and returns structured turns to `POST /api/agent/respond`. The complete contract is available in the [assistant integration skill](code/usersim/skills/usersim-assistant/SKILL.md) and directly from the running server:

```bash
curl http://127.0.0.1:8610/api/agent/skill/assistant
```

The assistant sees only the allowed `HarnessObs` fields and public tool receipts—not the evaluator-only numerical state.

## Reproduce the Paper Analysis

There are two different offline operations:

1. `python -m usersim eval runs/<run_id>` recomputes the engine's diagnostics for one run.
2. The scripts under `tex/bench/` implement the **paper's frozen WMR/UUS analysis** and paired comparisons.

The aggregate result JSON files are tracked, but raw episode archives under `data/` are not. To recompute statistics from raw episodes, obtain the authors' archive and place it at `data/runs20261116/`, then run from the repository root with the same Python environment activated:

```bash
# No LLM calls; uses the frozen thresholds by default
python tex/bench/run_benchmark.py

# Regenerate the main result figures from checked-in aggregate JSON
python tex/make_drivers.py
```

Do **not** pass `--recalibrate` for standard reproduction: it changes the calibrated thresholds and therefore the results. Exact reproduction also requires the matching code revision and world/config artifact hashes; frozen thresholds alone do not pin the world implementation. The analysis script overwrites `tex/bench/results/benchmark_results.json`, so use a clean checkout when comparing against the released results.

See the [paper and analysis guide](docs/README.md#paper-and-figure-guide) for the other analyses, validity rules, and LaTeX build commands.

## Repository Structure

```text
code/usersim/       UserSim engine, agent adapters, CLI, web UI, and tests
code/usersim/docs/  Detailed architecture, world, agent, and evaluation guides
tex/paper/          Paper, supplementary material, and source figures
tex/bench/          Frozen scoring, statistical analyses, and aggregate results
docs/               Consolidated project guide and web-ready figure exports
data/               Local raw episode archives (not tracked by Git)
```

## Tests and Contributing

The deterministic test suite makes no LLM calls:

```bash
cd code/usersim
pytest -q
```

Before changing the engine, read the [development guide](code/usersim/DEVELOPMENT.md) and [contribution boundaries](code/usersim/AGENT.md). Keep world and evaluation logic rule-based, preserve backward-compatible append-only logs, and update the corresponding documentation with behavioral changes.

## Limitations

Scores describe a **model together with its harness**, not a model in isolation. WMR is comparable across assistants under the same frozen protocol and user model; absolute levels should not be compared across user models. The current paper experiments use one seed and one occupational archetype for the main cross-model setting, and close systems exhibit substantial run-to-run overlap. Results describe simulated users in a rule-based world and should not be extrapolated to real human well-being without human validation.

See the [paper](tex/paper/main.pdf) for the complete scope, validity analyses, and limitations.

## Citation

The manuscript is currently anonymized. Until public citation metadata is available, please cite **“LongAgentEval: Evaluating User Understanding and Action in Long-Term Personal Assistants”** and link to this repository. The [paper PDF](tex/paper/main.pdf) is included in the repository.

## License

A license has not yet been selected for this repository. A `LICENSE` file must be added before the project is distributed as open source.
