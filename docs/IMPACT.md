# Change impact

[فارسی](IMPACT.fa.md)

`--impact` answers one question from the structure of the Python source: **what depends on
this?** Nothing is executed, no score and no finding changes.

## Usage

```sh
sarand --impact src/pkg/core.py --format json
sarand --impact pkg.core --impact pkg.cli:main --format json
sarand --impact-since origin/main --format json
```

A target is a repository-relative file, a module name, `module:qualname` or a symbol id.
A target that matches nothing, or more than one thing, is reported (with the candidates)
and the exit code is 1. `--impact-since` uses `git diff --name-only`: untracked files are
not included, and a removed file is listed without its former referrers.

The result is the object `structure_impact` of the **JSON** report, plus one console line.

## Classes

| Class | Meaning |
|---|---|
| `direct` | one `definite` dependency on a target |
| `transitive` | two or more dependencies, all `definite` |
| `probable` | every path has at least one `probable` dependency |

`unknown_links` are unresolved imports, star imports and names that **could** point at a
target. They are not counted as impact.

## Limits

Impact means "uses", not "breaks". The analysis is static: dynamic imports, `getattr`,
untyped objects and non-Python files are not followed. For a symbol target, a module that only
imports or re-exports the symbol and never uses it is **not** listed; `limits` counts what was not
analysed. A relationship that sarand did not detect is not a relationship that does not
exist.
