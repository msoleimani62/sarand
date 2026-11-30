# Road to Stable (1.0.0)

[فارسی](STABLE_RELEASE.fa.md)

sarand left the alpha stage with v0.9.0 (PyPI status `4 - Beta`). On 2026-11-29 the
owner agreed that the next status step, `5 - Production/Stable` with version
`1.0.0`, is taken only when every criterion marked as a gate is met (criterion 2 is a tracked follow-up since 2026-11-30, see Decision history). Nothing here is a date
promise: the criteria decide, and the earliest review date only protects the soak
period.

## Criteria

| # | Criterion | State | Evidence |
|---|---|---|---|
| 1 | Windows runs end a command together with every process it started (Job Object, SAR-04), verified by the Windows CI job | Done | commit `043b2d0`, CI run `46243647971` |
| 2 | The AUR package builds in a clean chroot on Arch, is published, and `yay -S sarand` installs a working `sarand` | BLOCKED_EXTERNAL (follow-up, not a gate) | build, `check()` (2170 passed, 11 skipped) and install verified on the Arch laptop on 2026-11-30; the name `sarand` is free; publishing is blocked because AUR registration is closed (HTTP 503, 2026-11-30); not COMPLETED |
| 3 | v0.9.x has been in use for at least 7 days with no open P1 or P2 defect | Open | v0.9.0 was published on 2026-11-29; earliest review date **2026-12-06** |
| 4 | The full test suite and the scan benchmark ran on the Dell laptop (Arch, 2 GB RAM) and the numbers are recorded; the decision to keep the Rust core (D3) is closed | Done | 2026-11-30: 2170 passed, 11 skipped in 211 s; the Rust core is 6.0x faster on 10,000 files and 5.8x on this repository (`docs/BACKLOG_STATUS.md`) |
| 5 | No breaking change to the JSON schema 1.x or to a documented command-line option is planned for the release | Open | `docs/JSON_SCHEMA.md`, `CHANGELOG.md` |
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
