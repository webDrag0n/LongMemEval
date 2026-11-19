"""phone 实现包：手机端 Agent（BlueClaw）整机接入的标准 Harness。

框架（usersim.agents.registry）按 profiles/phone.toml（type=package）导入本包，
调用 create(client) 构造 PhoneHarness。连接参数（host/port/timeout/skip_adb）
从 profiles/phone.toml 的 [phone] 段读取——这样即可经
`python -m usersim run --harness phone` 或
`python -m usersim bench --groups phone` 走标准评测方案。

SKILL.md 无法预装进手机端 agent，因此由底层 BlueClawAdapter 在**每一轮**发送的
消息头中内联注入 skills/usersim-assistant/SKILL.md 原文。
"""

from agents.assistant.phone.harness import PhoneHarness
from usersim.agents.config import load_impl

__all__ = ["PhoneHarness", "create"]


def create(client=None) -> PhoneHarness:
    spec = load_impl("assistant", "phone")
    phone_cfg = spec.get("phone", {}) or {}
    return PhoneHarness(
        client,
        host=str(phone_cfg.get("host", "localhost")),
        port=int(phone_cfg.get("port", 18080)),
        timeout=float(phone_cfg.get("timeout", 30.0)),
        skip_adb=bool(phone_cfg.get("skip_adb", False)),
    )
