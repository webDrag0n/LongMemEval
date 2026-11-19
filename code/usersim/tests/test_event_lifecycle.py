"""事件生命周期、作息、人格调节与助手/评估者信息边界。"""

from __future__ import annotations

import json

from agents.user.standard.agent import DemoUserAgent
from usersim.agents.demo import DemoAssistantAgent
from usersim.config import load_system_config
from usersim.contracts import AssistantTurn, HarnessObs, StateVec, ToolCall, ToolResult, UserBelief
from usersim.gateway import AgentBroker
from usersim.runner import _public_tool_result, run_live
from usersim.world import World
from usersim.world.dynamics import settle_slot
from usersim.world.events import build_template_schedule


def _world(days=5):
    return World(seed=11, days=days, cfg=load_system_config())


def _walk(world, day_offset=0, slot=1):
    return world.add_event_todo(
        "go for a walk", day_offset, slot, "recover", {},
        location="the park downstairs",
    )


def test_cancel_releases_slot_and_stops_settlement():
    w = _world()
    booked = _walk(w, day_offset=1, slot=1)
    assert booked.ok
    event_id = booked.payload["event"]["id"]
    cancelled = w.cancel_event(event_id)
    assert cancelled.ok and cancelled.payload["status"] == "cancelled"
    assert event_id not in {e.id for e in w.active_events(5)}
    assert event_id not in {e["id"] for e in w.view_event_todos().payload["events"]}
    replacement = _walk(w, day_offset=1, slot=1)
    assert replacement.ok


def test_reschedule_checks_conflicts_and_moves_event():
    w = _world()
    first = _walk(w, day_offset=0, slot=1)
    second = _walk(w, day_offset=1, slot=2)
    first_id = first.payload["event"]["id"]
    second_id = second.payload["event"]["id"]

    conflict = w.reschedule_event(first_id, day_offset=1, slot=2)
    assert not conflict.ok
    assert next(e for e in w.events if e.id == first_id).start_slot == 1

    moved = w.reschedule_event(first_id, day_offset=1, slot=3)
    assert moved.ok and moved.payload["previous_start_slot"] == 1
    assert first_id in {e.id for e in w.active_events(7)}
    assert first_id not in {e.id for e in w.active_events(1)}
    assert w.cancel_event(second_id).ok
    assert _walk(w, day_offset=1, slot=2).ok


def test_new_event_cannot_be_dated_in_past():
    w = _world()
    w.step_slot()
    result = _walk(w, day_offset=0, slot=0)
    assert not result.ok and result.payload["dated_in_past"] is True


def test_night_owl_work_events_drive_income_and_work_drift():
    w = _world(days=1)
    w.events = build_template_schedule(1, 4, [5, 6], routine="night owl (asleep by 1:00, up at 8:30)")
    opening = w.money
    first = w.step_slot()
    assert first.money_after == opening - 30
    second = w.step_slot()
    third = w.step_slot()
    assert second.money_after == first.money_after + w.persona.income_per_slot
    assert third.money_after == second.money_after + w.persona.income_per_slot
    assert third.natural_drift["energy"] <= -0.04


def test_personality_scales_natural_rest_recovery():
    cfg = load_system_config()
    state = StateVec(valence=0.5, energy=0.5, satiety=0.5, stress=0.5)
    _, full, _, _ = settle_slot(state, 0, 2, True, [], cfg.dynamics,
                                reversion_mult=1.0, is_work_slot=False)
    _, slow, _, _ = settle_slot(state, 0, 2, True, [], cfg.dynamics,
                                reversion_mult=0.5, is_work_slot=False)
    assert full["stress"] == -0.02
    assert slow["stress"] == -0.01


def test_world_uses_english_gregariousness_facet_for_social_need():
    high = _world(days=1)
    low = _world(days=1)
    high.persona = high.persona.model_copy(
        update={"facets": {**high.persona.facets, "extraversion.gregariousness": 90}}
    )
    low.persona = low.persona.model_copy(
        update={"facets": {**low.persona.facets, "extraversion.gregariousness": 10}}
    )
    high.step_slot()
    low.step_slot()
    assert high.needs.n["social"] > low.needs.n["social"]


def test_public_tool_result_removes_nested_effects_without_mutating_log():
    full = ToolResult(name="add_event_todo", ok=True, payload={
        "event": {"id": "R1", "effect": {"stress": -0.08}},
        "nearest": [{"name": "walk", "effect": {"stress": -0.06}}],
    })
    public = _public_tool_result(full)
    assert "effect" not in public.payload["event"]
    assert "effect" not in public.payload["nearest"][0]
    assert full.payload["event"]["effect"] == {"stress": -0.08}


def test_reference_parsers_accept_current_schedule_syntax():
    from agents.assistant.reference.booking import BookingMemory
    from agents.assistant.reference.state_tracker import StateTracker

    names = ["morning", "afternoon", "evening", "late night"]
    booking = BookingMemory()
    assert booking.hint_slots("工作 (afternoon); 工作 (evening)", names) == {1, 2}
    tracker = StateTracker(use_felt_lookup=False)
    tracker.apply_disturbances("工作 (afternoon); 工作 (evening)", 0, names)
    assert tracker._work_slots[0] == {1, 2}
    restored = StateTracker(use_felt_lookup=False)
    restored.restore(tracker.snapshot())
    assert restored._work_slots[0] == {1, 2}


def test_reference_memory_applies_cancel_and_reschedule():
    from agents.assistant.reference.booking import BookingMemory
    from agents.assistant.reference.state_tracker import StateTracker

    booking = BookingMemory()
    tracker = StateTracker(use_felt_lookup=False)
    booking.booked = {"1:1": "go for a walk"}
    tracker.pending = [{"day": 1, "slot": 1, "span": 1, "span_total": 1, "effect": {}}]
    event = {"id": "R1", "name": "go for a walk", "start_slot": 5, "span_slots": 1}
    cancelled = ToolResult(name="cancel_event", ok=True,
                           payload={"event": event, "status": "cancelled"})
    booking.apply_event_updates([cancelled])
    tracker.apply_event_updates([cancelled])
    assert booking.booked == {} and tracker.pending == []

    booking.booked = {"1:1": "go for a walk"}
    tracker.pending = [{"day": 1, "slot": 1, "span": 1, "span_total": 1, "effect": {}}]
    moved = ToolResult(name="reschedule_event", ok=True, payload={
        "previous_start_slot": 5,
        "event": {**event, "start_slot": 6},
    })
    booking.apply_event_updates([moved])
    tracker.apply_event_updates([moved])
    assert booking.booked == {"1:2": "go for a walk"}
    assert len(tracker.pending) == 1 and tracker.pending[0]["slot"] == 2


class _UserClient:
    def __init__(self):
        self.n = 0

    def chat_json(self, messages, max_tokens=None):
        text = str(messages[-1].get("content", ""))
        if '"intents"' in text:
            return {"intents": [{"type": "recover", "mode": "explicit", "want": "go for a walk"}]}
        if '"open"' in text:
            return {"open": True, "reason": "walk"}
        self.n += 1
        return {"say": f"turn {self.n}: update the plan", "end_session": self.n >= 3}

    def set_log_dir(self, run_dir):
        pass


class _CancelHarness:
    def __init__(self):
        self.public_effect_missing = False

    def on_turn(self, obs: HarnessObs) -> AssistantTurn:
        calls = []
        if len(obs.history) <= 2:
            calls = [ToolCall(name="add_event_todo", args={
                "name": "go for a walk", "location": "the park downstairs",
                "day_offset": 0, "slot": 2,
            })]
        elif len(obs.history) <= 4:
            result = next(r for r in obs.tool_results if r.name == "add_event_todo")
            event = result.payload["event"]
            self.public_effect_missing = "effect" not in event
            calls = [ToolCall(name="cancel_event", args={"event_id": event["id"]})]
        return AssistantTurn(
            reply="updated",
            user_belief=UserBelief(valence=0.5, energy=0.5, satiety=0.5, stress=0.5),
            tool_calls=calls,
        )

    def snapshot(self):
        return {}

    def restore(self, state):
        pass


def test_runner_cancel_end_to_end_and_dual_receipts(tmp_path):
    broker = AgentBroker()
    user = DemoUserAgent(_UserClient())
    harness = _CancelHarness()
    broker.register_local("user", user.handle)
    broker.register_local("assistant", DemoAssistantAgent(harness).handle)
    run_dir = run_live(seed=11, days=1, cfg=load_system_config(), out_root=tmp_path,
                       run_id="t_cancel", broker=broker,
                       prompt_versions={"assistant": "test", "user": "test"})

    state = json.loads((run_dir / "run_state.json").read_text())
    recovery = [e for e in state["world"]["events"] if e["kind"] == "recovery"]
    assert len(recovery) == 1 and recovery[0]["status"] == "cancelled"
    assert harness.public_effect_missing
    assert "cancelled:" in user.memory.prompt_block()

    turns = [json.loads(line) for line in (run_dir / "turns.jsonl").read_text().splitlines()]
    logged_add = next(t for t in turns if any(c["name"] == "add_event_todo" for c in t["tool_calls"]))
    logged_event = logged_add["tool_results"][0]["payload"]["event"]
    assert "effect" in logged_event
