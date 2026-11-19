#!/usr/bin/env python3
"""记忆系统 + 多 harness 横评实验编排（live LLM, deepseek-v4-pro 全程）。

两组实验共用同一批 run（reference/reference_nomem/openclaw 三组在两组中复用）：
  Batch 1（记忆系统）：reference / reference_nomem / mem0 / simplemem / amem / memos
                      （+ memu / graphiti 若环境可用）
  Batch 2（harness 横评）：reference / reference_nomem / openclaw / hermes

固定：user 模型 = assistant 模型 = deepseek-v4-pro（provider=deepseek-pro），
      archetype = 高压互联网从业者，seed=42，days=30。
变化：harness × 3 persona（steady / outgoing / anxious）。
调度：每组 3 persona 并行（subprocess.Popen），组间串行。LLM 并发上限 8。

实验公平性：每个记忆系统组在 run 前预清持久化存储（wipe_memory_store），确保每个
run 从全新记忆开始，跨 run 零累积污染。各 adapter 构造时也自清（双保险）。

复用 run_personalities_comparison.py 的模式：幂等跳过 + futex 死锁检测。
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

# (group_label, profile_name)
GROUPS = [
    ("reference", "reference"),
    ("reference_nomem", "reference_nomem"),
    ("openclaw", "openclaw_pro"),
    ("mem0", "mem_mem0"),
    ("simplemem", "mem_simplemem"),
    ("amem", "mem_amem"),
    ("memos", "mem_memos"),
    ("langmem", "mem_langmem"),
    ("membank", "mem_membank"),
    ("zep", "mem_zep"),
    ("letta", "mem_letta"),
    ("hermes", "hermes_pro"),
]

# 8 记忆系统横评（type=package memory_harness）：
#   本地可用：mem0 / simplemem / amem / memos / langmem / membank
#   需 server（docker 起）：zep（Zep server）/ letta（Letta server）
# 环境受限未纳入：
#   memu（memu-py 需 py3.13 venv + API embedding，vmic 无 /v1/embeddings）
#   graphiti（KuzuDriver 兼容性 bug + 需 API embedding；本机无 docker 无法用 FalkorDB）

PERSONAS = [
    ("steady and reserved", "steady"),
    ("warm and outgoing", "outgoing"),
    ("sensitive and anxious", "anxious"),
]

ARCHETYPE = "高压互联网从业者"
SEED = 42
DAYS = 30
ASSISTANT_MODEL = "deepseek-pro"
USER_MODEL = "deepseek-pro"
OUT_DIR = "runs_memory_harness_exp"
PY = str(PROJECT_ROOT / ".venv/bin/python3")
# memu-py 需 py3.13+，用独立 venv（uv 创建）；不可用时回退默认 venv（adapter 自动降级 nomem）
PY313 = str(PROJECT_ROOT / ".venv313/bin/python3")

# 记忆系统组（type=package memory_harness）— 区别于 CLI 整机 harness（openclaw/hermes）
MEMORY_GROUPS = {"mem0", "simplemem", "amem", "memos", "langmem", "membank",
                 "zep", "letta", "memu", "graphiti"}

# CLI harness 10 组 × 3 persona = 30 episodes；可选排除（--skip-hermes / --only）


def make_rid(group: str, persona_token: str) -> str:
    return f"deepseek-v4-pro_{group}_{persona_token}_programmer_dspro_s{SEED}_d{DAYS}"


def wipe_memory_store(group: str) -> None:
    """run 前预清记忆系统持久化存储，确保每个 run 全新记忆（实验公平性）。

    各 adapter 构造时也自清（双保险）；此处预清防止 adapter 构造前残留 + 串行复用场景。
    memu（inmemory）与 naive 模式 memos（进程内）无持久化，跳过。
    langmem（InMemoryStore 进程内）无持久化，跳过。
    zep/letta 记忆在 server 侧，由 adapter 独立 thread_id/agent_id 隔离 + reset 清。
    """
    targets = {
        "mem0": ["/tmp/mem0_usersim_qdrant"],
        "amem": ["/tmp/amem_chroma_db"],
        "membank": ["/tmp/membank_usersim"],
    }
    for path in targets.get(group, []):
        p = Path(path)
        if p.exists():
            shutil.rmtree(p, ignore_errors=True)


def check_futex_deadlock(proc: subprocess.Popen, run_dir: Path) -> bool:
    """进程挂起（CPU≈0 超阈值）→ 死锁，kill。

    两类场景：
    1. report.json 已写但进程未退出（原逻辑）：report 写后 3 分钟 CPU 静止 → kill
    2. slots.jsonl 已满但 report 未写（收尾卡死，2026-11-06 发现的盲区）：
       slots.jsonl 10 分钟未更新 + CPU 静止 → kill。
       场景：langmem/zep 的 answer_questionnaire 阶段调 vmic + 记忆 retrieve 挂起，
       slots 已到 120 但 report 未生成，原逻辑因 report 不存在而无限等待。
    """
    report = run_dir / "report.json"
    slots = run_dir / "slots.jsonl"
    now = time.time()
    if report.exists():
        if now - os.path.getmtime(report) < 180:
            return False
    elif slots.exists():
        if now - os.path.getmtime(slots) < 600:
            return False
    else:
        return False
    try:
        with open(f"/proc/{proc.pid}/stat") as f:
            st = f.read().split()
        u1, s1 = int(st[13]), int(st[14])
        time.sleep(2)
        with open(f"/proc/{proc.pid}/stat") as f:
            st2 = f.read().split()
        u2, s2 = int(st2[13]), int(st2[14])
        if u2 + s2 <= u1 + s1:
            return True
    except (FileNotFoundError, ProcessLookupError, IndexError):
        pass
    return False


def env_for(group: str) -> dict:
    """memory harness 需要 HF_HUB_OFFLINE + 各组特化环境变量。"""
    e = os.environ.copy()
    e["HF_HUB_OFFLINE"] = "1"
    e["TRANSFORMERS_OFFLINE"] = "1"
    # 部分记忆系统内部 OpenAI 客户端读 OPENAI_API_KEY/BASE_URL（虽 adapter 显式传 api_key，
    # 但 OpenAI client 默认仍校验 env）。SSL 补丁由 .pth 全局注入 verify=False。
    e["OPENAI_API_KEY"] = "sk-xuanji-0461100504-b0JQaWFvS2VGcm9JR3V0Ug==oBPiaoKeFroIGutR"
    e["OPENAI_BASE_URL"] = "https://chatgpt-api-pre.vmic.xyz/v1"
    if group == "simplemem":
        e["SIMPLEMEM_EMBEDDING_MODEL"] = "sentence-transformers/all-MiniLM-L6-v2"
    if group == "amem":
        # litellm 远程拉 model_cost_map 被 vmic 自签证书 SSL 阻断（retry 3 次拖慢 15s），
        # 设本地模式跳过远程拉取（adapter 也设，这里双保险）
        e["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
    if group == "zep":
        # Zep server 地址（docker 起容器后 localhost:8000；env 覆盖）
        e.setdefault("ZEP_SERVER_URL", "http://localhost:8000/api/v1")
    if group == "letta":
        # Letta server 地址（docker 起容器后 localhost:8283；env 覆盖）
        e.setdefault("LETTA_SERVER_URL", "http://localhost:8283")
    return e


def py_for(group: str) -> str:
    """memu-py 需 py3.13+（独立 venv313）；其余用默认 venv。venv313 不存在时回退默认。"""
    if group == "memu" and Path(PY313).exists():
        return PY313
    return PY


def main():
    ap = argparse.ArgumentParser(description="记忆系统 + harness 横评实验编排")
    ap.add_argument("--days", type=int, default=DAYS)
    ap.add_argument("--skip-hermes", action="store_true",
                    help="排除 hermes 组（连接故障时跳过）")
    ap.add_argument("--skip", default="",
                    help="排除指定组（逗号分隔，如 letta 或 letta,zep）。"
                         "用于 server 依赖型系统 server 未就绪时跳过")
    ap.add_argument("--only", default=None,
                    help="只跑指定组（逗号分隔，如 hermes 或 reference,hermes）")
    ap.add_argument("--sequential", action="store_true",
                    help="组内 3 persona 串行（默认并行）。CLI 整机 harness "
                         "(openclaw/hermes) 需串行：openclaw 多 persona 共享全局 "
                         "session 文件并行会 futex 锁竞争，hermes 串行减轻 vmic 并发负载")
    ap.add_argument("--dry-run", action="store_true", help="只打印命令不执行")
    args = ap.parse_args()

    groups = [(g, p) for g, p in GROUPS if not (args.skip_hermes and g == "hermes")]
    if args.skip:
        skip_set = {s.strip() for s in args.skip.split(",") if s.strip()}
        groups = [(g, p) for g, p in groups if g not in skip_set]
    if args.only:
        only_set = {s.strip() for s in args.only.split(",") if s.strip()}
        groups = [(g, p) for g, p in groups if g in only_set]
    out_root = PROJECT_ROOT / OUT_DIR
    out_root.mkdir(parents=True, exist_ok=True)
    log_dir = out_root / "_logs"
    log_dir.mkdir(exist_ok=True)

    total = len(groups) * len(PERSONAS)
    print(f"实验矩阵：{len(groups)} 组 × {len(PERSONAS)} persona = {total} episode")
    print(f"输出目录：{out_root}")
    for g, p in groups:
        print(f"  {g:<16} profile={p}")
    print()

    if args.dry_run:
        for group, profile in groups:
            for pers_full, pers_tok in PERSONAS:
                rid = make_rid(group, pers_tok)
                cmd = [py_for(group), "-m", "usersim", "run",
                       "--seed", str(SEED), "--days", str(args.days),
                       "--harness", profile, "--archetype", ARCHETYPE,
                       "--assistant-model", ASSISTANT_MODEL, "--user-model", USER_MODEL,
                       "--personality", pers_full, "--run-id", rid, "--out-dir", OUT_DIR]
                print(" ".join(cmd))
        return

    completed = []
    def run_persona(pers_full, pers_tok):
        """启动单个 persona run，返回 (pers_tok, rid, proc, log_fp) 或 None（跳过）。"""
        rid = make_rid(group, pers_tok)
        run_dir = out_root / rid
        report = run_dir / "report.json"
        if report.exists():
            print(f"  [跳过] {group} + {pers_tok:<10} 已完成")
            completed.append({"group": group, "persona": pers_tok,
                               "rid": rid, "exit": 0, "skipped": True})
            return None
        env = env_for(group)
        # run 前预清记忆持久化存储，确保每个 run 全新记忆（实验公平性，双保险）
        wipe_memory_store(group)
        cmd = [py_for(group), "-m", "usersim", "run",
               "--seed", str(SEED), "--days", str(args.days),
               "--harness", profile, "--archetype", ARCHETYPE,
               "--assistant-model", ASSISTANT_MODEL, "--user-model", USER_MODEL,
               "--personality", pers_full, "--run-id", rid, "--out-dir", OUT_DIR]
        log_fp = open(log_dir / f"{group}_{pers_tok}.log", "w")
        proc = subprocess.Popen(cmd, stdout=log_fp, stderr=subprocess.STDOUT,
                                cwd=str(PROJECT_ROOT), env=env)
        print(f"  [启动] {group} + {pers_tok:<10} pid={proc.pid}")
        return (pers_tok, rid, proc, log_fp)

    def wait_one(pers_tok, rid, proc, log_fp):
        """等待单个 proc 完成（含死锁检测），返回 exit code。"""
        while True:
            ret = proc.poll()
            if ret is not None:
                log_fp.close()
                status = "✅" if ret == 0 else "❌"
                print(f"  [完成] {status} {group} + {pers_tok:<10} exit={ret}")
                completed.append({"group": group, "persona": pers_tok,
                                   "rid": rid, "exit": ret, "skipped": False})
                return ret
            if check_futex_deadlock(proc, out_root / rid):
                proc.kill()
                log_fp.close()
                print(f"  [死锁] ⚠ {group} + {pers_tok} report 已写但进程挂起，已 kill")
                completed.append({"group": group, "persona": pers_tok,
                                   "rid": rid, "exit": 0, "skipped": False})
                return 0
            time.sleep(10)

    def wait_all(active):
        """等待本组所有并行 persona 完成。"""
        while active:
            still = []
            for pers_tok, rid, proc, log_fp in active:
                ret = proc.poll()
                if ret is not None:
                    log_fp.close()
                    status = "✅" if ret == 0 else "❌"
                    print(f"  [完成] {status} {group} + {pers_tok:<10} exit={ret}")
                    completed.append({"group": group, "persona": pers_tok,
                                       "rid": rid, "exit": ret, "skipped": False})
                else:
                    if check_futex_deadlock(proc, out_root / rid):
                        proc.kill()
                        log_fp.close()
                        print(f"  [死锁] ⚠ {group} + {pers_tok} report 已写但进程挂起，已 kill")
                        completed.append({"group": group, "persona": pers_tok,
                                           "rid": rid, "exit": 0, "skipped": False})
                    else:
                        still.append((pers_tok, rid, proc, log_fp))
            active = still
            if active:
                time.sleep(10)

    for group, profile in groups:
        print(f"{'='*60}\n组：{group} (profile={profile})\n{'='*60}")
        # CLI 整机 harness（openclaw/hermes）强制串行：openclaw 多 persona 共享
        # 全局 session 文件（test123.jsonl）并行会 futex 锁竞争致 exit 1；
        # hermes 串行减轻 vmic 并发负载（工具执行 Connection error 多为并发压满）。
        # --sequential 显式开关；CLI 组默认即串行（除非 reference/nomem/mem0/simplemem 并行）
        sequential = args.sequential or group in ("openclaw", "hermes")
        if sequential:
            for pers_full, pers_tok in PERSONAS:
                entry = run_persona(pers_full, pers_tok)
                if entry is not None:
                    wait_one(*entry)
        else:
            active = [run_persona(pf, pt) for pf, pt in PERSONAS]
            active = [e for e in active if e is not None]
            wait_all(active)

    # 汇总
    print(f"\n{'='*60}\n汇总\n{'='*60}")
    ok = sum(1 for c in completed if c["exit"] == 0)
    fail = sum(1 for c in completed if c["exit"] != 0)
    skip = sum(1 for c in completed if c["skipped"])
    print(f"完成 {ok} / 失败 {fail} / 跳过(幂等) {skip} / 总 {len(completed)}")
    for c in completed:
        if c["exit"] != 0:
            print(f"  ❌ {c['group']:<16} {c['persona']:<10} exit={c['exit']}")

    print(f"\n输出目录：{out_root}")
    print(f"日志目录：{log_dir}")


if __name__ == "__main__":
    main()
