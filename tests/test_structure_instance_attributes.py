"""A class that defines `__getattr__` and assigns an attribute itself (R14, D1).

`__getattr__` runs only when normal attribute lookup fails, so an attribute that the
class (or a repository base class) assigns on `self` is found normally. It is an
instance attribute whose value is not tracked, not an `unknown` relation. An
attribute nothing assigns stays `unknown`: the hook may supply it.
"""

from __future__ import annotations

from pathlib import Path

from _structure_helpers import build
from sarand.structure.model import StructureData


def methods(data: StructureData, source: str) -> list[str]:
    by_id = {s.id: f"{s.module}:{s.qualname}" for s in data.symbols}
    return [
        r.resolution_method
        for r in data.relations
        if by_id.get(r.source, r.source) == source
    ]


def instance_sites(data: StructureData) -> int:
    return int(data.sites["untracked_by_reason"].get("instance_attribute", 0))


def test_an_attribute_assigned_in_init_is_not_unknown(tmp_path: Path) -> None:
    data = build(
        tmp_path,
        {
            "m.py": (
                "class Hook:\n"
                "    def __init__(self):\n"
                "        self.handler = None\n"
                "    def __getattr__(self, n): return 1\n"
                "    def run(self): return self.handler()\n"
            )
        },
    )
    assert methods(data, "m:Hook.run") == []
    assert instance_sites(data) == 1


def test_an_attribute_assigned_in_another_method_counts(tmp_path: Path) -> None:
    data = build(
        tmp_path,
        {
            "m.py": (
                "class Hook:\n"
                "    def __getattr__(self, n): return 1\n"
                "    def setup(self):\n"
                "        self.cb = 1\n"
                "    def run(self): return self.cb()\n"
            )
        },
    )
    assert methods(data, "m:Hook.run") == []


def test_an_attribute_nothing_assigns_stays_unknown(tmp_path: Path) -> None:
    data = build(
        tmp_path,
        {
            "m.py": (
                "class Hook:\n"
                "    def __init__(self):\n"
                "        self.known = 1\n"
                "    def __getattr__(self, n): return 1\n"
                "    def run(self): return self.missing()\n"
            )
        },
    )
    assert methods(data, "m:Hook.run") == ["getattr-hook"]


def test_an_assignment_in_a_base_class_counts(tmp_path: Path) -> None:
    data = build(
        tmp_path,
        {
            "m.py": (
                "class Base:\n"
                "    def __init__(self):\n"
                "        self.cb = None\n"
                "class Hook(Base):\n"
                "    def __getattr__(self, n): return 1\n"
                "    def run(self): return self.cb()\n"
            )
        },
    )
    assert methods(data, "m:Hook.run") == []


def test_an_assignment_in_an_unrelated_class_does_not_count(tmp_path: Path) -> None:
    data = build(
        tmp_path,
        {
            "m.py": (
                "class Other:\n"
                "    def __init__(self):\n"
                "        self.cb = None\n"
                "class Hook:\n"
                "    def __getattr__(self, n): return 1\n"
                "    def run(self): return self.cb()\n"
            )
        },
    )
    assert methods(data, "m:Hook.run") == ["getattr-hook"]


def test_an_assignment_in_a_subclass_does_not_count_for_the_base(
    tmp_path: Path,
) -> None:
    data = build(
        tmp_path,
        {
            "m.py": (
                "class Base:\n"
                "    def __getattr__(self, n): return 1\n"
                "    def run(self): return self.cb()\n"
                "class Child(Base):\n"
                "    def __init__(self):\n"
                "        self.cb = None\n"
            )
        },
    )
    assert methods(data, "m:Base.run") == ["getattr-hook"]


def test_annotated_and_tuple_assignments_count(tmp_path: Path) -> None:
    data = build(
        tmp_path,
        {
            "m.py": (
                "class Hook:\n"
                "    def __init__(self):\n"
                "        self.one: int = 1\n"
                "        self.two, self.three = 2, 3\n"
                "    def __getattr__(self, n): return 1\n"
                "    def run(self):\n"
                "        self.one()\n"
                "        self.two()\n"
                "        self.three()\n"
            )
        },
    )
    assert methods(data, "m:Hook.run") == []
    assert instance_sites(data) == 3


def test_a_classmethod_assignment_is_not_an_instance_attribute(tmp_path: Path) -> None:
    data = build(
        tmp_path,
        {
            "m.py": (
                "class Hook:\n"
                "    @classmethod\n"
                "    def configure(cls):\n"
                "        cls.cb = 1\n"
                "    def __getattr__(self, n): return 1\n"
                "    def run(self): return self.cb()\n"
            )
        },
    )
    assert methods(data, "m:Hook.run") == ["getattr-hook"]


def test_a_class_member_still_wins_over_the_hook(tmp_path: Path) -> None:
    data = build(
        tmp_path,
        {
            "m.py": (
                "class Hook:\n"
                "    def __init__(self):\n"
                "        self.work = 1\n"
                "    def work(self): pass\n"
                "    def __getattr__(self, n): return 1\n"
                "    def run(self): return self.work()\n"
            )
        },
    )
    assert methods(data, "m:Hook.run") == ["self-member"]


def test_a_class_without_a_hook_is_unchanged(tmp_path: Path) -> None:
    data = build(
        tmp_path,
        {
            "m.py": (
                "class Plain:\n"
                "    def __init__(self):\n"
                "        self.cb = None\n"
                "    def run(self): return self.cb() + self.other()\n"
            )
        },
    )
    assert methods(data, "m:Plain.run") == []
    assert instance_sites(data) == 2


def test_an_unresolved_base_with_an_own_assignment_is_an_instance_attribute(
    tmp_path: Path,
) -> None:
    data = build(
        tmp_path,
        {
            "m.py": (
                "def make(): pass\n"
                "class Odd(make()):\n"
                "    def __init__(self):\n"
                "        self.cb = None\n"
                "    def run(self): return self.cb() + self.other()\n"
            )
        },
    )
    # `cb` is assigned by the class itself; `other` may come from the base.
    assert methods(data, "m:Odd.run") == ["unresolved-base"]
    assert instance_sites(data) == 1


def test_the_site_accounting_identity_still_holds(tmp_path: Path) -> None:
    data = build(
        tmp_path,
        {
            "m.py": (
                "class Hook:\n"
                "    def __init__(self):\n"
                "        self.cb = None\n"
                "    def __getattr__(self, n): return 1\n"
                "    def run(self): return self.cb() + self.nope()\n"
            )
        },
    )
    sites = data.sites
    reasons = sum(sites["untracked_by_reason"].values())
    assert reasons == sites["untracked"]
