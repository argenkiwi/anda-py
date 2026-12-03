"""Shared tick node: print, wait, apply an operation, randomly continue or stop."""

from __future__ import annotations

from collections.abc import Callable
from enum import StrEnum

from anda import NodeFn

from .ports import TickEnv
from .value import MAX_VALUE, MIN_VALUE, Value

__all__ = ["TickOutcome", "tick_node"]


class TickOutcome(StrEnum):
    CONTINUE = "Continue"
    STOP = "Stop"
    OVERFLOW = "Overflow"


def tick_node[S: Value](
    *,
    op: Callable[[int], int | None],
    delay_s: float,
    stop_probability: float,
) -> NodeFn[S, TickEnv, TickOutcome]:
    """Print the value, wait `delay_s`, apply `op` to it, then randomly continue or stop.

    `op` returns the next value, or ``None`` on overflow (results outside
    ``MIN_VALUE..MAX_VALUE`` also count as overflow). It is what makes one graph count and
    another double: the node itself is the same.
    """

    async def run(state: S, env: TickEnv) -> tuple[S, TickOutcome]:
        env.write_line(str(state.value))
        await env.sleep(delay_s)

        nxt = op(state.value)
        if nxt is None or not MIN_VALUE <= nxt <= MAX_VALUE:
            env.write_line("Stopping: the next value would overflow.")
            return state, TickOutcome.OVERFLOW

        state.value = nxt
        return state, TickOutcome.STOP if env.roll(stop_probability) else TickOutcome.CONTINUE

    return run
