# Architecture metrics and findings (`--architecture`)

`--architecture` (implies `--structure`) reads the structure that `docs/STRUCTURE.md`
describes and adds the object `structure_architecture` to the JSON report (report schema
`1.14`): measurements of every module and package, and a short list of findings that
point at them. Nothing is executed. It is **a measurement, not a verdict**: no finding
changes a score, a risk or an exit code, and severity is at most `medium`.

Status: the JSON object only. Markdown, HTML and text views are planned
(`docs/R14B_PLAN.md`, slice B6).

## What it reads

The graph of **internal import edges with confidence `definite` or `probable`**. An edge
`a -> b` means *a depends on b*. An `unknown` edge (an unresolved or dynamic import) is
never a dependency. Several imports from one module to another count as one dependency:
its confidence is the highest of them (one definite import is enough), and it is `lazy`
or `type_only` only when every import is. A module whose file was not read completely is
listed but left out of every distribution and finding (an unread file is not a small
module).

A **package** is the dotted parent of a module (a package module, `__init__`, is its own
package; a top-level plain module belongs to `(top level)`). Type-only dependencies are
not counted between packages.

## Metrics (all of them are listed, finding or not)

| Per | Metric |
|---|---|
| module | `fan_in` and `fan_out` (distinct repository modules, over definite and probable imports), the same over definite only, over eager imports only (not lazy, not type-only), `symbols`, `bytes`, `entry_points`, `groups` (the groups of top-level symbols that use each other; only for non-test modules), `incomplete` |
| package | `modules`, `ca` and `ce` (distinct other packages that depend on it and that it depends on), `instability` = `ce / (ca + ce)` (`null` when both are zero, never 0), `depends_on_less_stable` (the packages it depends on that have a higher instability), `incomplete_modules` |
| repository | `concentration`: the share of all dependencies that land on the five most depended-on modules (a measurement only) |

## No universal threshold

A value is an **outlier** only against the distribution of the same repository: above
the far-out Tukey fence `Q3 + 3 * IQR` (quartiles by the nearest-rank method, the milder
`Q3 + 1.5 * IQR` is reported as `mild_fence` for information). Guards, all visible in
`distributions`:

- the population must have at least 30 members, otherwise `judged` is false with the
  reason `population_too_small`;
- the quartiles must differ, otherwise `judged` is false with the reason `no_spread` (the
  fence would collapse to the noise floor, a universal number in disguise);
- for a count metric the value must also exceed `Q3` by 2 (a noise floor, not a quality
  threshold).

## Findings

Every finding has `rule`, `title`, `description`, `entities`, `evidence` (imports with
their confidence, flags and location, or metric rows; at most 10, `omitted_evidence`
says how many were left out), `confidence` (the lowest confidence the finding rests on),
`severity`, `severity_rationale` and `limits`. A finding without evidence is not made.

| Rule | What it says | Severity |
|---|---|---|
| `ARCH-CYCLE` | An import cycle between modules (the cycles of `docs/STRUCTURE.md`) | `medium` when it survives without lazy and type-only imports (it can fail at import time), else `low` |
| `ARCH-PACKAGE-CYCLE` | A cycle between packages that no single module cycle covers | `low` |
| `ARCH-LAYER` | A dependency of a lower declared layer on a higher one | `medium` (the project declared the rule), `low` when every import is type-only |
| `ARCH-HUB` | A module whose fan-in or fan-out is an outlier (a test module is not judged for fan-out) | `info` |
| `ARCH-SIZE` | A module whose `symbols` or `bytes` is an outlier (test files are not judged) | `info` |
| `ARCH-COHESION` | A module whose top-level symbols fall into an outlying number of groups that do not use each other (test files are not judged) | `info` |

Metrics that are **not** findings: `concentration` and the stability observation
(`depends_on_less_stable`), because any threshold on them would be a universal number.

## Declared layers

Layers are never guessed from names. Declare them in `.sarand.toml`:

```toml
[architecture]
layers = [
  { name = "interface", modules = ["sarand.cli", "sarand.renderers.*"] },
  { name = "core", modules = ["sarand.core.*"] },
  { name = "foundation", modules = ["sarand.models.*", "sarand.constants"] },
]
```

The list is ordered **from the top down**. A module of a layer may depend on its own layer
and on layers below it; a dependency on a layer above is the violation. `modules` are
`fnmatch` patterns over dotted module names (case-sensitive, `*` also crosses `.`). A
module in no layer is ignored and counted (`layers.unassigned_modules`). As with the other
tables, anything wrong (unknown key, bad type, duplicate or empty name, a pattern that
matches every module, a module that matches two layers) is a warning, and the analysis
runs without layers. Without the table there is no `ARCH-LAYER` finding.

## Limits

- A dependency sarand did not detect (a dynamic import, a name it could not resolve) is
  not a dependency that does not exist; every finding says so.
- Uses by module-level code, by other modules and by dynamic access are not counted in
  `groups`; a group may be tied together that way.
- The package of a module is a naming convention of the module name, not a declared
  boundary.
- One reviewer's reading of one repository is an estimate of usefulness, not a
  measurement of correctness: the evidence of every finding is there to check.
