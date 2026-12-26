"""Evaluation of R14-B (slice B7, docs/R14B_PLAN.md sections 8 and 10.2).

`bench`   times the graph queries on real trees, a fresh interpreter for every run.
`commits` runs the impact analysis on real commits, each in a temporary worktree.
`sample`  writes a seeded sample of impact rows for a person to judge.
`review`  shows each row with the cited source lines and records the person's verdict.
`check`   determinism and confidence invariants on any tree.
`inject`  estimates missed impact: a sampled function raises, the tests run on a
          throw-away copy, and the failing test files are compared with the prediction.

The project that is given is never modified.

ارزیابی R14-B: زمان‌سنجی، تأثیر commitهای واقعی و تزریق خطا روی یک کپی دورریختنی.
"""

from __future__ import annotations

import argparse
import ast
import json
import math
import os
import random
import re
import shutil
import statistics
import subprocess  # nosec B404
import sys
import tempfile
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from sarand.core.git_changes import changed_files
from sarand.structure import build_structure
from sarand.structure.architecture import analyze_architecture
from sarand.structure.graph import build_module_graph
from sarand.structure.impact import analyze_impact
from sarand.structure.model import StructureData
from sarand.structure.testmap import find_test_files, modules_without_test_path

SEED = 14
_SKIPPED_DIRS = frozenset(
    {"__pycache__", "target", "node_modules", "venv", "build", "dist"}
)
_FAILED = re.compile(r"^(?:FAILED|ERROR) ([^\s:]+\.py)", re.MULTILINE)


def source_files(root: Path) -> list[Path]:
    """Python files and `pyproject.toml`, relative to `root`, without hidden trees.

    فایل‌های پایتون و `pyproject.toml` بدون پوشه‌های پنهان و ساختنی.
    """
    found: list[Path] = []
    for directory, names, files in os.walk(root):
        names[:] = sorted(
            n for n in names if not n.startswith(".") and n not in _SKIPPED_DIRS
        )
        for name in sorted(files):
            if name.endswith(".py") or name == "pyproject.toml":
                found.append((Path(directory) / name).relative_to(root))
    return found


def load(root: Path) -> StructureData:
    return build_structure(root, source_files(root))


# ------------------------------------------------------------------------------ bench


def _peak_rss_mb() -> float | None:
    # A platform check, so mypy on Windows does not look for `resource`.
    # بررسی پلتفرم تا mypy روی ویندوز دنبال `resource` نگردد.
    if sys.platform == "win32":
        return None
    import resource

    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(peak / (1024 * 1024 if sys.platform == "darwin" else 1024), 1)


def measure(root: Path) -> dict[str, Any]:
    """One run of every phase on `root`, in seconds.

    یک اجرای همه‌ی فازها؛ زمان‌ها بر حسب ثانیه.
    """
    seconds: dict[str, float] = {}

    def timed(name: str, call: Any) -> Any:
        start = time.perf_counter()
        value = call()
        seconds[name] = time.perf_counter() - start
        return value

    data = timed("structure", lambda: load(root))
    timed("graph", lambda: build_module_graph(data))
    timed("architecture", lambda: analyze_architecture(data))
    files = [f.path for f in data.files]
    picked = random.Random(SEED).sample(files, min(10, len(files)))  # nosec B311
    symbol = min((s.id for s in data.symbols if s.kind == "function"), default="")
    timed("query_one_file", lambda: analyze_impact(data, picked[:1]))
    timed("query_ten_files", lambda: analyze_impact(data, picked))
    timed("query_one_symbol", lambda: analyze_impact(data, [symbol] if symbol else []))
    timed("test_paths", lambda: modules_without_test_path(data))
    return {"files": len(files), "seconds": seconds, "peak_rss_mb": _peak_rss_mb()}


def statistics_of(values: Sequence[float]) -> dict[str, float]:
    """Median, mean, spread and nearest-rank P95 (the maximum under 20 runs).

    میانه، میانگین، پراکندگی و P95 (با کمتر از ۲۰ اجرا همان بیشینه است).
    """
    ordered = sorted(values)
    rank = max(math.ceil(0.95 * len(ordered)) - 1, 0)
    return {
        "median": statistics.median(ordered),
        "mean": statistics.fmean(ordered),
        "stdev": statistics.stdev(ordered) if len(ordered) > 1 else 0.0,
        "min": ordered[0],
        "max": ordered[-1],
        "p95": ordered[rank],
    }


def bench(inputs: Sequence[str], rounds: int) -> None:
    for item in inputs:
        label, _, path = item.partition("=")
        runs = []
        for _ in range(rounds):
            command = [sys.executable, __file__, "worker", path]
            output = subprocess.run(  # nosec B603
                command, capture_output=True, text=True, check=True
            ).stdout
            runs.append(json.loads(output))
        peaks = [r["peak_rss_mb"] for r in runs if r["peak_rss_mb"] is not None]
        print(f"\n## {label}: {runs[0]['files']} files, {rounds} runs")
        if peaks:
            print(f"peak RSS MB (median): {statistics.median(peaks)}")
        print("| phase | median | mean | stdev | min | max | p95 |")
        print("|---|---|---|---|---|---|---|")
        for phase in runs[0]["seconds"]:
            row = statistics_of([r["seconds"][phase] for r in runs])
            print(f"| {phase} | " + " | ".join(f"{v:.3f}" for v in row.values()) + " |")


# ---------------------------------------------------------------------------- commits


def _git(root: Path, *arguments: str) -> str:
    command = ["git", "-C", str(root), *arguments]
    result = subprocess.run(  # nosec B603
        command, capture_output=True, text=True, check=True
    )
    return result.stdout


def commits(root: Path, path_filter: str, count: int) -> None:
    """The last `count` commits that touched `path_filter`: predicted and touched tests.

    آخرین commitهای لمس‌کننده‌ی مسیر داده‌شده: تست‌های پیش‌بینی‌شده و تست‌های دست‌خورده.
    """
    shas = _git(root, "log", f"-{count}", "--format=%h", "--", path_filter).split()
    columns: tuple[str, ...] = (
        "commit",
        "direct",
        "transitive",
        "probable",
        "tests predicted",
    )
    columns += ("tests touched", "touched and predicted")
    print("| " + " | ".join(columns) + " |")
    print("|" + "---|" * len(columns))
    with tempfile.TemporaryDirectory() as temporary:
        for sha in shas:
            tree = Path(temporary) / sha
            _git(root, "worktree", "add", "--detach", str(tree), sha)
            try:
                data = load(tree)
                changed = changed_files(tree, "HEAD~1")
                # The touched tests are held back: given as input they would always
                # be "found", and the column would measure nothing.
                # تست‌های دست‌خورده از ورودی کنار می‌روند، وگرنه همیشه «پیدا» می‌شوند.
                touched = set(changed) & set(find_test_files(data))
                changed = [p for p in changed if p not in touched]
                result = analyze_impact(data, changed_paths=changed, root=tree)
                tests = result["tests"]
                predicted = {e["path"] for e in [*tests["strong"], *tests["probable"]]}
                counts = result["counts"]
                both = touched & predicted
                print(
                    f"| {sha} | {counts['direct']} | {counts['transitive']} "
                    f"| {counts['probable']} | {len(predicted)} | {len(touched)} "
                    f"| {len(both)} |"
                )
            finally:
                _git(root, "worktree", "remove", "--force", str(tree))


# ----------------------------------------------------------------------------- sample

REVIEW_COLUMNS = ("verdict", "note", "target", "entity", "class", "hops", "witness")


def review_rows(data: StructureData, count: int) -> list[tuple[str, ...]]:
    """A seeded sample of impacted entities, one witness path per row, to be judged.

    The verdict and the note are left empty for the reviewer.

    نمونه‌ی ثابت از نتایج اثر برای داوری انسان؛ ستون حکم خالی می‌ماند.
    """
    pool: list[tuple[str, ...]] = []
    for symbol in sample_symbols(data, count):
        target = f"{symbol.module}:{symbol.qualname}"
        for entity in analyze_impact(data, [symbol.id])["impacted"]:
            witness = " ; ".join(
                f"{step['from']} {step['kind']} {step['to']} "
                f"[{step['confidence']}] {step['path']}:{step['line']}"
                for step in entity["witness"]
            )
            fields = (target, entity["name"], entity["class"], str(entity["hops"]))
            pool.append(("", "", *fields, witness))
    picked = random.Random(SEED).sample(pool, min(count, len(pool)))  # nosec B311
    return sorted(picked, key=lambda row: (row[2], row[3]))


def sample(root: Path, out: Path, count: int) -> None:
    rows = [REVIEW_COLUMNS, *review_rows(load(root), count)]
    text = "".join("\t".join(row) + "\n" for row in rows)
    out.write_text(text, encoding="utf-8", newline="\n")
    print(f"{len(rows) - 1} rows to review in {out}")


# ----------------------------------------------------------------------------- review

_LOCATION = re.compile(r"([\w./-]+\.py):(\d+)")
_SHOWN_LINES = 12
IMPACT_KEYS = {"c": "correct", "w": "wrong", "u": "unsure"}
ARCHITECTURE_KEYS = {"g": "correct+useful", "c": "correct", "w": "wrong"}


def cited_lines(row: Sequence[str], root: Path) -> list[str]:
    """The source lines that a review row cites, so it can be judged on a phone.

    خط‌های کدی که ردیف به آن‌ها استناد می‌کند.
    """
    shown: list[str] = []
    cited = dict.fromkeys(_LOCATION.findall(" ".join(row)))
    for name, number in list(cited)[:_SHOWN_LINES]:
        path = root / name
        lines = (
            path.read_text(encoding="utf-8", errors="replace").splitlines()
            if path.is_file()
            else []
        )
        index = int(number) - 1
        text = lines[index].strip() if 0 <= index < len(lines) else "(not found)"
        shown.append(f"{name}:{number}\n    {text}")
    if len(cited) > _SHOWN_LINES:
        shown.append(f"... {len(cited) - _SHOWN_LINES} more location(s) in the file")
    return shown


def review(
    sheet: Path,
    root: Path,
    ask: Callable[[str], str] = input,
) -> int:
    """Ask for a verdict on every row without one; save after each answer.

    The tool shows the evidence and never proposes a verdict.

    برای هر ردیف بدون حکم سؤال می‌کند و بعد از هر پاسخ ذخیره می‌کند؛ حکمی پیشنهاد نمی‌دهد.
    """
    rows = [line.split("\t") for line in sheet.read_text(encoding="utf-8").splitlines()]
    header, body = rows[0], rows[1:]
    keys = IMPACT_KEYS if "witness" in header else ARCHITECTURE_KEYS
    menu = ", ".join(f"{key}={value}" for key, value in keys.items())
    pending = [row for row in body if not row[0]]
    for number, row in enumerate(pending, 1):
        print(f"\n=== {sheet.name}: {number} of {len(pending)} ===")
        for name, value in zip(header[2:], row[2:], strict=False):
            if name not in ("witness", "evidence"):
                print(f"{name}: {value}")
        for step in row[-1].replace(" | ", " ; ").split(" ; ")[:_SHOWN_LINES]:
            print(f"  - {step}")
        print("\n".join(cited_lines(row, root)))
        answer = ""
        while answer not in (*keys, "s", "q"):
            answer = ask(f"[{menu}, s=skip, q=quit] ").strip().lower()
        if answer == "q":
            break
        if answer == "s":
            continue
        row[0] = keys[answer]
        row[1] = ask("note (Enter for none) ").strip().replace("\t", " ")
        text = "".join("\t".join(item) + "\n" for item in [header, *body])
        sheet.write_text(text, encoding="utf-8", newline="\n")
    left = sum(1 for row in body if not row[0])
    print(f"{len(body) - left} of {len(body)} rows have a verdict")
    return left


# ------------------------------------------------------------------------------ check


def check(root: Path, count: int) -> int:
    """Determinism and confidence invariants of the impact of `count` symbols.

    قطعی بودن خروجی و درستی دسته‌های اطمینان روی نمونه‌ای از نمادها.
    """
    files = source_files(root)
    data, reversed_data = (
        build_structure(root, files),
        build_structure(root, files[::-1]),
    )
    ids = sorted(s.id for s in data.symbols)
    picked = random.Random(SEED).sample(ids, min(count, len(ids)))  # nosec B311
    entities = violations = 0
    identical = True
    for symbol in picked:
        result = analyze_impact(data, [symbol])
        again = analyze_impact(reversed_data, [symbol])
        identical &= json.dumps(result, sort_keys=True) == json.dumps(
            again, sort_keys=True
        )
        for entity in result["impacted"]:
            entities += 1
            seen = [step["confidence"] for step in entity["witness"]]
            violations += bool(
                "unknown" in seen
                or (entity["class"] == "probable") != ("probable" in seen)
                or (entity["class"] == "direct" and len(seen) != 1)
            )
    print(
        f"targets {len(picked)}, entities {entities}, violations {violations}, "
        f"identical for shuffled input: {identical}"
    )
    return 0 if identical and not violations else 1


# ----------------------------------------------------------------------------- inject


def break_function(source: str, line: int) -> str:
    """`source` with the body of the function defined at `line` replaced by a raise.

    بدنه‌ی تابعی که در خط `line` تعریف شده با `raise` جایگزین می‌شود.
    """
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        first = min([node.lineno, *(d.lineno for d in node.decorator_list)])
        if line not in (first, node.lineno):
            continue
        body = node.body[0]
        lines = source.splitlines(keepends=True)
        head = lines[body.lineno - 1][: body.col_offset]
        end = node.end_lineno or body.lineno
        # `head` is the indentation, or the signature of a one-line function.
        # `head` یا تورفتگی است یا امضای تابع یک‌خطی.
        broken = f'{head}raise RuntimeError("injected")\n'
        return "".join([*lines[: body.lineno - 1], broken, *lines[end:]])
    raise ValueError(f"no function starts at line {line}")


def failing_files(output: str) -> set[str]:
    """Test files named in the `FAILED` / `ERROR` lines of `pytest -rfE`.

    فایل‌های تستی که در خطوط شکست pytest آمده‌اند.
    """
    return set(_FAILED.findall(output))


def sample_symbols(data: StructureData, count: int) -> list[Any]:
    """A seeded sample of functions outside the tests that have a dependent.

    نمونه‌ی ثابت از توابع غیرتستی که وابسته دارند.
    """
    tests = set(find_test_files(data))
    used = {r.target for r in data.relations if r.confidence != "unknown"}
    pool = sorted(
        (
            s
            for s in data.symbols
            if s.kind in ("function", "method")
            and s.id in used
            and s.path not in tests
            and not s.name.startswith("__")
        ),
        key=lambda s: s.id,
    )
    return random.Random(SEED).sample(pool, min(count, len(pool)))  # nosec B311


def _run_tests(tree: Path, source_root: str, pytest_args: Sequence[str]) -> set[str]:
    env = {**os.environ, "PYTHONPATH": str(tree / source_root)}
    command = [sys.executable, "-m", "pytest", "-q", "-rfE", "--tb=no", *pytest_args]
    result = subprocess.run(  # nosec B603
        command, cwd=tree, env=env, capture_output=True, text=True, check=False
    )
    # 0: all passed, 1: tests failed. Anything else means the run is not evidence.
    # کد دیگری جز ۰ و ۱ یعنی این اجرا شاهد معتبری نیست.
    failed = failing_files(result.stdout)
    if result.returncode not in (0, 1) and not failed:
        raise RuntimeError(f"pytest did not run: {result.stdout[-500:]}")
    return failed


def _imports_from(tree: Path, source_root: str, module: str) -> bool:
    """True when `module` is really imported from the copy, not an installed version.

    تأیید اینکه ماژول از همان کپی import می‌شود، نه از نسخه‌ی نصب‌شده.
    """
    env = {**os.environ, "PYTHONPATH": str(tree / source_root)}
    code = "import importlib,sys;print(importlib.import_module(sys.argv[1]).__file__)"
    result = subprocess.run(  # nosec B603
        [sys.executable, "-c", code, module],
        cwd=tree,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    found = result.stdout.strip()
    return bool(found) and Path(found).resolve().is_relative_to(tree.resolve())


def inject(root: Path, source_root: str, count: int, pytest_args: Sequence[str]) -> int:
    ignore = shutil.ignore_patterns(".git", "target", ".venv", "__pycache__")
    with tempfile.TemporaryDirectory() as temporary:
        tree = Path(temporary) / "copy"
        shutil.copytree(root, tree, ignore=ignore)
        data = load(tree)
        sample = sample_symbols(data, count)
        print(f"baseline run (no change), {len(sample)} sample(s) follow", flush=True)
        baseline = _run_tests(tree, source_root, pytest_args)
        print(f"baseline failing test files: {sorted(baseline)}", flush=True)
        print("| symbol | failing F | predicted | missed | ratio |")
        print("|---|---|---|---|---|")
        for symbol in sample:
            if not _imports_from(tree, source_root, symbol.module):
                print(f"cannot use {symbol.module}: not imported from the copy")
                return 1
            path = tree / symbol.path
            original = path.read_bytes()
            result = analyze_impact(data, [symbol.id])
            tests = result["tests"]
            predicted = {e["path"] for e in [*tests["strong"], *tests["probable"]]}
            try:
                text = original.decode("utf-8")
                path.write_text(
                    break_function(text, symbol.location.line), encoding="utf-8"
                )
                failed = _run_tests(tree, source_root, pytest_args) - baseline
            finally:
                path.write_bytes(original)
            missed = sorted(failed - predicted)
            ratio = f"{len(predicted) / len(failed):.1f}" if failed else "n/a"
            print(
                f"| {symbol.module}:{symbol.qualname} | {len(failed)} "
                f"| {len(predicted)} | {', '.join(missed) or '-'} | {ratio} |",
                flush=True,
            )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("bench")
    one.add_argument("--input", action="append", required=True, metavar="LABEL=PATH")
    one.add_argument("--rounds", type=int, default=5)
    two = sub.add_parser("commits")
    two.add_argument("--project", type=Path, default=Path("."))
    two.add_argument("--path", default="python/sarand/structure")
    two.add_argument("--count", type=int, default=3)
    four = sub.add_parser("sample")
    four.add_argument("--project", type=Path, default=Path("."))
    four.add_argument("--out", type=Path, required=True)
    four.add_argument("--count", type=int, default=25)
    five = sub.add_parser("review")
    five.add_argument("sheet", type=Path)
    five.add_argument("--project", type=Path, required=True)
    six = sub.add_parser("check")
    six.add_argument("--project", type=Path, default=Path("."))
    six.add_argument("--count", type=int, default=50)
    three = sub.add_parser("inject")
    three.add_argument("--project", type=Path, default=Path("."))
    three.add_argument("--source-root", default="python")
    three.add_argument("--sample", type=int, default=5)
    three.add_argument("pytest_args", nargs="*")
    inner = sub.add_parser("worker")
    inner.add_argument("project", type=Path)
    args = parser.parse_args(argv)
    if args.command == "worker":
        print(json.dumps(measure(args.project.resolve())))
    elif args.command == "bench":
        bench(args.input, args.rounds)
    elif args.command == "commits":
        commits(args.project.resolve(), args.path, args.count)
    elif args.command == "sample":
        sample(args.project.resolve(), args.out, args.count)
    elif args.command == "review":
        review(args.sheet, args.project.resolve())
    elif args.command == "check":
        return check(args.project.resolve(), args.count)
    else:
        return inject(
            args.project.resolve(), args.source_root, args.sample, args.pytest_args
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
