"""CLI entry point for the device-report subsystem.

Invoked exactly like the RC subsystem -- `python3 -m
sarand.device_report.command` -- not registered as its own
[project.scripts] entry, matching README's existing documented
convention for `sarand.rc.command`.

نقطه‌ورود CLI زیرسیستم device-report.

دقیقاً مثل زیرسیستم RC فراخوانی می‌شود -- `python3 -m
sarand.device_report.command` -- و به‌عنوان یک entry جدا در
[project.scripts] ثبت نشده، مطابق قرارداد مستندشده‌ی README برای
`sarand.rc.command`.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

from sarand.device_report.config import build_parser, resolve_config
from sarand.device_report.report import generate_report
from sarand.utils.fs import atomic_write_text
from sarand.utils.stdio import harden_stdio


def _fail_write(output_file: Path, exc: OSError) -> int:
    print(f"Error: cannot write to output path: {output_file} ({exc})", file=sys.stderr)
    return 2


def _check_writable(output_file: Path) -> None:
    """Raise OSError when a report could not be written to `output_file`.

    Creates and removes a temporary file next to it; an existing report is never
    opened for writing. روی مقصد موجود هرگز برای نوشتن باز نمی‌شود.
    """
    if output_file.is_dir():
        raise IsADirectoryError(f"{output_file} is a directory")
    descriptor, name = tempfile.mkstemp(
        prefix=f".{output_file.name}.", suffix=".probe", dir=output_file.parent
    )
    os.close(descriptor)
    Path(name).unlink(missing_ok=True)


def main() -> int:
    harden_stdio()
    parser = build_parser()
    args = parser.parse_args()

    try:
        config = resolve_config(args)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    # The destination is checked for writability without touching it: truncating
    # it first (as before) destroyed the previous report if the scan then failed
    # or was interrupted (SAR-06). The new report replaces it atomically below.
    # مقصد بدون دست‌زدن به آن بررسی می‌شود؛ خالی‌کردنِ قبلی گزارش قبلی را در صورت
    # شکست یا قطع اسکن از بین می‌برد. گزارش جدید پایین به‌صورت اتمیک جایگزین می‌شود.
    try:
        _check_writable(config.output_file)
    except OSError as exc:
        return _fail_write(config.output_file, exc)

    report_text = generate_report(config)

    try:
        atomic_write_text(config.output_file, report_text)
    except OSError as exc:
        return _fail_write(config.output_file, exc)

    print(f"Report written to: {config.output_file}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
