"""The review script of architecture findings (`structure_eval_architecture.py`)."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

_ROOT = Path(__file__).resolve().parent.parent


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "structure_eval_architecture",
        _ROOT / "scripts" / "structure_eval_architecture.py",
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _project(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "pkg").mkdir()
    (root / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (root / "pkg" / "a.py").write_text("from pkg import b\n", encoding="utf-8")
    (root / "pkg" / "b.py").write_text("from pkg import a\n", encoding="utf-8")
    return root


def test_the_recount_agrees_and_the_cycle_is_written(tmp_path: Path) -> None:
    module = _load()
    out = tmp_path / "sample.tsv"
    summary = module.evaluate(_project(tmp_path / "p"), 14, 50, out)
    assert summary["recount_disagreements"] == []
    assert summary["findings"] == {"ARCH-CYCLE": 1}
    lines = out.read_text(encoding="utf-8").splitlines()
    assert lines[0].split("\t")[:2] == ["verdict", "note"]
    assert len(lines) == 2 and lines[1].split("\t")[2] == "ARCH-CYCLE"
    assert all(not line.endswith("\t") for line in lines)


def test_the_sample_is_a_function_of_the_tree_and_the_seed(tmp_path: Path) -> None:
    module = _load()
    project = _project(tmp_path / "p")
    first, second = tmp_path / "a.tsv", tmp_path / "b.tsv"
    module.evaluate(project, 14, 50, first)
    module.evaluate(project, 14, 50, second)
    assert first.read_text(encoding="utf-8") == second.read_text(encoding="utf-8")
