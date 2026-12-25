# R14-B: plan for architecture analysis, change impact, test mapping and local type inference

Status: **plan, not implemented.** Nothing here is shipped until its slice and the R14-B
gate pass (section 11). The authority is the R14 master plan (stage R14-B, sections 5.1 to
5.4, and the cross-cutting rules of section 10) and the owner's decisions of 2026-12-01:
D2-c (local type inference *inside* R14-B: first explicit annotations as `probable`, then
constructor assignments with strict evidence), D3-a (the 1.x contract is frozen), D5-a (this
plan first, then the implementation, both before 1.0.0). This document adds no capability
beyond those decisions.

R14-B reads the structure that R14-A built (`docs/STRUCTURE.md`). It never executes
repository code and it adds nothing to a default report: every part is opt-in.

## 0. What exists today and what R14-B reuses

Read from the tree uploaded on 2026-12-07, which holds the changes of the commit that
recorded D1, D7, D8 and D9 (`d8db732`).

| Existing component | What it does today | Use in R14-B |
|---|---|---|
| `structure/model.py`, `structure/serialize.py` | Frozen, self-validating entities: `FileEntity`, `ModuleEntity`, `Edge` (imports, with `target_class`, confidence, flags), `Cycle`, `Symbol`, `Relation` (`calls`, `inherits`, `references`), `EntryPoint`, `ExternalUsage`; canonical, deterministic serialization | The only input. R14-B adds derived views and new result types in new modules; it changes no existing entity |
| `structure/cycles.py` | Strongly connected components of the module import graph, eager or lazy/type-only | Reused as is for the cycle finding; the package-level cycle is the same algorithm on a collapsed graph |
| `structure/resolve.py` | Name binding, class members, base-class walk, the table of transparent decorators, the `__getattr__` rules | The type inference of section 6 is added **here**, reusing `class_member` and the binding table; no second resolver |
| `structure/entry_points.py` | `main_block`, `package_main`, `console_script`, `entry_point_group`, `test_root`, `framework_app` | Entry points and test roots are impact targets; `test_root` is the definite evidence for "this file is a test" |
| `structure/identity.py`, `structure/compare.py`, `structure/snapshot*.py` | Match classes between two states, `content_changed`, the structural baseline (`--structure-baseline`, `--structure-snapshot`) | The change set of an impact query can come from a comparison: the symbols whose fingerprint changed (section 4.2) |
| `core/architecture.py` (Quick Context L3) | Component, workspace, Compose and Kubernetes lines; says "No import graph" | Unchanged. It stays a different thing (deployment-level components); R14-C may combine the two |
| `core/risks.py`, `core/health.py` | Risk rules and the score | **Not touched.** An architecture finding changes no score, no risk and no exit code (section 9) |
| `core/todo_config.py`, `core/secrets_config.py` | Strict readers of tables in `.sarand.toml` | The `[architecture]` table of section 3.5 follows the same strict style |
| `scripts/structure_bench.py`, `scripts/structure_eval.py` | Repeatable benchmark (interleaved code versions, median, spread, P95, phases) and seeded samples for manual review | Extended, not replaced, for section 8 and section 10 |

There is no impact analysis, no test mapping, no architecture metric and no type inference
in sarand today (verified by search of `python/sarand`: no fan-in or instability metric and no
impact query exist, and the docstring of `structure/resolve.py` states that there is no
type inference; slice B4 must update that docstring).

## 1. Scope and non-goals

In scope: the architecture findings of section 3, the change impact of section 4, the test
mapping of section 5, the local type inference of section 6, the output of section 7, the
evaluation of sections 8 and 10.

Not in scope (each needs its own justification, as in the master plan section 2):

- Another language. Everything is Python, as R14-A.
- Reading coverage or execution data. The master plan names it as possible test evidence
  "if available"; this plan does not read it (section 5.5 says what that costs).
- Layers inferred from names. Layers exist only when the project declares them
  (section 3.5), as `core/architecture.py` already decides.
- A verdict on design quality. A metric is a measurement; no finding is a defect by itself.
- Rust code. The graph work is linear in nodes and edges (section 8); a Rust port needs a
  measurement that shows Python is the bottleneck (master plan section 3.1), and there is
  none.
- Changing the health score, the risk list, the gate or the exit code.
- Advisory reachability (R14-E) and AI context packs (R14-C); both consume R14-B later.

## 2. The derived graphs

R14-B stores no new graph in the model. A module `structure/graph.py` builds two **derived,
immutable views** from a `StructureData`, deterministically, once per run and only when an
R14-B feature is requested.

### 2.1 Module graph

- Nodes: the `ModuleEntity` objects (a file without a module name, such as a root-level
  `__init__.py`, is a node named by its path, as the structure does).
- Edges: every `Edge` whose `target_class` is `internal` and whose confidence is `definite`
  or `probable`. Direction: `a -> b` means **a depends on b** (a imports b).
- An edge keeps its confidence, its flags (`conditional`, `type_only`, `lazy`), its
  location and its evidence. Parallel edges between the same two modules are kept as one
  graph edge that lists every underlying `Edge`; its confidence is the **highest** among
  them (one definite import is enough for a definite dependency), and its flags are the
  flags common to all of them (it is `lazy` only when every import is lazy).
- `unknown` edges (`internal_unresolved`, `dynamic`) are **never** edges of this graph, as
  in the cycle rule ("an `unknown` edge is never a dependency"). They are listed separately
  (section 4.4).
- Parent-package initialisation is not an edge (the structure already decides this).

### 2.2 Symbol graph

- Nodes: symbols and modules (module-level code is the source of relations that belong to
  no symbol).
- Edges: every `Relation` whose `target_kind` is `symbol` or `module` and whose confidence
  is `definite` or `probable`. Direction: `source -> target` means the source **uses** the
  target (calls, references or inherits from it).
- `depends_on` is derived here, as `docs/STRUCTURE.md` promised: a module depends on the
  modules of its import edges **and** of the targets of the relations of its symbols. It is
  never stored.
- `unknown` relations are not edges; `sites.untracked` counts what could not be attributed
  to any target. Both appear as limits of every result (section 4.4).

### 2.3 Determinism and size

Every node list, adjacency list and result is sorted by an explicit key (module name, then
root, then path; symbol id; edge location). All traversals are breadth-first over sorted
adjacency, so the first path found is the same in every run. The cost is O(nodes + edges)
per query; there is no path enumeration anywhere (a witness path is one shortest path, not
all paths).

## 3. Architecture findings (master plan 5.1)

Opt-in as `--architecture` (it implies `--structure`). The result is a block
`structure.architecture` with two parts: **metrics** (always complete, for every module and
package, not only for outliers) and **findings** (a short list that points at metrics).

### 3.1 Rules that keep the findings honest

- Every finding has: `rule` (stable id), `title`, `description`, `entities` (module names or
  symbol ids), `evidence` (graph edges or relations, each with its confidence, flags and
  source location, capped, with the omitted count), `confidence` (the lowest confidence of
  the evidence it rests on), `severity`, `severity_rationale` (a sentence), `limits` (a list
  of sentences). A finding without evidence is not produced.
- Severity is one of `info`, `low`, `medium`. There is no `high` or `critical`: a structural
  measurement is not a vulnerability. The rationale says why the level was chosen; it never
  claims the design is bad.
- **No universal threshold.** A metric is compared with the **distribution of the same
  repository** (section 3.4). Where the population is too small for that to mean anything,
  the metric is listed and no finding is produced; the result says so (`population_too_small`).
- A metric is shown with how it was computed (which edges, which confidences, which flags
  were counted), because "coupling" without a definition cannot be reviewed.

### 3.2 Findings

| Rule | What it says | Evidence | Default severity and why |
|---|---|---|---|
| `ARCH-CYCLE` | An import cycle between repository modules (the `Cycle` objects of R14-A) | the cycle's edges | `medium` for an eager cycle (it can fail at import time); `low` for a cycle that exists only through lazy or type-only edges |
| `ARCH-PACKAGE-CYCLE` | A cycle between *packages* (modules collapsed to their top-level package, or to a configured group) that is not already one module-level cycle | one witness edge per package pair, with its module endpoints | `low`: a package cycle can be harmless; reported because it blocks splitting a package |
| `ARCH-LAYER` | A dependency that goes against the project's **declared** layers (section 3.5) | the offending edge with both layers named | `medium`: the project itself declared the rule |
| `ARCH-HUB` | A module whose fan-in or fan-out is an outlier in this repository | the metric row plus the first 10 edges of the larger side | `info`: a hub is often correct (a `constants` or a `models` module) |
| `ARCH-INSTABILITY` | A package that depends on a package with a higher instability than its own (the stable-dependencies observation) | the package metrics and one witness edge | `info`: instability is relative and a stable package may be allowed to depend on a volatile one on purpose |
| `ARCH-SIZE` | A module whose size is an outlier (bytes of `FileEntity.size` and number of symbols) | the metric row | `info` |
| `ARCH-COHESION` | A module whose symbols split into several groups that never use each other | the groups (symbol ids) and the relations that were looked for | `info`: a module of unrelated helpers is common and not always wrong |
| `ARCH-CONCENTRATION` | A few modules receive a large share of all internal dependencies | the top modules and their share | `info` |

### 3.3 Metrics (all of them are listed, finding or not)

Per module: fan-in and fan-out (distinct repository modules, counted twice: over
`definite` edges only, and over `definite` and `probable`); eager fan-in and fan-out
(without `lazy` and `type_only` edges); symbol count; bytes; entry points inside. Per
package: size in modules, fan-in, fan-out, instability `I = Ce / (Ca + Ce)` over distinct
packages, where `Ca` and `Ce` are the afferent and efferent package dependencies (`I` is
undefined when both are zero and is then shown as `null`, never as 0). Per module, for
cohesion: the connected components of the graph made of its own symbols and the relations
between them; "connected" counts `definite` and `probable` relations in either direction,
and a relation through a method of the same class counts. The metrics of a module whose
file is `partial`, `failed` or `skipped_size` are marked `incomplete` and are excluded from
every outlier computation (an unread file is not a small module).

### 3.4 Outliers without a universal number

For one metric over one population, a value is an **outlier** when it is above the upper
Tukey fence of that population (`Q3 + 1.5 * IQR`, quartiles by the nearest-rank method on
the sorted values). This is a statistical convention for "unusually large for this
repository", not a quality threshold. Two guards keep it from being noise: the population
must have at least 30 members (otherwise `population_too_small`), and for a metric that is a
count (fan-in, fan-out, symbols) the value must also exceed `Q3` by at least 2 (a noise
floor, so that a repository where almost every module has fan-in 1 does not report fan-in
3; it is not a quality threshold). The metric in bytes uses the fence only. The quartiles, the fence and the population size
are part of the result, so a reviewer can recompute it.

### 3.5 Layers and groups: declared, never guessed

`ARCH-LAYER` and the grouping of `ARCH-PACKAGE-CYCLE` come from a table in `.sarand.toml`
(the file that already holds `[todo]`, `[secrets]` and `[licenses]`):

```toml
[architecture]
layers = [
  { name = "interface", modules = ["sarand.cli", "sarand.renderers.*"] },
  { name = "core", modules = ["sarand.core.*"] },
  { name = "foundation", modules = ["sarand.models.*", "sarand.constants"] },
]
```

- The list is ordered **from the top down**; a module of a layer may depend on the same
  layer and on layers below it. A dependency of a lower layer on a higher one is the
  violation. A module in no layer is ignored and counted.
- `modules` are `fnmatch` patterns over dotted module names (case-sensitive). A module that
  matches two layers, an empty `modules` list, a pattern that matches every module, an
  unknown key or a bad type is an error that the CLI turns into a warning and falls back to
  "no layers", exactly as the other tables do.
- Only `definite` and `probable` edges count for `ARCH-LAYER`; a `probable` violation says
  so. `type_only` and `lazy` edges are reported with their flag and do not raise severity.
- Without the table, no layer finding exists. The package-level dependency summary
  (section 3.3) is still produced.

### 3.6 As delivered in B1 (changes against sections 3.1 to 3.5)

Delivered and described in `docs/ARCHITECTURE.md`; where it differs from the text above,
this list wins.

- The result is the top-level report object `structure_architecture` (report schema
  `1.14`), not a key inside `structure`: the structure payload is also the content of a
  snapshot, and an architecture result must not enter it.
- The outlier line is Tukey's **far-out** fence `Q3 + 3 * IQR` (the milder
  `Q3 + 1.5 * IQR` marked a seventh of all sarand modules for fan-in and is reported only
  as `mild_fence`). A population without spread (`Q1 == Q3`) gets no verdict
  (`no_spread`): the fence would collapse to the noise floor.
- `ARCH-INSTABILITY` and `ARCH-CONCENTRATION` are **metrics**, not findings
  (`depends_on_less_stable` per package and `concentration` for the repository): any
  threshold on them would be a universal number.
- Test files (by pytest naming or by a `tests` directory) are not judged for fan-out, size
  and cohesion; a test helper can still be a hub for fan-in.
- A package is the dotted parent of a module; groups for the package cycle are not
  configurable yet, and layers are not used to group packages.
- Cohesion nodes are the top-level classes and functions (and a variable that a symbol
  uses); a method counts for its class; uses by module-level code are not counted.

## 4. Change impact (master plan 5.2)

Opt-in as `--impact TARGET` (repeatable; implies `--structure`) and `--impact-since REF`.

### 4.1 What a change can be

A *target* is resolved in this order, and a target that matches more than one thing is an
**error that lists the candidates**; sarand never guesses:

1. a repository-relative file path (a file that is in the structure);
2. a dotted module name;
3. a symbol written `module:qualname` (for example `sarand.cli:main`), or a symbol id
   (`sym:...`).

A target that matches nothing is an error. A file that exists on disk but is not in the
structure (not Python, a secret exclusion, above the size limit) is reported as `not
analysed` with the reason and produces no impact: absence is not "no impact".

### 4.2 Where the change set comes from

- `--impact TARGET`: explicit.
- `--impact-since REF`: the files that `git diff --name-only REF` lists (the project must
  be a git repository; no git is an error, not an empty change set). Python files in the
  structure become file targets; a changed file that is not in the structure is listed as
  `not analysed`.
- With `--structure-baseline`: the symbols that the structural comparison reports as
  `content_changed`, `added`, `removed` or `probable` (moved) are the seeds, so the impact
  is symbol-precise instead of file-wide. A comparison whose verdict is `invalid`,
  `incompatible` or `partial` is used only for the paths that are certain; the uncertain
  paths become file seeds and the result says so.

### 4.3 Seeds

- A file or module target seeds the module and every symbol defined in it.
- A symbol target seeds that symbol and the symbols nested in it (a class seeds its
  methods, because the class fingerprint includes them).
- A removed symbol has no entry in the new structure. Its former referrers can only be
  found in the *old* one; where the reference does not hold the relations, the result lists
  the symbol with `referrers_unknown` and does not claim "no impact".

### 4.4 The four classes (operational definitions)

Impact flows against the dependency direction: if `a` depends on `b` and `b` changes, `a`
is affected. For each affected entity the result gives exactly one class: the strongest one
for which a path exists. The weakest edge on a path decides the path's class.

| Class | Rule | What it does **not** claim |
|---|---|---|
| `direct` | `a` has **one** `definite` edge (an import edge, or a `calls`, `references` or `inherits` relation) to a seed | that `a` breaks; only that it uses the changed thing |
| `transitive` | a path of two or more edges, **all** `definite`, ends in a seed, and there is no direct edge | that the change propagates: a caller of a caller may not depend on what changed |
| `probable` | no all-`definite` path exists, but a path exists whose weakest edge is `probable` (any length) | the path was established by an assumption (for example `self.m()`, an alias, an inferred type) |
| `unknown` | not an impacted entity but a **link that could name the seed** and that the structure could not resolve (below) | impact: it only says that "not detected" here does not mean "not affected" |

The `unknown` class lists, with the evidence that made it a candidate, only these:

1. an `internal_unresolved` edge whose requested module name is the seed module or starts
   with its dotted name;
2. a relation with confidence `unknown` whose `target_name` equals the seed symbol's name;
3. a star import of the seed module (a `from m import *` edge) whose source has no static
   `__all__` (the names it brings in are not known);
4. a module that imports a package containing the seed through `importlib` with a computed
   name (`dynamic`): *not listed per module*, counted in the limits below, because a
   computed name could be anything.

Every result also carries a `limits` block with counts: files that are `partial`, `failed`
or `skipped_size`; files with `dynamic_construct_seen`; the `dynamic` imports of the whole
project; `sites.untracked` (usage sites counted but attributed to no target) and its
reasons. The text next to it is fixed: "A relationship that sarand did not detect is not a
relationship that does not exist."

Flags travel with the evidence. A `type_only` path is listed with the flag and keeps its
class (it matters to a type checker, not at run time); a `lazy` path likewise. They are not
removed and not ranked down.

### 4.5 Output

Per impacted entity: the entity (module or symbol), its class, the number of hops, a
**witness path** (the edges, each with kind, confidence, flags, location and evidence), and
the number of other paths of the same class that exist but are not shown only when it is
cheap to compute (not required). The witness is the shortest path; among equal ones, the
one that is smallest by (source id, target id, location). Lists are capped for the
Markdown/HTML views (the totals always shown, the cut stated); the JSON is complete.

Entry points reached (master plan 5.2) are a separate list: the entry
points whose module is affected, with the entry-point type and confidence.

### 4.6 As delivered in B2 (changes against sections 4.1 to 4.5)

- The seeding from `--structure-baseline` (section 4.2, third point) is slice B2b. It
  applies together with `--impact-since`. Under `ids_only`, `incompatible` or `invalid`,
  and for a changed file in which no symbol is reported, the seeding stays file-wide.
- First evaluation on a real change (commit `d4c12e0`, file-wide seeding): 833 direct,
  701 transitive and 130 probable entities, mostly from `models/results.py`. File-wide
  seeds of a widely imported file are too coarse to guide a review; B2b is the answer.
- The structure does not record whether a module has a static `__all__`, so **every** star
  import of a target module is listed in `unknown_links`.
- An unresolved relation is a candidate when the last part of its name equals the name of
  a seed symbol; dunder names are skipped.
- A wrong or ambiguous target does not discard the run: the report is written, the target
  is marked `error` and the exit code is 1.

## 5. Test mapping (master plan 5.3)

Included in the impact result (a `tests` block); `--architecture` also gets the global
list of source modules without any test path (section 5.4).

### 5.1 What is a test file

| Evidence | Confidence |
|---|---|
| lies under a `test_root` entry point (`[tool.pytest.ini_options] testpaths`) | `definite` |
| file name `test_*.py` or `*_test.py` (pytest's own discovery defaults) | `probable` |
| lies under a directory named `tests` or `test` | `probable` |

A file that is none of these is not a test. `conftest.py` is not a test; it is a **fixture
provider** that pytest loads for every test below its directory: each test file receives an
implicit dependency edge on every `conftest.py` in its own directory and its ancestors up to
the source root, with confidence `probable` (a convention, not an import) and the resolution
method `pytest-conftest`. The edge is created only when pytest is the framework (a
`test_root` entry point, `[tool.pytest.ini_options]`, or `pytest` declared); otherwise
`conftest.py` is an ordinary module.

### 5.2 Mapping classes

For a change set, every test file gets at most one of:

| Class | Rule |
|---|---|
| `strong` | the test is `direct` or `transitive` (an all-`definite` path) in the impact computed on the graph that fits the change set: the symbol graph for a symbol-level change (the path ends at a relation to a changed symbol), the module graph for a file or module change (a `definite` import path to the file) |
| `probable` | the test is `probable` in that impact; or the change set is symbol-level and the test only imports the changed *module* with a `definite` edge, with no tracked relation to the changed symbol (it imports the module and may not use the symbol); or the only path goes through a `pytest-conftest` edge |
| `unassociated` | the test file has no internal import and no tracked relation at all (nothing can be said) |

**Naming similarity is evidence of nothing.** A test called `test_foo.py` next to `foo.py`
is listed under `name_hints` with no class and no count in any total. It is shown so that a
person can see that the convention exists, never as coverage.

### 5.3 What the result may and may not say

The result counts "tests with a static path to the changed code". It never says "covered",
"tested" or "percentage". Each test also carries the witness path that made it `strong` or
`probable`. A test whose own file is `partial` or `failed` is listed as `incomplete`, never
dropped.

### 5.4 Source entities without a test path

A forward search from **all** test files over the module graph (the reverse of the impact
direction) marks every module reachable by a `definite` path, by a path with a `probable`
edge, or not reached. The not-reached modules are listed as `no_test_path` with the sentence
"no static path from any test file", and symbols are listed the same way only where a
symbol-level path exists. The wording is not "untested": a test may call the code through a
subprocess, a plugin entry point, a string or a fixture that sarand cannot see.

### 5.5 Not implemented in R14-B

Coverage data, `pytest --collect-only`, and mapping by test-runner output. They would be
real evidence; reading them is a separate decision with its own trust rules.

### 5.6 As delivered in B3 (changes against sections 5.1 to 5.4)

- The module is `structure/testmap.py`, not `test_map.py`: the planned name is a test file
  by the rule of section 5.1.
- `no_test_path` and `probable_only` list modules only; the symbol-level list is not
  delivered. They are in `structure_architecture.test_paths`.
- A test file that holds a seed is listed under `tests.changed`, not in a class.
- The conftest links take part in the whole impact, not only in the test mapping.

## 6. Local type inference (D2-c)

Today a method called on a local variable or a parameter is *not* resolved: the usage is
counted as `untracked` with the reason `local_binding`. The measurement of 2026-12-01 (an AST
approximation script, so upper bounds, not the structure code): `local_binding` is 8.8% to 12.2% of all
usage sites; simple inference could resolve about 14% of them on sarand (1.6% of all
sites), 7.9% on pip, 6.4% on setuptools and none on oauthlib; the share that explicit
annotations alone could resolve was 44% on sarand, 55% on pip and 69% on setuptools of that
gain. The expected gain is **modest**, and a wrong inferred edge makes everything downstream
(impact, test mapping) less trustworthy than a missing one. So the work is split in two
slices that are judged separately, and anything that is not provable stays untracked.

The inference is added inside `structure/resolve.py` (it reuses the binding table and
`class_member`) with the helpers in a new `structure/typeinfo.py`. No repository code runs.

### 6.1 Rules common to both slices

- A type is only ever a **repository class**, found by the existing name binding, with the
  existing confidence of that binding. A type from outside the repository ends as before
  (`external_*`, or `untracked`).
- The result of looking up a member of the inferred class is the existing lookup
  (`class_member`, base-class walk, the `__getattr__` and instance-attribute rules of D1).
  The inference only supplies *which class*; it does not change how a member is found.
- The relation's confidence is **never above `probable`** in both slices of this plan.
  `definite` needs the promotion conditions of section 6.4 and a separate decision.
- A name is a candidate only when it has **exactly one binding** in its scope (the scope
  counts every binding, also an equal one). Every one of these counts as another binding
  and disqualifies the name: assignment (also augmented and annotated), tuple and star
  unpacking, `for` targets, `with ... as`, `except ... as`, `import ... as`, a walrus, a
  nested `def` or `class` with that name, a `nonlocal` rebinding in a nested function, and
  a `match` capture. A comprehension variable of the same name lives in its own scope and
  shadows the name there. `del` is not a binding in the scope table; deleting a parameter
  and reading it afterwards is a runtime error, so it cannot make a wrong edge.
- Reads are accepted in the same scope and in nested scopes (function, lambda,
  comprehension) that do **not** bind the name and whose position follows the binding.
- `self.x`, `cls.x` and any other instance attribute are not touched (attributes of values
  are a different, larger problem, and D1 keeps them as `instance_attribute`).
- The new relations carry `resolution_method` `annotation-type` (slice A) or
  `constructor-type` (slice B), flag nothing new, and put the origin of the type in `note`
  ("type of `x` from the annotation at `path:line`"), so a reviewer can see why. The
  `evidence` is the use site, as for every relation.
- **Superset property.** For the same input, every relation that exists without inference
  exists with it, with the same kind, source, target, confidence and method (compared
  without `count`). Inference only *adds* relations, or adds sites to an existing merged
  relation (its `count` rises); it never removes a relation and never changes a target, a
  confidence or a method. A test enforces this on fixtures and on real trees.
- The builder takes a parameter `type_inference` (`off`, `annotation`,
  `annotation+constructor`) so that the effect can be measured; it is **not** a CLI
  option (D3 freezes documented options, and there is no user need for a switch). The level
  used is recorded in `meta.type_inference`. The default is the highest level that has
  passed its slice.

### 6.2 Slice A: explicit annotations

Accepted annotations, on a parameter or on an annotated assignment in a function or at
module level:

- a name or a dotted attribute that binds to exactly one repository class: `C`, `mod.C`;
- `Optional[C]`, `Union[C, None]`, `C | None` (one repository class and `None`: the
  class);
- the string forms are **not** read (the structure already lists string annotations as a
  limit); `TypeVar`, `Any`, unions of several classes, `type[C]`, `Callable`, and generics
  other than the three above are not resolved.

Resolution: a read `p.m` or `p.m(...)` of a candidate name whose annotation gives the class
`C` is looked up in `C` and its bases by the existing lookup, `probable`, method
`annotation-type`. **Delivered in B4 without module-level annotated names:** those are
visible to other modules and can be rebound there, so they are left to a later decision
(the delivered rule covers parameters and function-local annotated names only).

Why `probable` and never `definite`: an annotation is not enforced; the object may be a
subclass or an unrelated value.

### 6.3 Slice B: constructor assignment

`x = C(...)` (a plain assignment of one name; also `x: T = C(...)`) in a **function** scope,
where:

- `C` binds to exactly one repository class with confidence `definite` (a `probable` name
  is not used as a source of a type);
- the class has no metaclass (`has_metaclass`), no `__new__` in itself or in any repository
  base, a fully resolved base chain (an unresolved base can bring `__new__` or a
  metaclass), and no decorator outside the transparent table (a class decorator can return
  anything);
- the assignment is a statement of the function body that is not inside an `if`, `for` or
  `while` block, an `except` or `else` block, or a `match` case (a `with` or `try` body
  counts as direct), and the name has no other binding (section 6.1). **As delivered**, no
  position rule is applied to the reads: with a single binding, any read that does not
  fail is a read of the object `C(...)` made, so dominance and textual order cannot make
  the type wrong; they could only matter for reads that raise.
- the callee binds with confidence `definite` (a name that is only `probable`, for example
  one assigned inside an `if`, is not a source of a type), and **as delivered** every
  external base of the class must be one of a short safe list (`object`, `Exception`,
  `BaseException`, `RuntimeError`, `ValueError`, `TypeError`, `OSError`, `KeyError`,
  `LookupError`, `abc.ABC`); `Generic[...]`, `Enum`, `dict` and unknown bases are not
  certain.

A module-level `x = C()` is **not** in this slice: the object is visible to other modules,
which can rebind it (`mod.x = ...`) and import it as a value. A later decision may add it
after the measurement; it is listed in section 12.

### 6.4 Promotion to `definite` (not part of this delivery)

A relation from slice B could be `definite` when `C` itself (not a base) defines the member,
`C` has no `__getattr__`, `__getattribute__`, `__setattr__` or `__slots__`, and no
`x.m = ...` appears in the scope. This plan does **not** promote: it records the conditions
(master plan 4.4: "what conditions allow a relationship to be promoted") and leaves the
promotion to a reviewed decision after the false-positive review of section 10.3 shows zero
wrong targets in a sample of at least 50 per project.

### 6.5 Acceptance of the inference (judged by the R14-B gate)

1. **No new wrong edge**: in the seeded sample of 50 relations per method per project
   (section 10.3), the target is right in every row; a single wrong row sends the slice back
   (the plan is to fix the rule, not to lower the bar).
2. The superset property holds on the fixtures and on every evaluated tree.
3. Every rebinding form of section 6.1 has a **negative** test (the name stays untracked)
   and every accepted form a **positive** test; a test for each limit in 6.2 and 6.3.
4. The before/after counts are recorded: relations added, the change of
   `untracked_by_reason.local_binding`, per project, with the AST-approximation upper bound
   next to them. A result far below the bound is reported as it is.
5. The cost is measured with the benchmark of `scripts/structure_bench.py` (A/B code
   versions, interleaved, median and spread). A build-time increase above 10% on any input
   triggers profiling and a written justification; it is a review trigger, not a pass/fail
   number, because the owner's rule is to optimise only after profiling.
6. Documentation (`docs/STRUCTURE.md`, English and Persian) states what is inferred, what
   is not, and that a missing relation still does not mean "does not exist".

## 7. Output, schema and compatibility

- **Structure schema 4 to 5** (delivered in B4 together with the report schema bump
  below, as 1.10 was for schema 4). Additive: the new resolution methods and `meta.type_inference`
  (6), and the optional blocks `architecture` and `impact`. Existing keys keep their meaning.
  `SUPPORTED_SCHEMAS` of the structural comparison reads **both** 4 and 5 and compares the
  symbols of both (symbol records are identical); a test compares a schema-4 snapshot with a
  schema-5 state and checks the symbol result is unchanged.
- **Report schema 1.12 to 1.13**, additive (**done in B4**: the version follows the
  structure schema; the `structure.architecture` and `structure.impact` keys appear only
  when requested and arrive with their slices). `docs/JSON_SCHEMA.md` (English and
  Persian) describes them; the golden fixtures that contain a structure are regenerated and
  every diff is read.
- **CLI** (documented, therefore frozen until the next major version by D3): `--architecture`,
  `--impact TARGET` (repeatable), `--impact-since REF`. The names are the decision of this
  plan; changing them before 1.0.0 is free, after it is not. `--help`, `README.md` and
  `README.fa.md` are updated together (the README-sync test checks the options).
- **Markdown and HTML**: a short section per block (counts, the top of each list with the
  cut stated, the limits block); **text**: one line; **SARIF**: not included (an
  architecture observation is not a finding of a tool). **No exit code** is derived from any
  of it.
- **Default behaviour is unchanged**: without these options the report has no new key, and
  `sarand.structure.graph` is not imported (the same probe as D1 uses for
  `sarand.structure`). The one exception is the inference (section 6): it changes the
  relations of a `--structure` run, which is why the schema is bumped and the change is
  recorded in the CHANGELOG.

## 8. Performance plan

Measured, not assumed (master plan 9.4). The benchmark of `scripts/structure_bench.py`
gets three new phases: graph build, metrics, queries.

- Inputs: small, medium and large, the same ones as the D1 baseline (sarand 437 files;
  click; a large tree such as pip or setuptools). Fresh interpreter per run, interleaved
  code versions, median, mean, standard deviation, min, max, P95, peak RSS and tracemalloc.
- Queries: one file target, ten file targets, one symbol target, all tests (section 5.4).
- A baseline exists: the structure build on the phone is about 7.3 s on sarand (A3), so the
  cost of a phase is reported **as a share of that and as seconds**.
- The type inference is measured by comparing the code before and after the slice
  (section 6.5, item 5).
- Rust is considered only if a phase dominates the run on the large input **and** profiling
  shows the Python traversal is the cause.

## 9. What R14-B does not change

The health score, the risks, the gate, the exit codes, the SARIF output, the findings
baseline, the plugin interfaces, the Quick Context and the default report. A `--structure`
report without the new options differs only by the relations the inference adds and by the
two schema numbers.

## 10. Test and evaluation strategy

### 10.1 Fixtures (unit and integration)

One fixture project per behaviour, built in `tmp_path`, never read from the repository:

- Graph: an edge with two imports of different confidence (the higher wins); an
  `unknown` edge (not an edge); a type-only and a lazy import (flags kept); a namespace
  package; a module without a name.
- Cycles: eager, lazy-only, a package cycle with no module cycle, a self-import.
- Metrics: a population of 29 and of 30 modules (the guard); equal values (no outlier); a
  `partial` file (excluded); an unreadable file (marked, never zero).
- Layers: a violation, an allowed edge, a module in no layer, two matching layers (error),
  a probable violation, no table (no finding).
- Impact: direct, transitive, probable, unknown for each of the four listed causes;
  `unknown` never traversed; a symbol seed (a class seeds its methods); a module seed;
  a target that matches two things (error with candidates); a file not in the structure;
  `--impact-since` outside git (error); determinism (two runs, shuffled input, same
  bytes); a witness path that is the smallest.
- Test mapping: each evidence row of 5.1; conftest edges (pytest and not pytest); naming
  hint without class; a strong, a probable and an unassociated test; `no_test_path`.
- Inference: every accepted and rejected form of 6.2 and 6.3, every rebinding form of 6.1
  (negative), the superset property, the `__getattr__` interaction, a class with a
  metaclass, `__new__`, a decorator, an unresolved base.
- Compatibility: the golden fixtures, a schema-4 snapshot against a schema-5 state, the
  import probe (a plain `--structure` run does not import the graph module).

### 10.2 Evaluation on real repositories (verification level 4)

The same frozen trees as R14-A: **sarand** (at the commit named in the report) and
**click**, plus **pip** and **setuptools** for scale and for the dynamic behaviour that sarand
and click lack. For each, in a report like `docs/R14A_GATE_REPORT.md`:

1. the architecture block: every finding of rules other than `ARCH-HUB`, `ARCH-SIZE` and
   `ARCH-CONCENTRATION`, and a seeded sample of 50 of each of those, each judged *correct as
   evidence* (the claim is true of the graph) and *useful* (a maintainer would look at it);
2. the impact of **real changes**: at least three real commits of sarand's own history (the
   commit chosen before looking at the output, by a rule written in advance: for instance
   the last three commits that touched `python/sarand/structure/`);
3. **ground truth by fault injection** (the only way to measure a false-negative rate):
   for a seeded sample of 10 symbols, replace the body by `raise RuntimeError`, run the
   relevant test suite, and record the set `F` of failing tests. The impact result is judged
   by `F ⊆ strong ∪ probable ∪ unknown-listed` (recall) and by `|strong ∪ probable| / |F|`
   (how much larger the predicted set is: precision as an operational indicator). A failing
   test outside the predicted set is a documented false negative, with the reason found by
   hand. The injection runs only on a throw-away copy, never in the project; the full suite
   takes about 12 minutes on the phone, so the sample is sized to the time available and
   the report states the real number. It is an *estimate*, labelled as such;
4. the test mapping for the same changes against the tests the real commits touched
   (operational indicator, not ground truth);
5. performance (section 8) and a byte-identical repeat run.

### 10.3 Review method

A seeded random sample (`random.Random(14)`, `# nosec B311` as in the R14-A scripts), the
rows in TSV with the verdict and note columns first and the evidence last (no trailing tab),
the rule used to judge a row written down before the review, one reviewer: the numbers are
estimates from small samples and are labelled so. Samples are a function of the tree and the
seed, so the tree is frozen first and every row records the commit.

## 11. Acceptance gate (the master plan 5.4 plus D2-c)

| # | Criterion | How it is shown | Pass when |
|---|---|---|---|
| 1 | Architecture findings are evidence-backed | every finding has evidence, confidence, severity rationale and limits; the review of 10.2 (1) | no finding without evidence; no finding judged false as evidence |
| 2 | Relationship confidence is respected | unit tests (`unknown` never traversed; path class = weakest edge) and a recount on the real trees | zero violations |
| 3 | Change impact is deterministic | repeat runs and shuffled input give identical bytes | identical on every tree |
| 4 | Direct and transitive impact are distinguished | the four-class tests and the witness paths | the classes follow section 4.4 on all fixtures and sampled rows |
| 5 | Test mapping does not inflate coverage claims | wording tests (no "covered"/"tested"), naming hints uncounted, 10.2 (3) and (4) | no inflated claim; false negatives documented |
| 6 | A real repository shows useful architecture analysis | the report of 10.2 (1) on at least two repositories | the reviewer judges a majority of the sampled findings useful, and says so with numbers |
| 7 | A real change shows useful impact analysis | 10.2 (2) and (3) on at least three real changes | recall measured and reported; each miss explained |
| 8 | False-positive behaviour is reviewed | 10.3 samples for findings, impact and inferred relations | rates reported with the sample sizes and their limits |
| 9 | Performance is measured | section 8 on three inputs | numbers recorded with spread; no unexplained regression |
| 10 | Existing analyzers stay compatible | the full CI, the golden fixtures, the import probe, the schema-4 comparison test | all green; the default report unchanged |
| 11 | D2-c, slice A | section 6.5 | all six items |
| 12 | D2-c, slice B | section 6.5 | all six items |

The gate report states for each criterion PASS, FAIL or BLOCKED with the evidence, as the
master plan section 19 requires. R14-C is not started before it.

## 12. Slices and order

One delivery per slice: implementation, tests, documentation (English and Persian where the
neighbouring document has both), the checks of verification level 3 on the owner's machine
and CI. A slice is closed by its tests and CI, never by the code alone.

| Slice | Content | Depends on |
|---|---|---|
| B0 | This plan | none |
| B1 | `structure/graph.py` (the two views), metrics, `ARCH-CYCLE`, `ARCH-PACKAGE-CYCLE`, the outlier rules and their findings, `[architecture]` layers and `ARCH-LAYER`, JSON block | B0 |
| B2 | `structure/impact.py`: targets, seeds, the four classes, witness paths, limits, `--impact`, `--impact-since`, the use of a structural comparison | B1 |
| B3 | `structure/test_map.py`: test files, conftest edges, mapping classes, `no_test_path` | B2 |
| B4 | Type inference, slice A (annotations), schema 5 and the comparison reading 4 and 5 | none (it can go before B1) |
| B5 | Type inference, slice B (constructors) | B4 |
| B6 | Markdown, HTML and text views, CLI help, README en and fa, `JSON_SCHEMA` en and fa, `STRUCTURE` en and fa, CHANGELOG, golden fixtures | B1 to B5 |
| B7 | Evaluation of section 10.2, the benchmark of section 8, the gate report, the proposed criteria table | B6 |

The order that follows the dependencies and the owner's rule is B4, B5 first (they change
existing output and need the longest review), then B1, B2, B3, B6, B7. The inference moves
first because impact and test mapping are only worth evaluating on the final relations.

## 13. Risks

| Risk | Control |
|---|---|
| A wrong inferred edge poisons impact and test mapping | `probable` only; strict binding rules; the zero-wrong-row bar of 6.5; superset property |
| A schema bump breaks snapshots and baselines | additive change; the comparison reads 4 and 5; a cross-schema test |
| An outlier rule reads like a verdict | no universal threshold; severity at most `medium`; the rationale and the limits are part of every finding |
| A false sense of coverage | the wording rules of 5.3 and 5.4 are tested |
| A `.sarand.toml` table collides with the other readers | the readers ignore each other's tables today; a test proves it for `[architecture]` |
| Performance on a large tree | linear algorithms, no path enumeration, measured on the large input; Rust only on evidence |
| Scope growth | each rule above is listed; anything else needs its own justification (master plan section 2) |

## 14. Decisions taken without an answer (changeable before 1.0.0)

- The CLI names `--architecture`, `--impact` and `--impact-since`, and the `[architecture]`
  table format.
- The Tukey fence with the population minimum of 30 as the outlier rule (any other statistic
  is a small change to one function).
- Severity capped at `medium`, no effect on the score or the exit code.
- Module-level `x = C()` is not inferred in slice B.
- Coverage data is not read.
- The fault-injection sample size of 10, adjusted to the time available.
- The inference level is a builder parameter, not a CLI option.

## 15. Stop rule

If a slice fails its acceptance (a wrong row in the review, a non-deterministic result, a
regression in the default report), the work stops at that slice and the failure is reported
with the evidence; the next slice does not start, and the criterion is never relaxed to fit
the result. Stages after R14-B (C, D2, E, F) do not start before the R14-B gate is PASS.

## 16. Progress

| Slice | State |
|---|---|
| B0 | This document |
| B4 | Implemented, evidence on sarand and click (50 of 50 sampled relations correct in each): `docs/R14B_SLICE_B4_REPORT.md` |
| B5 | Implemented, evidence on sarand and click (50 of 50 sampled `constructor-type` relations correct in each): `docs/R14B_SLICE_B5_REPORT.md` |
| B1 | Implemented, evidence on sarand (all 37 sampled findings correct as evidence, 32 useful and 5 marginal; independent recount of 332 modules agrees): `docs/R14B_SLICE_B1_REPORT.md` |
| B2 | Implemented: `--impact`, `--impact-since` (section 4.6); evaluation on real changes is pending |
| B2b | Implemented: symbol seeds from `--structure-baseline` |
| B3 | Implemented: `structure_impact.tests` and `structure_architecture.test_paths` (section 5.6) |
| B6 | Implemented: `core/impact_views.py`; covered by unit tests, no new golden fixture |
| B7 | In progress: `scripts/r14b_eval.py` (`bench`, `commits`, `inject`); measurements and gate report pending. The query benchmark is this script, not new phases of `structure_bench.py` |
