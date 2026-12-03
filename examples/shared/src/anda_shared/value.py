"""State capability: the program state has one integer value shared nodes read and update."""

from __future__ import annotations

from typing import Final, Protocol

__all__ = ["MAX_VALUE", "MIN_VALUE", "Value"]

MAX_VALUE: Final = 2**63 - 1
"""Largest value a node may produce. Python ints are unbounded; the specs are not (i64)."""
MIN_VALUE: Final = -(2**63)


class Value(Protocol):
    """Shared nodes are generic over ``S: Value`` rather than one concrete state type, so each
    graph can keep extra state of its own (e.g. the doubler's ``original``)."""

    @property
    def value(self) -> int: ...

    @value.setter
    def value(self, v: int) -> None: ...
