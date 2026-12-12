from __future__ import annotations

from anda_doubler.graph import doubler_graph


def test_doubler_graph_is_structurally_valid() -> None:
    assert doubler_graph().validate() == []
