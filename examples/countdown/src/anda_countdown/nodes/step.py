from __future__ import annotations

from enum import StrEnum
from typing import Protocol

from anda import NodeFn
from anda_shared import Clock, Console, Value


class StepOutcome(StrEnum):
    CONTINUE = "Continue"
    DONE = "Done"


class StepEnv(Console, Clock, Protocol):
    """Console and clock."""


def step_node[S: Value](delay_s: float) -> NodeFn[S, StepEnv, StepOutcome]:
    """Print the remaining value. At zero or below it is done; otherwise wait `delay_s`
    and decrement."""

    async def run(state: S, env: StepEnv) -> tuple[S, StepOutcome]:
        env.write_line(str(state.value))
        if state.value <= 0:
            return state, StepOutcome.DONE
        await env.sleep(delay_s)
        state.value -= 1
        return state, StepOutcome.CONTINUE

    return run
