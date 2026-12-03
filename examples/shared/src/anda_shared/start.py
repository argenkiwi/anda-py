"""Shared start node: prompts for the starting number."""

from __future__ import annotations

import re
from enum import StrEnum
from typing import Final

from anda import NodeFn

from .ports import Console
from .value import MAX_VALUE, MIN_VALUE, Value

__all__ = ["DEFAULT_START", "StartOutcome", "start_node"]

DEFAULT_START: Final = 0
"""Starting value used when the user enters nothing."""


class StartOutcome(StrEnum):
    EMPTY = "Empty"
    VALID = "Valid"
    INVALID = "Invalid"
    IO_ERROR = "IoError"


def start_node[S: Value]() -> NodeFn[S, Console, StartOutcome]:
    """Prompt for the starting number."""

    async def run(state: S, console: Console) -> tuple[S, StartOutcome]:
        console.write(f"Enter a starting number [{DEFAULT_START}]: ")

        try:
            line = await console.read_line()
        except Exception as e:
            console.write_line(f"Failed to read input: {e}")
            return state, StartOutcome.IO_ERROR

        text = line.strip()
        if text == "":
            state.value = DEFAULT_START
            return state, StartOutcome.EMPTY

        # int() alone would also accept "1_0" and non-ASCII digits.
        if re.fullmatch(r"[+-]?[0-9]+", text) and MIN_VALUE <= (n := int(text)) <= MAX_VALUE:
            state.value = n
            return state, StartOutcome.VALID

        console.write_line(f"'{text}' is not a valid number, please try again.")
        return state, StartOutcome.INVALID

    return run
