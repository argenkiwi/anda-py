from __future__ import annotations

from anda import settle
from anda_countdown.graph import TICK_S, countdown_graph
from anda_countdown.nodes.step import step_node
from anda_countdown.state import State
from anda_shared import ScriptedEnv


async def test_positive_prints_sleeps_and_decrements() -> None:
    env = ScriptedEnv()
    state, outcome = await settle(step_node(TICK_S)(State(2), env))
    assert state.remaining == 1
    assert outcome == "Continue"
    assert env.lines() == ["2"]
    assert env.slept == TICK_S


async def test_zero_is_printed_then_done_without_sleeping() -> None:
    env = ScriptedEnv()
    state, outcome = await settle(step_node(TICK_S)(State(0), env))
    assert (state.remaining, outcome, env.lines(), env.slept) == (0, "Done", ["0"], 0)


async def test_negative_is_done_and_unchanged() -> None:
    env = ScriptedEnv()
    state, outcome = await settle(step_node(TICK_S)(State(-999), env))
    assert (state.remaining, outcome, env.lines(), env.slept) == (-999, "Done", ["-999"], 0)


async def test_graph_counts_down_to_zero_and_stops() -> None:
    env = ScriptedEnv("3\n")
    exit_ = await countdown_graph().run(State(), env)
    assert exit_.last_node == "step"
    assert exit_.outcome == "Done"
    assert exit_.state.remaining == 0
    assert exit_.steps == 5  # start + steps for 3, 2, 1, 0
    # Scripted input isn't echoed: the "3" after the prompt is the first step.
    assert env.lines() == ["Enter a starting number [0]: 3", "2", "1", "0"]
    assert env.slept == TICK_S * 3


async def test_empty_input_starts_and_finishes_at_zero() -> None:
    env = ScriptedEnv("\n")
    exit_ = await countdown_graph().run(State(), env)
    assert exit_.steps == 2  # start + step(0)
    assert env.slept == 0


async def test_invalid_input_reprompts() -> None:
    env = ScriptedEnv("nope\n1\n")
    exit_ = await countdown_graph().run(State(), env)
    assert exit_.steps == 4  # start(invalid) -> start(valid) -> step(1) -> step(0)
    assert exit_.state.remaining == 0


async def test_negative_start_stops_immediately() -> None:
    env = ScriptedEnv("-5\n")
    exit_ = await countdown_graph().run(State(), env)
    assert exit_.steps == 2
    assert exit_.state.remaining == -5
