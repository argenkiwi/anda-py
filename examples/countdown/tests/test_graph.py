from __future__ import annotations

from anda_countdown.graph import countdown_graph


def test_countdown_graph_is_structurally_valid() -> None:
    assert countdown_graph().validate() == []
