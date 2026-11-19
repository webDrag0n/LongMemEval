#!/usr/bin/env python3
"""补跑 Part 4 的 6 个 orphan partial（早期误杀残留）。

调度：不同模型并行 + 同模型 persona 串行（与 run_personalities_comparison 一致）。
run_live 无 --resume 时 unlink 旧 slots/turns 覆盖，故直接同 run_id 重跑即可。
"""
from __future__ import annotations
import subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor, as_completed

ORPHANS = [
    # (assistant-model, personality, run_id)
    ("claude-opus-48",   "warm and outgoing",   "claude-opus-4.8_reference_outgoing_programmer_qwen35flash_s42_d30_v4"),
    ("claude-opus-48",   "steady and reserved", "claude-opus-4.8_reference_steady_programmer_qwen35flash_s42_d30_v4"),
    ("claude-sonnet-5",  "steady and reserved", "claude-sonnet-5_reference_steady_programmer_qwen35flash_s42_d30_v4"),
    ("deepseek-pro",     "steady and reserved", "deepseek-v4-pro_reference_steady_programmer_qwen35flash_s42_d30_v4"),
    ("gemini-35-flash",  "warm and outgoing",   "gemini-3.5-flash_reference_outgoing_programmer_qwen35flash_s42_d30_v4"),
    ("gemini-35-flash",  "steady and reserved", "gemini-3.5-flash_reference_steady_programmer_qwen35flash_s42_d30_v4"),
]

PYTHON = ".venv/bin/python3"

def run_one(model: str, personality: str, run_id: str) -> tuple[str, int]:
    cmd = [
        PYTHON, "-m", "usersim", "run",
        "--seed", "42", "--days", "30",
        "--harness", "reference",
        "--archetype", "高压互联网从业者",
        "--user-model", "qwen35-flash",
        "--out-dir", "runs",
        "--assistant-model", model,
        "--personality", personality,
        "--run-id", run_id,
    ]
    print(f"[START] {run_id}  ({model} / {personality})", flush=True)
    t0 = time.time()
    p = subprocess.run(cmd, cwd="/home/lzx/UserSim/usersim")
    dt = time.time() - t0
    print(f"[DONE {p.returncode}] {run_id}  ({dt/60:.1f} min)", flush=True)
    return run_id, p.returncode

def main():
    # group by model → same-model personas run serially (chained in one thread)
    by_model: dict[str, list[tuple[str, str, str]]] = {}
    for model, pers, rid in ORPHANS:
        by_model.setdefault(model, []).append((model, pers, rid))

    print(f"orphan rerun: {len(ORPHANS)} runs across {len(by_model)} model-threads", flush=True)
    results: list[tuple[str, int]] = []
    with ThreadPoolExecutor(max_workers=len(by_model)) as pool:
        futures = []
        for model, jobs in by_model.items():
            def chain(jobs=jobs):
                rc = 0
                for m, p, rid in jobs:
                    _, r = run_one(m, p, rid)
                    rc = rc or r
                return rc
            futures.append(pool.submit(chain))
        for f in as_completed(futures):
            results.append(("thread", f.result()))

    print(f"\nall done. exit codes: {results}", flush=True)
    bad = [r for _, r in results if r != 0]
    sys.exit(1 if bad else 0)

if __name__ == "__main__":
    main()
