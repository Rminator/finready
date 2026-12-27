# finready

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25666336.svg)](https://doi.org/10.5281/zenodo.25666336)

Interpretable finance data-readiness checks, a synthetic-ledger generator with known ground truth, graded defect injectors, and a harness for testing whether a readiness score predicts how badly AI-assisted analytics and forecasting degrade.

Status: **v0.1 pilot**. Everything here is synthetic and seed-generated. No real company data, code or systems were used. Licensed under [Apache-2.0](LICENSE).

## What is in the box

| Module | Purpose |
|---|---|
| `generator.py` | Synthetic general ledger, revenue and expense sub-ledgers, reporting mart, lineage table, change log, close calendar, governed metric catalog. The clean ledger is consistent by construction. |
| `checks.py` | Eight checks, each scoring 0 to 1 and explaining what is wrong: reconciliation, metric consistency, timeliness, restatement, lineage, key integrity, unit/currency, completeness. |
| `injectors.py` | Eight seeded defect injectors (one per check), graded by level, combinable. |
| `forecasting.py` | Rolling-origin one-step revenue forecasts (ETS, seasonal naive, OLS trend plus seasonality), judged against clean ground truth. |
| `qa.py` | Question set plus SQLite execution harness for text-to-SQL models, with `schema_only` and `semantic_layer` prompt conditions. Bring your own model: `model_fn(prompt, question) -> sql`. The bundled `reference_model` is a rule-based stand-in, **not an LLM**. |
| `experiment.py` | The pilot experiment and its analysis. |

## Quick start

```bash
pip install -e ".[test]"
pytest                                   # 45 tests
python -m finready.experiment --reps 5 --out results   # about 6 minutes on 2 cores
python -m finready.experiment --from-csv --out results # re-analyze without rerunning
```

```python
from finready import generate_ledger, inject_combined, readiness_report
clean = generate_ledger(seed=0)
damaged = inject_combined(clean, {"recon_gap": 0.2, "late_posting": 0.3}, seed=0)
print(readiness_report(damaged)["scores"])
```

### New here? Start with this example

`python examples/first_look.py` makes a clean ledger, damages a copy and compares the scores. Two of the eight checks notice (the other six stay at 1.000):

```text
check                 clean  damaged  what it found
reconciliation        1.000    0.882  {'abs_gap_share': 0.11823711941085309, 'cells': 288}
timeliness            1.000    0.684  {'late_postings': 1629}
average (composite)   1.000    0.946
```

- A score of 1 means the check found no problem; lower means more of the data is affected.
- **Reconciliation** fell because the general ledger no longer matches the detailed records: the gap is about 12% of their total value.
- **Timeliness** fell because 1,629 entries were posted after the books closed.
- The average still looks high at 0.946, so read the individual checks, not just the average.

## Pilot result (forecasting task, 5 replicate ledgers, 265 conditions)

Read `results/pilot_summary.md` for the full tables. In short:

- The finance composite (equal-weight mean of eight checks) ranked forecast damage only weakly (Spearman about 0.3). A generic mean of completeness, key integrity and unit/currency did better overall (about 0.75). The finance-specific subset alone was slightly negative overall. **So the first pilot does not show the finance-specific score beating a generic one.**
- Why: forecast damage here is dominated by unit/currency errors, duplicates, reconciliation gaps and missing amounts. Undocumented restatements (symmetric noise averages out) and lineage breaks did not hurt forecasts at all, yet they lower the composite.
- Where finance checks add something: among the 143 ledgers where the generic score is a perfect 1.0, reconciliation gaps, late postings and definition drift still caused damage that only the finance-specific checks could see (rho about 0.19 to 0.23).
- Reconciliation gap, duplicates, unit/currency and missing values each had a within-family rank correlation of 0.92 to 0.97 with damage, but defects and checks were co-designed, so that agreement is partly by construction.

## Confirmatory result (PREREGISTRATION.md v1; seeds 100-109; 530 conditions)

Pre-registered and committed before the data existed (see `results/PREREG.sha256`, git history). Full table: `results_confirmatory/confirmatory_summary.md`.

- H1 (finance checks add signal where generic checks see nothing): supported in the mart view (rho 0.12, Holm p 0.02), not supported in the gl view (rho 0.085, interval touches 0, Holm p 0.09). Weak, borderline evidence.
- H2 (weighted finance composite beats the generic score overall): **not supported**, as expected. Generic-DQ rho about 0.64 vs weighted composite about 0.39.
- H3 (weighted composite beats completeness-only): supported in both views.
- H4 (restatements and lineage breaks do not hurt forecasts): supported.
- Ten replicate ledgers; intervals are approximate. Synthetic data, forecasting only, no LLM results.

## Confirmatory result (PREREGISTRATION_v2.md; seeds 200-229; 1590 conditions)

Pre-registered with its analysis code and tagged `prereg-v2` before the data existed (see `results/PREREG_v2.sha256`). Full table: `results_v2/confirmatory_v2_summary.md`. (`results_v2/pilot_summary.md` is the experiment script's standard descriptive output for these seeds.)

- H1 (replication of v1 H1): supported in the mart view (rho 0.136, Holm p 0.003). Not supported in the gl view: significant (Holm p 0.003) but the point estimate of 0.096 is below the registered 0.10 minimum.
- H5 (counting reconciliation twice in the finance score): **supported in both views**, rho improves by about 0.16.
- H6 (rank by the generic score, break ties with the finance score, vs generic alone): supported in the mart view (+0.015), not in the gl view (+0.005). A real but very small gain.
- H7 (worst single check vs equal-weight composite) and H8 (worst finance check vs finance average): **not supported**, as expected. Taking the minimum does not help.
- H4 repeated: restatements and lineage breaks still do not hurt forecasts.
- Overall, generic-DQ rho is about 0.70 on these seeds; the weighted composite about 0.44.

## Known limits (please keep these when citing)

- Defects and checks were designed together; an independent defect taxonomy or real-world incident data is needed for external validity.
- Synthetic data, one forecasting task, and few replicate ledgers (5 in the pilot, 10 in study v1, 30 in study v2). No LLM results yet: the QA harness is built and tested, but no language model has been run through it.
- Equal weights are a placeholder. The worst-check aggregations from the pilot were tested in v2 and did not help; the v2 weights reuse v1's pilot-informed weights.
- Cell-level completeness is deliberately low-sensitivity (a null amount is one cell among many); the harness shows the cost of that.
- A performance-based score in the style of Jouseau et al. is not implemented; baselines are completeness-only and a generic-DQ mean. No ISO/IEC 5259-2 implementation is included (the standard is paywalled and was not read in full).

## How to cite

- **The v0.1.0 code and results:** [10.5281/zenodo.25666337](https://doi.org/10.5281/zenodo.25666337). This DOI always points to that exact version.
- **The project in general:** [10.5281/zenodo.25666336](https://doi.org/10.5281/zenodo.25666336). This DOI always leads to the newest version.

Citation details are also in [CITATION.cff](CITATION.cff). Please keep the known limits above when citing results.

## Using a real model in the QA harness

```python
from finready import generate_ledger, inject
from finready.qa import build_questions, run_qa

clean = generate_ledger(seed=0)
questions = build_questions(clean, n_periods=15)

def my_model(prompt: str, question: str) -> str:
    ...  # call your LLM; return ONE SQLite SELECT query as plain text

damaged = inject(clean, "metric_drift", 0.3, seed=0)
for cond in ("schema_only", "semantic_layer"):
    print(cond, run_qa(damaged, questions, my_model, cond)["correct"].mean())
```

Queries run in a read-only in-memory SQLite database; malformed SQL counts as a miss.

## Next steps

1. Run two or three LLMs through the QA harness, repeated for variance, with and without the semantic layer.
2. Add combined and more realistic (non-uniform, correlated) defects; add a performance-based baseline.
3. Re-check prior work in full text before any claims of novelty (Budach et al., Jouseau et al., Maurino).
