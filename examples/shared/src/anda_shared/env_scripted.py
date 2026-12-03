"""Deterministic environment for tests."""

from __future__ import annotations

import re

__all__ = ["ScriptedEnv"]


class ScriptedEnv:
    """Input lines and dice rolls are scripted up front, output is captured and sleeping
    is instant. Implements ``Console``, ``Clock`` and ``Chance``."""

    def __init__(self, input: str = "", rolls: list[bool] | None = None) -> None:
        # Like Rust's split_inclusive('\n'): lines keep their trailing newline.
        self._input = re.findall(r"[^\n]*\n|[^\n]+", input)
        self._rolls = list(rolls or [])
        self.output = ""
        self.slept = 0.0
        """Total seconds requested to sleep."""

    def lines(self) -> list[str]:
        """Captured output as lines, without the trailing empty one."""
        return self.output.removesuffix("\n").split("\n") if self.output else []

    def write(self, text: str) -> None:
        self.output += text

    def write_line(self, text: str) -> None:
        self.output += text + "\n"

    async def read_line(self) -> str:
        return self._input.pop(0) if self._input else ""

    async def sleep(self, seconds: float) -> None:
        self.slept += seconds

    def roll(self, probability: float) -> bool:
        if not self._rolls:
            raise RuntimeError("ScriptedEnv ran out of rolls")
        return self._rolls.pop(0)
