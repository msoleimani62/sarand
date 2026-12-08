# R14-B, slice B4: local types from annotations

Status: **implemented, evidence on one project (sarand), second project pending.** The
design is `docs/R14B_PLAN.md` section 6.2 (slice A of D2-c). Written 2026-12-08.

## What changed

- `structure/facts.py`: a parameter (not `self`, not `*args`/`**kwargs`) or a function-local
  `name: C = ...` whose annotation has an accepted shape is recorded as a `TypedName`; every
  binding of a name is now counted (`Scope.adds`), because equal bindings are stored once.
- `structure/resolve.py`: `name.attr` on a name that was bound **exactly once** and whose
  annotation names one repository class resolves to a member of that class, `probable`,
  method `annotation-type`, a note that names the annotation (``type of `name` from the annotation at path:line``). Any
  other outcome falls back to the old behaviour (the site stays a local binding), so only
  successfully resolved members are new. The builder takes `type_inference` (`off` or
  `annotation`); it is off while patches are collected, and it is not a CLI option.
- `structure/model.py`, `snapshot.py`, `compare.py`, `build.py`: structure schema 5
  (`meta.type_inference`), report schema 1.13 (the same pairing as 1.10 for schema 4); a
  comparison reads schemas 4 and 5, and leaves the `annotation-type` relations out when the
  two sides were built with different levels.
- Not included (documented): module-level annotated names, string annotations,
  generics, unions of several classes, constructor calls (slice B).

## Verification

| Check | Result | Level |
|---|---|---|
| 30 new tests of the rule (accepted shapes, 12 rebinding forms, shadowing, `nonlocal`, `*args`, non-typing `Optional`, loops, `__getattr__` classes), the superset property, determinism, comparison across levels and schemas | pass in the sandbox runner | 1 |
| Whole suite, before and after, in the sandbox runner (stubs, no pytest) | the same 27 harness-only entries before and after, no new failure | 2 |
| Golden JSON files regenerated | the only diff is `schema_version` 1.12 to 1.13 in 5 files | 2 |
| ruff, mypy, bandit, markdownlint (docs), pytest | markdownlint run in the sandbox; the rest on the owner's machine | 3 |

## Evidence on a real project (level 4, one reviewer)

Tree: sarand itself at the commit of `sarand-main__11_.zip` (449 files, 5,968 symbols),
`scripts/structure_eval_types.py`, seed 14.

| Measure | Result |
|---|---|
| Relations without / with inference | 11,531 / 12,470 |
| Added | 939 (844 `references`, 95 `calls`), all `annotation-type`, all `probable` |
| Superset property (every earlier relation present, unchanged) | holds |
| Symbols, edges, cycles, entry points, files | identical |
| `local_binding` untracked sites | 4,468 to 4,216 (252 fewer) |
| Build time in the sandbox, one run each | 3.1 s to 3.2 s (noise level; a measured benchmark belongs to B7) |

Most added relations are attribute reads of dataclass fields (`report.health`), which were
not sites at all before; calls of methods are the smaller part.

Sample: 50 of the 939 added relations, `random.Random(14)`, file
`docs/eval/r14b-types-sarand-seed14.tsv` (verdict column filled). The rule used to judge a
row, written before the review: the row is **correct** when the target is the member that
the receiver's attribute names, in the class the annotation on the shown line names (or
one of its repository bases). Result: **50 correct, 0 wrong**; in all 50 the class named by
the target also appears in the annotation line. One reviewer, 50 rows: an estimate; with
0 wrong in 50 the data cannot exclude an error rate of a few percent.

## Limits and what is not shown

- One project. The plan asks for a second one (click) and a larger one; the review script
  is in the repository so the same sample can be drawn anywhere. Until that runs, criterion
  11 of the plan stays pending, not passed.
- An annotation is not enforced: a wrong annotation gives a wrong `probable` edge. That is
  why the confidence is never `definite`.
- The false-negative side (annotated names that are not resolved, for example classes with
  string annotations) is not measured here.
- The inference raises `sites.total` (reads of attributes of typed names were not counted
  before). That is a change of the counts in `--structure`, recorded in the CHANGELOG.
