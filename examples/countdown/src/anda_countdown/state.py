from __future__ import annotations

from dataclasses import dataclass


@dataclass
class State:
    """Shared state passed through every node of the countdown program."""

    remaining: int = 0

    @property
    def value(self) -> int:
        return self.remaining

    @value.setter
    def value(self, v: int) -> None:
        self.remaining = v
