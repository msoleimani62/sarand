# Changelog

All notable changes to sarand are listed here, newest first. Versions follow
[Semantic Versioning](https://semver.org/); while sarand is 0.x, a minor
version may include behaviour changes.

## [Unreleased]

### Added

- **Change impact (R14-B slice B2).** `--impact TARGET` and `--impact-since REF` (both
  imply `--structure`) add the object `structure_impact` (report schema `1.15`): the
  direct, transitive and probable dependents of a file, module or symbol, each with a
  witness path, the unresolved links that could name a target, the entry points reached
  and the limits of the analysis. A wrong or ambiguous target is reported and the exit
  code is 1. See `docs/IMPACT.md`.
- **Symbol-precise impact (R14-B slice B2b).** With `--structure-baseline`,
  `--impact-since` seeds only the symbols that the structural comparison reports as
  changed, and says in `seeding` when it had to stay file-wide.
- **Static test mapping (R14-B slice B3).** The impact result lists the test files with a
  static path to the change (`tests`), and `--architecture` lists the modules with no
  such path from any test (`test_paths`). This is not coverage.
- **Readable views (R14-B slice B6).** Markdown and HTML reports show the architecture
  and change-impact sections, and the plain-text report one line for each.
- **R14-B evaluation script (slice B7).** `scripts/r14b_eval.py` times the impact
  queries, runs them on real commits and estimates missed impact by fault injection on a
  throw-away copy. It also draws the review samples, shows each row with the cited source
  lines for a verdict, and checks determinism on any tree.
- Impact names the test files that run code it cannot follow (`tests.cannot_follow`).
- **Architecture metrics and findings (R14-B slice B1).** `--architecture` (implies
  `--structure`) adds the object `structure_architecture` (report schema `1.14`): metrics
  for every module and package (fan-in and fan-out, instability, size, groups of related
  symbols) and findings `ARCH-CYCLE`, `ARCH-PACKAGE-CYCLE`, `ARCH-LAYER`, `ARCH-HUB`,
  `ARCH-SIZE` and `ARCH-COHESION`, each with its evidence, confidence, severity rationale
  and limits. There is no universal threshold: an outlier is judged against the
  distribution of the same repository (the far-out Tukey fence), only for a population
  of 30 or more with some spread; layers exist only when declared in the `[architecture]`
  table of `.sarand.toml`. Severity is at most `medium`; nothing changes a score or an
  exit code. See `docs/ARCHITECTURE.md`.
- **Structure: local types from constructor calls (R14-B slice B).** A name bound exactly
  once in a function by `x = C(...)`, as a statement outside `if`, `for`, `while`, `except`,
  `else` and `match` blocks, where `C` is a repository class that is certainly `C` when
  called (no metaclass, no `__new__`, no unknown decorator, bases from a short safe list),
  now resolves `x.attr` as a `probable` relation with the method `constructor-type`; an
  accepted annotation on the same name wins. Module-level instances are not read. The
  structure schema stays `5` (this and the annotation method are unreleased), and
  `meta.type_inference` is now `annotation+constructor`. See `docs/STRUCTURE.md`.
- **Structure: local types from annotations (R14-B slice A).** A method called, or an
  attribute read, on a parameter or an annotated local name whose annotation names one
  repository class (`C`, `mod.C`, `Optional[C]`, `Union[C, None]`, `C | None`) is now
  resolved as a `probable` relation with the method `annotation-type`, when the name is
  bound exactly once. Only relations are added; nothing already resolved changes. The
  structure schema is `5` (`meta.type_inference`), the report schema `1.13`, and a
  structural comparison reads schemas 4 and 5 and leaves inferred relations out when the
  other side was built without them. See `docs/STRUCTURE.md`.
- **D11 evidence (`docs/R14_D11_RAMZ_COMPARISON.md`).** Why the suppressed markers on
  Ramz went from 8 to 11 between 0.7.0 and 0.9.0: the skipped files are the same, only the
  second keyword of a line is now counted. Documentation only.
- **R14-B plan (`docs/R14B_PLAN.md`).** The design of architecture findings, change impact,
  test mapping and local type inference (annotations first, then constructor assignments),
  with the operational definitions of the impact classes, the acceptance gate and the
  evaluation method. Documentation only; nothing in it is implemented yet.
- **CI: SARIF is validated against the official 2.1.0 schema.** A new job `sarif` renders
  every golden fixture with the real SARIF renderer and validates it with `jsonschema`;
  a violation fails CI, which a release requires to be green. The schema is downloaded
  from schemastore and its SHA-256 is printed in the job log.

### Changed

- **`report_generation_failure` has a real path.** The Markdown report written when the PDF
  could not be made now carries a failure of that category (group `report`) in its failure
  table; the engine message stays on stderr. No check produces the category.
- **`--relevant-source`: the TODO weight follows `health`.** A file earns it only for an
  actionable TODO or FIXME (a task). BUG, SAFETY, XXX, HACK and plain mentions no longer rank
  files, as in `health` and in the `TODO-CLUSTER` risk. The feature is opt-in.
- **Documentation: finished prompts and reports archived.** The audit prompt, the R13 and
  R14 completion and gate reports and the R14-A evaluation data left the tree; they stay
  readable at the git tag `v0.9.0` and are listed in `docs/ARCHIVED_DOCS.md`. Design
  records cited by code and tests stay. `docs/STABLE_RELEASE.md` records that AUR
  publication is `BLOCKED_EXTERNAL` and a tracked follow-up, not a Stable gate.
- **Arch Linux: install from the repository.** The AUR package is built and tested, but AUR
  account registration is closed for now, so the README (both languages) documents building
  the package from `pkgs/aur/PKGBUILD` with `makepkg -si` until it is published.

### Fixed

- **CI filled the runner disk while building the sdist.** `maturin sdist` wrote into
  `dist-sdist/` inside the source tree, a directory that was not ignored, so the archive
  packed its own growing temporary file. CI now writes it to `$RUNNER_TEMP`, and
  `dist-sdist/` is ignored for local builds.
- **Structure: an attribute a class assigns itself is no longer `unknown` because of
  `__getattr__`.** `__getattr__` runs only when normal lookup fails, so `self.x` is an
  untracked `instance_attribute` when a method of the class or of a repository base class
  assigns `self.x`; an attribute nothing assigns stays `unknown`. Measured on `pip` and
  `setuptools`: 71% and 63% of the `__getattr__` relations were attributes the class
  assigns. A structure baseline taken before this change shows those `unknown` relations
  as removed.
- **AUR package: `check()` could not import sarand.** The `PKGBUILD` ran pytest from the
  unpacked source, where the package is not importable (127 collection errors in a clean
  chroot). It now tests the built wheel, installed into a scratch root, so the compiled
  Rust core is exercised too; `prepare()` fetches the crates from `Cargo.lock` and
  `git` is a check dependency.

- **Windows: a command and every process it started end together (SAR-04).** Each
  command now runs in its own Job Object, so a timeout or a cancellation also ends
  orphaned grandchildren, which `taskkill /T` could not reach. When a job cannot
  be created or joined the runner falls back to `taskkill` as before.

## [0.9.0] - 2026-11-29

sarand leaves the alpha stage with this release: the PyPI development status is now
`4 - Beta`. The JSON report has a versioned schema with a compatibility policy
(`docs/JSON_SCHEMA.md`); while sarand is 0.x a minor version may still change behaviour,
and each such change is listed here.

### Fixed

- **Audit remediation SAR-02 to SAR-23.** A timeout is now recognised by the
  runner's own tag instead of exit code 124 plus a text line, and a daemonised
  grandchild can no longer hold a command past its timeout; SPDX expressions keep
  their `AND`/`OR` structure; a credential-shaped file excluded by name is reported
  `not_checked` instead of `fixed`; malformed baseline fields are a clean exit-4
  error; a damaged cache or persisted configuration is ignored instead of crashing;
  RC state is private (`0o600`); the device report no longer destroys the previous
  report, rejects `nan`/`inf`/negative numbers, honours `--exclude` in sizes and
  counts hard links once; the installer traps `HUP`; CPU and memory follow cgroup
  limits; Cargo workspace members must lie inside the project; the tree builders
  do not enter symlinked directories; Markdown code fences adapt to their content;
  both line counters agree on invalid UTF-8 and lone `\r`. See
  `docs/AUDIT_REMEDIATION_SAR.md` for each finding, including the ones that were not
  defects.

- **Audit remediation H-01 through H-05.** Hash selection is now deterministic
  across scan engines; report names are restricted to safe filename components
  and output targets are checked for symlink escapes; reports and SHA-256
  companions are staged before replacement with in-process rollback on checksum
  commit failure; release gating evaluates the newest run of the required `CI`
  workflow for the exact commit; and the Python scanner now applies local
  `.gitignore`, `.ignore`, parent and repository-exclude rules through
  `pathspec`. See `docs/AUDIT_REMEDIATION_H01_H05.md` for contracts and
  verification limits.

### Changed

- An unusable baseline (`--baseline` or `--structure-baseline`: missing, invalid or
  incompatible) now exits with code `4` instead of `1`, so a pipeline can tell it from a
  general error and from a gate failure (`3`).
- `--output-name` (and `output_name` in the configuration) must now be one plain
  filename: a path, a separator, `.` / `..`, a drive, a control character or a
  non-portable Windows name is rejected before the scan starts.
- `pathspec` is now a runtime dependency (pure-Python scanner ignore rules);
  manual installs from the source tree need `pip install rich PyYAML filelock
  pathspec`.
- An existing report is no longer deleted before the new one is ready: it is
  replaced only after the new report and its checksum are staged. New report and
  checksum files keep the permissions of the report they replace, or the umask
  default (not the private `0600` of a temporary file).
- The release gate requires only the newest `CI` run for the exact commit
  (`REQUIRED_CI_WORKFLOWS` in `scripts/release.py`); optional workflows no longer
  block a release.

### Added

- Findings baseline (R14-D1, slice F1): `--baseline PATH` compares the failures, advisories
  and secret findings of the run with a previous JSON report, by their R13 identity, and
  adds the result as the JSON key `baseline` (report schema 1.12, additive) and a
  "Findings since the baseline" section in Markdown and HTML. A finding is `fixed` only
  when the check that reports it ran in this run, and `new` only when the reference could
  have seen it; otherwise it is `not_checked`. A findings-only run no longer loads the
  structure package. See `docs/FINDINGS_BASELINE.md`.

- Real-run acceptance (R14-D1, slice C): `scripts/d1_acceptance.py` runs the real command on
  a copy of a project and checks the real outputs against the documented contracts (the
  schema pages, the gate and its exit codes, both comparisons, a waiver and the SARIF
  fingerprint). The closing report is `docs/R14D1_CLOSING_REPORT.md`.

- Comparison paths benchmark (R14-D1, slice P): `scripts/structure_bench.py compare`
  measures the whole `sarand` command plain, with `--baseline`, with a gate, with
  `--structure` and with `--structure-baseline`, each against its base, and a probe checks
  that the findings path never imports `sarand.structure`. Results: `docs/R14D1_COMPARE_RESULT.md`.

- SARIF fingerprints (R14-D1, slice F4): a SARIF result for a secret now carries its
  finding id as `partialFingerprints.sarandFindingId/v1` (advisory results already did),
  the same id the findings baseline, the gate and the waivers use. It has no line number,
  so a finding that only moves keeps its identity; `sarandOccurrence/v1` (1-based, in line
  order) tells apart several secrets of one pattern in one file. Rule ids and `level` are
  unchanged, and the `hybrid` SARIF golden gained the two fingerprints. See
  `docs/FINDINGS_BASELINE.md`.

- Waivers (R14-D1, slice F3): `[[waivers]]` in `.sarand.toml` lets a project accept a
  finding on purpose so that `--baseline-gate` stops failing on it. A waiver has a scope
  (`id` for one finding, or `rule = "<class>:<family>"` with a required `covers`), a
  reason, an owner and real `created` and `expires` dates at most 366 days apart. An
  expired waiver covers nothing; a rule waiver that matches more findings than `covers`
  applies to none; a waiver that matches nothing is listed as unused; a waived finding
  stays in the report (`baseline.gate.waived`, additive, schema 1.12) and in the closing
  summary; an invalid file is an error (exit code 1) and is read only when a gate is on.
  See `docs/FINDINGS_BASELINE.md`.

- Gate and exit codes (R14-D1, slice F2): `--baseline-gate {never,new,new-critical,critical}`
  (only with `--baseline`; default `never`, which changes no exit code) lets the findings
  comparison fail the run with exit code `3`. Critical is explicit: a secret that is not a
  test fixture, an advisory of severity `critical`, or a health critical condition
  (`health.critical_ids`); what cannot be decided is reported under `baseline.gate.uncertain`
  and never fails the gate. The result is the key `gate` inside the `baseline` object
  (schema 1.12, additive), a "Gate" part in Markdown and HTML, a line in text and in the
  closing summary. Exit codes: `0` success, `1` general error, `3` gate failed, `4` baseline
  unusable. See `docs/FINDINGS_BASELINE.md`.

- Structural baseline (R14-D1, slice S2): `--structure-snapshot PATH` writes the structure
  as a snapshot (never over an existing file unless `--replace-structure-snapshot`, which
  keeps the old file as `PATH.prev`), and `--structure-baseline PATH` compares the
  structure with a snapshot or a JSON report that has a `structure`. The result is the new
  JSON key `structure_comparison` (report schema 1.11, additive) and a "Structure
  changes" section in Markdown, HTML and text. An unusable reference or target is an
  error before any work. See `docs/STRUCTURE_BASELINE.md`.

- **Repository structure, first part (R14-A1).** `--structure` reads the project's
  Python source with `ast` (nothing is executed) and adds modules, imports and
  import cycles to the report: every import carries its target class (repository,
  standard library, declared external, unmatched external, unresolved, dynamic), a
  confidence (definite, probable, unknown) from a documented rule, flags (conditional,
  type-only, lazy, relative, star), its evidence and its location; a file that
  cannot be parsed stays in the output with the reason. Declared dependencies,
  installed packages and real imports are kept apart. JSON schema `1.7` (the new
  `structure` object appears only with the flag; a default report is otherwise
  unchanged). Symbols, entry points and stable structural identity follow in R14-A2
  and R14-A3. See `docs/STRUCTURE.md`.
- **Declared dependencies of external imports (R14-A3, criterion 4).** `--structure`
  now reads every Python declaration with its section (`project.dependencies`,
  `project.optional-dependencies.<extra>`, `dependency-groups.<group>`,
  `build-system.requires`, the Poetry tables, `requirements.txt`) and `declared_in` names
  the section (`pyproject.toml#dependency-groups.tests`). An import name that differs from
  its distribution name is matched through a short explicit table
  (`structure/distributions.py`, `yaml` and `PyYAML`, `PIL` and `Pillow`, ...): the match
  is `probable`, nothing is guessed and installed packages are never read. Usage sites
  follow the same rule as import edges. JSON schema `1.10` (structure schema `4`). Before,
  `external_unmatched` mostly meant "declared in a section that was not read": on sarand
  all 53 such edges and on click 38 of 42 were declared. Nothing else in the structure
  changed (`scripts/structure_diff.py`). Quick Context still reads the same three
  sections. The review of 100 sampled imports was repeated with the new code
  (`docs/R14A_IMPORT_REREVIEW.md`; the first review is kept).
- **Stable structural identity and the evaluation of the repository structure (R14-A3).**
  Each symbol of `--structure` carries a `fingerprint` (`fp1:` plus 12 hex digits, a
  hash of the definition's content that ignores formatting, comments, docstrings and
  line shifts) and `structure.meta` names the `fingerprint_basis` (`fp1/python-<minor>`;
  fingerprints are comparable only under the same basis). `structure/identity.py`
  matches two lists of symbols into `exact`, `probable` (a move), `ambiguous` (all
  candidates listed, none chosen) and `unmatched`; renames are not guessed. Nothing
  compares two runs yet (a baseline is R14-D). JSON schema `1.9` (structure schema `3`),
  additive. `scripts/structure_eval.py` measures time and memory and draws seeded
  samples for manual review; the evaluation on sarand and click, with the reviewed
  rows, is in `docs/R14A_GATE_REPORT.md` and `docs/eval/`; the decision is in
  `docs/R14A_ADR_STRUCTURAL_IDENTITY.md`. The evaluation found two precision limits
  that are documented, not changed: no local type inference for method calls on local
  variables, and a class `__getattr__` making instance attributes `unknown`.
- **Audit remediation of the repository structure (R14-A1).** Names are bound by scope:
  `TYPE_CHECKING` is recognised only as the `typing` sentinel (or `TYPE_CHECKING = False`),
  `importlib` and `__import__` under their aliases, an alias no longer leaks into another
  scope or survives a rebinding, builtin `__import__` reads its `level` from the right
  argument, `importlib.import_module(".x", package=...)` resolves against its package, a
  `try` only makes its protected body optional (not `else` or `finally`), and `except`
  handlers are recognised by binding. Columns are UTF-8 byte offsets everywhere
  (syntax errors included); evidence is the statement's own text, bounded; an
  unreadable file has an unknown size instead of 0. Setuptools named `package-dir`
  mappings and namespace packages spread over several roots are understood, and a
  declared root that leaves the project is rejected and reported. Model objects validate
  themselves and are deeply immutable, output is canonical whatever order the
  producers used, the unresolved section is named for what it lists and every
  cell of it is escaped. See `docs/STRUCTURE.md` and `docs/R14A1_AUDIT_REMEDIATION.md`.

- **Symbols, relations and entry points (R14-A2).** `--structure` now also lists the
  symbols the source defines (class, function, method, property, variable, constant,
  each with a stable `sym:` id that holds no line number) and the relations between
  them: calls, inheritance and references, each with a confidence from a documented rule
  (`definite` for a name that binds once by Python's own rules, `probable` where an
  assumption is needed such as `self.m()`, a base-class member, a star import with a
  static `__all__`, a non-transparent decorator or a patched attribute, `unknown` for
  `getattr` with a computed name, a star import without `__all__`, a module `__getattr__`
  or a name bound two ways). No types are inferred. Every usage site is either stored or
  counted by a named reason (`structure.sites`), uses of outside code are aggregated in
  `external_use`, and entry points (`__main__` blocks and files, `pyproject` scripts and
  entry-point groups resolved to symbols, pytest test roots, probable framework
  objects) carry their rule, confidence and evidence. JSON schema `1.8`, structure
  schema `2`; the default report is unchanged apart from the version number. See
  `docs/STRUCTURE.md`.

## [0.8.0] - 2026-11-10

Reports now state only what the evidence supports (R13). The main changes: an
execution coverage figure replaces "confidence"; every failed check is classified by
the tool and its evidence; dependency advisories are kept as evidence and are never
called exploitable; every marker is classified and only a TODO or FIXME written as a
task counts as debt; every finding has a stable id; and Markdown, HTML, JSON, SARIF
and text carry the same facts. While sarand is 0.x this is a minor version with
behaviour changes: the JSON schema goes from 1.0 to 1.6 (additive), and a check
that could not run (a timeout, a missing tool) is no longer called a failure or a
finding and earns no points. The evidence, with a before and after on a real
project, is in `docs/R13_COMPLETION_REPORT.md`.

### Added

- **R13 completion report and real-fixture tests (R13-H).**
  `docs/R13_COMPLETION_REPORT.md` (and `.fa.md`) records the whole of R13: what
  changed, the spec decisions, the test evidence per stage, the before and after on
  a real project (Ramz) and the weight decision (original weights retained).
  `tests/test_ramz_real_fixture.py` pins the real-fixture criteria in CI. `AGENTS.md`
  gains section 4.14 and the architecture list, and both READMEs link the new
  documents.
- **Every format tells the same facts (R13-G).** The lists that Markdown, HTML,
  SARIF and Quick Context each computed themselves now come from one place
  (`core/report_views.py`). HTML gained Known issues, Failure classification
  (with finding ids) and Dependency advisories; SARIF keeps the state of every
  check, the execution coverage, the classified failures and the finding ids in a
  `sarand` property bag and gives each advisory a stable
  `partialFingerprints.sarandFindingId/v1`; JSON results gained `state` and
  `health.checks_inconclusive` is always present (schema `1.6`); the text report
  states the failure and advisory counts. A tool line that an advisory already
  represents (`Warning:   unsound`, `error[vulnerability]`) is no longer listed
  again as an error, a warning or a SARIF result. A check the runner could not
  execute is no longer a known issue or a Quick Context critical finding: it gave
  no verdict. See `docs/RENDERERS.md`.
- **One problem, one identity (R13-F).** A finding now has a stable id built from
  structured fields, not from its sentence: `failures[].id`, `health.critical_ids`,
  `known_issue_ids` and `quick_context.critical_finding_ids` (JSON schema `1.5`).
  The same condition told by a health critical failure and by a known issue has
  one id, so Quick Context shows it once (the known issue stays in `known_issues`),
  `health.critical_failures` no longer repeats a condition, and the
  `HEALTH-CRITICAL` risk counts distinct ids and says when it restates the failed
  security check of `SEC-CHECK-FAILED`. Findings that merely read alike are never
  merged. See `docs/FINDINGS.md`.
- **Dependency advisories keep their identity.** The JSON report has a new optional
  key `advisories` (schema `1.3`), the Markdown report a "Dependency advisories"
  table and SARIF one result per advisory with the advisory id (`RUSTSEC-...`) as
  `ruleId`: package, version, kind, fixed versions, the severity when the tool
  printed one (`null` otherwise, never guessed), the checks that reported it and
  the database. Every advisory has `applicability: unknown`: a tool-reported
  advisory is not proof that the project is exploitable, and no reachability
  analysis is done. cargo audit and cargo deny report one advisory once. See
  `docs/SECURITY_EVIDENCE.md`.
- Every report now states its **execution coverage**: how many of the checks you
  asked for ran to a verdict (`6 of 11 requested checks`), what did not run and why,
  and which groups had nothing requested. When no check was requested the report
  says "not available" instead of 100%. JSON `health` gains `execution_coverage`,
  `checks_requested`, `checks_executed`, `coverage_by_group` and `coverage_gaps`
  (schema `1.2`). See `docs/EXECUTION_COVERAGE.md`.
- The JSON report has a new optional key `failures` (schema `1.1`): every failed
  check, classified by what kind of failure it is (`compilation_failure`,
  `test_failure`, `lint_failure`, `security_tool_failure`,
  `security_finding_detected`, `configuration_failure`,
  `dependency_policy_failure`, `unknown_tool_failure`), with the tool, why it
  failed (`exit_code`, `timeout`, `tool_not_found` or `os_error`), what it checks,
  and the evidence labels that decided the category. The Markdown report has a
  matching "Failure classification" table.
- The JSON report now starts with a `schema_version` key (`1.0`), and every key and
  field is documented in `docs/JSON_SCHEMA.md` (and `docs/JSON_SCHEMA.fa.md`) with a
  compatibility policy: adding a key raises the minor number and readers must ignore
  keys they do not know; removing, renaming or retyping one raises the major number.
  A test fails if the code and the documents drift apart. The declared-frameworks
  line also reads Rust (`Cargo.toml`) and Go (`go.mod`) dependencies.
- `--relevant-source[=TOKENS]` adds a small, bounded selection of source snippets
  to the report (Markdown, HTML, text and JSON), and `--focus TEXT` prefers files
  whose path contains your words. The snippets come from files the report
  already includes, chosen by fixed signals: your `--focus` words, files changed
  or untracked in git, entry points, the files the report lists under "read
  first", files with a secret-pattern match, files with TODO-style markers. The block never exceeds TOKENS x 3 UTF-8 bytes
  (default 6000 tokens), files with identical content count once, and every line
  is checked against the secret patterns just before it is written; a match is
  replaced by a line naming the pattern, never the value. Off by default, and a
  run without the flag produces exactly the same report as before.
- The report has a new "Architecture and Risks" section (and `architecture` and
  `risks` keys in the JSON report). It lists the components, workspace members,
  entry points, Compose services and Kubernetes items the scan found, with file
  counts, and a list of rule-based risks. There are nine fixed rules (failed
  security checks, critical health failures, secret-pattern matches outside test
  fixtures, skipped checks, repository state, low check coverage, files with many
  TODO markers, large files, duplicate files). Each risk names the report fields
  it comes from and says what it does not show, and a rule whose data is missing
  is listed as not evaluated instead of counted as fine.
- Quick Context now lists the frameworks that your manifests declare
  (`package.json`, `pyproject.toml`, `requirements.txt`, `Cargo.toml`,
  `go.mod`), in a "Declared
  frameworks (from manifests, not verified in code)" line and a
  `quick_context.frameworks_declared` JSON key. It reads declarations only: a
  name in the table is not proof that the code uses it. Node, Python, Cargo
  and Go manifests are read. The HTML and plain-text reports now carry the
  Quick Context block too (Markdown and JSON already did).
- The report shows the declared tasks of Turborepo (`turbo.json`) and the
  declared targets and projects of Nx (`nx.json` with its `project.json`
  files), in a "Monorepo tooling" section and a `monorepo_tools` JSON key that
  exist only when one of them is found. It reads files only and never runs
  `turbo`, `nx` or project code; targets that Nx plugins infer and the computed
  task graph are not shown, and the report says so.
- Docker Compose files are checked with `docker compose config --quiet
  --no-interpolate` under `--quality`: a base file alone and with each
  override or variant next to it. Nothing is built, pulled or started;
  a variable that is only set on your machine is not a failure; a file that
  loads a remote `include:` is skipped. Without `docker` or its Compose
  plugin the check is skipped, not failed.
- Opt-in schema validation of Kubernetes charts and overlays: with
  `SARAND_KUBECONFORM_SCHEMAS` pointing at a local directory of Kubernetes
  JSON schemas, `--quality` renders each chart (`helm template`) and overlay
  (`kustomize build`) into a temporary directory and checks it with
  `kubeconform`, offline. Nothing rendered is kept in the report. See
  `docs/KUBERNETES.md`.
- `sarand --doctor` lists the installed plugins and, for a plugin that was
  skipped, the reason.
- `musllinux` wheels for x86_64 and aarch64: `pipx install sarand-cli` on
  Alpine no longer builds from the source distribution. Each wheel is
  installed and run inside an Alpine container before a release is published.

### Changed

- **Source markers: discovery is wide, scoring is narrow (R13-E).** Every marker
  occurrence gets a category: `actionable` (TODO or FIXME written as a task, also
  `TODO(owner): x`), `historical` (BUG), `safety` (SAFETY), `development` (HACK,
  XXX) or `mention` (a TODO / FIXME that is prose, a name or a placeholder). Only
  `actionable` markers count toward the health score and the `TODO-CLUSTER` risk;
  the others stay in the reports. The scanner reports every marker on a line (it
  reported the first only), `TODO-style`, `TODO-CLUSTER` and `TODO: ...` are no
  longer counted as tasks, JSON gains `category` per marker and `todo_categories`
  (schema `1.4`), the Markdown table a `Category` column, SARIF
  `properties.category`. Cached marker results of older runs are discarded once.
  See `docs/MARKERS.md`.
- **One reading of a check's state.** Health scoring, the risk rules, Quick Context,
  the package summary and the Markdown / HTML status badges now all ask
  `core/check_states.py`; none keeps its own reading, and a test fails if one does.
  The risk `CHECKS-SKIPPED` counts every check with no verdict (skipped,
  inconclusive, unavailable, unknown) and fires at 3 as before; it used to count
  skipped checks only, so an inconclusive check lowered the score but never showed
  up there. A check the runner could not execute (timeout, tool not found) is now
  `UNAVAILABLE` in the reports, is never reported as a failed test suite, a lint
  failure or a security finding, and is never rewarded either: in the test and
  quality groups it stays in the score ratio and earns no points (a suite that
  passes next to one that timed out scores like one that passes next to a failing
  one), and a security timeout keeps the security category at 8, never the clean
  15. Its tooling points drop because the tool did not run. The critical message
  and a recommendation say it could not run and earned no points. The weights and
  the threshold are unchanged. See `docs/CHECK_STATES.md` for the table of every state.
- A security check the runner could not execute (timeout, tool not found,
  operating-system error) is no longer counted as "Security tool reported issues."
  and no longer lowers the security category or fires `SEC-CHECK-FAILED`; it is an
  execution-coverage gap. The critical message for a security check now says what
  the tool reported: a finding, a dependency policy violation (cargo deny
  licenses, bans, sources; not a vulnerability), or a failure without a
  recognised finding. The weights are unchanged. The SARIF `informationUri` is the
  real repository instead of a placeholder, and the anonymous "Warning: unsound"
  lines of cargo audit are replaced by one result per advisory.
- The word "confidence" no longer appears in the reports for what is really a
  measure of what ran. `health.confidence` in the JSON is deprecated and keeps its
  old value (it is removed no earlier than schema 2.0); the Markdown, HTML and text
  reports, the CLI summary, Quick Context and the risk rule `HEALTH-LOW-CONFIDENCE`
  use execution coverage instead. A timed-out or not-found check no longer counts
  as having run. The coverage line is always shown, not only when a tool was missing.

- A plugin phase that does not finish within one hour and one minute is
  cancelled and reported as a skipped check, instead of hanging the scan.
- `filelock` 4.x is allowed (`>=3.14,<5`); the full test suite passed with it.

### Fixed

- The report no longer says "Compilation or lint errors were detected." when
  nothing was compiled or linted wrongly. On a real report (Ramz v0.3.2) that
  sentence came from `cargo audit` and `cargo deny`, two security tools, and
  actionlint, yamllint and markdownlint did not trigger it. A failed check is now
  classified from the tool that ran and from strong evidence (for example a rustc
  error code such as `E0425`), never from a bare `error:` line. A security finding
  is reported as a tool result, a dependency policy or license violation is not
  called a vulnerability, and a failure that cannot be classified stays
  "unclassified" with the tool's name. The two older sentences (syntax errors and
  a missing Python dependency) are unchanged.
- A command that the runner stopped for a timeout now always ends with the line
  `Command timed out.`, even when the tool had printed something first, so a
  timeout is never mistaken for a tool that really exits with code 124.

## [0.7.0] - 2026-10-24

### Changed

- Building from source needs Rust 1.88 or newer: `rust-version` is declared in
  `Cargo.toml` and a CI job builds with exactly that version. The PyPI wheels
  need no Rust. pyo3 moved to 0.30 and sha2 to 0.11.
- The package declares its license as the SPDX expression `MIT` with the
  `LICENSE` file (PEP 639); building the source distribution needs maturin
  1.14.1 or newer.
- sarand no longer starts every tool of a project at once. At most N external
  commands run together: `--jobs N` or `SARAND_JOBS`, otherwise one per CPU and
  per GiB of free memory (at most 8), so a 2 GB laptop runs one at a time.
- A command's output is capped at 8 MiB: the head and the tail are kept and the
  middle is replaced by a one-line marker.
- **Python 3.11 or newer is required.** Python 3.10 reached end of life in
  October 2026, so the `tomli` backport is gone and the compiled wheel is now
  `cp311-abi3`. Users on Python 3.10 keep installing 0.6.20.
- CI runs Python 3.11, 3.12 (all systems), 3.14 and, as a non-blocking check,
  3.15.

### Added

- A `static` CI job (bandit, markdownlint, actionlint, cargo-deny licenses/bans/
  sources, gitleaks), a scheduled `Audit` workflow (pip-audit and the RustSec
  advisories), Dependabot for Actions, Cargo and pip, least-privilege `permissions`
  and cancellation of superseded pull-request runs.
- Releases now check that CI succeeded for the tagged commit, smoke-test the
  Linux aarch64 and macOS x86_64 wheels on native runners, and create a GitHub
  Release with the wheels and a `SHA256SUMS` file.
- Every workflow action is pinned to a commit SHA (`scripts/pin_actions.py`
  does it and a test enforces it).
- `scripts/bench_scan.py` measures the Rust scan core against the pure-Python
  scan on a synthetic tree or on a real project.
- A "Trust model" section in both READMEs, a warning in Quick start and a note
  in `sarand --help`: scanning a project runs its test suite (and, with
  `--quality` / `--security` / `--full`, its linters and audit tools), so
  scanning code you do not trust means running it. `sarand --skip-tests` alone
  starts no project toolchain.
- `SECURITY.md` (private vulnerability reporting) and `CONTRIBUTING.md`.

### Fixed

- The Rust scan no longer applies your global gitignore (`core.excludesFile`), so a
  project gives the same file list on every machine. The project's own `.gitignore`
  files still apply.
- A directory sarand may not enter, or a file that vanished during the scan, no
  longer disappears silently from the counts: the report shows a "Scan warning"
  with how many paths were skipped and the first few reasons (without the absolute
  project path), and the command line prints a warning.
- Both READMEs still named Python 3.10 after the floor moved to 3.11.
- The English README's Contributing block said `mypy python`; CI runs
  `mypy .`.

## [0.6.20] - 2026-10-17

### Fixed

- A project located under a directory named `build`, `dist`, `target`, `.cache`,
  `venv`, ... (for example a Docker `WORKDIR /build`) produced an empty report
  with the compiled Rust core: the ignore list was matched against every
  component of the absolute path. It now applies to directories below the
  project root only, by their own name, and ignored directories are no longer
  walked at all.
- Without the compiled core, `.github/` (and any other directory starting with
  `.git`) was missing from the scan, and file paths used the platform separator.
  Both engines now return the same files.

- A healthy tool line such as syft's "0 exception(s) applied" was listed as an
  error, and "Compilation or lint errors were detected." appeared in Quick
  Context although every lint and type check had passed. Errors now come only
  from commands that exited non-zero, are recognised by line shape, and known
  issues are read only from failed checks.
- An audit tool that exits 0 but could not finish (for example `cargo audit`
  timing out on the yanked-crate check) is now reported as `INCONCLUSIVE`
  instead of `PASS`: it lowers the report's confidence, not the score. A failing
  exit is never downgraded.
- The TODO scan no longer counts golden/fixture/snapshot directories or
  Markdown/reStructuredText prose, says how many markers it suppressed, and
  accepts extra `[todo] exclude_globs` in `.sarand.toml`.

### Security

- The credential-file denylist is wider (`secrets.yaml/json/toml`,
  `*-adminsdk-*.json`, `kubeconfig`, `*.tfvars`, `*.tfstate`, `.pypirc`,
  `.git-credentials`, `.htpasswd`, `*.p8`, `*.ppk`, `wp-config.php`, ...) and
  also matches paths such as `.docker/config.json` and `.aws/credentials`.
  Before, `secrets.yaml`, `secrets.json`, `secrets.toml`,
  `firebase-adminsdk-*.json`, `kubeconfig.yaml`, `*.tfvars.json`,
  `wp-config.php` and `.docker/config.json` were copied into reports.
- The built-in secret scan recognises 16 kinds of credential instead of 5
  (GitHub fine-grained, Anthropic, OpenAI, Google, Stripe, PyPI, npm, AWS
  temporary keys, JWT, credentials in URLs, PGP and encrypted private keys,
  password-like assignments), with placeholder and entropy checks.
- With `--security`, a file that `gitleaks` flags is also left out of the
  source dump.

### Changed

- Whether a secret finding is a test fixture is no longer guessed from a
  `tests/` path: list the files in `.sarand.toml` (`[secrets]
  fixture_paths = [...]`). The default is empty, so findings under `tests/`
  now count toward the health score unless listed.

## [0.6.19] - 2026-10-12

### Added

- **sarand is on PyPI** as `sarand-cli`: `pipx install sarand-cli` installs the
  `sarand` command with no Rust toolchain. Prebuilt wheels cover Linux (glibc)
  on x86_64 and aarch64, macOS on Intel and Apple silicon, and Windows on x64,
  each one wheel for every Python from 3.10 on (the Rust core is built with
  `pyo3/abi3-py310`), plus a source distribution.
- A release workflow (`.github/workflows/release.yml`) that builds the wheels
  and the sdist, installs them on three systems as a smoke test and publishes
  with PyPI trusted publishing: no token is stored anywhere, only a tag
  `vX.Y.Z` publishes to PyPI (after a manual approval), and a manual run can do
  a dry run on TestPyPI. `docs/PUBLISHING.md` (and `.fa.md`) is the step-by-step
  guide.

### Changed

- The distribution is named `sarand-cli`, because the name `sarand` on PyPI
  belongs to an unrelated bioinformatics tool. The command, the import package
  and the repository stay `sarand`. `./install.sh` replaces an installation
  made under the old pipx name (it is set aside first and put back if the
  build fails); the pipx hints in `--doctor`, the PDF messages and the docs say
  `pipx inject sarand-cli ...`. A development virtualenv with an old editable
  install needs `pip uninstall sarand` once, then a reinstall.

### Documentation

- Both READMEs show the PyPI install first and say they are not to be confused
  with the bioinformatics tool Sarand; `AGENTS.md` sections 5.62 to 5.65.

## [0.6.18] - 2026-10-10

### Added

- A **Package results** table (Markdown) and a `package_results` list (JSON)
  whenever checks ran inside packages (hybrid components, workspace members,
  nested packages): one row per package with the tests, quality and security
  results it passed, failed or skipped, the root first. There is deliberately
  no per-package 0-100 score: the repository score also holds parts that belong
  to no package. Ordinary reports are unchanged.
- **Kubernetes**: raw manifests (YAML files whose documents carry `apiVersion`
  and `kind`) are found by content and listed under the Kubernetes section,
  bounded by file count, bytes read and file size. A new Kubernetes analyzer
  (the 41st) runs `helm lint` on each chart and `kustomize build` on each
  overlay with `--quality`; the rendered output goes to a temporary file that
  is deleted, so a rendered `Secret` never reaches a report. A chart whose
  dependencies are not vendored, an overlay with a remote base or a
  `helmCharts` generator, and a missing tool are SKIPPED with the reason, never
  failed. `kubeconform` is not run (its schemas come from the network).
- **Maven multi-module and Gradle multi-project** structure appears as a
  Workspace section (`maven` / `gradle`; `<modules>` of the root pom, the
  `include` calls of `settings.gradle[.kts]`). Nothing is executed differently:
  the root build already tests every module.

### Fixed

- A Gradle multi-project whose root holds only `settings.gradle[.kts]` (the
  build scripts live in the subprojects) matched no analyzer, so each
  subproject was checked alone without the root wrapper. The root is now a
  Gradle project: `./gradlew test` runs once there and the subprojects are not
  planned again.
- The Markdown report no longer leaves a blank line before the closing code
  fence of an embedded source file.

### Changed

- The `filelock` dependency is the range `>=3.14,<4` instead of the exact pin
  `3.32.3`, so it can be installed next to packages that need another version.

### Documentation

- `AGENTS.md` sections 5.59 to 5.61 and `docs/WORKSPACES.md` /
  `docs/WORKSPACES.fa.md`; the READMEs count 41 analyzers and list Kubernetes.

## [0.6.17] - 2026-10-08

### Fixed

- A repository with both a Cargo and a Node.js workspace recorded only the
  Cargo one. The Node members were therefore planned as stray nested packages
  and got a per-member `npm audit` (which no workspace member should get),
  and the report listed a single workspace. Every workspace is now detected
  (Cargo, then npm / Yarn / pnpm): Node members run as members (tests and
  lint, never `npm audit`) and Cargo members are covered by `cargo test --all`.

### Changed

- The Markdown report names each workspace when there are several
  (`## Workspace (cargo)`, `## Workspace (npm)`); with one it is unchanged.
  The JSON report keeps `workspace` (the first) and adds a `workspaces` list
  only when there is more than one, so ordinary reports are byte-identical.
- CI: `actions/checkout`, `actions/setup-python`, `actions/cache` and
  `actions/upload-artifact` moved to their Node.js 24 majors (the Node 20
  runtime is deprecated). The first run after the change has a cold cache.

### Documentation

- `docs/WORKSPACES.md` and `docs/WORKSPACES.fa.md` describe repositories with
  both workspaces and no longer claim that a project that is not hybrid gets no
  nested runs. `AGENTS.md` sections 5.57 and 5.58 record the CI change and the
  workspace model.

## [0.6.16] - 2026-10-08

### Fixed

- Projects that are not hybrid (one package kind and no compose, Kubernetes or
  Terraform) never had their nested packages tested, linted or audited: a
  standalone `tools/cli/package.json`, a nested Go module or Rust crate, or the
  services of a repository whose root has no project file at all (a `Makefile`
  plus `services/a` and `services/b`, or two Maven modules) produced no runs.
  They are now planned exactly like the components of a hybrid project: an
  analyzer that does not match the root runs inside each nested package, one
  that does is not repeated (except the non-recursive Node.js, Go and Rust
  analyzers, with the existing workspace, Cargo-member and `go.work` coverage
  rules). Runs are labelled `<dir>: <check>`, capped at 8 directories with an
  omitted note, and `SARAND_NO_COMPONENTS=1` turns them off. `examples/`,
  `tests/`, `fixtures/` and `vendor/` are never scanned.

### Changed

- In a workspace-only Node.js root (`pnpm-workspace.yaml` without a root
  `package.json`) the members now also get the JSON analyzer, which did not
  match the root.

### Documentation

- `AGENTS.md` sections 5.55 and 5.56 record the audit, the change, the accepted
  trade-off and what is not covered.

## [0.6.15] - 2026-10-08

### Fixed

- Node.js projects: the `build system` shown in Detected Project, Quick
  Context, text and HTML said `npm` even in pnpm, Yarn and Bun repositories.
  It is now read from the `packageManager` field, then from the lockfile
  (`pnpm-lock.yaml`, `yarn.lock`, `bun.lock`/`bun.lockb`, `package-lock.json`),
  then from a root `pnpm-workspace.yaml`.
- With `--security`, `npm audit` no longer shows up as a FAILED check (and no
  longer lowers the health score or appears under Risks) in a project that has
  no `package-lock.json`. `npm audit` only reads that file, so it exited with
  `ENOLOCK` although nothing was wrong. The check is now SKIPPED, with the real
  reason and the right command (`pnpm audit`, `yarn npm audit`, `npm install`).

### Documentation

- `AGENTS.md` section 5.54 is a session handoff: current state, working loop,
  release procedure and the lint and CI lessons, so a new working session can
  start from the repository itself.

## [0.6.14] - 2026-10-06

### Changed

- The "Detected Project" section describes a hybrid repository by its
  components. With only a `Makefile` at the root it used to say `Generic`
  and `unknown`, and with a root `pyproject.toml` it listed `Python, Generic`
  and missed the frontend's Node.js. It now lists every component language,
  drops the `Generic` placeholder, keeps a real root language as the primary
  one, and otherwise says for example `Python + Node.js` and `hybrid: backend
  (Python), frontend (Node.js)`. Component markers appear as
  `backend/pyproject.toml`.
- In a hybrid project, nested Node.js, Go and Rust packages are now analysed
  even when the same analyzer matches the root, because the root run does not
  reach them (`npm test` stops at the package boundary, `go test ./...` skips
  nested modules, `cargo test --all` covers only workspace members). They are
  not analysed twice: workspace members and anything under a `go.work` count
  as covered, and a root script that already fans out or a root ESLint
  configuration drops that phase. Python is unchanged because the root
  `pytest` and `ruff` recurse.

### Fixed

- In a pnpm workspace without a root `package.json` that is also a hybrid
  project, workspace members no longer get `npm audit` run per member.

## [0.6.13] - 2026-10-05

### Added

- npm, Yarn and pnpm workspaces are detected (`workspaces` in `package.json`,
  or `pnpm-workspace.yaml`, including `**` and `!` patterns). The report lists
  the members, and tests and lint now run **inside each member**, labelled
  `packages/api: npm test`, because `npm test` at the root does not reach the
  packages. A pnpm workspace without a root `package.json` is covered too.
- Nothing is reported twice: a root `test` or `lint` script that already fans
  out (`--workspaces`, `pnpm -r`, `turbo`, `nx`, `lerna`, ...) skips that phase
  for the members, a root ESLint configuration skips member linting, `npm
  audit` is never run per member, and a member that is also a hybrid-project
  component runs each analyzer once. At most 20 members run; the rest are
  counted in one skipped result.
- `docs/WORKSPACES.md` (and a Persian version) explain the model, the
  duplicate-prevention rules, how the health score treats members (one score
  for the repository, each check counted once) and what is not supported.

### Changed

- `SARAND_NO_COMPONENTS=1` also turns off the workspace member runs.
- Maintainers: `scripts/release.py tag` now refuses to tag a commit unless
  every GitHub Actions run for it finished successfully (it asks the `gh`
  CLI), and fails closed when CI cannot be checked. `--skip-ci-check`
  overrides it.

## [0.6.12] - 2026-10-02

### Added

- If a PDF cannot be produced, the full report is now written as Markdown next
  to the intended PDF path and sarand exits non-zero, instead of discarding the
  whole scan.

### Changed

- PDF failures report each engine's own error (with a hint about the Pango
  system library) instead of always saying "No PDF engine found".
- WeasyPrint is found on `PATH`, beside the Python that runs sarand, or as an
  importable module, so `pipx inject sarand weasyprint` works.
- `sarand --doctor` uses the same WeasyPrint lookup as `--format pdf`.

### Fixed

- The README claimed `pip install -e .` installs sarand without Rust. It does
  not: the build backend needs a Rust toolchain. The README now says so and
  documents running from the source tree, which uses the pure-Python scanner.

## [0.6.11] - 2026-10-01

Releases 0.6.1 to 0.6.10 were tagged without changelog entries and without
bumping the version in `pyproject.toml`, so every build reported 0.6.0. This
entry lists the user-visible changes since 0.6.0 that are known;
`git log v0.6.0..v0.6.10 --oneline` has the full detail.

### Added

- Kubernetes: Helm charts and Kustomize overlays are detected and listed in
  the report (detection only; `helm` and `kubectl` are never run).
- Docker Compose: `compose.yaml`, `docker-compose.yml` and their override
  variants are found at any depth and their services listed.
- Makefile: `Makefile`, `GNUmakefile` and `makefile` targets, `.PHONY` names
  and the default target are listed. `make` is never run.
- Hybrid projects get a "Project Components" section that separates
  applications (with frontend or backend only when a declared dependency says
  so), infrastructure, CI, documentation and configuration, and links Compose
  services to the directories they build. JSON has a matching `components` key.
- For hybrid projects, analyzers that do not match the project root now run
  inside each application component, and their results are labelled
  `<component>: <check>`. Set `SARAND_NO_COMPONENTS=1` to turn this off.
- A "Quick Context" block at the top of the Markdown report (and a
  `quick_context` JSON key): project, structure, test, quality and security
  status, health, critical findings, risks and what to read first, in a bounded
  size.
- `scripts/release.py` keeps the version in sync across `pyproject.toml`,
  `Cargo.toml`, `Cargo.lock` and the AUR `PKGBUILD`; `scripts/smoke_install.py`
  installs the built wheel into a fresh virtual environment and uses it. CI
  runs the smoke test on every platform.
- Plugin system maturity: every plugin is wrapped so one that raises or
  returns the wrong type produces a skipped result instead of crashing the
  scan; `run_security` is optional; plugins declare an `api_version`
  (`PLUGIN_API_VERSION` is 1) and are skipped with a reason when they target a
  newer one; a plugin named like an existing analyzer is skipped. See
  `docs/PLUGINS.md` and the example in `examples/sarand-plugin-justfile`.

### Changed

- The suggested reading order lists manifests first, then entry points and core
  modules, then documentation; shallow paths come first and test files are no
  longer promoted.
- `PyYAML` is now a declared dependency (Helm chart parsing imports it).

### Fixed

- The SBOM scan with `syft` skips build and dependency directories.
- The AUR `PKGBUILD` was missing `python-yaml` and still said version 0.1.1.
- `sarand --version` reported 0.6.0 for every later release.
- The suggested reading order used backslash paths on Windows and never
  recognised `docs\` there; it now uses forward slashes everywhere.

## [0.6.0] - 2026-09-21

### Added

- Assembly detection: every assembly file is classified by dialect (x86 with
  NASM, GNU as AT&T or Intel syntax, MASM/TASM or FASM in 16, 32 and 64-bit;
  ARM; AArch64; RISC-V; MIPS; PowerPC; 6502; Z80; AVR; Motorola 68000; 8051)
  and the breakdown appears in every report format. Nothing is assembled or run.
- Eight new analyzers, 40 in total: Haskell (`stack` or `cabal`, `hlint`),
  Elixir (`mix test`, `mix format`, `mix hex.audit`, plus Credo and MixAudit
  when the project uses them), Erlang (`rebar3 eunit` and `xref`), Scala
  (`sbt`, plus scalafmt when the project adopted it), Dockerfile (`hadolint`),
  GitHub Actions (`actionlint`), Terraform (`terraform fmt`, `tflint`; never
  `init`, `plan` or `apply`) and Protobuf (`buf lint`).
- A per-project license policy in `.sarand.toml` (`allow`, `deny`, `warn`,
  `unknown`, `exceptions`), enforced against the SBOM by `--security`. Python
  3.10 needs the new `tomli` dependency.
- A lockfile check for `--security`: each manifest must have a lockfile that is
  not git-ignored.
- `docs/COVERAGE.md`, a coverage matrix generated from the code and kept in sync
  by tests.
- `sarand --doctor` now lists built-in, detection-only ecosystems (Assembly).
- Memory reporting on macOS and Windows in the Environment section (it used to
  say "unknown").
- English and Persian READMEs as two separate files, with an option reference
  that a test keeps in sync with the command line.
- CI runs Python 3.10 and 3.14 on Linux next to 3.12 on every OS, lists failed
  tests on the run's summary page, and stops a job after 45 minutes.

### Changed

- `install.sh` builds the new version before it replaces the old one, retries
  slow-network failures, and restores the previous installation on failure or
  Ctrl-C. Before, a failed build could leave no `sarand` command at all.
- The SBOM summary comes last in the report, so it stays visible in the default
  80-line view.
- Issue scanning no longer reports "0 failed" summaries, bandit context lines or
  internal log lines as errors, and bandit skips test directories.
- The `syft` entry in `--doctor` says it fails the check only when a license
  policy is violated.

### Fixed

- Windows: `mypy` errors on POSIX-only APIs; `.cmd` and `.bat` tools (npm,
  gradle, mvn, composer) were reported as "not found"; non-UTF-8 consoles
  crashed on the first arrow; Groovy entry points used backslashes; the device
  report ignored exclude paths written with forward slashes.
- Tests no longer depend on which tools are installed (a real Gradle build once
  ran for six hours on a Windows CI runner), and none uses a hardcoded `/tmp`.
- The `--output-dir` help text now matches the real priority order (option,
  `SARAND_OUTPUT_DIR`, saved setting, `~/Downloads`). The README no longer
  documents a `--max-file-size` option that never existed.

### Known limitations

- The external tools of seven of the eight new analyzers (`stack`, `cabal`,
  `hlint`, `mix`, `rebar3`, `sbt`, `hadolint`, `terraform`, `tflint`, `buf`) have
  not been run for real yet; only `actionlint` has. Their command lines follow
  each tool's documentation and are tested as recorded commands.
- Assembly dialect detection is a heuristic tested on hand-written samples;
  unusual dialects are reported as "Unidentified".
- The macOS and Windows memory readings are covered by unit tests and CI but
  have not been checked against a real report on those systems.
- There is no cross-ecosystem vulnerability scan yet: `syft` produces an SBOM,
  not findings.

## [0.5.1] - 2026-09-20

### Fixed

- `gitleaks` no longer fails on the deliberately fake credentials in the test
  suite (an allowlist in `.gitleaks.toml`).
- False positives in the "Errors detected" and "Warnings detected" sections.
- `bandit` accepts sarand's intentional use of `subprocess` and skips tests.
- The SBOM summary is shown in the default report view.
- Added `.editorconfig` and `.markdownlint.json`.

## [0.5.0] - 2026-09-20

### Added

- Lockfile check and an SBOM dependency inventory with an advisory copyleft
  warning, both under `--security`.

### Fixed

- Tests that depended on whether a tool such as `dotnet`, `composer` or `bundle`
  happened to be installed.

## [0.4.0] - 2026-09-20

### Added

- `gitleaks` secret scanning and `syft` SBOM generation under `--security`.
- Java `checkstyle` and `spotbugs` checks.

### Fixed

- The C/C++ `clang-tidy` check now takes its file list from
  `compile_commands.json`, so it no longer picks up CMake's own generated
  probe file.
- A `mypy` error, and the useless `gitleaks` output ("leaks found: N" with no
  detail).
