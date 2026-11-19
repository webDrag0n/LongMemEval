#!/usr/bin/env python3
"""串行编排 claude-sonnet-5 × 3 性格实验（user=deepseek-pro，对齐 v3 批次）。

对齐 runs_deepseek_pro_user/ 既有批次：
  - user model = deepseek-pro (Ali-DeepSeek-V4-Pro)
  - assistant model = claude-sonnet-5
  - harness = reference
  - archetype = 高压互联网从业者 (programmer)
  - seed=42, days=30
  - run_id 版本 v3，user token = pro（与既有 21 run 同批）

调度：steady → outgoing → anxious 串行（同一 assistant provider，避免 QPS 限流）。
完成后调 rerun_questionnaire.py 补 degraded UUS。

幂等：report.json 已存在的 run 自动跳过。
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

OUT_DIR = "runs_deepseek_pro_user"
LOG_SUBDIR = "_personalities_comparison"
RUNS_ROOT = PROJECT_ROOT / OUT_DIR
LOG_DIR = RUNS_ROOT / LOG_SUBDIR

# (personality 英文键, token, 中文显示)
PERSONALITIES = [
    ("steady and reserved", "steady", "沉稳内敛"),
    ("warm and outgoing", "outgoing", "热情外向"),
    ("sensitive and anxious", "anxious", "敏感焦虑"),
]

CMD_BASE = [
    sys.executable, "-m", "usersim", "run",
    "--seed", "42",
    "--days", "30",
    "--harness", "reference",
    "--archetype", "高压互联网从业者",
    "--user-model", "deepseek-pro",
    "--assistant-model", "claude-sonnet-5",
    "--out-dir", OUT_DIR,
]


def run_id_for(pers_token: str) -> str:
    return f"claude-sonnet-5_reference_{pers_token}_programmer_pro_s42_d30_v3"


def find_running_pid(rid: str) -> int | None:
    """检查是否已有同 run_id 的 usersim run 进程在跑（用 /proc 命令行匹配）。"""
    try:
        for name in os.listdir("/proc"):
            if not name.isdigit():
                continue
            try:
                cmd = Path("/proc") / name / "cmdline"
                if not cmd.exists():
                    continue
                args = cmd.read_bytes().split(b"\x00")
                args = [a.decode("utf-8", "ignore") for a in args if a]
                if len(args) >= 3 and args[1] == "-m" and args[2] == "usersim":
                    cmdline = " ".join(args)
                    if rid in cmdline and "run" in cmdline:
                        return int(name)
            except (PermissionError, FileNotFoundError, ProcessLookupError):
                continue
    except Exception:
        pass
    return None


def wait_for_completion(rid: str, pers_cn: str, pid: int | None = None) -> dict:
    """等待某个 run 完成（report.json 出现）。pid 非 None 时监测该进程 + futex 死锁。"""
    run_dir = RUNS_ROOT / rid
    while True:
        if (run_dir / "report.json").exists():
            print(f"  [完成] ✅ {pers_cn:<8} report.json 已生成")
            return {"personality": "", "run_id": rid,
                    "exit_code": 0, "skipped": True}
        if pid is not None:
            # 进程是否还活着
            alive = False
            try:
                os.kill(pid, 0)
                alive = True
            except (ProcessLookupError, PermissionError):
                alive = False
            if not alive:
                # 进程退出但无 report.json → 失败
                print(f"  [完成] ❌ {pers_cn:<8} 进程退出但无 report.json")
                return {"personality": "", "run_id": rid,
                        "exit_code": -1, "skipped": False}
            # futex 死锁检测
            if futex_deadlock_by_pid(pid, run_dir):
                os.kill(pid, 9)
                print(f"  [死锁] ⚠ {pers_cn:<8} futex 死锁（report 已写），已 kill")
                return {"personality": "", "run_id": rid,
                        "exit_code": 0, "skipped": False, "futex_killed": True}
        time.sleep(10)


def futex_deadlock_by_pid(pid: int, run_dir: Path) -> bool:
    """report.json 写后 3min+ 且 CPU≈0% → 死锁（按 pid 判定）。"""
    report = run_dir / "report.json"
    if not report.exists():
        return False
    if time.time() - os.path.getmtime(report) < 180:
        return False
    try:
        with open(f"/proc/{pid}/stat") as f:
            stat = f.read().split()
        ut, st = int(stat[13]), int(stat[14])
        time.sleep(2)
        with open(f"/proc/{pid}/stat") as f:
            stat2 = f.read().split()
        ut2, st2 = int(stat2[13]), int(stat2[14])
        if ut2 + st2 <= ut + st:
            return True
    except (FileNotFoundError, ProcessLookupError, IndexError):
        pass
    return False


def run_one(pers_key: str, pers_token: str, pers_cn: str) -> dict:
    rid = run_id_for(pers_token)
    run_dir = RUNS_ROOT / rid

    # 幂等跳过：report.json 已存在
    if (run_dir / "report.json").exists():
        print(f"  [跳过] {pers_cn:<8} 已完成（report.json 存在）")
        return {"personality": pers_key, "run_id": rid, "skipped": True}

    # 检查是否已有同 run_id 的进程在跑（如本会话已手动启动的 steady）
    existing_pid = find_running_pid(rid)
    if existing_pid is not None:
        print(f"  [接续] {pers_cn:<8} 已有进程在跑 pid={existing_pid}，等待完成...")
        res = wait_for_completion(rid, pers_cn, pid=existing_pid)
        res["personality"] = pers_key
        return res

    # 全新启动
    cmd = CMD_BASE + ["--personality", pers_key, "--run-id", rid]
    log_file = LOG_DIR / f"claude-sonnet-5_{pers_token}.log"
    print(f"  [启动] {pers_cn:<8} run_id={rid}  log={log_file.name}")
    log_fp = open(log_file, "w")
    proc = subprocess.Popen(cmd, stdout=log_fp, stderr=subprocess.STDOUT,
                            cwd=str(PROJECT_ROOT))
    print(f"           pid={proc.pid}")

    # 等待完成（带 futex 死锁检测）
    while True:
        ret = proc.poll()
        if ret is not None:
            log_fp.close()
            status = "✅" if ret == 0 else "❌"
            print(f"  [完成] {status} {pers_cn:<8} exit={ret}")
            return {"personality": pers_key, "run_id": rid,
                    "exit_code": ret, "skipped": False}
        if futex_deadlock_by_pid(proc.pid, run_dir):
            proc.kill()
            log_fp.close()
            print(f"  [死锁] ⚠ {pers_cn:<8} futex 死锁（report 已写），已 kill")
            return {"personality": pers_key, "run_id": rid,
                    "exit_code": 0, "skipped": False, "futex_killed": True}
        time.sleep(5)


def recover_uus() -> None:
    print("\n" + "=" * 96)
    print("UUS 自动恢复（rerun_questionnaire.py）")
    print("=" * 96)
    pattern = "*reference*programmer_pro_s42_d30_v3"
    rerun_cmd = [
        sys.executable, "scripts/maintenance/rerun_questionnaire.py",
        "--runs-root", OUT_DIR,
        "--pattern", pattern,
    ]
    print(f"  pattern: {pattern}")
    result = subprocess.run(rerun_cmd, cwd=str(PROJECT_ROOT),
                           capture_output=True, text=True)
    print(result.stdout[-800:] if result.stdout else "(无输出)")
    if result.returncode != 0:
        print(f"  ⚠ rerun_questionnaire.py 退出码: {result.returncode}")
        print(result.stderr[-500:] if result.stderr else "")


def main() -> None:
    print("=" * 96)
    print("claude-sonnet-5 × 3 性格实验（user=deepseek-pro，对齐 v3 批次）")
    print("=" * 96)
    print(f"  out_dir: {OUT_DIR}")
    print(f"  调度: steady → outgoing → anxious 串行")
    print(f"  run_id 版本: v3, user token: pro（与既有批次对齐）")
    print()

    results = []
    for pers_key, pers_token, pers_cn in PERSONALITIES:
        print(f"\n--- {pers_cn} ({pers_key}) ---")
        results.append(run_one(pers_key, pers_token, pers_cn))

    # UUS 恢复
    recover_uus()

    # 汇总
    print("\n" + "=" * 96)
    print("实验汇总")
    print("=" * 96)
    print(f"{'性格':<10} {'Verdict':<14} {'WMR':>6} {'Recov':>7} "
          f"{'UUS':>6} {'Fid':>5} {'Hlth':>5}")
    print("-" * 96)
    for r in results:
        run_dir = RUNS_ROOT / r["run_id"]
        report_file = run_dir / "report.json"
        q_file = run_dir / "questionnaire.json"
        rd = json.loads(report_file.read_text(encoding="utf-8")) if report_file.exists() else {}
        qd = json.loads(q_file.read_text(encoding="utf-8")) if q_file.exists() else {}
        wmr = rd.get("in_band_ratio")
        rec = rd.get("est_err_final")
        uus = qd.get("uus")
        fid = rd.get("wsc_coherence_score")
        hlth = rd.get("health_score")
        verdict = rd.get("verdict")
        fmt = lambda v, s: (f"{v:{s}}" if isinstance(v, (int, float)) else "—")
        print(f"  {r['personality']:<10} {verdict or '—':<14} "
              f"{fmt(wmr, '.3f'):>6} {fmt(rec, '.3f'):>7} {fmt(uus, '.1f'):>6} "
              f"{fmt(fid, '.2f'):>5} {fmt(hlth, '.0f'):>5}")
    print("=" * 96)

    # 写 summary
    summary_path = LOG_DIR / "summary_sonnet5.json"
    summary_path.write_text(json.dumps(results, ensure_ascii=False, indent=2),
                            encoding="utf-8")
    print(f"\n产物: {summary_path}")


if __name__ == "__main__":
    main()
