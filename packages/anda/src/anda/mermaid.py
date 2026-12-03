"""Render a graph description as a Mermaid flowchart."""

from __future__ import annotations

import re
from typing import Literal

from .describe import Description

__all__ = ["to_mermaid"]


def _quote(text: str) -> str:
    return '"' + text.replace('"', "#quot;") + '"'


def to_mermaid(
    topology: Description,
    *,
    direction: Literal["TD", "LR"] = "TD",
    title: str | None = None,
) -> str:
    """Render a topology as a Mermaid flowchart.

    Pure and deterministic: node order is declaration order, edge order is outcome
    declaration order.
    """
    # Always prefixed so names like "end" or "graph" never clash with Mermaid keywords.
    ids: dict[str, str] = {}
    used = {"__start", "__end"}
    for n in topology.nodes:
        base = "n_" + re.sub(r"[^A-Za-z0-9_]", "_", n.name)
        ident, i = base, 2
        while ident in used:
            ident = f"{base}_{i}"
            i += 1
        used.add(ident)
        ids[n.name] = ident

    lines: list[str] = []
    if title is not None:
        lines += ["---", f"title: {_quote(title)}", "---"]
    lines.append(f"flowchart {direction}")
    lines.append(f"  __start(( )) --> {ids[topology.entry]}")
    lines += [f"  {ident}[{_quote(name)}]" for name, ident in ids.items()]

    reaches_end = False
    for n in topology.nodes:
        # Group outcomes by target, in order of first appearance of each target.
        groups: dict[str | None, list[str]] = {}
        for outcome, target in n.on.items():
            groups.setdefault(target, []).append(outcome)
        for target, labels in groups.items():
            if target is None:
                reaches_end = True
            dest = "__end" if target is None else ids[target]
            lines.append(f"  {ids[n.name]} -->|{_quote(' / '.join(labels))}| {dest}")
    if reaches_end:
        lines.append(f"  __end((({_quote('END')})))")
    return "\n".join(lines) + "\n"
