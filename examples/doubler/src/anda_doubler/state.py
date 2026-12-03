from __future__ import annotations

from dataclasses import dataclass


@dataclass
class State:
    """State of the doubler program. Shared nodes only see ``current`` (through ``Value``);
    ``original`` is doubler-only state."""

    original: int = 0
    current: int = 0

    @property
    def value(self) -> int:
        return self.current

    @value.setter
    def value(self, v: int) -> None:
        self.current = v
