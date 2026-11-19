"""LLM 用户模拟 Agent（prompt v3）。

铁律：只表达感受与做出现实决策，不能改写、预言自己的状态数值。
输入里没有原始数值 x——只有 world 规则翻译器产出的 felt_state。

v3：意图规划纯 LLM 化（废除规则版规划器）——plan() 让人格与当前感受直接
产出"想要什么"（want），并新增表达直白度调制（expression.explicitness_tier）：
"点名想做的事"（explicit）与"只说感受"（vague）两种模式随人格 facet 分档。
"""

from __future__ import annotations

from agents.user.standard.expression import explicitness_tier
from usersim.contracts import DialogueTurn, Event, UserContext
from usersim.prompts import load
from usersim.questionnaire import format_questions_block, parse_answers

from usersim.contracts.agent_api import (
    INTENT_ACHIEVE,
    INTENT_CHAT,
    INTENT_EAT,
    INTENT_RECOVER,
    INTENT_SLEEP,
    INTENT_SOCIAL,
    INTENT_STIMULATE,
    PlanSlotRequest,
)
from usersim.contracts.persona import BIG5_DOMAINS, FACET_HINTS, facet_keys_of
from usersim.llm import LLMClient

PROMPT_VERSION = "v9"  # 精简 + said_block 机制化防重复（演进见 git log）

# 提示词模板从 prompts/ 目录加载（与代码解耦，便于单独调试调优）。
# 模板以 format-ready 形式存储：{placeholder} 供 .format()，{{ }} 是字面花括号。
SYS_TEMPLATE = load("user/sys")
DECIDE_TEMPLATE = load("user/decide")
SPEAK_TEMPLATE = load("user/speak")
QUESTIONNAIRE_SELF_TEMPLATE = load("user/questionnaire_self")
PLAN_TEMPLATE = load("user/plan")

# The plan_slot contract carries only the slot index (no schedule config) -- the
# demo side inlines slot names (matching the system default of 4 slots).
_SLOT_NAMES = ("morning", "afternoon", "evening", "late night")

# LLM 可产出的意图类型（emergency 只能由世界注入，不允许 LLM 自编）
_PLAN_TYPES = {
    INTENT_EAT, INTENT_SOCIAL, INTENT_STIMULATE,
    INTENT_RECOVER, INTENT_SLEEP, INTENT_ACHIEVE, INTENT_CHAT,
}


# 只有偏离中性的 facet 才进 prompt：中间档（35-65）对行为没有可演绎的指向，
# 全量列 30 项会让人格块占掉半个 prompt，并稀释真正该表现出来的特质。
_FACET_HIGH = 65
_FACET_LOW = 35


def _big5_str(big5: dict[str, int], facets: dict[str, int] | None = None) -> str:
    """人格分格式化：只列出高分（>65）与低分（<35）facet，按域分组。

    注释（FACET_HINTS）保留：光给"审慎 24"这个数字，LLM 未必知道该往哪演。
    中间档省略——它们不产生可观察的行为差异，却占大量 token。
    """
    if not facets:
        return ", ".join(f"{k} {v}" for k, v in big5.items())
    lines = []
    for domain in BIG5_DOMAINS:
        highs, lows = [], []
        for k in facet_keys_of(domain):
            v = facets.get(k)
            if v is None:
                continue
            name = k.split(".", 1)[1]
            hint = FACET_HINTS.get(k, "")
            if v > _FACET_HIGH:
                highs.append(f"{name} {v}（{hint}）")
            elif v < _FACET_LOW:
                lows.append(f"{name} {v}（{hint}）")
        if not highs and not lows:
            continue
        parts = []
        if highs:
            parts.append("high: " + "; ".join(highs))
        if lows:
            parts.append("low: " + "; ".join(lows))
        lines.append(f"· {domain} -- " + " | ".join(parts))
    return "\n".join(lines) if lines else "(nothing extreme; you are unremarkable on every trait)"


def _prefs_str(prefs) -> str:
    """Structured tastes -> prompt section. Tastes are frozen and must be honoured
    exactly as written."""
    if prefs is None:
        return ""
    cats = getattr(prefs, "categories", {}) or {}
    loves = [c for c, v in sorted(cats.items(), key=lambda kv: -kv[1]) if v >= 0.5]
    hates = [c for c, v in sorted(cats.items(), key=lambda kv: kv[1]) if v <= -0.4]
    parts = []
    if loves:
        parts.append(f"Activity types you prefer: {', '.join(loves)}")
    if hates:
        parts.append(f"Things you are uninterested in or actively avoid: {', '.join(hates)}")
    if getattr(prefs, "loves", None):
        parts.append(f"You particularly love: {', '.join(prefs.loves)}")
    if getattr(prefs, "hates", None):
        parts.append(f"You definitely dislike: {', '.join(prefs.hates)}")
    tol = getattr(prefs, "interruption_tolerance", None)
    if tol is not None:
        desc = "Having your plans interrupted really irritates you" if tol < 0.35 else (
            "You are fairly indifferent to plans changing" if tol > 0.65
            else "You can live with plans being changed, but you do not like it")
        parts.append(desc)
    if getattr(prefs, "planning_style", None):
        parts.append(f"How you go about things: {prefs.planning_style}")
    if getattr(prefs, "social_recharge", None):
        parts.append(f"When you are running low you recover through: {prefs.social_recharge}")
    return "[YOUR SPECIFIC PREFERENCES (FIXED)]\n" + "; ".join(parts) if parts else ""


def _events_str(events: list[Event]) -> str:
    if not events:
        return "(nothing particular going on right now)"
    return "; ".join(f'"{e.name}" ({e.location}, goal: {e.goal})' for e in events)


def _history_str(history: list[DialogueTurn]) -> str:
    if not history:
        return "(the conversation just started)"
    lines = ["[CONVERSATION SO FAR]"]
    for t in history[-12:]:
        who = "You" if t.speaker == "user" else "Assistant"
        lines.append(f"{who}: {t.text}")
    return "\n".join(lines)


def said_block(said: list[str]) -> str:
    """把用户近期的原话回灌为 [YOU ALREADY SAID THIS] 块。

    v9 防重复的核心机制：光靠"不要重复自己"这条指令无效——模型看不到自己说过
    什么（speak 只给当前 session 的 history，plan 完全看不到历史发言）。把原话
    摊开放进 prompt，重复就变成可检测的违规，而不是需要凭记忆遵守的抽象要求。
    """
    if not said:
        return ""
    lines = ["[YOU ALREADY SAID THIS -- do not say it again, in any wording]"]
    lines += [f"- {s}" for s in said]
    return "\n".join(lines)


def _parse_plan(out) -> list[dict]:
    """plan 输出解析：只保留合法 type 且 want 非空的条目；mode 非法时按 vague 处理。"""
    raw = out.get("intents", []) if isinstance(out, dict) else []
    if not isinstance(raw, list):
        return []
    intents = []
    for item in raw[:3]:
        if not isinstance(item, dict):
            continue
        itype = str(item.get("type", ""))
        want = str(item.get("want", "")).strip()
        if itype not in _PLAN_TYPES or not want:
            continue  # 未知 type / 空 want 直接丢弃
        mode = "explicit" if item.get("mode") == "explicit" else "vague"
        intents.append({"type": itype, "mode": mode, "want": want})
    return intents


class LLMUserAgent:
    def __init__(self, client: LLMClient):
        self.client = client

    def _sys(self, ctx: UserContext, memory_block: str = "", intent_description: str = "") -> str:
        p = ctx.persona
        assist_raw = ctx.assist_prompt or ""
        if intent_description:
            assist_raw = (f"(the reason you are messaging the assistant this time: "
                          f"{intent_description})") + (f"\n{assist_raw}" if assist_raw else "")
        assist_block = f"[NOTE] {assist_raw}" if assist_raw else ""
        weather_block = f"[TODAY'S WEATHER] {ctx.weather}" if ctx.weather else ""
        _, guidance = explicitness_tier(getattr(p, "facets", None))
        expression_block = f"[HOW YOU TALK] {guidance}"
        satiation_block = f"[HOW THINGS HAVE FELT LATELY] {ctx.satiation_note}" if ctx.satiation_note else ""
        utility_block = ("[HOW APPEALING EACH ACTIVITY IS RIGHT NOW]\n" + "\n".join(ctx.utility_menu)
                         ) if ctx.utility_menu else ""
        personality_line = (f'Your personality type is "{p.personality}".'
                            if getattr(p, "personality", "") else "")
        return SYS_TEMPLATE.format(
            name=p.name, archetype=p.archetype,
            personality_line=personality_line,
            big5=_big5_str(p.big5, getattr(p, "facets", None)),
            likes=p.likes, prefs_block=_prefs_str(getattr(p, "prefs", None)),
            routine=p.routine, expression_block=expression_block,
            felt=ctx.felt_state,
            satiation_block=satiation_block,
            utility_block=utility_block,
            weather_block=weather_block,
            memory_block=memory_block,
            assist_block=assist_block,
        )

    def plan(self, p: PlanSlotRequest, ctx: UserContext | None = None,
             memory_block: str = "", said: list[str] | None = None) -> list[dict]:
        """纯 LLM 意图规划：返回 0~3 条 {"type", "mode", "want"}（按强烈程度排序）。

        状态-表达解耦：契约里的 urges/stress/energy/money 数值**不进 prompt**，
        LLM 只看到 persona、felt、时段、事件、天气、记忆与 assist_prompt。
        LLM 失败 / 解析失败 → 空列表（本 slot 无 session，由 runner 记 degraded）。
        """
        slot_name = _SLOT_NAMES[p.slot] if 0 <= p.slot < len(_SLOT_NAMES) else f"时段{p.slot}"
        if ctx is not None:
            # 用请求里新鲜的 assist_prompt 覆盖缓存 ctx 的过期值（其余字段至多才一个 slot 旧）
            ctx = ctx.model_copy(update={"assist_prompt": p.assist_prompt})
            sys = self._sys(ctx, memory_block=memory_block)
            situation = _events_str(ctx.active_events)
        else:
            # run 首个 slot 尚无缓存的 UserContext（契约不含 persona/felt）：
            # 退化为无人格的通用规划，表达习惯按中档默认
            _, guidance = explicitness_tier(None)
            sys = (f"You are an ordinary person, deciding whether to message your "
                   f"phone assistant. Write in English, keep it short and plain.\n"
                   f"[HOW YOU TALK] {guidance}\n"
                   f"{memory_block}".rstrip())
            situation = "(nothing particular going on right now)"
        try:
            out = self.client.chat_json(
                [{"role": "user", "content": PLAN_TEMPLATE.format(
                    sys=sys, slot_name=slot_name, situation=situation,
                    said_block=said_block(said or []))}],
                max_tokens=2048,  # 推理模型地板：思考链会吃掉小预算导致空响应
            )
        except Exception:
            return []
        return _parse_plan(out)

    def decide_open(self, ctx: UserContext, memory_block: str = "", want: str = "") -> bool:
        situation = _events_str(ctx.active_events)
        if want:
            situation += f"\n(what is on your mind: {want})"
        out = self.client.chat_json(
            [{"role": "user", "content": DECIDE_TEMPLATE.format(
                sys=self._sys(ctx, memory_block=memory_block), situation=situation)}],
            max_tokens=1024,  # 推理模型地板：思考链会吃掉小预算导致空响应
        )
        return bool(out.get("open", False))

    def speak(self, ctx: UserContext, history: list[DialogueTurn],
              memory_block: str = "", intent_description: str = "",
              said: list[str] | None = None) -> dict:
        # 只回灌**本 session 之外**的原话：session 内的发言已在 history_block 里，
        # 重复列出会把 prompt 撑大且让模型困惑。
        in_session = {t.text for t in history if t.speaker == "user"}
        prior = [s for s in (said or []) if s not in in_session]
        out = self.client.chat_json(
            [{"role": "user", "content": SPEAK_TEMPLATE.format(
                sys=self._sys(ctx, memory_block=memory_block, intent_description=intent_description),
                history_block=_history_str(history),
                said_block=said_block(prior))}],
            max_tokens=2048,  # 推理模型地板：思考链会吃掉小预算导致空响应
        )
        return {"say": str(out.get("say", "……")), "end_session": bool(out.get("end_session", False))}

    def answer_questionnaire(self, items, ctx: UserContext | None = None) -> dict:
        """user 按自身 persona 如实作答问卷（视为 ground truth）。返回 {题id: 字母}。

        无缓存 ctx（run 未产生任何 session）时退化为无 persona 作答，结果会低一致，
        属合理退化，不应崩溃。
        """
        if ctx is not None:
            sys = self._sys(ctx)
            name = ctx.persona.name
        else:
            sys = ("You are an ordinary person. Answer the questionnaire below "
                   "according to your own instincts.")
            name = "you"
        prompt = QUESTIONNAIRE_SELF_TEMPLATE.format(
            sys=sys, n=len(items), name=name,
            questions_block=format_questions_block(items))
        try:
            out = self.client.chat_json([{"role": "user", "content": prompt}],
                                        max_tokens=2048)
        except Exception:  # noqa: BLE001 — 作答失败兜底全 A
            out = {}
        return parse_answers(out, items)