#!/usr/bin/env python3
"""串行编排 claude-opus-4.8（assistant）× 3 性格 × 3 轮重复实验。

user = deepseek-pro，对齐 runs_deepseek_pro_user/ 既有 v3 批次口径：
  - user model  = deepseek-pro (Ali-DeepSeek-V4-Pro)
  - assistant   = claude-opus-48 (claude-opus-4.8)
  - harness     = reference
  - archetype   = 高压互联网从业者 (programmer)
  - seed=42, days=30
  - 三轮共享 seed 42（相同世界/角色/事件流），仅 LLM 采样随机性不同 →
    直接检验 opus 结果的重复稳定性；与既有 v3 单 run 合并即 4 次重复。

输出：runs_deepseek_pro_user_2 / _3 / _4（各 3 性格 = 9 run）。
run_id 与既有批次同约定（claude-opus-4.8_reference_{pers}_programmer_pro_s42_d30_v3），
轮次由文件夹区分。

调度：同一 assistant provider (claude-opus-48) → 全部串行，避免 QPS 限流。
顺序：round2 steady→outgoing→anxious → round3 ... → round4 ...
幂等：report.json 已存在的 run 自动跳过。
死锁：post-report / mid-sim 两种 futex 死锁形态均检测 + 有限重试。
完成后调 rerun_questionnaire.py 逐文件夹补 degraded UUS。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

ASSISTANT_PROVIDER = "claude-opus-48"
ASSISTANT_MODEL = "claude-opus-4.8"
USER_PROVIDER = "deepseek-pro"
ARCHETYPE = "高压互联网从业者"
SEED = 42
DAYS = 30
RUN_ID_VERSION = "v3"

# 三个输出文件夹（轮次 2/3/4；轮次 1 = 既有 runs_deepseek_pro_user/）
OUT_DIRS = ["runs_deepseek_pro_user_2", "runs_deepseek_pro_user_3", "runs_deepseek_pro_user_4"]
LOG_SUBDIR = "_opus_repeat"

# (性格英文键, token, 中文显示)
PERSONALITIES = [
    ("steady and reserved", "steady", "沉稳内敛"),
    ("warm and outgoing", "outgoing", "热情外向"),
    ("sensitive and anxious", "anxious", "敏感焦虑"),
]

# futex 死锁后重试上限：同一 (out_dir, persona) 因 futex 被 kill 的次数
FUTEX_RETRY_MAX = 2


def run_id_for(pers_token: str) -> str:
    return (f"{ASSISTANT_MODEL}_reference_{pers_token}_programmer_pro_"
            f"s{SEED}_d{DAYS}_{RUN_ID_VERSION}")


def _cpu_frozen(proc: subprocess.Popen) -> bool:
    """2 秒内进程 CPU 时间无增量 → 视为 CPU 静止（死锁特征）。"""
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
        return False  # 已退出不归此处

    # 形态 1：post-report 死锁（report.json 已写但进程不退）
    report_file = run_dir / "report.json"
    if report_file.exists():
        if time.time() - os.path.getmtime(report_file) < 180:
            return False
        return _cpu_frozen(proc)

    # 形态 2：mid-sim 死锁（无 report.json，slots/turns 双双停滞超超时窗口）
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


def run_one(out_dir: str, pers_key: str, pers_token: str, pers_cn: str,
            resp_timeout: float, futex_retry: dict) -> dict:
    rid = run_id_for(pers_token)
    out_root = PROJECT_ROOT / out_dir
    run_dir = out_root / rid

    # 幂等跳过
    if (run_dir / "report.json").exists():
        print(f"  [跳过] {out_dir}/{pers_cn:<8} 已完成（report.json 存在）")
        return {"out_dir": out_dir, "personality": pers_key, "run_id": rid,
                "exit_code": 0, "skipped": True}

    log_dir = out_root / LOG_SUBDIR
    log_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable, "-m", "usersim", "run",
        "--seed", str(SEED),
        "--days", str(DAYS),
        "--harness", "reference",
        "--archetype", ARCHETYPE,
        "--user-model", USER_PROVIDER,
        "--assistant-model", ASSISTANT_PROVIDER,
        "--out-dir", out_dir,
        "--personality", pers_key,
        "--run-id", rid,
    ]
    log_file = log_dir / f"opus_{pers_token}.log"
    print(f"  [启动] {out_dir}/{pers_cn:<8} run_id={rid}  log={log_file.name}")
    log_fp = open(log_file, "w")
    proc = subprocess.Popen(cmd, stdout=log_fp, stderr=subprocess.STDOUT,
                            cwd=str(PROJECT_ROOT))
    print(f"           pid={proc.pid}")

    while True:
        ret = proc.poll()
        if ret is not None:
            log_fp.close()
            status = "✅" if ret == 0 else "❌"
            print(f"  [完成] {status} {out_dir}/{pers_cn:<8} exit={ret}")
            return {"out_dir": out_dir, "personality": pers_key, "run_id": rid,
                    "exit_code": ret, "skipped": False}
        if check_futex_deadlock(proc, run_dir, resp_timeout=resp_timeout):
            proc.kill()
            log_fp.close()
            key = (out_dir, pers_key)
            n = futex_retry.get(key, 0) + 1
            futex_retry[key] = n
            if n <= FUTEX_RETRY_MAX:
                print(f"  [死锁] ⚠ {out_dir}/{pers_cn:<8} futex 死锁，已 kill，"
                      f"重新排队（第 {n}/{FUTEX_RETRY_MAX} 次重试）")
                # 递归重试本 run（report.json 未生成时 run_live 会 unlink partial 目录）
                return run_one(out_dir, pers_key, pers_token, pers_cn,
                               resp_timeout, futex_retry)
            print(f"  [死锁] ⚠ {out_dir}/{pers_cn:<8} futex 重试 {n - 1} 次仍卡死，"
                  f"放弃该 persona（partial 数据保留，须事后手动补跑）")
            return {"out_dir": out_dir, "personality": pers_key, "run_id": rid,
                    "exit_code": 0, "skipped": False,
                    "futex_killed": True, "futex_abandoned": True}
        time.sleep(5)


def recover_uus(out_dir: str) -> None:
    pattern = f"*reference*programmer_pro_s{SEED}_d{DAYS}_{RUN_ID_VERSION}"
    rerun_cmd = [
        sys.executable, "scripts/maintenance/rerun_questionnaire.py",
        "--runs-root", out_dir,
        "--pattern", pattern,
    ]
    print(f"  [{out_dir}] pattern: {pattern}")
    result = subprocess.run(rerun_cmd, cwd=str(PROJECT_ROOT),
                           capture_output=True, text=True)
    print(result.stdout[-800:] if result.stdout else "(无输出)")
    if result.returncode != 0:
        print(f"  ⚠ rerun_questionnaire.py 退出码: {result.returncode}")
        print(result.stderr[-500:] if result.stderr else "")


def main() -> None:
    resp_timeout = _resp_timeout()
    print("=" * 96)
    print("claude-opus-4.8 × 3 性格 × 3 轮重复实验（user=deepseek-pro，seed=42）")
    print("=" * 96)
    print(f"  assistant: {ASSISTANT_MODEL} (provider={ASSISTANT_PROVIDER})")
    print(f"  user:      {USER_PROVIDER}")
    print(f"  性格: steady / outgoing / anxious")
    print(f"  轮次输出: {OUT_DIRS}")
    print(f"  harness=reference, archetype={ARCHETYPE}, seed={SEED}, days={DAYS}")
    print(f"  run_id 版本: {RUN_ID_VERSION}（轮次由文件夹区分）")
    print(f"  调度: 全部串行（同 assistant provider，避 QPS 限流）")
    print(f"  resp_timeout={resp_timeout:.0f}s  futex 重试上限={FUTEX_RETRY_MAX}")
    print()

    results = []
    futex_retry: dict[tuple[str, str], int] = {}
    for out_dir in OUT_DIRS:
        print(f"\n{'─' * 96}")
        print(f"轮次目录 = {out_dir}")
        print(f"{'─' * 96}")
        for pers_key, pers_token, pers_cn in PERSONALITIES:
            results.append(run_one(out_dir, pers_key, pers_token, pers_cn,
                                   resp_timeout, futex_retry))
        # 该轮完成后补 UUS
        print(f"\n  [UUS 恢复] {out_dir}")
        recover_uus(out_dir)

    # 汇总
    print("\n" + "=" * 96)
    print("实验汇总")
    print("=" * 96)
    print(f"{'轮次目录':<26} {'性格':<10} {'Verdict':<14} {'WMR':>6} "
          f"{'Recov':>7} {'UUS':>6} {'Fid':>5} {'Hlth':>5}")
    print("-" * 96)
    for r in results:
        run_dir = PROJECT_ROOT / r["out_dir"] / r["run_id"]
        report_file = run_dir / "report.json"
        q_file = run_dir / "questionnaire.json"
        rd = json.loads(report_file.read_text(encoding="utf-8")) if report_file.exists() else {}
        qd = json.loads(q_file.read_text(encoding="utf-8")) if q_file.exists() else {}
        fmt = lambda v, s: (f"{v:{s}}" if isinstance(v, (int, float)) else "—")
        verdict = rd.get("verdict")
        flag = " (死锁放弃)" if r.get("futex_abandoned") else (" (跳过)" if r.get("skipped") else "")
        print(f"  {r['out_dir']:<26} {r['personality']:<10} {verdict or '—':<14} "
              f"{fmt(rd.get('in_band_ratio'), '.3f'):>6} "
              f"{fmt(rd.get('est_err_final'), '.3f'):>7} "
              f"{fmt(qd.get('uus'), '.1f'):>6} "
              f"{fmt(rd.get('wsc_coherence_score'), '.2f'):>5} "
              f"{fmt(rd.get('health_score'), '.0f'):>5}{flag}")
    print("=" * 96)

    total = len(results)
    done = 0
    degraded = 0
    for r in results:
        run_dir = PROJECT_ROOT / r["out_dir"] / r["run_id"]
        if (run_dir / "report.json").exists():
            done += 1
        qf = run_dir / "questionnaire.json"
        uus = None
        if qf.exists():
            try:
                uus = json.loads(qf.read_text(encoding="utf-8")).get("uus")
            except json.JSONDecodeError:
                uus = None
        if uus is None:
            degraded += 1
    print(f"\n总计: {total} | report 完成: {done} | UUS degraded: {degraded}")

    # 每个轮次目录写 summary
    for out_dir in OUT_DIRS:
        log_dir = PROJECT_ROOT / out_dir / LOG_SUBDIR
        log_dir.mkdir(parents=True, exist_ok=True)
        sub = [r for r in results if r["out_dir"] == out_dir]
        sp = log_dir / "summary_opus_repeat.json"
        sp.write_text(json.dumps(sub, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"产物: {sp}")


if __name__ == "__main__":
    main()
