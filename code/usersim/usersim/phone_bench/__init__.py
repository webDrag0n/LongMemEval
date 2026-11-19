"""手机端 Agent 评测模块（BlueClaw / 蓝龙虾）。

将手机端 BlueClaw Agent 作为 assistant 接入现有 usersim benchmark 系统。
适配器把 broker 的 on_turn 请求转发给 BlueClaw 的 /api/chat，
并将 SKILL.md 指令随消息一同发送给手机端 agent。

入口：python -m usersim phone-bench --host <ip> --port 18080
"""

from usersim.phone_bench.adapter import BlueClawAdapter

__all__ = ["BlueClawAdapter"]
