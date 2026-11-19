"""命令行入口：python -m usersim run / bench / eval / continue / serve / agent

replay 模式已下线：run/bench 只跑 live（真实 LLM 经 agent 接口接入）。
"""

from __future__ import annotations

import argparse
from pathlib import Path

from usersim.config import PROJECT_ROOT, load_system_config
from usersim.evaluator.report import evaluate_run, format_summary
from usersim.runner import run_live


def _run_live_demo(seed: int, days: int, cfg, out_root: Path, *,
                   archetype=None, harness=None, user_impl=None, resume_dir=None,
                   extra_days=0, run_id=None, llm_overrides=None,
                   personality: str | None = None,
                   mem_system: str | None = None) -> Path:
    """live + demo agent：预生成 run_id，spawn demo 回环线程，跑 episode。

    demo agent 与外部 agent 走同一 HTTP 协议（ASGI 回环，不开端口）；
    外部接入（OpenClaw、Hermes 等）请用 serve + python -m usersim agent。
    llm_overrides：按 run 的模型覆盖（{"user": {...}, "assistant": {...}}），记入 meta。
    mem_system：记忆系统名（仅 memory_harness harness 生效，穿透至
    memory_harness.create(system=...) 选 adapter；None = 不指定，用 profile 默认）。
    """
    from datetime import datetime, timezone

    from usersim.agents import prompt_versions
    from usersim.agents.client import spawn_demo_agents
    from usersim.agents.config import default_impl
    from usersim.gateway import BROKER

    # 未指定时解析 profiles 默认实现，并显式记入 meta（可复现性凭证）
    harness = harness or default_impl("assistant")
    user_impl = user_impl or default_impl("user")
    if resume_dir is not None:
        run_id = resume_dir.name
    run_id = run_id or f"live_{seed}_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}"
    stop, _threads = spawn_demo_agents(
        broker=BROKER, harness_name=harness, user_impl=user_impl, run_id=run_id,
        log_dir=out_root / run_id, llm_overrides=llm_overrides, mem_system=mem_system)
    try:
        return run_live(seed=seed, days=days, cfg=cfg, out_root=out_root,
                        archetype=archetype, personality=personality,
                        resume_dir=resume_dir, extra_days=extra_days,
                        run_id=run_id, harness=harness, broker=BROKER, attach="demo",
                        prompt_versions=prompt_versions(),
                        profiles={"user": user_impl, "assistant": harness},
                        llm_overrides=llm_overrides)
    finally:
        stop.set()


def _parse_seeds(text: str) -> list[int]:
    """'1-8' 或 '1,4,7' 或 '1-4,9' → seed 列表。"""
    out: list[int] = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            lo, hi = part.split("-", 1)
            out.extend(range(int(lo), int(hi) + 1))
        else:
            out.append(int(part))
    return sorted(set(out))


def _cmd_bench(args, cfg) -> None:
    from usersim.bench import BenchSpec, estimate_tokens, run_suite
    from usersim.world.catalog import PROFESSIONS

    seeds = _parse_seeds(args.seeds)
    if args.groups:
        groups = [g.strip() for g in args.groups.split(",") if g.strip()]
    else:
        # 默认仅 reference（阳性对照）。失能下界锚点已移除，量程守护改为仅阳性对照自检。
        groups = ["reference"]

    if args.archetypes == "all":
        archetypes: list = [p["archetype"] for p in PROFESSIONS]
    elif args.archetypes:
        archetypes = [a.strip() for a in args.archetypes.split(",") if a.strip()]
    else:
        archetypes = [None]

    spec = BenchSpec(
        seeds=seeds, days=args.days, groups=groups,
        archetypes=archetypes,
        concurrency=args.concurrency,  # None = 全部 episode 同时启动（LLM 侧另有信号量限流）
    )
    episodes = spec.episodes()
    print(f"批量规模：{len(episodes)} episodes = {len(groups)} 组 × {len(archetypes)} 职业 × {len(seeds)} seeds"
          f"，每个 {args.days} 天")
    est = estimate_tokens(spec)
    print(f"⚠️  批量为 live 模式，预估消耗 ≈ {est:,} tokens")
    if args.max_episodes is None:
        print("   需显式指定 --max-episodes 以确认成本。已中止。")
        return
    if len(episodes) > args.max_episodes:
        print(f"   episode 数 {len(episodes)} 超过 --max-episodes {args.max_episodes}。已中止。")
        return

    def on_progress(done: int, total: int, last: dict) -> None:
        m = last["metrics"]
        ess = m.get("ess")
        print(f"  [{done}/{total}] {last['label']:<38} verdict={m.get('verdict'):<12} "
              f"ess={ess:.4f}" if isinstance(ess, float) else f"  [{done}/{total}] {last['label']}")

    result = run_suite(spec, bench_id=args.bench_id, on_progress=on_progress)
    print()
    print(_format_bench(result))
    print(f"\n产物：{result['bench_dir']}")


def _format_bench(result: dict) -> str:
    lines = ["=" * 72, f"批量聚合 · {result['bench_id']}", "=" * 72]
    for name, g in result["aggregate"]["groups"].items():
        cv = (g["metrics"].get("contract_violations") or {}).get("mean")
        cv_s = f"  违约={cv:.1f}" if cv is not None else ""
        lines.append(f"\n[{name}]  n={g['n']}  判定众数={g['verdict_mode']}  "
                     f"占比={g['verdict_share']}  从未回带={g['never_settled']}{cv_s}")
        for key in ("ess", "in_band_ratio", "est_err_final", "est_err_slope_per_day",
                    "health_score"):
            s = g["metrics"].get(key) or {}
            if s.get("mean") is None:
                continue
            ci = f" ±{s['ci95']:.4f}" if s.get("ci95") is not None else ""
            lines.append(f"    {key:<24} {s['mean']:.4f}{ci}   (n={s['n']})")
    disc = result.get("discriminability")
    if disc and disc.get("mode") == "positive_control":
        # 仅阳性对照：好锚点自身不健康 = 疑世界侧/管线回归
        mark = "✅ 通过" if disc["ok"] else "❌ 未通过（疑世界侧/管线回归，本 bench 分数不可信）"
        med = disc.get("ess_good_median")
        med_s = f"{med:.4f}" if isinstance(med, (int, float)) else "—"
        lines += ["", "-" * 72, f"阳性对照（{disc['groups']['good']} 自检）：{mark}",
                  f"    ess 中位数={med_s}（阈值 diverged_ess_min={disc['thresholds']['diverged_ess_min']}）"
                  f"  全员 diverged={disc.get('all_diverged')}"]
    elif disc:
        def _num(v, spec: str) -> str:
            # n<2 时 separation/margin 为 None（单 seed 冒烟等场景），显示 — 而非崩
            return format(v, spec) if isinstance(v, (int, float)) else "—"

        groups = disc.get("groups") or {"good": "good", "poor": "poor"}
        status = disc.get("status") or ("ok" if disc["ok"] else "fail")
        mark = {"ok": "✅ 通过", "borderline": "⚠️ 通过（边缘：ess 均值±SEM 跨阈）", "fail": "❌ 未通过"}[status]
        lines += ["", "-" * 72, f"量程守护（{groups['good']} vs {groups['poor']}）：{mark}"]
        lines.append(f"    ess {groups['good']}={_num(disc['ess_good_mean'], '.4f')}  "
                     f"{groups['poor']}={_num(disc['ess_poor_mean'], '.4f')}")
        lines.append(f"    margin_good={_num(disc['margin_good'], '+.4f')}  "
                     f"margin_poor={_num(disc['margin_poor'], '+.4f')}  "
                     f"separation={_num(disc['separation'], '.2f')}")
        cstat = disc.get("check_status") or {}
        for k, v in disc["checks"].items():
            st = cstat.get(k.replace("_positive", "").replace("_large", ""))
            sym = "⚠" if st == "borderline" else ("✓" if v else "✗")
            lines.append(f"    {sym} {k}")
    integ = (result.get("aggregate") or {}).get("integrity")
    if integ and not integ.get("ok", True):
        # 跨组 turns.jsonl 逐字节相同：疑"输出被复制"回归，本 bench 结果不可信
        lines += ["", "!" * 72,
                  f"🚨 完整性告警：{len(integ['duplicates'])} 对跨组 episode 的 turns.jsonl 逐字节相同"
                  "（疑跨组输出被复制，分数不可信）", "!" * 72]
        for d in integ["duplicates"]:
            lines.append(f"    {d['group_a']}/seed{d['seed_a']}  ≡  {d['group_b']}/seed{d['seed_b']}")
    mde = (result.get("aggregate") or {}).get("mde")
    if disc and mde:
        # 锚点对的统计效力：控制论量程指标（ess）最小可检测均值差/方差比
        groups = disc.get("groups") or {"good": "good", "poor": "poor"}
        pair = next((p for p in mde.get("pairs", [])
                     if {p["a"], p["b"]} == {groups["good"], groups["poor"]}), None)
        es = (pair or {}).get("metrics", {}).get("ess") or {}
        if es.get("mde_mean") is not None:
            lines.append(f"    MDE（{groups['good']} vs {groups['poor']}，ess）："
                         f"均值差 ≥{es['mde_mean']:.4f} · 方差比 ≥{es['mde_var_ratio']:.1f}"
                         f"（α={mde['alpha']}，power={mde['power']}）")
    return "\n".join(lines)


def _cmd_phone_bench(args, cfg) -> None:
    """多模型评测入口。

    两种模式：
    1. --models 指定：用 reference harness + 指定模型并行跑多个 30 天 run
    2. --models 未指定：用 BlueClaw 适配器作为 assistant 接入 benchmark
    """
    from datetime import datetime, timezone

    seed = args.seed if args.seed is not None else int(cfg.run.seed)
    days = args.days if args.days is not None else int(cfg.run.days)

    # ---- 多模型并行模式 ----
    if args.models:
        _cmd_phone_bench_models(args, cfg, seed, days)
        return

    # ---- BlueClaw 适配器模式（原逻辑） ----
    from usersim.agents import prompt_versions
    from usersim.agents.client import spawn_demo_agents
    from usersim.agents.config import default_impl
    from usersim.contracts import HarnessObs
    from usersim.gateway import BROKER
    from usersim.phone_bench.adapter import BlueClawAdapter
    from usersim.runner import run_live

    adapter = BlueClawAdapter(
        host=args.host, port=args.port,
        timeout=args.timeout, skip_adb=args.skip_adb)

    print(f"手机端 Agent 评测（BlueClaw 作为 assistant 接入 benchmark）")
    print(f"  目标: {args.host}:{args.port}")
    print(f"  ADB: {'跳过' if args.skip_adb else '自动连接'}")

    if not args.skip_adb:
        if not adapter.ensure_connected():
            print("  ❌ 设备连接失败")
            return
    else:
        if not adapter._health_check():
            print("  ❌ 健康检查失败，请确认 BlueClaw WebServer 已启动")
            return
    print("  ✅ 设备连接成功")

    user_impl = args.user_impl or default_impl("user")
    run_id = (args.run_id or
              f"phone_{seed}_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}")

    print(f"  seed={seed}  days={days}  user={user_impl}")
    print(f"  run_id={run_id}")
    print()

    stop, _threads = spawn_demo_agents(
        broker=BROKER, harness_name=None, user_impl=user_impl, run_id=run_id,
        log_dir=PROJECT_ROOT / str(cfg.run.out_dir) / run_id,
        roles=("user",))

    def _handle_assistant(req):
        from usersim.contracts.agent_api import (
            AgentResponse, AnswerQuestionnaireRequest, AnswerQuestionnaireResult)
        if req.agent_state:
            adapter.restore(req.agent_state)
        if req.type == "answer_questionnaire":
            p = AnswerQuestionnaireRequest(**req.payload)
            answers = adapter.answer_questionnaire(p.items)
            return AgentResponse(
                request_id=req.request_id,
                result=AnswerQuestionnaireResult(answers=answers).model_dump(),
                agent_state=adapter.snapshot(),
            )
        if req.type != "on_turn":
            raise ValueError(f"BlueClaw 适配器未知请求类型 {req.type!r}")
        obs = HarnessObs(**req.payload)
        turn = adapter.on_turn(obs)
        return AgentResponse(
            request_id=req.request_id,
            result=turn.model_dump(),
            agent_state=adapter.snapshot(),
        )


    BROKER.register_local("assistant", _handle_assistant)

    try:
        out_root = PROJECT_ROOT / (args.out_dir or str(cfg.run.out_dir))
        run_dir = run_live(
            seed=seed, days=days, cfg=cfg, out_root=out_root,
            run_id=run_id, harness="blueclaw", broker=BROKER,
            attach="external",
            prompt_versions=prompt_versions(),
            profiles={"user": user_impl, "assistant": "blueclaw"})
    finally:
        stop.set()
        BROKER.register_local("assistant", None)

    report = evaluate_run(run_dir, cfg)
    print(format_summary(report))
    print(f"\n产物: {run_dir}")


def _cmd_phone_bench_models(args, cfg, seed: int, days: int) -> None:
    """多模型并行评测：reference harness + 多 assistant 模型，user 统一用一个模型。

    使用 subprocess 启动独立进程，避免 BROKER 全局单例冲突。
    """
    import json
    import subprocess
    import sys
    import time
    from datetime import datetime, timezone

    models = [m.strip() for m in args.models.split(",") if m.strip()]
    user_model = args.user_model
    harness = args.harness or "reference"
    out_root = PROJECT_ROOT / (args.out_dir or str(cfg.run.out_dir))
    workers = args.concurrency or len(models)

    print(f"多模型并行评测（多进程）")
    print(f"  模型数: {len(models)}")
    print(f"  harness: {harness}")
    print(f"  user_model: {user_model or '配置默认'}")
    print(f"  seed={seed}  days={days}")
    print(f"  并发: {workers}")
    print()

    cmd_base = [
        sys.executable, "-m", "usersim", "run",
        "--seed", str(seed),
        "--days", str(days),
        "--harness", harness,
    ]
    if user_model:
        cmd_base.extend(["--user-model", user_model])

    bench_id = f"phone_models_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}"
    log_dir = out_root / "_phone_bench" / bench_id
    log_dir.mkdir(parents=True, exist_ok=True)

    queue = list(models)
    active: list[tuple[str, subprocess.Popen, object]] = []
    completed: list[dict] = []

    while queue or active:
        while queue and len(active) < workers:
            model = queue.pop(0)
            run_id = f"phone_{model}_{seed}_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}"
            cmd = cmd_base + ["--assistant-model", model, "--run-id", run_id]
            log_file = log_dir / f"{model}.log"
            log_fp = open(log_file, "w")
            proc = subprocess.Popen(cmd, stdout=log_fp, stderr=subprocess.STDOUT,
                                    cwd=str(PROJECT_ROOT))
            active.append((model, proc, log_fp))
            print(f"  [启动] {model:<24} pid={proc.pid}  log={log_file.name}")

        still_active = []
        for model, proc, log_fp in active:
            ret = proc.poll()
            if ret is not None:
                log_fp.close()
                status = "✅" if ret == 0 else "❌"
                print(f"  [完成] {status} {model:<24} exit={ret}")
                completed.append({"model": model, "exit_code": ret})
            else:
                still_active.append((model, proc, log_fp))
        active = still_active
        if active:
            time.sleep(5)

    print()
    print("=" * 72)
    print("多模型评测汇总")
    print("=" * 72)
    results = []
    for r in completed:
        model = r["model"]
        run_dirs = sorted(out_root.glob(f"phone_{model}_{seed}_*"))
        report_data = None
        if run_dirs:
            report_file = run_dirs[-1] / "report.json"
            if report_file.exists():
                report_data = json.loads(report_file.read_text(encoding="utf-8"))
        if report_data:
            results.append({
                "model": model,
                "exit_code": r["exit_code"],
                "verdict": report_data.get("verdict"),
                "ess": report_data.get("ess"),
                "health_score": report_data.get("health_score"),
                "run_dir": str(run_dirs[-1]),
            })
        else:
            results.append({
                "model": model,
                "exit_code": r["exit_code"],
                "verdict": None, "ess": None,
                "health_score": None,
                "run_dir": None,
            })

    results.sort(key=lambda r: r["model"])
    print(f"{'模型':<24} {'verdict':<16} {'ess':>8} {'health':>8}")
    print("-" * 72)
    for r in results:
        ess = f"{r['ess']:.4f}" if r["ess"] is not None else "—"
        health = f"{r['health_score']:.1f}" if r["health_score"] else "—"
        print(f"  {r['model']:<22} {r['verdict'] or 'error':<16} {ess:>8} {health:>8}")
    print("=" * 72)

    (log_dir / "summary.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n产物: {log_dir}")


def _get_model_name(cfg, provider: str) -> str:
    """从 llm.toml 读取 provider 的 model 名。"""
    import tomllib
    llm_path = PROJECT_ROOT / "config" / "llm.toml"
    providers = tomllib.loads(llm_path.read_text(encoding="utf-8")).get("providers", {})
    p = providers.get(provider, {})
    return p.get("model", provider)


def main() -> None:
    parser = argparse.ArgumentParser(prog="usersim", description="UserSim · 长程用户-手机助手模拟与 Benchmark")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_run = sub.add_parser("run", help="运行模拟（live：真实 LLM 经 agent 接口接入）")
    p_run.add_argument("--seed", type=int, default=None, help="覆盖配置中的 seed")
    p_run.add_argument("--days", type=int, default=None, help="覆盖配置中的天数")
    p_run.add_argument("--episodes", type=int, default=None)
    p_run.add_argument("--archetype", default=None, help="指定职业（收入随之改变）")
    p_run.add_argument("--personality", default=None,
                       help="指定性格原型（沉稳内敛/热情外向/敏感焦虑），默认随机抽一种")
    p_run.add_argument("--harness", default=None, help="被测助手实现名（profiles/ 文件名，默认取 config.toml 的 default）")
    p_run.add_argument("--user-impl", default=None, help="demo 用户实现名（profiles/ 文件名，默认取 config.toml 的 default）")
    p_run.add_argument("--assistant-model", default=None, help="assistant 模型 provider 名（覆盖 config）")
    p_run.add_argument("--user-model", default=None, help="user 模型 provider 名（覆盖 config）")
    p_run.add_argument("--run-id", default=None, help="指定 run_id（默认自动生成）")
    p_run.add_argument("--out-dir", default=None, help="输出目录（覆盖 config 的 out_dir；直接写入，避免运行中移动）")

    p_bench = sub.add_parser("bench", help="多 seed 批量评测（带置信区间；live，需 --max-episodes 确认成本）")
    p_bench.add_argument("--seeds", default="1-8", help="种子范围，如 1-20 或 1,4,7")
    p_bench.add_argument("--days", type=int, default=30)
    p_bench.add_argument("--groups", default=None,
                         help="harness 名列表（profiles/ 文件名），默认 reference（仅阳性对照）")
    p_bench.add_argument("--archetypes", default=None, help="职业列表，或 all（默认 auto=由 seed 决定）")
    p_bench.add_argument("--concurrency", type=int, default=None,
                         help="episode 并发数（默认=全部组合同时启动；LLM 限流见 llm.toml [runtime].concurrency）")
    p_bench.add_argument("--bench-id", default=None,
                         help="复用已有 bench 目录（断点续跑：已有 report.json 的 episode 自动跳过）")
    p_bench.add_argument("--max-episodes", type=int, default=None, help="显式 episode 上限（确认成本，硬上限 20）")

    p_eval = sub.add_parser("eval", help="对既有 run 离线重算指标")
    p_eval.add_argument("run_dir", type=Path)

    p_cont = sub.add_parser("continue", help="续跑既有 run（追加天数）")
    p_cont.add_argument("run_dir", type=Path)
    p_cont.add_argument("--extra-days", type=int, default=10)

    sub.add_parser("serve", help="启动 FastAPI 后端（托管 web/dist + agent 接入端点）")

    p_agent = sub.add_parser("agent", help="以 demo agent 身份接入运行中的 server（与外部 agent 同一路径）")
    p_agent.add_argument("role", choices=["user", "assistant"], help="接入角色")
    p_agent.add_argument("--server", default=None, help="server 地址（默认 http://127.0.0.1:8610）")
    p_agent.add_argument("--harness", default=None, help="demo 助手所用实现名（仅 role=assistant；默认取 config.toml 的 default）")
    p_agent.add_argument("--impl", default=None, help="demo 用户所用实现名（仅 role=user；默认取 config.toml 的 default）")

    p_phone = sub.add_parser("phone-bench",
                             help="多模型评测（reference agent + 多 assistant 模型，并行）")
    p_phone.add_argument("--host", default="localhost", help="BlueClaw Agent HTTP 地址")
    p_phone.add_argument("--port", type=int, default=18080, help="BlueClaw Agent HTTP 端口")
    p_phone.add_argument("--timeout", type=float, default=30.0, help="HTTP 请求超时秒数")
    p_phone.add_argument("--skip-adb", action="store_true", help="跳过 ADB 连接")
    p_phone.add_argument("--seed", type=int, default=None, help="随机种子（默认取配置）")
    p_phone.add_argument("--days", type=int, default=None, help="模拟天数（默认取配置）")
    p_phone.add_argument("--user-impl", default=None, help="demo 用户实现名（默认取配置）")
    p_phone.add_argument("--run-id", default=None, help="指定 run_id（默认自动生成）")
    p_phone.add_argument("--models", default=None,
                         help="assistant 模型列表（逗号分隔 provider 名，如 qwen3-8-max,glm-53）")
    p_phone.add_argument("--user-model", default=None,
                         help="user 模型 provider 名（如 deepseek-pro）")
    p_phone.add_argument("--harness", default="reference",
                         help="assistant harness 名（默认 reference）")
    p_phone.add_argument("--concurrency", type=int, default=None,
                         help="并行 run 数（默认=全部同时启动）")

    args = parser.parse_args()
    cfg = load_system_config()

    if args.cmd == "serve":
        import os
        import uvicorn
        port = int(os.environ.get("USERSIM_PORT", cfg.server.port))
        uvicorn.run("usersim.server.app:app", host=str(cfg.server.host), port=port)
        return

    if args.cmd == "agent":
        from usersim.agents.__main__ import serve_agent

        serve_agent(args.role, server=args.server, harness=args.harness, impl=args.impl)
        return

    if args.cmd == "run":
        seed = args.seed if args.seed is not None else int(cfg.run.seed)
        days = args.days if args.days is not None else int(cfg.run.days)
        episodes = args.episodes if args.episodes is not None else int(cfg.run.episodes)
        out_root = PROJECT_ROOT / (args.out_dir or str(cfg.run.out_dir))
        llm_overrides: dict = {}
        if args.assistant_model:
            llm_overrides["assistant"] = {"provider": args.assistant_model,
                                          "model": _get_model_name(cfg, args.assistant_model)}
        if args.user_model:
            llm_overrides["user"] = {"provider": args.user_model,
                                     "model": _get_model_name(cfg, args.user_model)}
        llm_overrides = llm_overrides or None
        for ep in range(episodes):
            ep_run_id = args.run_id
            if args.run_id and episodes > 1:
                ep_run_id = f"{args.run_id}_ep{ep}"
            run_dir = _run_live_demo(seed=seed + ep, days=days, cfg=cfg, out_root=out_root,
                                     archetype=args.archetype, harness=args.harness,
                                     user_impl=args.user_impl, run_id=ep_run_id,
                                     personality=args.personality,
                                     llm_overrides=llm_overrides)
            report = evaluate_run(run_dir, cfg)
            print(format_summary(report))
            print()
    elif args.cmd == "continue":
        import json as _json
        meta = _json.loads((args.run_dir / "meta.json").read_text(encoding="utf-8"))
        if meta.get("mode") != "live":
            raise SystemExit(
                "该存档是已下线的 replay 模式（R4 起仅支持 live 续跑）。"
                "可继续用 eval / 前端回放查看，但不能追加天数。")
        h = meta.get("harness") or "reference"
        if h == "external":
            raise SystemExit("该 run 的助手为外部接入：请用 serve + python -m usersim agent 续跑")
        harness_name = h.split(":", 1)[1] if ":" in h else h
        run_dir = _run_live_demo(seed=meta["seed"], days=meta["days"] + args.extra_days, cfg=cfg,
                                 out_root=args.run_dir.parent, resume_dir=args.run_dir,
                                 extra_days=args.extra_days, harness=harness_name,
                                 user_impl=(meta.get("profiles") or {}).get("user"),
                                 llm_overrides=meta.get("llm_overrides") or None)
        report = evaluate_run(run_dir, cfg)
        print(format_summary(report))
    elif args.cmd == "bench":
        _cmd_bench(args, cfg)
    elif args.cmd == "eval":
        report = evaluate_run(args.run_dir, cfg)
        print(format_summary(report))
    elif args.cmd == "phone-bench":
        _cmd_phone_bench(args, cfg)


if __name__ == "__main__":
    main()