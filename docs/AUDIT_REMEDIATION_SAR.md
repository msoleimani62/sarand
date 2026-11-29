# Audit remediation SAR-01 to SAR-23

This records how each finding of the external "SARAND software engineering audit
report" was checked against the tree it was applied to (version 0.8.0, archive
`sarand-main__4_.zip`, SHA-256
`d9bf3235840400646f6427e3b8b832db715bdd08bb347b3526ebb0f5a35e500a`). The report was
written for older archives, so every finding was re-checked in this tree, with a
reproduction wherever possible, before anything was changed.

States: **Fixed** (reproduced, fixed, regression test), **Not a defect** (checked,
no change), **Covered** (already handled by existing code and tests). Rust changes
cannot be built in the authoring sandbox; the `cargo test` jobs in CI are their
evidence.

| Finding | State | What was found and done |
|---|---|---|
| SAR-01 path normalisation | Covered | Both scan engines store project-relative paths with `/`; no change. |
| SAR-02 false FIXED | Fixed | A credential-shaped file excluded by name is never content-scanned but counted as scanned; its old finding became `fixed`. Now only files whose content was scanned count (`core/baseline.py`, `_content_scanned`). |
| SAR-03 timeout by exit code and text | Fixed | A tool printing the sentinel and exiting 124 was a "timeout". The runner now tags its output (`RunnerOutput`, `CommandResult.runner_cause`); text is only a fallback for untagged results. |
| SAR-04 process tree | Fixed (POSIX verified; Windows Job Object added after, see below) | A leader that had exited left grandchildren alive and holding the pipe: a 1 s timeout took 8 s. The group is now always signalled and the pipe read is bounded. Windows uses `taskkill /T /F`; orphans need a Job Object (not done, unverified). |
| SAR-05 SPDX precedence | Fixed | `(MIT OR Apache-2.0) AND GPL-3.0-only` let MIT alone pass. Recursive-descent parser, result in disjunctive normal form, invalid text stays one opaque entry. |
| SAR-06 report destroyed first | Fixed | The device report truncated the old file before scanning. Now a non-destructive writability probe and an atomic replace. |
| SAR-07 size ignores excludes | Fixed | `path_size_bytes` honours `--exclude`. `max_depth` and the filesystem boundary stay out of a size on purpose (a size is the size of the tree). |
| SAR-08 hard links | Fixed | A file with several hard links is counted once, like `du`. |
| SAR-09 PurePosixPath | Not a defect | The device report is a POSIX tool (Linux, Android, Termux). |
| SAR-10 line parsing | Fixed (Rust unbuilt) | Rust `lines()` dropped a line with invalid UTF-8; the Python fallback counted it. Both now split on `\n` only and replace invalid bytes. |
| SAR-11 cache | Fixed | Invalid UTF-8, a non-object root, `null` and malformed entries crashed or leaked into the scan; saves were not atomic. |
| SAR-12 persisted config | Fixed | Undecodable bytes and a non-string `output_dir` crashed the run. |
| SAR-13 umask | Fixed | RC state and chunk files follow the umask; now `0o600` in `0o700` directories, replaced atomically. |
| SAR-14 numeric arguments | Fixed | `nan`, `inf` and negative values were accepted and crashed later. |
| SAR-15 installer | Fixed | `HUP` was not trapped; the state is now set before the move and the restore is a no-op when no backup exists. |
| SAR-16 cgroup limits | Fixed | CPU count and free memory now honour affinity and cgroup v2/v1 limits (`utils/resources.py`). |
| SAR-17 symlink directories | Fixed (Rust unbuilt) | Both tree builders entered symlinked directories; they are now listed, not entered. |
| SAR-18 recursion, `max_entries` | Not a defect | Depth is bounded (default 8); the hidden-entry count needs the full listing. |
| SAR-19 walker parity | Covered | `tests/test_scan_parity.py` already compares the engines. |
| SAR-20 baseline fields | Fixed | `returncode: null` and similar raised `TypeError` instead of the documented exit code 4. |
| SAR-21 Cargo members | Fixed | `../outside` was accepted and an absolute path raised. Members must lie inside the root. |
| SAR-22 Markdown fences | Fixed | Fences had a fixed length; a file containing a fence broke the report. Length now adapts (`_fenced`). |
| SAR-23 environment variables | Not confirmed; hardened | No general collection exists. The device report writes `SHELL`, `USER` and, on Kali/proot, `PROOT*`/`TERMUX*`/`PREFIX*`/`ANDROID*` variables. Redaction now covers more secret-like names and URL credentials, and both READMEs list exactly what is written. |

## Not done

- Windows Job Object for orphaned descendants (SAR-04); the Windows path is
  untested.
- A separate `scanned_files_size_bytes` / `excluded_files_size_bytes` report field
  (SAR-07): the contract is now "size of what is scanned", not a new field.
- The report's stage-1 snapshot register and stage-7 tool matrix are process steps;
  the tool results are the owner's CI run.

## Follow-up: Windows Job Object (SAR-04)

`utils/winjob.py` puts each command in a Job Object (`KILL_ON_JOB_CLOSE`), ends the
job on a timeout or cancellation and releases it, without killing anything, when the
command ends normally. Evidence is the Windows CI job (`tests/test_winjob.py`); it was
not run on Windows by the author. Remaining limit: a child spawned in the first instant
before the process joined the job is not covered.
