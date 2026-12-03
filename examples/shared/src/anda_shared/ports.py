"""Effect ports: how nodes talk to the outside world."""

from __future__ import annotations

from typing import Protocol

__all__ = ["Chance", "Clock", "Console", "TickEnv"]


class Console(Protocol):
    def write(self, text: str) -> None:
        """Write text as-is (no newline)."""
        ...

    def write_line(self, text: str) -> None:
        """Write text followed by a newline."""
        ...

    async def read_line(self) -> str:
        """Read one line, including its newline. Returns an empty string at end of input."""
        ...


class Clock(Protocol):
    async def sleep(self, seconds: float) -> None:
        """Sleep for the given duration."""
        ...


class Chance(Protocol):
    def roll(self, probability: float) -> bool:
        """Return ``True`` with the given probability (0.0 <= probability <= 1.0)."""
        ...


class TickEnv(Console, Clock, Chance, Protocol):
    """Everything the tick node needs."""
