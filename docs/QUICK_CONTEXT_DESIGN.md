# Quick Context layers L2, L3 and L4: design record

Status: **accepted by the owner on 2026-10-25. R11a (declared frameworks and
the HTML and text sections) and R11b (L3, architecture and risks) are
implemented, 2026-10-31; R11c (L4, the relevant source subset) is implemented,
2026-11-01. All three rounds are done.**
This file is the single record of the design and of every decision taken about
it. Code is written in three rounds (R11a, R11b, R11c) that follow it; when a
round changes something here, it changes this file in the same commit.

The layer model comes from `docs/BACKLOG.md` section 12:

| Layer | Name | State |
|---|---|---|
| L0 | Full report | built |
| L1 | Project summary (the "AI Summary" section) | built |
| L2 | Quick Context (`core/quick_context.py`) | built; completed by R11a |
| L3 | Architecture and risks | designed here; R11b |
| L4 | Relevant source subset | designed here; R11c |

## 1. Principles

These bind every round. A change that breaks one needs a decision recorded here.

1. **Deterministic.** Every layer is a pure function of `ReportData` (and, for
   L4, of the bytes of the selected files). No clock, no environment, no
   randomness, stable ordering everywhere, ties broken by path.
2. **Nothing invented.** Every statement points at a real `ReportData` field or
   at a fixed rule table. If the data is not in the report, the layer does not
   say it ("exact fields must be based on current report data").
3. **Evidence, inference and limitation are kept apart.** A tool result, a
   pattern match and a repository state are different kinds of fact and are never
   merged under one word such as "security risk" (section 6.2).
4. **Bounded, with a budget that is documented honestly.** Every list is capped,
   every string is clipped, dropped items are counted, and the worst case of each
   layer is pinned by a test. A token budget is a documented conservative
   estimate, not a tokenizer guarantee (section 5.2).
5. **Analysis is untouched.** A layer only reads. It adds no finding, changes no
   score and no other section; a test compares the analysis output with and
   without the layer.
6. **Model-agnostic.** No per-model presets and no model-specific tokenizer
   until evidence shows a concrete need.

## 2. Evidence base (what exists, what does not)

Read from the code on 2026-10-25, not assumed.

Exists in `ReportData` and may be used:

- `detection` (languages, primary language, project type, build system,
  entry points), `stats` (files, lines, `largest_files`, `duplicate_files`),
  `components`, `workspace` and `extra_workspaces`, `compose`, `kubernetes`,
  `makefile`, `package_paths`;
- `test_results`, `quality_results`, `security_results` (each `CommandResult`
  with `kind`, `skipped`, `inconclusive`, `passed`, warnings and errors);
- `health` (`score`, `critical_failures`, `checks_skipped`,
  `checks_inconclusive`, `confidence`), `known_issues`;
- `secret_findings` (path, line, pattern name, `is_test_fixture`),
  `excluded_secret_files`, `todos` (path, line, kind, content);
- `git` (`dirty`, `ahead`, `behind`, `status`, `diff`, `untracked`);
- `included_files`: the paths that already passed every exclusion (binary,
  ignored, secret-flagged, size).

Does **not** exist, so no layer may state it:

- an import or dependency graph between source files;
- a structured file/line location on `Issue` (only `source`, `message`,
  `severity`);
- per-file line counts in `ReportData` (the scan record has them, the report
  does not keep them; `stats.largest_files` is the only per-file size data);
- which declared dependency the code actually uses.

Reusable: `core/secrets.py` has `scan_line(line)` (pattern names matching one
line) and `looks_like_secret_path(path)`, so L4 needs no new scanner.

## 3. Decisions

| Id | Decision | Date |
|---|---|---|
| D-QC1 | L4 is the optional flag `--relevant-source[=TOKENS]`, off by default, default budget 6000 tokens. | 2026-10-25 |
| D-QC2 | Frameworks come only from declared dependencies in manifests, never from folder layout or file names. | 2026-10-25 |
| D-QC3 | L3 risks are a fixed table of nine rules (section 6); no tenth rule in the first version. | 2026-10-25 |
| D-QC4 | The import graph is out of scope for the first versions; later it is a ranking signal only (section 8). | 2026-10-25 |
| D-QC5 | Every risk carries rule id, category, severity, evidence references, reason and limitation (section 6.2). | 2026-10-25 |
| D-QC6 | The L4 budget is enforced as a hard byte cap derived from the token budget, documented as an estimate (section 5.2). | 2026-10-25 |
| D-QC7 | L4 re-checks every snippet for secrets before it is written, even for files already in `included_files` (section 5.4). | 2026-10-25 |
| D-QC8 | R11a reads Node (`package.json`) and Python (`pyproject.toml`, `requirements.txt`) manifests only, because those are the only ones whose dependency names are already parsed (`core/components.py`). Cargo and Go dependency names are parsed nowhere, so those ecosystems give no entries until a separate, owner-approved step adds a reader (section 4, result). | 2026-10-31 |
| D-QC9 | The owner asked (2026-11-01) for Cargo and Go to be read as well. They are added to the same function, `declared_dependencies` (still one reader, no second parser): Cargo `[dependencies]`, `[dev-dependencies]`, `[build-dependencies]`, `[workspace.dependencies]` (a renamed crate is reported under its real `package` name; target-specific tables are not read), and the direct `require` lines of `go.mod` (`// indirect` skipped, `/vN` dropped). The table grew from 64 to 85 names and `FRAMEWORK_TABLE_VERSION` is 2. This supersedes the limit of D-QC8. | 2026-11-01 |

D-QC8 was taken in R11a from the audit the design asked for. D-QC5 to D-QC7 come from an outside review of the first design, adopted after the
owner's approval; the disposition of every point of that review is in section 9.

## 4. Round R11a: finish L2

Scope: frameworks as **declared dependencies**, and the HTML and text sections.

- Three different things must not be conflated, and the output names only the
  first two: (1) a dependency declared in a manifest, (2) a framework recognised
  from a fixed table, (3) actual use in code. Only (1) and (2) are available, so
  the Markdown line reads "Declared frameworks (from manifests, not verified in
  code)" and the JSON key is `frameworks_declared`.
- Each entry: `name` (the declared dependency), `label` (from the table), `scope`
  (`runtime` or `dev`, only where the manifest makes it unambiguous) and
  `manifest` (the file it was read from).
- The table (about 60 names such as `fastapi`, `django`, `react`, `tokio`) is a
  constant with `FRAMEWORK_TABLE_VERSION`; a snapshot test pins its content, so
  a change is a deliberate edit with a changed snapshot.
- First step of the round: audit which manifests the analyzers already parse
  (Node, Python, Cargo, Go) and reuse that; no new parser per ecosystem. An
  ecosystem with no parsed manifest simply yields no entries.
- HTML and text renderers use **one** shared function that returns the lines, so
  the renderers cannot drift apart (Markdown and JSON already carry L2).

Acceptance criteria:

- [ ] no framework is ever reported from the directory layout (test);
- [ ] output order is stable (test: same input, same bytes, twice);
- [ ] the table snapshot test exists;
- [ ] the worst-case size of L2 is still pinned and still documented;
- [ ] the golden reports change only by the new lines, reviewed one by one
      (regenerate with `SARAND_UPDATE_GOLDEN=1`, read the diff, classify each
      change as intended or not);
- [ ] the full suite passes, and analysis output is unchanged.

### Result of R11a (2026-10-31)

Audit finding (first step of the round): the dependency names of **Node and
Python manifests** were already read in `core/components.py` (for the
`frontend` / `backend` hint), but merged into one set with the scope thrown
away. **No Cargo or Go dependency name is read anywhere** (the workspace code
reads Cargo members, not dependencies). Decision D-QC8: reuse, do not add a
parser. The reader was extracted into one public function,
`declared_dependencies`, which now feeds both the `kind` hint (behaviour
unchanged, every `test_components.py` test passes) and the framework line, so
the two cannot disagree.

What was built:

- `core/frameworks.py`: `FRAMEWORK_TABLE` (64 names, Node and Python),
  `FRAMEWORK_TABLE_VERSION = 1`, `detect_declared_frameworks(root)`. It reads the
  project root and the application components found by `core/components.py`
  (same bounded search, `examples/`, `tests/`, `vendor/` and `node_modules/`
  pruned), and nothing else. Output is sorted by (manifest, label, name) and
  capped at 100 entries.
- `scope`: `runtime` for `dependencies`, `[project].dependencies` and Poetry
  dependencies; `dev` for `devDependencies`; empty for `peerDependencies` and
  `requirements.txt`, whose meaning is not unambiguous (a `requirements.txt` may
  hold development tools). Poetry groups and `optional-dependencies` are not
  read, as before.
- `ReportData.frameworks_declared: list[FrameworkEntry]` (empty by default),
  filled in `cli.py`, so Quick Context stays a pure function of `ReportData`.
- Quick Context JSON: `frameworks_declared` (at most 8 entries) and
  `frameworks_declared_total` (the real count). Markdown line: "Declared
  frameworks (from manifests, not verified in code)", only when non-empty, with
  "(+N more)".
- One shared function, `quick_context_lines(qc)`, produces the plain lines for
  the **HTML and text** renderers, which had no Quick Context before; Markdown
  keeps its own markup over the same fields.

Acceptance criteria, as checked:

- [x] no framework from the directory layout (`test_no_framework_is_ever_reported_from_the_directory_layout`);
- [x] stable order, same bytes twice (`test_output_is_deterministic_sorted_and_not_a_mutation_of_anything`);
- [x] table snapshot test (version and SHA-256 of the sorted table; changing the
      table is a deliberate edit that changes both);
- [x] worst case still pinned and documented: the Markdown block went from 6438
      to 7362 bytes in the worst case (8 declared frameworks at their longest),
      so the documented figure is now about 7 KiB, and the test still requires
      under 9000;
- [x] goldens reviewed one by one (below);
- [x] the full suite passes and analysis output is unchanged (a test compares
      the report before and after rendering).

Golden changes, each classified **intended**: `hybrid.md` gains one line (the
frameworks line, from two entries added to the hand-built fixture); `hybrid.json`
and `minimal.json` gain `frameworks_declared` and `frameworks_declared_total`
inside `quick_context` (a stable schema, empty list when none); `hybrid.txt`,
`minimal.txt`, `hybrid.html` and `minimal.html` gain the whole Quick Context
block (new, from the shared function), and `minimal.txt` shows one
trailing-newline artefact on the line above it. SARIF snapshots are unchanged.

Cargo and Go were left out of R11a and added on 2026-11-01 as decision D-QC9
(section 2, decisions): the R11a design said not to add a parser inside that
round, and the owner then asked for them.

## 5. Round R11c: L4, the relevant source subset

### 5.1 Interface and universe

- `--relevant-source[=TOKENS]`; off by default; `--relevant-source` alone means
  6000 tokens; `--relevant-source=3000` lowers the cap to that value.
- Optional `--focus "text"` adds a signal (a match of the words against the path).
- **Candidate universe: `included_files` only.** So every existing exclusion rule
  applies to L4 with no extra code, and a test states the property: the files L4
  can show are a subset of the files `--source` could show.

### 5.2 Budget semantics (D-QC6)

- The token count of a text depends on the model, and no tokenizer is bundled
  (model-agnostic). So the guarantee is on **bytes**: L4 output, including
  headers, labels and formatting, never exceeds `TOKENS x 3` UTF-8 bytes. Three
  bytes per token is deliberately more conservative than the four characters
  per token used for estimates elsewhere, and counting bytes penalises
  non-ASCII text (for example Persian) as it should.
- This is documented as a conservative estimate. It is not a promise that a given
  model counts at most `TOKENS` tokens; adversarial text (long random strings)
  can tokenize worse. The JSON `relevant_source.budget` block states `tokens`,
  `bytes_cap`, `bytes_used` and the ratio used.
- The budget covers file selection, snippet text and formatting overhead
  together, not only source characters.
- A file bigger than the budget is clipped to snippets; it never breaks the cap.
- When space is short, the order of what is kept is fixed: file path and "why this
  file" label first, then snippets in score order; a snippet is dropped before a
  header is, and dropped items are counted as "(+N more)".

### 5.3 Selection

- Signals read from `ReportData`: files with TODOs, paths of secret-pattern
  matches (the path only), files changed or untracked in git, entry points, files
  named by `--focus`. Weights are fixed constants set in R11c from real reports.
- Score = sum of signal weights; ties broken by path, ascending. Deterministic.
- Greedy selection until the byte cap is reached.
- **No redundant files:** candidates that share a content hash
  (`stats.duplicate_files`) count as one; only the first path is shown, with the
  others named. The tests include two near-identical files plus one unique file,
  to check that the unique file is not crowded out by the duplicates. The
  algorithm stays this simple until such a test fails; no diversity algorithm
  is added in advance.
- Snippets: lines around the signal (TODO line, finding line, diff hunk) with a
  fixed number of context lines; the file head when the signal is the whole file
  (entry point). Each snippet states file, line range and reason.

### 5.4 Secret handling (D-QC7)

Excluding secret-flagged files is not enough: a file never flagged may still
contain something the scanner did not recognise. L4 therefore:

1. never copies the content of a file in `excluded_secret_files`, and never shows
   a path from `looks_like_secret_path`;
2. runs `scan_line` on **every line of every snippet** just before it is written;
   a matching line is replaced by a marker that says a line was withheld and why
   (pattern name only, never the value);
3. has a test that plants a fake secret in a file that is in `included_files` and
   selected, and asserts that the secret text is absent from the final output in
   every renderer.

Limit, stated in the user documentation: a secret no pattern recognises is not
withheld. This is the same limit `--source` already has, so L4 is never weaker
than the existing output, and it adds no new scanner.

### 5.5 Performance

All inputs are already in memory; there is no new walk of the repository.
Candidates are bounded by the number of signals; sorting costs O(C log C) over
that set. Only the selected files, about 10 to 20, are read from disk, each with a
size cap and the existing path-safety checks. Memory is bounded by the byte cap.
For scale: the 410K-token report of sarand on itself against a 6000-token budget
is about 1.5 percent of its size.

Acceptance criteria (all checked in R11c, 2026-11-01):

- [x] optional flag, off by default, the default run is byte-identical;
- [x] `bytes_used <= bytes_cap` for every fixture, including a file larger than
      the whole budget and a budget too small for one header (test);
- [x] L4 files are a subset of `included_files` (property test);
- [x] planted secret absent from the output (test, all renderers);
- [x] deterministic: same input, same bytes, twice;
- [x] the duplicate-versus-unique selection test passes;
- [x] a measurement on a 300-file fixture shows that only the selected files are
      read (at most 20; the test spies on the reader).

### 5.6 Result of R11c (2026-11-01)

Code: `core/relevant_source.py` (`select_relevant_source`, `tokens_argument`, the
constants), the three dataclasses `RelevantSource`, `RelevantFile` and
`RelevantSnippet` in `models/results.py`, `ReportData.relevant_source` (None
unless the flag is given, so a default run is byte-identical: no golden changed),
the flags `--relevant-source[=TOKENS]` (allowed 200 to 200000, default 6000) and
`--focus TEXT` (an error without `--relevant-source`), and one new block in the
Markdown, HTML, text and JSON reports, right after "Architecture and Risks".

How the text of section 5 was made exact:

- **What the budget covers.** `bytes_used` is the UTF-8 size of the canonical text
  (title, headers, labels, line numbers, footer) plus `WRAPPER_BYTES = 64`, which
  is reserved for what a renderer adds around it (Markdown adds 34 bytes: a
  heading and a code fence). The test checks both that `bytes_used <= bytes_cap`
  for budgets from 1 to 20000 tokens and that the real wrapper fits the reserve.
  HTML escaping and the JSON `files` index are representation and metadata about
  the text, not part of the counted text; this is stated in the README.
- **A fence cannot be closed by the text**: every source line starts with its line
  number, so no line starts with a code fence.
- **Order when space is short** (D-QC6): pass 1 keeps file headers in score order;
  pass 2 adds snippets in score order, whole when they fit, trimmed when only part
  fits (never under three lines), dropped otherwise; the footer counts what was
  left out. A file is read from disk only when its header is kept.
- **Weights** (fixed, calibrated twice on sarand's own reports): `--focus` 5, git
  change or untracked 4, entry point 3, read-first file 2, secret-pattern path 2,
  actionable TODO/FIXME marker 1 (BUG, SAFETY, XXX, HACK and plain mentions give none, as in `health`). Ties go to the file with more signal lines, then to the
  path.
- **Secrets** (D-QC7): files in `excluded_secret_files` are never read (a test
  spies on the reader), paths that `looks_like_secret_path` are never candidates,
  and every line of every snippet goes through `scan_line` just before it is
  written. The planted-secret test checks that the secret, and its first twelve
  characters, are absent from the Markdown, text, HTML and JSON reports.

Deviations from the text of section 5, each deliberate:

- **No diff hunks.** `git.diff` in the report is `--stat` only, so a changed or
  untracked file contributes the head of the file (30 lines), not its hunks.
- **At most 20 files and three snippets of at most 40 lines per file.** Headers
  are cheap, so without a file cap a 6000-token budget would read about 60 files
  to show headers only; the design's own figure was "about 10 to 20".
- **A file over 256 KiB is read up to that size**, not skipped, so a huge file can
  still show its head and the signals inside the part that was read.
- **Not read from disk, signals only**: a `--focus` with several words matches a
  path that contains any of them (the open parameter of section 10).
- The duplicate rule keeps the first path of the group that is among the
  candidates and names the others (at most three, then "+N more").

Calibration on a real run (2026-11-01, `sarand --relevant-source` on sarand
itself, clean git tree): the first version showed one entry point and then 22
files that each had score 1, in path order, from 45 files that carry markers
(77 TODO, 38 BUG, 8 SAFETY, 5 FIXME, 4 XXX). Almost all of those markers are
`BUG FIX` comments that explain an old fix, so the block was mostly comment text
and none of the files the report itself lists under "read first". Three changes
followed, each from that evidence: the "read first" files became a signal
(weight 2); ties go to the file with more signal lines before the path (45 files
tied at 1, so a path order was arbitrary); and file headers start with `===`
instead of `##`, because a script or a model that splits the report on a
second-level heading cut the block in pieces (the first parse of this very output did).

The second real run (2026-11-01, after the first calibration) exposed a mistake
in that calibration: `suggested_reading_order` ranks EVERY file, not only the ten
that Quick Context lists, so the new signal gave all files the same bonus and 20
files tied at score 3. It was replayed on the clipped list in Quick Context's JSON
and looked right. The signal now covers only the first `READ_FIRST_COUNT` (10)
files of that order, the same number Quick Context shows, and a test pins the
count to Quick Context's constant.

Still open, not blocking: a snippet around a marker is cut at three lines of
context, so a long explanatory comment is cut mid-sentence; extending the
snippet to the end of the comment block is possible but is a syntactic
heuristic (comment prefixes per language), so it is left for a decision.

## 6. Round R11b: L3, architecture and risks

### 6.1 Architecture block (about 1 to 2 KiB)

Built only from fields that exist: components and workspace members, entry
points, Compose services, Kubernetes and Helm items, with file counts and lines
per component. No graph, no layers inferred from names.

### 6.2 Risk entries (D-QC5)

Each risk is a record with:

| Field | Meaning |
|---|---|
| `rule_id` | stable identifier of the rule (below), safe to test and to reference |
| `category` | `security`, `quality`, `coverage`, `repository-state` or `maintainability` |
| `severity` | `info`, `warning` or `high`, from a fixed per-rule mapping, never from a guess |
| `evidence_refs` | references to real report fields, by kind name, for example `security_results[kind=cargo-audit]`, not by list index (indices change with ordering) |
| `reason` | one sentence on why the rule fired, with the numbers |
| `limitations` | a fixed sentence per rule saying what the evidence does **not** show |

Markdown and text render one short line per risk (id, severity, reason, evidence
reference); `limitations` and the full records are in JSON, and the Markdown
legend carries each rule's limitation once. Display cap: 8 risks, ordered by
severity (high first) then `rule_id`; the rest are counted as "(+N more)". JSON
lists all of them.

The block also lists `rules_not_evaluated`: rules whose data was absent (for
example `health` is `None`). Missing data is never read as "all good".

### 6.3 The nine rules

| `rule_id` | Category | Fires when (source field) | What it does not show |
|---|---|---|---|
| `SEC-CHECK-FAILED` | security | a `security_results` entry is failed (not skipped, not inconclusive) | a tool result, not a proven vulnerability |
| `HEALTH-CRITICAL` | quality | `health.critical_failures` is not empty | covers only the checks that ran |
| `SECRET-PATTERNS` | security | `secret_findings` with `is_test_fixture` false; **count only**, never path or content | pattern matches, not confirmed leaked secrets |
| `CHECKS-SKIPPED` | coverage | skipped checks reach the threshold | skipped means not run, not failed |
| `GIT-STATE` | repository-state | `git.dirty`, or `git.ahead` or `git.behind` above zero | says nothing about security or quality |
| `HEALTH-LOW-CONFIDENCE` | coverage | `health` exists and `health.confidence` is below the threshold | confidence is about coverage of checks |
| `TODO-CLUSTER` | maintainability | one path has at least N entries in `todos` | a count, not a density: per-file line counts are not in the report |
| `LARGE-FILE` | maintainability | an entry of `stats.largest_files` is at or above the threshold | size alone is not a defect |
| `DUPLICATE-FILES` | maintainability | `stats.duplicate_files` is not empty | identical content among files the scan hashed (its size cap applies) |

Thresholds are **not chosen here**. They are fixed in R11b from real reports
(sarand on itself and the golden fixtures), recorded in the code as named
constants and in this file: the skipped-checks threshold, the confidence
threshold, N for `TODO-CLUSTER`, and the size for `LARGE-FILE` (first confirm
whether the number in `largest_files` is bytes or lines).

Tests, three per rule, no exception:

- positive: real failing or present data fires the rule;
- negative: healthy data does not;
- incomplete: absent or empty data does not fire the rule and the rule appears
  in `rules_not_evaluated`, so absence is not mistaken for success. For
  `SEC-CHECK-FAILED` that means: failed fires; passed does not; no
  `security_results` does not fire and is listed as not evaluated.

Other acceptance criteria (all checked in R11b, 2026-10-31):

- [x] only reads `ReportData`; analysis output unchanged (test);
- [x] the worst case size of L3 is pinned by a test and documented (6.4);
- [x] ordering is stable (test);
- [x] goldens reviewed one by one as in R11a.

### 6.4 Result of R11b (2026-10-31)

Code: `core/risks.py` (the nine rules as one table, `evaluate_risks`),
`core/architecture.py` (`build_architecture`, and `l3_lines`, the one function
behind the Markdown, HTML and text sections). JSON gains two top-level keys next
to `quick_context`: `architecture` (five lists of short lines) and `risks`
(`risks`, all of them, and `rules_not_evaluated`). Nothing else in the analysis
changed.

Thresholds, fixed from a real report (sarand on itself, 2026-10-31, 323 files,
132 markers, 18 checks run):

| Constant | Value | Evidence |
|---|---|---|
| `LARGE_FILE_BYTES` | 65536 (64 KiB) | `largest_files` holds **bytes** (confirmed: the history documents are 81-100 KB, `cli.py` is 37.6 KB). 64 KiB fires on the three history documents and not on the source files; it is information, not a verdict |
| `TODO_CLUSTER_MIN` | 10 | the busiest files had 16, 13, 8, 7, 6 and 5 markers; 10 fires on two. Both are files whose comments explain fixes with `BUG` tags, which the rule's limitation says |
| `CHECKS_SKIPPED_MIN` | 3 | **provisional**: the real report skipped nothing (0 of 18), so it shows only that the rule stays quiet on a complete run |
| `CONFIDENCE_MIN` | 0.8 | **provisional**: confidence was 1.0; same remark |

To calibrate the two provisional values, run sarand on a machine where some
tools are missing and compare. `SECRET-PATTERNS` was checked against the same
report: 5 matches, all test fixtures, so the rule correctly stays quiet.

Deviations from the text above, each deliberate: the architecture block gives
file counts per component or member but **no line counts**, because per-file
lines are not in the report; the three renderers carry the same plain lines,
including each fired rule's limitation once (the design had the legend only in
Markdown); the Markdown block is always rendered (a report with no risk says
"none identified" and lists the rules that could not be evaluated).

Worst case, pinned by `tests/test_risks.py`: the L3 section is 5615 bytes and 54
lines with every list at its cap and every string at its clip (the Markdown form
is 5687 bytes), the whole text report 84 lines. Only a project that fires all
nine rules and has 40 components, 40 workspace members, 20 compose files and 20
Helm charts comes near it.

Golden changes, each **intended**: every Markdown, HTML and text snapshot gains the
"Architecture and Risks" section; both JSON snapshots gain `architecture` and
`risks`; `minimal` shows all nine rules as not evaluated, `hybrid` shows five
fired risks and its entry points. SARIF is unchanged. Two existing assertions
were adjusted because the text report is longer: `test_quick_context` now slices
the Quick Context block at the new section, and its text-length bound is 100.

## 7. Process rules for the three rounds

- One round, one commit series, one new test file per round, plus the regression
  suite after each round.
- If an earlier behaviour changes, the change is classified as intentional (and
  written here and in the CHANGELOG) or as a bug (and fixed).
- Golden reports are regenerated only with `SARAND_UPDATE_GOLDEN=1`, and the diff
  is read before it is committed.
- The user documentation (README en and fa, the report description) is updated in
  the round that adds the option, not after.

## 8. Later: the import graph (not in these rounds)

Possible only after L4 has run on real reports and its selection quality is
judged. It would be a **ranking signal for the candidates already chosen**, never
evidence of architectural dependency. Known difficulties, so nobody underestimates
them: relative and absolute imports, type-only imports in Python, aliases and
path mappings, dynamic imports, differences between Rust, JavaScript and Python,
and false links from regular expressions. Start with Python (`ast`) only if a
measured need appears.

## 9. Disposition of the outside review

An outside review of the first design was received on 2026-10-25. Each point and
what was done with it:

| Review point | Disposition |
|---|---|
| Separate evidence, inference and limitations in L3 | Adopted as D-QC5. Adjusted: `limitations` is a fixed sentence per rule (not per instance) and full records live in JSON, so the Markdown block keeps its size cap. |
| A secret-pattern match is not a confirmed leak | Adopted: wording in the rule table, count only, test fixtures excluded; the existing L2 rule "never paths or content" is kept. |
| References by field, never invented paths | Adopted; refined to references by kind name instead of list index. |
| The token budget must be guaranteed | Adopted in part as D-QC6. A true token guarantee needs a tokenizer per model, against the model-agnostic principle. The guarantee is a hard byte cap with a conservative documented ratio, stated as an estimate. |
| Budget covers selection, snippets and overhead; a huge file must not break it; fixed priority when space is short | Adopted (section 5.2). |
| Greedy selection may pick near-duplicates and drop a unique file | Adopted as a test, with duplicate hashes counted once; no diversity algorithm in advance. |
| Keep the nine rules, add no tenth; three tests per rule (positive, negative, incomplete data) | Adopted (section 6.3). Added `rules_not_evaluated`. |
| Density rule depends on line counts | Checked against the code: per-file line counts are not in `ReportData`, so the rule is a count (`TODO-CLUSTER`) and says so. |
| Import graph later, as a ranking signal only | Adopted (section 8). |
| Declared dependency is not use; three concepts; versioned table with tests | Adopted (section 4): `frameworks_declared`, table version, snapshot test, and scope (runtime or dev) where unambiguous. |
| L4 must re-check for secrets even for included files | Adopted as D-QC7 (section 5.4), reusing `scan_line`. |
| Acceptance criteria and regression tests per round; classify behaviour changes | Adopted (sections 4 to 7). |

## 10. Open parameters (to be fixed with evidence in the rounds)

- R11a: which manifests are already parsed; the final framework table.
- R11b: fixed on 2026-10-31 (section 6.4); two thresholds are provisional.
- R11c: fixed on 2026-11-01 (section 5.6); the weights come from one report.
