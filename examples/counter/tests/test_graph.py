from __future__ import annotations

from anda_counter.graph import counter_graph


def test_counter_graph_is_structurally_valid() -> None:
    assert counter_graph().validate() == []
