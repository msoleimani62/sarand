# Road to Stable (1.0.0)

[فارسی](STABLE_RELEASE.fa.md)

sarand left the alpha stage with v0.9.0 (PyPI status `4 - Beta`). On 2026-11-29 the
owner agreed that the next status step, `5 - Production/Stable` with version
`1.0.0`, is taken only when every criterion marked as a gate and every item of "Work required before 1.0.0" is met (criterion 2 is a tracked follow-up since 2026-11-30, see Decision history). Nothing here is a date
promise: the criteria decide, and the earliest review date only protects the soak
period.

## Criteria

| # | Criterion | State | Evidence |
|---|---|---|---|
| 1 | Windows runs end a command together with every process it started (Job Object, SAR-04), verified by the Windows CI job | Done | commit `043b2d0`, CI run `46243647971` |
| 2 | The AUR package builds in a clean chroot on Arch, is published, and `yay -S sarand` installs a working `sarand` | BLOCKED_EXTERNAL (follow-up, not a gate) | build, `check()` (2170 passed, 11 skipped) and install verified on the Arch laptop on 2026-11-30; the name `sarand` is free; publishing is blocked because AUR registration is closed (HTTP 503, 2026-11-30); not COMPLETED |
| 3 | v0.9.x has been in use for at least 7 days with no open P1 or P2 defect | REMOVED (owner decision 2026-12-01; see Decision history) | v0.9.0 was published on 2026-11-29 |
| 4 | The full test suite and the scan benchmark ran on the Dell laptop (Arch, 2 GB RAM) and the numbers are recorded; the decision to keep the Rust core (D3) is closed | Done | 2026-11-30: 2170 passed, 11 skipped in 211 s; the Rust core is 6.0x faster on 10,000 files and 5.8x on this repository (`docs/BACKLOG_STATUS.md`) |
| 5 | No breaking change to the JSON schema 1.x or to a documented command-line option is planned for the release | Decided (2026-12-01, D3-a) | the 1.x compatibility contract is frozen at 1.0.0: `docs/JSON_SCHEMA.md`, `CHANGELOG.md` |
| 6 | README (both languages) and `docs/` match the Stable wording and the AUR instructions | Open | done in the release commit |

## When every criterion is met

1. The owner confirms the CHANGELOG text and the number.
2. Release preparation as for v0.9.0: the classifier becomes
   `Development Status :: 5 - Production/Stable`, the CHANGELOG intro is rewritten
   for 1.x (a breaking change then needs a new major version), and
   `docs/BACKLOG_STATUS.md` names the release.
3. `python3 scripts/release.py bump 1.0.0`, the full checks, a green CI, then
   `python3 scripts/release.py tag` and the push of the tag, as in
   `docs/PUBLISHING.md`.
4. After PyPI shows the version, update the AUR package to it.

## Out of scope for Stable

- Separate `scanned_files_size_bytes` and `excluded_files_size_bytes` report fields
  (SAR-07): the size is defined as the size of what is scanned.
- A child spawned in the first instant before a process joins its Windows job is not
  covered (`docs/AUDIT_REMEDIATION_SAR.md`).

## Decision history

- 2026-11-29: the owner agreed criteria 1 to 6. Criterion 2 required the AUR package to be
  published.
- 2026-11-30: AUR account registration was closed (HTTP 503, "temporarily", announcements on
  aur-general and the Arch news feed, no scripted retries). The owner decided that Stable
  does not wait for it: the AUR is a distribution channel controlled by a third party, while
  the build, the tests and the install are verified. The goal is **not** dropped: criterion 2
  keeps its wording, its state is `BLOCKED_EXTERNAL` (never `COMPLETED` before the package is
  published) and it is a tracked follow-up below. Until then the README documents building
  from the repository with `makepkg -si`; no unsigned binary package is published.
- No change to code, version or release history was made because of this decision.
- 2026-12-06 is only the earliest moment criterion 3 (7 days of use) can be met. It is not
  the release date of Stable.

## Follow-ups (tracked, not gates)

- **AUR publication: BLOCKED_EXTERNAL.** Trigger: registration reopens (watch aur-general and
  the Arch news feed). Steps: register, add an SSH key, clone
  `ssh://aur@aur.archlinux.org/sarand.git`, use the branch `master`, push `PKGBUILD` and
  `.SRCINFO` (checksum from `updpkgsums` after the tag), check `yay -S sarand`, update the
  README Arch section, then mark criterion 2 `COMPLETED`.

## Decision history, 2026-12-01

- The owner decided to finish all planned work before 1.0.0 instead of releasing a minimal
  1.0.0 and moving the rest to later versions: R14-B, R14-C, R14-D2, R14-E, R14-F and the
  decisions D1 to D11 below. The release is direct (`1.0.0`, no `0.10.0`).
- Criterion 3 (7 days of use) is removed as a waiting condition. A problem found in real use
  or after the release is fixed in an update. Full tests, CI, a real `pipx` install on the
  phone and on the laptop and the technical acceptance criteria stay mandatory. The date
  2026-12-06 no longer matters.
- Criterion 5 is decided (D3-a): the 1.x compatibility contract is frozen at 1.0.0. The JSON
  schema 1.x stays compatible, documented command-line options stay until the next major
  version, and no further incompatible clean-up is done before 1.0.0.
- AUR stays `BLOCKED_EXTERNAL`. The package is kept ready and publishable. If registration is
  still closed at the release it is reported as an external blocker and does not stop the
  other parts.
- Changes allowed by these decisions need no new approval; every change comes with an
  implementation, regression tests, documentation, quality checks and CI. Closed stages are
  not reopened without a new documented defect.

## Work required before 1.0.0

| ID | Work | State |
|---|---|---|
| D1 | `__getattr__` rule: an attribute the class assigns is not `unknown` | Done (CHANGELOG) |
| D2 | Local type inference in R14-B: first annotations (`probable`), then constructor assignments | Slice A (annotations) done in B4, evidence on two projects; slice B (constructors) done in B5, evidence on sarand so far (click pending), plan in `docs/R14B_PLAN.md` section 6 |
| D5 | R14-B plan: architecture, change impact and test mapping, documented first | Done: `docs/R14B_PLAN.md` |
| D7 | `relevant_source` marker weights aligned with the actionable markers of `health` | Done (CHANGELOG) |
| D8 | `report_generation_failure`: produce it from a real path or remove it | Done: produced by the PDF fallback report (CHANGELOG) |
| D9 | Validate SARIF output against the official 2.1.0 schema in CI | Done: CI job `sarif` (first run to be confirmed) |
| D11 | Explain the 8 to 11 suppressed markers on Ramz with a comparison of two sarand versions | Done: `docs/R14_D11_RAMZ_COMPARISON.md` (the second keyword of a line is now counted) |
| B | R14-B implementation | Open |
| C | R14-C AI context packs | Open |
| D2 stage | R14-D2 incremental analysis equal to a full scan | Open |
| E | R14-E advisory reachability (after B and C) | Open |
| F | R14-F real-world validation and final report | Open |
| R | Release: CHANGELOG text and number for confirmation, full CI, `pipx` install on both devices | Open |
| AUR | Publish the package when registration reopens | BLOCKED_EXTERNAL |

D3, D4, D6 and D10 are decided and need no work: D3 freezes the contract, D4 is a direct
1.0.0, D6 keeps the three-line `--relevant-source` snippet, and D10 puts advisory
reachability after R14-B and R14-C.
