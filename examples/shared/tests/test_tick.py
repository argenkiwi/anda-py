from __future__ import annotations

from dataclasses import dataclass

from anda import settle
from anda_shared import MAX_VALUE, ScriptedEnv, tick_node


@dataclass
class SimpleValue:
    value: int = 0


def inc():
    return tick_node(op=lambda n: n + 1, delay_s=1.0, stop_probability=0.5)


async def test_prints_sleeps_applies_and_stops() -> None:
    env = ScriptedEnv("", [True])
    state, outcome = await settle(inc()(SimpleValue(5), env))
    assert state.value == 6
    assert outcome == "Stop"
    assert env.lines() == ["5"]
    assert env.slept == 1.0


async def test_applies_and_continues() -> None:
    env = ScriptedEnv("", [False])
    state, outcome = await settle(inc()(SimpleValue(5), env))
    assert state.value == 6
    assert outcome == "Continue"


async def test_overflow_keeps_value_and_skips_roll() -> None:
    env = ScriptedEnv("", [])
    tick = tick_node(
        op=lambda n: None if n >= MAX_VALUE else n + 1, delay_s=1.0, stop_probability=0.5
    )
    state, outcome = await settle(tick(SimpleValue(MAX_VALUE), env))
    assert state.value == MAX_VALUE
    assert outcome == "Overflow"
    assert env.lines() == [str(MAX_VALUE), "Stopping: the next value would overflow."]


async def test_result_out_of_range_counts_as_overflow() -> None:
    env = ScriptedEnv("", [])
    tick = tick_node(op=lambda n: n * 2, delay_s=0, stop_probability=0.5)
    state, outcome = await settle(tick(SimpleValue(MAX_VALUE), env))
    assert (state.value, outcome) == (MAX_VALUE, "Overflow")
