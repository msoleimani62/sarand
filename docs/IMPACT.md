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

The result is the object `structure_impact` of the **JSON** report. Markdown and HTML show
a short section with the top of each list, the plain-text report one line.

## Narrow the change set to symbols

A whole changed file is a wide target. With a structure snapshot of the old state, only
the symbols that changed are used:

```sh
sarand --structure --structure-snapshot /tmp/before.json
# edit the code
sarand --impact-since HEAD --structure-baseline /tmp/before.json --format json
```

`seeding` in the result says which mode was used. A file stays a file-wide target when the
comparison is uncertain about it or reports no symbol in it, and every file does when the
comparison cannot see content changes. A change of module-level code in a file that also
has a changed symbol is **not** seen.

## Classes

| Class | Meaning |
|---|---|
| `direct` | one `definite` dependency on a target |
| `transitive` | two or more dependencies, all `definite` |
| `probable` | every path has at least one `probable` dependency |

`unknown_links` are unresolved imports, star imports and names that **could** point at a
target. They are not counted as impact.

## Tests with a path to the change

`tests` lists the test files with a static path to the changed code: `strong` (every step
is `definite`), `probable`, `unassociated` (the test has no internal link at all),
`changed` and `name_hints` (a matching file name, never counted). A test file is one under
pytest `testpaths`, named `test_*.py` or `*_test.py`, or under `tests/`. With pytest, a
`conftest.py` links to the tests below it as `probable`.

`cannot_follow` names the test files with no path that import `subprocess`, `importlib`,
`runpy` or `multiprocessing`. They may run the changed code, for example the command line
in another process. They are not classed and not a prediction.

With `--architecture`, `test_paths` lists the modules with no static path from any test
file. It is **not** coverage: a test may reach code through a subprocess, a plugin or a
string that sarand cannot see.

## Limits

Impact means "uses", not "breaks". The analysis is static: dynamic imports, `getattr`,
untyped objects and non-Python files are not followed. For a symbol target, a module that only
imports or re-exports the symbol and never uses it is **not** listed; `limits` counts what was not
analysed. A relationship that sarand did not detect is not a relationship that does not
exist.
