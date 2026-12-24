"""Change impact (R14-B slice B2, docs/R14B_PLAN.md section 4).

تست‌های تحلیل اثر تغییر.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from sarand.cli import _print_impact, main
from sarand.core.git_changes import GitChangesError, changed_files
from sarand.structure import build_structure
from sarand.structure.impact import analyze_impact

_PROJECT = {
    "pkg/__init__.py": "",
    "pkg/core.py": (
        "def load():\n    return 1\n\n\n"
        "class Box:\n    def get(self):\n        return self.size()\n\n"
        "    def size(self):\n        return 1\n"
    ),
    "pkg/service.py": "from pkg.core import load\n\n\ndef run():\n    return load()\n",
    "pkg/app.py": (
        "from pkg.service import run\n\n\ndef main():\n    return run()\n\n\n"
        'if __name__ == "__main__":\n    main()\n'
    ),
    "pkg/other.py": "def alone():\n    return 0\n",
    "pkg/loose.py": "import pkg.core.missing\n\n\ndef use(box):\n    return box.load()\n",
    "pkg/starred.py": "from pkg.core import *\n",
}


def _write(root: Path, files: dict[str, str]) -> list[Path]:
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    return [Path(name) for name in sorted(files)]


def _impact(root: Path, *targets: str, **options: Any) -> dict[str, Any]:
    data = build_structure(root, _write(root, _PROJECT))
    return analyze_impact(data, targets, root=root, **options)


def _classes(result: dict[str, Any]) -> dict[str, str]:
    return {e["name"]: e["class"] for e in result["impacted"]}


def test_a_symbol_target_separates_direct_from_transitive(tmp_path: Path) -> None:
    classes = _classes(_impact(tmp_path, "pkg.core:load"))
    assert classes["pkg.service:run"] == "direct"
    assert classes["pkg.app:main"] == "transitive"
    assert "pkg.other:alone" not in classes


def test_a_self_call_is_only_probable(tmp_path: Path) -> None:
    classes = _classes(_impact(tmp_path, "pkg.core:Box.size"))
    assert classes["pkg.core:Box.get"] == "probable"


def test_every_witness_path_ends_in_a_seed(tmp_path: Path) -> None:
    result = _impact(tmp_path, "pkg/core.py")
    seeds = {s["name"] for s in result["seeds"]}
    assert result["impacted"]
    for entity in result["impacted"]:
        assert entity["witness"][0]["from"] == entity["name"]
        assert entity["witness"][-1]["to"] in seeds
        assert len(entity["witness"]) == entity["hops"]
        confidences = {step["confidence"] for step in entity["witness"]}
        assert "unknown" not in confidences
        assert (entity["class"] == "probable") == ("probable" in confidences)


def test_unresolved_links_are_listed_and_never_counted(tmp_path: Path) -> None:
    result = _impact(tmp_path, "pkg/core.py")
    reasons = {(u["source"], u["reason"]) for u in result["unknown_links"]}
    assert ("pkg.loose", "unresolved_import") in reasons
    assert result["limits"]["statement"].startswith("A relationship")


def test_entry_points_of_affected_modules_are_listed(tmp_path: Path) -> None:
    result = _impact(tmp_path, "pkg.core")
    assert "pkg.app" in {e["module"] for e in result["entry_points"]}


def test_a_target_that_matches_nothing_is_an_error(tmp_path: Path) -> None:
    result = _impact(tmp_path, "pkg.nothing")
    assert result["targets"][0]["status"] == "error"
    assert result["impacted"] == []


def test_a_symbol_defined_twice_lists_its_candidates(tmp_path: Path) -> None:
    text = "def twice():\n    return 1\n\n\ndef twice():\n    return 2\n"
    data = build_structure(tmp_path, _write(tmp_path, {"twice.py": text}))
    target = analyze_impact(data, ["twice:twice"])["targets"][0]
    assert target["status"] == "error"
    assert len(target["candidates"]) == 2
    by_id = analyze_impact(data, [target["candidates"][0]])
    assert by_id["targets"][0]["status"] == "matched"


def test_a_file_outside_the_structure_is_not_analysed(tmp_path: Path) -> None:
    (tmp_path / "notes.txt").write_text("x\n", encoding="utf-8")
    result = _impact(tmp_path, "notes.txt")
    assert result["targets"][0]["status"] == "not_analysed"


def test_a_removed_changed_file_says_its_referrers_are_unknown(
    tmp_path: Path,
) -> None:
    result = _impact(tmp_path, changed_paths=["pkg/gone.py"], since="HEAD")
    assert "referrers_unknown" in result["targets"][0]["reason"]


def test_the_result_does_not_depend_on_the_order_of_the_input(
    tmp_path: Path,
) -> None:
    files = _write(tmp_path, _PROJECT)
    targets = ["pkg.core", "pkg.service:run"]
    first = analyze_impact(build_structure(tmp_path, files), targets)
    again = analyze_impact(build_structure(tmp_path, files[::-1]), targets)
    assert json.dumps(first, sort_keys=True) == json.dumps(again, sort_keys=True)


@pytest.mark.parametrize("ref", ["", "--output=x", "-p"])
def test_a_reference_that_looks_like_an_option_is_refused(
    tmp_path: Path, ref: str
) -> None:
    with pytest.raises(GitChangesError):
        changed_files(tmp_path, ref)


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
def test_the_changed_files_come_from_git(tmp_path: Path) -> None:
    _write(tmp_path, {"a.py": "x = 1\n", "b.py": "y = 1\n"})
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    for command in (["init", "-q"], ["add", "."], ["commit", "-qm", "one"]):
        subprocess.run(["git", *identity, *command], cwd=tmp_path, check=True)
    (tmp_path / "a.py").write_text("x = 2\n", encoding="utf-8")
    assert changed_files(tmp_path, "HEAD") == ["a.py"]
    with pytest.raises(GitChangesError):
        changed_files(tmp_path, "no-such-ref")


def test_the_cli_writes_the_block_and_implies_the_structure(tmp_path: Path) -> None:
    project = tmp_path / "project"
    _write(project, _PROJECT)
    out = tmp_path / "out"
    arguments = ["--project", str(project), "--impact", "pkg.core:load", "--skip-tests"]
    arguments += ["--skip-audit", "--format", "json", "-d", str(out), "-o", "r"]
    assert main(arguments) == 0
    report = json.loads((out / "r").read_text(encoding="utf-8"))
    assert report["structure_impact"]["counts"]["direct"] >= 1
    assert "structure" in report


def test_the_cli_exits_with_an_error_for_a_wrong_target(tmp_path: Path) -> None:
    project = tmp_path / "project"
    _write(project, _PROJECT)
    arguments = [
        "--project",
        str(project),
        "--impact",
        "nope",
        "--skip-tests",
        "--skip-audit",
    ]
    arguments += ["-d", str(tmp_path / "out"), "-o", "r"]
    assert main(arguments) == 1


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
@pytest.mark.parametrize("extra", [[], ["--cache"]])
def test_the_cli_reports_the_impact_of_the_git_changes(
    tmp_path: Path, extra: list[str]
) -> None:
    # The change set must reach the analysis, with and without the scan cache.
    # مجموعه‌ی تغییرات باید با و بدون cache اسکن به تحلیل برسد.
    project = tmp_path / "project"
    _write(project, _PROJECT)
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    for command in (["init", "-q"], ["add", "."], ["commit", "-qm", "one"]):
        subprocess.run(["git", *identity, *command], cwd=project, check=True)
    with (project / "pkg/core.py").open("a", encoding="utf-8") as handle:
        handle.write("\n# changed\n")
    out = tmp_path / "out"
    arguments = ["--project", str(project), "--impact-since", "HEAD", "--skip-tests"]
    arguments += ["--skip-audit", "--format", "json", "-d", str(out), "-o", "r"]
    assert main([*arguments, *extra]) == 0
    report = json.loads((out / "r").read_text(encoding="utf-8"))
    impact = report["structure_impact"]
    assert [t["input"] for t in impact["targets"]] == ["pkg/core.py"]
    assert impact["counts"]["direct"] >= 1


_LIBRARY = {
    "lib.py": "def used():\n    return 1\n\n\ndef stable():\n    return 2\n",
    "a.py": "from lib import used\n\n\ndef call_used():\n    return used()\n",
    "b.py": "from lib import stable\n\n\ndef call_stable():\n    return stable()\n",
}


def _commit(project: Path) -> None:
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    for command in (["init", "-q"], ["add", "."], ["commit", "-qm", "one"]):
        subprocess.run(["git", *identity, *command], cwd=project, check=True)


def _scan(project: Path, out: Path, *extra: str) -> None:
    arguments = ["--project", str(project), "--skip-tests", "--skip-audit"]
    arguments += ["--format", "json", "-d", str(out), "-o", "r", *extra]
    assert main(arguments) == 0


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
def test_a_structure_baseline_narrows_the_seeds_to_the_changed_symbols(
    tmp_path: Path,
) -> None:
    project, out = tmp_path / "project", tmp_path / "out"
    _write(project, _LIBRARY)
    _commit(project)
    snapshot = tmp_path / "before.json"
    _scan(project, out, "--structure", "--structure-snapshot", str(snapshot))
    text = _LIBRARY["lib.py"].replace("return 1", "return 10")
    (project / "lib.py").write_text(text, encoding="utf-8", newline="\n")

    _scan(project, out, "--impact-since", "HEAD", "--structure-baseline", str(snapshot))

    impact = json.loads((out / "r").read_text(encoding="utf-8"))["structure_impact"]
    assert impact["seeding"]["mode"] == "symbols"
    assert [s["name"] for s in impact["seeds"]] == ["lib:used"]
    assert _classes(impact) == {"a:call_used": "direct"}


def test_a_changed_file_without_a_changed_symbol_stays_file_wide(
    tmp_path: Path,
) -> None:
    comparison = {"verdict": "comparable", "changes": {"symbols": []}}
    result = _impact(tmp_path, changed_paths=["pkg/core.py"], comparison=comparison)
    assert result["targets"][0]["match"] == "file"
    assert _classes(result)["pkg.service:run"] == "direct"


@pytest.mark.parametrize("verdict", ["ids_only", "incompatible", "invalid"])
def test_a_comparison_that_cannot_see_content_is_not_used(
    tmp_path: Path, verdict: str
) -> None:
    result = _impact(
        tmp_path, changed_paths=["pkg/core.py"], comparison={"verdict": verdict}
    )
    assert result["seeding"] == {"mode": "files", "comparison_verdict": verdict}
    assert result["targets"][0]["match"] == "file"


def test_an_uncertain_path_stays_file_wide_and_says_so(tmp_path: Path) -> None:
    comparison = {
        "verdict": "partial",
        "uncertain_paths": [{"path": "pkg/core.py", "reasons": ["x"]}],
        "changes": {"symbols": []},
    }
    result = _impact(tmp_path, changed_paths=[], comparison=comparison)
    assert "uncertain" in result["targets"][0]["reason"]
    assert result["impacted"]


def test_the_console_groups_many_skipped_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    result = _impact(tmp_path, changed_paths=[f"doc{n}.md" for n in range(9)])
    assert _print_impact(result) is False
    assert "9 not analysed" in capsys.readouterr().out
