from __future__ import annotations

from anda import settle
from anda_counter.graph import TICK_S, counter_graph
from anda_counter.nodes.stop import stop_node
from anda_counter.state import State
from anda_shared import DEFAULT_START, MAX_VALUE, ScriptedEnv


async def test_stop_node_prints_final_count_and_is_done() -> None:
    env = ScriptedEnv()
    state, outcome = await settle(stop_node()(State(9), env))
    assert state.count == 9
    assert outcome == "Done"
    assert env.lines() == ["Final count: 9"]


async def test_full_program_counts_until_stop() -> None:
    env = ScriptedEnv("3\n", [False, False, True])
    exit_ = await counter_graph().run(State(), env)

    assert exit_.last_node == "stop"
    assert exit_.outcome == "Done"
    assert exit_.state.count == 6
    assert exit_.steps == 5  # start + 3 counts + stop
    # Scripted input isn't echoed: the "3" after the prompt is the first tick.
    assert env.lines() == ["Enter a starting number [0]: 3", "4", "5", "Final count: 6"]
    assert env.slept == TICK_S * 3


async def test_invalid_then_empty_starts_from_default() -> None:
    env = ScriptedEnv("nope\n\n", [True])
    exit_ = await counter_graph().run(State(), env)
    assert exit_.steps == 4  # start(invalid) -> start(empty) -> count -> stop
    assert exit_.state.count == DEFAULT_START + 1


async def test_overflow_goes_to_stop() -> None:
    env = ScriptedEnv(f"{MAX_VALUE}\n", [])
    exit_ = await counter_graph().run(State(), env)
    assert exit_.last_node == "stop"
    assert exit_.state.count == MAX_VALUE


def test_graph_is_valid() -> None:
    assert counter_graph().validate() == []
