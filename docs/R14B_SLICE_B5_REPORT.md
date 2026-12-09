# R14-B, slice B5: local types from constructor calls

Status: **implemented, evidence on two projects (sarand and click).** The design is
`docs/R14B_PLAN.md` section 6.3 (slice B of D2-c). Written 2026-12-09.

## What changed

- `structure/facts.py`: a name bound by `x = C(...)` (or `a = b = C(...)`) as a statement
  that is not inside `if`, `for`, `while`, an `except` or `else` block or a `match` case
  is recorded in the function scope as a `BuiltName` (the written callee chain, the scope
  it is looked up in, and the line).
- `structure/resolve.py`: `x.attr` on a name bound **exactly once** and recorded that way
  resolves to a member of `C`, `probable`, method `constructor-type`, note ``type of `x`
  from the constructor call at path:line``, when `C` binds with confidence `definite` to
  one repository class that is certainly `C` when called: no `metaclass=`, no `__new__`
  (itself or a repository base), no decorator outside the transparent table, and every
  base a repository class that satisfies the same or one of a short list of external
  classes (`object`, the common exceptions, `abc.ABC`). An accepted annotation on the same
  name wins. Anything else keeps the old behaviour (a local binding).
- `structure/model.py`, `build.py`, `compare.py`: the level `annotation+constructor` (the
  new default of the builder; still not a CLI option), the method constant and the list
  `INFERRED_METHODS`; a structural comparison of two sides built with different levels
  leaves the relations of both methods out.
- The structure schema stays `5` and the report schema `1.13`: both were introduced by
  slice A and are unreleased, so slice B extends their vocabulary instead of bumping
  them again (the owner can ask for a bump; it changes two constants and the goldens).
- `scripts/structure_eval_types.py` now compares `off` with the full level, reports the
  added relations by method, and draws the review sample of one method with `--method`.
- Not included (documented): module-level and class-level `x = C()`, attributes of values
  (`self.x = C()`), classes with an external base outside the safe list, `Generic[...]`.

## Verification

| Check | Result | Level |
|---|---|---|
| 25 new tests (positive forms, every rebinding form, conditional blocks, 9 classes that may not be themselves when called, non-class callees, module and class level, lower levels, superset, determinism, comparison across levels) and the 30 tests of slice A | pass in the sandbox runner | 1 |
| Whole suite before and after in the sandbox runner | the same 27 harness-only entries before and after, no new failure; goldens unchanged | 2 |
| ruff, mypy, bandit, markdownlint, pytest | markdownlint in the sandbox; the rest on the owner's machine | 3 |

## Evidence on a real project (level 4, one reviewer)

Tree: sarand itself at the commit of `sarand-main__13_.zip` (455 files, 6,043 symbols),
`scripts/structure_eval_types.py --method constructor-type`, seed 14.

| Measure | Result |
|---|---|
| Relations without inference / at the full level | 11,702 / 12,951 |
| Added in total | 1,249: 949 `annotation-type` and 300 `constructor-type`, all `probable` |
| `constructor-type` by kind | 281 `calls`, 19 `references` |
| Superset property | holds |
| Symbols, edges, cycles, entry points, files | identical |
| `local_binding` untracked sites (both methods together) | 4,506 to 3,926 (580 fewer) |
| Build time in the sandbox, one run each | 4.07 s to 4.09 s (a measured benchmark belongs to B7) |

Sample: 50 of the 300 `constructor-type` relations, `random.Random(14)`, file
`docs/eval/r14b-ctor-sarand-seed14.tsv` (verdict column filled). The rule used to judge a
row, written before the review: **correct** when the target is the member that the
receiver's attribute names, in the class that the constructor call on the shown line
names (or one of its repository bases). Result: **50 correct, 0 wrong**. A mechanical
cross-check on all 50 rows agrees: the class of the target equals the class called on the
`type_source` line, and the member equals the attribute used. One reviewer, 50 rows: an
estimate; 0 wrong in 50 cannot exclude an error rate of a few percent.

## Second project: click

Tree: `pallets/click` at commit `08b803cf32ceb2ae6a772c62d5da42757a897d44` (the clone
used for slice A), same script, `--method constructor-type`, seed 14; rows in
`docs/eval/r14b-ctor-click-seed14.tsv` (verdict column filled).

| Measure | Result |
|---|---|
| Relations without inference / at the full level | 4,316 / 4,592 |
| Added in total | 276: 109 `annotation-type` (as in slice A) and 167 `constructor-type`, all `probable` |
| `constructor-type` by kind | 174 `calls` and 102 `references` over both methods |
| Superset property, other records | holds, identical |
| `local_binding` untracked sites (both methods) | 1,602 to 1,381 (221 fewer) |
| Build time on the phone, one run each | 3.63 s to 3.24 s (noise: the first run is slower) |

Sample: 50 of the 167 `constructor-type` relations. Same rule as above. Result: **50
correct, 0 wrong**. Unlike sarand, the sample contains inherited members: for example
`click.Option(...)` followed by `opt.multiple`, `opt.name` or `opt.spec` resolves to
`Parameter` (a base of `Option`), `click.Argument(...)` followed by `process_value` to
`Parameter.process_value`, and `CustomCommand(...)` and `CustomGroup(...)` (test
subclasses) to `Command.make_context` and `Group.group`. All 50 receivers are
constructed from the class the target belongs to or from one of its repository bases.
The sample was read from the printed rows of the review script; the click sources were
not opened beside them, so the base relations are taken from the resolver's own base
walk. 49 of the 50 rows are in `tests/`; the one library row is `Editor(...)` followed by
`ed.edit_files` in `src/click/termui.py`.

## Limits and what is not shown

- Concentration: 276 of the 300 relations are in `tests/` (the pattern `analyzer =
  XAnalyzer()` followed by a method call), 22 in `python/` and 2 in `scripts/`. The sample
  therefore says little about library code, and all 50 targets are members defined in the
  class itself, so the inherited-member path is not exercised by the sample (it is by the
  unit tests). This is also where the relations matter most for test mapping (B3).
- Two projects, one reviewer, 50 rows each: estimates. A larger project and a project
  with little test code are not evaluated; the plan's criterion 12 is met for sarand and
  click only.
- The classes excluded by the safe-list rule are a real loss of recall (`Generic[...]`,
  `Enum`, `dict` and unknown external bases are not inferred); how large it is is not
  measured here.
- Every inferred relation can be wrong if the program rebinds the name through a path
  sarand does not see (`globals()`, `exec`, `setattr` on a frame); this is why the
  confidence is never `definite`.
