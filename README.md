# anda-py

> Programs as graphs: atomic nodes connected declaratively by their outcomes.

A Python port of [anda](https://github.com/argenkiwi/anda) (and of the TypeScript port in `ts/anda`), built on `asyncio` and fully typed (pyright strict).

- A **Node** is an atomic unit of domain logic: it takes a state and an environment and returns the state plus an *outcome*. Nodes may be sync or async.
- Each node family declares its outcomes as a `StrEnum` (e.g. `TickOutcome.CONTINUE`).
- `Graph(entry, nodes)` declares the whole graph as one dict of named nodes. `node(loader, on, outcomes=...)` lists where *every* outcome leads (another node's name, or `END`). Missing outcomes, unknown outcomes and unknown targets raise `BuildError` when the graph is built; pyright additionally checks the `on` keys against the loader's outcome type.
- Nodes are created lazily by a loader (`lambda: tick_node(...)`) the first time they are reached, and once per graph.
- A program ends when a node produces an outcome routed to `END`. All nodes in a graph share one state type `S` and one environment type `E`.
- A run can be checkpointed between nodes and resumed later, even on a new `Graph` instance (see [Stepping and resuming](#stepping-and-resuming)).

## Example

```python
import asyncio
from enum import StrEnum

from anda import END, Graph, NodeFn, node


class Inc(StrEnum):
    AGAIN = "Again"
    DONE = "Done"


def inc() -> NodeFn[int, None, Inc]:
    def run(n: int, _env: None) -> tuple[int, Inc]:
        n += 1
        return n, Inc.AGAIN if n < 3 else Inc.DONE

    return run


g = Graph[int, None](
    "inc",
    {"inc": node(inc, {Inc.AGAIN: "inc", Inc.DONE: END}, outcomes=Inc)},
)

exit_ = asyncio.run(g.run(0, None))
print(exit_.state)  # 3
print(exit_.outcome)  # "Done"
```

Call a node directly (e.g. in a test) with `await settle(fn(state, env))`, which awaits the result only if needed.

## Stepping and resuming

`run()` goes from the entry to `END` in one go. To survive interruptions (a crash, a deploy, a time budget), drive the graph a node at a time with a **cursor**: the next node to run, its input state, and how many steps have run so far.

- `cursor(input)` creates a `Cursor(node, state, steps)` at the entry node.
- `step(cursor, env)` runs one node and returns `Next(cursor, last_node, outcome)` or `Done(exit)`.
- `resume(cursor, env, ...)` steps until `END`, or until it pauses cleanly and returns `Paused(cursor)`.

`resume` pauses before the next node when any of these keyword arguments asks it to:

| Argument    | Pauses when                                                                          |
| ----------- | ------------------------------------------------------------------------------------ |
| `stop`      | the `asyncio.Event` is set (a node already running still finishes)                   |
| `max_steps` | this call has run that many nodes (non-negative integer, default `None` = no limit)  |
| `on_step`   | the hook returns `False`; it runs after every node (sync or async), so use it to save the cursor |

```python
g = countdown_graph()
saved = storage.get("cursor")  # a dict, or None on the first run
cursor = Cursor(**saved) if saved else g.cursor(State(5))


async def checkpoint(res: StepResult[State]) -> None:
    if isinstance(res, Done):
        storage.delete("cursor")
    else:
        storage.put("cursor", asdict(res.cursor))


res = await g.resume(cursor, env, max_steps=100, on_step=checkpoint)
if isinstance(res, Paused):
    schedule_continuation()  # picks up from the saved cursor
```

Checkpoints happen only between completed nodes, so a crash mid-node replays that node from its saved cursor: each node runs at least once, not exactly once. If a node fails to load, calling `step` or `resume` again retries the load. A stored cursor that names an unknown node, or has an invalid `steps` count, raises `ValueError`; so does an invalid `max_steps`.

> [!IMPORTANT]
> Nodes that a run may replay should have idempotent side effects. This includes the case where `on_step` raises: `resume` raises too even though the node ran, and recovery replays it from the previous cursor.

> [!WARNING]
> A cursor is serialisable only if `S` is plain data. JSON drops class types, methods and properties, so rebuild class-based state (e.g. `State(**data)`) before passing a stored cursor to `step` or `resume`.

## Visualising a graph

A graph can describe itself as a Mermaid flowchart. It uses only the declared topology, so no node is loaded or run:

```python
print(countdown_graph().to_mermaid(direction="LR"))
```

Paste the output into a ```` ```mermaid ```` block (GitHub renders it) or <https://mermaid.live>.

## Describing and validating a graph

`describe()` returns the declared topology as plain data (the same data `to_mermaid` renders; `.to_dict()` gives a JSON-friendly form), again without loading any node. `validate()` checks it structurally and returns a list of `Problem`s, empty when valid:

```python
g = countdown_graph()
g.describe().to_dict()  # {"entry": "start", "nodes": [{"name": "start", "on": {"Empty": "step", ...}}, ...]}
g.validate()  # [] or e.g. [Problem(kind="unreachable", node="orphan")]
```

- `unreachable`: no path from the entry reaches the node.
- `noPathToEnd`: no path from the node reaches `END` (including cycles with no exit).

Problems are ordered by node declaration order. The standalone `validate(description)` is also exported.

## Differences from the TypeScript port

- Outcome exhaustiveness is checked at graph-build time (`BuildError`), not by the compiler.
- Delays are in seconds; values are bounded by `MAX_VALUE = 2**63 - 1` (the original Rust `i64`) rather than `Number.MAX_SAFE_INTEGER`, since Python ints are unbounded.
- Cooperative pausing uses an `asyncio.Event` (`stop`) rather than an `AbortSignal`, and `max_steps=None` rather than `Infinity` means no limit. `step` and `resume` return small dataclasses (`Next`, `Done`, `Paused`) instead of `{done: ...}` objects, so callers can `match` or `isinstance` on them.
- No module-shaped loaders; a loader is any callable returning a node (or an awaitable of one).

## Structure

- `packages/anda`: core library (`Graph`, `node`, `END`, `settle`, `Node`, `NodeFn`, `Exit`, `Cursor`, `Next`, `Paused`, `Done`, `StepResult`, `ResumeResult`, `OnStep`, `BuildError`, `Description`, `validate`, `to_mermaid`).
- `examples/shared`: shared ports (`Console`, `Clock`, `Chance`), environments (`SystemEnv`, `ScriptedEnv`), reusable nodes (`start_node`, `tick_node`), and the `Value` state capability.
- `examples/counter`, `examples/countdown`, `examples/doubler`: example programs.

Every program follows the same layout, so the graph can be read, tested and described without running anything:

```
examples/<program>/
├── SPECS.md                  # what the program does, node by node
├── pyproject.toml
├── src/anda_<program>/
│   ├── graph.py              # topology: Graph(...), tuning constants (no I/O, no process wiring)
│   ├── state.py              # shared state type
│   ├── nodes/                # one module per program-specific node (factory returning a NodeFn)
│   ├── main.py               # entrypoint only: build the environment, run the graph
│   └── __init__.py           # public surface (graph, constants, state)
└── tests/                    # node tests, graph runs with ScriptedEnv, and graph validation
```

## Running & testing

```bash
uv sync
uv run pytest                 # unit tests
uv run pyright                # type check (strict)
uv run ruff check . && uv run ruff format --check .

uv run anda-counter           # or: uv run python -m anda_counter
uv run anda-countdown
uv run anda-doubler
```

## Releases

Every pull request into `main` must carry exactly one label declaring its semver impact:

| Label | Effect on merge |
| --- | --- |
| `semver:patch` | `x.y.Z+1`, new release |
| `semver:minor` | `x.Y+1.0`, new release |
| `semver:major` | `X+1.0.0`, new release |
| `semver:none` | no version change, no release (docs, CI, tests) |

On merge, a workflow runs the tests, bumps the version in `pyproject.toml` and `packages/anda/pyproject.toml` (`scripts/bump.py`), refreshes `uv.lock`, commits, tags `vX.Y.Z` and creates a GitHub Release with generated notes.
