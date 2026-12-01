# LongAgentEval LaTeX 与图件指南

本目录保存论文源码、图件、评分与分析脚本。论文以 **WMR 与 UUS** 为互补结果：WMR 衡量长期状态维持，UUS 衡量用户理解；不再使用旧 Combined 作为主叙述。

## 目录

```text
tex/
├── paper/              # main.tex、supplementary.tex、参考文献与生成图件
├── bench/              # 当前论文的评分、统计检验、表格和冻结结果
├── make_*.py           # 总览、实例、指标与结果图脚本
├── palette.py          # 颜色与状态区间
├── PALETTE.md          # 视觉规范
└── literature-notes.md # 文献核查与引用用途
```

论文实际位于 `paper/`，不是本目录根部。原始运行归档位于工作区的 `data/`，当前论文分析主要读取 `data/runs20261116`；冻结后的评分结果位于 `bench/results/`。

## 论文源码

- `paper/main.tex`：匿名正文；
- `paper/supplementary.tex`：补充材料；
- `paper/references.bib`：参考文献；
- `paper/paper-header.tex` 与 `preamble.tex`：版式和宏；
- `paper/figs/`：正文和补充材料引用的 PDF/SVG 图件。

当前主要图件包括：

- `fig1_system_overview.pdf`：协议与系统总览；
- `fig_example_episode.pdf`：从对话、预订到状态变化的实例；
- `fig_overall.pdf`、`fig_drivers.pdf`、`fig_behavior.pdf`：模型表现及行动归因；
- `fig_uus.pdf`：问卷一致率与无对话基线；
- `fig_harness.pdf`：记忆系统与外部 agent 条件；
- `fig_metrics.pdf`：WMR 与 UUS 的计算方式。

## 编译

在 `tex/paper/` 下执行：

```bash
cd tex/paper
latexmk -pdf main.tex
latexmk -pdf supplementary.tex
```

`latexmk` 会处理 BibTeX。若手动使用 pdfLaTeX：

```bash
cd tex/paper
pdflatex main.tex
bibtex main
pdflatex main.tex
pdflatex main.tex
pdflatex supplementary.tex
```

模板来自 CVPR 2027 author kit。提交时分别上传正文 PDF 和补充材料 PDF。

## 评分与分析

`bench/` 是当前论文分析的主要实现：

- `common.py`：数据位置、有效 run 与共享时间线规则；
- `score.py`：面积形式 WMR、属性分解与开发集校准；
- `run_benchmark.py`：冻结阈值下的主结果和 floor/oracle；
- `overall.py`、`depth.py`、`paired.py`：助手效应、行动驱动和配对比较；
- `harness_memory.py`：记忆系统、外部 agent 和消融条件；
- `uus_analysis.py`、`robustness.py`、`validity.py`：问卷、敏感性和效度检查；
- `results/benchmark_results.json`：当前冻结阈值、参照点和主要评分结果。

默认使用 `bench/frozen_edges.json`。`run_benchmark.py --recalibrate` 会重新校准并改变结果，不能当作默认复现命令。

旧 `wmr_metrics.py`、`make_tables.py` 和 `data/wmr_scores.json` 对应较早的 66-episode 分析口径，不应替代当前 `bench/results/` 的冻结结果。

## 图件脚本

- `make_overview.py`：主图 `fig1_system_overview.pdf`，含 gpt-5.4-nano 在三种 persona 下的 WMR；
- `make_example_figure.py`：真实 episode 实例图；
- `make_metrics_figure.py`：WMR 与 UUS 的计算图；
- `make_drivers.py`：主结果、行动驱动、问卷、harness 和补充检查图；
- `make_figures.py`：persona 热图及旧结果图；
- `bench/make_bench_tables.py`、`bench/supplement_tables.py`：表格与补充结果。

不要未核对数据和阈值就批量重跑全部脚本。图件与论文数字应以当前冻结分析为准，而不是以某个脚本文件的存在时间为依据。

## 视觉与文献

- 所有新图颜色、角色和状态区间先遵循 `palette.py` 与 `PALETTE.md`；
- `paper/figs/overview_prompt.md` 是主图的内容与布局要求；
- `literature-notes.md` 记录文献与正文论点的对应关系，修改 Related Work 时同步更新。
