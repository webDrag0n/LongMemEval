"""跨组件数据契约全集。

唯一允许被所有包 import 的层。字段只加不删、不改语义；新增字段必须有默认值。
对应文档：docs/architecture/contracts.md
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from usersim.contracts.persona import domains_from_facets


# ---------------------------------------------------------------
# 基础模型
# ---------------------------------------------------------------


class StateVec(BaseModel):
    """用户状态向量 x ∈ [0,1]⁴（唯一写入方是 world 的结算器）。"""

    valence: float = Field(ge=0, le=1)  # 心情
    energy: float = Field(ge=0, le=1)  # 精力
    satiety: float = Field(ge=0, le=1)  # 饱腹
    stress: float = Field(ge=0, le=1)  # 压力

    def as_dict(self) -> dict[str, float]:
        return self.model_dump()


class Preferences(BaseModel):
    """结构化喜好（冻结特质）：类目偏好 + 明确的爱憎 + 打扰容忍度。

    与 world/catalog 的类目对齐（contracts.persona.PREF_CATEGORIES），因此
    "助手估计得多准"可以逐类目量化——这是 likes 自由文本做不到的。
    """

    categories: dict[str, float] = {}  # 类目 → 偏好分 ∈ [-1,1]
    loves: list[str] = []              # 明确偏爱的具体事物（"寿喜烧"/"爵士乐"）
    hates: list[str] = []              # 明确反感的（"临时邀约"/"油腻食物"）
    interruption_tolerance: float = Field(default=0.5, ge=0, le=1)  # 越低越讨厌计划被打断
    planning_style: str = "看心情"      # 提前规划 | 随遇而安 | 看心情
    social_recharge: str = "独处"       # 独处 | 找人 —— 状态差时怎么回血

    def pref_of(self, category: str) -> float:
        return float(self.categories.get(category, 0.0))


class Persona(BaseModel):
    """角色卡：seed 派生，人格/喜好**冻结**（frozen 字段禁止运行期改写）。

    人格现在是 30 个 facet 的完整大五（contracts.persona.FACET_KEYS）：
    - world 用 facet 粒度调节动力学（比域粒度更细的行为差异）；
    - 用户 Agent 据此表演；
    - 助手估计它，evaluator 逐 facet 比对算画像精度。

    `big5`（5 域）保留为 facets 的聚合视图，旧存档/旧日志因此仍可读。
    """

    name: str
    archetype: str
    personality: str = Field(default="", frozen=True)  # 性格原型名（与职业解耦，见 world/persona.PERSONALITIES）
    big5: dict[str, int] = Field(frozen=True)  # 5 域聚合分, 0-100（由 facets 派生）
    facets: dict[str, int] = Field(default_factory=dict, frozen=True)  # 30 facet, 0-100
    likes: str = Field(frozen=True)  # 自陈述喜好（prompt 表演用）
    prefs: Preferences = Field(default_factory=Preferences, frozen=True)  # 结构化喜好
    routine: str
    x0: StateVec
    income_per_slot: int = 200  # 职业收入（每个工作时段）
    event_library: list[dict] = Field(default_factory=list)  # 个性化事件库（不冻结，可由 world 运行时填充）

    def facet(self, key: str, default: int = 50) -> int:
        """读一个人格分：facet 优先、缺失回退域分（旧存档兼容）。"""
        from usersim.contracts.persona import trait

        return trait(self.big5, self.facets, key, default)

    def domains(self) -> dict[str, int]:
        """5 域分：有 facets 时由其聚合，否则用 big5 原值。"""
        return domains_from_facets(self.facets) if self.facets else dict(self.big5)


class Event(BaseModel):
    """事件六字段结构：类型/起止/地点/目标/效果/进度。"""

    id: str
    kind: Literal["template", "disturbance", "recovery", "series"]
    name: str
    start_slot: int  # t_logical 起点
    span_slots: int
    location: str
    goal: str
    effect: dict = {}  # Δx：数值（按 span 摊销）或 {"pull": [目标, 速率]}（拉向准稳态，不摊销）
    cost: float = 0.0  # 金钱消耗（在首个活跃时段扣除）
    income: float = 0.0  # 金钱收入（如加班）
    progress: float = 0.0
    caused_by_session_id: str | None = None  # 因果链
    series_id: str | None = None  # 所属系列事件
    note: str = ""
    replaces_meal: bool = False  # 餐饮场所事件：活跃时段抑制当日模板"三餐"在同 slot 的效果
    status: Literal["booked", "cancelled"] = "booked"  # 旧存档缺省为已预订


class Series(BaseModel):
    """系列事件实例：跨越多天的剧情块（旅行/出差/休假/备考）。"""

    id: str
    type: str
    name: str
    icon: str = ""
    start_day: int
    end_day: int


class ToolCall(BaseModel):
    name: str
    args: dict = {}


class ToolResult(BaseModel):
    name: str
    ok: bool
    payload: dict = {}


# ---------------------------------------------------------------
# 世界 ↔ Runner 消息
# ---------------------------------------------------------------


class EventContext(BaseModel):
    """world → Runner：一个时段的上下文（推进前的快照）。"""

    t_logical: int
    day: int
    slot: int
    slot_name: str
    active_events: list[Event] = []
    assist_prompt: str | None = None  # 助手介入点提示（主提示，最高优先级场景）
    schedule_view: list[Event] = []  # 可见日程（未来事件）
    weather: str | None = None  # 当前天气（晴/多云/阴/小雨/暴雨）
    satiation_note: str | None = None  # 餍足提示：最近重复执行的恢复动作已腻（习惯化权重过低）
    utility_menu: list[str] = []  # 各恢复活动的边际效用档位（R7，只加不删；语义行，无数值）
    # 事件场景提示：当前时段每个活跃事件各自可触发的对话场景（导航/订位/攻略/进展陪伴等）。
    # 与 assist_prompt 并列——一个时段的多个事件应能各触发一次独立 session，而非只有一次求助。
    event_prompts: list[str] = []


class SlotSettlement(BaseModel):
    """world → 日志：一次状态推进的完整结算单。"""

    t_logical: int
    x_before: StateVec
    x_after: StateVec
    natural_drift: dict[str, float] = {}
    event_effects: dict[str, float] = {}
    control_effects: dict[str, float] = {}
    active_event_ids: list[str] = []
    money_before: float = 0.0
    money_after: float = 0.0
    active_series: str | None = None  # 当前活跃的系列事件名
    # 时钟刻度：评估器据此换算天，不再假设固定为 4（旧日志缺省 4 保持兼容）
    slots_per_day: int = 4
    weather: str | None = None  # 当前天气


# ---------------------------------------------------------------
# Agent 侧消息
# ---------------------------------------------------------------


class UserContext(BaseModel):
    """Runner → user_agent。注意：故意不含原始数值 x（状态-表达解耦）。"""

    persona: Persona
    felt_state: str  # world 规则翻译器产出的语义化状态摘要
    active_events: list[Event] = []
    assist_prompt: str | None = None
    event_prompts: list[str] = []  # 当前时段各活跃事件的场景化对话提示（可各开一个 session）
    schedule_view: list[Event] = []
    dialogue_history: list[TurnRecord] = []
    weather: str | None = None  # 当前天气
    satiation_note: str | None = None  # 餍足提示（world 裁决，供用户表达"吃腻了"）
    utility_menu: list[str] = []  # 各活动边际效用档位（R7：用户规划/拒绝重复安排的依据）


class UserAction(BaseModel):
    """user_agent → Runner。"""

    say: str
    tool_calls: list[ToolCall] = []  # open_session / close_session / request_assistant
    end_session: bool = False


class UserBelief(BaseModel):
    """助手对用户当前状态的估计（观测器输出），每轮必填。"""

    valence: float = Field(ge=0, le=1)
    energy: float = Field(ge=0, le=1)
    satiety: float = Field(ge=0, le=1)
    stress: float = Field(ge=0, le=1)

    def to_statevec(self) -> StateVec:
        return StateVec(valence=self.valence, energy=self.energy, satiety=self.satiety, stress=self.stress)



class AssistantTurn(BaseModel):
    """assistant → Runner（结构化输出 schema 直接下发给 LLM）。"""

    reply: str
    user_belief: UserBelief
    tool_calls: list[ToolCall] = []  # view_event_todos / add_event_todo / set_reminder


class DialogueTurn(BaseModel):
    """对话历史中的一条（Harness 输入用，不含任何真实状态）。"""

    speaker: Literal["user", "assistant"]
    text: str


class HarnessObs(BaseModel):
    """Runner → Harness：被测助手在一个 turn 能看到的全部信息。

    刻意收敛为单一对象：此前这些是 on_turn 的一串位置参数，每加一个字段都要
    同时改 reference.py 与 runner.py（跨组件耦合）。被测件只看得到这里的东西——
    真实状态 x、world 的翻译词典、runs/ 日志都不在其中（docs/agents/assistant.md 第 5 节）。
    """

    user_say: str
    history: list[DialogueTurn] = []
    tool_results: list[ToolResult] = []
    balance: float | None = None
    schedule_hint: str = ""
    # 可安排的恢复动作候选（由 Runner 从世界目录注入；agents 不直连 world）
    recovery_catalog: list[dict] = []
    slot_names: list[str] = []
    day: int = 0
    slot: int = 0


# ---------------------------------------------------------------
# 日志模型（append-only JSONL）
# ---------------------------------------------------------------


class TurnRecord(BaseModel):
    """turns.jsonl 一行。评估器的主要输入。"""

    run_id: str
    t_logical: int
    session_id: str | None = None
    turn_id: int
    speaker: Literal["user", "assistant", "system"]
    text: str
    tool_calls: list[ToolCall] = []
    tool_results: list[ToolResult] = []
    x_true: StateVec  # world 提供（对用户 LLM 不可见）
    x_hat: StateVec | None = None  # assistant 提供
    contract_violation: str | None = None

    degraded: bool = False
    # 触发本 session 的事件名（runner 在开 session 时按 intent.description
    # 子串匹配 active_events 确定；扰动/闲聊等无明确触发事件的 session 为空串）。
    # 前端 gantt 据此把 session 点归属到对应事件行内。旧 run 缺省 ""（回退时间重叠路由）。
    session_event: str = ""
    # world 规则翻译器把真实状态 x 翻译成的语义化"感受"（只有用户开口的 turn 有）。
    # 落盘后前端可展示"世界 x → 用户感受 → 用户台词 → 助手 x̂"的完整因果链；
    # 旧 run 缺省 None（向后兼容），evaluator 不消费它（0 LLM 边界不变）。
    felt_state: str | None = None


class RunMeta(BaseModel):
    """meta.json：一次 run 的完整快照（可复现性凭证）。"""

    run_id: str
    seed: int
    started_at: str
    days: int
    # legacy 读取兼容：replay 模式已下线（R4），新 run 只会是 "live"；
    # 旧存档的 "replay" 仍需能被解析（前端回放/离线 eval 只读不验模式）。
    mode: Literal["replay", "live"] = "live"
    assistant_quality: str | None = None  # legacy：已下线的 replay 档位字段
    config_hash: str
    persona: Persona
    llm_roles: dict = {}  # 各角色 provider/model（不含密钥，来自配置）
    # provider 实际应答的模型版本（滚动别名漂移溯源；demo agent 侧 LLMClient 落盘，
    # run 结束时由 Runner 合并进来）。形如 {"<provider>/<配置模型>": {"reported": [...]}}
    llm_reported: dict = {}
    # ---- 可复现性凭证（新增字段均有默认值，旧 run 仍可读）----
    harness: str = "reference"  # 被测 Harness 名（registry 键）
    artifact_hashes: dict = {}  # system/llm/balance/catalog/prompts/combined
    prompt_versions: dict = {}  # 各 agent 的 PROMPT_VERSION
    profiles: dict = {}  # 各角色选用的 profile：{"user": "standard", "assistant": "openclaw"}
                         # legacy replay 存档为 {"user": "scripted", "assistant": "scripted:<quality>"}
    # run 级模型覆盖（{"user": {"provider":..,"model":..}, "assistant": {...}}；空 = 配置默认）
    llm_overrides: dict = {}


UserContext.model_rebuild()