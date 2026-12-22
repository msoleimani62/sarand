"""The files that differ from a git reference (`--impact-since`, R14-B slice B2).

فایل‌هایی که نسبت به یک مرجع git تغییر کرده‌اند.
"""

from __future__ import annotations

import subprocess  # nosec B404
from pathlib import Path

_TIMEOUT_SECONDS = 60


class GitChangesError(ValueError):
    """The change set cannot be read; it is never treated as empty.

    مجموعه‌ی تغییرات خوانده نشد؛ هرگز خالی فرض نمی‌شود.
    """


def changed_files(root: Path, ref: str) -> list[str]:
    """Repository files under `root` that differ from `ref`, relative to `root`.

    Untracked files are not listed by `git diff`. A rename is listed as the removed
    and the added path.

    فایل‌های untracked را `git diff` فهرست نمی‌کند؛ تغییر نام یعنی حذف به‌علاوه‌ی افزودن.
    """
    # A value starting with "-" would be read by git as an option.
    # مقداری که با "-" شروع شود را git گزینه حساب می‌کند.
    if not ref or ref.startswith("-"):
        raise GitChangesError(f"not a git reference: {ref!r}")
    command = [
        "git",
        "diff",
        "--name-only",
        "--relative",
        "--no-renames",
        "-z",
        ref,
        "--",
    ]
    try:
        result = subprocess.run(  # nosec B603 B607
            command,
            cwd=root,
            capture_output=True,
            timeout=_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise GitChangesError(f"git could not be run: {exc}") from exc
    if result.returncode != 0:
        lines = result.stderr.decode("utf-8", "replace").strip().splitlines()
        detail = lines[0] if lines else f"git exited with {result.returncode}"
        raise GitChangesError(detail)
    names = result.stdout.decode("utf-8", "surrogateescape").split("\0")
    return sorted(name for name in names if name)
