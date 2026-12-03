"""The real world."""

from __future__ import annotations

import asyncio
import random
import sys

__all__ = ["SystemEnv"]


class SystemEnv:
    """stdin, stdout, the event-loop clock and ``random``. Implements ``Console``, ``Clock``
    and ``Chance``."""

    def write(self, text: str) -> None:
        sys.stdout.write(text)
        sys.stdout.flush()

    def write_line(self, text: str) -> None:
        self.write(text + "\n")

    async def read_line(self) -> str:
        # Blocking read off the event loop; "" at end of input.
        return await asyncio.to_thread(sys.stdin.readline)

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(seconds)

    def roll(self, probability: float) -> bool:
        return random.random() < probability
