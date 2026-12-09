"""Review sample of the relations made by type inference (R14-B slice A).

Builds the structure of a project twice, with type inference off and with the full
level (annotations and constructor calls), and reports: that the second result only adds
relations (the superset property), how many were added, of which kind and by which
method, how the `local_binding` count moved, and the build time of each. Then it draws
a seeded random sample of the added relations (all of them, or one method with
`--method`) and, for every row, prints the line the type came from (the annotation or
the constructor call) and the line of the use, so a reviewer can judge whether the
target is the member of the class that line names.

The sample is a function of the tree and the seed only (the added relations are sorted
by location, then drawn with `random.Random(seed)`). One reviewer and a small sample
give an estimate, not a rate.

Usage:
    python scripts/structure_eval_types.py PROJECT --out FILE.tsv [--seed 14]
        [--sample 50] [--method annotation-type|constructor-type]

The TSV has a `verdict` and a `note` column first (empty, for the reviewer) and the
evidence last, so no line ends in a tab.

نمونه‌ی بازبینی رابطه‌هایی که استنتاج نوع می‌سازد؛ هر ردیف annotation و محل استفاده را نشان می‌دهد.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

from sarand.structure import build_structure
from sarand.structure.model import INFERRED_METHODS, Relation, StructureData
from sarand.structure.resolve import TYPE_INFERENCE_CONSTRUCTOR, TYPE_INFERENCE_OFF

SKIPPED_DIRS = frozenset(
    {".git", "__pycache__", "node_modules", "target", ".venv", "venv", ".tox", "build"}
)
SIZE_LIMIT = 1_000_000
HEADER = (
    "verdict",
    "note",
    "row",
    "use",
    "kind",
    "source",
    "target",
    "type_source",
    "evidence",
)
_NOTE = re.compile(
    r"type of `([^`]+)` from the (?:annotation|constructor call) at (.+):(\d+)$"
)


def collect(root: Path) -> list[Path]:
    """Every file below `root` (relative paths) that is not over the size limit."""
    included: list[Path] = []
    for current, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIPPED_DIRS)
        for name in sorted(names):
            path = Path(current, name)
            if path.stat().st_size <= SIZE_LIMIT:
                included.append(path.relative_to(root))
    return included


def _key(relation: Relation) -> tuple[Any, ...]:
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


def _run(
    root: Path, files: list[Path], level: str
) -> tuple[StructureData, list[tuple[str, str, str]], float]:
    untracked: list[tuple[str, str, str]] = []
    started = time.perf_counter()
    data = build_structure(root, files, untracked=untracked, type_inference=level)
    return data, untracked, time.perf_counter() - started


def _line(root: Path, cache: dict[str, list[str]], rel: str, number: int) -> str:
    if rel not in cache:
        try:
            cache[rel] = (root / rel).read_text(encoding="utf-8").splitlines()
        except OSError:
            cache[rel] = []
    lines = cache[rel]
    return lines[number - 1].strip() if 0 < number <= len(lines) else ""


def _clean(text: str) -> str:
    return " ".join(text.replace("\t", " ").split())


def evaluate(
    root: Path, seed: int, sample: int, out: Path, method: str = ""
) -> dict[str, Any]:
    """Compare the two levels, write the TSV, return the summary."""
    files = collect(root)
    off, off_untracked, off_seconds = _run(root, files, TYPE_INFERENCE_OFF)
    on, on_untracked, on_seconds = _run(root, files, TYPE_INFERENCE_CONSTRUCTOR)
    off_keys = {_key(r) for r in off.relations}
    on_keys = {_key(r) for r in on.relations}
    added = [r for r in on.relations if _key(r) not in off_keys]
    others_equal = all(
        getattr(off, name) == getattr(on, name)
        for name in ("symbols", "edges", "cycles", "entry_points", "files")
    )
    pool = [r for r in added if not method or r.resolution_method == method]
    drawn = random.Random(seed).sample(  # nosec B311
        sorted(pool, key=lambda r: (r.location.path, r.location.line, r.location.col)),
        min(sample, len(pool)),
    )
    names = {s.id: f"{s.module}:{s.qualname}" for s in on.symbols}
    cache: dict[str, list[str]] = {}
    rows = ["\t".join(HEADER)]
    for number, relation in enumerate(drawn, start=1):
        match = _NOTE.match(relation.note)
        annotation = ""
        if match is not None:
            annotation = _line(root, cache, match.group(2), int(match.group(3)))
        use = f"{relation.location.path}:{relation.location.line}"
        rows.append(
            "\t".join(
                (
                    "",
                    "",
                    str(number),
                    use,
                    relation.kind,
                    names.get(relation.source, relation.source),
                    relation.target_name,
                    _clean(annotation),
                    _clean(relation.evidence),
                )
            )
        )
    out.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return {
        "files": len(files),
        "symbols": len(on.symbols),
        "relations_off": len(off.relations),
        "relations_on": len(on.relations),
        "added": len(added),
        "added_by_kind": dict(Counter(r.kind for r in added)),
        "superset": off_keys <= on_keys,
        "added_by_method": dict(Counter(r.resolution_method for r in added)),
        "added_all_inferred": all(
            r.resolution_method in INFERRED_METHODS for r in added
        ),
        "added_all_probable": all(r.confidence == "probable" for r in added),
        "other_records_equal": others_equal,
        "local_binding_off": sum(1 for r in off_untracked if r[0] == "local_binding"),
        "local_binding_on": sum(1 for r in on_untracked if r[0] == "local_binding"),
        "seconds_off": round(off_seconds, 3),
        "seconds_on": round(on_seconds, 3),
        "seed": seed,
        "method": method or "all",
        "pool": len(pool),
        "sample_rows": len(drawn),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("project", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=14)
    parser.add_argument("--sample", type=int, default=50)
    parser.add_argument("--method", choices=INFERRED_METHODS, default="")
    args = parser.parse_args(argv)
    root = args.project.resolve()
    if not root.is_dir():
        print(f"not a directory: {root}", file=sys.stderr)
        return 2
    summary = evaluate(root, args.seed, args.sample, args.out, args.method)
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
