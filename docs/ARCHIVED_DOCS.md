# Archived documents

[فارسی](ARCHIVED_DOCS.fa.md)

Finished prompts, completion reports, gate evidence and evaluation data were removed from the
tree on 2026-11-30 so that `docs/` holds only what is still in use. Nothing was lost: every file
is readable at the git tag `v0.9.0`, and `CHANGELOG.md` and `docs/history/` keep the record of
what was done.

| File | What it was | Where to read it |
|---|---|---|
| `AUDIT_FIX_PROMPT.md` | The prompt of the v0.6.19 audit program (rounds R1 to R8), finished and released as v0.7.0. | [v0.9.0](https://github.com/msoleimani62/sarand/blob/v0.9.0/docs/AUDIT_FIX_PROMPT.md) |
| `AUDIT_REMEDIATION_H01_H05.md` | Contracts of the ZIP5 audit remediation H-01 to H-05 (done; summarised in CHANGELOG.md). | [v0.9.0](https://github.com/msoleimani62/sarand/blob/v0.9.0/docs/AUDIT_REMEDIATION_H01_H05.md) |
| `R13_COMPLETION_REPORT.md` | Before and after evidence of round R13, English (done; released as v0.8.0). | [v0.9.0](https://github.com/msoleimani62/sarand/blob/v0.9.0/docs/R13_COMPLETION_REPORT.md) |
| `R13_COMPLETION_REPORT.fa.md` | The same report in Persian. | [v0.9.0](https://github.com/msoleimani62/sarand/blob/v0.9.0/docs/R13_COMPLETION_REPORT.fa.md) |
| `R14A_GATE_REPORT.md` | Gate evidence of R14-A: structural identity evaluated on two real repositories. | [v0.9.0](https://github.com/msoleimani62/sarand/blob/v0.9.0/docs/R14A_GATE_REPORT.md) |
| `R14A_FINAL_CHECK.md` | Final check of the R14-A gate. | [v0.9.0](https://github.com/msoleimani62/sarand/blob/v0.9.0/docs/R14A_FINAL_CHECK.md) |
| `R14A_GATE_ACCEPTANCE.md` | The acceptance decision of the R14-A gate. | [v0.9.0](https://github.com/msoleimani62/sarand/blob/v0.9.0/docs/R14A_GATE_ACCEPTANCE.md) |
| `R14A_IMPORT_REVIEW.md` | Manual review of the import classification. | [v0.9.0](https://github.com/msoleimani62/sarand/blob/v0.9.0/docs/R14A_IMPORT_REVIEW.md) |
| `R14A_IMPORT_REREVIEW.md` | Second review of the import classification. | [v0.9.0](https://github.com/msoleimani62/sarand/blob/v0.9.0/docs/R14A_IMPORT_REREVIEW.md) |
| `R14A1_AUDIT_REMEDIATION.md` | Audit fixes of delivery R14-A1. | [v0.9.0](https://github.com/msoleimani62/sarand/blob/v0.9.0/docs/R14A1_AUDIT_REMEDIATION.md) |
| `R14D1_BENCHMARK.md` | The benchmark method of R14-D1. | [v0.9.0](https://github.com/msoleimani62/sarand/blob/v0.9.0/docs/R14D1_BENCHMARK.md) |
| `R14D1_BENCHMARK_RESULT.md` | The benchmark result of R14-D1. | [v0.9.0](https://github.com/msoleimani62/sarand/blob/v0.9.0/docs/R14D1_BENCHMARK_RESULT.md) |
| `R14D1_COMPARE_RESULT.md` | Performance of the findings and structure comparison paths. | [v0.9.0](https://github.com/msoleimani62/sarand/blob/v0.9.0/docs/R14D1_COMPARE_RESULT.md) |
| `R14D1_CLOSING_REPORT.md` | The closing report of R14-D1. | [v0.9.0](https://github.com/msoleimani62/sarand/blob/v0.9.0/docs/R14D1_CLOSING_REPORT.md) |
| `eval/` (20 files) | Evaluation samples (TSV and JSON) behind the R14-A gate | [v0.9.0](https://github.com/msoleimani62/sarand/tree/v0.9.0/docs/eval) |

## Kept on purpose

Code, tests or user documents cite these, so they stay in the tree:

| File | Why |
|---|---|
| `QUICK_CONTEXT_DESIGN.md` | design record; code docstrings cite its decisions |
| `R14A_PLAN.md` | design record; the structure package cites it |
| `R14A_ADR_STRUCTURAL_IDENTITY.md` | decision record of structural identity |
| `R14D1_PLAN.md` | design record; code and tests cite it |
| `AUDIT_REMEDIATION_SAR.md` | audit trail of SAR-02 to SAR-23, cited by tests |

A document named in a kept file that is no longer in the tree is one of the archived files
above.
