"""Derived dependency graphs over a `StructureData` (R14-B, docs/R14B_PLAN.md section 2).

Nothing here is stored in the model: the graphs are built from the edges and the
relations of one structure, deterministically, only when an R14-B feature asks.

Direction: `a -> b` means **a depends on b** (a imports b). Only `definite` and
`probable` internal edges are edges of a graph; an `unknown` edge (unresolved or
dynamic) is never a dependency, as in the cycle finder.

گراف‌های مشتق‌شده؛ `a -> b` یعنی a به b وابسته است. فقط یال‌های internal با اعتماد
definite یا probable یال گراف‌اند؛ یال unknown هرگز وابستگی نیست.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from sarand.structure.cycles import strongly_connected
from sarand.structure.model import (
    CONF_DEFINITE,
    CONF_UNKNOWN,
    FLAG_LAZY,
    FLAG_TYPE_ONLY,
    TARGET_INTERNAL,
    Edge,
    StructureData,
    edge_sort_key,
)


@dataclass(frozen=True)
class GraphEdge:
    """All import edges from one module to another, seen as one dependency.

    `confidence` is the **highest** of the underlying edges (one definite import is
    enough for a definite dependency); `flags` are the flags **every** underlying edge
    has (the dependency is `lazy` only when every import is lazy); `eager` is true when
    at least one underlying edge is neither lazy nor type-only.
    """

    source: str
    target: str
    confidence: str
    flags: tuple[str, ...]
    eager: bool
    edges: tuple[Edge, ...]

    @property
    def type_only(self) -> bool:
        return FLAG_TYPE_ONLY in self.flags


def _graph_edge(source: str, target: str, edges: list[Edge]) -> GraphEdge:
    ordered = tuple(sorted(edges, key=edge_sort_key))
    confidence = (
        CONF_DEFINITE
        if any(e.confidence == CONF_DEFINITE for e in ordered)
        else ordered[0].confidence
    )
    common = set(ordered[0].flags)
    for edge in ordered[1:]:
        common &= set(edge.flags)
    eager = any(
        FLAG_LAZY not in e.flags and FLAG_TYPE_ONLY not in e.flags for e in ordered
    )
    return GraphEdge(
        source=source,
        target=target,
        confidence=confidence,
        flags=tuple(sorted(common)),
        eager=eager,
        edges=ordered,
    )


@dataclass(frozen=True)
class ModuleGraph:
    """The module dependency graph: `out` are the dependencies of a module, `into`
    the modules that depend on it. Self-imports are not edges (the cycle finder
    reports them)."""

    nodes: tuple[str, ...]
    out: dict[str, tuple[GraphEdge, ...]]
    into: dict[str, tuple[GraphEdge, ...]]

    def edges(self) -> list[GraphEdge]:
        return [e for node in self.nodes for e in self.out.get(node, ())]


def build_module_graph(data: StructureData) -> ModuleGraph:
    """Build the module graph of `data`."""
    grouped: dict[tuple[str, str], list[Edge]] = defaultdict(list)
    for edge in data.edges:
        if edge.target_class != TARGET_INTERNAL or edge.confidence == CONF_UNKNOWN:
            continue
        if not edge.target or edge.source == edge.target:
            continue
        grouped[(edge.source, edge.target)].append(edge)
    names = {m.name for m in data.modules}
    for source, target in grouped:
        names.add(source)
        names.add(target)
    nodes = tuple(sorted(names))
    out: dict[str, list[GraphEdge]] = defaultdict(list)
    into: dict[str, list[GraphEdge]] = defaultdict(list)
    for (source, target), edges in sorted(grouped.items()):
        dependency = _graph_edge(source, target, edges)
        out[source].append(dependency)
        into[target].append(dependency)
    return ModuleGraph(
        nodes=nodes,
        out={k: tuple(v) for k, v in out.items()},
        into={k: tuple(sorted(v, key=lambda e: e.source)) for k, v in into.items()},
    )


def package_of(module: str, packages: frozenset[str]) -> str:
    """The package a module belongs to: itself when it is a package (`__init__`),
    otherwise its dotted parent; `""` for a top-level plain module.

    پکیجِ یک ماژول: خودش اگر پکیج باشد، وگرنه والد نقطه‌دارش؛ `""` برای ماژول سطح بالا.
    """
    if module in packages:
        return module
    return module.rpartition(".")[0]


@dataclass(frozen=True)
class PackageGraph:
    """The package dependency graph: modules collapsed to their package. An edge
    exists when some module of one package depends on a module of another; type-only
    dependencies are left out (they matter to a type checker, not at import time)."""

    nodes: tuple[str, ...]
    out: dict[str, tuple[GraphEdge, ...]]
    members: dict[str, tuple[str, ...]]
    package_of: dict[str, str]


def build_package_graph(data: StructureData, graph: ModuleGraph) -> PackageGraph:
    """Collapse `graph` to packages (see `package_of`)."""
    packages = frozenset(m.name for m in data.modules if m.is_package)
    package_of_module = {node: package_of(node, packages) for node in graph.nodes}
    members: dict[str, list[str]] = defaultdict(list)
    for node, package in package_of_module.items():
        members[package].append(node)
    grouped: dict[tuple[str, str], list[Edge]] = defaultdict(list)
    for dependency in graph.edges():
        if dependency.type_only:
            continue
        source = package_of_module[dependency.source]
        target = package_of_module[dependency.target]
        if source != target:
            grouped[(source, target)].extend(dependency.edges)
    out: dict[str, list[GraphEdge]] = defaultdict(list)
    for (source, target), edges in sorted(grouped.items()):
        out[source].append(_graph_edge(source, target, edges))
    return PackageGraph(
        nodes=tuple(sorted(members)),
        out={k: tuple(v) for k, v in out.items()},
        members={k: tuple(sorted(v)) for k, v in members.items()},
        package_of=package_of_module,
    )


def components(
    nodes: tuple[str, ...],
    out: dict[str, tuple[GraphEdge, ...]],
    *,
    definite_only: bool,
) -> list[list[str]]:
    """Strongly connected components with a cycle (two or more nodes), sorted.

    `definite_only` keeps only dependencies whose confidence is `definite`."""
    adjacency: dict[str, list[str]] = {}
    for node in nodes:
        targets = sorted(
            {
                e.target
                for e in out.get(node, ())
                if not definite_only or e.confidence == CONF_DEFINITE
            }
        )
        adjacency[node] = targets
    found = [c for c in strongly_connected(adjacency) if len(c) > 1]
    return sorted(found)
