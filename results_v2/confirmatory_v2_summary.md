# Confirmatory results (PREREGISTRATION_v2.md)

1590 conditions from 30 replicate ledgers (seeds 200 to 229). Cluster bootstrap over replicates, B=2000, seed 2028. Holm at alpha 0.05 within each family. Holm p between 0.03 and 0.07 is reported as inconclusive.

## Primary family

| Test | Statistic | Point | 95% interval | p (one-sided) | p (Holm) | Supported |
|---|---|---|---|---|---|---|
| H1a | finance_specific badness vs degradation, gen1 (gl) | 0.096 | [0.052, 0.147] | 0.0005 | 0.0030 | no |
| H1b | finance_specific badness vs degradation, gen1 (mart) | 0.136 | [0.083, 0.186] | 0.0005 | 0.0030 | yes |
| H5a | rho(finance_w) - rho(finance_specific), gen1 (gl) | 0.166 | [0.146, 0.184] | 0.0005 | 0.0030 | yes |
| H5b | rho(finance_w) - rho(finance_specific), gen1 (mart) | 0.161 | [0.142, 0.177] | 0.0005 | 0.0030 | yes |
| H6a | rho(hybrid_lex) - rho(generic_dq), all (gl) | 0.005 | [-0.004, 0.015] | 0.1609 | 0.1609 | no |
| H6b | rho(hybrid_lex) - rho(generic_dq), all (mart) | 0.015 | [0.005, 0.025] | 0.0030 | 0.0060 | yes |

## Secondary family

| Test | Statistic | Point | 95% interval | p (one-sided) | p (Holm) | Supported |
|---|---|---|---|---|---|---|
| H7a | rho(worst_check) - rho(composite), all (gl) | -0.069 | [-0.083, -0.054] | 1.0000 | 1.0000 | no |
| H7b | rho(worst_check) - rho(composite), all (mart) | -0.065 | [-0.079, -0.051] | 1.0000 | 1.0000 | no |
| H8a | rho(finance_worst) - rho(finance_specific), gen1 (gl) | -0.007 | [-0.021, 0.007] | 0.8296 | 1.0000 | no |
| H8b | rho(finance_worst) - rho(finance_specific), gen1 (mart) | -0.003 | [-0.019, 0.014] | 0.6027 | 1.0000 | no |

H1 also requires a point estimate of at least 0.10. H7 and H8 were registered with the expectation that they would NOT be supported.

## H4 (descriptive): defects that do not hurt (level 0.5; threshold 0.01)

| Defect | mean degradation gl | mean degradation mart |
|---|---|---|
| restatement | -0.0054 | -0.0054 |
| lineage_break | +0.0000 | +0.0000 |

H4 supported: yes

## Overall rho by score (descriptive)

| Score | rho gl (all) | rho mart (all) | rho gl (gen1) | rho mart (gen1) |
|---|---|---|---|---|
| composite | 0.24 | 0.26 | 0.10 | 0.14 |
| composite_w | 0.43 | 0.45 | 0.26 | 0.30 |
| worst_check | 0.17 | 0.20 | 0.09 | 0.13 |
| finance_specific | -0.18 | -0.15 | 0.10 | 0.14 |
| finance_w | -0.13 | -0.10 | 0.26 | 0.30 |
| finance_worst | -0.21 | -0.19 | 0.09 | 0.13 |
| generic_dq | 0.71 | 0.70 | nan | nan |
| completeness_only | 0.18 | 0.17 | nan | nan |
| hybrid_lex | 0.72 | 0.71 | 0.26 | 0.30 |
