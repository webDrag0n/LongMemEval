# scripts/ 目录分类

按「是否烧 token」与「职责」四分，详见 `docs/18-experiment-design-audit.md` §3。

| 子目录 | 职责 | 是否烧 token |
|--------|------|-------------|
| `data_analysis/` | 离线分析与出图（只读 `runs/`，0 LLM） | 否 |
| `experiments/` | 实验编排（批量发起 live run） | **是** |
| `maintenance/` | 存档维护 / 配表迁移 / 问卷补跑 | 少量（`rerun_questionnaire.py` 烧） |
| `infra/` | LLM 代理、端口转发、外部 agent wrapper | 否 |

## data_analysis/

```bash
# 一键全量分析 + 画图（论文四类实验矩阵）
python scripts/data_analysis/run_analysis.py --runs-root runs --plots

# 单项
python scripts/data_analysis/paper_metrics.py --runs-root runs
python scripts/data_analysis/metric_discrim.py --runs-root runs --detail
```

| 文件 | 说明 |
|------|------|
| `paper_metrics.py` | 论文指标重算：WMR / Recovery / UUS / SessionEfficiency / Fidelity |
| `metric_discrim.py` | 区分度优先评分（8 连续量 + 锚点归一） |
| `experiment_matrix.py` | run → 实验因子解析（model / harness / memory / persona）与 E1–E4 归类 |
| `failure_taxonomy.py` | 8 类失败模式自动打标 |
| `stats.py` | bootstrap CI / Cohen's d / Kendall τ / ICC / Spearman / PCA |
| `plots.py` | 统一出图（matplotlib 可选；缺数据产出占位） |
| `run_analysis.py` | 一键入口，产出 `runs/_paper/analysis.json` + `runs/_paper/plots/*.png` |

> 所有 data_analysis 脚本均为纯标准库 + 可选 numpy/matplotlib，缺依赖时降级为仅输出 JSON。

## experiments/

| 文件 | 说明 |
|------|------|
| `run_model_comparison.py` | 固定 harness 横评模型（E1） |
| `run_personalities_comparison.py` | 模型 × 性格画像交叉（E5） |
| `run_experiment.sh` / `run_exp2_v3.sh` | shell 编排（含 keepalive） |

## maintenance/

`rerun_questionnaire.py`（补问卷/UUS）、`migrate_excel_to_json.py`、
`normalize_balance_schema.py`、`export_balance_sheet.py`。

## infra/

`llm_proxy.py`、`forward_proxy.py`、`proxy_vivo_endpoint.py`、
`hermes_wrap.py`（被 `agents/assistant/profiles/hermes_flash.toml` 以绝对路径引用，移动需同步）、
`update-skills.sh`。
