"""Entrypoint only: build the environment, run the graph."""

from __future__ import annotations

import asyncio

from anda_shared import SystemEnv

from .graph import countdown_graph
from .state import State


async def main() -> None:
    await countdown_graph().run(State(), SystemEnv())


def run() -> None:
    asyncio.run(main())
