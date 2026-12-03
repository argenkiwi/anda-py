# anda-py

> Programs as graphs: atomic nodes connected declaratively by their outcomes.

A Python port of [anda](https://github.com/argenkiwi/anda) (and of the TypeScript port in `ts/anda`), built on `asyncio` and fully typed (pyright strict).

- A **Node** is an atomic unit of domain logic: it takes a state and an environment and returns the state plus an *outcome*. Nodes may be sync or async.
- Each node family declares its outcomes as a `StrEnum` (e.g. `TickOutcome.CONTINUE`).
- `Graph(entry, nodes)` declares the whole graph as one dict of named nodes. `node(loader, on, outcomes=...)` lists where *every* outcome leads (another node's name, or `END`). Missing outcomes, unknown outcomes and unknown targets raise `BuildError` when the graph is built; pyright additionally checks the `on` keys against the loader's outcome type.
- Nodes are created lazily by a loader (`lambda: tick_node(...)`) the first time they are reached, and once per graph.
- A program ends when a node produces an outcome routed to `END`. All nodes in a graph share one state type `S` and one environment type `E`.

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
print(exit_.state)    # 3
print(exit_.outcome)  # "Done"
```

Call a node directly (e.g. in a test) with `await settle(fn(state, env))`, which awaits the result only if needed.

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
g.validate()            # [] or e.g. [Problem(kind="unreachable", node="orphan")]
```

- `unreachable`: no path from the entry reaches the node.
- `noPathToEnd`: no path from the node reaches `END` (including cycles with no exit).

Problems are ordered by node declaration order. The standalone `validate(description)` is also exported.

## Differences from the TypeScript port

- Outcome exhaustiveness is checked at graph-build time (`BuildError`), not by the compiler.
- Delays are in seconds; values are bounded by `MAX_VALUE = 2**63 - 1` (the original Rust `i64`) rather than `Number.MAX_SAFE_INTEGER`, since Python ints are unbounded.
- No module-shaped loaders; a loader is any callable returning a node (or an awaitable of one).

## Structure

- `packages/anda`: core library (`Graph`, `node`, `END`, `settle`, `Node`, `NodeFn`, `Exit`, `BuildError`, `Description`, `validate`, `to_mermaid`).
- `examples/shared`: shared ports (`Console`, `Clock`, `Chance`), environments (`SystemEnv`, `ScriptedEnv`), reusable nodes (`start_node`, `tick_node`), and the `Value` state capability.
- `examples/counter`, `examples/countdown`, `examples/doubler`: example programs (`specs/*.md`).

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
