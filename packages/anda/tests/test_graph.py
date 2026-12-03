from __future__ import annotations

from enum import StrEnum
from typing import Any

import pytest
from anda import END, BuildError, Graph, Node, NodeFn, NodeResult, node


class Done(StrEnum):
    DONE = "Done"


class Parity(StrEnum):
    EVEN = "Even"
    ODD = "Odd"


class Loop(StrEnum):
    AGAIN = "Again"
    FINISHED = "Finished"


class Merge(StrEnum):
    EMPTY = "Empty"
    BAD = "Bad"
    VALID = "Valid"
    OTHER = "Other"
    RETRY = "Retry"


def tag_node(tag: str) -> NodeFn[list[str], None, Done]:
    return lambda trace, _env: ([*trace, tag], Done.DONE)


def check_parity_node() -> NodeFn[list[str], None, Parity]:
    return lambda trace, _env: (trace, Parity.EVEN if len(trace) % 2 == 0 else Parity.ODD)


def count_to_node(target: int) -> NodeFn[int, None, Loop]:
    def run(n: int, _env: None) -> tuple[int, Loop]:
        nxt = n + 1
        return nxt, Loop.AGAIN if nxt < target else Loop.FINISHED

    return run


# Deliberately a class: covers the object form of `Node`, which loaders still accept.
class LogNode:
    def __init__(self, tag: str) -> None:
        self.tag = tag

    def run(self, state: None, env: list[str]) -> tuple[None, Done]:
        env.append(self.tag)
        return None, Done.DONE


def _assert_is_node(_: Node[None, list[str], Done]) -> None: ...


_assert_is_node(LogNode("x"))


class TestCore:
    async def test_linear_graph_ends_at_end(self) -> None:
        g = Graph[list[str], None](
            "a",
            {
                "a": node(lambda: tag_node("a"), {Done.DONE: "b"}, outcomes=Done),
                "b": node(lambda: tag_node("b"), {Done.DONE: "c"}, outcomes=Done),
                "c": node(lambda: tag_node("c"), {Done.DONE: END}, outcomes=Done),
            },
        )
        exit_ = await g.run([], None)
        assert exit_.state == ["a", "b", "c"]
        assert exit_.last_node == "c"
        assert exit_.outcome == "Done"
        assert exit_.steps == 3

    async def test_self_loop_runs_until_end(self) -> None:
        g = Graph[int, None](
            "count",
            {
                "count": node(
                    lambda: count_to_node(1000),
                    {Loop.AGAIN: "count", Loop.FINISHED: END},
                    outcomes=Loop,
                )
            },
        )
        exit_ = await g.run(0, None)
        assert exit_.state == 1000
        assert exit_.steps == 1000
        assert exit_.outcome == "Finished"

    async def test_branching_follows_outcome(self) -> None:
        g = Graph[list[str], None](
            "check",
            {
                "check": node(
                    check_parity_node,
                    {Parity.EVEN: "even", Parity.ODD: "odd"},
                    outcomes=Parity,
                ),
                "even": node(lambda: tag_node("even"), {Done.DONE: END}, outcomes=Done),
                "odd": node(lambda: tag_node("odd"), {Done.DONE: END}, outcomes=Done),
            },
        )
        assert (await g.run([], None)).state == ["even"]
        assert (await g.run(["x"], None)).state == ["x", "odd"]

    async def test_environment_is_shared_across_nodes(self) -> None:
        g = Graph[None, list[str]](
            "a",
            {
                "a": node(lambda: LogNode("a"), {Done.DONE: "b"}, outcomes=Done),
                "b": node(lambda: LogNode("b"), {Done.DONE: END}, outcomes=Done),
            },
        )
        log: list[str] = []
        await g.run(None, log)
        assert log == ["a", "b"]

    async def test_supports_async_nodes_and_async_loaders(self) -> None:
        async def inc(n: int, _env: None) -> tuple[int, Loop]:
            return n + 1, Loop.FINISHED if n >= 2 else Loop.AGAIN

        async def load() -> NodeFn[int, None, Loop]:
            return inc

        g = Graph[int, None](
            "inc",
            {"inc": node(load, {Loop.AGAIN: "inc", Loop.FINISHED: END}, outcomes=Loop)},
        )
        exit_ = await g.run(0, None)
        assert exit_.state == 3
        assert exit_.steps == 3

    async def test_nodes_are_created_lazily_once_and_only_when_reached(self) -> None:
        created: list[str] = []

        def make(tag: str) -> Any:
            def load() -> NodeFn[list[str], None, Done]:
                created.append(tag)
                return tag_node(tag)

            return load

        g = Graph[list[str], None](
            "a",
            {
                "a": node(make("a"), {Done.DONE: "b"}, outcomes=Done),
                "b": node(make("b"), {Done.DONE: END}, outcomes=Done),
                "unused": node(make("unused"), {Done.DONE: END}, outcomes=Done),
            },
        )
        assert created == []
        await g.run([], None)
        await g.run([], None)
        assert created == ["a", "b"]

    async def test_undeclared_outcome_at_runtime_is_an_error(self) -> None:
        def liar() -> NodeFn[int, None, Done]:
            def run(n: int, _env: None) -> NodeResult[int, Done]:
                return n, "Nope"  # type: ignore[return-value]

            return run

        g = Graph[int, None]("x", {"x": node(liar, {Done.DONE: END}, outcomes=Done)})
        with pytest.raises(RuntimeError, match="undeclared outcome 'Nope'"):
            await g.run(0, None)


class TestBuildErrors:
    def test_unknown_target(self) -> None:
        with pytest.raises(BuildError, match="undeclared node 'ghost'"):
            Graph[list[str], None](
                "a", {"a": node(lambda: tag_node("a"), {Done.DONE: "ghost"}, outcomes=Done)}
            )

    def test_unknown_entry(self) -> None:
        with pytest.raises(BuildError, match="not a declared node"):
            Graph[list[str], None](
                "zzz", {"a": node(lambda: tag_node("a"), {Done.DONE: END}, outcomes=Done)}
            )

    def test_unrouted_outcome(self) -> None:
        with pytest.raises(BuildError, match="unrouted outcomes 'Odd'"):
            node(check_parity_node, {Parity.EVEN: END}, outcomes=Parity)

    def test_unknown_outcome(self) -> None:
        with pytest.raises(BuildError, match="unknown outcomes 'Bogus'"):
            node(
                lambda: tag_node("a"),
                {Done.DONE: END, "Bogus": END},  # type: ignore[dict-item]
                outcomes=Done,
            )


class TestToMermaid:
    def test_renders_topology_without_loading_nodes(self) -> None:
        loads = 0

        def load[O: StrEnum](fn: NodeFn[int, None, O]) -> Any:
            def inner() -> NodeFn[int, None, O]:
                nonlocal loads
                loads += 1
                return fn

            return inner

        class End(StrEnum):
            DONE = "Done"

        g = Graph[int, None](
            "count",
            {
                "count": node(
                    load(count_to_node(3)),
                    {Loop.AGAIN: "count", Loop.FINISHED: "end"},
                    outcomes=Loop,
                ),
                "end": node(load(lambda n, _e: (n, End.DONE)), {End.DONE: END}, outcomes=End),
            },
        )
        assert g.to_mermaid() == "\n".join(
            [
                "flowchart TD",
                "  __start(( )) --> n_count",
                '  n_count["count"]',
                '  n_end["end"]',
                '  n_count -->|"Again"| n_count',
                '  n_count -->|"Finished"| n_end',
                '  n_end -->|"Done"| __end',
                '  __end((("END")))',
                "",
            ]
        )
        assert loads == 0

    def test_escapes_names_disambiguates_ids_supports_options(self) -> None:
        g = Graph[list[str], None](
            "a-b",
            {
                "a-b": node(lambda: tag_node("x"), {Done.DONE: "a_b"}, outcomes=Done),
                "a_b": node(lambda: tag_node("y"), {Done.DONE: END}, outcomes=Done),
            },
        )
        out = g.to_mermaid(direction="LR", title='My "graph"')
        assert 'title: "My #quot;graph#quot;"' in out
        assert "flowchart LR" in out
        assert "n_a_b_2" in out

    def test_merges_outcomes_with_the_same_target_into_one_arrow(self) -> None:
        def start() -> NodeFn[list[str], None, Merge]:
            return lambda t, _e: (t, Merge.EMPTY)

        g = Graph[list[str], None](
            "start",
            {
                "start": node(
                    start,
                    {
                        Merge.EMPTY: "step",
                        Merge.BAD: END,
                        Merge.VALID: "step",
                        Merge.OTHER: END,
                        Merge.RETRY: "start",
                    },
                    outcomes=Merge,
                ),
                "step": node(lambda: tag_node("y"), {Done.DONE: END}, outcomes=Done),
            },
        )
        assert g.to_mermaid() == "\n".join(
            [
                "flowchart TD",
                "  __start(( )) --> n_start",
                '  n_start["start"]',
                '  n_step["step"]',
                '  n_start -->|"Empty / Valid"| n_step',
                '  n_start -->|"Bad / Other"| __end',
                '  n_start -->|"Retry"| n_start',
                '  n_step -->|"Done"| __end',
                '  __end((("END")))',
                "",
            ]
        )

    def test_omits_end_node_when_nothing_reaches_it(self) -> None:
        g = Graph[list[str], None](
            "a", {"a": node(lambda: tag_node("x"), {Done.DONE: "a"}, outcomes=Done)}
        )
        assert "__end" not in g.to_mermaid()


class TestDescribe:
    def test_returns_declared_topology_without_loading_nodes(self) -> None:
        def throwing() -> Any:
            raise AssertionError("loaded")

        class End(StrEnum):
            DONE = "Done"

        g = Graph[int, None](
            "count",
            {
                "count": node(throwing, {Loop.AGAIN: "count", Loop.FINISHED: "end"}, outcomes=Loop),
                "end": node(throwing, {End.DONE: END}, outcomes=End),
            },
        )
        assert g.describe().to_dict() == {
            "entry": "count",
            "nodes": [
                {"name": "count", "on": {"Again": "count", "Finished": "end"}},
                {"name": "end", "on": {"Done": None}},
            ],
        }

    def test_result_is_a_copy(self) -> None:
        g = Graph[list[str], None](
            "a", {"a": node(lambda: tag_node("x"), {Done.DONE: END}, outcomes=Done)}
        )
        g.describe().nodes[0].on["Done"] = "a"  # type: ignore[index]
        assert dict(g.describe().nodes[0].on) == {"Done": None}


class TestValidate:
    def test_valid_graph_has_no_problems(self) -> None:
        g = Graph[list[str], None](
            "a",
            {
                "a": node(check_parity_node, {Parity.EVEN: "b", Parity.ODD: END}, outcomes=Parity),
                "b": node(lambda: tag_node("x"), {Done.DONE: END}, outcomes=Done),
            },
        )
        assert g.validate() == []

    def test_reports_unreachable_nodes_in_declaration_order(self) -> None:
        g = Graph[list[str], None](
            "a",
            {
                "a": node(lambda: tag_node("x"), {Done.DONE: END}, outcomes=Done),
                "z": node(lambda: tag_node("y"), {Done.DONE: END}, outcomes=Done),
                "m": node(lambda: tag_node("y"), {Done.DONE: "z"}, outcomes=Done),
            },
        )
        assert [(p.kind, p.node) for p in g.validate()] == [
            ("unreachable", "z"),
            ("unreachable", "m"),
        ]

    def test_reports_nodes_with_no_path_to_end_including_exitless_cycles(self) -> None:
        g = Graph[list[str], None](
            "a",
            {
                "a": node(check_parity_node, {Parity.EVEN: "b", Parity.ODD: END}, outcomes=Parity),
                "b": node(lambda: tag_node("x"), {Done.DONE: "c"}, outcomes=Done),
                "c": node(lambda: tag_node("y"), {Done.DONE: "b"}, outcomes=Done),
                "self": node(lambda: tag_node("z"), {Done.DONE: "self"}, outcomes=Done),
            },
        )
        assert [(p.kind, p.node) for p in g.validate()] == [
            ("noPathToEnd", "b"),
            ("noPathToEnd", "c"),
            ("unreachable", "self"),
            ("noPathToEnd", "self"),
        ]
        assert g.validate() == g.validate()
