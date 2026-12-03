from __future__ import annotations

from enum import StrEnum

from anda import NodeFn

from ..state import State


class RememberOutcome(StrEnum):
    DONE = "Done"


def remember_node() -> NodeFn[State, object, RememberOutcome]:
    """Record the entered number as ``original`` before doubling starts.

    Pure: works with any environment (typed ``object`` so it fits any graph's ``E``).
    """

    def run(state: State, _env: object) -> tuple[State, RememberOutcome]:
        state.original = state.current
        return state, RememberOutcome.DONE

    return run
