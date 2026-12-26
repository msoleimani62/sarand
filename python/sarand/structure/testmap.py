"""Static test mapping (R14-B slice B3, docs/R14B_PLAN.md section 5).

It says which test files have a static path to the changed code. It never says that
code is covered or tested: no test is run and no coverage is read.

نگاشت ایستای تست: کدام فایل‌های تست مسیر ایستا به کد تغییرکرده دارند؛ «پوشش» نیست.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection, Mapping, Sequence
from pathlib import PurePosixPath
from typing import Any

from sarand.structure.model import (
    COMPLETENESS_FULL,
    CONF_DEFINITE,
    CONF_PROBABLE,
    CONF_UNKNOWN,
    EP_TEST_ROOT,
    TARGET_INTERNAL,
    TARGET_STDLIB,
    StructureData,
)

METHOD_CONFTEST = "pytest-conftest"
STRONG = "strong"
PROBABLE = "probable"
CONFTEST = "conftest.py"
TEST_DIRS = frozenset({"tests", "test"})
STATEMENT = "Tests with a static path to the changed code. This is not coverage."
NO_PATH_STATEMENT = "no static path from any test file"
# Standard modules that run or load code where no import or call can be followed.
# ماژول‌هایی که کد را طوری اجرا یا بار می‌کنند که قابل دنبال‌کردن نیست.
_OPAQUE = frozenset({"importlib", "multiprocessing", "runpy", "subprocess"})


def find_test_files(data: StructureData) -> dict[str, dict[str, str]]:
    """Test files with the evidence for calling them tests (section 5.1).

    فایل‌های تست همراه شاهدِ «تست بودن».
    """
    roots = sorted(
        entry.resolved.strip("/")
        for entry in data.entry_points
        if entry.type == EP_TEST_ROOT and entry.resolved
    )
    found: dict[str, dict[str, str]] = {}
    for item in data.files:
        path = PurePosixPath(item.path)
        if path.name == CONFTEST:
            continue
        if any(item.path == r or item.path.startswith(f"{r}/") for r in roots):
            confidence, evidence = CONF_DEFINITE, "under a pytest testpaths root"
        elif path.name.startswith("test_") or path.name.endswith("_test.py"):
            confidence, evidence = CONF_PROBABLE, "pytest file naming"
        elif TEST_DIRS.intersection(path.parts[:-1]):
            confidence, evidence = CONF_PROBABLE, "under a test directory"
        else:
            continue
        found[item.path] = {"confidence": confidence, "evidence": evidence}
    return found


def uses_pytest(data: StructureData) -> bool:
    """True when the project declares or configures pytest.

    اگر پروژه pytest را اعلام یا تنظیم کرده باشد `True`.
    """
    return any(e.type == EP_TEST_ROOT for e in data.entry_points) or any(
        ref.name == "pytest" for ref in data.externals
    )


def conftest_pairs(data: StructureData) -> list[tuple[str, str]]:
    """(test file, conftest file) pairs that pytest connects by convention.

    جفت‌های (فایل تست، conftest) که pytest طبق قرارداد به هم وصل می‌کند.
    """
    if not uses_pytest(data):
        return []
    fixtures = {
        PurePosixPath(f.path).parent: f.path
        for f in data.files
        if PurePosixPath(f.path).name == CONFTEST
    }
    return [
        (test, fixtures[parent])
        for test in sorted(find_test_files(data))
        for parent in PurePosixPath(test).parents
        if parent in fixtures
    ]


def _paths_by_node(data: StructureData) -> dict[str, str]:
    """The file of every module name, symbol id and file node.

    فایلِ هر نام ماژول، شناسه‌ی نماد و گره‌ی فایل.
    """
    paths = {f.path: f.path for f in data.files}
    paths.update({f.module: f.path for f in data.files if f.module})
    paths.update({s.id: s.path for s in data.symbols})
    return paths


def _test_links(
    data: StructureData, tests: Collection[str]
) -> dict[str, list[tuple[str, str, int]]]:
    """Known links of each test file that leave the file: (target, confidence, line).

    پیوندهای شناخته‌شده‌ی هر فایل تست به بیرون از خودش.
    """
    paths = _paths_by_node(data)
    links: dict[str, list[tuple[str, str, int]]] = defaultdict(list)
    known = [
        (e.source, e.target, e.confidence, e.location.line)
        for e in data.edges
        if e.target_class == TARGET_INTERNAL
    ]
    known += [
        (r.source, r.target, r.confidence, r.location.line) for r in data.relations
    ]
    for origin, target, confidence, line in known:
        source = paths.get(origin, "")
        if (
            source in tests
            and target
            and confidence != CONF_UNKNOWN
            and paths.get(target, "") not in ("", source)
        ):
            links[source].append((target, confidence, line))
    return links


def map_tests(
    data: StructureData,
    impacted: Sequence[Mapping[str, Any]],
    seed_paths: Collection[str],
    symbol_modules: Collection[str],
) -> dict[str, Any]:
    """The `tests` block of an impact result (section 5.2).

    `impacted` is the impact list, `seed_paths` the files that hold a seed and
    `symbol_modules` the modules in which only some symbols are seeds.

    بلوک `tests` نتیجه‌ی تحلیل اثر.
    """
    tests = find_test_files(data)
    links = _test_links(data, tests)
    incomplete = {
        f.path for f in data.files if f.provenance.completeness != COMPLETENESS_FULL
    }
    by_path: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for entity in impacted:
        by_path[entity["path"]].append(entity)

    mapped: dict[str, list[dict[str, Any]]] = {STRONG: [], PROBABLE: []}
    changed: list[str] = []
    unassociated: list[str] = []
    for path, evidence in sorted(tests.items()):
        if path in seed_paths:
            changed.append(path)
            continue
        entry: dict[str, Any] = {
            "path": path,
            **evidence,
            "incomplete": path in incomplete,
        }
        found = by_path.get(path, [])
        sure = [e for e in found if e["class"] != PROBABLE]
        if found:
            best = min(sure or found, key=lambda e: (e["hops"], e["id"]))
            entry["witness"] = best["witness"]
            mapped[STRONG if sure else PROBABLE].append(entry)
            continue
        imports = sorted(
            (target, line)
            for target, confidence, line in links.get(path, ())
            if target in symbol_modules and confidence == CONF_DEFINITE
        )
        if imports:
            entry["witness"] = []
            entry["imports_changed_module"] = imports[0][0]
            mapped[PROBABLE].append(entry)
        elif path not in links:
            unassociated.append(path)

    # A matching name is shown to a person and is never counted.
    # هم‌نامی فقط نمایش داده می‌شود و هرگز شمرده نمی‌شود.
    stems = {PurePosixPath(p).stem: p for p in sorted(seed_paths) if p not in tests}
    hints = [
        {"test": path, "source": stems[name]}
        for path in sorted(tests)
        if (
            name := PurePosixPath(path).stem.removeprefix("test_").removesuffix("_test")
        )
        in stems
    ]
    # Tests with no path that start processes or load code by name: the analysis
    # cannot say whether they reach the change, so they are named, never classed.
    # تست‌های بدون مسیر که پردازه اجرا می‌کنند؛ فقط نام برده می‌شوند، دسته‌بندی نه.
    placed = {e["path"] for group in mapped.values() for e in group} | set(changed)
    opaque = _opaque_imports(data)
    cannot_follow = [
        {"path": path, "imports": opaque[path]}
        for path in sorted(tests)
        if seed_paths and path in opaque and path not in placed
    ]
    return {
        "statement": STATEMENT,
        "test_files": len(tests),
        "changed": changed,
        "strong": mapped[STRONG],
        "probable": mapped[PROBABLE],
        "unassociated": unassociated,
        "cannot_follow": cannot_follow,
        "incomplete": sorted(incomplete.intersection(tests)),
        "name_hints": hints,
    }


def _opaque_imports(data: StructureData) -> dict[str, list[str]]:
    """File path -> the modules it imports that hide what gets executed.

    مسیر فایل به ماژول‌هایی که اجرای پشت آن‌ها پنهان می‌ماند.
    """
    paths = _paths_by_node(data)
    found: dict[str, set[str]] = defaultdict(set)
    for edge in data.edges:
        name = edge.requested.partition(".")[0]
        if edge.target_class == TARGET_STDLIB and name in _OPAQUE:
            found[paths.get(edge.source, edge.source)].add(name)
    return {path: sorted(names) for path, names in found.items()}


def modules_without_test_path(data: StructureData) -> dict[str, Any]:
    """Source modules by how any test file reaches them (section 5.4).

    ماژول‌های سورس بر اساس اینکه هیچ فایل تستی به آن‌ها می‌رسد یا نه.
    """
    tests = find_test_files(data)
    graph: dict[str, list[tuple[str, bool]]] = defaultdict(list)
    paths = _paths_by_node(data)
    for edge in data.edges:
        if edge.target_class == TARGET_INTERNAL and edge.confidence != CONF_UNKNOWN:
            source = paths.get(edge.source, edge.source)
            target = paths.get(edge.target, "")
            graph[source].append((target, edge.confidence == CONF_DEFINITE))
    for test, fixture in conftest_pairs(data):
        graph[test].append((fixture, False))

    files = {f.path for f in data.files}

    def packages(path: str) -> list[str]:
        # Importing a module runs the `__init__.py` of every package around it.
        # import یک ماژول، `__init__.py` همه‌ی پکیج‌های بالادست را هم اجرا می‌کند.
        inits = (str(p / "__init__.py") for p in PurePosixPath(path).parents)
        return [name for name in inits if name in files and name != path]

    def reach(definite_only: bool) -> set[str]:
        seen = set(tests)
        pending = list(tests)
        while pending:
            for target, sure in graph.get(pending.pop(), ()):
                if not target or (definite_only and not sure):
                    continue
                for name in (target, *packages(target)):
                    if name not in seen:
                        seen.add(name)
                        pending.append(name)
        return seen

    sources = {
        f.module: f.path
        for f in data.files
        if f.module and f.path not in tests and PurePosixPath(f.path).name != CONFTEST
    }
    # Without a single test file the lists would only repeat the module list.
    # بدون هیچ فایل تست، فهرست‌ها فقط تکرار فهرست ماژول‌ها می‌شدند.
    if not tests:
        sources = {}
    anyway, surely = reach(False), reach(True)
    return {
        "statement": NO_PATH_STATEMENT,
        "test_files": len(tests),
        "no_test_path": sorted(m for m, p in sources.items() if p not in anyway),
        "probable_only": sorted(
            m for m, p in sources.items() if p in anyway and p not in surely
        ),
    }
