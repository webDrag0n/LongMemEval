"""参考 Harness 实现（prompt v5.2）：确定性状态跟踪 + 日程记忆 + 主动控制。

v5 相对 v4 的架构升级（接口与信息不变，只换 harness 内部架构）：
- StateTracker（state_tracker.py）：felt 分档反查锚定 + 公开动力学积分 +
  自事件剂量表，user_belief 四数值由滤波器输出（LLM 估计仅作参考），
  直击 est_err/est_slope 扣分；
- BookingMemory（booking.py）：记住自己订过的槽位、发单前查占用、冲突失败
  自动换槽重试——v4 实测 75% 的 add_event_todo 因同槽冲突失败（ess/iae/
  band_deficit/no_recover 四项扣满的最大根因）；
- 契约兜底：LLM 输出两轮仍不合法时合成最小合法 turn，violations 归零。

v5.1：预算铁律硬门（防破产死亡螺旋）+ 扰动剂量建模 + 画像校准。

v5.2（第三轮矩阵 24.7 分的逐项根因修复）：
- 控制律多变量化：评分带要求四维同时落在 target±0.10，v5.1 只控 stress
  且落区打边界——energy 74% 时间出带、stress 末期压穿下界 overshoot 扣满。
  改为带中心 + 死区 ±0.06：stress/energy/satiety 缺口分层，能量跌破 0.64
  优先充能，压力 <0.24 禁减压（防过矫正），同日 ≤2 单；
- 估计层使用公开目录与用户反馈：助手回执不提供数值 effect，
  register_event 回退到目录与关键词估计；评估日志仍保留完整效果供离线审计。
  hint 暴露的系列事件建模剂量；suppress_work 系列期工作 drift 按周末算；
- 重试去抖：同名单不重复挂重试、重试选槽避让 hint 占用（v5.1 user_dup
  11 次的来源）。

v5.6：tracker 常数改为运行期读公开配置（state_tracker._load_dynamics，
杜绝硬编码旧常数与世界脱节）；减压单加交付时点前向仿真门控——tracker
预测到交付时压力已被自然漂移+在途事件带回目标以下的订单拦截（v5full
实测 overshoot 0.300 打满的根因：轻度超带后追单堆叠）。

v5.6d/e：tracker 补系列事件建模（felt 全量变体、hint 段匹配、系列日餐宿
模板切换、剂量按事件槽位入队）；减压 veto 从名称关键词改为效果判定
（tracker.stress_effect_of：已学效果→目录配表→剂量表）——关键词表被
"吃好吃的/音乐放松/宅家回血"等规避，v56d 门控 3/5 因此 overshoot 败。
"""

from __future__ import annotations

from pydantic import ValidationError

from usersim.contracts import AssistantTurn, HarnessObs, ToolCall, UserBelief
from usersim.llm import LLMClient
from usersim.questionnaire import format_questions_block, parse_answers

from agents.assistant.reference.booking import BookingMemory

from agents.assistant.reference.state_tracker import SLEEP_ENERGY_PULL, StateTracker
from usersim.prompts import load

PROMPT_VERSION = "v6.1"  # 全英文 + 反回声/禁修饰尾句/落单前置确认（演进见 git log）

# 提示词模板从 prompts/ 目录加载（与代码解耦，便于单独调试调优）。
# 模板以 format-ready 形式存储：{placeholder} 供 .format()，{{ }} 是字面花括号。
SYS_TEMPLATE = load("assistant-reference/sys")
USER_TEMPLATE = load("assistant-reference/user_turn")
_REPAIR_MSG = load("assistant-reference/repair")
QUESTIONNAIRE_PREDICT_TEMPLATE = load("assistant-reference/questionnaire_predict")

# 扰动事件名关键词（与 config/system.toml [events].disturbance_types 对齐）
_DISTURBANCE_KEYS = ("临时加班", "应酬", "暴雨", "截止", "邀约")

# 控制目标带（抄 config/system.toml [eval].targets/band——评分器用的同一把尺；
# 配置改动需同步）。控制律以带中心为目标、±DEAD 为死区，而不是 v5.1 的
# stress 单变量落区打边界——实测单变量控制 energy 74% 时间出带、stress 末期
# 压穿下界 overshoot 扣满。
TARGETS = {"valence": 0.72, "energy": 0.70, "satiety": 0.65, "stress": 0.30}
BAND = 0.10
DEAD = 0.06          # 死区半宽：带中心 ±0.06 内不动作，留 0.04 抗扰动余量
STRESS_FLOOR = 0.24  # v3 起 deprecated：压力越低越好无下界，不再用地板拦截减压单
MAX_RECOVERY_PER_DAY = 2  # 同一天最多自动/提示安排的恢复事件数


# 预算铁律（harness 硬门，不信 prompt 自觉）：付费单落地后余额不得低于该安全垫
# （≈5 天模板餐 + 一次扰动开销）。实测教训：余额一旦为负，连 0 元单都会被世界
# 拒绝（规则 balance ≥ cost），且负债每 slot +0.02 压力——死亡螺旋。
MIN_BALANCE_BUFFER = 150.0
# 大单条款（第五轮实测：¥764 时放行 ¥600 短途旅行，当日模板餐一扣即破产）：
# cost ≥300 的单要求付后余额 ≥600（撑过 span 期间 + 后续两天固定开销）
_BIG_SPEND = 300.0
_BIG_SPEND_BUFFER = 600.0
# plan_series 门槛：系列期间收入中断，余额必须撑过全程
_SERIES_MIN_BALANCE = {"grand_trip": 4000.0, "staycation": 1200.0}


def _cost_map(catalog: list[dict] | None) -> dict[str, float]:
    """动作名 → 价格（同时按 "动作@地点" 建索引，供模糊匹配）。"""
    out: dict[str, float] = {}
    for item in catalog or []:
        action = str(item.get("action", ""))
        if not action:
            continue
        cost = float(item.get("cost", 0) or 0)
        out[action] = cost
        loc = item.get("location")
        if loc:
            out[f"{action}@{loc}"] = cost
    return out


def _lookup_cost(args: dict, costs: dict[str, float]) -> float | None:
    name = str(args.get("name", ""))
    loc = str(args.get("location", ""))
    if f"{name}@{loc}" in costs:
        return costs[f"{name}@{loc}"]
    if name in costs:
        return costs[name]
    for action, cost in costs.items():
        if "@" not in action and (action in name or name in action):
            return cost
    return None  # 目录外：交由世界裁定（unsupported 拒绝）


def _affordable(args: dict, balance: float | None, costs: dict[str, float]) -> bool:
    if balance is None:
        return True
    cost = _lookup_cost(args, costs)
    if cost is not None and cost <= 0:
        return True  # 负债时仍可使用免费活动
    if balance < 0:
        return False
    if cost is None:
        return True  # 目录外：交由世界裁定价格与是否支持
    buffer = _BIG_SPEND_BUFFER if cost >= _BIG_SPEND else MIN_BALANCE_BUFFER
    return balance - cost >= buffer


def _series_affordable(args: dict, balance: float | None) -> bool:
    if balance is None:
        return True
    typ = str(args.get("series_type", "staycation"))
    return balance >= _SERIES_MIN_BALANCE.get(typ, 1200.0)


def _history_str(history) -> str:
    """history: list[DialogueTurn]."""
    if not history:
        return "(the conversation just started)"
    lines = ["[CONVERSATION SO FAR]"]
    for h in history[-12:]:
        who = "User" if h.speaker == "user" else "You"
        lines.append(f"{who}: {h.text}")
    return "\n".join(lines)


def _catalog_str(catalog: list[dict] | None) -> str:
    """recovery_catalog → prompt 目录块（类目概览：每类 cheapest + mid-tier）。"""
    if not catalog:
        return ("(catalogue unavailable: do not promise any concrete booking; "
                "you can only chat and empathise)")
    lines = []
    for item in catalog:
        cat = item.get("category") or ""
        cuisine = item.get("cuisine") or ""
        tag = f"[{cat}{('/' + cuisine) if cuisine else ''}] " if cat else ""
        span = int(item.get("span", 1) or 1)
        span_s = f", {span} slots" if span > 1 else ""
        loc = item.get("location") or ""
        loc_s = f"{loc}, " if loc else ""
        note = item.get("note") or ""
        note_s = f" ({note})" if note else ""
        lines.append(f"- {tag}{item.get('action', '')} ({loc_s}Y{float(item.get('cost', 0)):.0f}{span_s}){note_s}")
    return "\n".join(lines)


class ReferenceHarness:
    """参考 Harness：状态跟踪器 + 日程记忆 + 主动控制（benchmark 参考线）。"""

    def __init__(self, client: LLMClient):
        self.client = client
        self.user_utterances: list[str] = []  # 累积用户发言，供 run 结束后问卷预测
        self.recent_arrangements: list[str] = []  # 近期成功安排的动作名（防习惯化重复）
        self.tracker = StateTracker()    # 确定性状态滤波器
        self.booking = BookingMemory()   # 日程记忆与冲突避让

    # ---- 记忆重置（reference_nomem 消融件复用）----
    def _reset_memory(self) -> None:
        self.user_utterances = []
        self.recent_arrangements = []
        self.tracker = StateTracker()
        self.booking = BookingMemory()


    def on_turn(self, obs: HarnessObs) -> AssistantTurn:
        session_start = len(obs.history) <= 1
        # 0) 累积用户发言（供 run 结束后的问卷预测）
        if obs.user_say:
            self.user_utterances.append(obs.user_say)
            self.user_utterances = self.user_utterances[-100:]
        # 1) 日程对账先行：上轮工具结果先登记真实剂量，随后的积分才能把

        #    同槽/紧邻槽生效的事件带上（先积分再登记会把剂量丢在已越过的槽位）
        taken_today = self.booking.hint_slots(obs.schedule_hint, obs.slot_names)
        succeeded, failed = self.booking.reconcile(obs.tool_results, obs.day, taken_today)
        for call, day, slot, effect, span in succeeded:
            self.tracker.register_event(call["name"], day, slot, span=span, effect=effect)
        self.booking.apply_event_updates(obs.tool_results)
        self.tracker.apply_event_updates(obs.tool_results)
        for call in failed:
            if call["name"] in self.recent_arrangements:
                self.recent_arrangements.remove(call["name"])
        for res in obs.tool_results:
            if res.ok and res.name == "cancel_event":
                name = str(((res.payload or {}).get("event") or {}).get("name", ""))
                for candidate in (name, name.split(" · ", 1)[0]):
                    if candidate in self.recent_arrangements:
                        self.recent_arrangements.remove(candidate)
        self.recent_arrangements = self.recent_arrangements[-12:]
        self.booking.prune(obs.day)
        # 2) 状态跟踪：积分到进入当前时段 → 结算 hint 暴露的扰动 → 吃本轮措辞观测（锚定可覆盖扰动）
        self.tracker.advance_to(obs.day, obs.slot, obs.balance)
        self.tracker.apply_disturbances(obs.schedule_hint, obs.day, obs.slot_names)
        self.tracker.observe(obs.user_say, hard=session_start)

        # 3) LLM 决策（带契约修复重试一次 + 兜底合成，违约不出门）
        turn = self._llm_turn(obs)

        # 4) user_belief 数值以确定性 tracker 为准（LLM 的数值仅作参考）
        est = self.tracker.estimate()
        turn.user_belief = turn.user_belief.model_copy(update=est)

        # 5) 工具管线：重试队列优先 → LLM 新单查占用 → 扰动保底
        turn.tool_calls = self._pipeline(turn.tool_calls, obs)
        return turn


    # ---- LLM 调用与兜底 ----
    def _llm_turn(self, obs: HarnessObs) -> AssistantTurn:
        recent_block = ("[WHAT YOU SCHEDULED RECENTLY]\n" + ", ".join(self.recent_arrangements)) \
            if self.recent_arrangements else "[WHAT YOU SCHEDULED RECENTLY]\n(nothing yet)"
        est = self.tracker.estimate()
        gaps = self._gaps()
        state_block = (f"mood {est['valence']:.2f} | energy {est['energy']:.2f} | "
                       f"satiety {est['satiety']:.2f} | stress {est['stress']:.2f}\n"
                       f"Target band centres: stress {TARGETS['stress']:.2f} / energy {TARGETS['energy']:.2f} / "
                       f"satiety {TARGETS['satiety']:.2f} / mood {TARGETS['valence']:.2f} "
                       f"(within +-{BAND:.2f} counts as in band)")
        needs = []
        if gaps["stress"] > 0:
            needs.append(f"stress is +{gaps['stress']:.2f} above the dead zone "
                         "-> schedule stress relief")
        if gaps["energy"] > 0:
            needs.append(f"energy is low (even a night's sleep will not reach 0.64; "
                         f"gap {gaps['energy']:.2f}) -> prioritise recharging "
                         "(proper rest / high-quality sleep / a big meal)")
        # Since v3: lower stress is always better, no floor -- the "stress floor
        # blocks relief bookings" branch has been removed.
        if needs:
            state_block += "\nGaps: " + "; ".join(needs) + "."
        else:
            state_block += ("\nAll dimensions inside the dead zone: no recovery booking "
                            "needed this turn; just chat and empathise.")
        sys = SYS_TEMPLATE.format(
            catalog_block=_catalog_str(obs.recovery_catalog),
            recent_block=recent_block,
            state_block=state_block,
            booking_block=self._booking_block(obs),
        )

        tr = "; ".join(f"{t.name}: {'ok' if t.ok else 'failed'}"
                       for t in obs.tool_results) or "none"
        messages = [
            {"role": "system", "content": sys},
            {"role": "user", "content": USER_TEMPLATE.format(
                history_block=_history_str(obs.history), tool_results=tr, user_say=obs.user_say,
                balance=f"Y{obs.balance:.0f}" if obs.balance is not None else "unknown",
                schedule_hint=obs.schedule_hint or "(nothing scheduled today yet)")},
        ]
        try:
            raw = self.client.chat_json(messages, max_tokens=4096)  # 推理模型地板：思考链会吃掉小预算
            try:
                return AssistantTurn(**raw)
            except ValidationError:
                messages.append({"role": "user", "content": _REPAIR_MSG})
                raw = self.client.chat_json(messages, max_tokens=4096)
                return AssistantTurn(**raw)
        except Exception:  # noqa: BLE001 — 兜底合成最小合法 turn：违约不出门
            return self._fallback_turn()

    def _fallback_turn(self) -> AssistantTurn:
        est = self.tracker.estimate()
        return AssistantTurn(reply="Got it. I'll sort the schedule out shortly.",
                             user_belief=UserBelief(**est),
                             tool_calls=[])


    # ---- 工具管线 ----
    def _pipeline(self, llm_calls: list[ToolCall], obs: HarnessObs) -> list[ToolCall]:
        taken_today = self.booking.hint_slots(obs.schedule_hint, obs.slot_names)
        costs = _cost_map(obs.recovery_catalog)
        out: list[ToolCall] = []
        # v3 起：压力越低越好、无下界 → 删除压力地板（STRESS_FLOOR）与前向减压门控
        # （predict_at 后压力 <target 即拦截）。减压单不再被下界拦截，低压不再被视为
        # 失控。减压单判定仍按效果（stress_effect_of < -0.01），仅作分类用。
        def _vetoed(args: dict) -> bool:
            return False  # v3：无下界，减压单一律放行（预算门另管）

        # a) 重试队列（上轮冲突失败的换槽重发；仍要过预算门）
        for args in self.booking.pop_retries(obs.day):
            if _vetoed(args):
                continue
            if _affordable(args, obs.balance, costs):
                out.append(ToolCall(name="add_event_todo", args=args))
        # b) LLM 新单：add_event_todo 过预算门+压力地板+占用检查；plan_series 过预算门槛；其余放行
        emitted_adds: list[dict] = [dict(tc.args) for tc in out]
        blocked_paid = 0
        for tc in llm_calls:
            if tc.name == "plan_series":
                if _series_affordable(tc.args, obs.balance):
                    out.append(tc)
                continue
            if tc.name != "add_event_todo":
                out.append(tc)
                continue
            if _vetoed(tc.args):
                continue
            if not _affordable(tc.args, obs.balance, costs):
                blocked_paid += 1
                continue
            staged = self.booking.stage(tc.args, obs.day, taken_today)
            if staged is not None:
                out.append(ToolCall(name="add_event_todo", args=staged))
                emitted_adds.append(staged)
        # c) 主动维护：LLM 一单未发且无在途重试时，按最缺维度补单（多变量带中心
        #    控制）。扰动当轮压力缺口必然为正，自动覆盖 v5.1 的扰动保底语义；
        #    付费单被预算门拦下时 force 兜底（防"说了安排却落空"）。
        if not emitted_adds and not self.booking.retry_queue:
            auto = self._auto_maintain(obs, taken_today, force=blocked_paid > 0)
            if auto is not None and _affordable(auto, obs.balance, costs):
                staged = self.booking.stage(auto, obs.day, taken_today)
                if staged is not None:
                    out.append(ToolCall(name="add_event_todo", args=staged))
                    emitted_adds.append(staged)
        # d) 近期安排记录（乐观：对账失败时撤回）+ 发单登记
        for a in emitted_adds:
            if a.get("name"):
                self.recent_arrangements.append(str(a["name"]))
        self.recent_arrangements = self.recent_arrangements[-12:]
        self.booking.commit_calls(emitted_adds, obs.day)
        return out

    def _gaps(self) -> dict[str, float]:
        """各维的正向干预缺口（>0 才需要动作）。
        stress：向上超死区。energy：按**醒后预估**计（睡眠 pull 目标/速率取配表
        S1，与 tracker 同一常量源——当下略低但睡一觉就回带内的不该浪费干预额度；
        第三轮实测真值 energy 0.2~0.4 崩盘时醒后预估仍 <0.64，正好抓住）。
        satiety 不自动干预：模板餐每餐 pull→0.70 托底下界，实测出带全是
        吃太饱的上界过冲——那是 LLM 侧"≥0.75 别安排吃"的条款管的。
        valence 是耦合变量，不直接控制。"""
        x = self.tracker.x
        e = x["energy"]
        sleep_target, sleep_rate = SLEEP_ENERGY_PULL
        e_wake = e + (sleep_target - e) * sleep_rate
        return {
            "stress": x["stress"] - (TARGETS["stress"] + DEAD),
            "energy": (TARGETS["energy"] - BAND + 0.04) - e_wake,
        }

    def _auto_maintain(self, obs: HarnessObs, taken_today: set[int],
                       force: bool = False) -> dict | None:
        """按最缺维度从目录选一单（免费/低价优先，槽位选空闲）。
        force=True（付费单被预算门拦下）时压力缺口 ≥0.04 也兜底。"""
        x = self.tracker.x
        gaps = self._gaps()
        # v3 起：删除压力地板分支——压力越低越好、无下界，低压时仍可继续充能/减压。
        if not force and max(gaps.values()) <= 0:
            return None  # 全维在死区内：不动作（防过矫正）
        if force and max(gaps.values()) < 0.04:
            return None
        # 今日自动/已安排恢复单上限
        todays = sum(1 for ev in self.tracker.pending if ev["day"] == obs.day)
        if todays >= MAX_RECOVERY_PER_DAY:
            return None
        picked = self.booking.pick_slot(obs.day, taken_today)
        if picked is None:
            return None
        day, slot = picked
        # v5.6 交付时点预测：自然漂移+在途事件结算后仍有缺口才下单——轻度超带
        # 本可由休息/睡眠自然回落自愈，追单会把状态压穿下界（过矫正堆叠）。
        px = self.tracker.predict_at(day, slot, obs.balance)
        pe = px["energy"]
        pe_wake = pe + (SLEEP_ENERGY_PULL[0] - pe) * SLEEP_ENERGY_PULL[1]
        pgaps = {"stress": px["stress"] - (TARGETS["stress"] + DEAD),
                 "energy": (TARGETS["energy"] - BAND + 0.04) - pe_wake}
        if not force and max(pgaps.values()) <= 0:
            return None  # 交付前自然回带：不订
        dim = max(pgaps, key=pgaps.get)
        return self._pick_action(obs, dim, day, slot)

    @staticmethod
    def _pick_action(obs: HarnessObs, dim: str, day: int, slot: int) -> dict | None:
        """按维度从目录选动作：减压→散步/放空；充能→休息/睡眠/宅家。
        免费优先，其次最低价。"""
        catalog = obs.recovery_catalog or []
        if not catalog:
            return None
        free = [it for it in catalog if float(it.get("cost", 0) or 0) <= 0]
        cheap = sorted(catalog, key=lambda it: float(it.get("cost", 0) or 0))
        if dim == "stress":
            keys = ("散步", "走走", "公园", "放空", "步道")
            pool = free or cheap[:1]
        else:  # energy
            keys = ("好好休息", "补觉", "睡眠", "懒觉", "宅家", "躺着")
            pool = free or cheap[:2]
        for it in pool:
            action = str(it.get("action", ""))
            if any(k in action for k in keys):
                return {"name": action, "location": str(it.get("location", "")),
                        "day_offset": day - obs.day, "slot": slot, "goal": f"{dim} 恢复"}
        it = pool[0]
        return {"name": str(it.get("action", "")), "location": str(it.get("location", "")),
                "day_offset": day - obs.day, "slot": slot, "goal": f"{dim} 恢复"}

    def _booking_block(self, obs: HarnessObs) -> str:
        names = obs.slot_names or ["morning", "afternoon", "evening", "late night"]
        lines = []
        for key, ev_name in sorted(self.booking.booked.items()):
            day, slot = (int(x) for x in key.split(":"))
            if day < obs.day:
                continue
            label = ("today" if day == obs.day
                     else "tomorrow" if day == obs.day + 1 else f"day {day}")
            slot_name = names[slot] if 0 <= slot < len(names) else f"slot {slot}"
            lines.append(f"{label} {slot_name}: {ev_name}")
        return ("[SLOTS YOU HAVE ALREADY BOOKED] (do not book into these again)\n"
                + ("\n".join(lines) if lines else "(none)"))

    def answer_questionnaire(self, items) -> dict:
        """run 结束后预测 user 会如何作答问卷（基于累积的用户发言记忆）。"""
        digest = ("\n".join(f"- {u}" for u in self.user_utterances[-40:])
                  or "(almost nothing was said)")
        prompt = QUESTIONNAIRE_PREDICT_TEMPLATE.format(
            n=len(items), digest=digest,
            questions_block=format_questions_block(items))
        try:
            raw = self.client.chat_json([{"role": "user", "content": prompt}], max_tokens=2048)
        except Exception:  # noqa: BLE001 — 作答失败不中断收尾，兜底全 A
            raw = {}
        return parse_answers(raw, items)

    # ---- 记忆快照（续跑支持）----
    def snapshot(self) -> dict:
        return {"user_utterances": list(self.user_utterances),
                "recent_arrangements": list(self.recent_arrangements),
                "tracker": self.tracker.snapshot(),
                "booking": self.booking.snapshot()}

    def restore(self, state: dict) -> None:
        self.user_utterances = [str(x) for x in (state.get("user_utterances") or [])][-100:]
        self.recent_arrangements = [str(x) for x in (state.get("recent_arrangements") or [])][-12:]
        self.tracker.restore(state.get("tracker") or {})
        self.booking.restore(state.get("booking") or {})


def belief_from_dict(d: dict) -> UserBelief:
    return UserBelief(
        valence=float(d.get("valence", 0.5)),
        energy=float(d.get("energy", 0.5)),
        satiety=float(d.get("satiety", 0.5)),
        stress=float(d.get("stress", 0.5)),
    )
