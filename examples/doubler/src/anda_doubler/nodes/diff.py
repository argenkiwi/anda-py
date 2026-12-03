from __future__ import annotations

from enum import StrEnum

from anda import NodeFn
from anda_shared import Console

from ..state import State


class DiffOutcome(StrEnum):
    DONE = "Done"


def diff_node() -> NodeFn[State, Console, DiffOutcome]:
    """Print the difference between the final and the original number."""

    def run(state: State, console: Console) -> tuple[State, DiffOutcome]:
        diff = state.current - state.original
        console.write_line(f"{state.current} - {state.original} = {diff}")
        return state, DiffOutcome.DONE

    return run
