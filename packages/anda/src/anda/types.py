"""Core types: nodes, loaders, exits and build errors."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

__all__ = [
    "BuildError",
    "Exit",
    "Node",
    "NodeFn",
    "NodeLike",
    "NodeLoader",
    "NodeResult",
]

type NodeResult[S, O: str] = tuple[S, O] | Awaitable[tuple[S, O]]
"""What a node returns: the (possibly updated) state and an outcome, sync or awaitable."""


class Node[S, E, O: str](Protocol):
    """An atomic unit of domain logic.

    A node takes the program state and returns the (possibly updated) state together
    with one of its outcomes. The graph uses the outcome to decide which node runs next.
    `E` is the environment through which the node performs side effects.
    """

    def run(self, state: S, env: E) -> NodeResult[S, O]: ...


type NodeFn[S, E, O: str] = Callable[[S, E], NodeResult[S, O]]
"""Functional representation of a :class:`Node`."""

type NodeLike[S, E, O: str] = Node[S, E, O] | NodeFn[S, E, O]
"""Anything a loader may produce: a node object or a node function."""

type NodeLoader[S, E, O: str] = Callable[[], NodeLike[S, E, O] | Awaitable[NodeLike[S, E, O]]]
"""Creates (or imports) a node. Called at most once per graph, on first use."""


@dataclass(frozen=True, slots=True)
class Exit[S]:
    """How a program ended."""

    state: S
    """Output of the last node that ran."""
    last_node: str
    """Name of the last node that ran."""
    outcome: str
    """The outcome (routed to ``END``) that ended the program."""
    steps: int
    """How many node executions happened."""


class BuildError(Exception):
    """Raised when graph building fails."""

    @classmethod
    def unknown_entry(cls, name: str) -> BuildError:
        return cls(f"graph entry '{name}' is not a declared node")

    @classmethod
    def unknown_target(cls, source: str, outcome: str, target: str) -> BuildError:
        return cls(f"outcome '{outcome}' of node '{source}' targets undeclared node '{target}'")

    @classmethod
    def outcome_mismatch(
        cls, outcomes: type[StrEnum], missing: list[str], extra: list[str]
    ) -> BuildError:
        parts: list[str] = []
        if missing:
            parts.append("unrouted outcomes " + ", ".join(f"'{o}'" for o in missing))
        if extra:
            parts.append("unknown outcomes " + ", ".join(f"'{o}'" for o in extra))
        return cls(f"edges do not match {outcomes.__name__}: " + "; ".join(parts))
