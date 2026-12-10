# R14-B, slice B1: architecture metrics and findings

Status: **implemented, evidence on one project (sarand); the second project (click) is
pending.** The design is `docs/R14B_PLAN.md` section 3, as amended by its section 3.6;
the user documentation is `docs/ARCHITECTURE.md`. Written 2026-12-09.

## What changed

- `structure/graph.py` (new): the derived module graph (a dependency takes the highest
  confidence of its imports and the flags every import has; `unknown` edges and self
  imports are not edges) and the package graph (type-only dependencies left out).
  `structure/cycles.py` gained the public `strongly_connected`.
- `structure/architecture.py` (new): metrics for every module and package, the outlier
  statistics, and the findings `ARCH-CYCLE`, `ARCH-PACKAGE-CYCLE`, `ARCH-LAYER`,
  `ARCH-HUB`, `ARCH-SIZE`, `ARCH-COHESION`.
- `core/architecture_config.py` (new): the strict `[architecture]` table of
  `.sarand.toml`.
- `--architecture` (implies `--structure`), the report object `structure_architecture`,
  report schema `1.14`; the default report is unchanged.
- Documentation: `docs/ARCHITECTURE.md` and `docs/ARCHITECTURE.fa.md`, both READMEs, both
  `JSON_SCHEMA` files, the CHANGELOG, the plan (section 3.6).
- `scripts/structure_eval_architecture.py` (new): the review script (independent recount,
  seeded sample).

## Verification

| Check | Result | Level |
|---|---|---|
| 43 new tests (config table, graph rules, statistics, metrics, every finding, test files, layers, determinism, the command line) and 2 for the script | pass in the sandbox runner | 1 to 2 |
| Whole suite before and after in the sandbox runner | the same 27 harness-only entries; no new failure; goldens regenerated, the only diff is `schema_version` 1.13 to 1.14 | 2 |
| `tests/test_json_schema.py`, `tests/test_readme_sync.py`, `tests/test_d1_acceptance.py` | they failed before the documentation of the new key and option and pass after it (the repository forces both) | 2 |
| ruff, mypy, bandit, markdownlint, pytest | markdownlint in the sandbox; the rest on the owner's machine | 3 |

## Evidence on a real project (level 4, one reviewer)

Tree: sarand itself at the tree of `sarand-main__14_.zip` plus the click-evidence commit
(458 files, 332 modules, 13 packages), `scripts/structure_eval_architecture.py`, seed 14.

| Measure | Result |
|---|---|
| Independent recount of fan-in and fan-out of every module from the raw import edges | 332 of 332 agree |
| Findings | 25 `ARCH-HUB`, 11 `ARCH-SIZE`, 1 `ARCH-PACKAGE-CYCLE`; no `ARCH-CYCLE` (no module cycle), no `ARCH-LAYER` (no layers declared), no `ARCH-COHESION` (the group counts have no spread, `no_spread`) |
| Distributions | fan-in line 12, fan-out line 13, symbols line 60, bytes line 37,498, all judged (population 332) |
| Time in the sandbox | structure build 3.7 s, architecture analysis 0.08 s |

All 37 findings were written to `docs/eval/r14b-arch-sarand-seed14.tsv` (the sample cap
of 50 per rule was not reached) and judged on two questions, written before the review:
is the claim true of the graph, and would a maintainer look at it. Result: **37 correct
as evidence; 32 correct and useful; 5 correct but marginal** (the value is within 15% of
the line, for example 62 symbols against 60). The recount covers every fan metric; the
size values are the measured file size and symbol count; the package cycle is the one
large component `sarand`, `sarand.analyzers`, `sarand.core`, `sarand.discovery` and the
packages beside it, which depend on each other through different modules (mostly through
the leaf modules that sit in the package `sarand` itself, such as `constants`,
`progress` and the command line).

What the first run taught, and the rule it changed: with the mild fence 61 findings were
reported, 22 of them for tests, so the line became the far-out fence and test modules are
no longer judged for fan-out, size and cohesion; an `IQR` of zero gives no verdict, which
silences the cohesion rule on sarand (almost every module has one group).

## Limits and what is not shown

- One project and one reviewer; the plan asks for a second one (click) and the
  command is in the delivery message. Until it runs, criteria 1 and 6 of the plan are
  met for sarand only.
- "Useful" is a judgement; "correct as evidence" is checkable from the evidence of each
  row.
- Only the JSON object exists; the Markdown, HTML and text views are slice B6.
- The layer rule is covered by unit tests and a command-line run on a fixture, not by a
  real project's declared layers (sarand declares none).
- Cohesion found nothing on sarand because the distribution has no spread; its behaviour
  on a repository with spread is covered by the unit tests only.
