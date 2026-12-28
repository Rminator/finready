# Study v3 results: Claude on damaged ledgers

Nitin Gaonkar, December 27, 2026. Full test output: [confirmatory_v3_summary.md](confirmatory_v3_summary.md). Raw replies: [replies.jsonl](replies.jsonl). Failed first start: [failed_start](failed_start).

Three of the four pre-registered hypotheses were supported (H10, H11 and H12). H9 was not: on clean ledgers Claude was already almost perfect without the semantic layer, so there was almost nothing to improve. These results cover Claude Sonnet 5.6 through Claude Code on synthetic ledgers, not AI models in general.

## The four tests

| Hypothesis | Measured | Result | 95% interval | Holm p | Supported |
| --- | --- | --- | --- | --- | --- |
| H9: the semantic layer helps on clean data | Clean accuracy, semantic layer minus schema only | 0.002 | 0.000 to 0.005 | 0.2924 | No |
| H10: the semantic layer is more exposed to finance defects | Extra accuracy loss with the semantic layer | 0.059 | 0.055 to 0.063 | 0.0020 | Yes |
| H11: the generic score ranks harm better than the equal-weight composite | Difference in rank correlation | 0.344 | 0.311 to 0.380 | 0.0020 | Yes |
| H12: finance checks see harm that generic checks miss | Rank correlation where the generic score is perfect | 0.509 | 0.473 to 0.548 | 0.0020 | Yes |

No result falls in the plan’s inconclusive band (Holm p from 0.03 to 0.07). H12 also clears its minimum of 0.10. The [plan and code](https://github.com/Rminator/finready/tree/prereg-v3) were published before any question was asked or any v3 ledger was made.

## What each result means

**H9, not supported.** Accuracy on clean ledgers was 0.998 with the table layout alone and 1.000 with the semantic layer. The plan expected support. The questions were too easy for this model to show a benefit, so this does not show that a semantic layer is useless.

**H10, supported.** Across ledger gaps, metric drift and restatements, the semantic layer lost 5.9 percentage points more accuracy (28.1 against 22.2). The plan notes that this is partly built in, because the semantic layer points the model to tables these defects change. The gap is much smaller than the rule-based stand-in’s 25 points.

**H11, supported.** The generic data-quality score ranked the damage better than finready’s equal-weight composite: 0.78 against 0.35 with the table layout alone, and 0.74 against 0.45 with the semantic layer. This counts against the equal-weight composite as an overall score.

**H12, supported.** In 572 of the 1,060 ledger versions, the generic checks found nothing wrong. Among those, a lower finance score still went with more wrong answers. Across all versions, though, the finance score alone barely ranked harm at all (0.02 with the semantic layer), so it adds to the generic checks and does not replace them.

## Accuracy lost by defect

Everything from here to the end of this section is descriptive, not a test. Each figure is the share of answers lost compared with the clean ledger, at five damage levels.

Table layout alone (schema only):

| Defect | 0.2% | 1% | 5% | 20% | 50% |
| --- | --- | --- | --- | --- | --- |
| Reconciliation gap | 0.087 | 0.254 | 0.511 | 0.617 | 0.638 |
| Metric drift | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| Late posting | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| Restatement | 0.040 | 0.137 | 0.236 | 0.357 | 0.447 |
| Lineage break | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| Duplicates | 0.092 | 0.310 | 0.609 | 0.670 | 0.676 |
| Unit or currency errors | 0.121 | 0.402 | 0.731 | 0.795 | 0.787 |
| Missing values | 0.042 | 0.199 | 0.556 | 0.825 | 0.860 |

With the semantic layer:

| Defect | 0.2% | 1% | 5% | 20% | 50% |
| --- | --- | --- | --- | --- | --- |
| Reconciliation gap | 0.088 | 0.260 | 0.544 | 0.696 | 0.742 |
| Metric drift | 0.000 | 0.000 | 0.038 | 0.145 | 0.400 |
| Late posting | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| Restatement | 0.040 | 0.138 | 0.238 | 0.382 | 0.501 |
| Lineage break | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| Duplicates | 0.100 | 0.350 | 0.687 | 0.726 | 0.727 |
| Unit or currency errors | 0.121 | 0.403 | 0.733 | 0.797 | 0.789 |
| Missing values | 0.043 | 0.207 | 0.601 | 0.877 | 0.889 |

- Small damage mattered: unit or currency errors at the 1% level cost about 40 points of accuracy.
- Late posting and lineage breaks never changed an answer to these eight question types.
- Metric drift at 0.2% and 1% rounds to no months, so those ledgers equal the clean one, as the plan states.

## How well each score ranks the harm

Rank correlation between each score’s badness and accuracy lost; 1 is a perfect ranking. The last two columns use only the 572 versions where the generic score is perfect, so scores built from generic checks alone have no value there.

| Score | Schema only, all | Semantic layer, all | Schema only, generic perfect | Semantic layer, generic perfect |
| --- | --- | --- | --- | --- |
| Generic data quality | 0.78 | 0.74 |  |  |
| Weighted composite | 0.48 | 0.56 | 0.36 | 0.51 |
| Completeness only | 0.41 | 0.40 |  |  |
| Equal-weight composite | 0.35 | 0.45 | 0.24 | 0.41 |
| Worst check | 0.31 | 0.41 | 0.20 | 0.38 |
| Finance, weighted | -0.07 | 0.02 | 0.36 | 0.51 |
| Finance, equal weights | -0.12 | -0.02 | 0.24 | 0.41 |

## Clean accuracy and reply status

- **By question type:** every type scored 1.000 under both prompts, except gross margin with the table layout alone, at 0.986.
- **By repeat:** 0.995 to 1.000 with the table layout alone, and 1.000 every time with the semantic layer.
- **Replies:** 2,099 of 2,100 were normal. There were no refusals, cut-off replies or empty replies.
- **One exception:** one schema-only reply took Claude Code more than one turn. The plan counts that as wrong, because only a first answer counts.

**That one reply is the whole H9 gap.** It answered “What was the gross margin (as a fraction, not a percentage) in 2024-09?” in the third repeat. That question appears in 13 of the 20 ledgers, and those 13 are the only wrong answers on clean data.

In an exploratory check outside the plan, its query gave the right answer on all 13 ledgers. It counts as wrong only because of the plan’s first-answer rule. H9 is unsupported either way: without that rule, both prompts would score 1.000.

## How the data was collected

- **Size:** 2,100 replies, in three full repeats of 700 questions. The saved queries were scored on 1,060 versions of 20 ledgers (seeds 300 to 319).
- **Timing:** all collected on December 27, 2026, well inside the 14-day window. No reply was scored before collection ended.
- **Failed first start:** the Mac had Claude Code 2.1.81, which rejected one of the study’s settings and quit before contacting Claude. The same question was tried three times. After an update to 2.1.358, the version the plan was checked with, the study restarted with a new 14-day window. The plan and code did not change, and the failed records were kept.
- **Pause:** collection stopped at 1,689 replies when the Pro plan’s five-hour limit was reached, and continued after it reset. The plan allows for this. Claude Code reported all 2,100 replies as covered by the Pro plan, with no paid credits used.
- **Changes after publication:** none to the plan or code.
- **Repeat scoring:** the saved replies were scored again on a second computer with the published code. Every accuracy figure and the full results report came out identical. A few readiness scores differed only by computer rounding, in the 16th decimal place.

## Limits

- One model from one company, through Claude Code, which adds its own short text to every question.
- Claude, an AI model made by Anthropic, helped draft the plan, the code and this write-up, and the model tested is also Claude. Scoring is automatic, and no AI judges any answer.
- The model saw only the table layout, never the data, so this cannot show whether an AI would notice a problem itself.
- The ledgers are synthetic, and the defects and checks were designed together.
- There are eight question types with fixed wording, and each question got one attempt with no chance to fix a failed query.
