#!/usr/bin/env python3
"""统一实验运行脚本：全参数化 × 强一致性 × 自动恢复

实验设计：
- user agent 和 assistant agent 的模型均可通过 CLI 选择
- run_id 编码全部变量维度，相同参数 → 相同 run_id → 幂等（跳过已完成的 run）
- 不同模型并行运行，同模型内串行排队（避免同 provider QPS 限流）
- 可选自动恢复 degraded UUS（--recover-uus 调 rerun_questionnaire.py）
- 可选自动检测并 kill futex 死锁进程（report 写完后进程挂起）

run_id 格式（强一致性核心）：
  {display_name}_{harness}_{pers_token}_{archetype_token}_{user_token}_s{seed}_d{days}_v4

用法示例：
  # 默认：7 模型 × 3 性格 × reference harness × deepseek-pro user × seed=42 × 30 天
  python3 scripts/experiments/run_personalities_comparison.py

  # 选择 user 模型为 deepseek flash
  python3 scripts/experiments/run_personalities_comparison.py --user-model ds-v4-flash

  # 选择 assistant 模型子集 + 性格子集
  python3 scripts/experiments/run_personalities_comparison.py \\
    --assistant-models deepseek-pro,claude-opus-48 \\
    --personalities "steady and reserved","sensitive and anxious"

  # 换 harness 和 archetype
  python3 scripts/experiments/run_personalities_comparison.py \\
    --harness reference_nomem --archetype 备考研究生

  # 完成后自动补 degraded UUS
  python3 scripts/experiments/run_personalities_comparison.py --recover-uus

  # 查看可用参数
  python3 scripts/experiments/run_personalities_comparison.py --list-providers
  python3 scripts/experiments/run_personalities_comparison.py --list-personalities
  python3 scripts/experiments/run_personalities_comparison.py --list-archetypes

  # 只打印命令不执行
  python3 scripts/experiments/run_personalities_comparison.py --dry-run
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

# ── 默认值与映射表 ──────────────────────────────────────────────

# 默认 assistant 模型列表：(provider 名, 显示名)
# provider 名对应 config/llm.toml [providers.*]
DEFAULT_MODELS: list[tuple[str, str]] = [
    ("deepseek-pro", "deepseek-v4-pro"),
    ("ds-v4-flash", "deepseek-v4-flash"),
    ("claude-opus-48", "claude-opus-4.8"),
    ("gpt-5", "gpt-5"),
    ("gpt-56-luna", "gpt-5.6-luna"),
    ("gpt-56-terra", "gpt-5.6-terra"),
    ("gpt-54-nano", "gpt-5.4-nano"),
]

# 性格映射：(英文键, 中文显示名, run_id token)
# 英文键须与 usersim/world/persona.py:PERSONALITIES 的键一致
PERSONALITIES: list[tuple[str, str, str]] = [
    ("steady and reserved", "沉稳内敛", "steady"),
    ("warm and outgoing", "热情外向", "outgoing"),
    ("sensitive and anxious", "敏感焦虑", "anxious"),
]

# archetype 中文名 → run_id 文件夹 token（唯一映射源）
# 键须与 usersim/world/i18n_map.py:ARCHETYPE_MAP 的键一致
ARCHETYPE_TOKEN: dict[str, str] = {
    "高压互联网从业者": "programmer",
    "自由插画师": "illustrator",
    "备考研究生": "graduatestudent",
    "初创公司创始人": "founder",
    "倒班护士": "nurse",
    "远程程序员": "softwareengineer",
}

# user provider → run_id 命名段（区分不同 user 模型的对照组）
USER_TOKEN: dict[str, str] = {
    "deepseek-pro": "dspro",
    "ds-v4-flash": "dsflash",
    "deepseek-flash": "dsflash",
    "claude-opus-48": "claudeopus",
    "gpt-5": "gpt5",
    "gpt-56-luna": "gpt56luna",
    "gpt-54-nano": "gpt54nano",
    "glm-52": "glm52",
    "gemini-3-flash": "gemini3flash",
    "qwen35-flash": "qwen35flash",
}

# 默认参数
DEFAULT_USER_MODEL = "deepseek-pro"
DEFAULT_HARNESS = "reference"
DEFAULT_ARCHETYPE = "高压互联网从业者"
DEFAULT_SEED = 42
DEFAULT_DAYS = 30
RUN_ID_VERSION = "v4"


# ── 辅助函数 ────────────────────────────────────────────────────

def list_providers() -> list[tuple[str, str]]:
    """从 config/llm.toml 读取所有 [providers.*] 的 (provider_name, model_name)。"""
    import re
    llm_toml = PROJECT_ROOT / "config" / "llm.toml"
    text = llm_toml.read_text(encoding="utf-8")
    providers = []
    for m in re.finditer(r'^\[providers\.([\w-]+)\]', text, re.MULTILINE):
        name = m.group(1)
        if name == "local":
            continue
        # 找紧跟的 model = "..." 行
        after = text[m.end():m.end() + 500]
        model_m = re.search(r'model\s*=\s*"([^"]+)"', after)
        model_name = model_m.group(1) if model_m else "?"
        providers.append((name, model_name))
    return providers


def list_personalities() -> list[tuple[str, str]]:
    """从 persona.py:PERSONALITIES 读取所有 (key, note)。"""
    try:
        from usersim.world.persona import get_personalities
        pers = get_personalities()
        return [(k, v.get("note", "")) for k, v in pers.items()]
    except Exception:
        return [(k, n) for k, n, _ in PERSONALITIES]


def list_archetypes() -> list[tuple[str, str]]:
    """从 i18n_map.ARCHETYPE_MAP 读取所有 (中文名, 英文名)。"""
    try:
        from usersim.world.i18n_map import ARCHETYPE_MAP
        return list(ARCHETYPE_MAP.items())
    except Exception:
        return [(k, k) for k in ARCHETYPE_TOKEN]


def make_run_id(display_name: str, harness: str, pers_token: str,
               archetype_token: str, user_token: str,
               seed: int, days: int) -> str:
    """构建确定性 run_id：相同参数 → 相同 run_id。"""
    return (f"{display_name}_{harness}_{pers_token}_{archetype_token}_"
            f"{user_token}_s{seed}_d{days}_{RUN_ID_VERSION}")


def get_archetype_token(archetype: str) -> str:
    """archetype 中文名 → run_id 文件夹 token。"""
    token = ARCHETYPE_TOKEN.get(archetype)
    if not token:
        print(f"⚠ 未知 archetype {archetype!r}，用拼音首字母作 token")
        token = archetype
    return token


def get_user_token(user_provider: str) -> str:
    """user provider 名 → run_id 命名段。"""
    return USER_TOKEN.get(user_provider, user_provider.replace("-", ""))


# ── futex 死锁检测 ──────────────────────────────────────────────

def _cpu_frozen(proc: subprocess.Popen) -> bool:
    """2 秒内进程 CPU 时间（utime+stime，jiffies）无增量 → 视为 CPU 静止（死锁特征）。"""
    try:
        pid = proc.pid
        with open(f"/proc/{pid}/stat") as f:
            stat = f.read().split()
        utime = int(stat[13])
        stime = int(stat[14])
    except (FileNotFoundError, ProcessLookupError, IndexError):
        return False
    time.sleep(2)
    try:
        with open(f"/proc/{pid}/stat") as f:
            stat2 = f.read().split()
        utime2 = int(stat2[13])
        stime2 = int(stat2[14])
        # 2 秒内 CPU 时间没增加 → 静止
        return (utime2 + stime2) <= (utime + stime)
    except (FileNotFoundError, ProcessLookupError, IndexError):
        return False


def check_futex_deadlock(proc: subprocess.Popen, run_dir: Path,
                          resp_timeout: float = 1000.0) -> bool:
    """检测进程是否因 futex 死锁而挂起（CPU=0% 且超出应超时降级的窗口）。

    两种死锁形态都覆盖：
    - **post-report 死锁**：report.json 已写但进程不退（原判定）——report.json mtime>3min + CPU≈0。
    - **mid-sim 死锁**（qwen35-flash 批次主故障）：runner 的 plan_slot/speak/on_turn/session_closed
      等 broker.submit 卡在 futex_do_wait，event.wait(resp_timeout) 未按时返回 → 无 AgentTimeout
      降级消息、slots/turns 双双停滞。判定：slots.jsonl 与 turns.jsonl 的 mtime 均老于
      resp_timeout + 100s 缓冲（超出合法重试窗口首段仍无任何输出），且 2s 内进程 CPU 时间无增量。

    单一 mtime 指标会误判正在跑慢 LLM（单次往返可达数百秒）的 run 为卡死，故要求
    **slots 与 turns 双指标同时老化** + CPU 静止，三者 AND。
    """
    if proc.poll() is not None:
        return False  # 已退出（含被 kill），不归此处处理

    # ---- 形态 1：post-report 死锁（report.json 已写但进程不退）----
    report_file = run_dir / "report.json"
    if report_file.exists():
        report_mtime = os.path.getmtime(report_file)
        if time.time() - report_mtime < 180:  # 3 分钟内写的，可能还在收尾
            return False
        return _cpu_frozen(proc)

    # ---- 形态 2：mid-sim 死锁（无 report.json，slots/turns 双双停滞超出超时窗口）----
    slots_file = run_dir / "slots.jsonl"
    turns_file = run_dir / "turns.jsonl"
    # 首槽启动期（slots/turns 都还没落盘）给足宽限：从进程启动计时
    try:
        pid = proc.pid
        proc_start = os.path.getmtime(f"/proc/{pid}")  # 进程级目录 mtime≈启动后首次访问
    except (FileNotFoundError, ProcessLookupError):
        return False
    now = time.time()
    slots_age = now - (os.path.getmtime(slots_file) if slots_file.exists() else proc_start)
    turns_age = now - (os.path.getmtime(turns_file) if turns_file.exists() else proc_start)
    # 合法重试窗口首段 = resp_timeout + 100s 缓冲；超过此窗口仍无任何输出 → event.wait 未超时 → 死锁
    threshold = resp_timeout + 100
    if slots_age < threshold or turns_age < threshold:
        return False  # 仍在合法慢往返/重试窗口内，不判
    return _cpu_frozen(proc)


# ── 主函数 ──────────────────────────────────────────────────────

def main() -> None:
    ap = argparse.ArgumentParser(
        description="统一实验运行脚本（全参数化 × 强一致性 × 自动恢复）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="示例:\n"
               "  # 默认全量实验\n"
               "  python3 scripts/experiments/run_personalities_comparison.py\n\n"
               "  # 选择 user 模型\n"
               "  python3 scripts/experiments/run_personalities_comparison.py --user-model ds-v4-flash\n\n"
               "  # 选择 assistant 模型 + 性格子集\n"
               "  python3 scripts/experiments/run_personalities_comparison.py \\\n"
               '    --assistant-models deepseek-pro,claude-opus-48 \\\n'
               '    --personalities "steady and reserved","sensitive and anxious"\n',
    )
    ap.add_argument("--assistant-models", default=None,
                    help="逗号分隔的 provider 名列表（默认全部 7 个，--list-providers 查看可用值）")
    ap.add_argument("--user-model", default=DEFAULT_USER_MODEL,
                    help=f"user 模型 provider 名（默认 {DEFAULT_USER_MODEL}）")
    ap.add_argument("--personalities", default=None,
                    help='逗号分隔的性格英文键列表（默认全部 3 个，--list-personalities 查看可用值）')
    ap.add_argument("--harness", default=DEFAULT_HARNESS,
                    help=f"assistant 实现名（默认 {DEFAULT_HARNESS}，如 reference / reference_nomem / openclaw）")
    ap.add_argument("--archetype", default=DEFAULT_ARCHETYPE,
                    help=f"职业原型中文名（默认 {DEFAULT_ARCHETYPE}，--list-archetypes 查看可用值）")
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED,
                    help=f"随机种子（默认 {DEFAULT_SEED}）")
    ap.add_argument("--days", type=int, default=DEFAULT_DAYS,
                    help=f"模拟天数（默认 {DEFAULT_DAYS}）")
    ap.add_argument("--log-subdir", default="_personalities_comparison",
                    help="日志/汇总子目录名")
    ap.add_argument("--out-dir", default="runs",
                    help="输出根目录（默认 runs；指定后 usersim run --out-dir 直接写入，避免运行中移动）")
    ap.add_argument("--recover-uus", action="store_true",
                    help="所有 run 完成后自动调 rerun_questionnaire.py 补 degraded UUS")
    ap.add_argument("--dry-run", action="store_true",
                    help="只打印将执行的命令，不启动进程")
    ap.add_argument("--list-providers", action="store_true",
                    help="打印所有可用 provider 名后退出")
    ap.add_argument("--list-personalities", action="store_true",
                    help="打印所有可用性格键后退出")
    ap.add_argument("--list-archetypes", action="store_true",
                    help="打印所有可用职业原型后退出")
    args = ap.parse_args()

    # ── --list-* 辅助功能 ──
    if args.list_providers:
        print("可用 provider（config/llm.toml）：")
        for name, model in list_providers():
            print(f"  {name:<20} model={model}")
        return
    if args.list_personalities:
        print("可用性格（persona.py:PERSONALITIES）：")
        for key, note in list_personalities():
            print(f'  "{key}"')
            if note:
                print(f"    {note}")
        return
    if args.list_archetypes:
        print("可用职业原型（i18n_map.ARCHETYPE_MAP）：")
        for cn, en in list_archetypes():
            token = ARCHETYPE_TOKEN.get(cn, "?")
            print(f"  {cn:<16} → {en} (token: {token})")
        return

    # ── 解析参数 ──
    # assistant 模型
    if args.assistant_models:
        sel = set(args.assistant_models.split(","))
        models = [(p, d) for p, d in DEFAULT_MODELS if p in sel]
        # 如果传入的 provider 不在 DEFAULT_MODELS 里，从 llm.toml 查找
        known_providers = {p for p, _ in DEFAULT_MODELS}
        for p in sel - known_providers:
            all_providers = dict(list_providers())
            if p in all_providers:
                models.append((p, all_providers[p]))
            else:
                print(f"⚠ 未知 provider: {p}（--list-providers 查看可用值）")
    else:
        models = list(DEFAULT_MODELS)

    # 性格
    if args.personalities:
        sel = set(s.strip() for s in args.personalities.split(","))
        personalities = [(k, n, t) for k, n, t in PERSONALITIES if k in sel]
    else:
        personalities = list(PERSONALITIES)

    if not models:
        print("无匹配模型")
        return
    if not personalities:
        print("无匹配性格")
        return

    # archetype token
    archetype_token = get_archetype_token(args.archetype)
    if args.archetype not in ARCHETYPE_TOKEN:
        print(f"⚠ archetype {args.archetype!r} 不在映射表中，token={archetype_token!r}")
        print("  --list-archetypes 查看可用值")

    # user token
    user_token = get_user_token(args.user_model)

    # 构建 run_id 模板
    def make_rid(display_name: str, pers_token: str) -> str:
        return make_run_id(display_name, args.harness, pers_token,
                           archetype_token, user_token, args.seed, args.days)

    # 按模型分组：每个模型有自己的性格 run 队列（串行排队）
    model_queues: dict[str, list[tuple[str, str, str, str, str]]] = {}
    for provider, display_name in models:
        model_queues[display_name] = [
            (display_name, provider, pers_key, pers_name, pers_token)
            for pers_key, pers_name, pers_token in personalities
        ]

    total_runs = sum(len(q) for q in model_queues.values())
    num_models = len(model_queues)

    # 输出目录
    out_root = PROJECT_ROOT / args.out_dir
    log_dir = out_root / args.log_subdir
    if not args.dry_run:
        log_dir.mkdir(parents=True, exist_ok=True)

    print("=" * 96)
    print("统一实验运行")
    print("=" * 96)
    print(f"  assistant 模型: {num_models} 个")
    for p, d in models:
        print(f"    {d} (provider={p})")
    print(f"  user 模型: {args.user_model} (token: {user_token})")
    print(f"  性格: {len(personalities)} 个")
    for k, n, _ in personalities:
        print(f"    {n} ({k})")
    print(f"  harness: {args.harness}")
    print(f"  archetype: {args.archetype} (token: {archetype_token})")
    print(f"  seed={args.seed}  days={args.days}")
    print(f"  run_id 版本: {RUN_ID_VERSION}")
    print(f"  run_id 格式: {{model}}_{args.harness}_{{pers}}_{archetype_token}_{user_token}_s{args.seed}_d{args.days}_{RUN_ID_VERSION}")
    print(f"  总 run 数: {total_runs}")
    print(f"  调度: 不同模型并行（最多 {num_models} 个同时），同模型内串行排队")
    if args.recover_uus:
        print(f"  UUS 恢复: 完成后自动调 rerun_questionnaire.py")
    print()

    # 构建 CLI 基础命令
    cmd_base = [
        sys.executable, "-m", "usersim", "run",
        "--seed", str(args.seed),
        "--days", str(args.days),
        "--harness", args.harness,
        "--archetype", args.archetype,
        "--user-model", args.user_model,
        "--out-dir", args.out_dir,
    ]

    # ── --dry-run ──
    if args.dry_run:
        print("[dry-run] 将执行以下命令（同模型内按顺序串行，不同模型可并行）：\n")
        for provider, display_name in models:
            print(f"  # 模型 {display_name}（provider={provider}）—— 以下 {len(personalities)} 个串行：")
            for pers_key, pers_name, pers_token in personalities:
                run_id = make_rid(display_name, pers_token)
                cmd = cmd_base + [
                    "--assistant-model", provider,
                    "--personality", pers_key,
                    "--run-id", run_id,
                ]
                print("    " + " ".join(cmd))
            print()
        print(f"共 {total_runs} 条 run，{num_models} 个模型并行。")
        return

    # ── 调度：不同模型并行，同模型串行 ──
    # active: (display_name, provider, pers_key, pers_name, run_id, Popen, log_fp)
    active: list[tuple[str, str, str, str, str, subprocess.Popen, object]] = []
    completed: list[dict] = []

    # runner 的 agent 响应超时（用于 futex 死锁判定的合法重试窗口阈值）
    try:
        from usersim.config import load_system_config
        _resp_timeout = float((load_system_config().get("agent_api", {}) or {})
                              .get("response_timeout_sec", 1000))
    except Exception:  # noqa: BLE001 — 配置读不到就用默认 1000
        _resp_timeout = 1000.0
    # futex 死锁后重试上限：同一 (model, persona) 因 futex 被 kill 的次数；
    # 超过即放弃（标记完成 + 记录），避免死循环重试一个系统性死锁的 run。
    FUTEX_RETRY_MAX = 2
    futex_retry: dict[tuple[str, str], int] = {}

    while any(model_queues.values()) or active:
        # 启动新 run：为每个有空闲槽位（无活跃 run）且队列非空的模型启动下一个
        active_models = {m for m, _, _, _, _, _, _ in active}
        for model_display, queue in list(model_queues.items()):
            if not queue or model_display in active_models:
                continue
            display_name, provider, pers_key, pers_name, pers_token = queue.pop(0)
            run_id = make_rid(display_name, pers_token)
            run_dir = out_root / run_id

            # 幂等：跳过已完成的 run（report.json 已存在）
            if (run_dir / "report.json").exists():
                print(f"  [跳过] {display_name} + {pers_name:<10} 已完成（report.json 存在）")
                completed.append({
                    "model": display_name, "provider": provider,
                    "personality": pers_key, "pers_name": pers_name,
                    "run_id": run_id, "exit_code": 0, "skipped": True,
                })
                continue

            cmd = cmd_base + [
                "--assistant-model", provider,
                "--personality", pers_key,
                "--run-id", run_id,
            ]
            log_file = log_dir / f"{provider}_{pers_token}.log"
            log_fp = open(log_file, "w")
            proc = subprocess.Popen(cmd, stdout=log_fp, stderr=subprocess.STDOUT,
                                     cwd=str(PROJECT_ROOT))
            active.append((display_name, provider, pers_key, pers_name, run_id, proc, log_fp))
            print(f"  [启动] {display_name:<22} + {pers_name:<10} provider={provider:<16} pid={proc.pid}")

        # 检查活跃进程
        still_active = []
        for display_name, provider, pers_key, pers_name, run_id, proc, log_fp in active:
            ret = proc.poll()
            if ret is not None:
                log_fp.close()
                status = "✅" if ret == 0 else "❌"
                print(f"  [完成] {status} {display_name:<22} + {pers_name:<10} exit={ret}")
                completed.append({
                    "model": display_name, "provider": provider,
                    "personality": pers_key, "pers_name": pers_name,
                    "run_id": run_id, "exit_code": ret, "skipped": False,
                })
            else:
                # futex 死锁检测（覆盖 post-report 与 mid-sim 两种形态）
                run_dir = out_root / run_id
                if check_futex_deadlock(proc, run_dir, resp_timeout=_resp_timeout):
                    proc.kill()
                    log_fp.close()
                    key = (display_name, pers_key)
                    n = futex_retry.get(key, 0) + 1
                    futex_retry[key] = n
                    if n <= FUTEX_RETRY_MAX:
                        # 重试：把该 persona 重新插回模型队列头部（覆盖 partial 目录由 run_live unlink）
                        model_queues[display_name].insert(
                            0, (display_name, provider, pers_key, pers_name, pers_token))
                        print(f"  [死锁] ⚠ {display_name:<22} + {pers_name:<10} "
                              f"futex 死锁（mid-sim/post-report，CPU 静止 + 超 resp_timeout 窗口），"
                              f"已 kill，重新排队（第 {n}/{FUTEX_RETRY_MAX} 次重试）")
                    else:
                        # 重试耗尽：放弃该 persona（标记完成），避免死循环
                        print(f"  [死锁] ⚠ {display_name:<22} + {pers_name:<10} "
                              f"futex 死锁重试 {n-1} 次仍卡死，放弃该 persona（partial 数据保留，"
                              f"须事后手动补跑）")
                        completed.append({
                            "model": display_name, "provider": provider,
                            "personality": pers_key, "pers_name": pers_name,
                            "run_id": run_id, "exit_code": 0, "skipped": False,
                            "futex_killed": True, "futex_abandoned": True,
                        })
                else:
                    still_active.append((display_name, provider, pers_key, pers_name, run_id, proc, log_fp))
        active = still_active
        if active:
            time.sleep(5)

    # ── UUS 自动恢复 ──
    if args.recover_uus:
        print("\n" + "=" * 96)
        print("UUS 自动恢复（rerun_questionnaire.py）")
        print("=" * 96)
        pattern = f"*{args.harness}*{archetype_token}*{user_token}_s{args.seed}_d{args.days}_{RUN_ID_VERSION}"
        rerun_cmd = [
            sys.executable, "scripts/maintenance/rerun_questionnaire.py",
            "--runs-root", args.out_dir,
            "--pattern", pattern,
        ]
        print(f"  pattern: {pattern}")
        result = subprocess.run(rerun_cmd, cwd=str(PROJECT_ROOT), capture_output=True, text=True)
        print(result.stdout[-500:] if result.stdout else "(无输出)")
        if result.returncode != 0:
            print(f"  ⚠ rerun_questionnaire.py 退出码: {result.returncode}")

    # ── 汇总 ──
    print("\n" + "=" * 96)
    print("实验汇总")
    print("=" * 96)
    results = []
    for r in completed:
        run_dir = out_root / r["run_id"]
        report_file = run_dir / "report.json"
        q_file = run_dir / "questionnaire.json"
        report_data = None
        q_data = None
        if report_file.exists():
            report_data = json.loads(report_file.read_text(encoding="utf-8"))
        if q_file.exists():
            q_data = json.loads(q_file.read_text(encoding="utf-8"))

        if report_data:
            uus = q_data.get("uus") if q_data else None
            results.append({
                "assistant_model": r["model"],
                "assistant_provider": r.get("provider"),
                "user_model": args.user_model,
                "personality": r.get("personality", "?"),
                "harness": args.harness,
                "archetype": args.archetype,
                "seed": args.seed,
                "days": args.days,
                "exit_code": r["exit_code"],
                "verdict": report_data.get("verdict"),
                "WMR": report_data.get("in_band_ratio"),
                "Recovery": report_data.get("est_err_final"),
                "UUS": uus,
                "Fidelity": report_data.get("wsc_coherence_score"),
                "health_score": report_data.get("health_score"),
                "run_id": r["run_id"],
                "run_dir": str(run_dir),
            })
        else:
            results.append({
                "assistant_model": r["model"],
                "assistant_provider": r.get("provider"),
                "user_model": args.user_model,
                "personality": r.get("personality", "?"),
                "harness": args.harness,
                "archetype": args.archetype,
                "seed": args.seed,
                "days": args.days,
                "exit_code": r["exit_code"],
                "verdict": None, "WMR": None, "Recovery": None,
                "UUS": None, "Fidelity": None,
                "health_score": None,
                "run_id": r["run_id"],
                "run_dir": str(run_dir) if run_dir.exists() else None,
            })

    # 打印表格（paper 口径：WMR/Recovery/UUS/Fidelity）
    print(f"{'模型':<22} {'性格':<10} {'Verdict':<14} {'WMR':>6} {'Recov':>7} "
          f"{'UUS':>6} {'Fid':>5} {'Hlth':>5}")
    print("-" * 96)
    for r in results:
        wmr = f"{r['WMR']:.3f}" if r["WMR"] is not None else "—"
        rec = f"{r['Recovery']:.3f}" if r["Recovery"] is not None else "—"
        uus = f"{r['UUS']:.1f}" if r["UUS"] is not None else "—"
        fid = f"{r['Fidelity']:.2f}" if r["Fidelity"] is not None else "—"
        hlth = f"{r['health_score']:.0f}" if r["health_score"] is not None else "—"
        print(f"  {r['assistant_model']:<20} {r['personality']:<10} "
              f"{r['verdict'] or 'error':<14} {wmr:>6} {rec:>7} {uus:>6} {fid:>5} {hlth:>5}")
    print("=" * 96)

    # 统计
    total = len(results)
    done = sum(1 for r in results if r["verdict"] is not None)
    degraded_uus = sum(1 for r in results if r["UUS"] is None)
    print(f"\n总计: {total} | 完成: {done} | UUS degraded: {degraded_uus}")
    if degraded_uus > 0 and not args.recover_uus:
        print(f"  ⚠ {degraded_uus} 个 run 的 UUS 为空，加 --recover-uus 自动补齐")

    # 写 summary.json
    summary_path = log_dir / "summary.json"
    summary_path.write_text(json.dumps(results, ensure_ascii=False, indent=2),
                            encoding="utf-8")
    print(f"\n产物: {summary_path}")
    print(f"日志: {log_dir}/")


if __name__ == "__main__":
    main()
