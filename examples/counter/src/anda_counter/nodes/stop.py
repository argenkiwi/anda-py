from __future__ import annotations

from enum import StrEnum

from anda import NodeFn
from anda_shared import Console

from ..state import State


class StopOutcome(StrEnum):
    DONE = "Done"


def stop_node() -> NodeFn[State, Console, StopOutcome]:
    """Display the final count. Its only outcome is routed to END."""

    async def run(state: State, console: Console) -> tuple[State, StopOutcome]:
        console.write_line(f"Final count: {state.count}")
        return state, StopOutcome.DONE

    return run
