#!/usr/bin/env python3
"""串行编排 claude-sonnet-5（assistant）× 3 user 模型 × 3 性格实验。

补全 claude-sonnet-5 的完整 4-user 矩阵：
  已有 deepseek-pro（runs_deepseek_pro_user，3 ep）
  本脚本补 gpt-5.6-luna / gpt-5.4-nano / gpt-5（各 3 ep）

对齐各 user 目录既有批次：
  - harness = reference，archetype = 高压互联网从业者 (programmer)
  - seed=42, days=30
  - run_id: claude-sonnet-5_reference_{pers}_programmer_{usertoken}_s42_d30_v4
    （v4 + 各 user token，与 runs_gpt56_luna_user 等既有批次同约定）

调度：同一 assistant provider (claude-sonnet-5) → 全部串行，避免 QPS 限流。
按 user 目录分组，每目录内 3 性格串行。

完成后调 rerun_questionnaire.py 补 degraded UUS（逐 user 目录 pattern）。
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

# (user provider 名, user 目录名, run_id token)
USER_DIRS = [
    ("gpt-56-luna", "runs_gpt56_luna_user", "gpt56luna"),
    ("gpt-54-nano", "runs_gpt54_nano_user", "gpt54nano"),
    ("gpt-5", "runs_gpt5_user", "gpt5"),
]

# (性格英文键, token, 中文显示)
PERSONALITIES = [
    ("steady and reserved", "steady", "沉稳内敛"),
    ("warm and outgoing", "outgoing", "热情外向"),
    ("sensitive and anxious", "anxious", "敏感焦虑"),
]

ASSISTANT_PROVIDER = "claude-sonnet-5"
ASSISTANT_MODEL = "claude-sonnet-5"
ARCHETYPE = "高压互联网从业者"
SEED = 42
DAYS = 30


def run_id_for(user_token: str, pers_token: str) -> str:
    return (f"{ASSISTANT_MODEL}_reference_{pers_token}_programmer_"
            f"{user_token}_s{SEED}_d{DAYS}_v4")


def futex_deadlock_by_pid(pid: int, run_dir: Path) -> bool:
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


def run_one(user_provider: str, user_dir: str, user_token: str,
            pers_key: str, pers_token: str, pers_cn: str) -> dict:
    rid = run_id_for(user_token, pers_token)
    run_dir = PROJECT_ROOT / user_dir / rid
    log_dir = PROJECT_ROOT / user_dir / "_sonnet5_completion"
    log_dir.mkdir(parents=True, exist_ok=True)

    if (run_dir / "report.json").exists():
        print(f"  [跳过] {pers_cn:<8} ({user_provider:<12}) 已完成")
        return {"user": user_provider, "personality": pers_key,
                "run_id": rid, "skipped": True}

    cmd = [
        sys.executable, "-m", "usersim", "run",
        "--seed", str(SEED),
        "--days", str(DAYS),
        "--harness", "reference",
        "--archetype", ARCHETYPE,
        "--user-model", user_provider,
        "--assistant-model", ASSISTANT_PROVIDER,
        "--out-dir", user_dir,
        "--personality", pers_key,
        "--run-id", rid,
    ]
    log_file = log_dir / f"sonnet5_{user_token}_{pers_token}.log"
    print(f"  [启动] {pers_cn:<8} ({user_provider:<12}) run_id={rid}")
    log_fp = open(log_file, "w")
    proc = subprocess.Popen(cmd, stdout=log_fp, stderr=subprocess.STDOUT,
                            cwd=str(PROJECT_ROOT))
    print(f"           pid={proc.pid}  log={log_file.name}")

    while True:
        ret = proc.poll()
        if ret is not None:
            log_fp.close()
            status = "✅" if ret == 0 else "❌"
            print(f"  [完成] {status} {pers_cn:<8} ({user_provider:<12}) exit={ret}")
            return {"user": user_provider, "personality": pers_key,
                    "run_id": rid, "exit_code": ret, "skipped": False}
        if futex_deadlock_by_pid(proc.pid, run_dir):
            proc.kill()
            log_fp.close()
            print(f"  [死锁] ⚠ {pers_cn:<8} ({user_provider:<12}) futex 死锁，已 kill")
            return {"user": user_provider, "personality": pers_key,
                    "run_id": rid, "exit_code": 0, "skipped": False,
                    "futex_killed": True}
        time.sleep(5)


def recover_uus(user_dir: str, user_token: str) -> None:
    pattern = f"*reference*programmer_{user_token}_s{SEED}_d{DAYS}_v4"
    rerun_cmd = [
        sys.executable, "scripts/maintenance/rerun_questionnaire.py",
        "--runs-root", user_dir,
        "--pattern", pattern,
    ]
    print(f"  [{user_dir}] pattern: {pattern}")
    result = subprocess.run(rerun_cmd, cwd=str(PROJECT_ROOT),
                           capture_output=True, text=True)
    print(result.stdout[-600:] if result.stdout else "(无输出)")
    if result.returncode != 0:
        print(f"  ⚠ rerun_questionnaire.py 退出码: {result.returncode}")
        print(result.stderr[-400:] if result.stderr else "")


def main() -> None:
    print("=" * 96)
    print(f"claude-sonnet-5（assistant）× 3 user × 3 性格补全实验")
    print("=" * 96)
    print(f"  assistant: {ASSISTANT_MODEL}")
    print(f"  user 模型: {[u[0] for u in USER_DIRS]}")
    print(f"  性格: 3（steady/outgoing/anxious）")
    print(f"  harness=reference, archetype={ARCHETYPE}, seed={SEED}, days={DAYS}")
    print(f"  run_id 版本: v4, user token 见各目录既有约定")
    print(f"  调度: 同 assistant provider → 全部串行")
    print()

    results = []
    for user_provider, user_dir, user_token in USER_DIRS:
        print(f"\n{'─'*96}")
        print(f"user 模型 = {user_provider}（{user_dir}）")
        print(f"{'─'*96}")
        for pers_key, pers_token, pers_cn in PERSONALITIES:
            results.append(run_one(user_provider, user_dir, user_token,
                                    pers_key, pers_token, pers_cn))
        # 该 user 目录完成后补 UUS
        print(f"\n  [UUS 恢复] {user_dir}")
        recover_uus(user_dir, user_token)

    # 汇总
    print("\n" + "=" * 96)
    print("实验汇总")
    print("=" * 96)
    print(f"{'user':<14} {'性格':<10} {'Verdict':<12} {'WMR':>6} {'UUS':>6} {'Hlth':>5}")
    print("-" * 96)
    for r in results:
        run_dir = PROJECT_ROOT / next(u[1] for u in USER_DIRS if u[0] == r["user"]) / r["run_id"]
        report_file = run_dir / "report.json"
        q_file = run_dir / "questionnaire.json"
        rd = json.loads(report_file.read_text(encoding="utf-8")) if report_file.exists() else {}
        qd = json.loads(q_file.read_text(encoding="utf-8")) if q_file.exists() else {}
        wmr = rd.get("in_band_ratio")
        uus = qd.get("uus")
        hlth = rd.get("health_score")
        verdict = rd.get("verdict")
        fmt = lambda v, s: (f"{v:{s}}" if isinstance(v, (int, float)) else "—")
        print(f"  {r['user']:<14} {r['personality']:<10} {verdict or '—':<12} "
              f"{fmt(wmr, '.3f'):>6} {fmt(uus, '.1f'):>6} {fmt(hlth, '.0f'):>5}")
    print("=" * 96)

    # 写 summary
    log_dir = PROJECT_ROOT / USER_DIRS[0][1] / "_sonnet5_completion"
    summary_path = log_dir / "summary_sonnet5_3users.json"
    summary_path.write_text(json.dumps(results, ensure_ascii=False, indent=2),
                            encoding="utf-8")
    print(f"\n产物: {summary_path}")


if __name__ == "__main__":
    main()
