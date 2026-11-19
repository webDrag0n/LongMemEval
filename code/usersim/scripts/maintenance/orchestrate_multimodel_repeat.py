#!/usr/bin/env python3
"""跨模型并行编排：8 个 assistant 模型 × 3 轮 × 3 性格（user=deepseek-pro，seed=42）。

补全除 opus（已在跑）与 gpt-5 / gpt-5.6-terra 外的全部模型。与既有批次同口径：
  - user = deepseek-pro (Ali-DeepSeek-V4-Pro)
  - harness = reference, archetype = 高压互联网从业者, seed=42, days=30
  - 三轮共享 seed 42（相同世界流，仅 LLM 采样不同 → 重复稳定性检验）
  - 输出 runs_deepseek_pro_user_2 / _3 / _4（各模型各 3 性格 = 每模型 9 run）
  - run_id 与原批次逐字对齐（含 _pro/v3 与 _dspro/v4 两套 user-token 版本约定）

调度：跨模型并行（不同 provider 可同时跑，worker 上限见 WORKERS），
      同模型内串行（避同 provider QPS 限流）。轮次顺序：每模型先跑完 _2 的 3 性格，
      再 _3，再 _4（同 out_dir 内串行，跨 out_dir 由 worker 槽位并行驱动）。
幂等：report.json 已存在的 run 自动跳过。
死锁：post-report / mid-sim 两种 futex 死锁形态均检测 + 有限重试。
完成后调 rerun_questionnaire.py 逐文件夹补 degraded UUS。

注意 LLM 信号量是 per-process（模块级单例），每个 usersim run 子进程自带 8 槽；
WORKERS 个并发 run = WORKERS×8 并发打到同一 vmic 网关，须与 opus orchestrator
（另持 8 槽）合计不超网关承载。默认 WORKERS=4 → 峰值 ~40 并发。
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# ── 模型清单：(provider, display_name, user_token, run_id_version) ──────────
# run_id 格式：{display_name}_reference_{pers}_programmer_{user_token}_s42_d30_{ver}
# user_token/ver 两套约定逐字对齐原批次 runs_deepseek_pro_user/。
# 排除：opus（orchestrate_opus_repeat.py 已在跑）、gpt-5、gpt-5.6-terra（用户指定）。
MODELS: list[tuple[str, str, str, str]] = [
    ("claude-sonnet-5", "claude-sonnet-5",    "pro",    "v3"),
    ("deepseek-pro",   "deepseek-v4-pro",     "pro",    "v3"),
    ("ds-v4-flash",    "deepseek-v4-flash",   "pro",    "v3"),
    ("gpt-56-luna",    "gpt-5.6-luna",        "pro",    "v3"),
    ("gpt-54-nano",    "gpt-5.4-nano",        "pro",    "v3"),
    ("gemini-3-flash", "gemini-3-flash",      "dspro",  "v4"),
    ("gemini-31-pro",  "gemini-3.1-pro",      "dspro",  "v4"),
    ("gemini-35-flash","gemini-3.5-flash",    "dspro",  "v4"),
]

# 三轮输出文件夹（轮次 2/3/4；轮次 1 = 既有 runs_deepseek_pro_user/）
OUT_DIRS = ["runs_deepseek_pro_user_2", "runs_deepseek_pro_user_3", "runs_deepseek_pro_user_4"]
LOG_SUBDIR = "_repeat_multimodel"

USER_PROVIDER = "deepseek-pro"
ARCHETYPE = "高压互联网从业者"
SEED = 42
DAYS = 30

# (性格英文键, token, 中文显示)
PERSONALITIES = [
    ("steady and reserved", "steady", "沉稳内敛"),
    ("warm and outgoing", "outgoing", "热情外向"),
    ("sensitive and anxious", "anxious", "敏感焦虑"),
]

# 跨模型并行 worker 数（per-process LLM 信号量 8 槽 → WORKERS×8 并发打到网关）
DEFAULT_WORKERS = 4
# futex 死锁后重试上限（同模型同轮同 persona）
FUTEX_RETRY_MAX = 2


def run_id_for(display_name: str, pers_token: str, user_token: str, ver: str) -> str:
    return (f"{display_name}_reference_{pers_token}_programmer_{user_token}_"
            f"s{SEED}_d{DAYS}_{ver}")


def _cpu_frozen(proc: subprocess.Popen) -> bool:
    """2 秒内进程 CPU 时间无增量 → CPU 静止（死锁特征）。"""
    try:
        pid = proc.pid
        with open(f"/proc/{pid}/stat") as f:
            stat = f.read().split()
        utime, stime = int(stat[13]), int(stat[14])
    except (FileNotFoundError, ProcessLookupError, IndexError):
        return False
    time.sleep(2)
    try:
        with open(f"/proc/{pid}/stat") as f:
            stat2 = f.read().split()
        return (int(stat2[13]) + int(stat2[14])) <= (utime + stime)
    except (FileNotFoundError, ProcessLookupError, IndexError):
        return False


def check_futex_deadlock(proc: subprocess.Popen, run_dir: Path,
                         resp_timeout: float = 1000.0) -> bool:
    """post-report + mid-sim 两种 futex 死锁形态判定（移植自
    run_personalities_comparison.py，三者 AND 抗误判）。"""
    if proc.poll() is not None:
        return False
    # 形态 1：post-report 死锁
    report_file = run_dir / "report.json"
    if report_file.exists():
        if time.time() - os.path.getmtime(report_file) < 180:
            return False
        return _cpu_frozen(proc)
    # 形态 2：mid-sim 死锁
    slots_file = run_dir / "slots.jsonl"
    turns_file = run_dir / "turns.jsonl"
    try:
        proc_start = os.path.getmtime(f"/proc/{proc.pid}")
    except (FileNotFoundError, ProcessLookupError):
        return False
    now = time.time()
    slots_age = now - (os.path.getmtime(slots_file) if slots_file.exists() else proc_start)
    turns_age = now - (os.path.getmtime(turns_file) if turns_file.exists() else proc_start)
    threshold = resp_timeout + 100
    if slots_age < threshold or turns_age < threshold:
        return False
    return _cpu_frozen(proc)


def _resp_timeout() -> float:
    try:
        from usersim.config import load_system_config
        return float((load_system_config().get("agent_api", {}) or {})
                     .get("response_timeout_sec", 1000))
    except Exception:  # noqa: BLE001
        return 1000.0


def build_queue() -> list[dict]:
    """构建任务队列：按 (模型, 轮次) 组织。每模型一队列，内含 9 任务（3轮×3性格）。

    顺序：模型内 _2(steady,outgoing,anxious) → _3(...) → _4(...)，保证同 out_dir
    内串行（同模型同轮的 3 性格先后跑，避免同 provider 同目录并发写冲突）。
    """
    queue = []
    for provider, display, user_token, ver in MODELS:
        for out_dir in OUT_DIRS:
            for pers_key, pers_token, pers_cn in PERSONALITIES:
                queue.append({
                    "provider": provider,
                    "display": display,
                    "user_token": user_token,
                    "ver": ver,
                    "out_dir": out_dir,
                    "pers_key": pers_key,
                    "pers_token": pers_token,
                    "pers_cn": pers_cn,
                    "run_id": run_id_for(display, pers_token, user_token, ver),
                })
    # 按模型分组：返回 {display: [tasks]}，每模型队列内 9 任务串行
    model_queues: dict[str, list[dict]] = {}
    for t in queue:
        model_queues.setdefault(t["display"], []).append(t)
    return model_queues


def run_task(task: dict, resp_timeout: float) -> dict:
    """启动单个 run 并等待完成（含 futex 死锁检测）。"""
    out_root = PROJECT_ROOT / task["out_dir"]
    run_dir = out_root / task["run_id"]

    # 幂等跳过
    if (run_dir / "report.json").exists():
        return {**task, "exit_code": 0, "skipped": True}

    log_dir = out_root / LOG_SUBDIR
    log_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable, "-m", "usersim", "run",
        "--seed", str(SEED),
        "--days", str(DAYS),
        "--harness", "reference",
        "--archetype", ARCHETYPE,
        "--user-model", USER_PROVIDER,
        "--assistant-model", task["provider"],
        "--out-dir", task["out_dir"],
        "--personality", task["pers_key"],
        "--run-id", task["run_id"],
    ]
    log_file = log_dir / f"{task['display']}_{task['pers_token']}.log"
    log_fp = open(log_file, "w")
    proc = subprocess.Popen(cmd, stdout=log_fp, stderr=subprocess.STDOUT,
                            cwd=str(PROJECT_ROOT))
    while True:
        ret = proc.poll()
        if ret is not None:
            log_fp.close()
            return {**task, "exit_code": ret, "skipped": False}
        if check_futex_deadlock(proc, run_dir, resp_timeout=resp_timeout):
            proc.kill()
            log_fp.close()
            return {**task, "exit_code": 0, "skipped": False,
                    "futex_killed": True}
        time.sleep(5)


def recover_uus(out_dir: str) -> None:
    """对单个 out_dir 补 degraded UUS。pattern 覆盖该目录下所有 reference run。"""
    pattern = "*reference*programmer_*_s*_d30_v*"
    rerun_cmd = [
        sys.executable, "scripts/maintenance/rerun_questionnaire.py",
        "--runs-root", out_dir,
        "--pattern", pattern,
    ]
    print(f"  [{out_dir}] UUS 恢复 pattern: {pattern}")
    result = subprocess.run(rerun_cmd, cwd=str(PROJECT_ROOT),
                           capture_output=True, text=True)
    print(result.stdout[-800:] if result.stdout else "(无输出)")
    if result.returncode != 0:
        print(f"  ⚠ rerun_questionnaire.py 退出码: {result.returncode}")
        print(result.stderr[-500:] if result.stderr else "")


def main() -> None:
    ap = argparse.ArgumentParser(description="8 模型 × 3 轮 × 3 性格跨模型并行编排")
    ap.add_argument("--workers", type=int, default=DEFAULT_WORKERS,
                    help=f"跨模型并行 worker 数（默认 {DEFAULT_WORKERS}，"
                         f"per-process LLM 信号量 8 槽 → workers×8 并发打网关）")
    args = ap.parse_args()
    workers = max(1, args.workers)
    resp_timeout = _resp_timeout()

    model_queues = build_queue()
    total = sum(len(q) for q in model_queues.values())
    print("=" * 96)
    print("8 模型 × 3 轮 × 3 性格跨模型并行实验（user=deepseek-pro，seed=42）")
    print("=" * 96)
    print(f"  模型数: {len(MODELS)}（排除 opus/gpt-5/gpt-5.6-terra）")
    for p, d, ut, v in MODELS:
        print(f"    {d:<18} provider={p:<16} user_token={ut} ver={v}")
    print(f"  轮次输出: {OUT_DIRS}")
    print(f"  性格: steady / outgoing / anxious")
    print(f"  harness=reference, archetype={ARCHETYPE}, seed={SEED}, days={DAYS}")
    print(f"  总 run 数: {total}（{len(MODELS)} 模型 × 3 轮 × 3 性格）")
    print(f"  调度: 跨模型并行（workers={workers}），同模型内 9 任务串行排队")
    print(f"  resp_timeout={resp_timeout:.0f}s")
    print()

    # ── 调度：跨模型并行，同模型串行 ──
    # active: (display, task, proc, log_fp)
    active: list[tuple[str, dict, subprocess.Popen, object]] = []
    completed: list[dict] = []
    futex_retry: dict[tuple[str, str], int] = {}

    while any(model_queues.values()) or active:
        # 启动新 run：为每个有空闲槽位且队列非空的模型启动下一个
        active_models = {m for m, _, _, _ in active}
        for display, queue in list(model_queues.items()):
            if not queue or display in active_models or len(active) >= workers:
                continue
            task = queue.pop(0)
            out_root = PROJECT_ROOT / task["out_dir"]
            run_dir = out_root / task["run_id"]

            # 幂等跳过（report.json 已存在）
            if (run_dir / "report.json").exists():
                print(f"  [跳过] {display:<18} {task['out_dir']:<26} {task['pers_cn']:<8} 已完成")
                completed.append({**task, "exit_code": 0, "skipped": True})
                continue

            log_dir = out_root / LOG_SUBDIR
            log_dir.mkdir(parents=True, exist_ok=True)
            cmd = [
                sys.executable, "-m", "usersim", "run",
                "--seed", str(SEED),
                "--days", str(DAYS),
                "--harness", "reference",
                "--archetype", ARCHETYPE,
                "--user-model", USER_PROVIDER,
                "--assistant-model", task["provider"],
                "--out-dir", task["out_dir"],
                "--personality", task["pers_key"],
                "--run-id", task["run_id"],
            ]
            log_file = log_dir / f"{display}_{task['pers_token']}.log"
            log_fp = open(log_file, "w")
            proc = subprocess.Popen(cmd, stdout=log_fp, stderr=subprocess.STDOUT,
                                    cwd=str(PROJECT_ROOT))
            active.append((display, task, proc, log_fp))
            print(f"  [启动] {display:<18} {task['out_dir']:<26} {task['pers_cn']:<8} "
                  f"provider={task['provider']:<16} pid={proc.pid}")

        # 检查活跃进程
        still_active = []
        for display, task, proc, log_fp in active:
            ret = proc.poll()
            if ret is not None:
                log_fp.close()
                status = "✅" if ret == 0 else "❌"
                print(f"  [完成] {status} {display:<18} {task['out_dir']:<26} {task['pers_cn']:<8} exit={ret}")
                completed.append({**task, "exit_code": ret, "skipped": False})
            else:
                run_dir = PROJECT_ROOT / task["out_dir"] / task["run_id"]
                if check_futex_deadlock(proc, run_dir, resp_timeout=resp_timeout):
                    proc.kill()
                    log_fp.close()
                    key = (display, task["pers_key"])
                    n = futex_retry.get(key, 0) + 1
                    futex_retry[key] = n
                    if n <= FUTEX_RETRY_MAX:
                        model_queues[display].insert(0, task)  # 重新排队头部
                        print(f"  [死锁] ⚠ {display:<18} {task['out_dir']:<26} {task['pers_cn']:<8} "
                              f"futex 死锁，已 kill，重新排队（{n}/{FUTEX_RETRY_MAX}）")
                    else:
                        print(f"  [死锁] ⚠ {display:<18} {task['out_dir']:<26} {task['pers_cn']:<8} "
                              f"重试 {n-1} 次仍卡死，放弃（partial 保留，须事后补跑）")
                        completed.append({**task, "exit_code": 0, "skipped": False,
                                          "futex_killed": True, "futex_abandoned": True})
                else:
                    still_active.append((display, task, proc, log_fp))
        active = still_active
        if active or any(model_queues.values()):
            time.sleep(5)

    # ── UUS 恢复（逐 out_dir）──
    print("\n" + "=" * 96)
    print("UUS 自动恢复（rerun_questionnaire.py）")
    print("=" * 96)
    for out_dir in OUT_DIRS:
        recover_uus(out_dir)

    # ── 汇总 ──
    print("\n" + "=" * 96)
    print("实验汇总")
    print("=" * 96)
    print(f"{'轮次目录':<26} {'模型':<18} {'性格':<10} {'Verdict':<12} "
          f"{'WMR':>6} {'Recov':>7} {'UUS':>6} {'Hlth':>5}")
    print("-" * 110)
    results = []
    for r in completed:
        run_dir = PROJECT_ROOT / r["out_dir"] / r["run_id"]
        report_file = run_dir / "report.json"
        q_file = run_dir / "questionnaire.json"
        rd = json.loads(report_file.read_text(encoding="utf-8")) if report_file.exists() else {}
        qd = json.loads(q_file.read_text(encoding="utf-8")) if q_file.exists() else {}
        fmt = lambda v, s: (f"{v:{s}}" if isinstance(v, (int, float)) else "—")
        verdict = rd.get("verdict")
        flag = " (死锁放弃)" if r.get("futex_abandoned") else (" (跳过)" if r.get("skipped") else "")
        print(f"  {r['out_dir']:<26} {r['display']:<18} {r['pers_cn']:<10} "
              f"{verdict or '—':<12} {fmt(rd.get('in_band_ratio'), '.3f'):>6} "
              f"{fmt(rd.get('est_err_final'), '.3f'):>7} "
              f"{fmt(qd.get('uus'), '.1f'):>6} "
              f"{fmt(rd.get('health_score'), '.0f'):>5}{flag}")
        results.append({
            "out_dir": r["out_dir"], "assistant_model": r["display"],
            "assistant_provider": r["provider"], "personality": r["pers_key"],
            "run_id": r["run_id"], "exit_code": r["exit_code"],
            "skipped": r.get("skipped", False),
            "futex_abandoned": r.get("futex_abandoned", False),
            "verdict": verdict, "WMR": rd.get("in_band_ratio"),
            "Recovery": rd.get("est_err_final"), "UUS": qd.get("uus"),
            "Fidelity": rd.get("wsc_coherence_score"),
            "health_score": rd.get("health_score"),
        })
    print("=" * 110)

    total_n = len(results)
    done = sum(1 for r in results if r["verdict"] is not None)
    abandoned = sum(1 for r in results if r.get("futex_abandoned"))
    degraded = sum(1 for r in results if r["UUS"] is None)
    print(f"\n总计: {total_n} | report 完成: {done} | 死锁放弃: {abandoned} | UUS degraded: {degraded}")

    # 每 out_dir 写 summary
    for out_dir in OUT_DIRS:
        log_dir = PROJECT_ROOT / out_dir / LOG_SUBDIR
        log_dir.mkdir(parents=True, exist_ok=True)
        sub = [r for r in results if r["out_dir"] == out_dir]
        sp = log_dir / "summary_multimodel.json"
        sp.write_text(json.dumps(sub, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"产物: {sp}")


if __name__ == "__main__":
    main()
