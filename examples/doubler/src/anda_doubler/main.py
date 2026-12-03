from __future__ import annotations

import asyncio
from typing import Final

from anda import END, Graph, node
from anda_shared import StartOutcome, SystemEnv, TickEnv, TickOutcome, start_node, tick_node

from .nodes.diff import DiffOutcome, diff_node
from .nodes.remember import RememberOutcome, remember_node
from .state import State

STOP_PROBABILITY: Final = 0.2
"""Chance that DOUBLE moves to DIFF after each tick."""
TICK_S: Final = 1.0


def doubler_graph() -> Graph[State, TickEnv]:
    return Graph(
        "start",
        {
            "start": node(
                lambda: start_node(),
                {
                    StartOutcome.EMPTY: "remember",
                    StartOutcome.VALID: "remember",
                    StartOutcome.INVALID: "start",
                    StartOutcome.IO_ERROR: END,
                },
                outcomes=StartOutcome,
            ),
            "remember": node(
                remember_node, {RememberOutcome.DONE: "double"}, outcomes=RememberOutcome
            ),
            "double": node(
                # Overflow is detected by tick_node (result outside MIN_VALUE..MAX_VALUE).
                lambda: tick_node(
                    op=lambda n: n * 2, delay_s=TICK_S, stop_probability=STOP_PROBABILITY
                ),
                {
                    TickOutcome.CONTINUE: "double",
                    TickOutcome.STOP: "diff",
                    TickOutcome.OVERFLOW: "diff",
                },
                outcomes=TickOutcome,
            ),
            "diff": node(diff_node, {DiffOutcome.DONE: END}, outcomes=DiffOutcome),
        },
    )


async def main() -> None:
    await doubler_graph().run(State(), SystemEnv())


def run() -> None:
    asyncio.run(main())
