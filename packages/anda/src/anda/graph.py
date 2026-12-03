"""Graph declaration and execution."""

from __future__ import annotations

import inspect
from collections.abc import Awaitable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Final, Literal, cast

from .describe import Description, NodeDescription, Problem
from .describe import validate as validate_description
from .mermaid import to_mermaid as render_mermaid
from .types import BuildError, Exit, NodeFn, NodeLike, NodeLoader, NodeResult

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

    async def run(self, input: S, env: E) -> Exit[S]:
        """Run from the entry node until an outcome routed to :data:`END`.

        Nodes are loaded lazily, the first time they are reached. Iterative, so
        self-looping graphs never hit the recursion limit.
        """
        current = self._entry
        state = input
        steps = 0

        while True:
            slot = self._slots[current]
            fn = await self._load(slot)
            output, outcome = await settle(fn(state, env))
            steps += 1

            if outcome not in slot.on:
                raise RuntimeError(f"node '{current}' returned undeclared outcome '{outcome}'")
            target = slot.on[outcome]
            if target is None:
                return Exit(state=output, last_node=current, outcome=str(outcome), steps=steps)
            state = output
            current = target
