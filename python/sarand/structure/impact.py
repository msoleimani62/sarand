"""Change impact over a `StructureData` (R14-B slice B2, docs/R14B_PLAN.md section 4).

Given targets (a file, a module or a symbol) the result lists what depends on them:
`direct`, `transitive` and `probable` entities, each with a witness path, the links
that could name a seed but were not resolved (`unknown_links`), the entry points
reached, and the limits of the analysis. Nothing is executed and nothing is guessed.

تحلیل اثر تغییر: برای هر هدف، وابسته‌ها با دسته‌ی اعتماد و مسیر شاهد گزارش می‌شوند.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sarand.structure.compare import (
    ADDED,
    AMBIGUOUS,
    CONTENT_CHANGED,
    CONTENT_UNKNOWN,
    MOVED,
    REMOVED,
    VERDICT_IDS_ONLY,
    VERDICT_INCOMPATIBLE,
    VERDICT_INVALID,
)
from sarand.structure.model import (
    COMPLETENESS_FAILED,
    COMPLETENESS_PARTIAL,
    COMPLETENESS_SKIPPED_SIZE,
    CONF_DEFINITE,
    CONF_PROBABLE,
    CONF_UNKNOWN,
    FLAG_STAR,
    LIM_DYNAMIC,
    TARGET_DYNAMIC,
    TARGET_INTERNAL,
    TARGET_INTERNAL_UNRESOLVED,
    SourceLocation,
    StructureData,
    Symbol,
)
from sarand.structure.testmap import METHOD_CONFTEST, conftest_pairs, map_tests

IMPACT_SCHEMA = 1
CLASS_DIRECT = "direct"
CLASS_TRANSITIVE = "transitive"
CLASS_PROBABLE = "probable"
STATUS_MATCHED = "matched"
STATUS_NOT_ANALYSED = "not_analysed"
STATUS_ERROR = "error"
EDGE_IMPORT = "imports"
SEEDING_FILES = "files"
SEEDING_SYMBOLS = "symbols"
# Statuses of a symbol that exists now and may behave differently than before.
# وضعیت‌های نمادی که اکنون وجود دارد و ممکن است رفتارش عوض شده باشد.
_SEED_STATUSES = frozenset({ADDED, AMBIGUOUS, CONTENT_CHANGED, CONTENT_UNKNOWN, MOVED})
# Verdicts under which a comparison cannot say which symbols changed.
# حکم‌هایی که در آن‌ها مقایسه نمی‌تواند بگوید کدام نماد تغییر کرده است.
_FILE_WIDE_VERDICTS = frozenset(
    {VERDICT_IDS_ONLY, VERDICT_INCOMPATIBLE, VERDICT_INVALID}
)
LIMIT_TEXT = (
    "A relationship that sarand did not detect is not a relationship that does not "
    "exist."
)


@dataclass(frozen=True)
class _Link:
    """One known dependency: `source` depends on `target`.

    یک وابستگی شناخته‌شده: `source` به `target` وابسته است.
    """

    source: str
    target: str
    kind: str
    confidence: str
    flags: tuple[str, ...]
    location: SourceLocation
    evidence: str

    def order(self) -> tuple[str, str, str, int, int, str]:
        loc = self.location
        return (self.target, self.source, loc.path, loc.line, loc.col, self.kind)


@dataclass
class _Target:
    input: str
    status: str
    match: str = ""
    reason: str = ""
    candidates: list[str] = field(default_factory=list)
    seeds: set[str] = field(default_factory=set)
    modules: set[str] = field(default_factory=set)

    def payload(self) -> dict[str, Any]:
        return {
            "input": self.input,
            "status": self.status,
            "match": self.match,
            "reason": self.reason,
            "candidates": self.candidates,
        }


class _Index:
    """Lookup tables over one structure.

    جدول‌های جست‌وجو روی یک ساختار.
    """

    def __init__(self, data: StructureData) -> None:
        self.files = {f.path: f for f in data.files}
        self.symbols: dict[str, Symbol] = {s.id: s for s in data.symbols}
        self.modules: dict[str, list[str]] = defaultdict(list)
        self.module_paths: dict[str, str] = {}
        for module in data.modules:
            self.modules[module.name].append(module.path)
            self.module_paths.setdefault(module.name, module.path)
        self.by_module: dict[str, list[Symbol]] = defaultdict(list)
        self.by_path: dict[str, list[Symbol]] = defaultdict(list)
        self.children: dict[str, list[str]] = defaultdict(list)
        self.by_name: dict[str, list[str]] = defaultdict(list)
        for symbol in data.symbols:
            self.by_module[symbol.module].append(symbol)
            self.by_path[symbol.path].append(symbol)
            self.by_name[f"{symbol.module}:{symbol.qualname}"].append(symbol.id)
            if symbol.parent:
                self.children[symbol.parent].append(symbol.id)

    def module_of(self, node: str) -> str:
        symbol = self.symbols.get(node)
        if symbol is not None:
            return symbol.module or symbol.path
        return node

    def describe(self, node: str) -> dict[str, str]:
        symbol = self.symbols.get(node)
        if symbol is not None:
            owner = symbol.module or symbol.path
            return {
                "kind": "symbol",
                "id": node,
                "name": f"{owner}:{symbol.qualname}",
                "path": symbol.path,
            }
        if node in self.module_paths:
            path = self.module_paths[node]
            return {"kind": "module", "id": node, "name": node, "path": path}
        return {"kind": "file", "id": node, "name": node, "path": node}

    def nested(self, symbol_id: str) -> set[str]:
        found = {symbol_id}
        pending = [symbol_id]
        while pending:
            for child in self.children.get(pending.pop(), ()):
                if child not in found:
                    found.add(child)
                    pending.append(child)
        return found


def _normalise(text: str, root: Path | None) -> str:
    """A target that looks like a path, as a repository-relative POSIX path.

    هدفی که شبیه مسیر است، به مسیر نسبی POSIX تبدیل می‌شود.
    """
    value = text.replace("\\", "/")
    if root is not None and Path(text).is_absolute():
        try:
            return Path(text).resolve().relative_to(root.resolve()).as_posix()
        except (OSError, ValueError):
            return value
    while value.startswith("./"):
        value = value[2:]
    return value


def _seed_file(index: _Index, target: _Target, path: str) -> None:
    module = index.files[path].module
    target.status, target.match = STATUS_MATCHED, "file"
    target.seeds.add(module or path)
    target.seeds.update(s.id for s in index.by_path.get(path, ()))
    target.modules.add(module or path)


def _resolve(index: _Index, raw: str, root: Path | None) -> _Target:
    """Resolve one target in the order of section 4.1. Ambiguity is an error.

    تعیین هدف به ترتیب بخش ۴.۱؛ ابهام خطاست و حدس زده نمی‌شود.
    """
    target = _Target(input=raw, status=STATUS_ERROR)
    path = _normalise(raw, root)
    if path in index.files:
        _seed_file(index, target, path)
        return target
    paths = index.modules.get(raw)
    if paths:
        if len(paths) > 1:
            target.reason = "the module name is defined more than once"
            target.candidates = sorted(p or f"{raw} (namespace)" for p in paths)
            return target
        target.status, target.match = STATUS_MATCHED, "module"
        target.seeds.add(raw)
        target.seeds.update(s.id for s in index.by_module.get(raw, ()))
        target.modules.add(raw)
        return target
    ids = [raw] if raw in index.symbols else index.by_name.get(raw, [])
    if ids:
        if len(ids) > 1:
            target.reason = "the symbol is defined more than once; use its id"
            target.candidates = sorted(ids)
            return target
        target.status, target.match = STATUS_MATCHED, "symbol"
        target.seeds.update(index.nested(ids[0]))
        target.modules.add(index.module_of(ids[0]))
        return target
    if root is not None and path and (root / path).is_file():
        target.status = STATUS_NOT_ANALYSED
        target.reason = "the file exists but is not part of the structure"
        return target
    target.reason = "no file, module or symbol has this name"
    return target


def _changed_path(index: _Index, path: str, root: Path | None) -> _Target:
    """One path reported by git. It is never an error: it did change.

    مسیری که git گزارش کرده؛ هرگز خطا نیست، چون واقعاً تغییر کرده است.
    """
    target = _Target(input=path, status=STATUS_NOT_ANALYSED)
    if path in index.files:
        _seed_file(index, target, path)
    elif root is not None and not (root / path).exists():
        target.reason = "removed; its former referrers are unknown (referrers_unknown)"
    else:
        target.reason = "not part of the structure"
    return target


def _change_set(
    index: _Index,
    paths: Sequence[str],
    comparison: Mapping[str, Any] | None,
    root: Path | None,
) -> tuple[list[_Target], dict[str, str]]:
    """The targets of a change set and how they were seeded (section 4.2).

    With a structural comparison the seeds are the reported symbols. A path stays
    file-wide when it is uncertain or when no symbol in it is reported, because a
    change of module-level code is not visible on any symbol.

    با مقایسه‌ی ساختاری، seedها نمادهای تغییرکرده‌اند؛ مسیر نامطمئن یا بدون نماد
    تغییرکرده در سطح فایل می‌ماند تا چیزی از قلم نیفتد.
    """
    verdict = str(comparison.get("verdict", "")) if comparison is not None else ""
    seeding = {"mode": SEEDING_FILES, "comparison_verdict": verdict}
    if comparison is None or verdict in _FILE_WIDE_VERDICTS:
        return [_changed_path(index, p, root) for p in sorted(set(paths))], seeding

    seeding["mode"] = SEEDING_SYMBOLS
    uncertain = {str(item["path"]) for item in comparison.get("uncertain_paths", ())}
    changed: dict[str, set[str]] = defaultdict(set)
    removed: set[str] = set()
    for entry in comparison.get("changes", {}).get("symbols", ()):
        if entry["status"] in _SEED_STATUSES:
            for symbol_id in entry["new"]:
                symbol = index.symbols.get(symbol_id)
                if symbol is not None:
                    changed[symbol.path].add(symbol_id)
        elif entry["status"] == REMOVED:
            removed.add(f"{entry['path']}:{entry['qualname']}")

    targets: list[_Target] = []
    every_path = set(paths) | set(changed) | (uncertain & set(index.files))
    for path in sorted(every_path):
        if path in uncertain or path not in changed:
            target = _changed_path(index, path, root)
            if path in uncertain:
                target.reason = "uncertain in the comparison; the whole file is used"
            targets.append(target)
            continue
        ids = changed[path]
        target = _Target(input=path, status=STATUS_MATCHED, match=SEEDING_SYMBOLS)
        target.seeds = set(ids)
        target.modules = {index.module_of(symbol_id) for symbol_id in ids}
        targets.append(target)
    targets.extend(
        _Target(
            input=name,
            status=STATUS_NOT_ANALYSED,
            reason="removed symbol; its former referrers are unknown",
        )
        for name in sorted(removed)
    )
    return targets, seeding


def _links(data: StructureData) -> list[_Link]:
    links: list[_Link] = []
    for edge in data.edges:
        if (
            edge.target_class != TARGET_INTERNAL
            or edge.confidence == CONF_UNKNOWN
            or not edge.target
        ):
            continue
        links.append(
            _Link(
                edge.source,
                edge.target,
                EDGE_IMPORT,
                edge.confidence,
                tuple(edge.flags),
                edge.location,
                edge.evidence,
            )
        )
    for relation in data.relations:
        if relation.confidence == CONF_UNKNOWN or not relation.target:
            continue
        links.append(
            _Link(
                relation.source,
                relation.target,
                relation.kind,
                relation.confidence,
                tuple(relation.flags),
                relation.location,
                relation.evidence,
            )
        )
    # pytest loads a conftest for the tests below it; that is a convention, not an
    # import, so the link is only probable.
    # pytest طبق قرارداد conftest را بار می‌کند؛ import نیست، پس فقط «محتمل» است.
    modules = {f.path: f.module for f in data.files if f.module}
    for test, fixture in conftest_pairs(data):
        links.append(
            _Link(
                modules.get(test, test),
                modules.get(fixture, fixture),
                METHOD_CONFTEST,
                CONF_PROBABLE,
                (),
                SourceLocation(test, 0, 0, 0, 0),
                METHOD_CONFTEST,
            )
        )
    return sorted(links, key=_Link.order)


def _walk(
    reverse: Mapping[str, Sequence[_Link]],
    seeds: Iterable[str],
    *,
    definite_only: bool,
) -> tuple[dict[str, int], dict[str, _Link]]:
    """Breadth-first walk against the dependency direction.

    Returns the hop count of every reached node and the first link of its shortest
    path (the smallest by `_Link.order` among equals). Linear in the links.

    پیمایش سطح‌به‌سطح برخلاف جهت وابستگی؛ کوتاه‌ترین مسیر قطعی و تکرارپذیر.
    """
    hops = dict.fromkeys(seeds, 0)
    via: dict[str, _Link] = {}
    frontier = sorted(hops)
    level = 0
    while frontier:
        level += 1
        found: dict[str, _Link] = {}
        for node in frontier:
            for link in reverse.get(node, ()):
                if link.source in hops:
                    continue
                if definite_only and link.confidence != CONF_DEFINITE:
                    continue
                best = found.get(link.source)
                if best is None or link.order() < best.order():
                    found[link.source] = link
        for source, link in found.items():
            hops[source] = level
            via[source] = link
        frontier = sorted(found)
    return hops, via


def _witness(
    index: _Index, node: str, via: Mapping[str, _Link]
) -> tuple[list[dict[str, Any]], list[str]]:
    path: list[dict[str, Any]] = []
    flags: set[str] = set()
    while node in via:
        link = via[node]
        flags.update(link.flags)
        path.append(
            {
                "kind": link.kind,
                "from": index.describe(link.source)["name"],
                "to": index.describe(link.target)["name"],
                "confidence": link.confidence,
                "flags": list(link.flags),
                "path": link.location.path,
                "line": link.location.line,
                "evidence": link.evidence,
            }
        )
        node = link.target
    return path, sorted(flags)


def _unknown_links(
    data: StructureData,
    index: _Index,
    modules: set[str],
    symbol_seeds: set[str],
    reached: set[str],
) -> list[dict[str, Any]]:
    """Unresolved links that could name a seed (section 4.4). They are not impact.

    پیوندهای حل‌نشده‌ای که ممکن است به هدف اشاره کنند؛ «اثر» به حساب نمی‌آیند.
    """
    found: dict[tuple[str, str, int, str], dict[str, Any]] = {}

    def add(source: str, reason: str, name: str, location: SourceLocation) -> None:
        if source in reached:
            return
        found[(source, location.path, location.line, reason)] = {
            "source": index.describe(source)["name"],
            "reason": reason,
            "name": name,
            "path": location.path,
            "line": location.line,
        }

    for edge in data.edges:
        if edge.target_class == TARGET_INTERNAL_UNRESOLVED:
            if any(
                edge.requested == m or edge.requested.startswith(f"{m}.")
                for m in modules
            ):
                add(edge.source, "unresolved_import", edge.requested, edge.location)
        elif (
            FLAG_STAR in edge.flags
            and edge.target_class == TARGET_INTERNAL
            and edge.target in modules
        ):
            add(edge.source, "star_import", edge.target, edge.location)

    # Dunder names are skipped: an unresolved `__init__` says nothing about a seed.
    # نام‌های dunder کنار گذاشته می‌شوند؛ `__init__` حل‌نشده چیزی درباره‌ی هدف نمی‌گوید.
    names = {
        index.symbols[s].name
        for s in symbol_seeds
        if not (
            index.symbols[s].name.startswith("__")
            and index.symbols[s].name.endswith("__")
        )
    }
    for relation in data.relations:
        if relation.confidence != CONF_UNKNOWN:
            continue
        if relation.target_name.rpartition(".")[2] in names:
            add(
                relation.source,
                "unresolved_name",
                relation.target_name,
                relation.location,
            )
    return [found[key] for key in sorted(found)]


def _limits(data: StructureData) -> dict[str, Any]:
    states = Counter(f.provenance.completeness for f in data.files)
    reasons = data.sites.get("untracked_by_reason", {})
    return {
        "files_partial": states[COMPLETENESS_PARTIAL],
        "files_failed": states[COMPLETENESS_FAILED],
        "files_skipped_size": states[COMPLETENESS_SKIPPED_SIZE],
        "files_with_dynamic_constructs": sum(
            1 for f in data.files if LIM_DYNAMIC in f.provenance.limitations
        ),
        "dynamic_imports": sum(
            1 for e in data.edges if e.target_class == TARGET_DYNAMIC
        ),
        "untracked_sites": int(data.sites.get("untracked", 0)),
        "untracked_by_reason": {key: reasons[key] for key in sorted(reasons)},
        "statement": LIMIT_TEXT,
    }


def analyze_impact(
    data: StructureData,
    targets: Sequence[str] = (),
    *,
    changed_paths: Sequence[str] | None = None,
    since: str | None = None,
    comparison: Mapping[str, Any] | None = None,
    root: Path | None = None,
) -> dict[str, Any]:
    """The impact of `targets` and of `changed_paths` (the files git lists).

    The result is plain JSON data and the same for the same structure and targets.

    نتیجه داده‌ی ساده‌ی JSON است و برای ورودی یکسان همیشه یکسان.
    """
    index = _Index(data)
    resolved = [_resolve(index, raw, root) for raw in dict.fromkeys(targets)]
    seeding = {"mode": SEEDING_FILES, "comparison_verdict": ""}
    if changed_paths is not None:
        changed, seeding = _change_set(index, changed_paths, comparison, root)
        resolved += changed
    seeds = {node for target in resolved for node in target.seeds}
    modules = {name for target in resolved for name in target.modules}

    reverse: dict[str, list[_Link]] = defaultdict(list)
    for link in _links(data):
        reverse[link.target].append(link)
    sure_hops, sure_via = _walk(reverse, seeds, definite_only=True)
    all_hops, all_via = _walk(reverse, seeds, definite_only=False)

    impacted: list[dict[str, Any]] = []
    classes: dict[str, str] = {}
    for node in sorted(set(all_hops) - seeds):
        if node in sure_hops:
            hops, via = sure_hops[node], sure_via
            cls = CLASS_DIRECT if hops == 1 else CLASS_TRANSITIVE
        else:
            hops, via, cls = all_hops[node], all_via, CLASS_PROBABLE
        path, flags = _witness(index, node, via)
        classes[node] = cls
        impacted.append(
            {
                **index.describe(node),
                "class": cls,
                "hops": hops,
                "flags": flags,
                "witness": path,
            }
        )
    order = {CLASS_DIRECT: 0, CLASS_TRANSITIVE: 1, CLASS_PROBABLE: 2}
    impacted.sort(key=lambda e: (order[e["class"]], e["hops"], e["name"], e["id"]))

    # A module is affected when it, or a symbol in it, is a seed or is impacted.
    # ماژول وقتی متأثر است که خودش یا یکی از نمادهایش هدف یا متأثر باشد.
    affected: dict[str, str] = {}
    for node, cls in classes.items():
        module = index.module_of(node)
        if module not in affected or order[cls] < order[affected[module]]:
            affected[module] = cls
    affected.update(dict.fromkeys(modules, "seed"))
    entry_points = []
    for entry in data.entry_points:
        module = index.module_of(entry.resolved) if entry.resolved else ""
        if module in affected:
            entry_points.append(
                {
                    "type": entry.type,
                    "name": entry.name,
                    "target": entry.target,
                    "module": module,
                    "impact": affected[module],
                    "confidence": entry.confidence,
                }
            )
    entry_points.sort(key=lambda e: (e["type"], e["name"], e["target"]))

    # A module where only some symbols are seeds: importing it is weaker evidence.
    # ماژولی که فقط بعضی نمادهایش seed است: import آن شاهد ضعیف‌تری است.
    symbol_modules = {
        module
        for target in resolved
        if target.match in ("symbol", SEEDING_SYMBOLS)
        for module in target.modules
    }
    seed_paths = {index.describe(n)["path"] for n in seeds}

    counts = Counter(classes.values())
    return {
        "schema": IMPACT_SCHEMA,
        "since": since,
        "seeding": seeding,
        "targets": [t.payload() for t in resolved],
        "seeds": sorted((index.describe(n) for n in seeds), key=lambda d: d["name"]),
        "counts": {
            name: counts[name]
            for name in (CLASS_DIRECT, CLASS_TRANSITIVE, CLASS_PROBABLE)
        },
        "impacted": impacted,
        "unknown_links": _unknown_links(
            data,
            index,
            modules,
            {n for n in seeds if n in index.symbols},
            seeds | set(classes),
        ),
        "entry_points": entry_points,
        "tests": map_tests(data, impacted, seed_paths, symbol_modules),
        "limits": _limits(data),
    }
