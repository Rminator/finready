"""Interpretable finance readiness checks.

Every check returns a score in [0, 1] (1 = ready) plus human-readable detail, so a
low score says *what* is wrong. Checks never see ground truth: they read only the
observed ledger tables and the governed metric catalog.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .generator import METRIC_CATALOG, Ledger, compute_metrics

CHECKS = [
    "reconciliation", "metric_consistency", "timeliness", "restatement",
    "lineage", "key_integrity", "unit_currency", "completeness",
]
FINANCE_SPECIFIC = ["reconciliation", "metric_consistency", "timeliness", "restatement", "lineage"]
GENERIC_DQ = ["completeness", "key_integrity", "unit_currency"]  # generic dimensions only
WEIGHTS_V1 = {  # pre-registered weights (PREREGISTRATION.md v1); pilot-informed
    "reconciliation": 2, "unit_currency": 2, "key_integrity": 2, "completeness": 1,
    "metric_consistency": 1, "timeliness": 1, "restatement": 1, "lineage": 1,
}
RESTATEMENT_OPEN_PERIODS = 2  # most recent periods are still open; revisions there are normal


def _clip(x: float) -> float:
    return float(min(1.0, max(0.0, x)))


def check_reconciliation(L: Ledger) -> tuple[float, dict]:
    """Do sub-ledger totals match the general ledger, by period and account?"""
    prod_acct = L.accounts.dropna(subset=["product"]).set_index("product")["account_id"].to_dict()
    inv = L.invoices.assign(account_id=L.invoices["product"].map(prod_acct))
    sl = pd.concat([
        inv.groupby(["period", "account_id"])["amount"].sum(),
        L.bills.groupby(["period", "account_id"])["amount"].sum(),
    ])
    gl = L.gl.groupby(["period", "account_id"])["amount"].sum()
    both = pd.concat([sl.rename("sl"), gl.rename("gl")], axis=1).fillna(0.0)
    denom = both["sl"].abs().sum()
    gap = (both["gl"] - both["sl"]).abs().sum() / denom if denom else 1.0
    return _clip(1 - gap), {"abs_gap_share": float(gap), "cells": int(len(both))}


def check_metric_consistency(L: Ledger, tol: float = 0.005) -> tuple[float, dict]:
    """Does the reporting mart equal the governed definitions recomputed from the ledger?"""
    canon = compute_metrics(L.gl, L.invoices, "canonical").rename(columns={"value": "canon"})
    m = canon.merge(L.mart, on=["metric", "period"], how="left")
    rel = (m["value"] - m["canon"]).abs() / m["canon"].abs().clip(lower=1e-9)
    ok = (rel <= tol) | ((m["canon"].abs() < 1e-9) & (m["value"].abs() < 1e-9))
    ok = ok & m["value"].notna()
    bad = m.loc[~ok].groupby("metric").size().to_dict()
    return _clip(ok.mean()), {"mismatched_cells_by_metric": bad}


def check_timeliness(L: Ledger) -> tuple[float, dict]:
    """Share of postings made by the close deadline of their period."""
    m = L.gl.merge(L.calendar[["period", "close_deadline"]], on="period", how="left")
    on_time = m["posting_date"] <= m["close_deadline"]
    return _clip(on_time.mean()), {"late_postings": int((~on_time).sum())}


def check_restatement(L: Ledger) -> tuple[float, dict]:
    """Revisions to closed periods must have a change-log entry."""
    closed = set(L.calendar["period"].iloc[:-RESTATEMENT_OPEN_PERIODS])
    revised = L.gl[(L.gl["revision"] > 0) & L.gl["period"].isin(closed)]
    undocumented = ~revised["entry_id"].isin(L.change_log["entry_id"])
    n_bad = int(undocumented.sum())
    return _clip(1 - n_bad / max(1, len(L.gl))), {"undocumented_revisions": n_bad}


def check_lineage(L: Ledger) -> tuple[float, dict]:
    """Every governed metric-to-account dependency is mapped, and maps to a real account."""
    expected = {(m, a) for m, d in METRIC_CATALOG.items() for a in d["accounts"]}
    valid_accts = set(L.accounts["account_id"])
    present = {(r.metric, r.account_id) for r in L.lineage.itertuples() if r.account_id in valid_accts}
    coverage = len(expected & present) / len(expected) if expected else 1.0
    validity = (L.lineage["account_id"].isin(valid_accts).mean()) if len(L.lineage) else 0.0
    return _clip((coverage + validity) / 2), {"coverage": float(coverage), "validity": float(validity)}


def check_key_integrity(L: Ledger) -> tuple[float, dict]:
    """No duplicate identifiers; GL lines trace to a sub-ledger record; customers exist."""
    total = len(L.invoices) + len(L.bills) + len(L.gl)
    dups = (int(L.invoices["invoice_id"].duplicated().sum()) + int(L.bills["bill_id"].duplicated().sum())
            + int(L.gl["entry_id"].duplicated().sum()))
    sources = set(L.invoices["invoice_id"]) | set(L.bills["bill_id"])
    orphan_gl = int((~L.gl["source_id"].isin(sources)).sum())
    cust = L.invoices["customer_id"].dropna()
    orphan_cust = int((~cust.isin(set(L.customers["customer_id"]))).sum())
    bad = dups + orphan_gl + orphan_cust
    return _clip(1 - bad / max(1, total)), {"duplicates": dups, "orphan_gl": orphan_gl, "orphan_customers": orphan_cust}


def check_unit_currency(L: Ledger, ratio: float = 30.0) -> tuple[float, dict]:
    """Single reporting currency and no scale anomalies (e.g., cents loaded as dollars)."""
    flagged = 0
    total = 0
    for df, key in ((L.invoices, "product"), (L.bills, "account_id")):
        d = df.dropna(subset=["amount"])
        med = d.groupby(key)["amount"].transform("median")
        r = d["amount"] / med
        flagged += int(((d["currency"] != "USD") | (r > ratio) | (r < 1 / ratio)).sum())
        total += len(d)
    return _clip(1 - flagged / max(1, total)), {"flagged_rows": flagged}


def check_completeness(L: Ledger) -> tuple[float, dict]:
    """Share of required cells that are populated."""
    req = {
        "invoices": ["invoice_id", "customer_id", "product", "region", "invoice_date", "amount", "currency"],
        "bills": ["bill_id", "vendor_id", "account_id", "bill_date", "amount", "currency"],
        "gl": ["entry_id", "account_id", "period", "posting_date", "amount"],
    }
    nulls = cells = 0
    for name, cols in req.items():
        d = getattr(L, name)[cols]
        nulls += int(d.isna().sum().sum())
        cells += d.size
    return _clip(1 - nulls / max(1, cells)), {"null_cells": nulls}


_FUNCS = {
    "reconciliation": check_reconciliation, "metric_consistency": check_metric_consistency,
    "timeliness": check_timeliness, "restatement": check_restatement, "lineage": check_lineage,
    "key_integrity": check_key_integrity, "unit_currency": check_unit_currency,
    "completeness": check_completeness,
}


def readiness_report(L: Ledger) -> dict:
    """Run all checks. 'composite' is the unweighted mean of the eight checks; 'finance_specific'
    and the two baselines are reported alongside for validity comparisons."""
    scores, detail = {}, {}
    for name in CHECKS:
        scores[name], detail[name] = _FUNCS[name](L)
    return {
        "scores": scores,
        "detail": detail,
        "composite": float(np.mean([scores[c] for c in CHECKS])),
        "composite_w": float(sum(WEIGHTS_V1[c] * scores[c] for c in CHECKS) / sum(WEIGHTS_V1.values())),
        "worst_check": float(min(scores[c] for c in CHECKS)),
        "finance_specific": float(np.mean([scores[c] for c in FINANCE_SPECIFIC])),
        "generic_dq": float(np.mean([scores[c] for c in GENERIC_DQ])),
        "completeness_only": scores["completeness"],
    }
