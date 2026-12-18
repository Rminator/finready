# Pre-registration v1: finance readiness score vs forecast degradation

Written and committed to version control BEFORE any confirmatory data was generated. Do not edit after the commit; changes require a new version (v2) with new seeds.

## Background and honesty note
A pilot (ledger seeds 0-4) was already run and analyzed. It informed this plan. Parts of the hypotheses below, notably the weights in H2, are therefore pilot-informed and only partly confirmatory. The confirmatory data use new seeds that the pilot never touched.

## Data and procedure (frozen)
- Ledger seeds (replicates): 100, 101, ..., 109 (10 ledgers). Injection seed equals the replicate seed.
- Conditions per replicate: 1 clean; 8 defects x levels {0.05, 0.1, 0.2, 0.35, 0.5}; 12 random combinations (rng seed 1000 + replicate). 53 per replicate, 530 in total.
- Forecasting task, models, origins, and the two views (gl, mart) exactly as in the v0.1 code. Degradation = mean sMAPE minus the same replicate's clean sMAPE, against clean ground truth.
- Scores: composite (equal weights), finance_specific, generic_dq, completeness_only, plus two added here:
  - composite_w: weighted mean of the eight checks with weights reconciliation 2, unit_currency 2, key_integrity 2, completeness 1, metric_consistency 1, timeliness 1, restatement 1, lineage 1. Rationale: defects that alter reported amounts directly are given double weight. This was suggested by the pilot.
  - worst_check: minimum over the eight checks.
- Badness = 1 - score. rho = Spearman correlation between badness and degradation, pooled over all conditions unless stated.

## Hypotheses
- H1 (incremental value of finance checks). Among ledgers where generic_dq equals 1.0, rho(finance_specific badness, degradation) is positive in each view (H1a gl, H1b mart).
- H2 (overall advantage over a generic score). rho(composite_w) exceeds rho(generic_dq) over all conditions (H2a gl, H2b mart). Expectation from the pilot: NOT supported. This is registered so a failure is not hidden.
- H3 (advantage over completeness-only). rho(composite_w) exceeds rho(completeness_only) (H3a gl, H3b mart). Expected: supported.
- H4 (defects that do not hurt). For restatement and lineage_break at level 0.5, the absolute mean degradation is below 0.01 in both views.

## Decision rules
- Uncertainty: cluster bootstrap over the 10 replicates, 2000 resamples, seed 2027. Report percentile 95% intervals.
- One-sided bootstrap p-values (share of bootstrap statistics at or below 0, with +1 correction). Holm adjustment across the six tests H1a, H1b, H2a, H2b, H3a, H3b at alpha 0.05.
- H1 supported only if Holm-adjusted p < 0.05 AND point estimate of rho >= 0.10. H2 and H3 supported if Holm-adjusted p < 0.05 for the difference in rho. H4 is descriptive: supported if both means pass the threshold in both views.
- Ten clusters is a small number; intervals are approximate. Treat borderline results as inconclusive.

## Failure policy
- All results are reported, including unsupported hypotheses.
- No checks, weights, defects or thresholds will be changed in response to these data. Any change goes into v2 with fresh seeds.
- Anything not listed above is exploratory and labeled as such (for example per-defect tables, combination-only analyses).

## Out of scope for v1
Language-model question answering, real data, and a performance-based (Jouseau-style) baseline.
