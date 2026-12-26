"""Rows for `--architecture` and `--impact` in the readable formats (R14-B slice B6).

Markdown, HTML and text show the same blocks; no format computes its own numbers.
The JSON report holds everything, so every cut list says how much it left out.

ردیف‌های معماری و تحلیل اثر برای قالب‌های خواندنی؛ همه‌ی قالب‌ها یک داده را نشان می‌دهند.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from sarand.models.results import ReportData

VIEW_ROWS = 20
ARCHITECTURE_NOTE = (
    "Measurements of the module graph. A finding is an observation, not a verdict, and "
    "changes no score or exit code."
)
IMPACT_NOTE = (
    'What depends on the targets, from static analysis. Impact means "uses", not '
    '"breaks"; tests listed here have a static path, which is not coverage.'
)


@dataclass(frozen=True)
class Table:
    """One cut list: the shown rows and how many there are in all.

    یک فهرست بریده‌شده: ردیف‌های نمایش‌داده‌شده و تعداد کل.
    """

    title: str
    columns: tuple[str, ...]
    rows: list[tuple[str, ...]]
    total: int

    @property
    def omitted(self) -> str:
        hidden = self.total - len(self.rows)
        return f"{hidden} more not shown (see the JSON report)." if hidden else ""


@dataclass(frozen=True)
class Block:
    title: str
    note: str
    lines: list[str]
    tables: list[Table]


def _table(
    title: str, columns: tuple[str, ...], rows: Sequence[tuple[str, ...]]
) -> Table:
    return Table(title, columns, list(rows[:VIEW_ROWS]), len(rows))


def _non_empty(tables: Iterable[Table]) -> list[Table]:
    return [table for table in tables if table.total]


def architecture_block(data: ReportData) -> Block | None:
    """The `--architecture` section, or `None` when it was not asked.

    بخش معماری؛ اگر خواسته نشده باشد `None`.
    """
    found = data.structure_architecture
    if found is None:
        return None
    test_paths = found["test_paths"]
    lines = [
        (
            f"Modules: {found['basis']['modules']}, packages: "
            f"{found['basis']['packages']}, findings: {found['summary']['findings']}"
        ),
        *(f"{rule}: {count}" for rule, count in found["summary"]["by_rule"].items()),
        (
            f"Test files: {test_paths['test_files']}; modules with no static path from a "
            f"test: {len(test_paths['no_test_path'])}; only a probable path: "
            f"{len(test_paths['probable_only'])}"
        ),
    ]
    lines.extend(f"Limit: {text}" for text in found["limits"])
    findings = [
        (
            item["rule"],
            ", ".join(item["entities"]),
            item["title"],
            item["confidence"],
        )
        for item in found["findings"]
    ]
    depended = sorted(found["modules"], key=lambda m: (-m["fan_in"], m["name"]))
    return Block(
        "Architecture",
        ARCHITECTURE_NOTE,
        lines,
        _non_empty(
            [
                _table(
                    "Findings", ("Rule", "Entities", "What", "Confidence"), findings
                ),
                _table(
                    "Most depended on modules",
                    ("Module", "Used by", "Uses"),
                    [
                        (m["name"], str(m["fan_in"]), str(m["fan_out"]))
                        for m in depended
                        if m["fan_in"]
                    ],
                ),
                _table(
                    "Modules with no static test path",
                    ("Module",),
                    [(name,) for name in test_paths["no_test_path"]],
                ),
            ]
        ),
    )


def _via(entity: dict[str, Any]) -> str:
    """The first step of the witness path.

    گام اول مسیر شاهد.
    """
    if not entity.get("witness"):
        module = entity.get("imports_changed_module", "")
        return f"imports {module}" if module else ""
    step = entity["witness"][0]
    where = f"{step['path']}:{step['line']}" if step["line"] else step["path"]
    return f"{step['kind']} {step['to']} ({where})"


def impact_block(data: ReportData) -> Block | None:
    """The `--impact` section, or `None` when it was not asked.

    بخش تحلیل اثر؛ اگر خواسته نشده باشد `None`.
    """
    found = data.structure_impact
    if found is None:
        return None
    counts, tests, limits = found["counts"], found["tests"], found["limits"]
    since = f" since {found['since']}" if found["since"] else ""
    lines = [
        (
            f"Impact{since}: {counts['direct']} direct, {counts['transitive']} "
            f"transitive, {counts['probable']} probable; {len(found['seeds'])} seed(s), "
            f"seeding by {found['seeding']['mode']}"
        ),
        (
            f"Tests with a static path: {len(tests['strong'])} strong, "
            f"{len(tests['probable'])} probable, of {tests['test_files']} test file(s)"
        ),
        f"Unresolved links that could name a target: {len(found['unknown_links'])}",
        (
            f"Not analysed: {limits['files_partial']} partial, {limits['files_failed']} "
            f"failed, {limits['files_skipped_size']} too large, "
            f"{limits['untracked_sites']} untracked site(s), "
            f"{limits['dynamic_imports']} dynamic import(s)"
        ),
        f"Limit: {limits['statement']}",
    ]
    skipped = [
        (t["input"], t["status"], t["reason"])
        for t in found["targets"]
        if t["status"] != "matched"
    ]
    impacted = [
        (e["name"], e["class"], str(e["hops"]), _via(e)) for e in found["impacted"]
    ]
    test_rows = [
        (e["path"], strength, _via(e))
        for strength in ("strong", "probable")
        for e in tests[strength]
    ]
    return Block(
        "Change impact",
        IMPACT_NOTE,
        lines,
        _non_empty(
            [
                _table("Targets not matched", ("Target", "Status", "Why"), skipped),
                _table("Dependents", ("Name", "Class", "Hops", "Via"), impacted),
                _table("Tests to look at", ("Test file", "Path", "Via"), test_rows),
                _table(
                    "Tests that cannot be followed",
                    ("Test file", "Imports"),
                    [
                        (e["path"], ", ".join(e["imports"]))
                        for e in tests["cannot_follow"]
                    ],
                ),
                _table(
                    "Entry points reached",
                    ("Type", "Name", "Impact"),
                    [
                        (e["type"], e["name"], e["impact"])
                        for e in found["entry_points"]
                    ],
                ),
                _table(
                    "Unresolved links",
                    ("Source", "Reason", "Name"),
                    [
                        (u["source"], u["reason"], u["name"])
                        for u in found["unknown_links"]
                    ],
                ),
            ]
        ),
    )


def analysis_blocks(data: ReportData) -> list[Block]:
    blocks = (architecture_block(data), impact_block(data))
    return [block for block in blocks if block is not None]


def analysis_lines(data: ReportData) -> list[str]:
    """One line per block for the plain-text report.

    یک خط برای هر بخش در گزارش متنی.
    """
    lines: list[str] = []
    if data.structure_architecture is not None:
        found = data.structure_architecture
        lines.append(
            f"Architecture: {found['summary']['findings']} finding(s), "
            f"{len(found['test_paths']['no_test_path'])} module(s) without a static "
            "test path -- see full report"
        )
    if data.structure_impact is not None:
        counts = data.structure_impact["counts"]
        tests = data.structure_impact["tests"]
        lines.append(
            f"Impact: {counts['direct']} direct, {counts['transitive']} transitive, "
            f"{counts['probable']} probable; tests with a static path: "
            f"{len(tests['strong'])} strong, {len(tests['probable'])} probable "
            "(not coverage) -- see full report"
        )
    return lines
