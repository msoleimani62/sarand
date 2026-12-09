"""Local type inference from a constructor call (R14-B slice B, D2-c).

Contract: docs/R14B_PLAN.md section 6.3 and docs/STRUCTURE.md. A name bound exactly once
in a function, by `x = C(...)` as a statement that is not inside `if`, `for`, `while`,
an `except` or `else` block or a `match` case, where `C` is a repository class that is
certainly `C` when called, lets `x.attr` resolve to a member of `C`, as `probable` with
the resolution method `constructor-type`. Everything else stays as before.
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
    INFERRED_METHODS,
    METHOD_ANNOTATION_TYPE,
    METHOD_CONSTRUCTOR_TYPE,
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
    "import abc\n"
    "from dataclasses import dataclass\n"
    "class Svc:\n"
    "    LIMIT = 3\n"
    "    def run(self):\n"
    "        return 1\n"
    "    def stop(self):\n"
    "        return 2\n"
    "class Child(Svc):\n"
    "    def extra(self):\n"
    "        return 3\n"
    "class Magic:\n"
    "    def known(self):\n"
    "        return 1\n"
    "    def __getattr__(self, name):\n"
    "        return name\n"
    "@dataclass\n"
    "class Plain:\n"
    "    field: int = 0\n"
    "    def go(self):\n"
    "        return self.field\n"
    "class Failure(Exception):\n"
    "    def explain(self):\n"
    "        return 'x'\n"
    "class Abstract(abc.ABC):\n"
    "    def shared(self):\n"
    "        return 1\n"
    "def make():\n"
    "    return Svc()\n"
)

# Classes whose call is not certainly an instance of exactly that class.
UNSAFE = (
    "from enum import Enum\n"
    "from typing import Generic, TypeVar\n"
    "from missing import Elsewhere\n"
    "T = TypeVar('T')\n"
    "class Meta(type):\n"
    "    pass\n"
    "class WithMeta(metaclass=Meta):\n"
    "    def m(self):\n"
    "        return 1\n"
    "class WithNew:\n"
    "    def __new__(cls):\n"
    "        return object.__new__(cls)\n"
    "    def m(self):\n"
    "        return 1\n"
    "class UnderNew(WithNew):\n"
    "    pass\n"
    "class UnderMeta(WithMeta):\n"
    "    pass\n"
    "class Colour(Enum):\n"
    "    RED = 1\n"
    "    def m(self):\n"
    "        return 1\n"
    "class Box(Generic[T]):\n"
    "    def m(self):\n"
    "        return 1\n"
    "class Dict(dict):\n"
    "    def m(self):\n"
    "        return 1\n"
    "class Lost(Elsewhere):\n"
    "    def m(self):\n"
    "        return 1\n"
    "def register(cls):\n"
    "    return cls\n"
    "@register\n"
    "class Registered:\n"
    "    def m(self):\n"
    "        return 1\n"
)

HEADER = "from svc import Svc, Child, Magic, Plain, Failure, Abstract, make\n"


def _built(data: StructureData) -> list[tuple[str, str]]:
    """(source qualname, target name) of every relation made by a constructor call."""
    names = {s.id: f"{s.module}:{s.qualname}" for s in data.symbols}
    return sorted(
        (names.get(r.source, r.source), r.target_name)
        for r in data.relations
        if r.resolution_method == METHOD_CONSTRUCTOR_TYPE
    )


def _app(tmp_path: Path, body: str, header: str = HEADER) -> StructureData:
    files = {"svc.py": SVC, "unsafe.py": UNSAFE, "app.py": header + body}
    return build(tmp_path, files)


# --- what is resolved ---------------------------------------------------------------


def test_a_name_bound_once_to_a_constructor_call_resolves_a_method(
    tmp_path: Path,
) -> None:
    data = _app(tmp_path, "def f():\n    x = Svc()\n    x.run()\n")
    assert _built(data) == [("app:f", "svc:Svc.run")]
    (relation,) = [
        r for r in data.relations if r.resolution_method == METHOD_CONSTRUCTOR_TYPE
    ]
    assert relation.confidence == CONF_PROBABLE
    assert relation.note == "type of `x` from the constructor call at app.py:3"


def test_a_dotted_callee_and_an_alias_resolve(tmp_path: Path) -> None:
    body = (
        "def a():\n    x = svc.Svc()\n    x.run()\n"
        "def b():\n    y = S()\n    y.stop()\n"
    )
    data = _app(tmp_path, body, "import svc\nfrom svc import Svc as S\n")
    assert _built(data) == [("app:a", "svc:Svc.run"), ("app:b", "svc:Svc.stop")]


def test_an_attribute_read_resolves_too(tmp_path: Path) -> None:
    data = _app(tmp_path, "def f():\n    x = Svc()\n    return x.LIMIT\n")
    assert _built(data) == [("app:f", "svc:Svc.LIMIT")]


def test_a_chained_assignment_types_every_name(tmp_path: Path) -> None:
    body = "def f():\n    a = b = Svc()\n    a.run()\n    b.stop()\n"
    assert _built(_app(tmp_path, body)) == [
        ("app:f", "svc:Svc.run"),
        ("app:f", "svc:Svc.stop"),
    ]


def test_a_member_of_a_repository_base_is_found(tmp_path: Path) -> None:
    body = "def f():\n    c = Child()\n    c.run()\n    c.extra()\n"
    assert _built(_app(tmp_path, body)) == [
        ("app:f", "svc:Child.extra"),
        ("app:f", "svc:Svc.run"),
    ]


def test_a_dataclass_an_exception_and_an_abc_are_plain(tmp_path: Path) -> None:
    body = (
        "def a():\n    p = Plain()\n    p.go()\n"
        "def b():\n    e = Failure()\n    e.explain()\n"
        "def c():\n    s = Abstract()\n    s.shared()\n"
    )
    assert _built(_app(tmp_path, body)) == [
        ("app:a", "svc:Plain.go"),
        ("app:b", "svc:Failure.explain"),
        ("app:c", "svc:Abstract.shared"),
    ]


def test_the_binding_may_sit_in_a_with_body_or_a_try_body(tmp_path: Path) -> None:
    body = (
        "def a(lock):\n    with lock:\n        x = Svc()\n    x.run()\n"
        "def b():\n    try:\n        x = Svc()\n    finally:\n        pass\n"
        "    x.stop()\n"
    )
    assert _built(_app(tmp_path, body)) == [
        ("app:a", "svc:Svc.run"),
        ("app:b", "svc:Svc.stop"),
    ]


def test_a_nested_function_reads_the_name_of_its_parent(tmp_path: Path) -> None:
    body = (
        "def f():\n    x = Svc()\n    def g():\n        return x.run()\n    return g\n"
    )
    assert _built(_app(tmp_path, body)) == [("app:f.<locals>.g", "svc:Svc.run")]


def test_a_member_that_exists_resolves_when_the_class_has_getattr(
    tmp_path: Path,
) -> None:
    body = "def f():\n    m = Magic()\n    m.known()\n    m.other()\n"
    assert _built(_app(tmp_path, body)) == [("app:f", "svc:Magic.known")]


def test_an_annotation_that_does_not_resolve_leaves_the_constructor_to_decide(
    tmp_path: Path,
) -> None:
    body = 'def f():\n    x: "Svc" = Svc()\n    x.run()\n'
    assert _built(_app(tmp_path, body)) == [("app:f", "svc:Svc.run")]


def test_an_accepted_annotation_wins_over_the_constructor(tmp_path: Path) -> None:
    data = _app(tmp_path, "def f():\n    x: Svc = Child()\n    x.run()\n")
    assert _built(data) == []
    methods = [r.resolution_method for r in data.relations]
    assert METHOD_ANNOTATION_TYPE in methods


# --- what is not resolved -----------------------------------------------------------


def test_a_binding_inside_a_conditional_block_is_not_used(tmp_path: Path) -> None:
    body = (
        "def a(c):\n    if c:\n        x = Svc()\n    x.run()\n"
        "def b(c):\n    for _ in c:\n        x = Svc()\n    x.run()\n"
        "def d(c):\n    while c:\n        x = Svc()\n    x.run()\n"
        "def e(c):\n    try:\n        pass\n    except Exception:\n"
        "        x = Svc()\n    x.run()\n"
        "def f(c):\n    try:\n        pass\n    except Exception:\n"
        "        pass\n    else:\n        x = Svc()\n    x.run()\n"
        "def g(c):\n    match c:\n        case 1:\n            x = Svc()\n    x.run()\n"
    )
    assert _built(_app(tmp_path, body)) == []


def test_every_other_binding_of_the_name_disqualifies_it(tmp_path: Path) -> None:
    cases = {
        "assign": "x = other()",
        "aug": "x += 1",
        "for": "for x in other():\n        pass",
        "with": "with other() as x:\n        pass",
        "except": "try:\n        pass\n    except Exception as x:\n        pass",
        "walrus": "(x := other())",
        "import": "import os as x",
        "def": "def x():\n        pass",
        "del": "del x",
        "unpack": "x, _ = other()",
        "again": "x = Svc()",
    }
    for label, rebinding in cases.items():
        body = f"def f(other):\n    x = Svc()\n    {rebinding}\n    x.run()\n"
        data = _app(tmp_path / label.replace(" ", "_"), body)
        assert _built(data) == [], label


def test_a_nonlocal_rebinding_in_a_nested_function_disqualifies_it(
    tmp_path: Path,
) -> None:
    body = (
        "def f(other):\n"
        "    x = Svc()\n"
        "    def g():\n"
        "        nonlocal x\n"
        "        x = other()\n"
        "    x.run()\n"
    )
    assert _built(_app(tmp_path, body)) == []


def test_a_comprehension_variable_and_a_nested_parameter_shadow_the_name(
    tmp_path: Path,
) -> None:
    body = (
        "def f(xs):\n    x = Svc()\n    return [x.run() for x in xs]\n"
        "def g():\n    x = Svc()\n    def h(x):\n        return x.run()\n    return h\n"
    )
    assert _built(_app(tmp_path, body)) == []


def test_a_class_that_may_not_be_itself_when_called_is_not_used(tmp_path: Path) -> None:
    names = [
        "WithMeta",
        "WithNew",
        "UnderNew",
        "UnderMeta",
        "Colour",
        "Box",
        "Dict",
        "Lost",
        "Registered",
    ]
    for name in names:
        body = f"def f():\n    x = {name}()\n    x.m()\n"
        data = _app(tmp_path / name, body, f"from unsafe import {name}\n")
        assert _built(data) == [], name


def test_a_callee_that_is_not_a_certain_class_is_not_used(tmp_path: Path) -> None:
    body = (
        "def a():\n    x = make()\n    x.run()\n"
        "def b(factory):\n    x = factory()\n    x.run()\n"
        "def c():\n    x = Svc\n    x.run()\n"
        "def d(obj):\n    x = obj.factory()\n    x.run()\n"
        "def e():\n    x = open('f')\n    x.read()\n"
        "def f():\n    x = Svc().run()\n    x.real\n"
    )
    assert _built(_app(tmp_path, body)) == []


def test_a_module_level_instance_is_not_inferred(tmp_path: Path) -> None:
    body = "inst = Svc()\ndef f():\n    inst.run()\n    return inst\n"
    assert _built(_app(tmp_path, body)) == []


def test_a_class_level_instance_is_not_inferred(tmp_path: Path) -> None:
    body = (
        "class K:\n    inst = Svc()\n    def f(self):\n        return self.inst.run()\n"
    )
    assert _built(_app(tmp_path, body)) == []


def test_a_probable_callee_is_not_a_source_of_a_type(tmp_path: Path) -> None:
    files = {
        "svc.py": SVC,
        "app.py": (
            "from svc import Svc\n"
            "if True:\n    Klass = Svc\n"
            "def f():\n    x = Klass()\n    x.run()\n"
        ),
    }
    assert _built(build(tmp_path, files)) == []


def test_the_lower_levels_do_not_use_constructors(tmp_path: Path) -> None:
    files = {"svc.py": SVC, "app.py": HEADER + "def f():\n    x = Svc()\n    x.run()\n"}
    paths = write_tree(tmp_path, files)
    for level in (TYPE_INFERENCE_OFF, TYPE_INFERENCE_ANNOTATION):
        data = build_structure(tmp_path, paths, stdlib=STDLIB, type_inference=level)
        assert _built(data) == [], level
    full = build_structure(
        tmp_path, paths, stdlib=STDLIB, type_inference=TYPE_INFERENCE_CONSTRUCTOR
    )
    assert _built(full) == [("app:f", "svc:Svc.run")]


# --- inference only adds ------------------------------------------------------------

PROJECT = {
    "svc.py": SVC,
    "unsafe.py": UNSAFE,
    "app.py": (
        HEADER
        + "from unsafe import WithNew, Colour\n"
        + "def f(other):\n"
        + "    a = Svc()\n"
        + "    a.run()\n"
        + "    b = Child()\n"
        + "    b.extra()\n"
        + "    c = WithNew()\n"
        + "    c.m()\n"
        + "    d = Colour()\n"
        + "    d.m()\n"
        + "    e = make()\n"
        + "    e.run()\n"
        + "    print(a.stop, a.LIMIT)\n"
        + "    return other.run()\n"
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
    assert all(r.resolution_method in INFERRED_METHODS for r in added)
    assert all(r.confidence == CONF_PROBABLE for r in added)
    assert any(r.resolution_method == METHOD_CONSTRUCTOR_TYPE for r in added)
    for name in ("symbols", "edges", "cycles", "entry_points", "externals", "files"):
        assert getattr(off, name) == getattr(on, name), name


def test_the_output_is_deterministic(tmp_path: Path) -> None:
    paths = write_tree(tmp_path, PROJECT)
    one = build_structure(tmp_path, paths, stdlib=STDLIB)
    two = build_structure(tmp_path, list(reversed(paths)), stdlib=STDLIB)
    assert json.dumps(structure_payload(one), sort_keys=True) == json.dumps(
        structure_payload(two), sort_keys=True
    )


# --- the comparison across levels ---------------------------------------------------


def _payload(root: Path, level: str) -> dict[str, Any]:
    paths = write_tree(root, PROJECT)
    data = build_structure(root, paths, stdlib=STDLIB, type_inference=level)
    return json.loads(json.dumps(structure_payload(data)))


def _reference(payload: dict[str, Any]) -> Any:
    reference = read_reference(make_snapshot(payload))
    assert reference.usable, reference.problem
    return reference


def test_relations_of_both_methods_are_left_out_across_levels(tmp_path: Path) -> None:
    for old_level in (TYPE_INFERENCE_OFF, TYPE_INFERENCE_ANNOTATION):
        old = _reference(_payload(tmp_path / f"a_{old_level}", old_level))
        newer = _payload(tmp_path / f"b_{old_level}", TYPE_INFERENCE_CONSTRUCTOR)
        new = _reference(newer)
        result = compare_structures(old, new)
        assert result.verdict == VERDICT_COMPARABLE
        assert result.payload["changes"]["relations"] == [], old_level
        assert any("type inference" in r for r in result.payload["reasons"])


def test_the_same_level_compares_every_relation(tmp_path: Path) -> None:
    payload = _payload(tmp_path / "a", TYPE_INFERENCE_CONSTRUCTOR)
    other = copy.deepcopy(payload)
    result = compare_structures(_reference(payload), _reference(other))
    assert result.verdict == VERDICT_COMPARABLE
    assert result.payload["reasons"] == []
