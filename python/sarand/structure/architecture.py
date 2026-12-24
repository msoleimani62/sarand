"""Architecture metrics and findings over a structure (R14-B slice B1,
docs/R14B_PLAN.md section 3).

Everything is derived from the graphs of `graph.py`; nothing is executed and nothing
here changes a score, a risk or an exit code. A metric is a measurement, not a verdict:
there is **no universal threshold**. A value is called an outlier only against the
distribution of the same repository (the "far out" Tukey fence of the population,
Q3 + 3 * IQR), and only when the population is large enough for that to mean anything; otherwise the metric is
listed and no finding is made. Severity is at most `medium`, and a finding always
carries its evidence, the lowest confidence it rests on, a sentence on why the severity
was chosen and its own limits.

معیارها و یافته‌های معماری؛ هیچ آستانه‌ی عمومی وجود ندارد: یک مقدار فقط نسبت به توزیع
همان مخزن، و فقط وقتی جمعیت به‌اندازه‌ی کافی بزرگ است، پرت شمرده می‌شود. شدت حداکثر
`medium` است و روی امتیاز، ریسک یا exit code اثری ندارد.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Mapping
from typing import Any

from sarand.core.architecture_config import Layer, assign_layers
from sarand.structure.graph import (
    GraphEdge,
    ModuleGraph,
    PackageGraph,
    build_module_graph,
    build_package_graph,
    components,
)
from sarand.structure.model import (
    COMPLETENESS_FULL,
    CONF_DEFINITE,
    CONF_PROBABLE,
    ENDPOINT_SYMBOL,
    SYM_CLASS,
    SYM_FUNCTION,
    Edge,
    SourceLocation,
    StructureData,
    Symbol,
)
from sarand.structure.testmap import modules_without_test_path

ARCHITECTURE_SCHEMA = 1
# The fence of an outlier is Tukey's "far out" line, Q3 + 3 * IQR; the milder line
# Q3 + 1.5 * IQR is reported as `mild_fence` for information only, because on a skewed
# distribution (fan-in is one) it marks a seventh of all modules.
# خط پرت، خط «بسیار دور» Tukey است؛ خط ملایم‌تر فقط برای اطلاع گزارش می‌شود.
FENCE_FACTOR = 3.0
MILD_FENCE_FACTOR = 1.5
# A population smaller than this gets metrics but no outlier verdict.
# جمعیت کوچک‌تر از این فقط معیار می‌گیرد، نه حکم پرت بودن.
MIN_POPULATION = 30
# For a count metric the value must also exceed Q3 by this much: a noise floor so that a
# repository where almost every module has fan-in 1 does not report fan-in 3. It is not a
# quality threshold. برای معیار شمارشی؛ کف نویز، نه آستانه‌ی کیفیت.
COUNT_FLOOR = 2
EVIDENCE_CAP = 10
GROUP_CAP = 5

SEVERITY_INFO = "info"
SEVERITY_LOW = "low"
SEVERITY_MEDIUM = "medium"

RULE_CYCLE = "ARCH-CYCLE"
RULE_PACKAGE_CYCLE = "ARCH-PACKAGE-CYCLE"
RULE_LAYER = "ARCH-LAYER"
RULE_HUB = "ARCH-HUB"
RULE_SIZE = "ARCH-SIZE"
RULE_COHESION = "ARCH-COHESION"

_LIMITS_COMMON = (
    (
        "A dependency that sarand did not detect (a dynamic import, a name it could "
        "not resolve) is not a dependency that does not exist."
    ),
)


def _location(loc: SourceLocation) -> dict[str, Any]:
    return {
        "path": loc.path,
        "line": loc.line,
        "col": loc.col,
        "end_line": loc.end_line,
        "end_col": loc.end_col,
    }


def _edge_evidence(edge: Edge) -> dict[str, Any]:
    return {
        "kind": "import",
        "source": edge.source,
        "target": edge.target,
        "confidence": edge.confidence,
        "flags": sorted(edge.flags),
        "location": _location(edge.location),
        "evidence": edge.evidence,
    }


def _dependency_evidence(dependency: GraphEdge) -> dict[str, Any]:
    """One witness import of a dependency: a definite, eager one when there is one."""
    ranked = sorted(
        dependency.edges,
        key=lambda e: (
            e.confidence != CONF_DEFINITE,
            "lazy" in e.flags or "type_only" in e.flags,
        ),
    )
    return _edge_evidence(ranked[0])


def _capped(evidence: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    return evidence[:EVIDENCE_CAP], max(0, len(evidence) - EVIDENCE_CAP)


def _finding(
    rule: str,
    title: str,
    description: str,
    entities: list[str],
    evidence: list[dict[str, Any]],
    confidence: str,
    severity: str,
    rationale: str,
    limits: tuple[str, ...] = (),
) -> dict[str, Any]:
    shown, omitted = _capped(evidence)
    return {
        "rule": rule,
        "title": title,
        "description": description,
        "entities": entities,
        "evidence": shown,
        "omitted_evidence": omitted,
        "confidence": confidence,
        "severity": severity,
        "severity_rationale": rationale,
        "limits": [*limits, *_LIMITS_COMMON],
    }


# --- statistics --------------------------------------------------------------------


def _quartile(values: list[int], fraction: float) -> int:
    """Nearest-rank quartile of a sorted, non-empty list."""
    rank = max(math.ceil(fraction * len(values)), 1)
    return values[rank - 1]


def distribution(values: list[int], *, count_metric: bool) -> dict[str, Any]:
    """The population, its quartiles and the outlier line of one metric.

    `judged` is false when the population is too small for a verdict or when it has no
    spread (the quartiles are equal, so the fence collapses to the noise floor and the
    "outlier" would be a universal number in disguise); then `reason` says which,
    `limit` is `null` and nothing is an outlier.
    """
    ordered = sorted(values)
    result: dict[str, Any] = {
        "population": len(ordered),
        "judged": len(ordered) >= MIN_POPULATION,
        "reason": None,
        "q1": None,
        "q3": None,
        "mild_fence": None,
        "fence": None,
        "limit": None,
        "max": ordered[-1] if ordered else None,
    }
    if not ordered:
        return result
    q1 = _quartile(ordered, 0.25)
    q3 = _quartile(ordered, 0.75)
    fence = q3 + FENCE_FACTOR * (q3 - q1)
    result["q1"] = q1
    result["q3"] = q3
    result["mild_fence"] = q3 + MILD_FENCE_FACTOR * (q3 - q1)
    result["fence"] = fence
    if not result["judged"]:
        result["reason"] = "population_too_small"
    elif q1 == q3:
        result["judged"] = False
        result["reason"] = "no_spread"
    if result["judged"]:
        limit = fence
        if count_metric:
            limit = max(fence, q3 + COUNT_FLOOR - 1)
        result["limit"] = limit
    return result


def _outlier(dist: Mapping[str, Any], value: int | None) -> bool:
    limit = dist["limit"]
    return value is not None and limit is not None and value > limit


# --- metrics -----------------------------------------------------------------------


def _module_metrics(
    data: StructureData,
    graph: ModuleGraph,
    package_graph: PackageGraph,
    groups: Mapping[str, list[list[str]]],
) -> list[dict[str, Any]]:
    by_path = {f.path: f for f in data.files}
    symbols: dict[str, int] = defaultdict(int)
    for symbol in data.symbols:
        symbols[symbol.module] += 1
    entry_points: dict[str, int] = defaultdict(int)
    for entry in data.entry_points:
        entry_points[entry.location.path] += 1
    rows: list[dict[str, Any]] = []
    for module in sorted(data.modules, key=lambda m: m.name):
        file = by_path.get(module.path)
        complete = (
            file is not None and file.provenance.completeness == COMPLETENESS_FULL
        )
        out = graph.out.get(module.name, ())
        into = graph.into.get(module.name, ())
        rows.append(
            {
                "name": module.name,
                "path": module.path,
                "package": package_graph.package_of.get(module.name, ""),
                "fan_in": len(into),
                "fan_out": len(out),
                "fan_in_definite": sum(e.confidence == CONF_DEFINITE for e in into),
                "fan_out_definite": sum(e.confidence == CONF_DEFINITE for e in out),
                "eager_fan_in": sum(e.eager for e in into),
                "eager_fan_out": sum(e.eager for e in out),
                "symbols": symbols.get(module.name, 0),
                "bytes": file.size if file is not None else None,
                "entry_points": entry_points.get(module.path, 0),
                "groups": len(groups[module.name]) if module.name in groups else None,
                "incomplete": not complete,
            }
        )
    return rows


def _more_unstable(other: float | None, mine: float | None) -> bool:
    """True when `other` has a defined instability higher than `mine`."""
    return other is not None and mine is not None and other > mine


def _package_metrics(
    package_graph: PackageGraph, module_rows: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    afferent: dict[str, set[str]] = defaultdict(set)
    efferent: dict[str, set[str]] = defaultdict(set)
    for source, dependencies in package_graph.out.items():
        for dependency in dependencies:
            efferent[source].add(dependency.target)
            afferent[dependency.target].add(source)
    incomplete: dict[str, int] = defaultdict(int)
    for row in module_rows:
        if row["incomplete"]:
            incomplete[row["package"]] += 1
    instability: dict[str, float | None] = {}
    for package in package_graph.nodes:
        total = len(afferent.get(package, ())) + len(efferent.get(package, ()))
        instability[package] = (
            None if total == 0 else round(len(efferent.get(package, ())) / total, 4)
        )
    rows: list[dict[str, Any]] = []
    for package in package_graph.nodes:
        mine = instability[package]
        less_stable = sorted(
            target
            for target in efferent.get(package, ())
            if _more_unstable(instability[target], mine)
        )
        rows.append(
            {
                "name": package or "(top level)",
                "modules": len(package_graph.members[package]),
                "ca": len(afferent.get(package, ())),
                "ce": len(efferent.get(package, ())),
                "instability": mine,
                "depends_on_less_stable": [t or "(top level)" for t in less_stable],
                "incomplete_modules": incomplete.get(package, 0),
            }
        )
    return rows


def _concentration(graph: ModuleGraph) -> dict[str, Any]:
    """The share of dependencies that land on the five most depended-on modules. A
    measurement only: any threshold on it would be a universal number."""
    pairs = graph.edges()
    if not pairs:
        return {"dependencies": 0, "top_modules": [], "share": None}
    counts: dict[str, int] = defaultdict(int)
    for dependency in pairs:
        counts[dependency.target] += 1
    top = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    return {
        "dependencies": len(pairs),
        "top_modules": [{"name": name, "dependents": n} for name, n in top],
        "share": round(sum(n for _, n in top) / len(pairs), 4),
    }


# --- findings ----------------------------------------------------------------------


def _cycle_findings(data: StructureData, graph: ModuleGraph) -> list[dict[str, Any]]:
    definite_sets = {
        tuple(c) for c in components(graph.nodes, graph.out, definite_only=True)
    }
    findings: list[dict[str, Any]] = []
    for cycle in data.cycles:
        confidence = (
            CONF_DEFINITE if tuple(cycle.modules) in definite_sets else CONF_PROBABLE
        )
        ordered = sorted(
            cycle.edges,
            key=lambda e: ("lazy" in e.flags or "type_only" in e.flags, e.source),
        )
        eager = cycle.eager
        findings.append(
            _finding(
                RULE_CYCLE,
                "Import cycle between modules",
                (
                    f"{len(cycle.modules)} module(s) import each other"
                    + (
                        " and the cycle survives without lazy and type-only imports."
                        if eager
                        else ", but only through lazy or type-only imports."
                    )
                ),
                list(cycle.modules),
                [_edge_evidence(e) for e in ordered],
                confidence,
                SEVERITY_MEDIUM if eager else SEVERITY_LOW,
                (
                    "An eager cycle can fail when the modules are imported."
                    if eager
                    else "A cycle that exists only through lazy or type-only imports "
                    "does not fail at import time; it still couples the modules."
                ),
                (
                    (
                        "The evidence lists every internal import between the modules "
                        "of the cycle, not a minimal set that closes one loop."
                    ),
                ),
            )
        )
    return findings


def _package_cycle_findings(
    data: StructureData, package_graph: PackageGraph
) -> list[dict[str, Any]]:
    module_cycles = [set(c.modules) for c in data.cycles]
    findings: list[dict[str, Any]] = []
    all_sets = components(package_graph.nodes, package_graph.out, definite_only=False)
    definite_sets = {
        tuple(c)
        for c in components(package_graph.nodes, package_graph.out, definite_only=True)
    }
    for component in all_sets:
        packages = set(component)
        if any(
            all(
                any(package_graph.package_of.get(m) == p for m in cycle)
                for p in packages
            )
            for cycle in module_cycles
        ):
            continue
        evidence: list[dict[str, Any]] = []
        for source in component:
            for dependency in package_graph.out.get(source, ()):
                if dependency.target in packages:
                    evidence.append(_dependency_evidence(dependency))
        names = [p or "(top level)" for p in component]
        findings.append(
            _finding(
                RULE_PACKAGE_CYCLE,
                "Dependency cycle between packages",
                f"The packages {', '.join(names)} depend on each other through "
                "different modules; no single import cycle between modules covers "
                "them.",
                names,
                evidence,
                CONF_DEFINITE if tuple(component) in definite_sets else CONF_PROBABLE,
                SEVERITY_LOW,
                "A package cycle is not an import failure; it blocks splitting or "
                "reusing one package without the others.",
                (
                    (
                        "A package is the dotted parent of a module (a package module "
                        "is its own package); type-only imports are not counted."
                    ),
                ),
            )
        )
    return findings


def _layer_findings(
    graph: ModuleGraph, layers: tuple[Layer, ...], assigned: Mapping[str, int]
) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    for dependency in graph.edges():
        source_layer = assigned.get(dependency.source)
        target_layer = assigned.get(dependency.target)
        if source_layer is None or target_layer is None:
            continue
        if source_layer <= target_layer:
            continue
        only_type = dependency.type_only
        findings.append(
            _finding(
                RULE_LAYER,
                "Dependency against the declared layers",
                f"{dependency.source} (layer {layers[source_layer].name}) depends on "
                f"{dependency.target} (layer {layers[target_layer].name}), a layer "
                "above it in the declared order.",
                [dependency.source, dependency.target],
                [_edge_evidence(e) for e in dependency.edges],
                dependency.confidence,
                SEVERITY_LOW if only_type else SEVERITY_MEDIUM,
                (
                    "The project declared this rule itself; every import of the pair "
                    "is type-only, so it matters to the type checker only."
                    if only_type
                    else "The project declared this rule itself."
                ),
                (
                    (
                        "Only modules that match a declared layer are checked; a "
                        "`probable` dependency says so in its confidence."
                    ),
                ),
            )
        )
    return findings


def _metric_evidence(
    metric: str, value: int, dist: Mapping[str, Any]
) -> dict[str, Any]:
    return {
        "kind": "metric",
        "metric": metric,
        "value": value,
        "population": dist["population"],
        "q3": dist["q3"],
        "fence": dist["fence"],
        "limit": dist["limit"],
    }


def _hub_findings(
    graph: ModuleGraph,
    rows: list[dict[str, Any]],
    dists: Mapping[str, Mapping[str, Any]],
) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    for row in rows:
        if row["incomplete"]:
            continue
        for metric, side in (("fan_in", graph.into), ("fan_out", graph.out)):
            value = row[metric]
            dist = dists[metric]
            if not _outlier(dist, value):
                continue
            # A test module imports what it tests: a large fan-out is its purpose.
            # ماژول تست همان چیزی را import می‌کند که تست می‌کند؛ fan-out بزرگ هدف آن است.
            if metric == "fan_out" and is_test_path(row["path"]):
                continue
            neighbours = side.get(row["name"], ())
            evidence: list[dict[str, Any]] = [_metric_evidence(metric, value, dist)]
            evidence.extend(_dependency_evidence(d) for d in neighbours)
            confidence = (
                CONF_DEFINITE
                if all(d.confidence == CONF_DEFINITE for d in neighbours)
                else CONF_PROBABLE
            )
            said = (
                f"is depended on by {value} other module(s)"
                if metric == "fan_in"
                else f"depends on {value} other module(s)"
            )
            findings.append(
                _finding(
                    RULE_HUB,
                    "A module with unusually many "
                    + ("dependents" if metric == "fan_in" else "dependencies"),
                    f"{row['name']} {said}; that is above the line of this repository "
                    f"({dist['limit']}, population {dist['population']}).",
                    [row["name"]],
                    evidence,
                    confidence,
                    SEVERITY_INFO,
                    "A hub is often correct (a constants or models module); the "
                    "measurement says where to look, not that the design is wrong.",
                    (
                        (
                            "Counts distinct repository modules over `definite` and "
                            "`probable` imports; the evidence shows the first "
                            f"{EVIDENCE_CAP}. A test module is not judged for "
                            "fan-out."
                        ),
                    ),
                )
            )
    return findings


def _size_findings(
    rows: list[dict[str, Any]], dists: Mapping[str, Mapping[str, Any]]
) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    for row in rows:
        if row["incomplete"] or is_test_path(row["path"]):
            continue
        hits = [m for m in ("symbols", "bytes") if _outlier(dists[m], row[m])]
        if not hits:
            continue
        findings.append(
            _finding(
                RULE_SIZE,
                "A module that is unusually large for this repository",
                f"{row['name']} is above the line of this repository for: "
                f"{', '.join(hits)}.",
                [row["name"]],
                [_metric_evidence(m, row[m], dists[m]) for m in hits],
                CONF_DEFINITE,
                SEVERITY_INFO,
                "Size is a measurement of the source file and of the symbols found in "
                "it; a large module may be generated or a deliberate catalogue.",
                (
                    (
                        "`symbols` counts every symbol sarand found in the module, "
                        "nested ones included. Test files are not judged for size."
                    ),
                ),
            )
        )
    return findings


def is_test_path(path: str) -> bool:
    """True for a file that is a test by pytest's own naming or by its directory.

    This is the rule for modules whose independent functions are the point (they are
    left out of the cohesion rule); the evidence-based test mapping is a later slice.
    فایل تست به‌ریخت نام‌گذاری pytest یا پوشه؛ در قاعده‌ی cohesion شمرده نمی‌شود.
    """
    parts = path.split("/")
    name = parts[-1]
    return (
        name.startswith("test_")
        or name.endswith("_test.py")
        or any(part in ("tests", "test") for part in parts[:-1])
    )


def _top_level(symbol: Symbol, by_id: Mapping[str, Symbol]) -> Symbol:
    current = symbol
    seen = 0
    while current.parent and current.parent in by_id and seen < 64:
        current = by_id[current.parent]
        seen += 1
    return current


def _cohesion(
    data: StructureData,
) -> dict[str, list[list[str]]]:
    """For each module, the groups of its top-level symbols that use each other.

    Nodes are the top-level classes and functions, plus a top-level variable or constant
    that some symbol uses. A symbol of a class (a method) counts for its class. A link is
    a `definite` or `probable` relation between two nodes of the same module, in either
    direction. Uses by module-level code are not counted.
    """
    by_id = {s.id: s for s in data.symbols}
    top_of = {s.id: _top_level(s, by_id).id for s in data.symbols}
    by_module: dict[str, list[Symbol]] = defaultdict(list)
    for symbol in data.symbols:
        if not symbol.parent and symbol.kind in (SYM_CLASS, SYM_FUNCTION):
            by_module[symbol.module].append(symbol)
    links: dict[str, set[str]] = defaultdict(set)
    used: set[str] = set()
    for relation in data.relations:
        if relation.source_kind != ENDPOINT_SYMBOL or relation.target not in top_of:
            continue
        if relation.confidence not in (CONF_DEFINITE, CONF_PROBABLE):
            continue
        source = top_of.get(relation.source)
        target = top_of.get(relation.target)
        if source is None or target is None or source == target:
            continue
        if by_id[source].module != by_id[target].module:
            continue
        links[source].add(target)
        links[target].add(source)
        used.update((source, target))
    groups: dict[str, list[list[str]]] = {}
    for module, symbols in by_module.items():
        if is_test_path(symbols[0].path):
            continue
        nodes = {s.id for s in symbols}
        nodes.update(
            i for i in used if by_id[i].module == module and not by_id[i].parent
        )
        if len(nodes) < 2:
            continue
        adjacency = {n: sorted(links.get(n, set()) & nodes) for n in sorted(nodes)}
        seen: set[str] = set()
        found: list[list[str]] = []
        for start in sorted(nodes):
            if start in seen:
                continue
            stack = [start]
            seen.add(start)
            part: list[str] = []
            while stack:
                node = stack.pop()
                part.append(node)
                for neighbour in adjacency[node]:
                    if neighbour not in seen:
                        seen.add(neighbour)
                        stack.append(neighbour)
            found.append(sorted(by_id[i].qualname for i in part))
        groups[module] = sorted(found, key=lambda g: (-len(g), g))
    return groups


def _cohesion_findings(
    groups: Mapping[str, list[list[str]]], dist: Mapping[str, Any]
) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    for module, parts in sorted(groups.items()):
        if not _outlier(dist, len(parts)):
            continue
        evidence: list[dict[str, Any]] = [_metric_evidence("groups", len(parts), dist)]
        for part in parts[:EVIDENCE_CAP]:
            evidence.append(
                {
                    "kind": "group",
                    "symbols": part[:GROUP_CAP],
                    "omitted_symbols": max(0, len(part) - GROUP_CAP),
                }
            )
        findings.append(
            _finding(
                RULE_COHESION,
                "A module whose symbols split into many unrelated groups",
                f"The top-level symbols of {module} form {len(parts)} groups that do "
                "not use each other; that is above the line of this repository "
                f"({dist['limit']}, population {dist['population']}).",
                [module],
                evidence,
                CONF_PROBABLE,
                SEVERITY_INFO,
                "A module of independent helpers is common and not always a problem; "
                "the measurement says where to look.",
                (
                    (
                        "Uses by module-level code, by other modules and by dynamic "
                        "access are not counted; a group may be tied together that "
                        "way."
                    ),
                    (
                        "Test files (by name or directory) are not judged: "
                        "independent tests are their purpose."
                    ),
                ),
            )
        )
    return findings


# --- entry point -------------------------------------------------------------------


def analyze_architecture(
    data: StructureData, layers: tuple[Layer, ...] = ()
) -> dict[str, Any]:
    """The `structure_architecture` object of the JSON report (canonical, sorted).

    Raises `ArchitectureConfigError` when a module matches two layers.
    """
    graph = build_module_graph(data)
    package_graph = build_package_graph(data, graph)
    groups = _cohesion(data)
    rows = _module_metrics(data, graph, package_graph, groups)
    packages = _package_metrics(package_graph, rows)
    complete = [r for r in rows if not r["incomplete"]]
    dists: dict[str, dict[str, Any]] = {
        "fan_in": distribution([r["fan_in"] for r in complete], count_metric=True),
        "fan_out": distribution([r["fan_out"] for r in complete], count_metric=True),
        "symbols": distribution([r["symbols"] for r in complete], count_metric=True),
        "bytes": distribution(
            [r["bytes"] for r in complete if r["bytes"] is not None],
            count_metric=False,
        ),
        "groups": distribution(
            [r["groups"] for r in complete if r["groups"] is not None],
            count_metric=True,
        ),
    }
    assigned = assign_layers(layers, [m.name for m in data.modules]) if layers else {}
    findings = [
        *_cycle_findings(data, graph),
        *_package_cycle_findings(data, package_graph),
        *_layer_findings(graph, layers, assigned),
        *_hub_findings(graph, rows, dists),
        *_size_findings(rows, dists),
        *_cohesion_findings(groups, dists["groups"]),
    ]
    findings.sort(key=lambda f: (f["rule"], f["entities"]))
    by_rule: dict[str, int] = defaultdict(int)
    for finding in findings:
        by_rule[finding["rule"]] += 1
    return {
        "test_paths": modules_without_test_path(data),
        "schema": ARCHITECTURE_SCHEMA,
        "basis": {
            "edges": "internal import edges with confidence definite or probable",
            "directions": "an edge a -> b means a depends on b",
            "modules": len(rows),
            "packages": len(packages),
            "min_population": MIN_POPULATION,
            "count_floor": COUNT_FLOOR,
            "outlier_rule": "above the far-out Tukey fence (Q3 + 3 * IQR) of the "
            "same repository; a count metric must also exceed Q3 by "
            f"{COUNT_FLOOR}",
        },
        "limits": [
            (
                "A metric is a measurement, not a verdict; no finding changes a "
                "score, a risk or an exit code."
            ),
            (
                "Modules whose file was not read completely are listed but left out "
                "of every distribution and finding."
            ),
            *_LIMITS_COMMON,
        ],
        "modules": rows,
        "packages": packages,
        "distributions": dists,
        "concentration": _concentration(graph),
        "layers": {
            "configured": bool(layers),
            "layers": [
                {
                    "name": layer.name,
                    "modules": sum(1 for v in assigned.values() if v == index),
                }
                for index, layer in enumerate(layers)
            ],
            "unassigned_modules": len(rows) - len(assigned) if layers else None,
        },
        "findings": findings,
        "summary": {
            "findings": len(findings),
            "by_rule": dict(sorted(by_rule.items())),
        },
    }
