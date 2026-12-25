"""HTML dashboard renderer.

Self-contained single file (inline CSS, no external assets) so the
report works when opened directly from a filesystem, no server needed.
Also serves as the PDF renderer's input (renderers/pdf.py converts this
output via an installed HTML-to-PDF tool) -- keep the markup simple and
print-friendly for that reason.
"""

from __future__ import annotations

from collections.abc import Sequence
from html import escape

from sarand.core.architecture import l3_lines
from sarand.core.check_states import (
    STATE_FAILED,
    STATE_INCONCLUSIVE,
    STATE_PASSED,
    STATE_SKIPPED,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    check_state,
)
from sarand.core.execution_coverage import coverage_lines
from sarand.core.impact_views import analysis_blocks
from sarand.core.quick_context import build_quick_context, quick_context_lines
from sarand.core.report_views import (
    ADVISORY_COLUMNS,
    BASELINE_CHANGE_COLUMNS,
    BASELINE_COLUMNS,
    BASELINE_NOTE,
    FAILURE_COLUMNS,
    GATE_COLUMNS,
    STRUCTURE_ATTENTION_COLUMNS,
    STRUCTURE_CHANGE_COLUMNS,
    STRUCTURE_COMPARISON_COLUMNS,
    STRUCTURE_COMPARISON_NOTE,
    STRUCTURE_EXTERNAL_COLUMNS,
    STRUCTURE_NOTE,
    advisory_databases,
    advisory_intro,
    advisory_line_note,
    advisory_rows,
    baseline_gate_line,
    baseline_gate_rows,
    baseline_lines,
    baseline_rows,
    baseline_summary,
    collect_issues,
    failure_rows,
    structure_attention_rows,
    structure_comparison_lines,
    structure_comparison_rows,
    structure_comparison_summary,
    structure_comparison_uncertain_paths,
    structure_cycle_lines,
    structure_external_rows,
    structure_lines,
)
from sarand.models.results import CommandResult, Issue, ReportData
from sarand.progress import status
from sarand.utils.fs import human_size

_CSS = """
:root {
  color-scheme: dark light;
  --bg: #0f1117; --fg: #e6e6e6; --muted: #9aa0aa; --card: #171a21;
  --border: #262a33; --accent: #4f8cff; --ok: #3fb950; --warn: #d29922; --fail: #f85149;
}
* { box-sizing: border-box; }
body {
  background: var(--bg); color: var(--fg); margin: 0; padding: 2rem;
  font-family: -apple-system, "Segoe UI", Roboto, sans-serif; line-height: 1.5;
  max-width: 960px; margin-inline: auto;
}
h1 { font-size: 1.6rem; margin-bottom: 0.2rem; }
h2 { font-size: 1.15rem; border-bottom: 1px solid var(--border); padding-bottom: 0.3rem; margin-top: 2rem; }
.meta { color: var(--muted); font-size: 0.9rem; }
.card { background: var(--card); border: 1px solid var(--border); border-radius: 8px; padding: 1rem; margin: 0.75rem 0; }
table { border-collapse: collapse; width: 100%; font-size: 0.9rem; }
th, td { border: 1px solid var(--border); padding: 0.4rem 0.6rem; text-align: left; }
th { color: var(--muted); font-weight: 600; }
code, pre { font-family: "SF Mono", Consolas, monospace; }
pre { background: #0b0d12; border: 1px solid var(--border); border-radius: 6px; padding: 0.75rem; overflow-x: auto; white-space: pre-wrap; }
.badge { display: inline-block; padding: 0.1rem 0.55rem; border-radius: 999px; font-size: 0.78rem; font-weight: 600; }
.badge-ok { background: rgba(63,185,80,0.15); color: var(--ok); }
.badge-warn { background: rgba(210,153,34,0.15); color: var(--warn); }
.badge-fail { background: rgba(248,81,73,0.15); color: var(--fail); }
details { margin: 0.5rem 0; }
summary { cursor: pointer; font-weight: 600; padding: 0.3rem 0; }
.health-score { font-size: 2.2rem; font-weight: 700; }
.grade-A, .grade-B { color: var(--ok); }
.grade-C, .grade-D { color: var(--warn); }
.grade-F { color: var(--fail); }
@media print { body { color: #111; background: #fff; } .card { border-color: #ccc; } pre { background: #f4f4f4; } }
"""


def _badge(text: str, kind: str) -> str:
    return f'<span class="badge badge-{kind}">{escape(text)}</span>'


_BADGES_HTML = {
    STATE_PASSED: ("PASS", "ok"),
    STATE_FAILED: ("FAIL", "fail"),
    STATE_SKIPPED: ("SKIP", "warn"),
    STATE_INCONCLUSIVE: ("INCONCLUSIVE", "warn"),
    STATE_UNAVAILABLE: ("UNAVAILABLE", "warn"),
    STATE_UNKNOWN: ("UNKNOWN", "warn"),
}


def _status_badge_html(result: CommandResult) -> str:
    """The badge of the shared check state (core/check_states.py)."""
    text, kind = _BADGES_HTML[check_state(result)]
    return _badge(text, kind)


def _command_section(
    title: str, results: list[CommandResult], *, full_output: bool = False
) -> str:
    if not results:
        return ""
    rows = []
    for r in results:
        if r.skipped:
            detail = r.skip_reason
            extra = ""
        else:
            detail = r.summary or "(no output)"
            # Same fix as markdown.py's _render_command_block: previously
            # full output was never shown here, pass or fail -- HTML was
            # the least complete of all formats. Now shown on FAIL always,
            # and under full_output whenever raw_output has more to say
            # than the tail summary already shown above.
            #
            # همان اصلاح _render_command_block در markdown.py: قبلاً خروجی
            # کامل اینجا هرگز نشان داده نمی‌شد، نه موفق نه ناموفق -- HTML
            # ناقص‌ترین فرمت بود. حالا روی FAIL همیشه، و زیر full_output
            # هروقت raw_output چیزی بیش از خلاصه‌ی تِیل بالا برای گفتن
            # داشته باشد، نشان داده می‌شود.
            show_full = r.raw_output and (
                r.returncode != 0 or (full_output and r.raw_output != r.summary)
            )
            extra = (
                f"<details><summary>Full output</summary>"
                f"<pre>{escape(r.raw_output)}</pre></details>"
                if show_full
                else ""
            )
        rows.append(
            f"<details><summary>{escape(r.kind)} {_status_badge_html(r)}</summary>"
            f"<pre>{escape(detail)}</pre>{extra}</details>"
        )
    return f"<h2>{escape(title)}</h2>" + "".join(rows)


def _issues_table(title: str, issues: list[Issue], *, full_output: bool = False) -> str:
    if not issues:
        return ""
    shown = issues if full_output else issues[:500]
    rows = "".join(
        f"<tr><td>{escape(i.source)}</td><td><code>{escape(i.message)}</code></td></tr>"
        for i in shown
    )
    return f"<h2>{escape(title)} ({len(issues)})</h2><table><tr><th>Source</th><th>Message</th></tr>{rows}</table>"


def _table(columns: tuple[str, ...], rows: Sequence[tuple[str, ...]]) -> str:
    head = "".join(f"<th>{escape(c)}</th>" for c in columns)
    body = "".join(
        "<tr>" + "".join(f"<td>{escape(cell)}</td>" for cell in row) + "</tr>"
        for row in rows
    )
    return f"<table><tr>{head}</tr>{body}</table>"


def _known_issues_html(data: ReportData) -> str:
    if not data.known_issues:
        return ""
    items = "".join(f"<li>{escape(i)}</li>" for i in data.known_issues)
    return f"<h2>Known issues</h2><ul>{items}</ul>"


def _failures_html(data: ReportData) -> str:
    """The classified failures (core/failures.py), the same rows as Markdown."""
    if not data.failures:
        return ""
    return "<h2>Failure classification</h2>" + _table(
        FAILURE_COLUMNS, failure_rows(data)
    )


def _advisories_html(data: ReportData) -> str:
    """The dependency advisories (R13-C), the same rows and note as Markdown."""
    if not data.advisories:
        return ""
    databases = advisory_databases(data)
    db = (
        f'<p class="meta">Database: {escape("; ".join(databases))}</p>'
        if databases
        else ""
    )
    return (
        "<h2>Dependency advisories</h2>"
        f"<p>{escape(advisory_intro(data))}</p>{db}"
        + _table(ADVISORY_COLUMNS, advisory_rows(data))
    )


def _analysis_html(data: ReportData) -> str:
    """`--architecture` and `--impact`, the same rows as Markdown.

    معماری و تحلیل اثر، با همان ردیف‌های Markdown.
    """
    out: list[str] = []
    for block in analysis_blocks(data):
        out.append(f"<h2>{escape(block.title)}</h2>")
        out.append(f'<p class="meta">{escape(block.note)}</p>')
        items = "".join(f"<li>{escape(line)}</li>" for line in block.lines)
        out.append(f"<ul>{items}</ul>")
        for table in block.tables:
            out.append(f"<h3>{escape(table.title)}</h3>")
            out.append(_table(table.columns, table.rows))
            if table.omitted:
                out.append(f"<p>{escape(table.omitted)}</p>")
    return "".join(out)


def _structure_html(data: ReportData) -> str:
    """The repository structure (`--structure`), the same lists as Markdown."""
    if data.structure is None:
        return ""
    out = [
        "<h2>Repository structure</h2>",
        f'<p class="meta">{escape(STRUCTURE_NOTE)}</p>',
    ]
    out.append(
        "<ul>"
        + "".join(f"<li>{escape(x)}</li>" for x in structure_lines(data))
        + "</ul>"
    )
    cycle_lines, cycle_total = structure_cycle_lines(data)
    if cycle_lines:
        more = (
            f"<li>... and {cycle_total - len(cycle_lines)} more (see the JSON report)</li>"
            if cycle_total > len(cycle_lines)
            else ""
        )
        out.append(
            "<h3>Import cycles</h3><ul>"
            + "".join(f"<li>{escape(x)}</li>" for x in cycle_lines)
            + more
            + "</ul>"
        )
    attention, attention_total = structure_attention_rows(data)
    if attention:
        out.append("<h3>Unresolved and dynamic imports</h3>")
        out.append(_table(STRUCTURE_ATTENTION_COLUMNS, attention))
        if attention_total > len(attention):
            out.append(
                f'<p class="meta">{attention_total - len(attention)} more not shown '
                "(see the JSON report).</p>"
            )
    externals, external_total = structure_external_rows(data)
    if externals:
        out.append("<h3>External packages imported</h3>")
        out.append(_table(STRUCTURE_EXTERNAL_COLUMNS, externals))
        if external_total > len(externals):
            out.append(
                f'<p class="meta">{external_total - len(externals)} more not shown '
                "(see the JSON report).</p>"
            )
    return "".join(out)


def _baseline_html(data: ReportData) -> str:
    """The findings against a reference report, the same lists as Markdown."""
    if data.baseline is None:
        return ""
    out = [
        "<h2>Findings since the baseline</h2>",
        f'<p class="meta">{escape(BASELINE_NOTE)}</p>',
        "<ul>"
        + "".join(f"<li>{escape(x)}</li>" for x in baseline_lines(data))
        + "</ul>",
        _table(BASELINE_COLUMNS, baseline_summary(data)),
    ]
    if gate_line := baseline_gate_line(data):
        out.append("<h3>Gate</h3>")
        out.append(f"<p>{escape(gate_line)}</p>")
        gate_rows, gate_total = baseline_gate_rows(data)
        out.append(_table(GATE_COLUMNS, gate_rows))
        if gate_total > len(gate_rows):
            out.append(
                f'<p class="meta">{gate_total - len(gate_rows)} more not shown '
                "(see the JSON report).</p>"
            )
    rows, total = baseline_rows(data)
    if rows:
        out.append("<h3>Findings that are not unchanged</h3>")
        out.append(_table(BASELINE_CHANGE_COLUMNS, rows))
        if total > len(rows):
            out.append(
                f'<p class="meta">{total - len(rows)} more not shown '
                "(see the JSON report).</p>"
            )
    return "".join(out)


def _structure_changes_html(data: ReportData) -> str:
    """What changed against the reference snapshot, the same lists as Markdown."""
    if data.structure_comparison is None:
        return ""
    out = [
        "<h2>Structure changes</h2>",
        f'<p class="meta">{escape(STRUCTURE_COMPARISON_NOTE)}</p>',
        "<ul>"
        + "".join(f"<li>{escape(x)}</li>" for x in structure_comparison_lines(data))
        + "</ul>",
    ]
    summary = structure_comparison_summary(data)
    if summary:
        out.append(_table(STRUCTURE_COMPARISON_COLUMNS, summary))
    uncertain, uncertain_total = structure_comparison_uncertain_paths(data)
    if uncertain:
        more = (
            f"<li>... and {uncertain_total - len(uncertain)} more (see the JSON report)</li>"
            if uncertain_total > len(uncertain)
            else ""
        )
        out.append(
            "<h3>Uncertain paths</h3><ul>"
            + "".join(f"<li>{escape(x)}</li>" for x in uncertain)
            + more
            + "</ul>"
        )
    rows, total = structure_comparison_rows(data)
    if rows:
        out.append("<h3>Changes</h3>")
        out.append(_table(STRUCTURE_CHANGE_COLUMNS, rows))
        if total > len(rows):
            out.append(
                f'<p class="meta">{total - len(rows)} more not shown '
                "(see the JSON report).</p>"
            )
    return "".join(out)


def render(
    data: ReportData, *, include_source: bool = True, full_output: bool = False
) -> str:
    status("Rendering HTML report...")
    d = data.detection
    s = data.stats
    now = data.generated_at.strftime("%Y-%m-%d %H:%M:%S")

    parts: list[str] = [
        f"<h1>sarand report — {escape(data.project_root.name)}</h1>",
        (
            f'<p class="meta">Generated {escape(now)} on {escape(data.environment.hostname)} · '
            f"scan engine: {'Rust core' if data.used_rust_core else 'pure-Python fallback'}</p>"
        ),
    ]

    quick = "\n".join(quick_context_lines(build_quick_context(data)))
    parts.append(f"<h2>Quick Context</h2><pre>{escape(quick)}</pre>")
    layer3 = "\n".join(l3_lines(data))
    parts.append(f"<h2>Architecture and Risks</h2><pre>{escape(layer3)}</pre>")
    if data.relevant_source is not None:
        from sarand.core.relevant_source import relevant_source_text

        parts.append(
            "<h2>Relevant Source</h2>"
            f"<pre>{escape(relevant_source_text(data.relevant_source))}</pre>"
        )

    parts.append('<div class="card">')
    if d.is_recognized:
        parts.append(
            f"<strong>{escape(d.primary_language)}</strong> — {escape(d.project_type)} "
            f"({escape(d.build_system)})<br>"
        )
        parts.append(
            f'<span class="meta">Languages: {escape(", ".join(d.languages))}</span><br>'
        )
        if d.entry_points:
            parts.append(
                f'<span class="meta">Entry points: {escape(", ".join(d.entry_points))}</span><br>'
            )
        for label, text in d.details.items():
            parts.append(
                f'<span class="meta">{escape(label)}: {escape(text)}</span><br>'
            )
    else:
        parts.append("No recognized project marker found in this directory.")
    parts.append("</div>")

    if data.health:
        h = data.health
        parts.append(
            f'<div class="card"><span class="health-score grade-{escape(h.grade)}">{h.score}/100 '
            f"({escape(h.grade)})</span>"
        )
        parts.extend(
            f'<p class="meta">{escape(line)}</p>' for line in coverage_lines(h)
        )
        rows = "".join(
            f"<tr><td>{escape(k)}</td><td>{v}</td></tr>" for k, v in h.breakdown.items()
        )
        parts.append(f"<table>{rows}</table>")
        if h.critical_failures:
            parts.append(
                "<p><strong>Critical:</strong></p><ul>"
                + "".join(f"<li>{escape(c)}</li>" for c in h.critical_failures)
                + "</ul>"
            )
        if h.recommendations:
            parts.append(
                "<p><strong>Recommendations:</strong></p><ul>"
                + "".join(f"<li>{escape(r)}</li>" for r in h.recommendations)
                + "</ul>"
            )
        parts.append("</div>")

    if data.excluded_secret_files or data.secret_findings:
        parts.append("<h2>⚠ Secrets</h2>")
        # BUG FIX: this used to label every excluded file as
        # "credential-shaped, never embedded", even files that were only
        # excluded because their *content* matched a secret pattern (a
        # different exclusion reason). Split the same way markdown.py
        # already does, so the label matches the real reason.
        #
        # اصلاح باگ: قبلاً همه‌ی فایل‌های مستثنا‌شده با برچسب
        # «credential-shaped, never embedded» نمایش داده می‌شدند، حتی
        # فایل‌هایی که فقط به‌خاطر تطبیق محتوا با یک الگوی secret مستثنا
        # شده بودند (دلیل متفاوت). دقیقاً مثل markdown.py تفکیک می‌کنیم تا
        # برچسب با دلیل واقعی هم‌خوانی داشته باشد.
        content_flagged_paths = {f.path for f in data.secret_findings}
        filename_excluded = [
            p
            for p in data.excluded_secret_files
            if p.as_posix() not in content_flagged_paths
        ]
        content_excluded = [
            p
            for p in data.excluded_secret_files
            if p.as_posix() in content_flagged_paths
        ]
        if filename_excluded:
            parts.append(
                "<p>Excluded (credential-shaped filenames, never read — AGENTS.md §4.10):</p><ul>"
                + "".join(
                    f"<li><code>{escape(p.as_posix())}</code></li>"
                    for p in filename_excluded
                )
                + "</ul>"
            )
        if content_excluded:
            parts.append(
                "<p>Excluded (content matched a secret pattern — see findings below):</p><ul>"
                + "".join(
                    f"<li><code>{escape(p.as_posix())}</code></li>"
                    for p in content_excluded
                )
                + "</ul>"
            )
        if data.secret_findings:
            rows = "".join(
                f"<tr><td><code>{escape(f.path)}</code></td><td>{f.line_number}</td>"
                f"<td>{escape(f.pattern_name)}</td></tr>"
                for f in data.secret_findings
            )
            parts.append(
                f"<table><tr><th>File</th><th>Line</th><th>Pattern</th></tr>{rows}</table>"
            )

    top_ext = ", ".join(
        f"{ext} ({n})" for ext, n in list(s.files_by_extension.items())[:10]
    )
    parts.append(
        f"<h2>Project statistics</h2><div class='card'>"
        f"Total files: <strong>{s.total_files}</strong> · LOC: <strong>{s.total_loc}</strong><br>"
        f"By extension: {escape(top_ext) or 'n/a'}<br>"
        f"Binary: {s.binary_files} · Hidden: {s.hidden_files} · Empty: {len(s.empty_files)} · "
        f"Broken symlinks: {len(s.broken_symlinks)}</div>"
    )

    if data.ai_summary:
        parts.append(f"<h2>AI Summary</h2><pre>{escape(data.ai_summary)}</pre>")

    if structure_section := _structure_html(data):
        parts.append(structure_section)
    if changes_section := _structure_changes_html(data):
        parts.append(changes_section)
    if analysis_section := _analysis_html(data):
        parts.append(analysis_section)
    if baseline_section := _baseline_html(data):
        parts.append(baseline_section)
    parts.append(
        _command_section("Test results", data.test_results, full_output=full_output)
    )
    parts.append(
        _command_section(
            "Quality checks", data.quality_results, full_output=full_output
        )
    )
    parts.append(
        _command_section(
            "Security checks", data.security_results, full_output=full_output
        )
    )

    parts.append(_known_issues_html(data))
    parts.append(_failures_html(data))
    parts.append(_advisories_html(data))

    issue_view = collect_issues(data)
    parts.append(
        _issues_table("Errors detected", issue_view.errors, full_output=full_output)
    )
    parts.append(
        _issues_table("Warnings detected", issue_view.warnings, full_output=full_output)
    )
    if note := advisory_line_note(issue_view):
        parts.append(f'<p class="meta">{escape(note)}</p>')

    parts.append(f"<h2>Project tree</h2><pre>{escape(data.tree_text)}</pre>")

    parts.append(
        f"<h2>Included files ({len(data.included_files)} included / {len(data.skipped_files)} skipped / "
        f"{len(data.excluded_secret_files)} excluded)</h2>"
    )

    if include_source:
        for rel in data.included_files:
            full = data.project_root / rel
            try:
                text = full.read_text(encoding="utf-8", errors="replace")
            except OSError as exc:
                text = f"(error reading file: {exc})"
            try:
                size = human_size(full.stat().st_size)
            except OSError:
                size = "?"
            parts.append(
                f"<details><summary><code>{escape(rel.as_posix())}</code> ({size})</summary>"
                f"<pre>{escape(text)}</pre></details>"
            )

    body = "\n".join(parts)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>sarand report — {escape(data.project_root.name)}</title>
<style>{_CSS}</style>
</head>
<body>
{body}
</body>
</html>
"""
