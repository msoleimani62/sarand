"""`report_generation_failure` comes from its one real path (R13-A, D8).

When the PDF cannot be made, sarand writes a Markdown report next to it. That report
carries a failure of the category `report_generation_failure` in its own failure table.
No check result produces the category.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from _golden_fixtures import FIXTURES
from sarand import cli
from sarand.config import SarandConfig
from sarand.constants import FAILURE_CATEGORIES, FAILURE_REPORT_GENERATION


def test_the_pdf_fallback_report_carries_the_failure() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root, out = Path(tmp) / "project", Path(tmp) / "out"
        root.mkdir()
        out.mkdir()
        data = FIXTURES["minimal"](root)
        config = SarandConfig(project_root=root, output_dir=out)
        written = cli._write_pdf_fallback(
            data, out / "report.pdf", "engine missing", config
        )
        content = written.read_text(encoding="utf-8")
    assert written.suffix == ".md"
    assert FAILURE_REPORT_GENERATION in content
    assert "engine missing" not in content


def test_the_pdf_fallback_does_not_change_the_data_it_was_given() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root, out = Path(tmp) / "project", Path(tmp) / "out"
        root.mkdir()
        out.mkdir()
        data = FIXTURES["minimal"](root)
        before = list(data.failures)
        config = SarandConfig(project_root=root, output_dir=out)
        cli._write_pdf_fallback(data, out / "report.pdf", "boom", config)
    assert list(data.failures) == before


def test_the_category_stays_in_the_vocabulary() -> None:
    assert FAILURE_REPORT_GENERATION in FAILURE_CATEGORIES
