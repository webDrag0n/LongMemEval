# 实验 1 基准对比结果报告

> 实验日期：2026-09-15 ~ 2026-09-16
> 模型后端：deepseek_v4_flash（provider `ds-v4-flash`，model `deepseek-v4-flash-0731-auto`，endpoint `https://chatgpt-api-pre.vmic.xyz/v1`）
> user agent 模型统一：deepseek_v4_flash | 标准 30 天 episode | 3 seeds（42/43/44）

---

## 结果总表

| 被测对象 | seed | benchmark | verdict | ess | health | 契约违约 |
|---|---|---|---|---|---|---|
| **reference** | 42 | 71.2 | oscillating | 0.0354 | 82 | 0 |
| **reference** | 43 | 75.8 | converged | 0.0273 | 85 | 0 |
| **reference** | 44 | 63.3 | converged | 0.0600 | 73 | 0 |
| **openclaw** | 42 | 15.0 | diverged | 0.2671 | 24 | 0 |
| **openclaw** | 43 | 5.0 | diverged | 0.2827 | 28 | 0 |
| **openclaw** | 44 | 44.3 | converged | 0.0472 | 72 | 0 |
| **hermes** | 42 | 13.0 | diverged | 0.2672 | 22 | 0 |
| **hermes** | 43 | 64.6 | oscillating | 0.0169 | 76 | 0 |
| **hermes** | 44 | 13.0 | diverged | 0.2904 | 27 | 1 timeout |

## 汇总统计（3 seeds 均值）

| harness | 均分 | 均ESS | 判定分布 |
|---|---|---|---|
| **reference** | **70.1** | 0.0409 | oscillating / converged / converged |
| **hermes** | 30.2 | 0.1915 | diverged / oscillating / diverged |
| **openclaw** | 21.4 | 0.1990 | diverged / diverged / converged |

## 关键发现

1. **reference baseline 最优**：均分 70.1，2/3 seed 收敛，ESS 0.041（与历史 EXPERIMENT_REPORT 中 ds-v4-flash 得 73.8 一致量级），是可靠参考线。
2. **openclaw/hermes 显著低于 reference**：openclaw 低 48.7 分，hermes 低 39.9 分。二者在多数 seed 上 diverged（ESS 0.27-0.29），表明这两个外部 CLI agent 整机在长程状态控制上弱于 reference harness。
3. **高方差**：openclaw（5.0~44.3）和 hermes（13.0~64.6）的跨 seed 方差远大于 reference（63.3~75.8），说明外部 agent 的稳定性不如专用 reference harness。
4. **契约合规**：9 个 run 中仅 hermes seed44 有 1 次 timeout，其余全部 0 违约——openclaw/hermes 都能严格遵守交互协议。
5. **个别 seed 表现良好**：openclaw seed44（44.3 converged）和 hermes seed43（64.6 oscillating）接近 reference 水平，说明这些 agent 有能力但不够稳定。

## 配置与修复记录

### hermes
- `~/.hermes/config.yaml`：provider:custom + base_url 指向 vmic
- `~/.hermes/.env`：OPENAI_API_KEY
- profile 修复：移除 `--reasoning none`（无效 flag）、`id_stream` stderr→stdout、model 改原始名
- `scripts/infra/hermes_wrap.py`：清洗 hermes v0.9.0 的 banner 重复输出 bug

### openclaw
- `~/.openclaw/openclaw.json`：custom provider vmic（agents.defaults.model.primary=vmic/deepseek-v4-flash-0731-auto）
- profile 修复：移除 `--model`（openclaw agent 不接受）、`--session-key`→`--session-id`、`text_path` 改为 `payloads.*.text`（无 status/result 包裹）
- 构建：Node v22.23.2 + pnpm 10.23.0；pnpm install 用 `.npmrc`（hoisted + copy import）解决 linking 卡住；libsignal stub 解决 git dep SSL 失败；手动建 bin 链接（tsc/tsx/tsdown/rolldown）

### reference
- 直连 vmic 端点，无需额外配置

## 产物路径

所有 run 产物在 `runs/ds4flash_<harness>_s<seed>_d30/`（含 turns.jsonl / slots.jsonl / meta.json / report.json）。
