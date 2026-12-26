# R14-B gate report (draft)

**Result: the gate is not passed.** R14-C does not start (section 11 of
[R14B_PLAN.md](R14B_PLAN.md)). No criterion is relaxed to fit.

Commit measured: `2aba649`. Device: Redmi Note 8 Pro (aarch64), Python 3.14. click:
commit `600d772`.

## Criteria

| # | Criterion | Status | Evidence, or what is missing |
|---|---|---|---|
| 1 | Findings are evidence-backed | BLOCKED | sarand: 37 of 37 sampled findings correct. The click review is missing. |
| 2 | Confidence is respected | PASS | Unit tests; a recount of 50 targets each on sarand and pip (2306 entities): 0 violations (sandbox). |
| 3 | Impact is deterministic | BLOCKED | Identical output for shuffled input on sarand and pip (sandbox). click is missing. |
| 4 | Direct and transitive differ | BLOCKED | Fixture tests pass. The review of sampled impact rows is missing. |
| 5 | Test mapping claims no coverage | PASS | Wording says "not coverage"; naming hints are uncounted; missed tests are documented (below). |
| 6 | Useful architecture analysis | BLOCKED | One repository of the two required. |
| 7 | Useful impact analysis | PASS | Recall measured and every miss explained; the sample is smaller than planned. |
| 8 | False positives are reviewed | BLOCKED | No impact sample has been reviewed. |
| 9 | Performance is measured | PASS | Three inputs, five runs each (below). |
| 10 | Analyzers stay compatible | BLOCKED | CI run 518 failed: mypy on Windows. The other jobs, macOS included, passed. |
| 11 | D2-c, slice A | BLOCKED | The A/B cost measurement of section 6.5 item 5 was never run. |
| 12 | D2-c, slice B | BLOCKED | The same. |

## Fault injection (an estimate)

Five functions (ten were planned), seed 14, full suite, baseline without failures.

| Symbol | Failing files | Predicted | Missed |
|---|---|---|---|
| `device_report.walking:path_size_bytes` | 2 | 3 | 0 |
| `config:SarandConfig.from_args` | 19 | 17 | 6 |
| `core.doctor:_installation_checks` | 4 | 24 | 0 |
| `core.jvm_workspace:_pom` | 20 | 23 | 6 |
| `core.finding_identity:failure_id` | 14 | 53 | 1 |

- **Recall: 46 of 59 (78 %).** About one failing test file in five was not predicted.
- 12 of the 13 misses are test files that import `subprocess` or `importlib`: they run the
  command line or a script where no import or call can be followed.
- 1 miss is `test_golden_reports`, which calls renderers through a dictionary of functions.
- The predicted set is 0.9 to 6.0 times the failing set.

After this measurement `tests.cannot_follow` was added. On the same symbols it names all 12
process-related misses, in a list of 21 to 23 of 166 test files. It is **not** a prediction
and does not change the recall above.

## Real commits

The last three commits that touched `python/sarand/structure/`, with whole-file seeds. The
changed test files are held back from the input.

| Commit | Direct | Transitive | Probable | Tests predicted | Tests touched | Both |
|---|---|---|---|---|---|---|
| `6f81206` | 72 | 227 | 1 | 60 | 1 | 1 |
| `9efe548` | 77 | 38 | 1 | 17 | 1 | 1 |
| `d4c12e0` | 885 | 779 | 130 | 131 | 9 | 8 |

10 of 11 touched test files were predicted. The one miss is `test_findings_baseline_cli`,
which runs the command line in another process; it is listed in `cannot_follow` (checked in
the sandbox on the later tree). Touched tests are an indicator, not ground truth. With
whole-file seeds a widely imported file gives a very wide result (131 test files).

## Performance (median seconds)

| Phase | click (91 files) | sarand (347) | pip (400) |
|---|---|---|---|
| structure | 3.65 | 10.23 | 11.54 |
| architecture | 0.040 | 0.447 | 0.284 |
| query, one file | 0.046 | 0.503 | 0.109 |
| query, ten files | 0.170 | 0.171 | 0.111 |
| query, one symbol | 0.042 | 0.151 | 0.107 |
| test paths | 0.026 | 0.128 | 0.011 |
| peak RSS (MB) | 56 | 102 | 113 |

Building the structure dominates; the new queries stay under 0.6 s. There is no earlier
measurement of the queries to compare with. The click structure times vary much
(standard deviation 0.70 s).
