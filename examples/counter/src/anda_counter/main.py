from __future__ import annotations

import asyncio
from typing import Final

from anda import END, Graph, node
from anda_shared import (
    MAX_VALUE,
    StartOutcome,
    SystemEnv,
    TickEnv,
    TickOutcome,
    start_node,
    tick_node,
)

from .nodes.stop import StopOutcome, stop_node
from .state import State

STOP_PROBABILITY: Final = 0.2
"""Chance that COUNT moves to STOP after each tick."""
TICK_S: Final = 1.0


def counter_graph() -> Graph[State, TickEnv]:
    return Graph(
        "start",
        {
            "start": node(
                lambda: start_node(),
                {
                    StartOutcome.EMPTY: "count",
                    StartOutcome.VALID: "count",
                    StartOutcome.INVALID: "start",
                    StartOutcome.IO_ERROR: END,
                },
                outcomes=StartOutcome,
            ),
            "count": node(
                lambda: tick_node(
                    op=lambda n: None if n >= MAX_VALUE else n + 1,
                    delay_s=TICK_S,
                    stop_probability=STOP_PROBABILITY,
                ),
                {
                    TickOutcome.CONTINUE: "count",
                    TickOutcome.STOP: "stop",
                    TickOutcome.OVERFLOW: "stop",
                },
                outcomes=TickOutcome,
            ),
            "stop": node(stop_node, {StopOutcome.DONE: END}, outcomes=StopOutcome),
        },
    )


async def main() -> None:
    await counter_graph().run(State(), SystemEnv())


def run() -> None:
    asyncio.run(main())
