"""The review script of inferred relations (`structure_eval_types.py`, R14-B)."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

_ROOT = Path(__file__).resolve().parent.parent


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "structure_eval_types", _ROOT / "scripts" / "structure_eval_types.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _project(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "svc.py").write_text(
        "class Svc:\n    def run(self):\n        return 1\n", encoding="utf-8"
    )
    (root / "app.py").write_text(
        "from svc import Svc\n\n\ndef f(s: Svc):\n    return s.run()\n\n\n"
        "def g(s):\n    return s.run()\n",
        encoding="utf-8",
    )
    return root


def test_the_script_reports_the_superset_and_writes_a_reviewable_sample(
    tmp_path: Path,
) -> None:
    module = _load()
    project = _project(tmp_path / "p")
    out = tmp_path / "sample.tsv"
    summary = module.evaluate(project, 14, 50, out)
    assert summary["added"] == 1
    assert summary["superset"] is True
    assert summary["added_all_inferred"] is True
    assert summary["added_by_method"] == {"annotation-type": 1}
    assert summary["added_all_probable"] is True
    assert summary["other_records_equal"] is True
    assert summary["local_binding_on"] == summary["local_binding_off"] - 1
    lines = out.read_text(encoding="utf-8").splitlines()
    assert lines[0].split("\t")[:2] == ["verdict", "note"]
    assert len(lines) == 2
    cells = lines[1].split("\t")
    assert cells[3] == "app.py:5"
    assert cells[6] == "svc:Svc.run"
    assert cells[7] == "def f(s: Svc):"
    assert all(not line.endswith("\t") for line in lines)


def test_the_sample_is_a_function_of_the_tree_and_the_seed(tmp_path: Path) -> None:
    module = _load()
    project = _project(tmp_path / "p")
    first = tmp_path / "a.tsv"
    second = tmp_path / "b.tsv"
    module.evaluate(project, 14, 50, first)
    module.evaluate(project, 14, 50, second)
    assert first.read_text(encoding="utf-8") == second.read_text(encoding="utf-8")
