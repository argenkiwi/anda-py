"""Plain-data description of a graph's declared topology, and structural validation."""

from __future__ import annotations

from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal

__all__ = ["Description", "NodeDescription", "Problem", "validate"]


@dataclass(frozen=True, slots=True)
class NodeDescription:
    name: str
    on: Mapping[str, str | None]
    """Outcome -> target node name, or ``None`` for END."""


@dataclass(frozen=True, slots=True)
class Description:
    """Declared topology. ``None`` targets mean END. Nodes are in declaration order."""

    entry: str
    nodes: tuple[NodeDescription, ...]

    def to_dict(self) -> dict[str, Any]:
        """JSON-friendly form."""
        return {
            "entry": self.entry,
            "nodes": [{"name": n.name, "on": dict(n.on)} for n in self.nodes],
        }


@dataclass(frozen=True, slots=True)
class Problem:
    """A structural problem found by :func:`validate`."""

    kind: Literal["unreachable", "noPathToEnd"]
    node: str


def _reach(starts: list[str], edges: dict[str, list[str]]) -> set[str]:
    seen = set(starts)
    queue = deque(starts)
    while queue:
        for nxt in edges.get(queue.popleft(), []):
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return seen


def validate(description: Description) -> list[Problem]:
    """Check a description structurally.

    Returns problems ordered by node declaration order (``unreachable`` before
    ``noPathToEnd`` for the same node); empty when valid. Pure and deterministic.
    """
    forward: dict[str, list[str]] = {n.name: [] for n in description.nodes}
    backward: dict[str, list[str]] = {n.name: [] for n in description.nodes}
    enders: list[str] = []
    for n in description.nodes:
        ends = False
        for target in n.on.values():
            if target is None:
                ends = True
            elif target in forward:
                forward[n.name].append(target)
                backward[target].append(n.name)
        if ends:
            enders.append(n.name)

    reachable = _reach([description.entry], forward)
    can_end = _reach(enders, backward)

    problems: list[Problem] = []
    for n in description.nodes:
        if n.name not in reachable:
            problems.append(Problem("unreachable", n.name))
        if n.name not in can_end:
            problems.append(Problem("noPathToEnd", n.name))
    return problems
