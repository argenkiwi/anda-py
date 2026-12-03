from __future__ import annotations

from dataclasses import dataclass

from anda import END, Graph, node, settle
from anda_shared import DEFAULT_START, ScriptedEnv, StartOutcome, start_node


@dataclass
class SimpleValue:
    value: int = 0


async def start_with(text: str, state: SimpleValue):
    env = ScriptedEnv(text)
    next_state, outcome = await settle(start_node()(state, env))
    return next_state, outcome, env


async def test_empty_input_uses_default() -> None:
    state, outcome, _ = await start_with("\n", SimpleValue(42))
    assert outcome == "Empty"
    assert state.value == DEFAULT_START


async def test_end_of_input_uses_default() -> None:
    state, outcome, _ = await start_with("", SimpleValue(42))
    assert outcome == "Empty"
    assert state.value == DEFAULT_START


async def test_valid_input_sets_value() -> None:
    state, outcome, env = await start_with("  -7 \n", SimpleValue())
    assert outcome == "Valid"
    assert state.value == -7
    assert env.output == "Enter a starting number [0]: "


async def test_out_of_range_and_odd_digit_forms_are_invalid() -> None:
    for text in ["1_0\n", "99999999999999999999\n", "١٢\n", "1.5\n"]:
        _, outcome, _ = await start_with(text, SimpleValue())
        assert outcome == "Invalid", text


async def test_invalid_input_reprompts_until_valid() -> None:
    g = Graph[SimpleValue, ScriptedEnv](
        "start",
        {
            "start": node(
                start_node,
                {
                    StartOutcome.EMPTY: END,
                    StartOutcome.VALID: END,
                    StartOutcome.INVALID: "start",
                    StartOutcome.IO_ERROR: END,
                },
                outcomes=StartOutcome,
            )
        },
    )
    env = ScriptedEnv("abc\n1.5\n12\n")
    exit_ = await g.run(SimpleValue(), env)

    assert exit_.outcome == "Valid"
    assert exit_.state.value == 12
    assert exit_.steps == 3
    assert "'abc' is not a valid number" in env.output
    assert "'1.5' is not a valid number" in env.output
