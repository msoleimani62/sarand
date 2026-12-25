"""Markdown report renderer."""

from __future__ import annotations

import re

from sarand.constants import AI_NOTICE, LANG_MAP, MAX_ISSUE_ROWS
from sarand.core.architecture import architecture_lines, build_architecture, risk_lines
from sarand.core.check_states import (
    STATE_FAILED,
    STATE_INCONCLUSIVE,
    STATE_PASSED,
    STATE_SKIPPED,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    check_state,
    unavailable_cause,
)
from sarand.core.execution_coverage import coverage_lines
from sarand.core.impact_views import analysis_blocks
from sarand.core.markers import category_counts, marker_category
from sarand.core.package_summary import (
    ROOT_PACKAGE,
    PhaseCount,
    summarize_packages,
)
from sarand.core.quick_context import (
    FRAMEWORKS_LABEL,
    build_quick_context,
    format_framework,
)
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
from sarand.core.risks import evaluate_risks
from sarand.models.results import CommandResult, HealthScore, Issue, ReportData
from sarand.progress import status
from sarand.utils.fs import human_size

_BADGES = {
    STATE_PASSED: "PASS",
    STATE_FAILED: "FAIL",
    STATE_SKIPPED: "SKIP",
    STATE_INCONCLUSIVE: "INCONCLUSIVE",
    STATE_UNAVAILABLE: "UNAVAILABLE",
    STATE_UNKNOWN: "UNKNOWN",
}


def _fenced(text: str, language: str = "") -> list[str]:
    """`text` as a fenced code block that the text itself cannot close (SAR-22).

    The fence is one backtick longer than the longest run of backticks inside the
    text (at least three), so a project file or a tool output that contains
    ``` ... ``` stays inside the block instead of breaking the document.
    خودِ فنس یک بک‌تیک بلندتر از طولانی‌ترین رشته‌ی بک‌تیک داخل متن است.
    """
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return [f"{fence}{language}", text, fence]


def _status_badge(result: CommandResult) -> str:
    """The badge of the shared check state (core/check_states.py)."""
    return _BADGES[check_state(result)]


def _render_issues(
    title: str, issues: list[Issue], *, full_output: bool = False
) -> list[str]:
    if not issues:
        return [f"## {title}", "", "None detected.", ""]
    lines = [f"## {title}", ""]
    shown = issues if full_output else issues[:MAX_ISSUE_ROWS]
    for issue in shown:
        lines.append(f"- **{issue.source}**: `{issue.message}`")
    if not full_output and len(issues) > MAX_ISSUE_ROWS:
        lines.append(f"- ... ({len(issues) - MAX_ISSUE_ROWS} more)")
    lines.append("")
    return lines


def _render_command_block(
    result: CommandResult, *, full_output: bool = False
) -> list[str]:
    badge = _status_badge(result)
    lines = [f"### {result.kind} [{badge}]"]
    if result.inconclusive:
        lines.extend(
            [
                "",
                (
                    f"*Inconclusive:* {result.inconclusive_reason}. The tool "
                    "exited 0 but did not finish its checks; re-run with "
                    "network access."
                ),
            ]
        )
    if check_state(result) == STATE_UNAVAILABLE:
        lines.extend(
            [
                "",
                (
                    "*Unavailable:* the runner could not run this tool "
                    f"({unavailable_cause(result)}); it gave no verdict."
                ),
            ]
        )
    if result.skipped:
        lines.extend(["", f"*Skipped:* {result.skip_reason}", ""])
        return lines
    lines.extend(["", *_fenced(result.summary or "(no output)", "text")])
    # Previously this only ever appeared on FAIL, so a passing tool's
    # full output (all clippy hints, every test name, etc.) was
    # permanently unreachable in the report -- even under --full,
    # which explicitly promises "nothing is skipped or cut short".
    # Under full_output, show it whenever there's more to show,
    # pass or fail.
    #
    # قبلاً این بخش فقط روی FAIL نمایش داده می‌شد، پس خروجی کامل یک
    # ابزار موفق (همه‌ی هشدارهای clippy، تک‌تک نام تست‌ها و...) برای
    # همیشه در گزارش غیرقابل‌دسترس بود -- حتی زیر --full، که صراحتاً
    # وعده می‌دهد «چیزی رد یا کوتاه نمی‌شود». زیر full_output، هروقت
    # چیز بیشتری برای نمایش هست نشان داده می‌شود، چه موفق چه ناموفق.
    show_full = result.raw_output and (
        result.returncode != 0 or (full_output and result.raw_output != result.summary)
    )
    if show_full:
        lines.extend(
            [
                "",
                "<details>",
                "<summary>Full output</summary>",
                "",
                *_fenced(result.raw_output, "text"),
                "",
                "</details>",
                "",
            ]
        )
    lines.append("")
    return lines


def _render_detected_project(data: ReportData) -> list[str]:
    d = data.detection
    lines = ["## Detected Project", ""]
    if not d.is_recognized:
        lines.extend(["No recognized project marker was found in this directory.", ""])
        return lines
    lines.extend(
        [
            f"- **Primary language:** {d.primary_language}",
            f"- **All detected languages:** {', '.join(d.languages)}",
            f"- **Project type:** {d.project_type}",
            f"- **Build system:** {d.build_system}",
            f"- **Markers found:** {', '.join(f'`{m}`' for m in d.markers_found)}",
            f"- **Scan engine:** {'Rust core (native)' if data.used_rust_core else 'pure-Python fallback'}",
        ]
    )
    if d.entry_points:
        lines.append(
            f"- **Entry points:** {', '.join(f'`{e}`' for e in d.entry_points)}"
        )
    lines.extend(f"- **{label}:** {text}" for label, text in d.details.items())
    lines.append("")
    return lines


def _phase_cell(count: PhaseCount) -> str:
    if count.ran:
        text = f"{count.passed}/{count.ran}"
        return f"{text} failed" if count.failed else text
    return "skipped" if count.skipped else "-"


def _render_package_results(data: ReportData) -> list[str]:
    """One row per package that ran checks; empty for an ordinary project."""
    summaries = summarize_packages(
        data.package_paths,
        data.test_results,
        data.quality_results,
        data.security_results,
    )
    if not summaries:
        return []
    lines = [
        "## Package results",
        "",
        "| Package | Tests | Quality | Security |",
        "|---|---|---|---|",
    ]
    for s in summaries:
        name = "`.` (root)" if s.package == ROOT_PACKAGE else f"`{s.package}`"
        cells = " | ".join(_phase_cell(c) for c in (s.tests, s.quality, s.security))
        lines.append(f"| {name} | {cells} |")
    lines.append("")
    return lines


def _render_workspace(data: ReportData) -> list[str]:
    """Nothing at all when no workspace was detected (the common
    case) -- this section must never change what an ordinary,
    non-workspace project's report looks like, unlike
    `_render_detected_project` which always shows something.
    """
    workspaces = data.all_workspaces
    lines: list[str] = []
    for ws in workspaces:
        # One workspace keeps the plain heading; with several, each one is
        # named by its kind so the sections stay distinguishable.
        # با چند workspace، هر بخش با نوعش نام‌گذاری می‌شود.
        suffix = "" if len(workspaces) == 1 else f" ({ws.kind})"
        heading = f"## Workspace{suffix}"
        lines.extend(
            [
                heading,
                "",
                f"- **Kind:** {ws.kind}",
                f"- **Members:** {len(ws.members)}",
            ]
        )
        if ws.exclude_patterns:
            excluded = ", ".join(f"`{p}`" for p in ws.exclude_patterns)
            lines.append(f"- **Excluded:** {excluded}")
        lines.append("")
        if ws.members:
            lines.extend(["| Member | Path |", "|---|---|"])
            lines.extend(f"| {m.name} | `{m.path}` |" for m in ws.members)
            lines.append("")
    return lines


def _render_kubernetes(data: ReportData) -> list[str]:
    """Nothing at all when no Helm chart or Kustomize overlay was
    detected -- same "never change an ordinary project's report"
    contract as `_render_workspace`.
    """
    k8s = data.kubernetes
    if k8s is None:
        return []
    lines = ["## Kubernetes", ""]
    if k8s.helm_charts:
        lines.extend(
            ["### Helm charts", "", "| Chart | Version | Path |", "|---|---|---|"]
        )
        lines.extend(
            f"| {c.name} | {c.version or '-'} | `{c.path}` |" for c in k8s.helm_charts
        )
        lines.append("")
    if k8s.kustomize_overlays:
        lines.extend(["### Kustomize overlays", ""])
        lines.extend(f"- `{o.path}`" for o in k8s.kustomize_overlays)
        lines.append("")
    if k8s.manifests:
        lines.extend(["### Raw manifests", "", "| File | Resources |", "|---|---|"])
        for manifest in k8s.manifests:
            shown = ", ".join(manifest.resources[:6]).replace("|", "\\|")
            hidden = len(manifest.resources) - 6
            more = f" (+{hidden} more)" if hidden > 0 else ""
            lines.append(f"| `{manifest.path}` | {shown}{more} |")
        lines.append("")
        unlisted = k8s.total_manifest_files - len(k8s.manifests)
        if unlisted > 0:
            lines.extend([f"_{unlisted} more manifest file(s) not listed._", ""])
    return lines


def _render_compose(data: ReportData) -> list[str]:
    """Nothing at all when no Docker Compose file was detected --
    same "never change an ordinary project's report" contract as
    `_render_workspace`.
    """
    compose = data.compose
    if compose is None:
        return []
    lines = ["## Docker Compose", ""]
    for cfile in compose.files:
        lines.extend([f"### `{cfile.path}`", ""])
        if not cfile.services:
            lines.extend(["_No services found._", ""])
            continue
        lines.extend(["| Service | Image | Build |", "|---|---|---|"])
        for svc in cfile.services:
            image = svc.image.replace("|", "\\|") if svc.image else "-"
            build = "yes" if svc.builds else "-"
            lines.append(f"| {svc.name} | {image} | {build} |")
        lines.append("")
    return lines


def _render_makefile(data: ReportData) -> list[str]:
    """Nothing at all when no Makefile was detected -- same "never
    change an ordinary project's report" contract as
    `_render_workspace`.
    """
    info = data.makefile
    if info is None:
        return []
    lines = ["## Makefile", ""]
    for entry in info.files:
        lines.extend([f"### `{entry.path}`", ""])
        if not entry.targets:
            lines.extend(["_No targets found._", ""])
            continue
        if entry.default_target:
            lines.append(f"- **Default target:** `{entry.default_target}`")
        shown = ", ".join(f"`{t}`" for t in entry.targets)
        omitted = entry.total_targets - len(entry.targets)
        more = f" (+{omitted} more)" if omitted > 0 else ""
        lines.append(f"- **Targets ({entry.total_targets}):** {shown}{more}")
        if entry.phony:
            phony = ", ".join(f"`{t}`" for t in entry.phony)
            lines.append(f"- **Phony:** {phony}")
        lines.append("")
    hidden = info.total_files - len(info.files)
    if hidden > 0:
        lines.extend([f"_{hidden} more Makefile(s) not shown._", ""])
    return lines


def _render_components(data: ReportData) -> list[str]:
    """Nothing at all unless the project was detected as hybrid -- same
    "never change an ordinary project's report" contract as
    `_render_workspace`.
    """
    info = data.components
    if info is None:
        return []
    lines = [
        "## Project Components",
        "",
        "| Path | Role | Kind | Languages | Evidence |",
        "|---|---|---|---|---|",
    ]
    for c in info.components:
        languages = ", ".join(c.languages) or "-"
        evidence = ", ".join(f"`{e}`" for e in c.evidence) or "-"
        lines.append(
            f"| `{c.path}` | {c.role} | {c.kind or '-'} | {languages} | {evidence} |"
        )
    hidden = info.total_components - len(info.components)
    if hidden > 0:
        lines.append("")
        lines.append(f"_{hidden} more component(s) not shown._")
    lines.append("")
    if info.links:
        lines.extend(["### Relationships", ""])
        lines.extend(
            f"- `{link.source}` {link.relation} `{link.target}` ({link.evidence})"
            for link in info.links
        )
        hidden_links = info.total_links - len(info.links)
        if hidden_links > 0:
            lines.append(f"- _{hidden_links} more relationship(s) not shown._")
        lines.append("")
    return lines


def _render_relevant_source(data: ReportData) -> list[str]:
    """L4 block (core/relevant_source.py), only with `--relevant-source`. The
    text is the canonical, byte-bounded block; the code fence cannot be closed by
    it because every source line starts with a line number."""
    if data.relevant_source is None:
        return []
    from sarand.core.relevant_source import relevant_source_text

    rs = data.relevant_source
    return [
        "## Relevant Source",
        "",
        "```text",
        relevant_source_text(rs),
        "```",
        "",
        (
            f"Budget: {rs.bytes_used} of {rs.bytes_cap} bytes "
            f"({rs.tokens} tokens at 3 bytes per token, a conservative estimate)."
        ),
        "",
    ]


def _render_architecture_and_risks(data: ReportData) -> list[str]:
    """L3 block (core/architecture.py, core/risks.py): the architecture read
    from existing fields, then the nine-rule risk list with each fired rule's
    limitation once. Same lines as the HTML and text reports.
    """
    lines = ["## Architecture and Risks", ""]
    arch = architecture_lines(build_architecture(data))
    lines.extend(_md_line(line) for line in arch)
    if arch:
        lines.append("")
    for line in risk_lines(evaluate_risks(data)):
        lines.append(_md_line(line))
    lines.append("")
    return lines


def _md_line(line: str) -> str:
    """A plain L3 line as Markdown: an indented "  - item" stays a nested
    bullet, any other line becomes a bullet with its label in bold; backticks
    and pipes are neutralised (names come from config files)."""
    if line.startswith("  - "):
        return f"  - {_cell(line[4:])}"
    label, sep, rest = line.partition(": ")
    if sep:
        return f"- **{_cell(label)}:** {_cell(rest)}"
    if line.endswith(":"):
        return f"- **{_cell(line[:-1])}:**"
    return f"- {_cell(line)}"


def _render_quick_context(data: ReportData) -> list[str]:
    """L2 Quick Context block (core/quick_context.py): short, bounded,
    deterministic, always first so a skimming reader sees what matters.
    """
    qc = build_quick_context(data)
    languages = ", ".join(qc.languages) or "unknown"
    lines = [
        "## Quick Context",
        "",
        (
            f"- **Project:** `{qc.project}` -- {qc.primary_language} "
            f"({languages}); type {qc.project_type}; build {qc.build_system}"
        ),
    ]
    if qc.components:
        lines.append(f"- **Components:** {'; '.join(qc.components)}")
    if qc.frameworks_declared:
        shown = "; ".join(_cell(format_framework(e)) for e in qc.frameworks_declared)
        extra = qc.frameworks_declared_total - len(qc.frameworks_declared)
        lines.append(
            f"- **{FRAMEWORKS_LABEL}:** {shown}"
            + (f" (+{extra} more)" if extra > 0 else "")
        )
    structure = ", ".join(s if s.startswith("(") else f"`{s}`" for s in qc.structure)
    size = f"{qc.total_files} files, {qc.total_loc} LOC"
    lines.append(f"- **Structure:** {structure + ' -- ' if structure else ''}{size}")
    for label, checks in (
        ("Tests", qc.tests),
        ("Quality", qc.quality),
        ("Security", qc.security),
    ):
        lines.append(f"- **{label}:** {', '.join(checks) if checks else 'none run'}")
    if qc.health:
        lines.append(f"- **Health:** {qc.health}")
    for label, items, empty in (
        ("Critical findings", qc.critical_findings, "none recorded"),
        ("Risks", qc.risks, "none identified"),
    ):
        if items:
            lines.append(f"- **{label}:**")
            lines.extend(f"  - {item}" for item in items)
        else:
            lines.append(f"- **{label}:** {empty}")
    if qc.reading_order:
        lines.append(
            "- **Read first:** " + ", ".join(f"`{p}`" for p in qc.reading_order)
        )
    lines.append("")
    return lines


_MONOREPO_LABELS = {"turbo": "Turborepo", "nx": "Nx"}


def _coverage_markdown(h: HealthScore) -> list[str]:
    """Execution coverage for the Health Score section (core/execution_coverage.py): the
    percentage with its basis, what did not run, and the permanent note. One
    wording for every renderer."""
    lines = coverage_lines(h)
    head = lines[0].removeprefix("Execution coverage: ")
    out = [f"**Execution coverage:** {_cell(head)}", ""]
    for line in lines[1:]:
        out.extend([_cell(line), ""])
    return out


def _render_baseline(data: ReportData) -> list[str]:
    """The findings against a reference report (`--baseline`, R14-D1).
    The rows come from core/report_views.py; the full list is in the JSON report."""
    if data.baseline is None:
        return []
    lines = ["## Findings since the baseline", "", BASELINE_NOTE, ""]
    lines.extend(f"- {_cell(line)}" for line in baseline_lines(data))
    lines.append("")
    lines.extend(
        [
            "| " + " | ".join(BASELINE_COLUMNS) + " |",
            "|" + "---|" * len(BASELINE_COLUMNS),
        ]
    )
    lines.extend("| " + " | ".join(row) + " |" for row in baseline_summary(data))
    lines.append("")
    if gate_line := baseline_gate_line(data):
        lines.extend(["### Gate", "", gate_line, ""])
        gate_rows, gate_total = baseline_gate_rows(data)
        lines.extend(
            [
                "| " + " | ".join(GATE_COLUMNS) + " |",
                "|" + "---|" * len(GATE_COLUMNS),
            ]
        )
        lines.extend(
            f"| {result} | {name} | {_cell(what)} | {_cell(note)} |"
            for result, name, what, note in gate_rows
        )
        if gate_total > len(gate_rows):
            lines.extend(
                [
                    "",
                    f"{gate_total - len(gate_rows)} more not shown (see the JSON report).",
                ]
            )
        lines.append("")
    rows, total = baseline_rows(data)
    if rows:
        lines.extend(
            [
                "### Findings that are not unchanged",
                "",
                "| " + " | ".join(BASELINE_CHANGE_COLUMNS) + " |",
                "|" + "---|" * len(BASELINE_CHANGE_COLUMNS),
            ]
        )
        for name, state, what, note in rows:
            lines.append(f"| {name} | {state} | {_cell(what)} | {_cell(note)} |")
        if total > len(rows):
            lines.extend(
                ["", f"{total - len(rows)} more not shown (see the JSON report)."]
            )
        lines.append("")
    return lines


def _render_structure_changes(data: ReportData) -> list[str]:
    """What changed against the reference snapshot (`--structure-baseline`, R14-D1).
    The rows come from core/report_views.py; the full list is in the JSON report."""
    if data.structure_comparison is None:
        return []
    lines = ["## Structure changes", "", STRUCTURE_COMPARISON_NOTE, ""]
    lines.extend(f"- {_cell(line)}" for line in structure_comparison_lines(data))
    lines.append("")
    summary = structure_comparison_summary(data)
    if summary:
        lines.extend(
            [
                "| " + " | ".join(STRUCTURE_COMPARISON_COLUMNS) + " |",
                "|" + "---|" * len(STRUCTURE_COMPARISON_COLUMNS),
            ]
        )
        lines.extend("| " + " | ".join(row) + " |" for row in summary)
        lines.append("")
    uncertain, uncertain_total = structure_comparison_uncertain_paths(data)
    if uncertain:
        lines.extend(["### Uncertain paths", ""])
        lines.extend(f"- {_cell(text)}" for text in uncertain)
        if uncertain_total > len(uncertain):
            lines.append(
                f"- ... and {uncertain_total - len(uncertain)} more (see the JSON report)"
            )
        lines.append("")
    rows, total = structure_comparison_rows(data)
    if rows:
        lines.extend(
            [
                "### Changes",
                "",
                "| " + " | ".join(STRUCTURE_CHANGE_COLUMNS) + " |",
                "|" + "---|" * len(STRUCTURE_CHANGE_COLUMNS),
            ]
        )
        for part, part_status, what in rows:
            lines.append(f"| {part} | {part_status} | {_cell(what)} |")
        if total > len(rows):
            lines.extend(
                ["", f"{total - len(rows)} more not shown (see the JSON report)."]
            )
        lines.append("")
    return lines


def _render_analysis(data: ReportData) -> list[str]:
    """`--architecture` and `--impact`; the rows come from core/impact_views.py.

    معماری و تحلیل اثر؛ ردیف‌ها از `core/impact_views.py` می‌آیند.
    """
    lines: list[str] = []
    for block in analysis_blocks(data):
        lines += [f"## {block.title}", "", block.note, ""]
        lines += [f"- {_cell(line)}" for line in block.lines]
        lines.append("")
        for table in block.tables:
            lines += [
                f"### {table.title}",
                "",
                "| " + " | ".join(table.columns) + " |",
                "|" + "---|" * len(table.columns),
            ]
            lines += [
                "| " + " | ".join(_cell(value) for value in row) + " |"
                for row in table.rows
            ]
            if table.omitted:
                lines += ["", table.omitted]
            lines.append("")
    return lines


def _render_structure(data: ReportData) -> list[str]:
    """The repository structure (`--structure`, R14-A): counts, import cycles,
    imports that could not be resolved and the external packages imported. The full
    graph is in the JSON report. The rows come from core/report_views.py."""
    if data.structure is None:
        return []
    lines = ["## Repository structure", "", STRUCTURE_NOTE, ""]
    lines.extend(f"- {line}" for line in structure_lines(data))
    lines.append(
        f"- Interpreter used to read the source: {data.structure.meta['interpreter']}"
    )
    lines.append("")
    cycle_lines, cycle_total = structure_cycle_lines(data)
    if cycle_lines:
        lines.extend(["### Import cycles", ""])
        lines.extend(f"- {text}" for text in cycle_lines)
        if cycle_total > len(cycle_lines):
            lines.append(
                f"- ... and {cycle_total - len(cycle_lines)} more (see the JSON report)"
            )
        lines.append("")
    attention, attention_total = structure_attention_rows(data)
    if attention:
        lines.extend(
            [
                "### Unresolved and dynamic imports",
                "",
                "| " + " | ".join(STRUCTURE_ATTENTION_COLUMNS) + " |",
                "|" + "---|" * len(STRUCTURE_ATTENTION_COLUMNS),
            ]
        )
        for module, statement, why, where in attention:
            lines.append(
                f"| {_cell(module)} | `{_cell(statement)}` | {_cell(why)} | {_cell(where)} |"
            )
        if attention_total > len(attention):
            lines.append("")
            lines.append(
                f"{attention_total - len(attention)} more not shown (see the JSON report)."
            )
        lines.append("")
    externals, external_total = structure_external_rows(data)
    if externals:
        lines.extend(
            [
                "### External packages imported",
                "",
                "| " + " | ".join(STRUCTURE_EXTERNAL_COLUMNS) + " |",
                "|" + "---|" * len(STRUCTURE_EXTERNAL_COLUMNS),
            ]
        )
        for name, klass, declared, count in externals:
            lines.append(f"| {_cell(name)} | {klass} | {_cell(declared)} | {count} |")
        if external_total > len(externals):
            lines.append("")
            lines.append(
                f"{external_total - len(externals)} more not shown (see the JSON report)."
            )
        lines.append("")
    return lines


def _render_failures(data: ReportData) -> list[str]:
    """The classified failures of the checks (core/failures.py, R13-A): which
    tool, in which category, why it failed, the evidence labels that decided it
    and the finding id (R13-F). A category says WHAT kind of failure it is; it is
    not a verdict on the project (a security finding is a tool result, not proof
    of exploitability). The rows come from core/report_views.py (R13-G)."""
    lines = [
        "## Failure classification",
        "",
        "| " + " | ".join(FAILURE_COLUMNS) + " |",
        "|" + "---|" * len(FAILURE_COLUMNS),
    ]
    for tool, group, category, cause, subject, evidence, fid in failure_rows(data):
        lines.append(
            f"| {_cell(tool)} | {group} | `{category}` | {cause} "
            f"| {_cell(subject)} | {_cell(evidence)} | `{fid}` |"
        )
    lines.append("")
    return lines


def _render_advisories(data: ReportData) -> list[str]:
    """One row per dependency advisory the security tools reported (R13-C).

    The rows are tool results, not proof that the project is exploitable:
    `Applicability` says whether anyone checked that the project reaches the
    affected code (today always `unknown`), and `Severity` is the upstream value
    when the tool printed one (`-` when it did not; none is guessed). The rows
    come from core/report_views.py (R13-G).
    هر ردیف یک advisory گزارش‌شده‌ی ابزار است، نه اثبات آسیب‌پذیری پروژه.
    """
    if not data.advisories:
        return []
    databases = advisory_databases(data)
    lines = ["## Dependency advisories", "", advisory_intro(data), ""]
    if databases:
        lines.append(f"Database: {_cell('; '.join(databases))}")
        lines.append("")
    lines.extend(
        [
            "| " + " | ".join(ADVISORY_COLUMNS) + " |",
            "|" + "---|" * len(ADVISORY_COLUMNS),
        ]
    )
    for (
        adv_id,
        package,
        version,
        kind,
        severity,
        fixed,
        sources,
        applic,
    ) in advisory_rows(data):
        lines.append(
            f"| {_cell(adv_id)} | {_cell(package)} | {_cell(version)} | {kind} "
            f"| {_cell(severity)} | {_cell(fixed)} "
            f"| {_cell(sources)} | {applic} |"
        )
    lines.append("")
    return lines


def _cell(text: str) -> str:
    """Safe inside a table cell or a list line: names come from config files."""
    return " ".join(text.replace("`", "'").replace("|", "\\|").split())


def _render_monorepo_tools(data: ReportData) -> list[str]:
    """Declared Turborepo / Nx tasks and projects; empty unless a tool was found."""
    if not data.monorepo_tools:
        return []
    lines = [
        "## Monorepo tooling",
        "",
        "Read statically from configuration files; nothing was executed.",
        "",
    ]
    for tool in data.monorepo_tools:
        label = _MONOREPO_LABELS.get(tool.kind, tool.kind)
        lines += [f"### {label}", ""]
        files = ", ".join(f"`{_cell(name)}`" for name in tool.config_files)
        lines.append(f"- Configuration: {files}")
        if tool.evidence:
            lines.append(
                "- Evidence: " + "; ".join(_cell(item) for item in tool.evidence)
            )
        lines.append("")
        if tool.tasks:
            heading = "Declared tasks" if tool.kind == "turbo" else "Target defaults"
            lines += [
                f"{heading} ({tool.tasks_total}):",
                "",
                "| Name | Depends on | Notes |",
                "|---|---|---|",
            ]
            for task in tool.tasks:
                depends = ", ".join(f"`{_cell(item)}`" for item in task.depends_on)
                lines.append(
                    f"| `{_cell(task.name)}` | {depends or '-'} | "
                    f"{_cell(task.detail) or '-'} |"
                )
            hidden = tool.tasks_total - len(tool.tasks)
            if hidden > 0:
                lines += ["", f"(+{hidden} more not shown)"]
            lines.append("")
        if tool.projects:
            lines += [f"Declared projects ({tool.projects_total}):", ""]
            for project in tool.projects:
                names = ", ".join(_cell(t.name) for t in project.targets)
                more = project.targets_total - len(project.targets)
                tail = f" (+{more} more)" if more > 0 else ""
                origin = "" if project.name_declared else " (name from the directory)"
                lines.append(
                    f"- `{_cell(project.path)}` -- `{_cell(project.name)}`{origin}: "
                    f"{names or 'no targets declared'}{tail}"
                )
            hidden = tool.projects_total - len(tool.projects)
            if hidden > 0:
                lines.append(f"- (+{hidden} more projects not shown)")
            lines.append("")
        if tool.notes:
            lines += ["Notes:", ""]
            lines += [f"- {_cell(note)}" for note in tool.notes]
            lines.append("")
    return lines


def render(
    data: ReportData, *, include_source: bool = True, full_output: bool = False
) -> str:
    """Render a full professional Markdown report."""
    status("Rendering Markdown report...")
    now = data.generated_at.strftime("%Y-%m-%d %H:%M:%S")
    parts: list[str] = [
        f"# sarand report — {data.project_root.name}",
        "",
        f"**Generated:** {now}  ",
        f"**Host:** {data.environment.hostname}  ",
        f"**Project:** `{data.project_root}`  ",
        "",
        AI_NOTICE,
        "",
        "---",
        "",
        *_render_quick_context(data),
        *_render_architecture_and_risks(data),
        *_render_relevant_source(data),
        *_render_detected_project(data),
        *_render_components(data),
        *_render_workspace(data),
        *_render_monorepo_tools(data),
        *_render_kubernetes(data),
        *_render_compose(data),
        *_render_makefile(data),
        "---",
        "",
        "## Environment",
        "",
        "| Fact | Value |",
        "|------|-------|",
        f"| Python | {data.environment.python} |",
        f"| Rust core | {data.environment.rust_core} |",
        f"| OS | {data.environment.os_name} |",
        f"| Architecture | {data.environment.architecture} |",
        f"| CPU | {data.environment.cpu_summary} |",
        f"| Memory | {data.environment.memory_summary} |",
        f"| Disk | {data.environment.disk_free} |",
        f"| Hostname | {data.environment.hostname} |",
    ]

    if data.environment.tool_versions:
        parts.extend(
            ["", "### Detected tools", "", "| Tool | Version |", "|------|---------|"]
        )
        for tool, version in data.environment.tool_versions.items():
            parts.append(f"| {tool} | {version} |")

    parts.extend(
        [
            "",
            "## Git",
            "",
            f"- **Branch:** {data.git.branch}",
            f"- **Commit:** {data.git.commit}",
            f"- **Dirty:** {data.git.dirty}",
            f"- **Ahead / Behind:** {data.git.ahead} / {data.git.behind}",
            "",
            "### Status",
            *_fenced(data.git.status or "(clean)", "text"),
            "",
            "### Recent commits",
            *_fenced(data.git.log or "(none)", "text"),
            "",
        ]
    )

    if data.git.untracked:
        parts.extend(
            [
                "### Untracked files",
                "",
                *[f"- `{u}`" for u in data.git.untracked[:50]],
                "",
            ]
        )

    if data.health:
        h = data.health
        parts.extend(
            [
                "## Health Score",
                "",
                f"**Score:** {h.score} / {h.max_score}  **Grade:** {h.grade}",
                "",
                *_coverage_markdown(h),
                "| Category | Points |",
                "|----------|--------|",
            ]
        )
        for k, v in h.breakdown.items():
            parts.append(f"| {k} | {v} |")
        parts.append("")
        if h.critical_failures:
            parts.extend(
                [
                    "### Critical failures",
                    "",
                    *[f"- {c}" for c in h.critical_failures],
                    "",
                ]
            )
        if h.recommendations:
            parts.extend(
                ["### Recommendations", "", *[f"- {r}" for r in h.recommendations], ""]
            )

    if data.ai_summary:
        parts.extend(["## AI Summary", "", *_fenced(data.ai_summary, "text"), ""])

    if data.suggested_reading_order:
        parts.extend(
            [
                "## Suggested reading order",
                "",
                *[
                    f"{i}. `{p}`"
                    for i, p in enumerate(data.suggested_reading_order[:40], 1)
                ],
                "",
            ]
        )

    s = data.stats
    top_ext = ", ".join(
        f"{ext} ({n})" for ext, n in list(s.files_by_extension.items())[:10]
    )
    parts.extend(
        [
            "## Project statistics",
            "",
            f"- Total files: **{s.total_files}**",
            f"- By extension: {top_ext or 'n/a'}",
            f"- LOC: **{s.total_loc}** (code {s.code_lines} / comment {s.comment_lines} / blank {s.blank_lines})",
            f"- Binary files: {s.binary_files} · Hidden files: {s.hidden_files}",
            f"- Empty files: {len(s.empty_files)} · Broken symlinks: {len(s.broken_symlinks)}",
            f"- Temporary files: {len(s.temporary_files)} · Cache-like: {len(s.unused_cache_files)}",
            "",
        ]
    )

    if data.scan_skipped:
        shown = "; ".join(f"`{sample}`" for sample in data.scan_skipped_samples)
        notice = (
            f"> **Scan warning:** {data.scan_skipped} path(s) could not be read and "
            f"are missing from every number above (first: {shown})."
        )
        parts.extend([notice, ""])

    if s.largest_files:
        parts.extend(["### Largest files", "", "| Path | Size |", "|------|------|"])
        for p, sz in s.largest_files[:15]:
            parts.append(f"| `{p}` | {human_size(sz)} |")
        parts.append("")

    if data.todos or data.todos_suppressed:
        parts.extend(
            [
                "## TODO / FIXME markers",
                "",
            ]
        )
        if data.todos:
            counts = category_counts(data.todos)
            parts.extend(
                [
                    (
                        "Found "
                        + ", ".join(f"{n} {name}" for name, n in counts.items())
                        + ". Only `actionable` markers (TODO / FIXME written as a "
                        "task) count toward the health score and the `TODO-CLUSTER` "
                        "risk; the others are shown for review, not scored."
                    ),
                    "",
                ]
            )
        parts.extend(
            [
                "| File | Line | Kind | Category | Content |",
                "|------|------|------|----------|---------|",
            ]
        )
        shown_todos = data.todos if full_output else data.todos[:100]
        for t in shown_todos:
            content = t.content.replace("|", "\\|")
            parts.append(
                f"| `{t.path}` | {t.line_number} | {t.kind} "
                f"| {marker_category(t)} | `{content}` |"
            )
        if not full_output and len(data.todos) > 100:
            parts.append(f"| ... | ... | ... | ... | ({len(data.todos) - 100} more) |")
        if data.todos_suppressed:
            parts.append("")
            parts.append(
                f"*{data.todos_suppressed} marker(s) suppressed by the TODO "
                "exclusions (golden/fixture directories, Markdown prose, "
                "`[todo] exclude_globs`).*"
            )
        parts.append("")

    parts.extend(_render_structure(data))
    parts.extend(_render_structure_changes(data))
    parts.extend(_render_analysis(data))
    parts.extend(_render_baseline(data))
    parts.extend(_render_package_results(data))
    parts.extend(["## Test results", ""])
    if not data.test_results:
        parts.append("No tests executed.")
        parts.append("")
    else:
        for r in data.test_results:
            parts.extend(_render_command_block(r, full_output=full_output))

    if data.quality_results:
        parts.extend(["## Quality checks", ""])
        for r in data.quality_results:
            parts.extend(_render_command_block(r, full_output=full_output))

    if data.security_results:
        parts.extend(["## Security checks", ""])
        for r in data.security_results:
            parts.extend(_render_command_block(r, full_output=full_output))

    if data.known_issues:
        parts.extend(
            ["## Known issues", "", *[f"- {i}" for i in data.known_issues], ""]
        )

    if data.failures:
        parts.extend(_render_failures(data))

    # Advisories can exist without a failed check (cargo audit exits 0 when it
    # reports only warnings such as unmaintained crates).
    # advisory بدون چک شکست‌خورده هم می‌شود (cargo audit با فقط warning کد ۰ می‌دهد).
    parts.extend(_render_advisories(data))

    issue_view = collect_issues(data)
    parts.extend(
        _render_issues(
            "Warnings detected", issue_view.warnings, full_output=full_output
        )
    )
    parts.extend(
        _render_issues("Errors detected", issue_view.errors, full_output=full_output)
    )
    if note := advisory_line_note(issue_view):
        parts.extend([note, ""])

    parts.extend(
        [
            "## Project tree",
            "",
            *_fenced(data.tree_text, "text"),
            "",
            (
                f"## Included files ({len(data.included_files)} included / {len(data.skipped_files)} skipped / "
                f"{len(data.excluded_secret_files)} excluded for secret safety)"
            ),
            "",
        ]
    )

    # Separate filename-based exclusions from content-based exclusions.
    # تفکیک حذف‌های ناشی از نام‌فایل از حذف‌های ناشی از تطبیق محتوای حساس.
    content_flagged_paths = {f.path for f in data.secret_findings}

    filename_excluded = [
        p
        for p in data.excluded_secret_files
        if p.as_posix() not in content_flagged_paths
    ]

    content_excluded = [
        p for p in data.excluded_secret_files if p.as_posix() in content_flagged_paths
    ]

    if filename_excluded:
        parts.extend(
            [
                "### Excluded (credential-shaped filenames, never read — AGENTS.md §4.10)",
                "",
                *[f"- `{p.as_posix()}`" for p in filename_excluded],
                "",
            ]
        )

    if content_excluded:
        parts.extend(
            [
                "### Excluded (content matched a secret pattern — see findings below)",
                "",
                *[f"- `{p.as_posix()}`" for p in content_excluded],
                "",
            ]
        )

    if data.secret_findings:
        parts.extend(
            [
                "### ⚠ Potential hardcoded secrets detected",
                "",
                (
                    "Location and pattern only — matched values are never shown. "
                    "The affected file(s) are excluded from source embedding above "
                    "(see the exclusion lists). Review and rotate anything genuine, "
                    "then remove it from source control."
                ),
                "",
                "| File | Line | Pattern |",
                "|------|------|---------|",
                *[
                    f"| `{f.path}` | {f.line_number} | {f.pattern_name} |"
                    for f in data.secret_findings
                ],
                "",
            ]
        )

    if data.skipped_files:
        parts.extend(
            [
                "### Skipped (too large)",
                "",
                *[
                    f"- `{p.as_posix()}` ({human_size(sz)})"
                    for p, sz in data.skipped_files
                ],
                "",
            ]
        )

    if include_source:
        for rel in data.included_files:
            full = data.project_root / rel
            try:
                text = full.read_text(encoding="utf-8", errors="replace")
            except OSError as exc:
                text = f"(error reading file: {exc})"
            lang = LANG_MAP.get(full.suffix.lower(), "")
            try:
                size = full.stat().st_size
            except OSError:
                size = 0
            parts.extend(
                [
                    "",
                    f"### FILE: `{rel.as_posix()}`",
                    "",
                    f"Size: {human_size(size)}",
                    "",
                    *_fenced(text.removesuffix("\n"), lang),
                ]
            )

    return "\n".join(parts)
