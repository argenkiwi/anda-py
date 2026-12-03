"""Type-level checks, verified by ``uv run pyright`` (never imported by pytest).

``reportUnnecessaryTypeIgnoreComment`` makes each ``pyright: ignore`` below fail the
check if pyright stops flagging that line.

Not caught statically (a loader's outcome type is covariant): missing outcomes, or an
``outcomes=`` class that differs from the loader's. ``node()`` raises ``BuildError`` for those.
"""

from enum import StrEnum

from anda import END, NodeFn, node


class A(StrEnum):
    X = "X"


class B(StrEnum):
    Y = "Y"


def a_node() -> NodeFn[int, None, A]:
    return lambda s, _e: (s, A.X)


node(a_node, {A.X: END}, outcomes=A)
node(a_node, {B.Y: END}, outcomes=A)  # pyright: ignore[reportArgumentType]
node(a_node, {A.X: 1}, outcomes=A)  # pyright: ignore[reportArgumentType]
