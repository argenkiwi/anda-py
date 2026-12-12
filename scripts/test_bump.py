from __future__ import annotations

from pathlib import Path

import pytest
from bump import bump, main, read_version, set_version

PYPROJECT = """[project]
name = "x"
version = "1.2.3"
dependencies = ["y"]

[tool.ruff]
target-version = "py312"
"""


@pytest.mark.parametrize(
    ("version", "level", "expected"),
    [
        ("1.2.3", "patch", "1.2.4"),
        ("1.2.3", "minor", "1.3.0"),
        ("1.2.3", "major", "2.0.0"),
        ("0.1.0", "major", "1.0.0"),
    ],
)
def test_bump(version: str, level: str, expected: str) -> None:
    assert bump(version, level) == expected


@pytest.mark.parametrize("version", ["1.2", "1.2.3-beta.1", "1.2.3.4", ""])
def test_rejects_bad_version(version: str) -> None:
    with pytest.raises(ValueError, match="Invalid version"):
        bump(version, "patch")


def test_rejects_bad_level() -> None:
    with pytest.raises(ValueError, match="Invalid level"):
        bump("1.2.3", "huge")


def test_set_version_only_touches_the_project_version() -> None:
    text = PYPROJECT + 'other = { version = "9.9.9" }\n'
    out = set_version(text, "2.0.0")
    assert read_version(out) == "2.0.0"
    assert out == text.replace('version = "1.2.3"', 'version = "2.0.0"')


def test_missing_project_version_is_an_error() -> None:
    with pytest.raises(ValueError, match="No \\[project\\] version"):
        read_version('[tool.x]\nversion = "1.0.0"\n')


def test_main_rewrites_every_file_from_the_first(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    a, b = tmp_path / "a.toml", tmp_path / "b.toml"
    a.write_text(PYPROJECT)
    b.write_text(PYPROJECT.replace("1.2.3", "0.0.1"))
    assert main(["minor", str(a), str(b)]) == 0
    assert capsys.readouterr().out == "1.3.0\n"
    assert read_version(a.read_text()) == read_version(b.read_text()) == "1.3.0"


def test_main_usage_error() -> None:
    assert main(["patch"]) == 1
