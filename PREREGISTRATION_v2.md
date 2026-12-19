# Pre-registration v2: replication and alternative aggregations

Written and committed to version control, together with its analysis code, BEFORE any v2 data was generated, and tagged `prereg-v2`. Do not edit after the tag; changes require a new version (v3) with new seeds.

## Background and honesty note
Two datasets have already been seen: the pilot (seeds 0-4, 265 conditions) and the v1 confirmatory run (seeds 100-109, 530 conditions; `results_confirmatory/confirmatory_summary.md`). Both informed this plan, so the new scores below are data-informed and only the fresh seeds make the tests confirmatory.

While drafting, the following were computed on the pilot and v1 data and are declared here (rho = Spearman between badness and degradation; "gen1" = ledgers with generic_dq equal to 1.0):

| Statistic | pilot gl / mart | v1 gl / mart |
|---|---|---|
| finance_specific, gen1 | 0.19 / 0.23 | 0.085 / 0.117 |
| finance_w, gen1 | 0.36 / 0.41 | 0.25 / 0.27 |
| finance_worst, gen1 | 0.17 / 0.20 | 0.07 / 0.10 |
| generic_dq, all | 0.75 / 0.75 | 0.635 / 0.625 |
| hybrid_lex, all | 0.78 / 0.78 | 0.65 / 0.65 |
| composite, all | 0.29 / 0.30 | 0.21 / 0.22 |
| worst_check, all | 0.22 / 0.22 | 0.15 / 0.16 |

No other v2 scores or subsets were tried. The v2 analysis code was checked by running it on the v1 data, where it reproduces the v1 column above; it was not run on any v2 seed.

## Data and procedure (frozen)
- Ledger seeds (replicates): 200, 201, ..., 229 (30 ledgers). Injection seed equals the replicate seed. None of these seeds has been run.
- Conditions per replicate: as in v1 (1 clean; 8 defects x levels {0.05, 0.1, 0.2, 0.35, 0.5}; 12 random combinations with rng seed 1000 + replicate). 53 per replicate, 1590 in total.
- Forecasting task, models, origins, views (gl, mart), checks, defects and degradation exactly as in v1 and the code at tag `prereg-v1`. No check or injector code changes.
- Badness = 1 - score; rho as in v1, pooled over the stated conditions.

### Scores
Existing (unchanged from v1): composite, composite_w, worst_check, finance_specific, generic_dq, completeness_only.

New in v2:
- finance_w: weighted mean of the five finance-specific checks with the v1 weights (reconciliation 2; metric_consistency, timeliness, restatement, lineage 1 each). No new weights.
- finance_worst: minimum over the five finance-specific checks.
- hybrid_lex: a ranking, not a score. Conditions are ranked by generic_dq badness; ties are broken by finance_w badness. rho uses this rank. Rationale: generic_dq ranks damage best overall but is blind when it equals 1.0, which is exactly where finance checks carry signal.

## Hypotheses

### Primary family (Holm across six tests)
- H1 (direct replication of v1 H1). Among gen1 ledgers, rho(finance_specific badness, degradation) is positive (H1a gl, H1b mart). Same rule as v1, including the 0.10 minimum. Expectation from v1: borderline.
- H5 (reconciliation-weighted finance score). Among gen1 ledgers, rho(finance_w) exceeds rho(finance_specific) (H5a gl, H5b mart). Expected: supported.
- H6 (hybrid beats generic). Over all conditions, rho(hybrid_lex) exceeds rho(generic_dq) (H6a gl, H6b mart). Expected: small gain (about 0.02 in both earlier datasets); may not reach significance.

### Secondary family (Holm across four tests)
These are the "worst-check" aggregations flagged as exploratory in the pilot summary. Both earlier datasets point against them; they are registered so a failure is reported, not hidden.
- H7. Over all conditions, rho(worst_check) exceeds rho(composite) (H7a gl, H7b mart). Expected: NOT supported.
- H8. Among gen1 ledgers, rho(finance_worst) exceeds rho(finance_specific) (H8a gl, H8b mart). Expected: NOT supported.

### Descriptive
- H4 repeated: for restatement and lineage_break at level 0.5, absolute mean degradation below 0.01 in both views.
- The overall rho table for all scores, as in v1.

## Decision rules
- Cluster bootstrap over the 30 replicates, 2000 resamples, seed 2028. Percentile 95% intervals.
- One-sided bootstrap p-values (share of bootstrap statistics at or below 0, with +1 correction). Holm at alpha 0.05 within each family.
- H1 supported only if Holm-adjusted p < 0.05 AND point rho >= 0.10. H5 to H8 supported if Holm-adjusted p < 0.05 for the difference in rho.
- For hybrid_lex, ties in the rank are broken deterministically as defined above inside each bootstrap resample.
- Borderline results (Holm p between 0.03 and 0.07) are reported as inconclusive regardless of the rule.

## Code
The analysis will live in `src/finready/confirmatory_v2.py` with a test, committed together with this file before the tag. The data run uses `python -m finready.experiment --reps 30 --rep-start 200 --out results_v2`. A timing run on pilot seed 0 took about 27 s per replicate, so about 15 minutes in total.

## Failure policy
- All results are reported, including unsupported hypotheses.
- No checks, weights, defects, seeds or thresholds will be changed in response to v2 data. Any change goes into v3 with fresh seeds.
- Anything not listed above is exploratory and labeled as such.

## Out of scope for v2
Language-model question answering, real data, a performance-based (Jouseau-style) baseline, and any new defect types.
