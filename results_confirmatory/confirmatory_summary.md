# Confirmatory results (PREREGISTRATION.md v1)

530 conditions from 10 replicate ledgers (seeds 100 to 109). Cluster bootstrap over replicates, B=2000, Holm across six tests at alpha 0.05. Ten clusters: intervals are approximate.

| Test | Statistic | Point | 95% interval | p (one-sided) | p (Holm) | Supported |
|---|---|---|---|---|---|---|
| H1a | finance_specific badness vs degradation among generic_dq==1 (gl) | 0.085 | [-0.004, 0.180] | 0.0310 | 0.0930 | no |
| H1b | finance_specific badness vs degradation among generic_dq==1 (mart) | 0.117 | [0.025, 0.218] | 0.0050 | 0.0200 | yes |
| H2a | rho(composite_w) - rho(generic_dq) (gl) | -0.249 | [-0.319, -0.184] | 1.0000 | 1.0000 | no |
| H2b | rho(composite_w) - rho(generic_dq) (mart) | -0.231 | [-0.299, -0.162] | 1.0000 | 1.0000 | no |
| H3a | rho(composite_w) - rho(completeness_only) (gl) | 0.154 | [0.081, 0.236] | 0.0005 | 0.0030 | yes |
| H3b | rho(composite_w) - rho(completeness_only) (mart) | 0.168 | [0.088, 0.262] | 0.0005 | 0.0030 | yes |

H1 also requires a point estimate of at least 0.10. H2 was registered with the expectation that it would NOT be supported.

## H4: defects that do not hurt (level 0.5; threshold 0.01)

| Defect | mean degradation gl | mean degradation mart |
|---|---|---|
| restatement | -0.0016 | -0.0016 |
| lineage_break | +0.0000 | +0.0000 |

H4 supported: yes

## Overall rho by score (descriptive, all conditions)

| Score | rho gl | rho mart |
|---|---|---|
| composite | 0.21 | 0.22 |
| composite_w | 0.39 | 0.39 |
| worst_check | 0.15 | 0.16 |
| finance_specific | -0.16 | -0.15 |
| generic_dq | 0.64 | 0.62 |
| completeness_only | 0.23 | 0.23 |
