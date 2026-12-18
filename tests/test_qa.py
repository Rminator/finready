import pytest

from finready import generate_ledger, inject
from finready.qa import build_prompt, build_questions, reference_model, run_qa


@pytest.fixture(scope="module")
def clean():
    return generate_ledger(seed=2)


@pytest.fixture(scope="module")
def questions(clean):
    return build_questions(clean, n_periods=10, seed=0)


def test_question_set_shape(questions):
    assert len(questions) == 80
    assert {q.template for q in questions} == {
        "revenue", "gross_margin_pct", "operating_income", "active_customers",
        "avg_invoice_value", "top_product", "revenue_region", "mom_growth_pct"}


@pytest.mark.parametrize("condition", ["schema_only", "semantic_layer"])
def test_reference_model_is_perfect_on_clean_data(clean, questions, condition):
    res = run_qa(clean, questions, reference_model(condition, questions), condition)
    assert res["correct"].mean() == 1.0, res[~res["correct"]]


def test_prompt_conditions_differ(clean, questions):
    a = build_prompt(clean, questions[0], "schema_only")
    b = build_prompt(clean, questions[0], "semantic_layer")
    assert "Governed metric definitions" in b and "metrics_mart" in b
    assert "Governed metric definitions" not in a and "metrics_mart" not in a


def test_harness_separates_conditions_under_definition_drift(clean, questions):
    bad = inject(clean, "metric_drift", 0.6, seed=0)
    naive = run_qa(bad, questions, reference_model("schema_only", questions), "schema_only")["correct"].mean()
    sem = run_qa(bad, questions, reference_model("semantic_layer", questions), "semantic_layer")["correct"].mean()
    assert naive == 1.0 and sem < naive


def test_bad_sql_counts_as_miss(clean, questions):
    res = run_qa(clean, questions[:3], lambda p, q: "SELECT nope FROM nowhere", "schema_only")
    assert res["correct"].sum() == 0 and res["error"].notna().all()


def test_query_only_blocks_writes(clean, questions):
    res = run_qa(clean, questions[:1], lambda p, q: "DELETE FROM gl", "schema_only")
    assert res["error"].notna().all()
