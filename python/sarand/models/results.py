"""Typed data models for scan results and reports.

This module is the base layer of sarand: it must never import from
any other sarand module (discovery, utils, analyzers, ...). Every
other module is free to import from here without risk of a cycle.

این ماژول لایه‌ی پایه‌ی sarand است: هرگز نباید از هیچ ماژول دیگر sarand
(discovery، utils، analyzers، ...) ایمپورت کند. هر ماژول دیگری آزاد است
بدون خطر ایجاد چرخه از اینجا ایمپورت کند.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from sarand.structure.model import StructureData


@dataclass
class ProjectDetection:
    """Result of scanning a directory for project/language markers."""

    languages: list[str] = field(default_factory=list)
    primary_language: str = "Unknown"
    project_type: str = "unknown"
    build_system: str = "unknown"
    markers_found: list[str] = field(default_factory=list)
    entry_points: list[str] = field(default_factory=list)
    # Extra "label -> text" facts about the project, shown under "Detected
    # project" (today: the dialect breakdown of its assembly files).
    # حقایق اضافه به شکل «برچسب -> متن» درباره‌ی پروژه، زیر «Detected
    # project» (فعلاً: تفکیک گویش فایل‌های اسمبلیِ آن).
    details: dict[str, str] = field(default_factory=dict)

    @property
    def is_recognized(self) -> bool:
        return bool(self.markers_found)


@dataclass(frozen=True)
class Issue:
    """A single warning or error extracted from tool output."""

    source: str
    message: str
    severity: str = "warning"  # warning | error


@dataclass
class CommandResult:
    """Result of running an external command (test/quality/security check)."""

    kind: str
    returncode: int
    summary: str
    raw_output: str = ""
    warnings: list[Issue] = field(default_factory=list)
    errors: list[Issue] = field(default_factory=list)
    duration_seconds: float = 0.0
    skipped: bool = False
    skip_reason: str = ""
    # Non-empty when an audit-style check exited 0 but could not finish (for
    # example a network timeout): neither PASS nor FAIL. See
    # utils/command.detect_inconclusive and AGENTS.md 5.68.
    # غیرخالی وقتی چک audit با کد ۰ تمام شده ولی نتوانسته کارش را تمام کند.
    inconclusive_reason: str = ""
    # Why the runner could not run the tool: "timeout", "tool_not_found" or
    # "os_error"; "" when the tool ran and exited; None when unknown (a result not
    # built from the runner's output). Set from the runner's own tag, never parsed
    # from the output text (SAR-03). Not part of equality, repr or any report.
    # علت ناتوانی runner در اجرای ابزار؛ از برچسب خود runner، نه از متن خروجی.
    runner_cause: str | None = field(default=None, compare=False, repr=False)

    @property
    def inconclusive(self) -> bool:
        return bool(self.inconclusive_reason)

    @property
    def passed(self) -> bool:
        return self.returncode == 0 and not self.skipped and not self.inconclusive


@dataclass
class EnvironmentInfo:
    """Collected host and toolchain information."""

    python: str = "(unavailable)"
    rust_core: str = "(unavailable)"
    os_name: str = "(unknown)"
    architecture: str = "(unknown)"
    cpu_summary: str = "(unknown)"
    memory_summary: str = "(unknown)"
    disk_free: str = "(unknown)"
    hostname: str = "(unknown)"
    tool_versions: dict[str, str] = field(default_factory=dict)


@dataclass
class GitSnapshot:
    """Snapshot of Git repository state."""

    branch: str = "(unavailable)"
    commit: str = "(unavailable)"
    status: str = ""
    log: str = ""
    diff: str = ""
    dirty: bool = False
    ahead: int = 0
    behind: int = 0
    tags: str = ""
    stashes: str = ""
    untracked: list[str] = field(default_factory=list)


@dataclass
class ProjectStats:
    """Aggregate project statistics, aggregated from the flat scan records."""

    total_files: int = 0
    total_loc: int = 0
    code_lines: int = 0
    comment_lines: int = 0
    blank_lines: int = 0
    files_by_extension: dict[str, int] = field(default_factory=dict)
    largest_directories: list[tuple[str, int]] = field(default_factory=list)
    largest_files: list[tuple[str, int]] = field(default_factory=list)
    duplicate_files: list[tuple[str, list[str]]] = field(default_factory=list)
    broken_symlinks: list[str] = field(default_factory=list)
    temporary_files: list[str] = field(default_factory=list)
    unused_cache_files: list[str] = field(default_factory=list)
    empty_files: list[str] = field(default_factory=list)
    executable_scripts: list[str] = field(default_factory=list)
    hidden_files: int = 0
    binary_files: int = 0


@dataclass
class TodoItem:
    """A TODO / FIXME / BUG marker found in source."""

    path: str
    line_number: int
    kind: str
    content: str
    # What the occurrence means (core/markers.py): actionable, historical, safety,
    # development or mention. "" = not classified yet (an older cache entry);
    # consumers then classify from `content`.
    # معنای این مورد؛ "" یعنی هنوز طبقه‌بندی نشده (مثلاً کش قدیمی).
    category: str = ""


@dataclass
class SecretFinding:
    """A location where a hardcoded-secret-shaped pattern was found.

    Deliberately holds no `value`/`matched_text` field -- only enough to
    locate and classify the finding, so the finding itself can never leak
    the secret it's warning about (AGENTS.md §4.10).
    """

    path: str
    line_number: int
    pattern_name: str
    # Set by the scanner (the only layer that actually knows the file's
    # location) when the match sits under tests/. health.py used to try to
    # infer this from pattern_name text, which never worked -- see the fix
    # in core/health.py and core/secrets.py.
    #
    # توسط اسکنر (تنها لایه‌ای که واقعاً مسیر فایل را می‌داند) هنگامی که
    # مورد مطابقت‌یافته زیر tests/ باشد تنظیم می‌شود. health.py قبلاً سعی
    # می‌کرد این را از متن pattern_name استنتاج کند که هرگز کار نمی‌کرد --
    # اصلاح مربوطه را در core/health.py و core/secrets.py ببینید.
    is_test_fixture: bool = False


@dataclass(frozen=True)
class CoverageGap:
    """One requested check that did NOT run to a verdict (core/execution_coverage.py).

    `state` is one of core/check_states.py: skipped, inconclusive, unavailable or
    unknown; `reason` is the short human reason the check itself gave.
    یک چک درخواست‌شده که به حکم نرسید؛ `state` از core/check_states.py می‌آید.
    """

    kind: str
    state: str
    reason: str = ""


@dataclass
class HealthScore:
    """Computed project health score and breakdown."""

    score: float = 0.0
    max_score: float = 100.0
    grade: str = "F"
    breakdown: dict[str, float] = field(default_factory=dict)
    recommendations: list[str] = field(default_factory=list)
    critical_failures: list[str] = field(default_factory=list)
    # R13-F: one stable id per critical failure, in the same order (core/
    # finding_identity.py). Empty when the list was not built by the health
    # score; then no entry is tied to another section.
    # R13-F: شناسه‌ی پایدار هر شکست بحرانی، به همان ترتیب.
    critical_ids: list[str] = field(default_factory=list)
    # How much of the score rests on checks that really ran. A check whose
    # tool is not installed is skipped, and a skipped check proves nothing:
    # `checks_skipped` names them, `confidence` is ran / (ran + skipped).
    # چه مقدار از امتیاز روی چک‌هایی است که واقعاً اجرا شده‌اند. چکی که ابزارش
    # نصب نیست رد می‌شود و چک ردشده چیزی ثابت نمی‌کند: `checks_skipped` اسم
    # آن‌ها را می‌آورد و `confidence` برابر ran / (ran + skipped) است.
    checks_run: int = 0
    checks_skipped: list[str] = field(default_factory=list)
    confidence: float = 1.0
    # Checks that exited 0 but could not finish: they prove nothing either, so
    # they lower `confidence` like a skipped check (not the score).
    # چک‌هایی که با کد ۰ تمام شده ولی کامل نشده‌اند: آن‌ها هم چیزی ثابت
    # نمی‌کنند و مثل چک ردشده `confidence` را پایین می‌آورند (نه امتیاز را).
    checks_inconclusive: list[str] = field(default_factory=list)
    # R13-B: EXECUTION COVERAGE, the only meaning of "how much was checked":
    # executed / requested, where a requested check is a record in the test,
    # quality or security results and "executed" means it reached a verdict
    # (passed or failed). None when nothing was requested: there is no
    # denominator, so there is no percentage (never 100%). It does NOT measure
    # how complete or correct the analysis is. `confidence` above is the LEGACY
    # field (deprecated): ran / (ran + distinct skipped or inconclusive kinds),
    # 1.0 when nothing was requested; it stays for compatibility with the exact
    # old arithmetic, and the reports no longer show it.
    # R13-B: «پوشش اجرا» تنها معنای «چقدر بررسی شد»: executed / requested؛ وقتی
    # هیچ چکی درخواست نشده None است (هرگز ۱۰۰٪ نیست). درستی تحلیل را نمی‌سنجد.
    # `confidence` بالا فیلد قدیمی (منسوخ) است و با همان حساب قبلی می‌ماند.
    execution_coverage: float | None = None
    checks_requested: int = 0
    checks_executed: int = 0
    coverage_by_group: dict[str, dict[str, int]] = field(default_factory=dict)
    coverage_gaps: list[CoverageGap] = field(default_factory=list)


@dataclass
class WorkspaceMember:
    """One member package/crate of a detected workspace. Populated by
    `core/workspace.py` -- see that module for detection logic and
    which workspace models are (and are not yet) supported.
    """

    # POSIX-style, relative to the project root ("." for the root
    # itself when the root manifest carries both a workspace table
    # and its own package -- a common, valid layout, e.g. Cargo).
    # به‌سبک POSIX، نسبت به ریشه‌ی پروژه (ریشه‌ی خودش وقتی مانیفست
    # ریشه هم جدول workspace دارد هم بسته‌ی خودش را -- چیدمانی رایج
    # و معتبر، مثلاً در Cargo).
    path: str
    # The member's own package name, read from its manifest. Falls
    # back to the directory name when that manifest could not be read
    # or names no package (a nested virtual manifest).
    # نام بسته‌ی خودِ عضو، از مانیفست خودش خوانده می‌شود. اگر آن
    # مانیفست خوانده نشود یا نامی نداشته باشد (یک مانیفست مجازیِ
    # تودرتو)، به نام دایرکتوری برمی‌گردد.
    name: str


@dataclass
class WorkspaceInfo:
    """A detected monorepo/workspace structure at the project root.

    Detection only -- which analyzer(s) actually run, and how their
    results roll up, is unchanged by this: `core/workspace.py`'s own
    docstring notes that the underlying tools (e.g. `cargo test
    --all`) are already workspace-aware for every ecosystem audited so
    far, so this is purely extra structure shown in the report, not a
    change to what gets executed.
    """

    # Which detector found this ("cargo" today; "npm"/"pnpm"/"yarn"/
    # "gradle"/"maven" are the documented next candidates, not yet
    # implemented -- see core/workspace.py's module docstring audit).
    kind: str
    members: list[WorkspaceMember] = field(default_factory=list)
    # Raw, unresolved exclude patterns from the workspace manifest
    # (e.g. Cargo's `[workspace] exclude = [...]`), kept for the
    # report to show verbatim.
    # الگوهای exclude خام و حل‌نشده از مانیفست workspace (مثلاً
    # `exclude` خودِ `[workspace]` در Cargo)، برای نمایش عیناً در
    # گزارش نگه داشته می‌شوند.
    exclude_patterns: list[str] = field(default_factory=list)


@dataclass
class HelmChart:
    """One detected Helm chart -- a directory containing `Chart.yaml`.
    Populated by `core/kubernetes.py`.
    """

    path: str
    name: str
    version: str = ""


@dataclass
class KustomizeOverlay:
    """One detected Kustomize overlay -- a directory containing
    `kustomization.yaml`/`.yml`. Populated by `core/kubernetes.py`.
    """

    path: str


@dataclass
class KubernetesManifest:
    """One raw Kubernetes manifest file: a YAML file whose documents carry
    `apiVersion` and `kind`. `resources` are `Kind/name` (or `Kind`).
    Populated by `core/kubernetes.py`.
    """

    path: str
    resources: list[str] = field(default_factory=list)


@dataclass
class KubernetesInfo:
    """Detected Helm charts, Kustomize overlays and raw manifests. What is
    run on them is `analyzers/kubernetes_analyzer.py`'s business; the
    totals are uncapped counts so nothing is silently lost.
    """

    helm_charts: list[HelmChart] = field(default_factory=list)
    kustomize_overlays: list[KustomizeOverlay] = field(default_factory=list)
    manifests: list[KubernetesManifest] = field(default_factory=list)
    total_manifest_files: int = 0


@dataclass
class ComposeService:
    """One service declared under a compose file's top-level
    `services` mapping. Populated by `core/compose.py`.
    """

    name: str
    image: str = ""
    builds: bool = False


@dataclass
class ComposeFile:
    """One detected Docker Compose file and its declared services
    (empty when the file is malformed or declares none).
    """

    path: str
    services: list[ComposeService] = field(default_factory=list)


@dataclass
class ComposeInfo:
    """Detected Docker Compose files in the project. Detection only --
    see `core/compose.py`'s module docstring for what is deferred
    (execution, `include:`/`extends:`, override merging).
    """

    files: list[ComposeFile] = field(default_factory=list)


@dataclass
class MakefileEntry:
    """One detected Makefile and its explicit targets. Populated by
    `core/makefile.py`. `targets` may be capped; `total_targets` is the
    uncapped count so nothing is silently lost.
    """

    path: str
    targets: list[str] = field(default_factory=list)
    phony: list[str] = field(default_factory=list)
    default_target: str = ""
    total_targets: int = 0


@dataclass
class MakefileInfo:
    """Detected Makefiles in the project. Detection only -- see
    `core/makefile.py`'s module docstring for what is deferred
    (execution, `include` resolution, `.mk` fragments).
    `total_files` is the uncapped count of Makefiles found.
    """

    files: list[MakefileEntry] = field(default_factory=list)
    total_files: int = 0


@dataclass
class Component:
    """One component of a hybrid project. Populated by
    `core/components.py`. `role` is application | infrastructure | ci |
    documentation | configuration; `kind` is a finer label only when
    concrete evidence supports it, else empty. `path` is relative,
    posix-style, `.` for the root.
    """

    path: str
    role: str
    kind: str = ""
    languages: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)


@dataclass
class ComponentLink:
    """A relationship between components. This round: `relation` is
    always `builds` (a Compose file building an application
    directory), so `target` is an application component's path.
    """

    source: str
    target: str
    relation: str
    evidence: str = ""


@dataclass
class ComponentsInfo:
    """Component view of a hybrid project; absent for ordinary
    projects. Totals are uncapped counts so nothing is silently lost.
    """

    components: list[Component] = field(default_factory=list)
    links: list[ComponentLink] = field(default_factory=list)
    total_components: int = 0
    total_links: int = 0


@dataclass
class MonorepoTask:
    """A Turborepo task or an Nx target as declared: its name, the raw `dependsOn`
    entries and a short detail ("cache off", "executor ..."). Static, never run.
    """

    name: str
    depends_on: list[str] = field(default_factory=list)
    detail: str = ""


@dataclass
class MonorepoProject:
    """An Nx project found through a `project.json` or an `nx.targets` block."""

    path: str
    name: str
    name_declared: bool = True
    targets: list[MonorepoTask] = field(default_factory=list)
    targets_total: int = 0


@dataclass
class MonorepoToolInfo:
    """Turborepo or Nx, as far as the repository's own files say (see
    `core/monorepo_tools.py`). `*_total` count everything found; the lists are
    capped. `notes` say what was not read and why.
    """

    kind: str  # "turbo" | "nx"
    config_files: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)
    tasks: list[MonorepoTask] = field(default_factory=list)
    tasks_total: int = 0
    projects: list[MonorepoProject] = field(default_factory=list)
    projects_total: int = 0
    notes: list[str] = field(default_factory=list)


@dataclass
class FrameworkEntry:
    """A framework recognised from a DECLARED dependency (core/frameworks.py).

    Not proof of use: `name` is the dependency as the manifest spells it,
    `label` comes from a fixed table, `scope` is `runtime` or `dev` only where
    the manifest makes it unambiguous, `manifest` is the project-relative file
    it was read from.
    """

    name: str
    label: str
    scope: str = ""
    manifest: str = ""


@dataclass
class RelevantSnippet:
    """Lines `start`..`end` (1-based, inclusive) of a file, and why they matter."""

    start: int
    end: int
    reason: str
    lines: list[str] = field(default_factory=list)


@dataclass
class RelevantFile:
    path: str
    why: list[str] = field(default_factory=list)
    score: int = 0
    same_as: list[str] = field(default_factory=list)
    snippets: list[RelevantSnippet] = field(default_factory=list)


@dataclass
class RelevantSource:
    """The L4 result (core/relevant_source.py). `text` is the canonical output
    the byte budget applies to; `files` is an index of what it shows."""

    tokens: int = 6000
    bytes_cap: int = 18000
    bytes_used: int = 0
    text: str = ""
    files: list[RelevantFile] = field(default_factory=list)
    omitted_files: int = 0
    omitted_snippets: int = 0
    withheld_lines: int = 0
    unreadable_files: int = 0


@dataclass(frozen=True)
class Failure:
    """One classified failure of a check (core/failures.py, R13-A).

    `category` is one of constants.FAILURE_CATEGORIES; `cause` says whether the
    tool exited with a code or the runner could not run it; `subject` names
    what the tool checks; `signals` are labels of the evidence that decided the
    category (never raw output). One check result can give several failures
    (cargo deny can report advisories and policy violations in one run).
    یک شکست طبقه‌بندی‌شده؛ `signals` فقط برچسب شواهد است، نه خروجی خام.
    """

    tool: str
    group: str
    category: str
    cause: str = "exit_code"
    subject: str = ""
    returncode: int = 0
    summary: str = ""
    signals: tuple[str, ...] = ()


@dataclass(frozen=True)
class Advisory:
    """One dependency advisory reported by a security tool (core/advisories.py).

    This is what the tool said, not a verdict on the project: `applicability` is
    "unknown" unless evidence of reachability was gathered, and `severity` is the
    upstream value when the tool printed one, `None` when it did not (never
    guessed). `sources` names every check that reported it (cargo audit and
    cargo deny report the same advisory once here).
    یک advisory وابستگی؛ آنچه ابزار گفته، نه حکم درباره‌ی پروژه. severity وقتی
    ابزار چیزی نچاپیده `None` است (هرگز حدس زده نمی‌شود).
    """

    id: str
    package: str
    version: str
    kind: str
    title: str = ""
    severity: str | None = None
    fixed_versions: tuple[str, ...] = ()
    url: str = ""
    sources: tuple[str, ...] = ()
    database: str = ""
    applicability: str = "unknown"


@dataclass
class ReportData:
    """Complete data package used to render any report format."""

    project_root: Path
    generated_at: datetime
    environment: EnvironmentInfo
    git: GitSnapshot
    stats: ProjectStats
    detection: ProjectDetection = field(default_factory=ProjectDetection)
    used_rust_core: bool = False
    todos: list[TodoItem] = field(default_factory=list)
    # Markers dropped by the TODO exclusions; the report states the number.
    # تعداد markerهای حذف‌شده با استثناها؛ گزارش این عدد را اعلام می‌کند.
    todos_suppressed: int = 0
    # Paths the scan could not read (permission denied, vanished): how many, and
    # the first few reasons. Both stay empty on a clean scan.
    # مسیرهایی که اسکن نتوانست بخواند؛ در اسکن سالم هر دو خالی می‌مانند.
    scan_skipped: int = 0
    scan_skipped_samples: list[str] = field(default_factory=list)
    test_results: list[CommandResult] = field(default_factory=list)
    quality_results: list[CommandResult] = field(default_factory=list)
    security_results: list[CommandResult] = field(default_factory=list)
    tree_text: str = ""
    included_files: list[Path] = field(default_factory=list)
    skipped_files: list[tuple[Path, int]] = field(default_factory=list)
    excluded_secret_files: list[Path] = field(default_factory=list)
    secret_findings: list[SecretFinding] = field(default_factory=list)
    health: HealthScore | None = None
    known_issues: list[str] = field(default_factory=list)
    # R13-F: the id of each known issue, in the same order (empty when not built
    # from classified failures).
    # R13-F: شناسه‌ی هر known issue، به همان ترتیب.
    known_issue_ids: list[str] = field(default_factory=list)
    # Classified failures of the checks (core/failures.py); empty when every check
    # passed, was skipped or was inconclusive.
    # شکست‌های طبقه‌بندی‌شده‌ی چک‌ها؛ وقتی همه موفق/رد/نامعلوم‌اند خالی است.
    failures: list[Failure] = field(default_factory=list)
    # R13-C: dependency advisories parsed from cargo audit / cargo deny output,
    # one entry per (id, package, version); empty when none was reported.
    # R13-C: advisoryهای وابستگی از خروجی cargo audit / cargo deny.
    advisories: list[Advisory] = field(default_factory=list)
    # R14-A: the repository structure (imports and cycles); None unless `--structure`
    # was given, so a default run is byte-identical.
    # R14-A: ساختار مخزن (importها و چرخه‌ها)؛ بدون `--structure` برابر None است.
    structure: StructureData | None = None
    # R14-D1 (S2): the comparison of the structure with a reference snapshot, as the
    # canonical payload of `structure/compare.py`; None unless `--structure-baseline`.
    # R14-D1 (S2): مقایسه‌ی ساختار با snapshot مرجع (payload استاندارد compare.py)؛
    # بدون `--structure-baseline` برابر None است.
    structure_comparison: dict[str, Any] | None = None
    # R14-B: architecture metrics and findings, only with `--architecture`.
    # R14-B: معیارها و یافته‌های معماری، فقط با `--architecture`.
    structure_architecture: dict[str, Any] | None = None
    # `--impact` / `--impact-since` (docs/R14B_PLAN.md section 4); `None` when not asked.
    # فقط با `--impact` یا `--impact-since` پر می‌شود.
    structure_impact: dict[str, Any] | None = None
    # R14-D1 (F1): the findings compared with a reference report (`--baseline`), as
    # the payload of `core/baseline.py`; None without the option.
    # R14-D1 (F1): یافته‌ها در مقایسه با گزارش مرجع (`--baseline`)؛ بدون گزینه None.
    baseline: dict[str, Any] | None = None
    ai_summary: str = ""
    suggested_reading_order: list[str] = field(default_factory=list)
    workspace: WorkspaceInfo | None = None
    kubernetes: KubernetesInfo | None = None
    compose: ComposeInfo | None = None
    makefile: MakefileInfo | None = None
    components: ComponentsInfo | None = None
    # Turborepo / Nx declared tasks (core/monorepo_tools.py); empty unless a
    # config file was found, so other reports stay byte-identical.
    monorepo_tools: list[MonorepoToolInfo] = field(default_factory=list)
    # Frameworks recognised from declared dependencies (core/frameworks.py);
    # empty unless a manifest declares a known one, so other reports stay
    # byte-identical.
    # فریم‌ورک‌های شناخته‌شده از وابستگی‌های اعلام‌شده؛ در حالت عادی خالی.
    frameworks_declared: list[FrameworkEntry] = field(default_factory=list)
    # The L4 relevant source subset; None unless `--relevant-source` was given,
    # so a default run is byte-identical.
    # زیرمجموعه‌ی کد منبع مرتبط؛ بدون `--relevant-source` برابر None است.
    relevant_source: RelevantSource | None = None
    extra: dict[str, Any] = field(default_factory=dict)
    # Workspaces after the first one (a repository with both a Cargo and a
    # Node workspace). `workspace` stays the first so every existing reader
    # keeps working; empty for every ordinary project.
    # workspaceهای بعد از اولی؛ `workspace` همان اولی می‌ماند.
    extra_workspaces: list[WorkspaceInfo] = field(default_factory=list)
    # Directories that ran checks of their own (hybrid components, workspace
    # members, nested packages); empty for an ordinary project. The report
    # groups results by these labels (core/package_summary.py).
    # پوشه‌هایی که چک‌های خودشان را اجرا کرده‌اند؛ برای پروژه‌ی معمولی خالی.
    package_paths: list[str] = field(default_factory=list)

    @property
    def all_workspaces(self) -> list[WorkspaceInfo]:
        """`workspace` followed by `extra_workspaces`; empty when none."""
        first = [self.workspace] if self.workspace is not None else []
        return [*first, *self.extra_workspaces]
