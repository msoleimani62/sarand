"""The evaluation script of R14-B slice B7.

تست‌های اسکریپت ارزیابی.
"""

from __future__ import annotations

import ast
import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

_ROOT = Path(__file__).resolve().parents[1]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "r14b_eval", _ROOT / "scripts" / "r14b_eval.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


r14b_eval = _load()

_SOURCE = (
    "def one(x): return x\n\n\n"
    "@staticmethod\ndef two():\n    a = 1\n    return a\n\n\n"
    "def three():\n    return 3\n"
)


@pytest.mark.parametrize(("line", "name"), [(1, "one"), (4, "two"), (5, "two")])
def test_only_the_body_of_the_chosen_function_is_broken(line: int, name: str) -> None:
    broken = r14b_eval.break_function(_SOURCE, line)
    functions = {
        node.name: ast.unparse(node.body[0])
        for node in ast.parse(broken).body
        if isinstance(node, ast.FunctionDef)
    }
    assert functions[name].startswith("raise RuntimeError")
    assert functions["three"] == "return 3"


def test_a_line_without_a_function_is_refused() -> None:
    with pytest.raises(ValueError, match="no function"):
        r14b_eval.break_function(_SOURCE, 2)


def test_failing_test_files_are_read_from_the_pytest_summary() -> None:
    output = "FAILED tests/test_a.py::test_x - boom\nERROR tests/test_b.py\n1 failed\n"
    assert r14b_eval.failing_files(output) == {"tests/test_a.py", "tests/test_b.py"}


def test_p95_of_a_small_sample_is_its_maximum() -> None:
    result = r14b_eval.statistics_of([3.0, 1.0, 2.0])
    assert (result["median"], result["p95"]) == (2.0, 3.0)


def test_one_measurement_times_every_phase(tmp_path: Path) -> None:
    (tmp_path / "lib.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    result = r14b_eval.measure(tmp_path)
    assert result["files"] == 1
    assert {"structure", "query_one_symbol", "test_paths"} <= set(result["seconds"])


def test_review_rows_leave_the_verdict_empty_and_show_the_witness(
    tmp_path: Path,
) -> None:
    (tmp_path / "lib.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    text = "from lib import f\n\n\ndef g():\n    return f()\n"
    (tmp_path / "use.py").write_text(text, encoding="utf-8")
    rows = r14b_eval.review_rows(r14b_eval.load(tmp_path), 5)
    assert rows
    assert all(len(row) == len(r14b_eval.REVIEW_COLUMNS) for row in rows)
    assert all(row[0] == row[1] == "" for row in rows)
    assert "use:g" in {row[3] for row in rows}
    assert "[definite] use.py:" in rows[0][6]


def test_review_shows_the_cited_line_and_saves_each_verdict(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "use.py").write_text("x = 1\ny = f()\n", encoding="utf-8")
    sheet = tmp_path / "impact.tsv"
    header = "\t".join(r14b_eval.REVIEW_COLUMNS)
    rows = "\t\tt\te\tdirect\t1\ta calls b [definite] use.py:2\n" * 2
    sheet.write_text(f"{header}\n{rows}", encoding="utf-8")
    answers = iter(["x", "c", "seen", "q"])

    left = r14b_eval.review(sheet, tmp_path, lambda _: next(answers))

    assert left == 1
    assert "y = f()" in capsys.readouterr().out
    saved = sheet.read_text(encoding="utf-8").splitlines()
    assert saved[1].startswith("correct\tseen\t")
    assert saved[2].startswith("\t\t")


def test_check_passes_on_a_small_tree(tmp_path: Path) -> None:
    (tmp_path / "lib.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    assert r14b_eval.check(tmp_path, 5) == 0
