"""Markdown, HTML and text views of architecture and impact (R14-B slice B6).

تست‌های نمایش معماری و تحلیل اثر در قالب‌های خواندنی.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from sarand.cli import main
from sarand.core.impact_views import VIEW_ROWS, Table

_PROJECT = {
    "lib.py": "def used():\n    return 1\n",
    "app.py": "from lib import used\n\n\ndef run():\n    return used()\n",
    "tests/test_app.py": (
        "from app import run\n\n\ndef test_run():\n    assert run()\n"
    ),
}


def _render(tmp_path: Path, fmt: str, *extra: str) -> str:
    project = tmp_path / "project"
    for name, text in _PROJECT.items():
        path = project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    out = tmp_path / "out"
    arguments = ["--project", str(project), "--skip-tests", "--skip-audit"]
    arguments += ["--format", fmt, "-d", str(out), "-o", "r", *extra]
    assert main(arguments) == 0
    return (out / "r").read_text(encoding="utf-8")


_ASKED = ("--architecture", "--impact", "lib:used")


@pytest.mark.parametrize(
    ("fmt", "expected"),
    [
        ("markdown", "## Change impact"),
        ("html", "<h2>Change impact</h2>"),
        ("text", "Impact: "),
    ],
)
def test_every_readable_format_shows_the_impact(
    tmp_path: Path, fmt: str, expected: str
) -> None:
    report = _render(tmp_path, fmt, *_ASKED)
    assert expected in report
    assert "not coverage" in report


def test_markdown_lists_the_dependents_and_the_tests(tmp_path: Path) -> None:
    report = _render(tmp_path, "markdown", *_ASKED)
    assert "## Architecture" in report
    assert "### Dependents" in report
    assert "| app:run |" in report
    assert "| tests/test_app.py | strong |" in report


@pytest.mark.parametrize("fmt", ["markdown", "html", "text"])
def test_without_the_options_no_section_is_added(tmp_path: Path, fmt: str) -> None:
    report = _render(tmp_path, fmt, "--structure")
    assert "Change impact" not in report
    assert "Most depended on modules" not in report


def test_a_cut_list_says_how_much_it_left_out() -> None:
    table = Table("t", ("a",), [("x",)] * VIEW_ROWS, VIEW_ROWS + 3)
    assert table.omitted.startswith("3 more not shown")
