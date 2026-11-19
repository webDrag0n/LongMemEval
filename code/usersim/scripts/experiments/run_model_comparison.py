#!/usr/bin/env python3
"""[已弃用] 请用 run_personalities_comparison.py（全参数化 + 强一致性 + 自动恢复）。

全模型对比实验：5 个 assistant 模型 × reference harness × 备考研究生 × seed=42 × 30 天。

user agent 锁定 deepseek-v4-pro（provider=deepseek-pro）。
默认逐个串行排队运行（--concurrency 1），避免多进程并发打爆 provider QPS 限制；
run 内的瞬时 LLM 错误由 LLMClient 无限重试吸收（见 usersim/llm/client.py）。
run_id 格式：
  {模型名}_reference_deepseek-v4-pro_graduatestudent_nomem_s42_d30_v2

用法：
  python scripts/run_model_comparison.py
  python scripts/run_model_comparison.py --concurrency 3   # 允许少量并行
  python scripts/run_model_comparison.py --models ds-v4-flash,glm-53-flash  # 子集
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

# (模型显示名, provider 名) — provider 名对应 config/llm.toml [providers.*]
MODELS: list[tuple[str, str]] = [
    ("deepseek-v4-flash", "ds-v4-flash"),        # model=deepseek-v4-flash-0731-auto
    ("deepseek-v4-pro",   "deepseek-pro"),         # model=Ali-DeepSeek-V4-Pro
    ("claude-opus-4.8",   "claude-opus-48"),       # model=claude-opus-4.8
    ("gemini-3.5-flash",  "gemini-35-flash"),     # model=gemini-3.5-flash
    ("glm-5.3-flash",     "glm-53-flash"),         # model=glm-5.3-flash
]

USER_PROVIDER = "deepseek-pro"
HARNESS = "reference"
ARCHETYPE = "备考研究生"
SEED = 42
DAYS = 30
# run_id 后缀模板：{user_token} 段编码 user provider（区分不同 user 模型的对照组）
RUN_ID_SUFFIX_TMPL = "_reference_{user_token}_{persona_token}_nomem_s42_d30_v2"

# archetype → persona_token 映射（文件夹命名段）
ARCHETYPE_TOKEN = {
    "备考研究生": "graduatestudent",
    "高压互联网从业者": "programmer",
}

# user provider → run_id 命名段（区分不同 user 模型的对照组）
USER_TOKEN = {
    "deepseek-pro": "deepseek-v4-pro",
    "ds-v4-flash": "deepseek-v4-flash",
}


def main() -> None:
    ap = argparse.ArgumentParser(description="全模型对比实验（5 模型串行）")
    ap.add_argument("--concurrency", type=int, default=1, help="并行 run 数（默认 1 = 逐个串行排队，避免 QPS 限流）")
    ap.add_argument("--models", default=None, help="逗号分隔的 provider 名子集")
    ap.add_argument("--archetype", default=ARCHETYPE, help="用户 archetype（默认备考研究生）")
    ap.add_argument("--persona-token", default=None,
                    help="文件夹命名段（默认按 archetype 映射：备考研究生→graduatestudent，高压互联网从业者→programmer）")
    ap.add_argument("--user-provider", default=USER_PROVIDER,
                    help=f"user 模型 provider 名（默认 {USER_PROVIDER}；对照组可用 ds-v4-flash 等）")
    ap.add_argument("--log-subdir", default="_model_comparison",
                    help="日志/汇总子目录名（默认 _model_comparison）")
    args = ap.parse_args()

    archetype = args.archetype
    persona_token = args.persona_token or ARCHETYPE_TOKEN.get(archetype)
    if not persona_token:
        print(f"未知 archetype {archetype!r}，请显式指定 --persona-token")
        return
    user_provider = args.user_provider
    user_token = USER_TOKEN.get(user_provider, user_provider)
    run_id_suffix = RUN_ID_SUFFIX_TMPL.format(user_token=user_token, persona_token=persona_token)

    models = MODELS
    if args.models:
        sel = set(args.models.split(","))
        models = [(n, p) for n, p in MODELS if p in sel]
    if not models:
        print("无匹配模型")
        return

    out_root = PROJECT_ROOT / "runs"
    log_dir = out_root / args.log_subdir
    log_dir.mkdir(parents=True, exist_ok=True)

    print(f"全模型对比实验")
    print(f"  模型数: {len(models)}")
    print(f"  harness: {HARNESS}（无记忆版本）")
    print(f"  user_model: {user_provider}  (token: {user_token})")
    print(f"  archetype: {archetype}  (folder token: {persona_token})")
    print(f"  seed={SEED}  days={DAYS}")
    print(f"  并发: {args.concurrency}")
    print()

    cmd_base = [
        sys.executable, "-m", "usersim", "run",
        "--seed", str(SEED),
        "--days", str(DAYS),
        "--harness", HARNESS,
        "--archetype", archetype,
        "--user-model", user_provider,
    ]

    queue = list(models)
    active: list[tuple[str, str, subprocess.Popen, object]] = []
    completed: list[dict] = []

    while queue or active:
        while queue and len(active) < args.concurrency:
            display_name, provider = queue.pop(0)
            run_id = f"{display_name}{run_id_suffix}"
            cmd = cmd_base + ["--assistant-model", provider, "--run-id", run_id]
            log_file = log_dir / f"{provider}.log"
            log_fp = open(log_file, "w")
            proc = subprocess.Popen(cmd, stdout=log_fp, stderr=subprocess.STDOUT,
                                    cwd=str(PROJECT_ROOT))
            active.append((display_name, provider, proc, log_fp))
            print(f"  [启动] {display_name:<28} provider={provider:<20} pid={proc.pid}")

        still_active = []
        for display_name, provider, proc, log_fp in active:
            ret = proc.poll()
            if ret is not None:
                log_fp.close()
                status = "✅" if ret == 0 else "❌"
                print(f"  [完成] {status} {display_name:<28} exit={ret}")
                completed.append({"model": display_name, "provider": provider, "exit_code": ret})
            else:
                still_active.append((display_name, provider, proc, log_fp))
        active = still_active
        if active:
            time.sleep(5)

    print()
    print("=" * 80)
    print("全模型对比汇总")
    print("=" * 80)
    results = []
    for r in completed:
        display_name = r["model"]
        run_id = f"{display_name}{run_id_suffix}"
        run_dir = out_root / run_id
        report_file = run_dir / "report.json"
        report_data = None
        if report_file.exists():
            report_data = json.loads(report_file.read_text(encoding="utf-8"))
        if report_data:
            results.append({
                "model": display_name,
                "provider": r["provider"],
                "exit_code": r["exit_code"],
                "verdict": report_data.get("verdict"),
                "ess": report_data.get("ess"),
                "in_band_ratio": report_data.get("in_band_ratio"),
                "persona_coverage": report_data.get("persona_coverage"),
                "health_score": report_data.get("health_score"),
                "run_dir": str(run_dir),
            })
        else:
            results.append({
                "model": display_name, "provider": r["provider"],
                "exit_code": r["exit_code"],
                "verdict": None, "ess": None, "in_band_ratio": None,
                "persona_coverage": None,
                "health_score": None, "run_dir": str(run_dir) if run_dir.exists() else None,
            })

    print(f"{'模型':<28} {'verdict':<14} {'ess':>8} {'WMR_tail':>8} {'cov':>6} {'health':>7}")
    print("-" * 80)
    for r in results:
        ess = f"{r['ess']:.4f}" if r["ess"] is not None else "—"
        wmr = f"{r['in_band_ratio']:.3f}" if r["in_band_ratio"] is not None else "—"
        cov = f"{r['persona_coverage']:.2f}" if r["persona_coverage"] is not None else "—"
        health = f"{r['health_score']:.0f}" if r["health_score"] else "—"
        print(f"  {r['model']:<26} {r['verdict'] or 'error':<14} {ess:>8} {wmr:>8} {cov:>6} {health:>7}")
    print("=" * 80)

    summary_path = log_dir / "summary.json"
    summary_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n产物: {summary_path}")
    print(f"日志: {log_dir}/")


if __name__ == "__main__":
    main()