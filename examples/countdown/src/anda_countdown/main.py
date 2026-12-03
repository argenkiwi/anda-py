from __future__ import annotations

import asyncio
from typing import Final

from anda import END, Graph, node
from anda_shared import StartOutcome, SystemEnv, start_node

from .nodes.step import StepEnv, StepOutcome, step_node
from .state import State

TICK_S: Final = 1.0


def countdown_graph() -> Graph[State, StepEnv]:
    return Graph(
        "start",
        {
            "start": node(
                lambda: start_node(),
                {
                    StartOutcome.EMPTY: "step",
                    StartOutcome.VALID: "step",
                    StartOutcome.INVALID: "start",
                    StartOutcome.IO_ERROR: END,
                },
                outcomes=StartOutcome,
            ),
            "step": node(
                lambda: step_node(TICK_S),
                {StepOutcome.CONTINUE: "step", StepOutcome.DONE: END},
                outcomes=StepOutcome,
            ),
        },
    )


async def main() -> None:
    await countdown_graph().run(State(), SystemEnv())


def run() -> None:
    asyncio.run(main())
