"""Bump the version in the given pyproject.toml files according to a semver level.

Usage: python scripts/bump.py <patch|minor|major> <source pyproject.toml> [more pyproject.toml...]

The first file is the source of truth; every file is rewritten with the new version and
prints nothing but the new version on stdout. Only the `version` key of the `[project]`
table is touched, so the rest of each file keeps its formatting.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

_VERSION = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
_PROJECT_VERSION = re.compile(r'(\[project\][^\[]*?^version\s*=\s*")([^"]*)(")', re.M | re.S)


def bump(version: str, level: str) -> str:
    m = _VERSION.fullmatch(version)
    if not m:
        raise ValueError(f"Invalid version: {version}")
    major, minor, patch = (int(g) for g in m.groups())
    match level:
        case "major":
            return f"{major + 1}.0.0"
        case "minor":
            return f"{major}.{minor + 1}.0"
        case "patch":
            return f"{major}.{minor}.{patch + 1}"
        case _:
            raise ValueError(f"Invalid level: {level}")


def read_version(text: str) -> str:
    m = _PROJECT_VERSION.search(text)
    if not m:
        raise ValueError("No [project] version found")
    return m.group(2)


def set_version(text: str, version: str) -> str:
    new, count = _PROJECT_VERSION.subn(lambda m: f"{m.group(1)}{version}{m.group(3)}", text, 1)
    if count != 1:
        raise ValueError("No [project] version found")
    return new


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("Usage: bump.py <patch|minor|major> <pyproject.toml> [more...]", file=sys.stderr)
        return 1
    level, source, *others = argv
    nxt = bump(read_version(Path(source).read_text()), level)
    for file in (source, *others):
        path = Path(file)
        path.write_text(set_version(path.read_text(), nxt))
    print(nxt)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
