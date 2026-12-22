"""Architecture metrics and findings (R14-B slice B1, `docs/ARCHITECTURE.md`).

What these tests defend: an `unknown` edge is never a dependency; a dependency takes the
highest confidence of its imports; a module whose file was not read completely is left
out; an outlier is judged against the distribution of the same repository and only for a
population with spread (no universal threshold); layers exist only when declared and an
ambiguous declaration is refused; every finding carries evidence, a confidence, a
severity of at most `medium`, a rationale and limits; the result is deterministic; the
default report is unchanged.
"""

from __future__ import annotations

import json
import os
import subprocess  # nosec B404
import sys
from pathlib import Path
from typing import Any

from _structure_helpers import STDLIB, build, write_tree
from sarand.core.architecture_config import (
    MAX_LAYERS,
    ArchitectureConfigError,
    Layer,
    assign_layers,
    load_layers,
    parse_layers,
)
from sarand.core.license_policy import parse_policy
from sarand.core.secrets_config import parse_fixture_paths
from sarand.core.todo_config import parse_exclude_globs
from sarand.structure import build_structure
from sarand.structure.architecture import (
    COUNT_FLOOR,
    MIN_POPULATION,
    analyze_architecture,
    distribution,
    is_test_path,
)
from sarand.structure.graph import build_module_graph, build_package_graph, package_of
from sarand.structure.model import StructureData

_ROOT = Path(__file__).resolve().parent.parent
LAYERS = (
    Layer("interface", ("app.cli", "app.ui.*")),
    Layer("core", ("app.core.*",)),
    Layer("foundation", ("app.base",)),
)


def _arch(
    tmp_path: Path, files: dict[str, str], layers: tuple[Layer, ...] = ()
) -> dict[str, Any]:
    return analyze_architecture(build(tmp_path, files), layers)


def _rule(result: dict[str, Any], rule: str) -> list[dict[str, Any]]:
    return [f for f in result["findings"] if f["rule"] == rule]


def _module(result: dict[str, Any], name: str) -> dict[str, Any]:
    (row,) = [m for m in result["modules"] if m["name"] == name]
    return row


def _star(count: int, extra: dict[str, str] | None = None) -> dict[str, str]:
    """`count` modules that all import the module `pkg.hub`. The modules also import
    each other as a binary tree (module i imports module (i - 1) // 2), so the fan-in of
    the repository has some spread and the hub is an outlier of it."""
    files = {"pkg/__init__.py": "", "pkg/hub.py": "VALUE = 1\n"}
    for number in range(count):
        lines = ["from pkg import hub\n"]
        if number:
            lines.append(f"from pkg import m{(number - 1) // 2}\n")
        files[f"pkg/m{number}.py"] = "".join(lines) + "\nX = hub.VALUE\n"
    files.update(extra or {})
    return files


# --- the config table ----------------------------------------------------------------


def test_no_table_means_no_layers() -> None:
    assert parse_layers("[todo]\nexclude_globs = []\n") == ()
    assert parse_layers("") == ()


def test_layers_are_read_in_order() -> None:
    text = (
        "[architecture]\n"
        'layers = [{ name = "a", modules = ["x.*"] }, '
        '{ name = "b", modules = ["y", "z.*"] }]\n'
    )
    assert parse_layers(text) == (Layer("a", ("x.*",)), Layer("b", ("y", "z.*")))


def test_every_mistake_in_the_table_is_an_error() -> None:
    bad = [
        "[architecture]\nlayers = 3\n",
        "[architecture]\nother = 1\n",
        "architecture = 3\n",
        '[architecture]\nlayers = [{ name = "a" }]\n',
        '[architecture]\nlayers = [{ name = "a", modules = [] }]\n',
        '[architecture]\nlayers = [{ name = "a", modules = [1] }]\n',
        '[architecture]\nlayers = [{ name = "", modules = ["x"] }]\n',
        '[architecture]\nlayers = [{ name = "a", modules = ["x"], extra = 1 }]\n',
        '[architecture]\nlayers = [{ name = "a", modules = ["*"] }]\n',
        (
            '[architecture]\nlayers = [{ name = "a", modules = ["x"] }, '
            '{ name = "a", modules = ["y"] }]\n'
        ),
        "[architecture\n",
        "[architecture]\nlayers = [3]\n",
    ]
    for text in bad:
        try:
            parse_layers(text)
        except ArchitectureConfigError:
            continue
        raise AssertionError(f"accepted: {text!r}")


def test_too_many_layers_are_refused() -> None:
    rows = ", ".join(
        f'{{ name = "l{i}", modules = ["m{i}"] }}' for i in range(MAX_LAYERS + 1)
    )
    try:
        parse_layers(f"[architecture]\nlayers = [{rows}]\n")
    except ArchitectureConfigError:
        return
    raise AssertionError("too many layers accepted")


def test_the_other_readers_ignore_the_table() -> None:
    text = '[architecture]\nlayers = [{ name = "a", modules = ["x"] }]\n'
    assert parse_exclude_globs(text) == ()
    assert parse_policy(text) is None
    assert parse_fixture_paths(text) == ()


def test_a_missing_file_gives_no_layers_and_a_broken_one_is_an_error(
    tmp_path: Path,
) -> None:
    assert load_layers(tmp_path) == ()
    (tmp_path / ".sarand.toml").write_text("[architecture\n", encoding="utf-8")
    try:
        load_layers(tmp_path)
    except ArchitectureConfigError as exc:
        assert ".sarand.toml" in str(exc)
        return
    raise AssertionError("a broken file was accepted")


def test_a_module_gets_the_one_layer_that_matches_and_none_otherwise() -> None:
    assigned = assign_layers(LAYERS, ["app.cli", "app.core.x", "app.base", "other"])
    assert assigned == {"app.cli": 0, "app.core.x": 1, "app.base": 2}


def test_a_module_that_matches_two_layers_is_refused() -> None:
    layers = (Layer("a", ("app.*",)), Layer("b", ("app.core",)))
    try:
        assign_layers(layers, ["app.core"])
    except ArchitectureConfigError as exc:
        assert "more than one layer" in str(exc)
        return
    raise AssertionError("an ambiguous module was assigned")


# --- the graphs ----------------------------------------------------------------------


def test_a_dependency_takes_the_highest_confidence_and_the_common_flags(
    tmp_path: Path,
) -> None:
    files = {
        "pkg/__init__.py": "",
        "pkg/b.py": "VALUE = 1\n",
        "pkg/a.py": "def f():\n    from pkg import b\n    return b\n\n\nfrom pkg import b\n",
    }
    graph = build_module_graph(build(tmp_path, files))
    (edge,) = graph.out["pkg.a"]
    assert edge.target == "pkg.b"
    assert len(edge.edges) == 2
    assert edge.confidence == "definite"
    assert edge.eager is True
    assert "lazy" not in edge.flags


def test_a_lazy_only_dependency_is_not_eager_and_a_type_only_one_is_flagged(
    tmp_path: Path,
) -> None:
    files = {
        "pkg/__init__.py": "",
        "pkg/b.py": "VALUE = 1\n",
        "pkg/c.py": "VALUE = 1\n",
        "pkg/a.py": (
            "from typing import TYPE_CHECKING\n"
            "if TYPE_CHECKING:\n    from pkg import c\n\n\n"
            "def f():\n    from pkg import b\n    return b\n"
        ),
    }
    graph = build_module_graph(build(tmp_path, files))
    by_target = {e.target: e for e in graph.out["pkg.a"]}
    assert by_target["pkg.b"].eager is False
    assert "lazy" in by_target["pkg.b"].flags
    assert by_target["pkg.c"].type_only is True


def test_an_unresolved_import_and_a_self_import_are_not_edges(tmp_path: Path) -> None:
    files = {
        "pkg/__init__.py": "",
        "pkg/a.py": "import pkg.a\nimport pkg.missing\nimport importlib\n\n"
        "importlib.import_module(NAME)\n",
    }
    graph = build_module_graph(build(tmp_path, files))
    assert graph.out.get("pkg.a", ()) == ()


def test_the_package_of_a_module_is_its_dotted_parent() -> None:
    packages = frozenset({"pkg", "pkg.sub"})
    assert package_of("pkg.sub", packages) == "pkg.sub"
    assert package_of("pkg.sub.x", packages) == "pkg.sub"
    assert package_of("pkg.y", packages) == "pkg"
    assert package_of("top", packages) == ""


def test_type_only_dependencies_do_not_make_a_package_edge(tmp_path: Path) -> None:
    files = {
        "p/__init__.py": "",
        "q/__init__.py": "",
        "q/b.py": "VALUE = 1\n",
        "p/a.py": "from typing import TYPE_CHECKING\n"
        "if TYPE_CHECKING:\n    from q import b\n",
    }
    data = build(tmp_path, files)
    package_graph = build_package_graph(data, build_module_graph(data))
    assert package_graph.out.get("p", ()) == ()


# --- the statistics -------------------------------------------------------------------


def test_the_quartiles_are_nearest_rank() -> None:
    dist = distribution(list(range(1, 41)), count_metric=False)
    assert (dist["q1"], dist["q3"]) == (10, 30)
    assert dist["fence"] == 30 + 3.0 * 20
    assert dist["mild_fence"] == 30 + 1.5 * 20
    assert dist["judged"] is True and dist["reason"] is None


def test_a_small_population_has_metrics_and_no_verdict() -> None:
    dist = distribution(list(range(MIN_POPULATION - 1)), count_metric=True)
    assert dist["judged"] is False and dist["reason"] == "population_too_small"
    assert dist["limit"] is None and dist["q3"] is not None


def test_a_population_without_spread_has_no_verdict() -> None:
    dist = distribution([1] * 50, count_metric=True)
    assert dist["judged"] is False and dist["reason"] == "no_spread"
    assert dist["limit"] is None


def test_a_count_metric_must_clear_the_noise_floor() -> None:
    values = [1] * 20 + [2] * 20 + [3] * 20
    dist = distribution(values, count_metric=True)
    assert dist["limit"] == max(dist["fence"], dist["q3"] + COUNT_FLOOR - 1)
    assert dist["limit"] >= dist["q3"] + 1


def test_an_empty_population_does_not_fail() -> None:
    dist = distribution([], count_metric=False)
    assert dist["population"] == 0 and dist["judged"] is False


# --- metrics --------------------------------------------------------------------------


def test_every_module_and_package_has_metrics(tmp_path: Path) -> None:
    result = _arch(tmp_path, _star(3))
    hub = _module(result, "pkg.hub")
    assert hub["fan_in"] == 3 and hub["fan_out"] == 0
    assert hub["fan_in_definite"] == 3 and hub["eager_fan_in"] == 3
    assert hub["package"] == "pkg" and hub["incomplete"] is False
    assert hub["bytes"] == (tmp_path / "pkg" / "hub.py").stat().st_size
    (package,) = [p for p in result["packages"] if p["name"] == "pkg"]
    assert package["modules"] == 5
    assert package["instability"] is None  # no dependency across packages


def test_instability_is_none_for_an_isolated_package_and_ordered_otherwise(
    tmp_path: Path,
) -> None:
    files = {
        "low/__init__.py": "",
        "low/a.py": "VALUE = 1\n",
        "high/__init__.py": "",
        "high/b.py": "from low import a\n",
    }
    result = _arch(tmp_path, files)
    by_name = {p["name"]: p for p in result["packages"]}
    assert by_name["low"]["instability"] == 0.0
    assert by_name["high"]["instability"] == 1.0
    assert by_name["high"]["depends_on_less_stable"] == []
    assert by_name["low"]["depends_on_less_stable"] == []


def test_a_stable_package_that_depends_on_a_less_stable_one_is_observed(
    tmp_path: Path,
) -> None:
    files = {
        "core/__init__.py": "",
        "core/x.py": "from edge import y\n",
        "edge/__init__.py": "",
        "edge/y.py": "from leaf1 import z\nfrom leaf2 import w\n",
        "leaf1/__init__.py": "",
        "leaf1/z.py": "VALUE = 1\n",
        "leaf2/__init__.py": "",
        "leaf2/w.py": "VALUE = 1\n",
        "app1/__init__.py": "",
        "app1/main.py": "from core import x\n",
        "app2/__init__.py": "",
        "app2/main.py": "from core import x\n",
    }
    result = _arch(tmp_path, files)
    by_name = {p["name"]: p for p in result["packages"]}
    assert by_name["core"]["depends_on_less_stable"] == ["edge"]
    assert not _rule(result, "ARCH-INSTABILITY")


def test_a_module_that_was_not_read_completely_is_left_out(tmp_path: Path) -> None:
    files = _star(3, {"pkg/broken.py": "def f(:\n"})
    result = _arch(tmp_path, files)
    broken = _module(result, "pkg.broken")
    assert broken["incomplete"] is True
    assert result["distributions"]["fan_in"]["population"] == 5


def test_the_concentration_is_a_measurement(tmp_path: Path) -> None:
    result = _arch(tmp_path, _star(4))
    assert result["concentration"]["top_modules"][0] == {
        "name": "pkg.hub",
        "dependents": 4,
    }
    assert result["concentration"]["share"] is not None


# --- findings -------------------------------------------------------------------------


def test_an_eager_cycle_is_medium_and_a_lazy_one_is_low(tmp_path: Path) -> None:
    eager = {
        "pkg/__init__.py": "",
        "pkg/a.py": "from pkg import b\n",
        "pkg/b.py": "from pkg import a\n",
    }
    (finding,) = _rule(_arch(tmp_path / "eager", eager), "ARCH-CYCLE")
    assert finding["severity"] == "medium" and finding["confidence"] == "definite"
    assert finding["entities"] == ["pkg.a", "pkg.b"]
    lazy = {
        "pkg/__init__.py": "",
        "pkg/a.py": "from pkg import b\n",
        "pkg/b.py": "def f():\n    from pkg import a\n    return a\n",
    }
    (finding,) = _rule(_arch(tmp_path / "lazy", lazy), "ARCH-CYCLE")
    assert finding["severity"] == "low"


def test_a_package_cycle_without_a_module_cycle_is_reported(tmp_path: Path) -> None:
    files = {
        "p/__init__.py": "",
        "q/__init__.py": "",
        "p/a.py": "from q import b\n",
        "q/b.py": "VALUE = 1\n",
        "q/c.py": "from p import d\n",
        "p/d.py": "VALUE = 1\n",
    }
    result = _arch(tmp_path, files)
    (finding,) = _rule(result, "ARCH-PACKAGE-CYCLE")
    assert finding["entities"] == ["p", "q"] and finding["severity"] == "low"
    assert not _rule(result, "ARCH-CYCLE")


def test_a_package_cycle_that_one_module_cycle_covers_is_not_repeated(
    tmp_path: Path,
) -> None:
    files = {
        "p/__init__.py": "",
        "q/__init__.py": "",
        "p/a.py": "from q import b\n",
        "q/b.py": "from p import a\n",
    }
    result = _arch(tmp_path, files)
    assert len(_rule(result, "ARCH-CYCLE")) == 1
    assert not _rule(result, "ARCH-PACKAGE-CYCLE")


def test_a_hub_is_an_outlier_of_its_own_repository(tmp_path: Path) -> None:
    result = _arch(tmp_path, _star(40))
    (finding,) = _rule(result, "ARCH-HUB")
    assert finding["entities"] == ["pkg.hub"] and finding["severity"] == "info"
    assert finding["evidence"][0]["kind"] == "metric"
    assert finding["evidence"][0]["value"] == 40
    assert finding["omitted_evidence"] == 40 - (10 - 1)
    assert finding["confidence"] == "definite"
    assert result["distributions"]["fan_in"]["judged"] is True


def test_a_small_repository_gets_metrics_and_no_hub_verdict(tmp_path: Path) -> None:
    result = _arch(tmp_path, _star(20))
    assert _module(result, "pkg.hub")["fan_in"] == 20
    assert not _rule(result, "ARCH-HUB")
    assert result["distributions"]["fan_in"]["reason"] == "population_too_small"


def test_a_repository_where_every_module_looks_alike_has_no_hub(tmp_path: Path) -> None:
    files = {"pkg/__init__.py": ""}
    for number in range(40):
        files[f"pkg/m{number}.py"] = "VALUE = 1\n"
    result = _arch(tmp_path, files)
    assert not result["findings"]
    assert result["distributions"]["fan_in"]["reason"] == "no_spread"


def test_a_large_module_is_reported_against_its_repository(tmp_path: Path) -> None:
    files = {"pkg/__init__.py": ""}
    for number in range(40):
        count = number % 7 + 1
        files[f"pkg/m{number}.py"] = "".join(
            f"def f{number}_{n}():\n    return {n}\n" for n in range(count)
        )
    files["pkg/big.py"] = "".join(f"def g{n}():\n    return {n}\n" for n in range(400))
    (finding,) = _rule(_arch(tmp_path, files), "ARCH-SIZE")
    assert finding["entities"] == ["pkg.big"]
    assert {e["metric"] for e in finding["evidence"]} == {"symbols", "bytes"}


def test_a_test_module_is_not_judged_for_fan_out_or_size(tmp_path: Path) -> None:
    files = {"pkg/__init__.py": ""}
    for number in range(40):
        count = number % 7 + 1
        links = "".join(
            f"from pkg import m{j}\n" for j in range(min(number, number % 5))
        )
        files[f"pkg/m{number}.py"] = links + "".join(
            f"def f{number}_{n}():\n    return {n}\n" for n in range(count)
        )
    many = "".join(f"from pkg import m{n}\n" for n in range(30))
    huge = "".join(f"def g{n}():\n    return {n}\n" for n in range(400))
    files["pkg/orchestrator.py"] = many + huge
    files["tests/test_everything.py"] = many + huge
    result = _arch(tmp_path, files)
    hubs = {tuple(f["entities"]) for f in _rule(result, "ARCH-HUB")}
    sizes = {tuple(f["entities"]) for f in _rule(result, "ARCH-SIZE")}
    assert ("pkg.orchestrator",) in hubs and ("test_everything",) not in hubs
    assert ("pkg.orchestrator",) in sizes and ("test_everything",) not in sizes


def test_cohesion_counts_groups_and_skips_tests(tmp_path: Path) -> None:
    files = {"pkg/__init__.py": ""}
    for number in range(40):
        files[f"pkg/m{number}.py"] = (
            "def a():\n    return b()\n\n\ndef b():\n    return 1\n"
            if number % 2
            else "def a():\n    return 1\n\n\ndef b():\n    return 2\n"
        )
    files["pkg/helpers.py"] = "".join(
        f"def h{n}():\n    return {n}\n" for n in range(12)
    )
    files["tests/test_x.py"] = "".join(
        f"def test_{n}():\n    return {n}\n" for n in range(12)
    )
    result = _arch(tmp_path, files)
    assert _module(result, "pkg.helpers")["groups"] == 12
    assert _module(result, "pkg.m1")["groups"] == 1
    assert _module(result, "pkg.m0")["groups"] == 2
    assert _module(result, "test_x")["groups"] is None
    assert not [
        f for f in _rule(result, "ARCH-COHESION") if f["entities"] == ["test_x"]
    ]


def test_the_test_file_rule() -> None:
    assert is_test_path("tests/x.py") and is_test_path("pkg/test_a.py")
    assert is_test_path("pkg/a_test.py") and is_test_path("pkg/test/a.py")
    assert not is_test_path("pkg/a.py") and not is_test_path("pkg/contest.py")


# --- layers ---------------------------------------------------------------------------

LAYER_FILES = {
    "app/__init__.py": "",
    "app/ui/__init__.py": "",
    "app/ui/screen.py": "from app.core import logic\n",
    "app/cli.py": "from app.core import logic\nfrom app import base\n",
    "app/core/__init__.py": "",
    "app/core/logic.py": "from app import base\n",
    "app/base.py": "VALUE = 1\n",
}


def test_a_dependency_downwards_or_inside_a_layer_is_fine(tmp_path: Path) -> None:
    result = _arch(tmp_path, LAYER_FILES, LAYERS)
    assert not _rule(result, "ARCH-LAYER")
    assert result["layers"]["configured"] is True
    # `app`, `app.ui` and `app.core` match no pattern (`app.ui.*` needs a dot).
    assert result["layers"]["unassigned_modules"] == 3


def test_a_dependency_upwards_is_a_layer_violation(tmp_path: Path) -> None:
    files = {**LAYER_FILES, "app/base.py": "from app import cli\n"}
    result = _arch(tmp_path, files, LAYERS)
    (finding,) = _rule(result, "ARCH-LAYER")
    assert finding["entities"] == ["app.base", "app.cli"]
    assert finding["severity"] == "medium" and finding["confidence"] == "definite"
    assert (
        "foundation" in finding["description"] and "interface" in finding["description"]
    )
    assert finding["evidence"][0]["kind"] == "import"


def test_a_type_only_violation_is_low(tmp_path: Path) -> None:
    files = {
        **LAYER_FILES,
        "app/base.py": "from typing import TYPE_CHECKING\n"
        "if TYPE_CHECKING:\n    from app import cli\n",
    }
    (finding,) = _rule(_arch(tmp_path, files, LAYERS), "ARCH-LAYER")
    assert finding["severity"] == "low"


def test_without_declared_layers_there_is_no_layer_finding(tmp_path: Path) -> None:
    files = {**LAYER_FILES, "app/base.py": "from app import cli\n"}
    result = _arch(tmp_path, files)
    assert not _rule(result, "ARCH-LAYER")
    assert result["layers"] == {
        "configured": False,
        "layers": [],
        "unassigned_modules": None,
    }


def test_an_ambiguous_layer_declaration_is_refused(tmp_path: Path) -> None:
    layers = (Layer("a", ("app.*",)), Layer("b", ("app.base",)))
    data = build(tmp_path, LAYER_FILES)
    try:
        analyze_architecture(data, layers)
    except ArchitectureConfigError:
        return
    raise AssertionError("an ambiguous declaration was analysed")


# --- every finding is checkable and deterministic ---------------------------------------


def _all_findings_project(tmp_path: Path) -> StructureData:
    files = _star(40)
    files.update(
        {
            "pkg/a.py": "from pkg import b\n",
            "pkg/b.py": "from pkg import a\n",
            "p/__init__.py": "",
            "q/__init__.py": "",
            "p/x.py": "from q import y\n",
            "q/y.py": "VALUE = 1\n",
            "q/z.py": "from p import w\n",
            "p/w.py": "VALUE = 1\n",
        }
    )
    return build(tmp_path, files)


def test_every_finding_carries_its_evidence_and_its_limits(tmp_path: Path) -> None:
    result = analyze_architecture(_all_findings_project(tmp_path))
    assert {f["rule"] for f in result["findings"]} >= {
        "ARCH-CYCLE",
        "ARCH-PACKAGE-CYCLE",
        "ARCH-HUB",
    }
    for finding in result["findings"]:
        assert finding["evidence"], finding["rule"]
        assert finding["severity"] in ("info", "low", "medium")
        assert finding["confidence"] in ("definite", "probable")
        assert finding["severity_rationale"]
        assert any("does not exist" in limit for limit in finding["limits"])
        assert finding["entities"]
    assert result["summary"]["findings"] == len(result["findings"])


def test_the_result_is_deterministic_and_plain_json(tmp_path: Path) -> None:
    files = {
        "pkg/__init__.py": "",
        "pkg/a.py": "from pkg import b\n",
        "pkg/b.py": "from pkg import a\n",
    }
    paths = write_tree(tmp_path, files)
    one = build_structure(tmp_path, paths, stdlib=STDLIB)
    two = build_structure(tmp_path, list(reversed(paths)), stdlib=STDLIB)
    text_one = json.dumps(analyze_architecture(one), sort_keys=True)
    text_two = json.dumps(analyze_architecture(two), sort_keys=True)
    assert text_one == text_two
    assert json.loads(text_one)["schema"] == 1


# --- the command line -------------------------------------------------------------------


def _run(tmp_path: Path, project: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(
        [str(_ROOT / "python"), *filter(None, [env.get("PYTHONPATH")])]
    )
    return subprocess.run(  # nosec B603
        [
            sys.executable,
            "-m",
            "sarand",
            "--project",
            str(project),
            "--skip-tests",
            "--no-health",
            "--no-source",
            "--output-dir",
            str(tmp_path / "out"),
            "-f",
            "json",
            *args,
        ],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def _project(tmp_path: Path, files: dict[str, str]) -> Path:
    project = tmp_path / "proj"
    for rel, text in files.items():
        target = project / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return project


def test_the_option_adds_the_object_and_implies_the_structure(tmp_path: Path) -> None:
    project = _project(
        tmp_path, {**LAYER_FILES, "app/base.py": "from app import cli\n"}
    )
    (project / ".sarand.toml").write_text(
        "[architecture]\nlayers = [\n"
        '  { name = "interface", modules = ["app.cli", "app.ui.*"] },\n'
        '  { name = "core", modules = ["app.core.*"] },\n'
        '  { name = "foundation", modules = ["app.base"] },\n'
        "]\n",
        encoding="utf-8",
    )
    done = _run(tmp_path, project, "--architecture", "-o", "r.json")
    assert done.returncode == 0, done.stderr
    payload = json.loads((tmp_path / "out" / "r.json").read_text(encoding="utf-8"))
    assert payload["schema_version"] == "1.14"
    assert "structure" in payload
    architecture = payload["structure_architecture"]
    assert architecture["layers"]["configured"] is True
    rules = {f["rule"] for f in architecture["findings"]}
    assert "ARCH-LAYER" in rules


def test_a_broken_layer_table_is_a_warning_and_the_run_goes_on(tmp_path: Path) -> None:
    project = _project(tmp_path, LAYER_FILES)
    (project / ".sarand.toml").write_text(
        "[architecture]\nlayers = 3\n", encoding="utf-8"
    )
    done = _run(tmp_path, project, "--architecture", "-o", "r.json")
    assert done.returncode == 0, done.stderr
    payload = json.loads((tmp_path / "out" / "r.json").read_text(encoding="utf-8"))
    assert payload["structure_architecture"]["layers"]["configured"] is False


def test_a_run_without_the_option_has_no_architecture(tmp_path: Path) -> None:
    project = _project(tmp_path, LAYER_FILES)
    done = _run(tmp_path, project, "--structure", "-o", "r.json")
    assert done.returncode == 0, done.stderr
    payload = json.loads((tmp_path / "out" / "r.json").read_text(encoding="utf-8"))
    assert "structure_architecture" not in payload and "structure" in payload
    plain = _run(tmp_path, project, "-o", "s.json")
    assert plain.returncode == 0, plain.stderr
    text = (tmp_path / "out" / "s.json").read_text(encoding="utf-8")
    assert "structure" not in json.loads(text)
