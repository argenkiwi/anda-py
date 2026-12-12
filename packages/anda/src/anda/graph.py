"""Graph declaration and execution."""

from __future__ import annotations

import asyncio
import inspect
from collections.abc import Awaitable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Final, Literal, cast

from .describe import Description, NodeDescription, Problem
from .describe import validate as validate_description
from .mermaid import to_mermaid as render_mermaid
from .types import (
    BuildError,
    Cursor,
    Done,
    Exit,
    Next,
    NodeFn,
    NodeLike,
    NodeLoader,
    NodeResult,
    OnStep,
    Paused,
    ResumeResult,
    StepResult,
)

__all__ = ["END", "End", "Graph", "NodeDef", "node", "settle"]

END: Final = None
"""Edge target that ends the program."""

type End = None


@dataclass(frozen=True, slots=True)
class NodeDef[S, E, O: StrEnum]:
    """Declaration of one node: how to obtain it and where each outcome leads.

    Create with :func:`node`.
    """

    load: NodeLoader[S, E, O]
    on: Mapping[str, str | End]


def node[S, E, O: StrEnum](
    load: NodeLoader[S, E, O],
    on: Mapping[O, str | End],
    *,
    outcomes: type[O],
) -> NodeDef[S, E, O]:
    """Declare a node.

    `on` must have exactly one entry per member of `outcomes`; each value is a node name or
    :data:`END`. The type checker ties the loader's outcome type to `on` and `outcomes`;
    exact coverage is enforced here with :class:`BuildError`.
    """
    declared = {str(o) for o in on}
    expected = [str(o) for o in outcomes]
    missing = [o for o in expected if o not in declared]
    extra = [o for o in declared if o not in expected]
    if missing or extra:
        raise BuildError.outcome_mismatch(outcomes, missing, extra)
    return NodeDef(load, {str(o): target for o, target in on.items()})


async def settle[S, O: str](result: NodeResult[S, O]) -> tuple[S, O]:
    """Resolve what a node returned: await it if it is awaitable, else pass it through.

    Nodes may be sync or async, so call a node directly (e.g. in tests) as
    ``await settle(fn(state, env))``.
    """
    if isinstance(result, tuple):
        return result
    return await result


@dataclass(slots=True)
class _Slot[S, E]:
    load: NodeLoader[S, E, Any]
    on: Mapping[str, str | End]
    fn: NodeFn[S, E, Any] | None = field(default=None)
    """Memoised so the node is created once, on first use."""


def _is_count(value: object) -> bool:
    """A non-negative integer. Takes `object` because cursors may come from untrusted storage."""
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _to_fn[S, E](like: NodeLike[S, E, Any]) -> NodeFn[S, E, Any]:
    run = getattr(like, "run", None)
    return cast("NodeFn[S, E, Any]", run if run is not None else like)


class Graph[S, E]:
    """A built, runnable program.

    Node names are the keys of `nodes`. Raises :class:`BuildError` if `entry` or any edge
    target is not a declared node.
    """

    def __init__(self, entry: str, nodes: Mapping[str, NodeDef[S, E, Any]]) -> None:
        self._entry = entry
        self._slots: dict[str, _Slot[S, E]] = {
            name: _Slot(d.load, dict(d.on)) for name, d in nodes.items()
        }
        if entry not in self._slots:
            raise BuildError.unknown_entry(entry)
        for name, slot in self._slots.items():
            for outcome, target in slot.on.items():
                if target is not None and target not in self._slots:
                    raise BuildError.unknown_target(name, outcome, target)

    def describe(self) -> Description:
        """The declared topology as plain data; no node is loaded or run."""
        return Description(
            entry=self._entry,
            nodes=tuple(NodeDescription(name, dict(s.on)) for name, s in self._slots.items()),
        )

    def validate(self) -> list[Problem]:
        """Structural problems in the declared topology; empty when valid."""
        return validate_description(self.describe())

    def to_mermaid(self, *, direction: Literal["TD", "LR"] = "TD", title: str | None = None) -> str:
        """Describe the graph as a Mermaid flowchart; no node is loaded or run."""
        return render_mermaid(self.describe(), direction=direction, title=title)

    async def _load(self, slot: _Slot[S, E]) -> NodeFn[S, E, Any]:
        if slot.fn is None:
            loaded = slot.load()
            if inspect.isawaitable(loaded):
                loaded = await cast("Awaitable[NodeLike[S, E, Any]]", loaded)
            slot.fn = _to_fn(loaded)
        return slot.fn

    def cursor(self, input: S) -> Cursor[S]:
        """A fresh :class:`Cursor` at the entry node."""
        return Cursor(self._entry, input, 0)

    def _check_cursor(self, cursor: Cursor[S]) -> _Slot[S, E]:
        """Reject a cursor that does not fit this graph; return its node's slot."""
        slot = self._slots.get(cursor.node)
        if slot is None:
            raise ValueError(f"unknown node '{cursor.node}'")
        if not _is_count(cursor.steps):
            raise ValueError(f"invalid cursor steps {cursor.steps!r}")
        return slot

    async def step(self, cursor: Cursor[S], env: E) -> StepResult[S]:
        """Execute a single node from `cursor`.

        Nodes are loaded lazily, the first time they are reached. A failed load is not
        memoised, so retrying on the same graph retries the loader.
        """
        slot = self._check_cursor(cursor)
        fn = await self._load(slot)
        output, outcome = await settle(fn(cursor.state, env))
        steps = cursor.steps + 1

        if outcome not in slot.on:
            raise RuntimeError(f"node '{cursor.node}' returned undeclared outcome '{outcome}'")
        target = slot.on[outcome]
        if target is None:
            exit_ = Exit(state=output, last_node=cursor.node, outcome=str(outcome), steps=steps)
            return Done(exit_)
        return Next(Cursor(target, output, steps), cursor.node, str(outcome))

    async def resume(
        self,
        start: Cursor[S],
        env: E,
        *,
        stop: asyncio.Event | None = None,
        max_steps: int | None = None,
        on_step: OnStep[S] | None = None,
    ) -> ResumeResult[S]:
        """Run from `start` until :data:`END` or a cooperative pause.

        Pauses cleanly, before the next node, once any of these asks for it (a node
        that is already running always finishes):

        - `stop`: the event is set.
        - `max_steps`: this call has run that many nodes (non-negative; ``None`` = no limit).
        - `on_step`: the checkpoint hook returned ``False``.

        Checkpoints happen only between completed nodes, so a crash mid-node replays that
        node from its saved cursor: each node runs at least once, not exactly once.
        """
        self._check_cursor(start)
        if max_steps is not None and not _is_count(max_steps):
            raise ValueError(f"max_steps must be a non-negative integer or None, got {max_steps!r}")
        cursor = start
        executed = 0

        while True:
            if (stop is not None and stop.is_set()) or (
                max_steps is not None and executed >= max_steps
            ):
                return Paused(cursor)

            res = await self.step(cursor, env)
            executed += 1

            keep_going: bool | None = None
            if on_step is not None:
                hook = on_step(res)
                keep_going = await hook if inspect.isawaitable(hook) else hook
            if isinstance(res, Done):
                return res
            cursor = res.cursor
            if keep_going is False:
                return Paused(cursor)

    async def run(self, input: S, env: E) -> Exit[S]:
        """Run from the entry node until an outcome routed to :data:`END`.

        Nodes are loaded lazily, the first time they are reached. Iterative, so
        self-looping graphs never hit the recursion limit.
        """
        cursor = self.cursor(input)
        while True:
            res = await self.step(cursor, env)
            if isinstance(res, Done):
                return res.exit
            cursor = res.cursor
