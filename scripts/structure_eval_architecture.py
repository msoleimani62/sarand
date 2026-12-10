"""Review sample of the architecture findings (R14-B slice B1).

Builds the structure of a project and its architecture result, then:

1. recounts fan-in and fan-out of **every** module from the raw import edges, without
   the graph code, and reports how many modules disagree (it must be 0);
2. writes every finding of the rules `ARCH-CYCLE`, `ARCH-PACKAGE-CYCLE` and
   `ARCH-LAYER`, and a seeded random sample (`random.Random(seed)`) of at most
   `--sample` findings of each other rule, to a TSV with a `verdict` and a `note`
   column first (empty, for the reviewer) and the evidence last, so no line ends in a
   tab. A row is judged on two questions: is the claim true of the graph (the evidence
   shows it), and would a maintainer look at it.

One reviewer and a small sample give an estimate of usefulness, not a rate.

Usage:
    python scripts/structure_eval_architecture.py PROJECT --out FILE.tsv [--seed 14]
        [--sample 50]

نمونه‌ی بازبینی یافته‌های معماری: شمارش دوباره‌ی fan-in و fan-out از یال‌های خام و نمونه‌ی
یافته‌ها با seed ثابت برای قضاوت دستی.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from sarand.core.architecture_config import load_layers
from sarand.structure import build_structure
from sarand.structure.architecture import analyze_architecture
from sarand.structure.model import CONF_UNKNOWN, TARGET_INTERNAL, StructureData

SKIPPED_DIRS = frozenset(
    {".git", "__pycache__", "node_modules", "target", ".venv", "venv", ".tox", "build"}
)
SIZE_LIMIT = 1_000_000
ALWAYS = ("ARCH-CYCLE", "ARCH-PACKAGE-CYCLE", "ARCH-LAYER")
HEADER = (
    "verdict",
    "note",
    "rule",
    "severity",
    "confidence",
    "entities",
    "claim",
    "evidence",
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


def recount(data: StructureData) -> dict[str, tuple[int, int]]:
    """Distinct fan-in and fan-out of every module from the raw internal edges."""
    into: dict[str, set[str]] = defaultdict(set)
    out: dict[str, set[str]] = defaultdict(set)
    for edge in data.edges:
        if edge.target_class != TARGET_INTERNAL or edge.confidence == CONF_UNKNOWN:
            continue
        if not edge.target or edge.source == edge.target:
            continue
        out[edge.source].add(edge.target)
        into[edge.target].add(edge.source)
    return {m.name: (len(into[m.name]), len(out[m.name])) for m in data.modules}


def _clean(text: str) -> str:
    return " ".join(str(text).replace("\t", " ").split())


def _evidence(finding: dict[str, Any]) -> str:
    parts: list[str] = []
    for item in finding["evidence"][:3]:
        if item["kind"] == "import":
            where = item["location"]
            parts.append(
                f"{item['source']} -> {item['target']} "
                f"({where['path']}:{where['line']}, {item['confidence']})"
            )
        elif item["kind"] == "metric":
            parts.append(f"{item['metric']}={item['value']} limit={item['limit']}")
        else:
            parts.append(", ".join(item["symbols"]))
    return _clean(" | ".join(parts))


def evaluate(root: Path, seed: int, sample: int, out: Path) -> dict[str, Any]:
    """Build, recount, write the TSV, return the summary."""
    files = collect(root)
    started = time.perf_counter()
    data = build_structure(root, files)
    build_seconds = time.perf_counter() - started
    try:
        layers = load_layers(root)
    except ValueError:
        layers = ()
    started = time.perf_counter()
    result = analyze_architecture(data, layers)
    analysis_seconds = time.perf_counter() - started
    counted = recount(data)
    disagree = [
        row["name"]
        for row in result["modules"]
        if counted.get(row["name"]) != (row["fan_in"], row["fan_out"])
    ]
    rng = random.Random(seed)  # nosec B311
    chosen: list[dict[str, Any]] = []
    by_rule: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for finding in result["findings"]:
        by_rule[finding["rule"]].append(finding)
    for rule in sorted(by_rule):
        rows = by_rule[rule]
        if rule in ALWAYS or len(rows) <= sample:
            chosen.extend(rows)
        else:
            chosen.extend(rng.sample(rows, sample))
    lines = ["\t".join(HEADER)]
    for finding in chosen:
        lines.append(
            "\t".join(
                (
                    "",
                    "",
                    finding["rule"],
                    finding["severity"],
                    finding["confidence"],
                    _clean(", ".join(finding["entities"])),
                    _clean(finding["description"]),
                    _evidence(finding),
                )
            )
        )
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {
        "files": len(files),
        "modules": len(result["modules"]),
        "packages": len(result["packages"]),
        "findings": result["summary"]["by_rule"],
        "rows_written": len(chosen),
        "recount_modules": len(counted),
        "recount_disagreements": disagree,
        "distributions": {
            name: {k: dist[k] for k in ("population", "judged", "reason", "limit")}
            for name, dist in result["distributions"].items()
        },
        "build_seconds": round(build_seconds, 3),
        "analysis_seconds": round(analysis_seconds, 3),
        "seed": seed,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("project", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=14)
    parser.add_argument("--sample", type=int, default=50)
    args = parser.parse_args(argv)
    root = args.project.resolve()
    if not root.is_dir():
        print(f"not a directory: {root}", file=sys.stderr)
        return 2
    print(json.dumps(evaluate(root, args.seed, args.sample, args.out), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
