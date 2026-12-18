# Pilot results (synthetic ledgers; forecasting task only)

530 ledger conditions = 10 replicate ledgers x (1 clean + 8 defects x 5 levels + 12 random combinations).
Degradation = mean sMAPE (over 3 forecasting models x 8 rolling origins) minus the same replicate's clean sMAPE, measured against clean ground truth. Score 'badness' = 1 - score.

## Overall: does badness rank forecast damage? (Spearman rho, all conditions)

| Score | view=gl rho (p) | view=mart rho (p) |
|---|---|---|
| composite | 0.21 (1e-06) | 0.22 (3e-07) |
| composite_w | 0.39 (3e-20) | 0.39 (4e-21) |
| worst_check | 0.15 (0.0007) | 0.16 (0.0002) |
| finance_specific | -0.16 (0.0002) | -0.15 (0.0007) |
| generic_dq | 0.64 (3e-61) | 0.62 (9e-59) |
| completeness_only | 0.23 (7e-08) | 0.23 (2e-07) |

## Per defect: target-check badness vs degradation within that defect family

| Defect | check | rho gl | rho mart | mean degradation at level 0.5 (gl / mart) | mean degradation at 0.05 (gl / mart) |
|---|---|---|---|---|---|
| recon_gap | reconciliation | 0.96 | 0.96 | +0.259 / +0.259 | +0.015 / +0.015 |
| metric_drift | metric_consistency | nan | 0.95 | +0.000 / +0.110 | +0.000 / +0.002 |
| late_posting | timeliness | 0.86 | nan | +0.062 / +0.000 | +0.002 / +0.000 |
| restatement | restatement | -0.14 | -0.14 | -0.002 / -0.002 | +0.000 / +0.000 |
| lineage_break | lineage | nan | nan | +0.000 / +0.000 | +0.000 / +0.000 |
| duplicates | key_integrity | 0.95 | 0.95 | +0.259 / +0.259 | -0.011 / -0.011 |
| unit_currency | unit_currency | 0.97 | 0.97 | +1.757 / +1.757 | +0.921 / +0.921 |
| missing | completeness | 0.94 | 0.94 | +0.157 / +0.157 | +0.010 / +0.010 |

## Combined-defect conditions only

| Score | rho gl | rho mart |
|---|---|---|
| composite | 0.10 | 0.09 |
| composite_w | 0.32 | 0.32 |
| worst_check | -0.02 | -0.05 |
| finance_specific | -0.21 | -0.22 |
| generic_dq | 0.58 | 0.58 |
| completeness_only | 0.08 | 0.10 |

## Incremental value: ledgers where the generic-DQ score is a perfect 1.0 (n=287)

These ledgers carry only defects the generic checks cannot see (reconciliation, definition drift, late postings, undocumented restatements, lineage breaks), so any damage ranking here comes from the finance-specific checks.

| Score | rho gl | rho mart |
|---|---|---|
| composite | 0.08 | 0.12 |
| finance_specific | 0.08 | 0.12 |

Mean degradation by defect among these ledgers (gl / mart): clean +0.000/+0.000; combo +0.103/+0.097; late_posting +0.024/+0.000; lineage_break +0.000/+0.000; metric_drift +0.000/+0.040; recon_gap +0.113/+0.113; restatement -0.000/-0.000.

## Exploratory, post-hoc (NOT pre-registered): alternative aggregations over all conditions

| Score | rho gl | rho mart |
|---|---|---|
| worst_check (1 - minimum over checks) | 0.15 | 0.16 |
| finance_worst (1 - minimum over checks) | -0.19 | -0.18 |

Chosen after seeing the data; to be pre-registered and re-tested on fresh seeds before any claim.


## Limits of this pilot

- Defects and checks were co-designed, so per-defect agreement is partly by construction; the informative comparison is composite vs baselines and the defects that do not hurt.
- Synthetic data only; five replicate ledgers; one forecasting task; no LLM question-answering results yet.
- A Jouseau-style performance-based score is not implemented here; the baselines are completeness-only and a generic-DQ mean (completeness, key integrity, unit/currency).
