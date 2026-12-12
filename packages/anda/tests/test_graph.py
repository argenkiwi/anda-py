from __future__ import annotations

import asyncio
import json
from enum import StrEnum
from typing import Any

import pytest
from anda import (
    END,
    BuildError,
    Cursor,
    Graph,
    Next,
    Node,
    NodeFn,
    NodeResult,
    Paused,
    StepResult,
    node,
)
from anda import Done as StepDone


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


def abc_graph(*, crash_on_b: bool = False) -> Graph[list[str], None]:
    def b_node() -> NodeFn[list[str], None, Done]:
        def run(trace: list[str], _env: None) -> tuple[list[str], Done]:
            if crash_on_b:
                raise RuntimeError("process killed")
            return [*trace, "b"], Done.DONE

        return run

    return Graph(
        "a",
        {
            "a": node(lambda: tag_node("a"), {Done.DONE: "b"}, outcomes=Done),
            "b": node(b_node, {Done.DONE: "c"}, outcomes=Done),
            "c": node(lambda: tag_node("c"), {Done.DONE: END}, outcomes=Done),
        },
    )


def count_graph(target: int) -> Graph[int, None]:
    return Graph(
        "count",
        {
            "count": node(
                lambda: count_to_node(target),
                {Loop.AGAIN: "count", Loop.FINISHED: END},
                outcomes=Loop,
            )
        },
    )


class TestRecovery:
    async def test_cursor_and_step_advance_one_node_at_a_time(self) -> None:
        g = abc_graph()
        c0 = g.cursor([])
        assert c0 == Cursor("a", [], 0)

        s1 = await g.step(c0, None)
        assert s1 == Next(Cursor("b", ["a"], 1), "a", "Done")
        assert isinstance(s1, Next)

        s2 = await g.step(s1.cursor, None)
        assert s2 == Next(Cursor("c", ["a", "b"], 2), "b", "Done")
        assert isinstance(s2, Next)

        s3 = await g.step(s2.cursor, None)
        assert isinstance(s3, StepDone)
        assert (s3.exit.state, s3.exit.last_node, s3.exit.outcome, s3.exit.steps) == (
            ["a", "b", "c"],
            "c",
            "Done",
            3,
        )

    async def test_recovers_from_a_json_checkpoint_after_a_mid_node_crash(self) -> None:
        stored: str | None = None

        def save(res: StepResult[list[str]]) -> None:
            nonlocal stored
            stored = None if isinstance(res, StepDone) else json.dumps(vars_of(res.cursor))

        g1 = abc_graph(crash_on_b=True)
        with pytest.raises(RuntimeError, match="process killed"):
            await g1.resume(g1.cursor([]), None, on_step=save)

        # The failed node did not checkpoint: the cursor still points at 'b', after 'a'.
        assert stored is not None
        recovered = Cursor(**json.loads(stored))
        assert recovered == Cursor("b", ["a"], 1)

        # A new process rebuilds the graph and resumes from the stored cursor.
        seen: list[StepResult[list[str]]] = []

        def record(res: StepResult[list[str]]) -> None:
            seen.append(res)
            save(res)

        final = await abc_graph().resume(recovered, None, on_step=record)
        assert isinstance(final, StepDone)
        assert final.exit.state == ["a", "b", "c"]
        assert final.exit.steps == 3
        assert stored is None
        assert [r.exit.last_node if isinstance(r, StepDone) else r.last_node for r in seen] == [
            "b",
            "c",
        ]

    async def test_resume_pauses_when_stop_is_already_set(self) -> None:
        g = count_graph(1)
        stop = asyncio.Event()
        stop.set()
        start = g.cursor(10)
        assert await g.resume(start, None, stop=stop) == Paused(start)

    async def test_resume_commits_a_node_that_sets_stop_then_pauses(self) -> None:
        stop = asyncio.Event()

        def a_node() -> NodeFn[int, None, Done]:
            def run(n: int, _env: None) -> tuple[int, Done]:
                stop.set()
                return n + 1, Done.DONE

            return run

        g = Graph[int, None](
            "a",
            {
                "a": node(a_node, {Done.DONE: "b"}, outcomes=Done),
                "b": node(
                    lambda: lambda n, _env: (n + 10, Done.DONE),
                    {Done.DONE: END},
                    outcomes=Done,
                ),
            },
        )
        checkpoints: list[Cursor[int]] = []

        def record(res: StepResult[int]) -> None:
            if isinstance(res, Next):
                checkpoints.append(res.cursor)

        paused = await g.resume(g.cursor(0), None, stop=stop, on_step=record)
        assert paused == Paused(Cursor("b", 1, 1))
        assert checkpoints == [Cursor("b", 1, 1)]
        assert isinstance(paused, Paused)

        resumed = await g.resume(paused.cursor, None)
        assert isinstance(resumed, StepDone)
        assert (resumed.exit.state, resumed.exit.steps) == (11, 2)

    async def test_resume_returns_done_even_if_stopped_in_the_final_node(self) -> None:
        stop = asyncio.Event()

        def last() -> NodeFn[int, None, Done]:
            def run(n: int, _env: None) -> tuple[int, Done]:
                stop.set()
                return n + 1, Done.DONE

            return run

        g = Graph[int, None]("last", {"last": node(last, {Done.DONE: END}, outcomes=Done)})
        observed: list[StepResult[int]] = []

        def record(res: StepResult[int]) -> bool:
            observed.append(res)
            return False

        res = await g.resume(g.cursor(5), None, stop=stop, on_step=record)
        assert isinstance(res, StepDone)
        assert res.exit.state == 6
        assert len(observed) == 1
        assert isinstance(observed[0], StepDone)

    async def test_resume_respects_max_steps_and_on_step_returning_false(self) -> None:
        g = count_graph(5)

        assert await g.resume(g.cursor(0), None, max_steps=0) == Paused(Cursor("count", 0, 0))

        part1 = await g.resume(g.cursor(0), None, max_steps=2)
        assert part1 == Paused(Cursor("count", 2, 2))
        assert isinstance(part1, Paused)

        # Pause via an async hook returning False after one more step.
        events: list[str] = []

        async def pause(res: StepResult[int]) -> bool:
            await asyncio.sleep(0)
            assert isinstance(res, Next)
            events.append(f"step:{res.cursor.steps}")
            return False

        part2 = await g.resume(part1.cursor, None, on_step=pause)
        assert events == ["step:3"]
        assert part2 == Paused(Cursor("count", 3, 3))
        assert isinstance(part2, Paused)

        part3 = await g.resume(part2.cursor, None)
        assert isinstance(part3, StepDone)
        assert (part3.exit.state, part3.exit.outcome, part3.exit.steps) == (5, "Finished", 5)

    async def test_step_and_resume_reject_unknown_cursor_nodes(self) -> None:
        g = count_graph(1)
        stale = Cursor("removed", 0, 1)
        with pytest.raises(ValueError, match="unknown node 'removed'"):
            await g.step(stale, None)
        with pytest.raises(ValueError, match="unknown node 'removed'"):
            await g.resume(stale, None, max_steps=0)

    async def test_a_failed_load_is_retried_on_the_next_step(self) -> None:
        attempts = 0

        async def flaky() -> NodeFn[int, None, Loop]:
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise ImportError("import failed")
            return count_to_node(1)

        g = Graph[int, None](
            "a", {"a": node(flaky, {Loop.AGAIN: "a", Loop.FINISHED: END}, outcomes=Loop)}
        )
        with pytest.raises(ImportError, match="import failed"):
            await g.resume(g.cursor(0), None)
        res = await g.resume(g.cursor(0), None)
        assert isinstance(res, StepDone)
        assert (res.exit.state, res.exit.steps) == (1, 1)
        assert attempts == 2

    @pytest.mark.parametrize("max_steps", [-1, 1.5, True, "2"])
    async def test_resume_rejects_an_invalid_max_steps(self, max_steps: Any) -> None:
        g = count_graph(1)
        with pytest.raises(ValueError, match="max_steps"):
            await g.resume(g.cursor(0), None, max_steps=max_steps)

    @pytest.mark.parametrize("steps", [None, "1", -1, 1.5, True])
    async def test_step_and_resume_reject_cursors_with_invalid_steps(self, steps: Any) -> None:
        g = count_graph(1)
        bad = Cursor("count", 0, steps)
        with pytest.raises(ValueError, match="invalid cursor steps"):
            await g.step(bad, None)
        with pytest.raises(ValueError, match="invalid cursor steps"):
            await g.resume(bad, None)


def vars_of(cursor: Cursor[list[str]]) -> dict[str, Any]:
    return {"node": cursor.node, "state": cursor.state, "steps": cursor.steps}
