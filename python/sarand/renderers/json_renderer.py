"""JSON report renderer."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any

from sarand.core.architecture import build_architecture
from sarand.core.check_states import check_state
from sarand.core.finding_identity import failure_id
from sarand.core.markers import category_counts, marker_category
from sarand.core.package_summary import summarize_packages
from sarand.core.quick_context import build_quick_context
from sarand.core.risks import evaluate_risks
from sarand.models.results import (
    CommandResult,
    HealthScore,
    ReportData,
    WorkspaceInfo,
)
from sarand.progress import status

# Version of the JSON schema (docs/JSON_SCHEMA.md), `MAJOR.MINOR`, independent of
# the program's version. Adding a key or field bumps MINOR; removing, renaming,
# retyping or changing the meaning of one bumps MAJOR. A test keeps the document
# and this constant in step.
# نسخه‌ی شمای JSON؛ مستقل از نسخه‌ی برنامه. جزئیات در docs/JSON_SCHEMA.md.
JSON_SCHEMA_VERSION = "1.15"


def _result_payload(result: CommandResult) -> dict[str, Any]:
    """A result as a dict; the inconclusive field appears only when set.

    `state` (schema 1.6) is the shared reading of the check's state
    (core/check_states.py), so a reader does not have to derive it from `skipped`,
    `inconclusive_reason` and the exit code.
    `state` (شمای ۱٫۶) برداشت مشترک از وضعیت چک است، تا خواننده خودش استنتاج نکند.
    """
    payload = {**result.__dict__, "state": check_state(result)}
    # `runner_cause` is an in-memory fact for the failure classifier, not part of
    # the report (SAR-03); the golden snapshots and the schema stay unchanged.
    # `runner_cause` فقط داخل حافظه است و در گزارش نمی‌آید.
    payload.pop("runner_cause", None)
    if not payload.get("inconclusive_reason"):
        payload.pop("inconclusive_reason", None)
    return payload


def _health_payload(health: HealthScore | None) -> dict[str, Any] | None:
    if health is None:
        return None
    payload = dict(health.__dict__)
    # `checks_inconclusive` is always present since schema 1.6 (an empty list means
    # none was inconclusive); it used to be left out when empty.
    # از شمای ۱٫۶ همیشه حاضر است (فهرست خالی یعنی هیچ‌کدام)؛ قبلاً خالی حذف می‌شد.
    # R13-F: finding ids of the critical failures (schema 1.5); absent when the
    # health score carries none.
    # R13-F: شناسه‌ی شکست‌های بحرانی؛ وقتی نیست غایب.
    if not payload.get("critical_ids"):
        payload.pop("critical_ids", None)
    return payload


def _workspace_payload(workspace: WorkspaceInfo) -> dict[str, Any]:
    return {
        "kind": workspace.kind,
        "members": [m.__dict__ for m in workspace.members],
        "exclude_patterns": workspace.exclude_patterns,
    }


def render(
    data: ReportData, *, include_source: bool = True, full_output: bool = False
) -> str:
    status("Rendering JSON report...")

    def default(obj: Any) -> Any:
        if isinstance(obj, Path):
            return str(obj)
        if isinstance(obj, datetime):
            return obj.isoformat()
        if hasattr(obj, "__dataclass_fields__"):
            return {k: getattr(obj, k) for k in obj.__dataclass_fields__}
        return str(obj)

    payload = {
        "schema_version": JSON_SCHEMA_VERSION,
        "project_root": str(data.project_root),
        "quick_context": asdict(build_quick_context(data)),
        "architecture": asdict(build_architecture(data)),
        "risks": asdict(evaluate_risks(data)),
        "generated_at": data.generated_at.isoformat(),
        "used_rust_core": data.used_rust_core,
        "detection": data.detection.__dict__,
        "environment": data.environment.__dict__,
        "git": data.git.__dict__,
        "stats": data.stats.__dict__,
        "todos": [{**t.__dict__, "category": marker_category(t)} for t in data.todos],
        "test_results": [_result_payload(r) for r in data.test_results],
        "quality_results": [_result_payload(r) for r in data.quality_results],
        "security_results": [_result_payload(r) for r in data.security_results],
        "health": _health_payload(data.health),
        "known_issues": data.known_issues,
        "ai_summary": data.ai_summary,
        "suggested_reading_order": data.suggested_reading_order,
        "included_files": [p.as_posix() for p in data.included_files],
        "skipped_files": [(p.as_posix(), s) for p, s in data.skipped_files],
        "excluded_secret_files": [p.as_posix() for p in data.excluded_secret_files],
        "secret_findings": [f.__dict__ for f in data.secret_findings],
    }

    # Only present when a workspace was actually detected, same
    # rationale as `source_files` below: an ordinary, non-workspace
    # project's JSON output must not gain a new key just because this
    # feature exists (and, not incidentally, keeps the existing golden
    # snapshots -- item 6.1 -- untouched by this unrelated addition).
    #
    # فقط وقتی workspace واقعاً تشخیص داده شده باشد حاضر است، همان
    # منطق `source_files` پایین‌تر: خروجی JSON یک پروژه‌ی معمولیِ
    # غیر-workspace نباید فقط به‌خاطر وجود این قابلیت یک کلید جدید
    # بگیرد (و، نه اتفاقی، snapshotهای golden موجود -- آیتم ۶.۱ -- را
    # با این افزوده‌ی نامرتبط دست‌نخورده نگه می‌دارد).
    # Only a run that suppressed some TODO markers gets this key (ordinary
    # reports and the golden snapshots stay byte-identical).
    # فقط اجرایی که چند marker را حذف کرده این کلید را می‌گیرد.
    if data.todos_suppressed:
        payload["todos_suppressed"] = data.todos_suppressed
    # R13-E: how many markers are in each category (schema 1.4); present when any
    # marker was found. Only `actionable` ones are scored.
    # R13-E: شمار مارکرها در هر دسته؛ فقط actionable امتیاز دارد.
    if data.todos:
        payload["todo_categories"] = category_counts(data.todos)
    # Same rule: a clean scan gets no new keys.
    # همان قاعده: اسکن سالم کلید تازه نمی‌گیرد.
    # Only a run with `--relevant-source` gets this key, so the default report
    # stays byte-identical.
    # فقط اجرای دارای `--relevant-source` این کلید را می‌گیرد.
    # R13-A: the classified failures of the checks (schema 1.1). Absent when no
    # check failed, like the other optional keys.
    # R13-A: شکست‌های طبقه‌بندی‌شده (شمای ۱٫۱)؛ وقتی چکی شکست نخورده غایب است.
    if data.failures:
        # R13-F: each failure carries its stable id (schema 1.5).
        # R13-F: هر شکست شناسه‌ی پایدار خود را دارد.
        payload["failures"] = [
            {**asdict(f), "id": failure_id(f)} for f in data.failures
        ]
    # R13-F: the id of each known issue, same order as `known_issues`.
    # R13-F: شناسه‌ی هر known issue، به همان ترتیب.
    if data.known_issue_ids:
        payload["known_issue_ids"] = data.known_issue_ids
    # R14-A (schema 1.7, extended in 1.8, 1.9 and 1.10): the repository structure, only with
    # `--structure`.
    # R14-A (شمای ۱٫۷، گسترش در ۱٫۸ و ۱٫۹ و ۱٫۱۰): ساختار مخزن، فقط با `--structure`.
    if data.structure is not None:
        # Imported here, not at the top: a report without a structure must not load
        # the structure package (docs/FINDINGS_BASELINE.md, "Independence").
        # اینجا import می‌شود، نه بالای فایل: گزارش بدون ساختار نباید بسته‌ی structure
        # را بارگذاری کند.
        from sarand.structure.serialize import structure_payload

        payload["structure"] = structure_payload(data.structure)
    # R14-D1 (schema 1.11): what changed against a reference snapshot, only with
    # `--structure-baseline` (docs/STRUCTURE_BASELINE.md).
    # R14-D1 (شمای ۱٫۱۱): آنچه نسبت به snapshot مرجع تغییر کرده؛ فقط با
    # `--structure-baseline`.
    if data.structure_comparison is not None:
        payload["structure_comparison"] = data.structure_comparison

    # `--architecture` (docs/R14B_PLAN.md section 3), added in schema 1.14.
    # `--architecture`، اضافه‌شده در شمای ۱٫۱۴.
    if data.structure_architecture is not None:
        payload["structure_architecture"] = data.structure_architecture
    # `--impact` / `--impact-since` (docs/R14B_PLAN.md section 4), added in schema 1.15.
    # `--impact` و `--impact-since`، اضافه‌شده در شمای ۱٫۱۵.
    if data.structure_impact is not None:
        payload["structure_impact"] = data.structure_impact
    # R14-D1 (schema 1.12): the findings against a reference report, only with
    # `--baseline` (docs/FINDINGS_BASELINE.md).
    # R14-D1 (شمای ۱٫۱۲): یافته‌ها در مقایسه با گزارش مرجع؛ فقط با `--baseline`.
    if data.baseline is not None:
        payload["baseline"] = data.baseline
    # R13-C: the dependency advisories the security tools reported (schema 1.3),
    # absent when none was reported. Tool results; applicability is "unknown".
    # R13-C: advisoryهای گزارش‌شده توسط ابزارهای امنیتی (شمای ۱٫۳)؛ وقتی نیست غایب.
    if data.advisories:
        payload["advisories"] = [asdict(a) for a in data.advisories]
    if data.relevant_source is not None:
        from sarand.core.relevant_source import relevant_source_payload

        payload["relevant_source"] = relevant_source_payload(data.relevant_source)
    if data.scan_skipped:
        payload["scan_skipped"] = data.scan_skipped
        payload["scan_skipped_samples"] = data.scan_skipped_samples
    if data.workspace is not None:
        payload["workspace"] = _workspace_payload(data.workspace)
    # Only a repository with more than one workspace gets this key (the
    # first entry equals `workspace`), so ordinary reports and the golden
    # snapshots stay byte-identical.
    # فقط مخزنی با بیش از یک workspace این کلید را می‌گیرد.
    if data.extra_workspaces:
        payload["workspaces"] = [_workspace_payload(w) for w in data.all_workspaces]
    # Only a project whose packages ran checks of their own gets this key.
    # فقط پروژه‌ای که بسته‌هایش چک‌های خودشان را اجرا کرده این کلید را می‌گیرد.
    package_results = summarize_packages(
        data.package_paths,
        data.test_results,
        data.quality_results,
        data.security_results,
    )
    if package_results:
        payload["package_results"] = [asdict(s) for s in package_results]

    # Same conditional-key contract as `workspace` above: absent
    # entirely unless Helm charts or Kustomize overlays were detected.
    # همان قرارداد کلیدِ شرطیِ `workspace` بالا: کاملاً غایب مگر اینکه
    # چارت Helm یا overlay Kustomize تشخیص داده شده باشد.
    if data.kubernetes is not None:
        kubernetes_payload: dict[str, Any] = {
            "helm_charts": [c.__dict__ for c in data.kubernetes.helm_charts],
            "kustomize_overlays": [
                o.__dict__ for o in data.kubernetes.kustomize_overlays
            ],
        }
        # Raw manifests only when found, so the key set of a report that has
        # none is exactly what it was before. / فقط وقتی پیدا شده باشند.
        if data.kubernetes.manifests:
            kubernetes_payload["manifests"] = [
                m.__dict__ for m in data.kubernetes.manifests
            ]
            kubernetes_payload["total_manifest_files"] = (
                data.kubernetes.total_manifest_files
            )
        payload["kubernetes"] = kubernetes_payload

    # Same conditional-key contract as `workspace`/`kubernetes` above:
    # absent entirely unless a Docker Compose file was detected.
    # همان قرارداد کلیدِ شرطیِ `workspace`/`kubernetes` بالا: کاملاً
    # غایب مگر اینکه فایل Docker Compose تشخیص داده شده باشد.
    if data.compose is not None:
        payload["compose"] = {"files": [asdict(f) for f in data.compose.files]}

    # Same conditional-key contract as `workspace`/`kubernetes`/`compose`
    # above: absent entirely unless a Makefile was detected.
    # همان قرارداد کلیدِ شرطیِ بالا: کاملاً غایب مگر اینکه Makefile
    # تشخیص داده شده باشد.
    if data.makefile is not None:
        payload["makefile"] = {
            "files": [asdict(f) for f in data.makefile.files],
            "total_files": data.makefile.total_files,
        }

    # Declared Turborepo / Nx tasks (core/monorepo_tools.py): same contract,
    # absent entirely unless a config file was found.
    # taskهای اعلام‌شده‌ی Turborepo/Nx: کلید شرطی، غایب مگر اینکه فایل پیدا شود.
    if data.monorepo_tools:
        payload["monorepo_tools"] = [asdict(tool) for tool in data.monorepo_tools]

    # Same conditional-key contract as the other optional sections:
    # absent entirely unless the project was detected as hybrid.
    # همان قرارداد کلیدِ شرطیِ بخش‌های اختیاریِ دیگر: کاملاً غایب مگر
    # اینکه پروژه ترکیبی تشخیص داده شده باشد.
    if data.components is not None:
        payload["components"] = {
            "components": [asdict(c) for c in data.components.components],
            "links": [asdict(link) for link in data.components.links],
            "total_components": data.components.total_components,
            "total_links": data.components.total_links,
        }

    # BUG FIX: `include_source` was accepted in the signature (interface
    # parity with every other renderer) but never actually read in this
    # function body -- so JSON output never contained a single byte of
    # source code, regardless of --no-source/--full, even though
    # `included_files` (just the *paths*) was right there implying
    # completeness. For an AI-facing structured format this is the one
    # gap that matters most, since it's the format most likely to be fed
    # straight into another model's context. Mirrors the same per-file
    # embed markdown.py/html.py already do.
    #
    # اصلاح باگ: `include_source` در امضای تابع پذیرفته می‌شد (برای
    # هم‌شکلی رابط با بقیه‌ی رندرکننده‌ها) ولی هرگز در بدنه‌ی تابع خوانده
    # نمی‌شد -- پس خروجی JSON صرف‌نظر از --no-source/--full حتی یک بایت
    # کد منبع هم نداشت، با اینکه `included_files` (فقط *مسیرها*) درست
    # همان‌جا بود و القای کامل‌بودن می‌کرد. برای یک فرمت ساخت‌یافته‌ی
    # رو-به-AI، این دقیقاً همان خلأیی است که بیشترین اهمیت را دارد، چون
    # محتمل‌ترین فرمت برای تغذیه‌ی مستقیم context یک مدل دیگر است. همان
    # embed تک‌فایلی که markdown.py/html.py از قبل دارند اینجا هم تکرار
    # می‌شود.
    if include_source:
        source_files: list[dict[str, Any]] = []
        for rel in data.included_files:
            full = data.project_root / rel
            try:
                content = full.read_text(encoding="utf-8", errors="replace")
            except OSError as exc:
                content = f"(error reading file: {exc})"
            try:
                size = full.stat().st_size
            except OSError:
                size = 0
            source_files.append(
                {"path": rel.as_posix(), "size": size, "content": content}
            )
        payload["source_files"] = source_files

    return json.dumps(payload, indent=2, default=default, ensure_ascii=False)
