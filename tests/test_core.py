import numpy as np
import pytest

from finready import (CHECKS, KIND_TO_CHECK, KINDS, generate_ledger, inject, inject_combined,
                      readiness_report, revenue_series)


@pytest.fixture(scope="module")
def clean():
    return generate_ledger(seed=1)


def test_clean_ledger_is_fully_ready(clean):
    rep = readiness_report(clean)
    for c in CHECKS:
        assert rep["scores"][c] == pytest.approx(1.0), (c, rep["detail"][c])
    assert rep["composite"] == pytest.approx(1.0)


def test_generation_is_deterministic():
    a = generate_ledger(seed=3)
    b = generate_ledger(seed=3)
    assert a.invoices.equals(b.invoices) and a.gl.equals(b.gl)
    assert not a.invoices["amount"].equals(generate_ledger(seed=4).invoices["amount"])


def test_subledgers_reconcile_and_revenue_positive(clean):
    rs = revenue_series(clean)
    assert len(rs) == 36 and (rs > 0).all()
    assert clean.invoices["amount"].sum() == pytest.approx(
        clean.gl.loc[clean.gl["source_type"] == "invoice", "amount"].sum())


@pytest.mark.parametrize("kind", KINDS)
def test_injection_is_deterministic(clean, kind):
    a = inject(clean, kind, 0.3, seed=5)
    b = inject(clean, kind, 0.3, seed=5)
    assert a.gl.equals(b.gl) and a.mart.equals(b.mart) and a.lineage.equals(b.lineage)


@pytest.mark.parametrize("kind", KINDS)
def test_injection_does_not_mutate_input(clean, kind):
    before = clean.gl.copy()
    inject(clean, kind, 0.5, seed=0)
    assert clean.gl.equals(before)


@pytest.mark.parametrize("kind", KINDS)
def test_target_check_falls_monotonically(clean, kind):
    check = KIND_TO_CHECK[kind]
    scores = [readiness_report(inject(clean, kind, lv, seed=2))["scores"][check]
              for lv in (0.0, 0.1, 0.2, 0.35, 0.5)]
    assert scores[0] == pytest.approx(1.0)
    assert all(b <= a + 1e-9 for a, b in zip(scores, scores[1:])), scores
    assert scores[-1] < 0.99, scores  # cell-level completeness is deliberately low-sensitivity


def test_unit_currency_does_not_trip_reconciliation(clean):
    rep = readiness_report(inject(clean, "unit_currency", 0.3, seed=0))
    assert rep["scores"]["reconciliation"] == pytest.approx(1.0)
    assert rep["scores"]["unit_currency"] < 0.9


def test_duplicates_reconcile_but_break_keys(clean):
    rep = readiness_report(inject(clean, "duplicates", 0.3, seed=0))
    assert rep["scores"]["reconciliation"] == pytest.approx(1.0)
    assert rep["scores"]["key_integrity"] < 0.9


def test_combined_defects_lower_composite(clean):
    single = readiness_report(inject(clean, "recon_gap", 0.2, seed=0))["composite"]
    combo = readiness_report(inject_combined(clean, {"recon_gap": 0.2, "missing": 0.2, "late_posting": 0.2}, seed=0))["composite"]
    assert combo < single < 1.0


def test_unknown_kind_rejected(clean):
    with pytest.raises(ValueError):
        inject_combined(clean, {"nope": 0.1})


def test_scores_bounded(clean):
    rep = readiness_report(inject_combined(clean, {k: 0.5 for k in KINDS}, seed=9))
    assert all(0.0 <= v <= 1.0 for v in rep["scores"].values())
    assert 0.0 <= rep["composite"] <= 1.0


def test_preregistered_scores(clean):
    from finready.checks import WEIGHTS_V1
    rep = readiness_report(clean)
    assert rep["composite_w"] == pytest.approx(1.0) and rep["worst_check"] == pytest.approx(1.0)
    bad = readiness_report(inject_combined(clean, {"unit_currency": 0.5, "lineage_break": 0.5}, seed=0))
    expect = sum(WEIGHTS_V1[c] * bad["scores"][c] for c in WEIGHTS_V1) / sum(WEIGHTS_V1.values())
    assert bad["composite_w"] == pytest.approx(expect)
    assert bad["worst_check"] == pytest.approx(min(bad["scores"].values()))
