# Pre-registration v3: an AI model answering finance questions on damaged ledgers

Written and committed to version control, together with its analysis code, BEFORE any model was run and before any v3 ledger was generated, and tagged `prereg-v3`. Do not edit after the tag; changes require a new version (v4) with new seeds.

## Question
Does damage to finance data make AI-written queries return wrong answers, and do the readiness scores rank how much? The harness in `qa.py` was built for this in v0.1, but no language model has been run through it.

## Background and honesty note
- Three datasets have been seen: the pilot (seeds 0-4), v1 (seeds 100-109) and v2 (seeds 200-229). All concern forecasting, not question answering.
- While drafting, the rule-based `reference_model`, which is NOT a language model, was run on pilot seeds 0-3. This shaped the damage levels and the expectations below. No language model was run. Its results at the v3 levels, computed with the v3 code:

| Stand-in statistic (212 ledger versions) | Value |
|---|---|
| H9: clean accuracy, semantic layer minus schema only | 0.00 (both 1.00) |
| H10: extra accuracy loss with the semantic layer | 0.25 |
| H11: rho(generic_dq) minus rho(composite) | 0.46 |
| H12: rho(finance_w) where generic_dq = 1, semantic layer | 0.52 |

- At the v1 and v2 levels (5% and up), the stand-in lost most of its accuracy at the lowest level for several defects, because an answer more than 1% off counts as wrong. The v3 levels therefore start lower.
- Claude, an AI model made by Anthropic, helped draft this plan and its code, The model tested is also Claude. Scoring is automatic, and no AI model judges any answer.

## Model
Claude Sonnet 5.6 (`claude-sonnet-5-6`), asked through Claude Code while signed in with a Claude Pro plan. This was chosen before any model was run, because the plan is already paid for. Other companies' models are left to a later study with its own plan and new seeds.

**This tests Claude Sonnet 5.6 as delivered by Claude Code, not the plain model.** Every question is a new, separate session with effort `medium`, a cap of 16,000 output tokens (hidden reasoning included), an empty custom system prompt, and no tools, web access, project files, saved memory, plugins or custom settings. Claude Code still adds text that cannot be switched off. In version 2.1.358, checked by pointing it at a local stand-in server that contacts no model, it adds:

- one line saying it is a Claude agent built on the Claude Agent SDK, and a version tag;
- a note of about 200 words giving the name of an empty temporary folder, the operating system, general advice about handling downloaded files, the model's name, and today's date.

This added text is the same for both prompts, so it does not favour one over the other. The folder name differs at random and the date changes from day to day. The Claude Code version is saved with every reply, and the run pauses if the version changes.

## Data and procedure (frozen)
- **Ledgers:** seeds 300, 301, ..., 319 (20 ledgers). The injection seed and the question seed equal the ledger seed. None of these seeds has been run.
- **Versions per ledger:** 1 clean; 8 defects x levels {0.002, 0.01, 0.05, 0.2, 0.5}; 12 random combinations of 2 to 4 defects at those levels (rng seed 1000 + ledger seed). That is 53 per ledger and 1060 in total. Generator, injectors and checks are unchanged from v2.
- Metric drift works on whole months, so at 0.002 and 0.01 it rounds to no months and those versions equal the clean ledger. They are kept.
- **Questions:** 8 types x 15 months = 120 per ledger, from `build_questions`.
- **Prompts:** `schema_only` and `semantic_layer`, exactly as in `qa.py`.
- **Calls:** the prompt holds only the table layout, never the data, so it is the same for every ledger version. The model therefore answers all 350 possible question texts under both prompts, which is 700 calls per repeat, for 1 to 3 repeats (see the collection rule). The saved queries are then run on every version. The scoring code stops if any version's table layout differs from the one that was sent.

### Scoring rules
- If one code fence wraps the whole reply, it is removed. Nothing else is repaired.
- A query is correct if the first cell of its result matches the truth from the clean ledger: within 1% for numbers, exact ignoring case for product names (`qa.py`, unchanged).
- These count as wrong: a query that fails, tries to do anything but read, or exceeds 50 million SQLite steps; a refusal; an empty reply; a reply cut off at the cap; and a reply that Claude Code needed more than one turn to get, because only a first answer counts.
- A call that produced no reply because of a technical error is made again, up to 3 times. If any still has no reply, the run pauses. A reply in which another model took part is treated the same way. Missing replies are never scored.
- A call stopped by the plan's usage limit is not a reply and not an error. It is made again after the limit resets.
- The study is meant to run on the plan alone. If Claude Code reports that paid usage credits covered a call, that reply is kept and collection stops at once.

### Collection rule
- Questions are asked one at a time, in a fixed random order within each repeat, finishing one repeat before the next.
- The target is 3 repeats (2,100 questions). How many fit within the plan's limits is not known in advance.
- Collection closes 14 days after the first question. The full repeats completed by then are used, and replies from an unfinished repeat are saved but not scored.
- If not even one repeat is complete by then, the study is reported as incomplete and is not scored.
- No reply is scored before collection has ended, so results cannot influence when it stops.

### Measures
- **Accuracy** = share of the 120 questions answered correctly, for one prompt, repeat and ledger version.
- **Accuracy loss** = accuracy on the clean version minus accuracy on the damaged version of the same ledger.
- **Scores:** composite, composite_w, worst_check, finance_specific, generic_dq and completeness_only as in v1; finance_w as in v2. Badness = 1 - score. rho = Spearman correlation between badness and accuracy loss.

## Hypotheses
Numbering continues from v2. Accuracy is averaged over the completed repeats.

- **H9 (the semantic layer helps on clean data).** Accuracy on clean ledgers is higher with `semantic_layer` than with `schema_only`. Expected: supported. The stand-in cannot inform this, because it is always right on clean data.
- **H10 (the semantic layer is exposed to finance defects).** Over all levels of recon_gap, metric_drift and restatement, mean accuracy loss is larger with `semantic_layer` than with `schema_only`. Expected: supported. This is partly built in: these defects leave the invoice and bill tables intact but change the general ledger or the ready-made metric values. It could still fail if the model queries the general ledger under both prompts.
- **H11 (generic score vs equal-weight composite).** Over all versions, with accuracy loss averaged over both prompts, rho(generic_dq) exceeds rho(composite). Expected: supported.
- **H12 (finance checks see harm that generic checks miss).** Among versions where generic_dq is exactly 1, rho(finance_w) with `semantic_layer` accuracy loss is positive. Expected: supported.

## Decision rules
- Bootstrap with 2000 resamples, seed 2029. Each resample draws 20 ledgers with replacement and, separately, the completed repeats with replacement. With only one repeat, the intervals leave out how much the model's answers vary from run to run, and the results will say so. Percentile 95% intervals.
- One-sided p-values: the share of resamples at or below 0, with +1 correction. A resample where the statistic is undefined counts against the hypothesis.
- Holm at alpha 0.05 across the four tests.
- Supported if the Holm-adjusted p < 0.05. H12 also needs a point rho of at least 0.10.
- A Holm-adjusted p from 0.03 to 0.07 is reported as inconclusive regardless of the rule.
- The conclusions cover Claude Sonnet 5.6 through Claude Code only, not AI models in general.

### Descriptive, not tested
Clean accuracy and its range across repeats; accuracy loss by defect, level and prompt; rho for every score; clean accuracy by question type; counts of refusals, cut-off and empty replies.

## Code
```bash
python -m finready.v3_run plan                    # what will be asked; contacts nobody
python -m finready.v3_run go --max-calls 100      # asks up to 100 questions; repeat until done
python -m finready.v3_score --procs 4             # runs the saved queries on the ledgers
python -m finready.confirmatory_v3                # the tests above
```
`v3_run go` refuses to start unless `prereg-v3` is on GitHub and the plan and code still match it. The code was checked with fake replies on pilot seeds only.

## Failure policy
- All results are reported, including unsupported hypotheses.
- No prompts, model, checks, defects, seeds, levels or thresholds will be changed in response to v3 data. Any change goes into v4 with fresh seeds.
- If a technical fault forces a code change after the tag, it gets its own commit and tag (`prereg-v3-fix1`), is described in the results, and may not alter anything above.
- If the model is withdrawn before one full repeat is in, the study is reported as incomplete. It is not swapped for another.
- Anything not listed above is exploratory and labeled as such.

## Limits
- One model from one company, through Claude Code rather than the plain API. Someone repeating the study needs the same Claude Code version.
- The model never sees the data, so this cannot show whether an AI would notice a problem itself.
- Ledgers are synthetic, and defects and checks were designed together.
- Eight question types with fixed wording; one attempt per question, with no chance to correct a failed query.

## Out of scope for v3
Other companies' models, models that can explore the data or use tools, open-weight models, real data, new defect types, and a performance-based (Jouseau-style) baseline.
