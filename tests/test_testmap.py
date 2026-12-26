"""Static test mapping (R14-B slice B3, docs/R14B_PLAN.md section 5).

تست‌های نگاشت ایستای تست.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sarand.structure import build_structure
from sarand.structure.architecture import analyze_architecture
from sarand.structure.impact import analyze_impact
from sarand.structure.model import StructureData
from sarand.structure.testmap import find_test_files

_PYPROJECT = (
    '[project]\nname = "x"\n\n[tool.pytest.ini_options]\ntestpaths = ["tests"]\n'
)
_PROJECT = {
    "pyproject.toml": _PYPROJECT,
    "lib.py": "def used():\n    return 1\n\n\ndef other():\n    return 2\n",
    "lonely.py": "def nobody():\n    return 0\n",
    "helper.py": "X = 1\n",
    "tests/conftest.py": "import helper\n",
    "tests/test_calls.py": (
        "from lib import used\n\n\ndef test_used():\n    assert used()\n"
    ),
    "tests/test_other.py": (
        "from lib import other\n\n\ndef test_other():\n    assert other()\n"
    ),
    "tests/test_lib.py": "def test_nothing():\n    assert True\n",
}


def _build(root: Path, files: dict[str, str]) -> StructureData:
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    return build_structure(root, [Path(name) for name in sorted(files)])


def _tests(root: Path, *targets: str) -> dict[str, Any]:
    return analyze_impact(_build(root, _PROJECT), targets)["tests"]


def _paths(entries: list[dict[str, Any]]) -> list[str]:
    return [entry["path"] for entry in entries]


def test_a_symbol_change_separates_callers_from_importers(tmp_path: Path) -> None:
    tests = _tests(tmp_path, "lib:used")
    assert _paths(tests["strong"]) == ["tests/test_calls.py"]
    assert _paths(tests["probable"]) == ["tests/test_other.py"]
    assert tests["probable"][0]["imports_changed_module"] == "lib"


def test_a_file_change_makes_every_importer_strong(tmp_path: Path) -> None:
    tests = _tests(tmp_path, "lib.py")
    assert _paths(tests["strong"]) == ["tests/test_calls.py", "tests/test_other.py"]
    assert tests["strong"][0]["witness"]
    assert tests["strong"][0]["confidence"] == "definite"


def test_a_name_match_is_a_hint_and_never_a_class(tmp_path: Path) -> None:
    tests = _tests(tmp_path, "lib.py")
    assert tests["name_hints"] == [{"test": "tests/test_lib.py", "source": "lib.py"}]
    assert "tests/test_lib.py" not in _paths(tests["strong"] + tests["probable"])
    assert "tests/test_lib.py" in tests["unassociated"]


def test_a_path_through_a_conftest_is_only_probable(tmp_path: Path) -> None:
    tests = _tests(tmp_path, "helper.py")
    assert "tests/test_lib.py" in _paths(tests["probable"])
    assert tests["strong"] == []


def test_without_pytest_a_conftest_is_an_ordinary_module(tmp_path: Path) -> None:
    files = {**_PROJECT, "pyproject.toml": '[project]\nname = "x"\n'}
    result = analyze_impact(_build(tmp_path, files), ["helper.py"])
    assert result["tests"]["probable"] == []


def test_a_changed_test_file_is_listed_as_changed(tmp_path: Path) -> None:
    tests = _tests(tmp_path, "tests/test_calls.py")
    assert tests["changed"] == ["tests/test_calls.py"]


def test_architecture_lists_modules_without_a_test_path(tmp_path: Path) -> None:
    block = analyze_architecture(_build(tmp_path, _PROJECT))["test_paths"]
    assert block["no_test_path"] == ["lonely"]
    assert block["probable_only"] == ["helper"]


def test_the_mapping_module_is_not_taken_for_a_test(tmp_path: Path) -> None:
    data = _build(tmp_path, {"pkg/testmap.py": "X = 1\n"})
    assert find_test_files(data) == {}


def test_importing_a_submodule_reaches_its_package(tmp_path: Path) -> None:
    files = {
        "pkg/__init__.py": "",
        "pkg/mod.py": "X = 1\n",
        "tests/test_mod.py": "import pkg.mod\n",
    }
    block = analyze_architecture(_build(tmp_path, files))["test_paths"]
    assert block["no_test_path"] == []
    assert block["probable_only"] == []


def test_a_project_without_tests_gets_no_module_list(tmp_path: Path) -> None:
    data = _build(tmp_path, {"lib.py": "X = 1\n"})
    block = analyze_architecture(data)["test_paths"]
    assert block["test_files"] == 0
    assert block["no_test_path"] == []


def test_a_test_that_starts_processes_is_named_and_not_classed(
    tmp_path: Path,
) -> None:
    files = {
        **_PROJECT,
        "tests/test_cli_run.py": (
            "import subprocess\n\n\ndef test_run():\n"
            '    subprocess.run(["x"], check=False)\n'
        ),
    }
    tests = analyze_impact(_build(tmp_path, files), ["lib.py"])["tests"]
    assert tests["cannot_follow"] == [
        {"path": "tests/test_cli_run.py", "imports": ["subprocess"]}
    ]
    assert "tests/test_cli_run.py" not in _paths(tests["strong"] + tests["probable"])
