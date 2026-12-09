"""Local type inference from explicit annotations (R14-B slice A).

Contract: docs/R14B_PLAN.md section 6 and docs/STRUCTURE.md. A parameter or an annotated
local name that was bound exactly once and whose annotation names one repository class
lets `name.attr` resolve to a member of that class, as `probable` with the resolution
method `annotation-type`. Everything else stays as before: the site is counted as a
local binding. Inference only adds relations.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from _structure_helpers import STDLIB, build, write_tree
from sarand.structure import build_structure
from sarand.structure.compare import VERDICT_COMPARABLE, compare_structures
from sarand.structure.model import (
    CONF_PROBABLE,
    METHOD_ANNOTATION_TYPE,
    REL_CALLS,
    StructureData,
)
from sarand.structure.resolve import (
    TYPE_INFERENCE_ANNOTATION,
    TYPE_INFERENCE_CONSTRUCTOR,
    TYPE_INFERENCE_OFF,
)
from sarand.structure.serialize import structure_payload
from sarand.structure.snapshot import make_snapshot, read_reference

SVC = (
    "class Svc:\n"
    "    def run(self):\n"
    "        return 1\n"
    "    def stop(self):\n"
    "        return 2\n"
    "class Child(Svc):\n"
    "    pass\n"
    "class Magic:\n"
    "    def known(self):\n"
    "        return 1\n"
    "    def __getattr__(self, name):\n"
    "        return name\n"
)


def _typed(data: StructureData) -> list[tuple[str, str]]:
    """(source qualname, target name) of every relation made by inference."""
    names = {s.id: f"{s.module}:{s.qualname}" for s in data.symbols}
    return sorted(
        (names.get(r.source, r.source), r.target_name)
        for r in data.relations
        if r.resolution_method == METHOD_ANNOTATION_TYPE
    )


def _app(
    tmp_path: Path,
    body: str,
    header: str = "from svc import Svc, Child, Magic\n",
) -> StructureData:
    return build(tmp_path, {"svc.py": SVC, "app.py": header + body})


# --- what is resolved ---------------------------------------------------------------


def test_an_annotated_parameter_resolves_a_method_as_probable(tmp_path: Path) -> None:
    data = _app(tmp_path, "def f(s: Svc):\n    s.run()\n")
    assert _typed(data) == [("app:f", "svc:Svc.run")]
    (relation,) = [
        r for r in data.relations if r.resolution_method == METHOD_ANNOTATION_TYPE
    ]
    assert relation.kind == REL_CALLS
    assert relation.confidence == CONF_PROBABLE
    assert relation.note == "type of `s` from the annotation at app.py:2"


def test_the_level_off_resolves_nothing_by_annotation(tmp_path: Path) -> None:
    files = {
        "svc.py": SVC,
        "app.py": "from svc import Svc\ndef f(s: Svc):\n    s.run()\n",
    }
    paths = write_tree(tmp_path, files)
    off = build_structure(
        tmp_path, paths, stdlib=STDLIB, type_inference=TYPE_INFERENCE_OFF
    )
    assert _typed(off) == []
    assert off.meta["type_inference"] == TYPE_INFERENCE_OFF
    on = build_structure(
        tmp_path, paths, stdlib=STDLIB, type_inference=TYPE_INFERENCE_ANNOTATION
    )
    assert on.meta["type_inference"] == TYPE_INFERENCE_ANNOTATION
    assert _typed(on) == [("app:f", "svc:Svc.run")]
    default = build_structure(tmp_path, paths, stdlib=STDLIB)
    assert default.meta["type_inference"] == TYPE_INFERENCE_CONSTRUCTOR


def test_optional_union_and_pipe_forms_give_the_class(tmp_path: Path) -> None:
    body = (
        "def a(s: Optional[Svc]):\n    s.run()\n"
        "def b(s: Union[Svc, None]):\n    s.run()\n"
        "def c(s: Union[None, Svc]):\n    s.run()\n"
        "def d(s: Svc | None):\n    s.run()\n"
        "def e(s: None | Svc):\n    s.run()\n"
        "def f(s: t.Optional[Svc]):\n    s.run()\n"
    )
    data = _app(
        tmp_path,
        body,
        "import typing as t\nfrom typing import Optional, Union\nfrom svc import Svc\n",
    )
    assert _typed(data) == [(f"app:{n}", "svc:Svc.run") for n in "abcdef"]


def test_a_dotted_annotation_through_a_module_import_resolves(tmp_path: Path) -> None:
    data = _app(tmp_path, "def f(s: svc.Svc):\n    s.stop()\n", "import svc\n")
    assert _typed(data) == [("app:f", "svc:Svc.stop")]


def test_a_member_of_a_base_class_is_found_and_stays_probable(tmp_path: Path) -> None:
    data = _app(tmp_path, "def f(c: Child):\n    c.run()\n")
    assert _typed(data) == [("app:f", "svc:Svc.run")]


def test_an_annotated_local_name_resolves(tmp_path: Path) -> None:
    data = _app(tmp_path, "def f(make):\n    x: Svc = make()\n    x.run()\n")
    assert _typed(data) == [("app:f", "svc:Svc.run")]


def test_a_nested_function_reads_the_typed_name_of_its_parent(tmp_path: Path) -> None:
    body = "def f(s: Svc):\n    def g():\n        return s.run()\n    return g\n"
    assert _typed(_app(tmp_path, body)) == [("app:f.<locals>.g", "svc:Svc.run")]


def test_a_comprehension_and_a_lambda_read_it_too(tmp_path: Path) -> None:
    body = "def f(s: Svc, xs):\n    return [s.run() for _ in xs], lambda: s.stop()\n"
    assert _typed(_app(tmp_path, body)) == [
        ("app:f", "svc:Svc.run"),
        ("app:f", "svc:Svc.stop"),
    ]


def test_a_method_parameter_is_resolved_from_the_class_scope(tmp_path: Path) -> None:
    body = "class K:\n    def m(self, other: Svc):\n        other.run()\n"
    assert _typed(_app(tmp_path, body)) == [("app:K.m", "svc:Svc.run")]


def test_a_member_that_exists_resolves_even_when_the_class_has_getattr(
    tmp_path: Path,
) -> None:
    data = _app(tmp_path, "def f(m: Magic):\n    m.known()\n    m.other()\n")
    assert _typed(data) == [("app:f", "svc:Magic.known")]


# --- what is not resolved -----------------------------------------------------------


def test_annotations_that_are_not_one_repository_class_resolve_nothing(
    tmp_path: Path,
) -> None:
    body = (
        'def a(s: "Svc"):\n    s.run()\n'
        "def b(s: list[Svc]):\n    s.run()\n"
        "def c(s: Union[Svc, Child]):\n    s.run()\n"
        "def d(s: int):\n    s.run()\n"
        "def e(s: Callable[[], Svc]):\n    s.run()\n"
        "def f(s: Any):\n    s.run()\n"
        "def g(s):\n    s.run()\n"
        "def h(s: Svc | int):\n    s.run()\n"
    )
    header = "from typing import Any, Callable, Union\nfrom svc import Svc, Child\n"
    assert _typed(_app(tmp_path, body, header)) == []


def test_star_args_and_kwargs_annotate_the_items_not_the_name(tmp_path: Path) -> None:
    body = "def f(*a: Svc, **k: Svc):\n    a.count()\n    k.items()\n"
    assert _typed(_app(tmp_path, body)) == []


def test_self_is_never_typed_by_this_rule(tmp_path: Path) -> None:
    body = "class K:\n    def m(self: Svc):\n        self.run()\n"
    assert _typed(_app(tmp_path, body)) == []


def test_an_optional_that_is_not_the_typing_one_is_not_read(tmp_path: Path) -> None:
    files = {
        "svc.py": SVC,
        "mine.py": "class Optional:\n    pass\n",
        "app.py": "from svc import Svc\nfrom mine import Optional\n"
        "def f(s: Optional[Svc]):\n    s.run()\n",
    }
    assert _typed(build(tmp_path, files)) == []


def test_every_other_binding_of_the_name_disqualifies_it(tmp_path: Path) -> None:
    cases = {
        "assign": "s = other()",
        "aug": "s += 1",
        "annotated again": "s: Svc = other()",
        "for": "for s in other():\n        pass",
        "with": "with other() as s:\n        pass",
        "except": "try:\n        pass\n    except Exception as s:\n        pass",
        "walrus": "(s := other())",
        "import": "import os as s",
        "def": "def s():\n        pass",
        "class": "class s:\n        pass",
        "unpack": "s, _ = other()",
        "starunpack": "*s, _ = other()",
    }
    for label, rebinding in cases.items():
        body = f"def f(s: Svc, other):\n    {rebinding}\n    s.run()\n"
        data = _app(tmp_path / label.replace(" ", "_"), body)
        assert _typed(data) == [], label


def test_a_nonlocal_rebinding_in_a_nested_function_disqualifies_it(
    tmp_path: Path,
) -> None:
    body = (
        "def f(s: Svc, other):\n"
        "    def g():\n"
        "        nonlocal s\n"
        "        s = other()\n"
        "    s.run()\n"
    )
    assert _typed(_app(tmp_path, body)) == []


def test_a_comprehension_variable_of_the_same_name_is_not_the_parameter(
    tmp_path: Path,
) -> None:
    body = "def f(s: Svc, xs):\n    return [s.run() for s in xs]\n"
    assert _typed(_app(tmp_path, body)) == []


def test_a_nested_parameter_of_the_same_name_shadows_the_outer_one(
    tmp_path: Path,
) -> None:
    body = "def f(s: Svc):\n    def g(s):\n        return s.run()\n    return g\n"
    assert _typed(_app(tmp_path, body)) == []


def test_two_annotated_assignments_of_one_name_are_two_bindings(tmp_path: Path) -> None:
    body = "def f(a, b):\n    x: Svc = a\n    x: Svc = b\n    x.run()\n"
    assert _typed(_app(tmp_path, body)) == []


def test_a_module_level_annotated_name_is_not_inferred(tmp_path: Path) -> None:
    body = "inst: Svc = make()\ndef f():\n    inst.run()\n"
    assert _typed(_app(tmp_path, body)) == []


def test_an_attribute_of_an_attribute_is_not_followed(tmp_path: Path) -> None:
    body = "def f(s: Svc):\n    s.run.__name__\n    s.run().real\n"
    data = _app(tmp_path, body)
    # Only the call `s.run()` is a site of the method; `s.run.__name__` is an
    # attribute of a value and stays unresolved.
    assert [t for _src, t in _typed(data)] == ["svc:Svc.run"]


def test_a_self_annotation_cannot_make_the_resolver_loop(tmp_path: Path) -> None:
    body = "def f():\n    x: x.C = None\n    x.run()\n"
    assert _typed(_app(tmp_path, body)) == []


def test_an_unresolvable_class_name_leaves_the_site_as_before(tmp_path: Path) -> None:
    data = _app(tmp_path, "def f(s: Missing):\n    s.run()\n")
    assert _typed(data) == []
    assert not any(
        r.resolution_method == METHOD_ANNOTATION_TYPE for r in data.relations
    )


# --- inference only adds ------------------------------------------------------------

PROJECT = {
    "svc.py": SVC + "def make():\n    return Svc()\n" + "LIMIT = 3\n",
    "app.py": (
        "from typing import Optional\n"
        "import svc\n"
        "from svc import Svc, Child, Magic, make\n"
        "def f(a: Svc, b: Optional[Child], c: Magic, d):\n"
        "    a.run()\n"
        "    b.stop()\n"
        "    c.known()\n"
        "    c.other()\n"
        "    d.run()\n"
        "    make().run()\n"
        "    print(a.stop, svc.LIMIT)\n"
        "    x: Svc = d\n"
        "    return x.run()\n"
        "class K(Svc):\n"
        "    def m(self, o: Svc):\n"
        "        self.run()\n"
        "        o.run()\n"
        "        super().stop()\n"
    ),
}


def _key(relation: Any) -> tuple[Any, ...]:
    return (
        relation.kind,
        relation.source,
        relation.target,
        relation.target_name,
        relation.confidence,
        relation.resolution_method,
        relation.original_type,
        relation.flags,
    )


def test_inference_only_adds_relations_and_never_changes_one(tmp_path: Path) -> None:
    paths = write_tree(tmp_path, PROJECT)
    off = build_structure(
        tmp_path, paths, stdlib=STDLIB, type_inference=TYPE_INFERENCE_OFF
    )
    on = build_structure(tmp_path, paths, stdlib=STDLIB)
    off_keys = {_key(r) for r in off.relations}
    on_keys = {_key(r) for r in on.relations}
    assert off_keys <= on_keys
    added = [r for r in on.relations if _key(r) not in off_keys]
    assert added
    assert all(r.resolution_method == METHOD_ANNOTATION_TYPE for r in added)
    assert all(r.confidence == CONF_PROBABLE for r in added)
    # Nothing else in the model moves: symbols, edges, entry points, cycles.
    for name in ("symbols", "edges", "cycles", "entry_points", "externals", "files"):
        assert getattr(off, name) == getattr(on, name), name
    # A relation that existed keeps its count (the new ones are separate relations).
    off_counts = {_key(r): r.count for r in off.relations}
    on_counts = {_key(r): r.count for r in on.relations}
    assert all(on_counts[k] >= v for k, v in off_counts.items())


def test_the_output_is_deterministic(tmp_path: Path) -> None:
    paths = write_tree(tmp_path, PROJECT)
    one = build_structure(tmp_path, paths, stdlib=STDLIB)
    two = build_structure(tmp_path, list(reversed(paths)), stdlib=STDLIB)
    assert json.dumps(structure_payload(one), sort_keys=True) == json.dumps(
        structure_payload(two), sort_keys=True
    )


def test_an_unknown_level_is_refused(tmp_path: Path) -> None:
    paths = write_tree(tmp_path, PROJECT)
    try:
        build_structure(tmp_path, paths, stdlib=STDLIB, type_inference="everything")
    except ValueError:
        return
    raise AssertionError("an unknown level must be refused")


# --- the comparison across levels and schemas ---------------------------------------


def _payload(root: Path, level: str) -> dict[str, Any]:
    paths = write_tree(root, PROJECT)
    data = build_structure(root, paths, stdlib=STDLIB, type_inference=level)
    return json.loads(json.dumps(structure_payload(data)))


def _reference(payload: dict[str, Any]) -> Any:
    reference = read_reference(make_snapshot(payload))
    assert reference.usable, reference.problem
    return reference


def test_relations_of_inference_are_not_a_change_against_a_reference_without_it(
    tmp_path: Path,
) -> None:
    old = _reference(_payload(tmp_path / "a", TYPE_INFERENCE_OFF))
    new = _reference(_payload(tmp_path / "b", TYPE_INFERENCE_ANNOTATION))
    result = compare_structures(old, new)
    assert result.verdict == VERDICT_COMPARABLE
    assert result.payload["changes"]["relations"] == []
    assert any("type inference" in reason for reason in result.payload["reasons"])


def test_the_same_level_on_both_sides_compares_the_inferred_relations(
    tmp_path: Path,
) -> None:
    old = _reference(_payload(tmp_path / "a", TYPE_INFERENCE_ANNOTATION))
    new = _reference(_payload(tmp_path / "b", TYPE_INFERENCE_ANNOTATION))
    result = compare_structures(old, new)
    assert result.verdict == VERDICT_COMPARABLE
    assert result.payload["reasons"] == []


def test_a_schema_4_reference_compares_with_a_schema_5_state(tmp_path: Path) -> None:
    payload = _payload(tmp_path / "a", TYPE_INFERENCE_OFF)
    old_payload = copy.deepcopy(payload)
    old_payload["schema"] = 4
    del old_payload["meta"]["type_inference"]
    old = _reference(old_payload)
    new = _reference(_payload(tmp_path / "b", TYPE_INFERENCE_ANNOTATION))
    result = compare_structures(old, new)
    assert result.verdict == VERDICT_COMPARABLE
    assert result.payload["summary"]["symbols"]["unchanged"] == len(payload["symbols"])
    assert result.payload["changes"]["relations"] == []


def test_a_schema_that_is_not_supported_is_still_refused(tmp_path: Path) -> None:
    payload = _payload(tmp_path / "a", TYPE_INFERENCE_OFF)
    other = copy.deepcopy(payload)
    other["schema"] = 3
    reference = read_reference({"structure": other})
    assert not reference.usable
