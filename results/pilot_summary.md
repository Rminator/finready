# Pilot results (synthetic ledgers; forecasting task only)

265 ledger conditions = 5 replicate ledgers x (1 clean + 8 defects x 5 levels + 12 random combinations).
Degradation = mean sMAPE (over 3 forecasting models x 8 rolling origins) minus the same replicate's clean sMAPE, measured against clean ground truth. Score 'badness' = 1 - score.

## Overall: does badness rank forecast damage? (Spearman rho, all conditions)

| Score | view=gl rho (p) | view=mart rho (p) |
|---|---|---|
| composite | 0.29 (1e-06) | 0.30 (9e-07) |
| finance_specific | -0.14 (0.03) | -0.13 (0.03) |
| generic_dq | 0.75 (5e-50) | 0.75 (3e-48) |
| completeness_only | 0.11 (0.09) | 0.09 (0.1) |

## Per defect: target-check badness vs degradation within that defect family

| Defect | check | rho gl | rho mart | mean degradation at level 0.5 (gl / mart) | mean degradation at 0.05 (gl / mart) |
|---|---|---|---|---|---|
| recon_gap | reconciliation | 0.95 | 0.95 | +0.214 / +0.214 | +0.006 / +0.006 |
| metric_drift | metric_consistency | nan | 0.86 | +0.000 / +0.071 | +0.000 / -0.003 |
| late_posting | timeliness | 0.69 | nan | +0.050 / +0.000 | -0.000 / +0.000 |
| restatement | restatement | 0.28 | 0.28 | -0.000 / -0.000 | -0.001 / -0.001 |
| lineage_break | lineage | nan | nan | +0.000 / +0.000 | +0.000 / +0.000 |
| duplicates | key_integrity | 0.97 | 0.97 | +0.298 / +0.298 | +0.004 / +0.004 |
| unit_currency | unit_currency | 0.97 | 0.97 | +1.759 / +1.759 | +0.919 / +0.919 |
| missing | completeness | 0.92 | 0.92 | +0.107 / +0.107 | +0.003 / +0.003 |

## Combined-defect conditions only

| Score | rho gl | rho mart |
|---|---|---|
| composite | 0.41 | 0.38 |
| finance_specific | -0.01 | -0.03 |
| generic_dq | 0.83 | 0.80 |
| completeness_only | -0.26 | -0.28 |

## Incremental value: ledgers where the generic-DQ score is a perfect 1.0 (n=143)

These ledgers carry only defects the generic checks cannot see (reconciliation, definition drift, late postings, undocumented restatements, lineage breaks), so any damage ranking here comes from the finance-specific checks.

| Score | rho gl | rho mart |
|---|---|---|
| composite | 0.19 | 0.23 |
| finance_specific | 0.19 | 0.23 |

Mean degradation by defect among these ledgers (gl / mart): clean +0.000/+0.000; combo +0.057/+0.060; late_posting +0.016/+0.000; lineage_break +0.000/+0.000; metric_drift +0.000/+0.019; recon_gap +0.081/+0.081; restatement +0.000/+0.000.

## Exploratory, post-hoc (NOT pre-registered): alternative aggregations over all conditions

| Score | rho gl | rho mart |
|---|---|---|
| worst_check (1 - minimum over checks) | 0.22 | 0.22 |
| finance_worst (1 - minimum over checks) | -0.18 | -0.18 |

Chosen after seeing the data; to be pre-registered and re-tested on fresh seeds before any claim.


## Limits of this pilot

- Defects and checks were co-designed, so per-defect agreement is partly by construction; the informative comparison is composite vs baselines and the defects that do not hurt.
- Synthetic data only; five replicate ledgers; one forecasting task; no LLM question-answering results yet.
- A Jouseau-style performance-based score is not implemented here; the baselines are completeness-only and a generic-DQ mean (completeness, key integrity, unit/currency).
