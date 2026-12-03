from __future__ import annotations

from dataclasses import dataclass


@dataclass
class State:
    """Shared state passed through every node of the counter program."""

    count: int = 0

    @property
    def value(self) -> int:
        return self.count

    @value.setter
    def value(self, v: int) -> None:
        self.count = v
