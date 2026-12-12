from __future__ import annotations

from anda import settle
from anda_doubler.graph import doubler_graph
from anda_doubler.nodes.diff import diff_node
from anda_doubler.nodes.remember import remember_node
from anda_doubler.state import State
from anda_shared import MAX_VALUE, ScriptedEnv


async def test_remember_copies_current_into_original() -> None:
    state, outcome = await settle(remember_node()(State(0, 7), None))
    assert (state.original, state.current, outcome) == (7, 7, "Done")


async def test_diff_prints_difference_and_is_done() -> None:
    env = ScriptedEnv()
    _, outcome = await settle(diff_node()(State(3, 24), env))
    assert outcome == "Done"
    assert env.lines() == ["24 - 3 = 21"]


async def test_full_program_doubles_until_stop() -> None:
    env = ScriptedEnv("3\n", [False, False, True])
    exit_ = await doubler_graph().run(State(), env)
    assert exit_.last_node == "diff"
    assert exit_.outcome == "Done"
    assert exit_.state == State(3, 24)
    assert exit_.steps == 6  # start + remember + 3 doubles + diff
    assert env.lines() == ["Enter a starting number [0]: 3", "6", "12", "24 - 3 = 21"]


async def test_negative_numbers_diverge_downwards() -> None:
    env = ScriptedEnv("-5\n", [False, True])
    exit_ = await doubler_graph().run(State(), env)
    assert exit_.state.current == -20
    assert env.output.endswith("-20 - -5 = -15\n")


async def test_overflow_goes_to_diff() -> None:
    start = MAX_VALUE // 2 + 1  # doubling once overflows
    env = ScriptedEnv(f"{start}\n", [])
    exit_ = await doubler_graph().run(State(), env)
    assert exit_.last_node == "diff"
    assert exit_.state.current == start
    assert env.output.endswith(f"{start} - {start} = 0\n")
