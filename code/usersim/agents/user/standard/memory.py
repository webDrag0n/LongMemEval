"""用户跨 session 记忆：滚动保留最近 N 个 session 的摘要。"""
from __future__ import annotations
from collections import deque

INTENT_LABELS = {
    "eat": "food", "social": "seeing people", "stimulate": "having fun",
    "recover": "resting", "sleep": "sleep", "achieve": "getting work done",
    "chat": "just chatting",
    "emergency": "something urgent",
}

class UserMemory:
    """跨 session 记忆，注入用户 prompt 以增加连贯性。"""

    # 近期原话容量：覆盖约 3-4 个 session 的开场与关键诉求。太大会撑爆 prompt
    # 并让模型把"别重复"理解成"别提这些话题"；太小则跨 slot 复读抓不住。
    SAID_CAPACITY = 12

    def __init__(self, capacity: int = 8):
        self._sessions: deque[dict] = deque(maxlen=capacity)
        # v9：用户自己说过的原话（防复读的机制化手段，见 llm_user.said_block）
        self._said: deque[str] = deque(maxlen=self.SAID_CAPACITY)

    def remember_said(self, text: str) -> None:
        """记下用户刚说出口的一句话。重复入队的同一句不再累积。"""
        t = (text or "").strip()
        if not t or t in self._said:
            return
        self._said.append(t)

    def said(self) -> list[str]:
        return list(self._said)

    def add(self, session_id: str, intent_type: str, turns: int,
            outcome: str = "", day: int = 0, activities: list[str] | None = None) -> None:
        label = INTENT_LABELS.get(intent_type, intent_type)
        self._sessions.append({
            "sid": session_id, "intent": intent_type,
            "label": label, "turns": turns,
            "outcome": outcome, "day": day,
            "activities": list(activities or []),
        })

    def prompt_block(self) -> str:
        """格式化为注入 prompt 的文字段落。"""
        if not self._sessions:
            return ""
        lines = []
        for s in list(self._sessions)[-5:]:
            outcome_str = f", {s['outcome']}" if s['outcome'] else ""
            act_str = f": {', '.join(s['activities'])}" if s.get("activities") else ""
            lines.append(f"- day {s['day']+1}: {s['label']}{act_str}{outcome_str}")
        return ("[WHAT YOU AND THE ASSISTANT TALKED ABOUT RECENTLY]\n"
                + "\n".join(lines))

    def to_dict(self) -> dict:
        return {"sessions": list(self._sessions), "said": list(self._said)}

    @classmethod
    def from_dict(cls, data: dict, capacity: int = 8) -> "UserMemory":
        m = cls(capacity=capacity)
        for s in data.get("sessions", []):
            m._sessions.append(s)
        for t in data.get("said", []):  # 旧存档无该键 → 空，属合理退化
            m._said.append(str(t))
        return m
