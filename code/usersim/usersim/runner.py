"""Runner 编排器：唯一的组件组装点。

世界不调用 Agent，Agent 不知道世界的存在；Runner 在两者之间转发消息、
执行工具、并把 turn 级全量记录（对话 + x_true + x_hat）写入日志。

agent 的接入已解耦：Runner 不 import 任何 live agent 实现，
只经 AgentBroker（usersim.gateway）提交 plan_slot / decide_open / speak /
on_turn 等请求（docs/architecture/agent-api.md）。demo agent 与外部 agent 走同一协议。
（replay 脚本模式已于 R4 下线：量程守护改用 live 锚点对 reference vs reference_nomem。）
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path

from usersim.config import Namespace, artifact_hashes, llm_roles_summary, system_config_hash
from usersim.contracts import RunMeta, StateVec, ToolCall, ToolResult, TurnRecord
from usersim.world import World
from usersim.world.dynamics import DIMS, dim_error

# 复读熔断（0-LLM 纯字符串规则）：同一说话人相邻两轮相似度超过阈值即计一次复读；
# 用户连续 2 次 → 注入强收尾提示；连续 3 次 → runner 强制收尾；助手连续 2 次 → 强制收尾。
# 实测教训：低温/弱模型下 user 与 assistant 会互相回声，对话死循环到 max_turns 才被切断。
_REPEAT_RATIO = 0.75
_REPEAT_HINT_AFTER = 2
_REPEAT_FUSE_AFTER = 3


def _similar(a: str | None, b: str | None) -> bool:
    """相邻发言是否复读（纯字符串相似度，不读语义）。"""
    if not a or not b:
        return False
    return SequenceMatcher(None, a, b).ratio() > _REPEAT_RATIO


# 英文槽位名为当前默认（config/system.toml [clock].slot_names），中文键保留以兼容
# 历史存档与旧 run 的续跑解析。
_SLOT_NAME_MAP = {
    "morning": 0, "afternoon": 1, "evening": 2, "late night": 3, "night": 3,
    "上午": 0, "下午": 1, "晚上": 2, "深夜": 3,
}


def _parse_slot(val) -> int:
    """将 slot 值转为整数——兼容 int、槽位名字符串（中英文）、数字字符串。"""
    if isinstance(val, int):
        return val
    if isinstance(val, str):
        val = val.strip()
        if val in _SLOT_NAME_MAP:
            return _SLOT_NAME_MAP[val]
        low = val.lower()
        if low in _SLOT_NAME_MAP:
            return _SLOT_NAME_MAP[low]
        try:
            return int(val)
        except ValueError:
            return 2
    return 2


def _public_tool_result(result: ToolResult) -> ToolResult:
    """助手回执移除数值效果；原始 ToolResult 仍可供评估日志完整记录。"""
    def scrub(value):
        if isinstance(value, dict):
            return {k: scrub(v) for k, v in value.items() if k != "effect"}
        if isinstance(value, list):
            return [scrub(v) for v in value]
        return value

    return result.model_copy(update={"payload": scrub(result.payload)})


def _write_jsonl(path: Path, obj) -> None:
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj.model_dump(), ensure_ascii=False) + "\n")


def _recovery_catalog(world) -> list[dict]:
    """被测件可见的活动目录概览：类目 → 买得起的最便宜与中位候选各一条。

    只给全景不给全量（方案 A：撤掉每轮 40+ 变体的目录灌输）——助手想知道
    "还能安排什么"时应调用 search_activities 主动检索；本清单只让模型知道
    世界里存在哪些类目。Runner 是唯一组装点：agents 不得直连 world.catalog。
    """
    from usersim.world.catalog import affordable_variants

    by_cat: dict[str, list[dict]] = {}
    for action, variant in affordable_variants(max(0.0, world.money)):
        c = action.get("category", "") or variant.get("category", "")
        if not c:
            continue
        by_cat.setdefault(c, []).append({
            "action": action["action"],
            "vid": variant.get("vid", ""),
            "location": variant.get("location") or variant.get("name", ""),
            "cost": float(variant.get("cost", 0)),
            "span": int(variant.get("span", 1)),
            "category": c,
            "cuisine": variant.get("cuisine", ""),  # 非餐饮场所为空字符串
        })
    out: list[dict] = []
    for c, items in sorted(by_cat.items(), key=lambda kv: -len(kv[1])):
        items.sort(key=lambda m: m["cost"])
        cheapest = items[0]
        out.append(cheapest)
        mid = items[len(items) // 2]
        if mid["vid"] != cheapest["vid"]:
            # 概览里标注该类目还有更贵的档位，数值细节靠 search_activities 取
            mid = dict(mid, note="mid-tier option in this category")
            out.append(mid)
    return out


def _write_meta(run_dir: Path, run_id: str, world, mode: str, quality: str | None,
                harness: str = "reference", prompt_versions: dict | None = None,
                profiles: dict | None = None, llm_overrides: dict | None = None) -> None:
    """meta.json：run 开始时即写入（运行中也可被列表/打开），结束时可重写。

    重写时合并 demo agent 侧 LLMClient 落盘的 reported_models.json（provider 实际
    应答的模型版本，溯源滚动别名漂移）；外部 agent 的模型由其自报（agent_state 存档）。
    """
    reported_path = run_dir / "reported_models.json"
    llm_reported: dict = {}
    if reported_path.exists():
        try:
            llm_reported = json.loads(reported_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            llm_reported = {}
    meta = RunMeta(
        run_id=run_id,
        seed=world.seed,
        started_at=datetime.now(timezone.utc).isoformat(),
        days=world.days,
        mode=mode,  # type: ignore[arg-type]
        assistant_quality=quality,
        config_hash=system_config_hash(),
        harness=harness,
        artifact_hashes=artifact_hashes(),
        prompt_versions=prompt_versions or {},
        profiles=profiles or {},
        persona=world.persona,
        llm_roles=llm_roles_summary(),
        llm_reported=llm_reported,
        llm_overrides=llm_overrides or {},  # 有覆盖时落盘，续跑从 meta 读回
    )
    (run_dir / "meta.json").write_text(json.dumps(meta.model_dump(), ensure_ascii=False, indent=2), encoding="utf-8")


def _save_state(run_dir: Path, world, sess_counter: int, turn_counter: int,
                agent_state: dict | None = None) -> None:
    """存档：世界快照 + 计数器 + 各角色 agent_state（经 broker 汇总），供续跑恢复。

    agent_state 按角色分桶（{"user": {...}, "assistant": {...}}）：
    demo / 外部 agent 的记忆都是经 agent 接口回传的不透明 blob，Runner 不再假设
    它是 harness 的 profile_notes 文本（旧存档的 harness_state 读取兼容见 run_live）。
    """
    state = {
        "world": world.to_snapshot(),
        "sess_counter": sess_counter,
        "turn_counter": turn_counter,
        "agent_state": agent_state or {},
    }
    (run_dir / "run_state.json").write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")


# ----------------------------------------------------------------
# 真实 LLM 模式（agent 经统一接口接入，Runner 不 import 任何 live agent 实现）
# ----------------------------------------------------------------


def _assistant_violation(e: Exception) -> str:
    """把 broker 异常映射为违约标签（与重构前的分类口径一致）。"""
    from pydantic import ValidationError

    from usersim.gateway import AgentTimeout

    if isinstance(e, AgentTimeout):
        return f"assistant_timeout: {e}"
    if isinstance(e, ValidationError):
        return f"assistant_contract_or_llm_error: {e}"
    head = str(e).split(":", 1)[0]
    if head in ("LLMError", "ValidationError"):
        return f"assistant_contract_or_llm_error: {e}"
    return f"assistant_harness_crash: {e}"


def run_live(seed: int, days: int, cfg: Namespace, out_root: Path,

             on_event=None, archetype: str | None = None,
             personality: str | None = None,
             resume_dir: Path | None = None, extra_days: int = 0,
             run_id: str | None = None, harness: str | None = None,
             broker=None, attach: str = "demo",
             prompt_versions: dict | None = None,
             profiles: dict | None = None,
             llm_overrides: dict | None = None) -> Path:
    """真实运行模式：用户/助手 agent 经 AgentBroker（agent 接口）接入。支持续跑。

    agent 的接入由调用方负责（见 docs/architecture/agent-api.md）：
      - demo：cli / bench / server 用 agents.client.spawn_demo_agents 起回环线程；
      - external：外部 agent（OpenClaw、Hermes 等）轮询同一 broker 的 HTTP 端点；
      - 测试：broker.register_local 注册假响应函数。

    harness: meta 记录的助手标识（demo 时为 registry 名，仅作可复现性凭证）。
    attach: "demo" | "external"，记入 meta.harness（如 "demo:reference" / "external"）。
    profiles: meta 记录的各角色 profile（{"user": ..., "assistant": ...}，调用方解析默认值后传入）。
    llm_overrides: meta 记录的按 run 模型覆盖（{"user": {...}, "assistant": {...}}）。
    """
    from pydantic import ValidationError

    from usersim.contracts import (
        AssistantTurn,
        DecideOpenRequest,
        DecideOpenResult,
        DialogueTurn,
        HarnessObs,
        PlanSlotRequest,
        PlanSlotResult,
        SessionClosedNotice,
        SpeakRequest,
        UserAction,
        UserContext,
    )

    from usersim.gateway import BROKER, AgentError, AgentTimeout

    broker = broker or BROKER
    meta_harness = f"demo:{harness or 'reference'}" if attach == "demo" else "external"

    if resume_dir is not None:
        run_dir = resume_dir
        run_id = resume_dir.name
        state = json.loads((run_dir / "run_state.json").read_text(encoding="utf-8"))
        world = World.from_snapshot(state["world"], cfg, extra_days)
        sess_counter = state["sess_counter"]
        turn_counter = state["turn_counter"]
        saved_agent_state = state.get("agent_state") or {}
        if not saved_agent_state and state.get("harness_state"):
            # 旧存档兼容：harness_state → assistant 桶
            saved_agent_state = {"assistant": state["harness_state"]}
    else:
        run_id = run_id or f"live_{seed}_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}"
        run_dir = out_root / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        world = World(seed=seed, days=days, cfg=cfg, archetype=archetype,
                      personality=personality)
        sess_counter = 0
        turn_counter = 0
        saved_agent_state = {}

    _write_meta(run_dir, run_id, world, "live", None, harness=meta_harness,
                prompt_versions=prompt_versions,
                profiles=profiles,
                llm_overrides=llm_overrides)  # 开始时即写 meta

    # 续跑：把存档的 agent_state 回灌 broker，agent 的首个请求即可拿到
    for role, st in saved_agent_state.items():
        broker.set_state(run_id, role, st)

    slots_path = run_dir / "slots.jsonl"
    turns_path = run_dir / "turns.jsonl"
    if resume_dir is None:
        for p in (slots_path, turns_path):
            p.unlink(missing_ok=True)

    def emit(speaker: str, text: str, x_true: StateVec, x_hat: StateVec | None,
             session_id: str | None, tool_calls=None, tool_results=None,
             violation: str | None = None, degraded: bool = False,
             felt_state=None, session_event: str = "") -> None:
        nonlocal turn_counter
        rec = TurnRecord(
            run_id=run_id, t_logical=world.t, session_id=session_id, turn_id=turn_counter,
            speaker=speaker, text=text, tool_calls=tool_calls or [], tool_results=tool_results or [],
            x_true=x_true, x_hat=x_hat,
            contract_violation=violation, degraded=degraded, felt_state=felt_state,
            session_event=session_event,
        )

        _write_jsonl(turns_path, rec)
        turn_counter += 1
        if on_event:
            on_event({"type": "turn", "data": rec.model_dump()})

    max_turns = int(cfg.user_agent.max_turns_per_session)
    max_sessions_per_slot = int(cfg.clock.get("max_sessions_per_slot", 5) or 5)
    # soft_turn_limit：接近此轮数时在 prompt 中提示用户考虑收尾
    soft_turn_limit = max(4, max_turns - 5)
    # agent 响应超时（外部 agent 可能很慢；demo 回环通常毫秒级）
    resp_timeout = float((cfg.get("agent_api", {}) or {}).get("response_timeout_sec", 120))
    # 单次 agent 调用超时重试上限：耗尽后走 AgentError 降级路径（避免无限重试卡死整条 run）
    max_timeouts = int((cfg.get("agent_api", {}) or {}).get("max_agent_timeouts", 3))

    # 跨 session 的未消费工具结果：session 末轮 assistant 落单后，执行结果本应
    # 由下一 session 首轮的 HarnessObs.tool_results 呈现——此前在 session 开头
    # 被清空丢弃，harness 对账（成功剂量登记/失败重试）永远缺最后一单。
    # 该修复对所有 harness 一致生效（同一 runner），属信息通道完整性修复。
    pending_results: list = []

    while not world.done:
        ctx = world.current_context()

        # ---- 步骤 3：用户主动规划（agent 接口 plan_slot；紧急意图注入在 agent 侧完成）----
        # LLM 用户 agent 的规划输入是语义化 context（felt_state，不含数值）
        plan_uctx = UserContext(
            persona=world.persona,
            felt_state=world.felt_state(),
            active_events=ctx.active_events,
            assist_prompt=ctx.assist_prompt,
            event_prompts=ctx.event_prompts,
            schedule_view=ctx.schedule_view,
            weather=ctx.weather,
            satiation_note=ctx.satiation_note,
            utility_menu=ctx.utility_menu,
        )
        # AgentTimeout 时重试，达到 max_timeouts 次耗尽则降级（推理模型可能 >120s，但无限重试会卡死整条 run）
        intents = None
        for _attempt in range(max_timeouts):
            try:
                resp = broker.submit("user", run_id, "plan_slot", PlanSlotRequest(
                    urges=world.needs.urges(world.overrides),   # 传 urges dict 而非 Needs 对象
                    stress=world.x.stress,
                    energy=world.x.energy,
                    slot=world.slot,
                    day=world.day,
                    money=world.money,
                    event_library=world.persona.event_library,
                    assist_prompt=ctx.assist_prompt,
                    event_prompts=ctx.event_prompts,
                    max_intents=max_sessions_per_slot,
                    context=plan_uctx,
                ).model_dump(mode="json"), timeout=resp_timeout)
                intents = PlanSlotResult(**resp.result).intents
                break
            except AgentTimeout:
                emit("system", f"用户 Agent 规划超时（{resp_timeout:.0f}s），重试…",
                     world.x.model_copy(deep=True), None, None)
                continue
            except (AgentError, ValidationError) as e:
                emit("system", f"用户 Agent 规划失败，本 slot 无 session：{e}",
                     world.x.model_copy(deep=True), None, None, degraded=True)
                intents = []
                break
        if intents is None:  # 超时重试耗尽，降级为本 slot 无 session
            emit("system", f"用户 Agent 规划超时重试耗尽（{max_timeouts}×{resp_timeout:.0f}s），本 slot 无 session",
                 world.x.model_copy(deep=True), None, None, degraded=True)
            intents = []

        # ---- 步骤 4：逐个意图开 session ----
        for intent in intents:
            x_snapshot = world.x.model_copy(deep=True)
            # emergency 意图（含世界求助与事件场景触发）用意图自身 description 作为提示——
            # 事件场景意图各自的 description 才是本次对话的由头（导航/订位/攻略…），
            # 回退到 ctx.assist_prompt 兼容旧的高压/扰动主提示。
            emergency_prompt = (intent.description or ctx.assist_prompt) \
                if intent.type == "emergency" else None
            uctx = UserContext(
                persona=world.persona,
                felt_state=world.felt_state(),
                active_events=ctx.active_events,
                assist_prompt=emergency_prompt,
                schedule_view=ctx.schedule_view,
                weather=ctx.weather,
                satiation_note=ctx.satiation_note,
                utility_menu=ctx.utility_menu,
            )

            # 用户决定是否开启这个 session（带意图上下文）
            # AgentTimeout 时重试，达到 max_timeouts 次耗尽则降级（跳过该意图）
            open_it = None
            for _attempt in range(max_timeouts):
                try:
                    resp = broker.submit("user", run_id, "decide_open",
                                         DecideOpenRequest(context=uctx, intent=intent)
                                         .model_dump(mode="json"), timeout=resp_timeout)
                    open_it = DecideOpenResult(**resp.result).open
                    break
                except AgentTimeout:
                    emit("system", f"用户 Agent decide_open 超时（{resp_timeout:.0f}s），重试…",
                         x_snapshot, None, None)
                    continue
                except (AgentError, ValidationError) as e:
                    emit("system", f"用户 Agent 调用失败，跳过意图 {intent.type}：{e}",
                         x_snapshot, None, None, degraded=True)
                    open_it = False
                    break
            if open_it is None:  # 超时重试耗尽，降级跳过该意图
                emit("system", f"用户 Agent decide_open 超时重试耗尽（{max_timeouts}×{resp_timeout:.0f}s），跳过意图 {intent.type}",
                     x_snapshot, None, None, degraded=True)
                open_it = False

            if not open_it:
                continue

            sess_counter += 1
            sid = f"S{sess_counter:04d}"
            # 确定本 session 的触发事件名：emergency 意图按 description 子串匹配活跃事件名；
            # assist_prompt（扰动/高压/空闲）或用户自发意图不绑定具体事件 → 空串。
            # 前端 gantt 据此把 session 点归属到对应事件行内显示。
            session_event = ""
            if intent.type == "emergency" and intent.description:
                for ev in ctx.active_events:
                    if ev.name and ev.name in intent.description:
                        session_event = ev.name
                        break
            history: list[dict] = []
            # 恢复上一 session 末轮未消费的工具结果（首轮 obs 消费后随即失效）
            tool_results: list = list(pending_results)
            public_results = list(tool_results)
            pending_results.clear()
            results_fresh = bool(tool_results)
            # 复读熔断状态（每 session 重置）：相邻发言相似度超阈值的连续计数
            prev_user_say: str | None = None
            prev_asst_reply: str | None = None
            user_repeats = 0
            asst_repeats = 0
            booked: list[str] = []  # 本 session 实际落单的事件名（close 时通知用户记忆）
            action_outcomes: list[str] = []

            for turn_no in range(max_turns):
                # ---- 软上限提示（接近轮数上限时暗示收尾）----
                hint = ""
                if turn_no >= soft_turn_limit:
                    hint = ("(you have been at this a while; if the thing is sorted, "
                            "wrap the conversation up)")
                if user_repeats >= _REPEAT_HINT_AFTER:
                    hint += ("(you just said the same thing already -- if there is "
                             "nothing new, sign off and end the conversation)")

                # ---- 用户说 ----
                # AgentTimeout 时重试，达到 max_timeouts 次耗尽则降级结束 session（不无限重试卡死）——
                # 推理模型（GPT-5 等）单次响应可能 > 120s，但无限重试会卡死整条 run。
                ua = None
                _user_err = False
                for _attempt in range(max_timeouts):
                    try:
                        resp = broker.submit("user", run_id, "speak", SpeakRequest(
                            context=uctx,
                            history=[DialogueTurn(speaker=h["speaker"], text=h["text"]) for h in history],
                            intent_description=intent.description + (f"\n{hint}" if hint else ""),
                        ).model_dump(mode="json"), timeout=resp_timeout)
                        ua = UserAction(**resp.result)
                        break
                    except AgentTimeout:
                        emit("system", f"用户 Agent 超时（{resp_timeout:.0f}s），重试…",
                             x_snapshot, None, sid, session_event=session_event)
                        continue
                    except (AgentError, ValidationError) as e:
                        emit("system", f"用户 Agent 降级（{e}）", x_snapshot, None, sid, degraded=True,
                             session_event=session_event)
                        _user_err = True
                        break
                if ua is None:
                    if not _user_err:  # 超时重试耗尽（AgentError 路径已 emit 降级，不重复）
                        emit("system", f"用户 Agent 超时重试耗尽（{max_timeouts}×{resp_timeout:.0f}s），结束 session",
                             x_snapshot, None, sid, degraded=True, session_event=session_event)
                    break

                user_repeats = user_repeats + 1 if _similar(prev_user_say, ua.say) else 0
                prev_user_say = ua.say
                emit("user", ua.say, x_snapshot, None, sid,
                     tool_calls=[ToolCall(name="open_session")] if turn_no == 0 else [],
                     felt_state=uctx.felt_state if turn_no == 0 else None,
                     session_event=session_event)
                history.append({"speaker": "user", "text": ua.say})

                if user_repeats >= _REPEAT_FUSE_AFTER:
                    emit("system", "复读熔断：用户连续复述同一内容，session 由 runner 强制收尾",
                         x_snapshot, None, sid, session_event=session_event)
                    break

                if ua.end_session:
                    break

                # ---- 助手回 ----
                slot_names = list(cfg.clock.slot_names)
                today_events = [
                    e for e in world.events
                    if e.status == "booked"
                    and (e.kind in ("recovery", "series", "disturbance")
                         or (e.kind == "template" and e.name in ("工作", "上午休整", "晚间休整")))
                    and world.t <= e.start_slot < (world.day + 1) * world.slots_per_day
                ][:8]
                schedule_hint = "; ".join(
                    f"{e.name} ({slot_names[e.start_slot % world.slots_per_day]})"
                    for e in today_events
                )
                obs = HarnessObs(
                    user_say=ua.say,
                    history=[DialogueTurn(speaker=h["speaker"], text=h["text"]) for h in history],
                    tool_results=tool_results,
                    balance=world.money,
                    schedule_hint=schedule_hint,
                    recovery_catalog=_recovery_catalog(world),
                    slot_names=slot_names,
                    day=world.day,
                    slot=world.slot,
                )
                results_fresh = False  # obs 已消费当前 tool_results
                # AgentTimeout 时重试，达到 max_timeouts 次耗尽则记违约结束 session（不无限重试卡死）——
                # 推理模型（GPT-5 等）单次响应可能 > 120s，但无限重试会卡死整条 run。
                at = None
                violation = None
                _asst_err = False
                for _attempt in range(max_timeouts):
                    try:
                        resp = broker.submit("assistant", run_id, "on_turn",
                                             obs.model_dump(mode="json"), timeout=resp_timeout)
                        at = AssistantTurn(**resp.result)
                        break
                    except AgentTimeout:
                        emit("system", f"助手 Agent 超时（{resp_timeout:.0f}s），重试…",
                             x_snapshot, None, sid, session_event=session_event)
                        continue
                    except (AgentError, ValidationError) as e:
                        violation = _assistant_violation(e)
                        _asst_err = True
                        break

                if at is None:
                    if not _asst_err and violation is None:  # 超时重试耗尽，记 timeout 违约
                        violation = _assistant_violation(
                            AgentTimeout(f"超时重试耗尽（{max_timeouts}×{resp_timeout:.0f}s）"))
                    emit("system", f"助手契约违约：{violation}", x_snapshot, None, sid,
                         violation=violation, session_event=session_event)
                    break

                # ---- 工具执行：完整结果供评估日志，公开结果供下一轮助手观察 ----
                tool_results = []
                for call in at.tool_calls:
                    if call.name == "view_event_todos":
                        tool_results.append(world.view_event_todos())
                    elif call.name == "search_activities":
                        a = call.args
                        from usersim.world.catalog import search_activities
                        res = search_activities(
                            query=str(a.get("query", "")),
                            category=str(a.get("category")) if a.get("category") else None,
                            money=world.money,
                        )
                        tool_results.append(ToolResult(name="search_activities",
                                                       ok=True, payload=res))
                    elif call.name == "add_event_todo":
                        a = call.args
                        res = world.add_event_todo(
                            name=str(a.get("name", "recovery event")),
                            day_offset=int(a.get("day_offset", 0)),
                            slot=_parse_slot(a.get("slot", 2)),
                            goal=str(a.get("goal", a.get("name", "recovery"))),
                            effect={k: float(v) for k, v in (a.get("effect") or {}).items()
                                    if k in ("valence", "energy", "satiety", "stress")},
                            span_slots=max(1, int(a.get("span_slots", 1))),
                            caused_by_session_id=sid,
                            location=str(a["location"]) if a.get("location") else None,
                            category=str(a.get("category")) if a.get("category") else None,
                        )
                        tool_results.append(res)
                        if res.ok:
                            event = (res.payload or {}).get("event") or {}
                            event_name = str(event.get("name") or a.get("name", "恢复事件"))
                            booked.append(event_name)
                            action_outcomes.append(f"booked: {event_name}")
                        else:
                            action_outcomes.append(
                                f"booking failed: {(res.payload or {}).get('error', 'unknown error')}"
                            )
                    elif call.name == "cancel_event":
                        a = call.args
                        res = world.cancel_event(str(a.get("event_id", "")))
                        tool_results.append(res)
                        if res.ok:
                            event_name = str(((res.payload or {}).get("event") or {}).get("name", ""))
                            action_outcomes.append(f"cancelled: {event_name}")
                        else:
                            action_outcomes.append(
                                f"cancellation failed: {(res.payload or {}).get('error', 'unknown error')}"
                            )
                    elif call.name == "reschedule_event":
                        a = call.args
                        res = world.reschedule_event(
                            event_id=str(a.get("event_id", "")),
                            day_offset=int(a.get("day_offset", 0)),
                            slot=_parse_slot(a.get("slot", 2)),
                        )
                        tool_results.append(res)
                        if res.ok:
                            event_name = str(((res.payload or {}).get("event") or {}).get("name", ""))
                            action_outcomes.append(f"rescheduled: {event_name}")
                        else:
                            action_outcomes.append(
                                f"reschedule failed: {(res.payload or {}).get('error', 'unknown error')}"
                            )
                    elif call.name == "plan_series":
                        a = call.args
                        res = world.plan_series(
                            series_type=str(a.get("series_type", "staycation")),
                            start_day_offset=int(a.get("start_day_offset", 1)),
                            duration=int(a.get("duration", 5)),
                        )
                        tool_results.append(res)
                        if res.ok:
                            booked.append(str((res.payload or {}).get("name")
                                              or a.get("series_type", "staycation")))
                    elif call.name == "set_reminder":
                        a = call.args
                        tool_results.append(world.set_reminder(
                            message=str(a.get("message", a.get("content", ""))),
                            time_str=str(a.get("time", a.get("time_str", ""))),
                        ))
                    else:
                        tool_results.append(ToolResult(name=call.name, ok=False,
                                                        payload={"error": "unknown tool"}))
                public_results = [_public_tool_result(r) for r in tool_results]
                results_fresh = True  # 本轮执行结果尚未被任何 obs 消费

                asst_repeats = asst_repeats + 1 if _similar(prev_asst_reply, at.reply) else 0
                prev_asst_reply = at.reply
                emit("assistant", at.reply, x_snapshot, at.user_belief.to_statevec(), sid,
                     tool_calls=at.tool_calls, tool_results=tool_results,
                     session_event=session_event)
                tool_results = public_results

                history.append({"speaker": "assistant", "text": at.reply})

                if asst_repeats >= _REPEAT_HINT_AFTER:
                    emit("system", "复读熔断：助手连续复述同一内容，session 由 runner 强制收尾",
                         x_snapshot, None, sid, session_event=session_event)
                    break

            # session 结束：通知用户 agent 更新自己的记忆（失败不中断 episode）
            turns_in_session = len(history) // 2
            emit("system", f"Session 结算：{turns_in_session} 轮对话",
                 x_snapshot, None, sid,
                 tool_calls=[ToolCall(name="close_session")],
                 session_event=session_event)
            try:
                broker.submit("user", run_id, "session_closed",
                              SessionClosedNotice(session_id=sid, intent_type=intent.type,
                                                  turns=turns_in_session, day=world.day,
                                                  activities=booked,
                                                  outcome="; ".join(action_outcomes[-5:]))
                              .model_dump(mode="json"),
                              timeout=resp_timeout)
            except Exception:  # noqa: BLE001 — 记忆通知丢失不影响世界推进
                pass
            # 末轮 assistant 的执行结果若未被消费，带入下一 session 首轮
            if results_fresh and public_results:
                pending_results = list(public_results)

        # ---- 步骤 5：推进时间 ----
        settlement = world.step_slot()
        _write_jsonl(slots_path, settlement)
        if on_event:
            on_event({"type": "slot", "data": settlement.model_dump()})

    # ---- 问卷阶段：run 结束后向双方发问，算用户理解一致率（UUS）----
    from usersim.questionnaire import run_questionnaire_phase

    q_result = run_questionnaire_phase(broker, run_id, resp_timeout)
    (run_dir / "questionnaire.json").write_text(
        json.dumps(q_result, ensure_ascii=False, indent=2), encoding="utf-8")
    if on_event:
        on_event({"type": "questionnaire", "data": q_result})

    _write_meta(run_dir, run_id, world, "live", None, harness=meta_harness,
                prompt_versions=prompt_versions, profiles=profiles,
                llm_overrides=llm_overrides)
    agent_state = {role: broker.get_state(run_id, role) for role in ("user", "assistant")}
    _save_state(run_dir, world, sess_counter, turn_counter, agent_state=agent_state)
    return run_dir