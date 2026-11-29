"""Regression tests for the external audit findings SAR-02 .. SAR-22.

Each test names the finding it pins; see docs/AUDIT_REMEDIATION_SAR.md.
"""

from __future__ import annotations

import asyncio
import json
import os
import stat
import sys
import time
from pathlib import Path

import pytest
from sarand.core import baseline, cache, license_policy, workspace
from sarand.core.failures import execution_cause
from sarand.device_report import config as device_config
from sarand.device_report.walking import path_size_bytes
from sarand.renderers.markdown import _fenced
from sarand.utils import resources
from sarand.utils.command import make_command_result, run_cmd, run_cmd_async
from sarand.utils.fs import atomic_write_text

posix_only = pytest.mark.skipif(sys.platform == "win32", reason="POSIX behaviour")


# --- SAR-03 / SAR-04: runner ------------------------------------------------------


@posix_only
def test_sar03_a_tool_printing_the_sentinel_and_exiting_124_is_not_a_timeout(
    tmp_path: Path,
) -> None:
    argv = ["sh", "-c", "echo 'Command timed out.'; exit 124"]
    rc, out, dur = asyncio.run(run_cmd_async(argv, tmp_path, timeout=10))
    assert rc == 124
    assert execution_cause(make_command_result("tool", rc, out, dur)) == ""


@posix_only
def test_sar03_a_real_timeout_is_still_a_timeout(tmp_path: Path) -> None:
    rc, out, dur = asyncio.run(
        run_cmd_async(["sh", "-c", "sleep 5"], tmp_path, timeout=1)
    )
    assert rc == 124
    assert execution_cause(make_command_result("tool", rc, out, dur)) == "timeout"


def test_sar03_a_missing_tool_is_reported_by_the_runner(tmp_path: Path) -> None:
    rc, out, dur = asyncio.run(
        run_cmd_async(["sarand-no-such-tool-xyz"], tmp_path, timeout=5)
    )
    assert (
        execution_cause(make_command_result("tool", rc, out, dur)) == "tool_not_found"
    )


def test_sar03_an_untagged_result_falls_back_to_the_sentinel_text() -> None:
    result = make_command_result("tool", 124, "partial\nCommand timed out.", 0.0)
    assert result.runner_cause is None
    assert execution_cause(result) == "timeout"


@posix_only
def test_sar04_a_grandchild_holding_the_pipe_cannot_outlive_the_timeout(
    tmp_path: Path,
) -> None:
    started = time.perf_counter()
    rc, _, _ = asyncio.run(
        run_cmd_async(["sh", "-c", "sleep 8 & exit 0"], tmp_path, timeout=1)
    )
    assert rc == 124
    assert time.perf_counter() - started < 6


@posix_only
def test_sar04_the_sync_runner_is_bounded_too(tmp_path: Path) -> None:
    started = time.perf_counter()
    rc, _, _ = run_cmd(["sh", "-c", "sleep 8 & exit 0"], tmp_path, timeout=1)
    assert rc == 124
    assert time.perf_counter() - started < 6


# --- SAR-05: SPDX ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("MIT AND Apache-2.0", [["MIT", "Apache-2.0"]]),
        ("MIT OR Apache-2.0", [["MIT"], ["Apache-2.0"]]),
        (
            "(MIT OR Apache-2.0) AND GPL-3.0-only",
            [["MIT", "GPL-3.0-only"], ["Apache-2.0", "GPL-3.0-only"]],
        ),
        (
            "MIT OR (Apache-2.0 AND GPL-3.0-only)",
            [["MIT"], ["Apache-2.0", "GPL-3.0-only"]],
        ),
        (
            "MIT AND (Apache-2.0 OR GPL-3.0-only)",
            [["MIT", "Apache-2.0"], ["MIT", "GPL-3.0-only"]],
        ),
        ("((MIT OR ISC))", [["MIT"], ["ISC"]]),
        ("GPL-2.0-only WITH Classpath-exception-2.0", [["GPL-2.0-only"]]),
        ("MIT AND MIT", [["MIT"]]),
    ],
)
def test_sar05_expressions_keep_their_logical_structure(
    text: str, expected: list[list[str]]
) -> None:
    assert license_policy.license_alternatives(text) == expected


@pytest.mark.parametrize(
    "text", ["((MIT)", "MIT)", "MIT OR", "AND MIT", "", "Some Vendor License"]
)
def test_sar05_invalid_expressions_stay_one_opaque_entry(text: str) -> None:
    assert license_policy.license_alternatives(text) == [[text.strip()]]


def test_sar05_mit_alone_does_not_satisfy_a_gpl_conjunction() -> None:
    policy = license_policy.LicensePolicy(
        allow=("MIT", "Apache-2.0"), deny=(), warn=(), unknown="warn", exceptions=()
    )
    judged = [
        license_policy._judge_alternative(ids, policy)[0]
        for ids in license_policy.license_alternatives(
            "(MIT OR Apache-2.0) AND GPL-3.0-only"
        )
    ]
    assert min(judged) == 2


# --- SAR-02 / SAR-20: baseline -----------------------------------------------------


def _current(**kwargs: object) -> baseline.FindingsView:
    base: dict[str, object] = {
        "schema": (1, 12),
        "failures": [],
        "advisories": [],
        "secret_findings": [],
        "test_results": [],
        "quality_results": [],
        "security_results": [],
        "included_files": [],
        "excluded_secret_files": [],
        "skipped_files": [],
    }
    base.update(kwargs)
    return baseline.current_view(**base)  # type: ignore[arg-type]


def _reference_with_secret(path: str) -> baseline.FindingsView:
    return baseline.read_report_view(
        {
            "schema_version": "1.12",
            "secret_findings": [{"path": path, "pattern_name": "AWS key"}],
        }
    )


def test_sar02_a_file_excluded_by_name_is_not_checked_not_fixed() -> None:
    result = baseline.compare_findings(
        _reference_with_secret("credentials.json"),
        _current(excluded_secret_files=["credentials.json"]),
    )
    assert result["summary"]["secrets"]["fixed"] == 0
    assert result["summary"]["secrets"]["not_checked"] == 1


def test_sar02_a_really_scanned_file_without_the_secret_is_fixed() -> None:
    result = baseline.compare_findings(
        _reference_with_secret("src/app.py"), _current(included_files=["src/app.py"])
    )
    assert result["summary"]["secrets"]["fixed"] == 1


def test_sar02_a_file_excluded_after_a_content_finding_counts_as_scanned() -> None:
    result = baseline.compare_findings(
        _reference_with_secret("src/app.py"),
        _current(excluded_secret_files=["src/app.py"]),
    )
    assert result["summary"]["secrets"]["fixed"] == 1


@pytest.mark.parametrize(
    "item",
    [
        {"tool": "t", "group": "quality", "category": "lint", "returncode": None},
        {"tool": "t", "group": "quality", "category": "lint", "returncode": []},
        {"tool": "t", "group": "quality", "category": "lint", "returncode": {}},
        {"tool": "t", "group": "quality", "category": "lint", "returncode": 1.5},
        {"tool": "t", "group": "quality", "category": "lint", "returncode": True},
        {"tool": "t", "group": "quality", "category": "lint", "signals": 5},
    ],
)
def test_sar20_malformed_failure_fields_are_a_clean_reference_error(
    item: dict[str, object],
) -> None:
    with pytest.raises(baseline.BaselineReferenceError):
        baseline.read_report_view({"schema_version": "1.12", "failures": [item]})


@pytest.mark.parametrize(
    "data",
    [
        {
            "schema_version": "1.12",
            "advisories": [{"id": "a", "package": "p", "sources": None}],
        },
        {
            "schema_version": "1.12",
            "advisories": [{"id": "a", "package": "p", "fixed_versions": 7}],
        },
        {
            "schema_version": "1.12",
            "quality_results": [{"kind": "ruff", "returncode": None}],
        },
    ],
)
def test_sar20_other_malformed_sections_are_a_clean_reference_error(
    data: dict[str, object],
) -> None:
    with pytest.raises(baseline.BaselineReferenceError):
        baseline.read_report_view(data)


def test_sar20_a_numeric_string_return_code_is_still_accepted() -> None:
    view = baseline.read_report_view(
        {
            "schema_version": "1.12",
            "failures": [
                {"tool": "t", "group": "quality", "category": "lint", "returncode": "2"}
            ],
        }
    )
    assert len(view.failures) == 1


# --- SAR-11: cache -----------------------------------------------------------------


def _write_cache_bytes(out: Path, root: Path, data: bytes) -> None:
    path = cache._cache_path(out, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


@pytest.mark.parametrize(
    "data",
    [b"", b"\xff\xfe\x00{", b"[1, 2]", b"null", b'{"files": "x"}', b"{not json"],
)
def test_sar11_a_damaged_cache_file_is_an_empty_cache(
    tmp_path: Path, data: bytes
) -> None:
    out, root = tmp_path / "out", tmp_path / "proj"
    root.mkdir()
    _write_cache_bytes(out, root, data)
    assert cache.load_cache(out, root) == {}


def test_sar11_malformed_entries_are_dropped_and_good_ones_kept(tmp_path: Path) -> None:
    out, root = tmp_path / "out", tmp_path / "proj"
    root.mkdir()
    good = {
        "hash": "h",
        "todos": [{"path": "a.py", "line_number": 1, "kind": "TODO", "content": "x"}],
        "secrets": [],
    }
    payload = {
        "version": cache._CACHE_VERSION,
        "rules_fingerprint": cache._rules_fingerprint(),
        "files": {
            "a.py": good,
            "b.py": "nope",
            "c.py": {"hash": 5},
            "d.py": {"hash": "h", "todos": [{"bogus": 1}]},
            "e.py": {"hash": "h", "secrets": "x"},
        },
    }
    _write_cache_bytes(out, root, json.dumps(payload).encode())
    assert list(cache.load_cache(out, root)) == ["a.py"]


def test_sar11_a_failed_save_keeps_the_previous_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out, root = tmp_path / "out", tmp_path / "proj"
    root.mkdir()
    cache.save_cache(out, root, {"a.py": {"hash": "h"}})
    before = cache._cache_path(out, root).read_bytes()

    def boom(*_args: object, **_kwargs: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        cache.save_cache(out, root, {"b.py": {"hash": "h2"}})
    assert cache._cache_path(out, root).read_bytes() == before
    assert not [
        p for p in cache._cache_path(out, root).parent.iterdir() if p.suffix == ".tmp"
    ]


# --- SAR-12: persisted configuration ------------------------------------------------


def _config_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    from sarand import userconfig

    monkeypatch.setattr(userconfig, "get_config_dir", lambda: tmp_path / "cfg")
    (tmp_path / "cfg").mkdir()
    return tmp_path / "cfg" / userconfig.CONFIG_FILE_NAME


@pytest.mark.parametrize(
    "data",
    [
        b"\xff\xfe",
        b"[1]",
        b"{bad",
        b'{"output_dir": 5}',
        b'{"output_dir": ["x"]}',
        b'{"output_dir": null}',
    ],
)
def test_sar12_a_broken_config_never_raises_and_gives_no_output_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, data: bytes
) -> None:
    from sarand import userconfig

    path = _config_home(tmp_path, monkeypatch)
    path.write_bytes(data)
    assert isinstance(userconfig.load_persisted_config(), dict)
    assert userconfig.persisted_output_dir() is None


def test_sar12_a_valid_output_dir_is_returned(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sarand import userconfig

    path = _config_home(tmp_path, monkeypatch)
    target = str(tmp_path / "reports")
    path.write_text(json.dumps({"output_dir": target}), encoding="utf-8")
    assert userconfig.persisted_output_dir() == target


# --- SAR-13: private RC state -------------------------------------------------------


@posix_only
@pytest.mark.parametrize("mask", [0o000, 0o022, 0o077])
def test_sar13_rc_state_and_chunks_are_private_whatever_the_umask(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mask: int
) -> None:
    from sarand.rc import state

    monkeypatch.setattr(state, "STATE_DIR", tmp_path / "rc")
    paths = state.Paths(tmp_path / "source.md")
    old = os.umask(mask)
    try:
        chunk = state.write_chunk(paths, 0, 0, "content")
    finally:
        os.umask(old)
    assert stat.S_IMODE(chunk.stat().st_mode) == 0o600


def test_sar13_an_undecodable_state_file_is_a_clean_exit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sarand.rc import state

    monkeypatch.setattr(state, "STATE_DIR", tmp_path / "rc")
    paths = state.Paths(tmp_path / "source.md")
    paths.state_file.parent.mkdir(parents=True)
    paths.state_file.write_bytes(b"\xff\xfe\x00")
    with pytest.raises(SystemExit):
        state.load_state(paths)


# --- atomic_write_text ---------------------------------------------------------------


@posix_only
def test_atomic_write_keeps_the_mode_of_the_file_it_replaces(tmp_path: Path) -> None:
    target = tmp_path / "report.md"
    target.write_text("old", encoding="utf-8")
    os.chmod(target, 0o640)
    atomic_write_text(target, "new")
    assert target.read_text(encoding="utf-8") == "new"
    assert stat.S_IMODE(target.stat().st_mode) == 0o640
    assert [p.name for p in tmp_path.iterdir()] == ["report.md"]


# --- SAR-06 / 07 / 08 / 14: device report ---------------------------------------------


def test_sar06_a_new_report_is_written_atomically_and_never_truncates_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sarand.device_report import command

    target = tmp_path / "report.md"
    target.write_text("previous good report", encoding="utf-8")
    monkeypatch.setattr(
        command,
        "generate_report",
        lambda _c: (_ for _ in ()).throw(RuntimeError("scan failed")),
    )
    monkeypatch.setattr(sys, "argv", ["x", "-r", str(tmp_path), "-o", str(target)])
    with pytest.raises(RuntimeError):
        command.main()
    assert target.read_text(encoding="utf-8") == "previous good report"


def test_sar07_excluded_paths_are_not_counted_in_a_size(tmp_path: Path) -> None:
    (tmp_path / "keep").mkdir()
    (tmp_path / "keep" / "a").write_bytes(b"x" * 100)
    (tmp_path / "skip").mkdir()
    (tmp_path / "skip" / "b").write_bytes(b"y" * 900)
    assert path_size_bytes(tmp_path) == 1000
    assert path_size_bytes(tmp_path, exclude_paths=[str(tmp_path / "skip")]) == 100


@posix_only
def test_sar08_a_hard_linked_file_is_counted_once(tmp_path: Path) -> None:
    (tmp_path / "a").write_bytes(b"x" * 1000)
    os.link(tmp_path / "a", tmp_path / "b")
    assert path_size_bytes(tmp_path) == 1000


@pytest.mark.parametrize(
    "extra",
    [
        ["-n", "-5"],
        ["-d", "-1"],
        ["-D", "-2"],
        ["-m", "nan"],
        ["-m", "inf"],
        ["-m", "-1"],
        ["-u", "-3"],
        ["--min-top-space", "-1"],
    ],
)
def test_sar14_nonsensical_numbers_are_rejected(
    tmp_path: Path, extra: list[str]
) -> None:
    args = device_config.build_parser().parse_args(
        ["-r", str(tmp_path), "-o", str(tmp_path / "o.md"), *extra]
    )
    with pytest.raises(ValueError):
        device_config.resolve_config(args)


def test_sar14_zero_keeps_its_documented_meaning(tmp_path: Path) -> None:
    args = device_config.build_parser().parse_args(
        [
            "-r",
            str(tmp_path),
            "-o",
            str(tmp_path / "o.md"),
            "-n",
            "0",
            "-m",
            "0",
            "-D",
            "0",
        ]
    )
    assert device_config.resolve_config(args).top_n == 0


# --- SAR-21: Cargo workspace ------------------------------------------------------------


def _crate(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    (path / "Cargo.toml").write_text(
        '[package]\nname = "x"\nversion = "0.1.0"\n', encoding="utf-8"
    )


def test_sar21_members_outside_the_root_are_ignored_and_nothing_raises(
    tmp_path: Path,
) -> None:
    root, outside = tmp_path / "proj", tmp_path / "outside"
    _crate(outside)
    _crate(root / "crates" / "a")
    members = f'"../outside", "{outside.as_posix()}", "{tmp_path.as_posix()}/*", "crates/../../outside", "crates/*"'
    (root / "Cargo.toml").write_text(
        f"[workspace]\nmembers = [{members}]\n", encoding="utf-8"
    )
    info = workspace._detect_cargo_workspace(root)
    assert info is not None
    assert [m.path for m in info.members] == ["crates/a"]


@posix_only
def test_sar21_a_symlink_leading_out_of_the_root_is_ignored(tmp_path: Path) -> None:
    root, outside = tmp_path / "proj", tmp_path / "outside"
    _crate(outside)
    root.mkdir()
    (root / "link").symlink_to(outside)
    (root / "Cargo.toml").write_text(
        '[workspace]\nmembers = ["link"]\n', encoding="utf-8"
    )
    info = workspace._detect_cargo_workspace(root)
    assert info is not None
    assert info.members == []


# --- SAR-22: Markdown fences -------------------------------------------------------------


@pytest.mark.parametrize("text", ["plain", "has ``` inside", "x ````` y", ""])
def test_sar22_the_fence_cannot_be_closed_by_the_text(text: str) -> None:
    opening, body, closing = _fenced(text, "md")
    fence = closing
    assert opening == fence + "md"
    assert len(fence) >= 3
    assert all(
        len(run) < len(fence)
        for run in body.replace("\n", " ").split(" ")
        if set(run) == {"`"}
    )


# --- SAR-16: cgroup limits -----------------------------------------------------------------


def test_sar16_cgroup_v2_cpu_quota(tmp_path: Path) -> None:
    (tmp_path / "cpu.max").write_text("150000 100000\n", encoding="ascii")
    assert resources.cgroup_cpu_limit(tmp_path) == 2
    (tmp_path / "cpu.max").write_text("max 100000\n", encoding="ascii")
    assert resources.cgroup_cpu_limit(tmp_path) is None


def test_sar16_cgroup_v1_cpu_quota(tmp_path: Path) -> None:
    (tmp_path / "cpu").mkdir()
    (tmp_path / "cpu" / "cpu.cfs_quota_us").write_text("50000\n", encoding="ascii")
    (tmp_path / "cpu" / "cpu.cfs_period_us").write_text("100000\n", encoding="ascii")
    assert resources.cgroup_cpu_limit(tmp_path) == 1
    (tmp_path / "cpu" / "cpu.cfs_quota_us").write_text("-1\n", encoding="ascii")
    assert resources.cgroup_cpu_limit(tmp_path) is None


def test_sar16_memory_headroom_v2_and_v1(tmp_path: Path) -> None:
    (tmp_path / "memory.max").write_text("1000\n", encoding="ascii")
    (tmp_path / "memory.current").write_text("400\n", encoding="ascii")
    assert resources.cgroup_memory_headroom(tmp_path) == 600
    assert resources.cap_available_memory(10_000, tmp_path) == 600
    assert resources.cap_available_memory(100, tmp_path) == 100
    (tmp_path / "memory.max").write_text("max\n", encoding="ascii")
    assert resources.cgroup_memory_headroom(tmp_path) is None
    v1 = tmp_path / "v1"
    (v1 / "memory").mkdir(parents=True)
    (v1 / "memory" / "memory.limit_in_bytes").write_text(str(1 << 62), encoding="ascii")
    assert resources.cgroup_memory_headroom(v1) is None


def test_sar16_unreadable_cgroup_files_are_no_limit(tmp_path: Path) -> None:
    assert resources.cgroup_cpu_limit(tmp_path / "missing") is None
    assert resources.cgroup_memory_headroom(tmp_path / "missing") is None
    count = resources.usable_cpu_count(tmp_path / "missing")
    assert count is None or count >= 1


# --- SAR-17: tree builder ---------------------------------------------------------------------


@posix_only
def test_sar17_the_python_tree_lists_a_symlinked_directory_without_entering_it(
    tmp_path: Path,
) -> None:
    from sarand.rust_bridge import _pure_python_tree

    outside, root = tmp_path / "outside", tmp_path / "proj"
    outside.mkdir()
    (outside / "secret.txt").write_text("x", encoding="utf-8")
    root.mkdir()
    (root / "link").symlink_to(outside)
    text = _pure_python_tree(root, frozenset(), 8, 100)
    assert "link/" in text
    assert "secret.txt" not in text


# --- SAR-10: line counting -----------------------------------------------------------------------


def test_sar10_the_python_fallback_counts_like_the_rust_core(tmp_path: Path) -> None:
    from sarand.rust_bridge import _count_lines

    invalid = tmp_path / "invalid.txt"
    invalid.write_bytes(b"valid\n\xff\nvalid\n")
    assert _count_lines(invalid)[0] == 3
    lone_cr = tmp_path / "cr.txt"
    lone_cr.write_bytes(b"one\rtwo\r\nthree\n")
    assert _count_lines(lone_cr)[0] == 2


# --- SAR-23: environment variables in the device report ---------------------------------


@pytest.mark.parametrize(
    ("key", "value", "expected"),
    [
        ("PROOT_TMP_DIR", "/data/tmp", "/data/tmp"),
        ("ANDROID_ROOT", "/system", "/system"),
        ("TERMUX_API_TOKEN", "abc", "<redacted>"),
        ("ANDROID_SESSION_ID", "abc", "<redacted>"),
        ("PREFIX_CREDENTIALS", "abc", "<redacted>"),
        (
            "TERMUX_MIRROR",
            "https://user:pw@mirror.example/x",
            "https://<redacted>@mirror.example/x",
        ),
    ],
)
def test_sar23_environment_values_in_the_device_report_are_redacted(
    key: str, value: str, expected: str
) -> None:
    from sarand.device_report.report import redact_env_value

    assert redact_env_value(key, value) == expected


def test_sar03_the_runner_cause_is_not_written_to_the_json_report() -> None:
    from sarand.renderers.json_renderer import _result_payload

    result = make_command_result("tool", 0, "ok", 0.0)
    assert result.runner_cause is None
    assert "runner_cause" not in _result_payload(result)
    tagged = make_command_result("tool", 124, asyncio.run(_timed_out_output()), 0.0)
    assert tagged.runner_cause == "timeout"
    assert "runner_cause" not in _result_payload(tagged)


async def _timed_out_output() -> str:
    from sarand.utils.command import _timed_out

    return _timed_out("partial")


def test_sar16_a_platform_without_sched_getaffinity_uses_the_cpu_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delattr(os, "sched_getaffinity", raising=False)
    assert resources.usable_cpu_count(tmp_path / "missing") == os.cpu_count()
