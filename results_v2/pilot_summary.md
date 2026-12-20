# Pilot results (synthetic ledgers; forecasting task only)

1590 ledger conditions = 30 replicate ledgers x (1 clean + 8 defects x 5 levels + 12 random combinations).
Degradation = mean sMAPE (over 3 forecasting models x 8 rolling origins) minus the same replicate's clean sMAPE, measured against clean ground truth. Score 'badness' = 1 - score.

## Overall: does badness rank forecast damage? (Spearman rho, all conditions)

| Score | view=gl rho (p) | view=mart rho (p) |
|---|---|---|
| composite | 0.24 (2e-21) | 0.26 (1e-26) |
| composite_w | 0.43 (6e-71) | 0.45 (3e-79) |
| worst_check | 0.17 (2e-11) | 0.20 (1e-15) |
| finance_specific | -0.18 (3e-13) | -0.15 (6e-10) |
| generic_dq | 0.71 (5e-245) | 0.70 (6e-234) |
| completeness_only | 0.18 (5e-13) | 0.17 (3e-11) |

## Per defect: target-check badness vs degradation within that defect family

| Defect | check | rho gl | rho mart | mean degradation at level 0.5 (gl / mart) | mean degradation at 0.05 (gl / mart) |
|---|---|---|---|---|---|
| recon_gap | reconciliation | 0.94 | 0.94 | +0.239 / +0.239 | +0.007 / +0.007 |
| metric_drift | metric_consistency | nan | 0.81 | +0.000 / +0.084 | +0.000 / -0.000 |
| late_posting | timeliness | 0.63 | nan | +0.037 / +0.000 | -0.006 / +0.000 |
| restatement | restatement | 0.07 | 0.07 | -0.005 / -0.005 | -0.004 / -0.004 |
| lineage_break | lineage | nan | nan | +0.000 / +0.000 | +0.000 / +0.000 |
| duplicates | key_integrity | 0.89 | 0.89 | +0.284 / +0.284 | -0.004 / -0.004 |
| unit_currency | unit_currency | 0.96 | 0.96 | +1.755 / +1.755 | +0.949 / +0.949 |
| missing | completeness | 0.90 | 0.90 | +0.130 / +0.130 | -0.000 / -0.000 |

## Combined-defect conditions only

| Score | rho gl | rho mart |
|---|---|---|
| composite | 0.18 | 0.19 |
| composite_w | 0.41 | 0.42 |
| worst_check | 0.08 | 0.10 |
| finance_specific | -0.19 | -0.17 |
| generic_dq | 0.72 | 0.70 |
| completeness_only | 0.02 | 0.01 |

## Incremental value: ledgers where the generic-DQ score is a perfect 1.0 (n=849)

These ledgers carry only defects the generic checks cannot see (reconciliation, definition drift, late postings, undocumented restatements, lineage breaks), so any damage ranking here comes from the finance-specific checks.

| Score | rho gl | rho mart |
|---|---|---|
| composite | 0.10 | 0.14 |
| finance_specific | 0.10 | 0.14 |

Mean degradation by defect among these ledgers (gl / mart): clean +0.000/+0.000; combo +0.043/+0.056; late_posting +0.009/+0.000; lineage_break +0.000/+0.000; metric_drift +0.000/+0.026; recon_gap +0.097/+0.097; restatement -0.005/-0.005.

## Exploratory, post-hoc (NOT pre-registered): alternative aggregations over all conditions

| Score | rho gl | rho mart |
|---|---|---|
| worst_check (1 - minimum over checks) | 0.17 | 0.20 |
| finance_worst (1 - minimum over checks) | -0.21 | -0.19 |

Chosen after seeing the data; to be pre-registered and re-tested on fresh seeds before any claim.


## Limits of this pilot

- Defects and checks were co-designed, so per-defect agreement is partly by construction; the informative comparison is composite vs baselines and the defects that do not hurt.
- Synthetic data only; five replicate ledgers; one forecasting task; no LLM question-answering results yet.
- A Jouseau-style performance-based score is not implemented here; the baselines are completeness-only and a generic-DQ mean (completeness, key integrity, unit/currency).
