# D11: the suppressed markers on Ramz, sarand 0.7.0 against 0.9.0

Status: evidence report, written 2026-12-08. It answers one question of the pre-1.0.0
decision list: why did the number of suppressed TODO markers on the Ramz project go from
8 to 11 between two sarand versions?

## Answer

Nothing was added to the list of places that sarand skips. The two versions skip the
**same four files**. What changed is how many markers on one line are counted
(R13-E, "every marker of a line"):

| Version | Rule | Markers in the four skipped files | Reported as suppressed |
|---|---|---|---|
| 0.7.0 (tag `v0.7.0`, commit `7f7f847`) | first marker of a line only | 8 lines | 8 |
| 0.9.0 (main at the time of the run) | every marker of a line | 11 occurrences | 11 |

The three extra markers are the second keyword of a line that has two:

| File (skipped by default: Markdown) | Line | Keywords | Counted by 0.7.0 | Counted by 0.9.0 |
|---|---|---|---|---|
| `CHANGELOG.md` | 13 | BUG, BUG | 1 | 2 |
| `README.md` | 346 | TODO, TODO | 1 | 2 |
| `README.md` | 688 | TODO, TODO | 1 | 2 |

The other five suppressed markers (`.github/ISSUE_TEMPLATE/bug_report.md` lines 2, 4 and 9,
`CHANGELOG.md` line 50, `TODO.md` line 1) are counted once by both versions. The kept
markers did not change: the same 8 `BUG` lines in Rust sources
(`backends-age/src/identity.rs:317`, `backends-age/src/lib.rs:912`, `cli/src/main.rs`
lines 782, 826 and 888, `core/src/resume.rs` lines 202, 221 and 229), as a set equal in
both reports. 0.9.0 additionally gives each of them the category `historical`; 0.7.0 has
no categories.

## Evidence

- `ramz_markers_evidence.py` run on the same project with the sarand of each version
  (the `v0.7.0` tree through `PYTHONPATH`, a `git worktree`; the PyPI wheel 0.7.0 does not
  start on the owner's phone, `ModuleNotFoundError: No module named 'sarand'`, cause not
  investigated). Its part 2 calls `scan_todos` and `filter_todos` of each version:
  0.9.0 finds 19 markers, keeps 8 and suppresses 11; 0.7.0 finds 16, keeps 8 and
  suppresses 8. The 3 missing markers are exactly the three second keywords above.
- Its part 1 counts the keywords on disk independently of sarand: in the four skipped
  files 8 lines and 11 occurrences; in the kept files 8 lines and 8 occurrences. The report
  of 0.9.0 says 11 suppressed (equal to occurrences, not to lines).
- The reports: `ramz-sarand-0.9.0` (sha256 `5c015dc9...`) and `ramz-sarand-0.7.0` (sha256
  `80aa66dc...`), both with the same 36 included files and the same `stats` and `git`
  blocks; the kept markers are the same set.

## Everything else that differs between the two reports

Same project state for the comparison (same file list, statistics and git block), but the
two runs are not identical in every condition: 0.7.0 ran on the pure-Python engine and
0.9.0 on the Rust core; the reports were made on 2026-12-06 and 2026-12-07; the project
had uncommitted changes in both.

| Item | 0.7.0 | 0.9.0 |
|---|---|---|
| Health score | 56.0 (F) | 56.0 (F), same breakdown |
| Return codes of the 11 quality and security tools | same | same (actionlint, yamllint, markdownlint, cargo audit and cargo deny non-zero) |
| Per-tool outcome | return code only | a `state` field (`passed` or `failed`) |
| `known_issues` | "Compilation or lint errors were detected." | "Security findings were reported by: cargo audit, cargo deny check ... not proof that the project is exploitable" and "Dependency policy checks failed in: cargo deny check ... not a vulnerability" |
| Health advice for the security tools | "Review the security tool findings." | separates advisories ("whether this project reaches the affected code is not assessed") from dependency-policy violations |
| Keys that exist only in 0.9.0 | none of these | `schema_version`, `failures`, `advisories`, `risks`, `architecture`, `known_issue_ids`, `todo_categories` |

The 0.7.0 `known_issues` line is the older, vaguer text: nothing in the data shows a
compilation error (`cargo clippy` returned 0); the message came from a non-zero lint tool.
0.9.0 states what actually happened. This is a change of wording and structure, not of the
tool results.

## Observation not part of D11

Both runs printed `sarand version: 0.8.0`, although one tree is 0.9.0 and the other is the
`v0.7.0` tag. `sarand.__version__` is read from the installed distribution metadata
(`sarand-cli`), and the editable install on that machine still carries 0.8.0, so the
number reflects the installation, not the tree in use. Refreshing the editable install
(`pip install -e .`) updates it. Nothing in the repository is wrong, but a version printed
by a development checkout is not evidence of the code that ran; the file path printed next
to it is.

## Limits

One project, one reviewer; the 0.7.0 run used the source of the tag with the dependencies
of the current environment, not the released wheel. The explanation is complete for the
numbers 8 and 11 on this project; it does not claim anything about other projects.
