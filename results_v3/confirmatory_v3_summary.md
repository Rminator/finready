# Confirmatory results (PREREGISTRATION_v3.md)

1060 ledger versions from 20 ledgers (seeds 300 to 319); model claude-sonnet-5-6 through Claude Code; repeats completed: 3. Bootstrap over ledgers and repeats, B=2000, seed 2029. Holm at 0.05 across the four tests; Holm p from 0.03 to 0.07 is inconclusive.

| Test | Statistic | Point | 95% interval | p (one-sided) | p (Holm) | Supported |
|---|---|---|---|---|---|---|
| H9 | clean accuracy, semantic layer minus schema only | 0.002 | [0.000, 0.005] | 0.2924 | 0.2924 | no |
| H10 | extra accuracy loss with the semantic layer (recon gap, metric drift, restatement) | 0.059 | [0.055, 0.063] | 0.0005 | 0.0020 | yes |
| H11 | rho(generic_dq) - rho(composite), both prompts | 0.344 | [0.311, 0.380] | 0.0005 | 0.0020 | yes |
| H12 | rho(finance_w) where generic_dq = 1, semantic layer | 0.509 | [0.473, 0.548] | 0.0005 | 0.0020 | yes |

H12 also requires a point estimate of at least 0.10.

Everything below is descriptive, not a test.

## Clean-ledger accuracy, with the range across repeats

| Schema only | Semantic layer |
|---|---|
| 0.998 (0.995 to 1.000) | 1.000 (1.000 to 1.000) |

## Mean accuracy loss by defect and level, schema only

| Defect | 0.2% | 1.0% | 5.0% | 20.0% | 50.0% |
|---|---|---|---|---|---|
| recon_gap | +0.087 | +0.254 | +0.511 | +0.617 | +0.638 |
| metric_drift | +0.000 | +0.000 | +0.000 | +0.000 | +0.000 |
| late_posting | +0.000 | +0.000 | +0.000 | +0.000 | +0.000 |
| restatement | +0.040 | +0.137 | +0.236 | +0.357 | +0.447 |
| lineage_break | +0.000 | +0.000 | +0.000 | +0.000 | +0.000 |
| duplicates | +0.092 | +0.310 | +0.609 | +0.670 | +0.676 |
| unit_currency | +0.121 | +0.402 | +0.731 | +0.795 | +0.787 |
| missing | +0.042 | +0.199 | +0.556 | +0.825 | +0.860 |

## Mean accuracy loss by defect and level, semantic layer

| Defect | 0.2% | 1.0% | 5.0% | 20.0% | 50.0% |
|---|---|---|---|---|---|
| recon_gap | +0.088 | +0.260 | +0.544 | +0.696 | +0.742 |
| metric_drift | +0.000 | +0.000 | +0.038 | +0.145 | +0.400 |
| late_posting | +0.000 | +0.000 | +0.000 | +0.000 | +0.000 |
| restatement | +0.040 | +0.138 | +0.238 | +0.382 | +0.501 |
| lineage_break | +0.000 | +0.000 | +0.000 | +0.000 | +0.000 |
| duplicates | +0.100 | +0.350 | +0.687 | +0.726 | +0.727 |
| unit_currency | +0.121 | +0.403 | +0.733 | +0.797 | +0.789 |
| missing | +0.043 | +0.207 | +0.601 | +0.877 | +0.889 |

## Rank correlation of each score with accuracy loss (572 versions have generic_dq = 1)

| Score | Schema only, all | Semantic layer, all | Schema only, generic_dq = 1 | Semantic layer, generic_dq = 1 |
|---|---|---|---|---|
| composite | 0.35 | 0.45 | 0.24 | 0.41 |
| composite_w | 0.48 | 0.56 | 0.36 | 0.51 |
| worst_check | 0.31 | 0.41 | 0.20 | 0.38 |
| finance_specific | -0.12 | -0.02 | 0.24 | 0.41 |
| finance_w | -0.07 | 0.02 | 0.36 | 0.51 |
| generic_dq | 0.78 | 0.74 | nan | nan |
| completeness_only | 0.41 | 0.40 | nan | nan |

## Clean-ledger accuracy by question type

| prompt | template | correct |
|---|---|---|
| schema_only | active_customers | 1.000 |
| schema_only | avg_invoice_value | 1.000 |
| schema_only | gross_margin_pct | 0.986 |
| schema_only | mom_growth_pct | 1.000 |
| schema_only | operating_income | 1.000 |
| schema_only | revenue | 1.000 |
| schema_only | revenue_region | 1.000 |
| schema_only | top_product | 1.000 |
| semantic_layer | active_customers | 1.000 |
| semantic_layer | avg_invoice_value | 1.000 |
| semantic_layer | gross_margin_pct | 1.000 |
| semantic_layer | mom_growth_pct | 1.000 |
| semantic_layer | operating_income | 1.000 |
| semantic_layer | revenue | 1.000 |
| semantic_layer | revenue_region | 1.000 |
| semantic_layer | top_product | 1.000 |

## Reply status

| model | prompt | status | n |
|---|---|---|---|
| claude-sonnet-5-6 | semantic_layer | ok | 1050 |
| claude-sonnet-5-6 | schema_only | ok | 1049 |
| claude-sonnet-5-6 | schema_only | continued | 1 |
